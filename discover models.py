# ============================================================
#   Discover ALL models from 4 companies on HuggingFace
# ============================================================

import requests
import json
import time

COMPANIES = {
    "OpenAI":    ["openai", "openai-community"],
    "Anthropic": ["anthropic"],
    "Google":    ["google", "google-deepmind"],
    "DeepSeek":  ["deepseek-ai"],
}

def get_all_models(org, limit=100):
    url = f"https://huggingface.co/api/models"
    params = {
        "author": org,
        "limit":  limit,
        "sort":   "downloads",
        "direction": -1
    }
    try:
        r = requests.get(url, params=params, timeout=20)
        if r.status_code == 200:
            return r.json()
        return []
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return []

print("=" * 70)
print("  Discovering ALL models from 4 companies on HuggingFace")
print("=" * 70)

all_models = {}

for company, orgs in COMPANIES.items():
    all_models[company] = []
    print(f"\n{'─'*70}")
    print(f"  🏢 {company}")
    print(f"{'─'*70}")

    for org in orgs:
        print(f"\n  📦 Organization: {org}")
        models = get_all_models(org, limit=100)

        for m in models:
            model_id   = m.get("modelId", "")
            downloads  = m.get("downloads", 0) or 0
            likes      = m.get("likes", 0) or 0
            pipeline   = m.get("pipeline_tag", "unknown")

            all_models[company].append({
                "hf_id":    model_id,
                "downloads": downloads,
                "likes":    likes,
                "pipeline": pipeline,
            })

            print(f"    ✅ {model_id:<55} | {downloads:>12,} dl | {likes:>5,} ❤️  | {pipeline}")

        time.sleep(0.5)

    print(f"\n  📊 Total {company} models: {len(all_models[company])}")

# Save to JSON for reference
with open("discovered_models.json", "w") as f:
    json.dump(all_models, f, indent=2)

print("\n" + "=" * 70)
print("  ✅ All models saved to discovered_models.json")
total = sum(len(v) for v in all_models.values())
print(f"  📊 Grand Total: {total} models across 4 companies")
print("=" * 70)