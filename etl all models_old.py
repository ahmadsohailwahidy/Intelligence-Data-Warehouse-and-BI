# ============================================================
#   AI INTELLIGENCE DATA WAREHOUSE
#   ETL: ALL Models from 4 Companies → PostgreSQL
#   Uses discovered_models.json from discover_models.py
# ============================================================

import requests
import psycopg2
import json
import time
from datetime import datetime, date

# ── Config ─────────────────────────────────────────────────
DB_CONFIG = {
    "host":     "localhost",
    "port":     5433,
    "database": "ai_intelligence_dw",
    "user":     "postgres",
    "password": "Sohail0744"
}

# Map HuggingFace pipeline_tag → our category
CATEGORY_MAP = {
    "text-generation":              "LLM",
    "image-text-to-text":          "Multimodal",
    "any-to-any":                  "Multimodal",
    "automatic-speech-recognition": "Speech",
    "zero-shot-image-classification":"Vision",
    "image-classification":        "Vision",
    "image-feature-extraction":    "Vision",
    "zero-shot-object-detection":  "Vision",
    "image-to-image":              "Vision",
    "text-to-3d":                  "Vision",
    "sentence-similarity":         "Embedding",
    "feature-extraction":          "Embedding",
    "text-classification":         "Classifier",
    "token-classification":        "Classifier",
    "table-question-answering":    "Research",
    "summarization":               "LLM",
    "translation":                 "LLM",
    "time-series-forecasting":     "Research",
    "unknown":                     "Other",
}

# Company name mapping
COMPANY_MAP = {
    "openai":            "OpenAI",
    "openai-community":  "OpenAI",
    "anthropic":         "Anthropic",
    "google":            "Google",
    "google-deepmind":   "Google",
    "deepseek-ai":       "DeepSeek",
}

# ── DB Helpers ──────────────────────────────────────────────
def get_conn():
    return psycopg2.connect(**DB_CONFIG)

def get_date_id(conn):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT date_id, full_date FROM star_schema.dim_date "
            "ORDER BY full_date DESC LIMIT 1"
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

def get_or_create_model(conn, hf_id, name, company_name, category, pipeline):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT model_id FROM star_schema.dim_model WHERE hf_model_id = %s",
            (hf_id,)
        )
        r = cur.fetchone()
        if r:
            return r[0]

        # Determine model type
        model_type = "Chat" if any(x in hf_id.lower() for x in
                     ["chat","instruct","it","assistant"]) else "Base"

        cur.execute("""
            INSERT INTO star_schema.dim_model
                (model_name, model_full_name, company_name,
                 model_category, model_type, hf_model_id, is_open_source)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            RETURNING model_id
        """, (name, hf_id, company_name, category, model_type, hf_id, True))
        conn.commit()
        return cur.fetchone()[0]

def load_adoption(conn, model_id, company_id, date_id, downloads, likes):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO star_schema.fact_model_adoption
                (model_id, company_id, date_id,
                 hf_downloads, hf_likes, data_source)
            VALUES (%s,%s,%s,%s,%s,'huggingface')
            ON CONFLICT (model_id, date_id, data_source) DO UPDATE SET
                hf_downloads = EXCLUDED.hf_downloads,
                hf_likes     = EXCLUDED.hf_likes
        """, (model_id, company_id, date_id, downloads, likes))
    conn.commit()

# ── Main ETL ────────────────────────────────────────────────
def run_etl():
    print("=" * 65)
    print("  AI Intelligence DW — Full ETL (All 233 Models)")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)

    # Load discovered models
    try:
        with open("discovered_models.json", "r") as f:
            discovered = json.load(f)
    except FileNotFoundError:
        print("  ❌ discovered_models.json not found!")
        print("  ▶️  Run discover_models.py first!")
        return

    conn             = get_conn()
    date_id, used_dt = get_date_id(conn)
    print(f"\n  📅 Date: {used_dt}")

    total_success = 0
    total_errors  = 0

    for company_label, models in discovered.items():
        print(f"\n{'─'*65}")
        print(f"  🏢 {company_label} — {len(models)} models")
        print(f"{'─'*65}")

        company_id = get_company_id(conn, company_label)
        if not company_id:
            print(f"  ⚠️  '{company_label}' not in dim_company — skip")
            total_errors += len(models)
            continue

        for m in models:
            hf_id     = m.get("hf_id", "")
            downloads = m.get("downloads", 0) or 0
            likes     = m.get("likes", 0)     or 0
            pipeline  = m.get("pipeline", "unknown") or "unknown"

            # Extract short name from hf_id
            name     = hf_id.split("/")[-1] if "/" in hf_id else hf_id
            category = CATEGORY_MAP.get(pipeline, "Other")

            try:
                model_id = get_or_create_model(
                    conn, hf_id, name, company_label, category, pipeline
                )
                load_adoption(conn, model_id, company_id, date_id,
                              downloads, likes)

                print(f"  ✅ {name:<50} | {downloads:>10,} dl | {likes:>5,} ❤️")
                total_success += 1

            except Exception as e:
                print(f"  ❌ {name}: {e}")
                conn.rollback()
                total_errors += 1

            time.sleep(0.05)

    print("\n" + "=" * 65)
    print(f"  ✅ Loaded:  {total_success} models")
    print(f"  ❌ Errors:  {total_errors} models")
    print(f"  Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    conn.close()

if __name__ == "__main__":
    run_etl()