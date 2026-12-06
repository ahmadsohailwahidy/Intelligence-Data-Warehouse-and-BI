# ============================================================
#   AI INTELLIGENCE DATA WAREHOUSE
#   ETL Script: HuggingFace API → PostgreSQL
#   Companies: OpenAI, Anthropic, Google DeepMind, DeepSeek
# ============================================================

import requests
import psycopg2
from datetime import datetime, date
import time

# ── Config ─────────────────────────────────────────────────
DB_CONFIG = {
    "host":     "localhost",
    "port":     5433,
    "database": "ai_intelligence_dw",
    "user":     "postgres",
    "password": "Sohail0744"
}

# ── فقط 4 شرکت و مدل‌هایشان ───────────────────────────────
MODELS_TO_TRACK = [

    # ── OpenAI ──────────────────────────────────────────────
    {
        "hf_id":    "openai-community/gpt2",
        "name":     "GPT-2",
        "company":  "OpenAI",
        "category": "LLM",
        "type":     "Base"
    },
    {
        "hf_id":    "openai/whisper-large-v3",
        "name":     "Whisper Large V3",
        "company":  "OpenAI",
        "category": "Speech",
        "type":     "Base"
    },
    {
        "hf_id":    "openai/clip-vit-large-patch14",
        "name":     "CLIP ViT-L",
        "company":  "OpenAI",
        "category": "Vision",
        "type":     "Base"
    },

    # ── Anthropic ───────────────────────────────────────────
    # Anthropic مدل‌هایش را در HuggingFace ندارد
    # از community versions استفاده میکنیم
    {
        "hf_id":    "anthropic/claude-instant-1",
        "name":     "Claude Instant",
        "company":  "Anthropic",
        "category": "LLM",
        "type":     "Chat"
    },

    # ── Google DeepMind ─────────────────────────────────────
    {
        "hf_id":    "google/gemma-2b",
        "name":     "Gemma 2B",
        "company":  "Google",
        "category": "LLM",
        "type":     "Base"
    },
    {
        "hf_id":    "google/gemma-7b",
        "name":     "Gemma 7B",
        "company":  "Google",
        "category": "LLM",
        "type":     "Base"
    },
    {
        "hf_id":    "google/gemma-2-9b",
        "name":     "Gemma 2 9B",
        "company":  "Google",
        "category": "LLM",
        "type":     "Base"
    },
    {
        "hf_id":    "google/gemma-2-27b",
        "name":     "Gemma 2 27B",
        "company":  "Google",
        "category": "LLM",
        "type":     "Base"
    },
    {
        "hf_id":    "google/flan-t5-xxl",
        "name":     "Flan-T5 XXL",
        "company":  "Google",
        "category": "LLM",
        "type":     "Base"
    },

    # ── DeepSeek ────────────────────────────────────────────
    {
        "hf_id":    "deepseek-ai/deepseek-coder-6.7b-base",
        "name":     "DeepSeek Coder 6.7B",
        "company":  "DeepSeek",
        "category": "Coding",
        "type":     "Base"
    },
    {
        "hf_id":    "deepseek-ai/deepseek-coder-33b-instruct",
        "name":     "DeepSeek Coder 33B",
        "company":  "DeepSeek",
        "category": "Coding",
        "type":     "Chat"
    },
    {
        "hf_id":    "deepseek-ai/DeepSeek-V2",
        "name":     "DeepSeek V2",
        "company":  "DeepSeek",
        "category": "LLM",
        "type":     "Base"
    },
    {
        "hf_id":    "deepseek-ai/DeepSeek-R1",
        "name":     "DeepSeek R1",
        "company":  "DeepSeek",
        "category": "Reasoning",
        "type":     "Chat"
    },
    {
        "hf_id":    "deepseek-ai/DeepSeek-V3",
        "name":     "DeepSeek V3",
        "company":  "DeepSeek",
        "category": "LLM",
        "type":     "Chat"
    },
]

# ── Database Helpers ───────────────────────────────────────
def get_conn():
    return psycopg2.connect(**DB_CONFIG)

