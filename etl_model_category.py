# ============================================================
#   AI INTELLIGENCE DATA WAREHOUSE
#   ETL: fact_model_category
#   Uses discovered_models.json (same source as etl_all_models.py)
#   Maps each model's HuggingFace pipeline_tag -> dim_category
# ============================================================

import psycopg2
import json
from datetime import datetime, date

# ── Config ─────────────────────────────────────────────────
DB_CONFIG = {
    "host":     "localhost",
    "port":     5433,
    "database": "ai_intelligence_dw",
    "user":     "postgres",
    "password": "Sohail0744"
}

# Map HuggingFace pipeline_tag -> one or more dim_category.category_name
# (a model can belong to more than one category, e.g. an instruct
#  text-generation model is both "Chat" and "Reasoning"-relevant,
#  but we keep it simple here: one primary category per pipeline)
PIPELINE_TO_CATEGORY = {
    "text-generation":               "Chat",
    "image-text-to-text":            "Multimodal",
    "any-to-any":                    "Multimodal",
    "automatic-speech-recognition":  "Multimodal",
    "zero-shot-image-classification":"Vision",
    "image-classification":          "Vision",
    "image-feature-extraction":      "Vision",
    "zero-shot-object-detection":    "Vision",
    "image-to-image":                "Vision",
    "text-to-3d":                    "Vision",
    "sentence-similarity":           "Embedding",
    "feature-extraction":            "Embedding",
    "text-classification":           "Research",
    "token-classification":          "Research",
    "table-question-answering":      "Research",
    "summarization":                 "Chat",
    "translation":                   "Chat",
    "time-series-forecasting":       "Research",
    "unknown":                       "Research",
}

# Extra rule: if "instruct"/"chat"/"it"/"reasoning"/"r1"/"o1"/"o3" appears
# in the model id, also tag it as Reasoning (in addition to its primary
# category). This gives a second, more meaningful signal than pipeline
# tag alone, since HuggingFace pipeline tags don't have a "Reasoning" tag.
REASONING_HINTS = ["reasoning", "-r1", "r1-", "o1", "o3", "think"]
CODING_HINTS    = ["coder", "code", "swe"]


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def get_date_id(conn):
    """Use the most recent date already loaded in dim_date (same pattern
    as etl_all_models.py) so this lines up with the adoption facts."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT date_id, full_date FROM star_schema.dim_date "
            "WHERE full_date <= %s ORDER BY full_date DESC LIMIT 1",
            (date.today(),)
        )
        r = cur.fetchone()
        return r[0], r[1]


def get_company_id(conn, company_name):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT company_id FROM star_schema.dim_company WHERE company_name = %s",
            (company_name,)
        )
        r = cur.fetchone()
        return r[0] if r else None


def get_model_id(conn, hf_id):
    """dim_model rows were already created by etl_all_models.py — we just
    look them up by hf_model_id, we never insert here."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT model_id FROM star_schema.dim_model WHERE hf_model_id = %s",
            (hf_id,)
        )
        r = cur.fetchone()
        return r[0] if r else None


def get_category_id(conn, category_name):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT category_id FROM star_schema.dim_category WHERE category_name = %s",
            (category_name,)
        )
        r = cur.fetchone()
        return r[0] if r else None


def categories_for(hf_id, pipeline):
    """Return the list of category names that apply to this model."""
    cats = set()
    primary = PIPELINE_TO_CATEGORY.get(pipeline, "Research")
    cats.add(primary)

    low = hf_id.lower()
    if any(h in low for h in REASONING_HINTS):
        cats.add("Reasoning")
    if any(h in low for h in CODING_HINTS):
        cats.add("Coding")

    return list(cats)


def load_category_fact(conn, model_id, company_id, category_id, date_id,
                        downloads, rank, is_top):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO star_schema.fact_model_category
                (model_id, company_id, category_id, date_id,
                 category_rank, downloads_in_category, is_top_in_category)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (model_id, category_id, date_id) DO UPDATE SET
                category_rank          = EXCLUDED.category_rank,
                downloads_in_category  = EXCLUDED.downloads_in_category,
                is_top_in_category     = EXCLUDED.is_top_in_category
        """, (model_id, company_id, category_id, date_id,
              rank, downloads, is_top))
    conn.commit()


def run_etl():
    print("=" * 65)
    print("  AI Intelligence DW — ETL: fact_model_category")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)

    try:
        with open("discovered_models.json", "r") as f:
            discovered = json.load(f)
    except FileNotFoundError:
        print("  ❌ discovered_models.json not found in the current folder!")
        print("  ▶️  Put it next to this script, or run discover_models.py first.")
        return

    conn = get_conn()
    date_id, used_dt = get_date_id(conn)
    print(f"\n  📅 Date used: {used_dt}")

    # Build, per category, a sorted-by-downloads list so we can compute
    # category_rank and is_top_in_category for each model.
    rows = []  # (company_label, hf_id, downloads, pipeline)
    for company_label, models in discovered.items():
        for m in models:
            rows.append((
                company_label,
                m.get("hf_id", ""),
                m.get("downloads", 0) or 0,
                m.get("pipeline", "unknown") or "unknown",
            ))

    # category_name -> list of (downloads, hf_id, company_label) for ranking
    by_category = {}
    expanded = []  # (company_label, hf_id, downloads, category_name)

    for company_label, hf_id, downloads, pipeline in rows:
        for cat_name in categories_for(hf_id, pipeline):
            expanded.append((company_label, hf_id, downloads, cat_name))
            by_category.setdefault(cat_name, []).append((downloads, hf_id))

    # Sort each category's models by downloads desc -> rank
    rank_lookup = {}  # (hf_id, category_name) -> rank
    for cat_name, items in by_category.items():
        items_sorted = sorted(items, key=lambda x: x[0], reverse=True)
        for idx, (downloads, hf_id) in enumerate(items_sorted, start=1):
            rank_lookup[(hf_id, cat_name)] = idx

    total_success = 0
    total_skipped = 0

    print(f"\n  📦 Models to tag: {len(rows)}  |  Category assignments: {len(expanded)}")
    print("-" * 65)

    for company_label, hf_id, downloads, cat_name in expanded:
        company_id  = get_company_id(conn, company_label)
        model_id    = get_model_id(conn, hf_id)
        category_id = get_category_id(conn, cat_name)

        if not (company_id and model_id and category_id):
            print(f"  ⚠️  Skip {hf_id} ({cat_name}) — missing FK "
                  f"(company:{company_id}, model:{model_id}, category:{category_id})")
            total_skipped += 1
            continue

        rank   = rank_lookup.get((hf_id, cat_name))
        is_top = (rank == 1)

        load_category_fact(conn, model_id, company_id, category_id,
                            date_id, downloads, rank, is_top)

        star = "⭐" if is_top else "  "
        print(f"  ✅ {star} {hf_id:<45} | {cat_name:<10} | rank #{rank:<4} | {downloads:,} dl")
        total_success += 1

    print("\n" + "=" * 65)
    print(f"  ✅ Loaded:  {total_success} category assignments")
    print(f"  ⚠️  Skipped: {total_skipped}")
    print(f"  Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    conn.close()


if __name__ == "__main__":
    run_etl()