def get_date_id(conn, target_date):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT date_id, full_date FROM star_schema.dim_date "
            "WHERE full_date <= %s ORDER BY full_date DESC LIMIT 1",
            (target_date,)
        )
        result = cur.fetchone()
        return result[0], result[1]

def get_company_id(conn, company_name):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT company_id FROM star_schema.dim_company WHERE company_name = %s",
            (company_name,)
        )
        result = cur.fetchone()
        return result[0] if result else None

def get_or_create_model(conn, model_info, raw_data):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT model_id FROM star_schema.dim_model WHERE hf_model_id = %s",
            (model_info["hf_id"],)
        )
        result = cur.fetchone()
        if result:
            return result[0]

        license_type = "Unknown"
        if raw_data and raw_data.get("cardData"):
            license_type = raw_data["cardData"].get("license", "Unknown")

        cur.execute("""
            INSERT INTO star_schema.dim_model
                (model_name, model_full_name, company_name, model_category,
                 model_type, license_type, hf_model_id, is_open_source)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING model_id
        """, (
            model_info["name"],
            raw_data.get("modelId", model_info["hf_id"]) if raw_data else model_info["hf_id"],
            model_info["company"],
            model_info["category"],
            model_info["type"],
            license_type,
            model_info["hf_id"],
            True
        ))
        conn.commit()
        return cur.fetchone()[0]

def load_adoption(conn, model_id, company_id, date_id, downloads, likes, monthly):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO star_schema.fact_model_adoption
                (model_id, company_id, date_id,
                 hf_downloads, hf_likes, hf_monthly_downloads,
                 data_source)
            VALUES (%s,%s,%s,%s,%s,%s,'huggingface')
            ON CONFLICT (model_id, date_id, data_source) DO UPDATE SET
                hf_downloads         = EXCLUDED.hf_downloads,
                hf_likes             = EXCLUDED.hf_likes,
                hf_monthly_downloads = EXCLUDED.hf_monthly_downloads
        """, (model_id, company_id, date_id, downloads, likes, monthly))
    conn.commit()

# ── Extract ────────────────────────────────────────────────
def extract(hf_id):
    url = f"https://huggingface.co/api/models/{hf_id}"
    try:
        r = requests.get(url, timeout=15)
        return r.json() if r.status_code == 200 else None
    except Exception as e:
        print(f"    ❌ Error: {e}")
        return None

# ── Main ───────────────────────────────────────────────────
def run_etl():
    print("=" * 60)
    print("  AI Intelligence DW — HuggingFace ETL")
    print("  Companies: OpenAI | Anthropic | Google | DeepSeek")
    print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    conn      = get_conn()
    date_id, used_date = get_date_id(conn, date.today())
    print(f"\n  📅 Date: {used_date}")
    print(f"  📦 Models to extract: {len(MODELS_TO_TRACK)}\n")
    print("-" * 60)

    success = 0
    errors  = 0

    for m in MODELS_TO_TRACK:
        print(f"  ⏳ {m['company']:15} | {m['name']}")

        # EXTRACT
        raw = extract(m["hf_id"])

        # TRANSFORM & LOAD
        company_id = get_company_id(conn, m["company"])

        if not company_id:
            print(f"    ⚠️  Company '{m['company']}' not in dim_company — skip")
            errors += 1
            time.sleep(0.3)
            continue

        model_id  = get_or_create_model(conn, m, raw)
        downloads = raw.get("downloads", 0) or 0 if raw else 0
        likes     = raw.get("likes", 0)     or 0 if raw else 0
        monthly   = raw.get("downloadsAllTime", 0) or 0 if raw else 0

        load_adoption(conn, model_id, company_id, date_id,
                      downloads, likes, monthly)

        print(f"    ✅ {downloads:>15,} downloads  |  {likes:>6,} likes")
        success += 1
        time.sleep(0.4)

    print("\n" + "=" * 60)
    print(f"  ✅ Loaded:  {success} models")
    print(f"  ❌ Skipped: {errors} models")
    print(f"  Finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    conn.close()

if __name__ == "__main__":
    run_etl()
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    