# ============================================================
#   AI INTELLIGENCE DATA WAREHOUSE
#   Flask API Server — serves dashboard.html with live data
#   from PostgreSQL (ai_intelligence_dw)
#
#   Run:  python app.py
#   Then open: http://localhost:5000
# ============================================================

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import psycopg2
import psycopg2.extras

app = Flask(__name__, static_folder=".")
CORS(app)

DB_CONFIG = {
    "host":     "localhost",
    "port":     5433,
    "database": "ai_intelligence_dw",
    "user":     "postgres",
    "password": "Sohail0744"
}

# Only these 4 companies are in scope for this version of the project
COMPANIES_IN_SCOPE = ["OpenAI", "Anthropic", "Google", "DeepSeek"]

# Only this date range is in scope
YEAR_MIN = 2022
YEAR_MAX = 2025


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def fetch_all(query, params=None):
    """Run a query and return a list of plain dicts."""
    conn = get_conn()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params or ())
            rows = cur.fetchall()
            return [dict(r) for r in rows]
    finally:
        conn.close()


def year_filter_clause(year_param, date_alias="dd"):
    """Returns (sql_fragment, params) for an optional year filter.
    If year_param is None or 'all', no filter is applied (still bounded
    to the 2022-2025 project scope)."""
    if year_param and year_param != "all":
        return f"AND {date_alias}.year = %s", [int(year_param)]
    return "", []


# ============================================================
#  Static file serving (the dashboard itself)
# ============================================================
@app.route("/")
def index():
    return send_from_directory(".", "dashboard.html")


# ============================================================
#  Helper / meta endpoints
# ============================================================
@app.route("/api/years")
def api_years():
    """Years available for the dropdown — bounded to project scope."""
    rows = fetch_all("""
        SELECT DISTINCT dd.year
        FROM star_schema.dim_date dd
        WHERE dd.year BETWEEN %s AND %s
        ORDER BY dd.year
    """, [YEAR_MIN, YEAR_MAX])
    return jsonify([r["year"] for r in rows])


@app.route("/api/companies")
def api_companies():
    rows = fetch_all("""
        SELECT company_id, company_name, country, founded_year,
               company_type, hq_city
        FROM star_schema.dim_company
        WHERE company_name = ANY(%s)
        ORDER BY company_name
    """, [COMPANIES_IN_SCOPE])
    return jsonify(rows)


# ============================================================
#  1. MODEL ADOPTION  (HuggingFace + GitHub)
# ============================================================
@app.route("/api/model-adoption")
def api_model_adoption():
    """Latest available Hugging Face adoption snapshot."""
    latest_date_sql = """
        (
            SELECT MAX(dd2.full_date)
            FROM star_schema.fact_model_adoption fma2
            JOIN star_schema.dim_date dd2 ON fma2.date_id = dd2.date_id
        )
    """

    snapshot = fetch_all(f"SELECT {latest_date_sql} AS snapshot_date")

    kpis = fetch_all(f"""
        SELECT COALESCE(SUM(fma.hf_downloads), 0) AS total_downloads,
               COALESCE(SUM(fma.hf_likes), 0) AS total_likes,
               COUNT(DISTINCT fma.model_id) AS active_models
        FROM star_schema.fact_model_adoption fma
        JOIN star_schema.dim_date dd ON fma.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fma.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.full_date = {latest_date_sql}
    """, [COMPANIES_IN_SCOPE])

    by_company = fetch_all(f"""
        SELECT dc.company_name,
               COALESCE(SUM(fma.hf_downloads), 0) AS downloads,
               COALESCE(SUM(fma.hf_likes), 0) AS likes
        FROM star_schema.fact_model_adoption fma
        JOIN star_schema.dim_date dd ON fma.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fma.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.full_date = {latest_date_sql}
        GROUP BY dc.company_name
        ORDER BY downloads DESC
    """, [COMPANIES_IN_SCOPE])

    top_models = fetch_all(f"""
        SELECT dm.model_name, dc.company_name,
               SUM(fma.hf_downloads) AS downloads,
               SUM(fma.hf_likes) AS likes,
               dm.model_category
        FROM star_schema.fact_model_adoption fma
        JOIN star_schema.dim_model dm ON fma.model_id = dm.model_id
        JOIN star_schema.dim_company dc ON fma.company_id = dc.company_id
        JOIN star_schema.dim_date dd ON fma.date_id = dd.date_id
        WHERE dc.company_name = ANY(%s)
          AND dd.full_date = {latest_date_sql}
        GROUP BY dm.model_name, dc.company_name, dm.model_category
        ORDER BY downloads DESC
        LIMIT 10
    """, [COMPANIES_IN_SCOPE])

    return jsonify({
        "snapshot_date": snapshot[0]["snapshot_date"] if snapshot else None,
        "kpis": kpis[0] if kpis else {},
        "by_company": by_company,
        "top_models": top_models
    })


# ============================================================
#  2. HUMAN PREFERENCE  (LMSYS Arena)
# ============================================================
@app.route("/api/human-preference")
def api_human_preference():
    year = request.args.get("year")
    clause, params = year_filter_clause(year)

    kpis = fetch_all(f"""
        SELECT
            COALESCE(MAX(fhp.elo_rating), 0)   AS top_elo,
            COALESCE(SUM(fhp.total_votes), 0)  AS total_votes,
            COUNT(DISTINCT fhp.model_id)        AS models_tracked
        FROM star_schema.fact_human_preference fhp
        JOIN star_schema.dim_date dd ON fhp.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fhp.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)

    # Elo leaderboard (latest snapshot within the filtered range)
    leaderboard = fetch_all(f"""
        SELECT DISTINCT ON (dm.model_name)
               dm.model_name, dc.company_name,
               fhp.elo_rating, fhp.arena_rank, fhp.total_votes,
               fhp.win_rate_pct, dd.year, dd.quarter_name
        FROM star_schema.fact_human_preference fhp
        JOIN star_schema.dim_model dm ON fhp.model_id = dm.model_id
        JOIN star_schema.dim_company dc ON fhp.company_id = dc.company_id
        JOIN star_schema.dim_date dd ON fhp.date_id = dd.date_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY dm.model_name, dd.full_date DESC
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)
    leaderboard = sorted(leaderboard, key=lambda r: r["elo_rating"] or 0, reverse=True)[:10]

    # Elo trend over time per company (line chart)
    trend = fetch_all(f"""
        SELECT dd.year, dd.quarter_name, dc.company_name,
               MAX(fhp.elo_rating) AS top_elo
        FROM star_schema.fact_human_preference fhp
        JOIN star_schema.dim_date dd ON fhp.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fhp.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
        GROUP BY dd.year, dd.quarter_name, dc.company_name, dd.quarter
        ORDER BY dd.year, dd.quarter
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)

    return jsonify({
        "kpis": kpis[0] if kpis else {},
        "leaderboard": leaderboard,
        "trend": trend
    })


# ============================================================
#  3. MODEL PERFORMANCE  (Papers with Code benchmarks)
# ============================================================
@app.route("/api/model-performance")
def api_model_performance():
    year = request.args.get("year")
    clause, params = year_filter_clause(year)

    kpis = fetch_all(f"""
        SELECT
            COUNT(*) FILTER (WHERE fmp.is_sota) AS sota_count,
            COUNT(DISTINCT fmp.model_id)         AS models_tested,
            COUNT(DISTINCT fmp.benchmark_id)     AS benchmarks_used
        FROM star_schema.fact_model_performance fmp
        JOIN star_schema.dim_date dd ON fmp.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fmp.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)

    # Benchmark scores by model (grouped bar - top benchmark MMLU as example,
    # but we return all so the frontend can let the user pick / show all)
    scores = fetch_all(f"""
        SELECT dm.model_name, dc.company_name, db.benchmark_name,
               fmp.score, fmp.rank_overall, fmp.is_sota,
               dd.year, dd.quarter_name
        FROM star_schema.fact_model_performance fmp
        JOIN star_schema.dim_model dm ON fmp.model_id = dm.model_id
        JOIN star_schema.dim_company dc ON fmp.company_id = dc.company_id
        JOIN star_schema.dim_benchmark db ON fmp.benchmark_id = db.benchmark_id
        JOIN star_schema.dim_date dd ON fmp.date_id = dd.date_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY db.benchmark_name, fmp.score DESC
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)

    # SOTA models list
    sota_models = fetch_all(f"""
        SELECT dm.model_name, dc.company_name, db.benchmark_name,
               fmp.score, dd.year, dd.quarter_name
        FROM star_schema.fact_model_performance fmp
        JOIN star_schema.dim_model dm ON fmp.model_id = dm.model_id
        JOIN star_schema.dim_company dc ON fmp.company_id = dc.company_id
        JOIN star_schema.dim_benchmark db ON fmp.benchmark_id = db.benchmark_id
        JOIN star_schema.dim_date dd ON fmp.date_id = dd.date_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          AND fmp.is_sota = TRUE
          {clause}
        ORDER BY dd.year DESC, dd.quarter_name
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)

    # Distinct benchmark names (for frontend filter dropdown)
    benchmarks = fetch_all("""
        SELECT DISTINCT benchmark_name FROM star_schema.dim_benchmark
        ORDER BY benchmark_name
    """)

    return jsonify({
        "kpis": kpis[0] if kpis else {},
        "scores": scores,
        "sota_models": sota_models,
        "benchmarks": [b["benchmark_name"] for b in benchmarks]
    })


# ============================================================
#  4. MODEL CATEGORIES
# ============================================================
@app.route("/api/model-categories")
def api_model_categories():
    """Latest available model-category snapshot."""
    latest_date_sql = """
        (
            SELECT MAX(dd2.full_date)
            FROM star_schema.fact_model_category fmc2
            JOIN star_schema.dim_date dd2 ON fmc2.date_id = dd2.date_id
        )
    """

    snapshot = fetch_all(f"SELECT {latest_date_sql} AS snapshot_date")

    kpis = fetch_all(f"""
        SELECT COUNT(DISTINCT fmc.category_id) AS categories_used,
               COUNT(DISTINCT fmc.model_id) AS models_tagged
        FROM star_schema.fact_model_category fmc
        JOIN star_schema.dim_date dd ON fmc.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fmc.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.full_date = {latest_date_sql}
    """, [COMPANIES_IN_SCOPE])

    by_category = fetch_all(f"""
        SELECT cat.category_name,
               COUNT(DISTINCT fmc.model_id) AS model_count,
               COALESCE(SUM(fmc.downloads_in_category), 0) AS total_downloads
        FROM star_schema.fact_model_category fmc
        JOIN star_schema.dim_category cat ON fmc.category_id = cat.category_id
        JOIN star_schema.dim_date dd ON fmc.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fmc.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.full_date = {latest_date_sql}
        GROUP BY cat.category_name
        ORDER BY model_count DESC
    """, [COMPANIES_IN_SCOPE])

    by_company_category = fetch_all(f"""
        SELECT dc.company_name, cat.category_name,
               COUNT(DISTINCT fmc.model_id) AS model_count
        FROM star_schema.fact_model_category fmc
        JOIN star_schema.dim_category cat ON fmc.category_id = cat.category_id
        JOIN star_schema.dim_date dd ON fmc.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fmc.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.full_date = {latest_date_sql}
        GROUP BY dc.company_name, cat.category_name
        ORDER BY dc.company_name, cat.category_name
    """, [COMPANIES_IN_SCOPE])

    top_per_category = fetch_all(f"""
        SELECT cat.category_name, dm.model_name, dc.company_name,
               fmc.downloads_in_category
        FROM star_schema.fact_model_category fmc
        JOIN star_schema.dim_category cat ON fmc.category_id = cat.category_id
        JOIN star_schema.dim_model dm ON fmc.model_id = dm.model_id
        JOIN star_schema.dim_company dc ON fmc.company_id = dc.company_id
        JOIN star_schema.dim_date dd ON fmc.date_id = dd.date_id
        WHERE dc.company_name = ANY(%s)
          AND fmc.is_top_in_category = TRUE
          AND dd.full_date = {latest_date_sql}
        ORDER BY cat.category_name
    """, [COMPANIES_IN_SCOPE])

    return jsonify({
        "snapshot_date": snapshot[0]["snapshot_date"] if snapshot else None,
        "kpis": kpis[0] if kpis else {},
        "by_category": by_category,
        "by_company_category": by_company_category,
        "top_per_category": top_per_category
    })


# ============================================================
#  5. COMPANY INFLUENCE
# ============================================================
@app.route("/api/company-influence")
def api_company_influence():
    year = request.args.get("year")
    clause, params = year_filter_clause(year)

    kpis = fetch_all(f"""
        SELECT COUNT(DISTINCT fci.company_id) AS companies_tracked,
               COALESCE(MAX(fci.influence_score), 0) AS top_score
        FROM star_schema.fact_company_influence fci
        JOIN star_schema.dim_date dd ON fci.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fci.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)

    # Market share trend over time (multi-line chart)
    share_trend = fetch_all(f"""
        SELECT dd.year, dd.quarter_name, dc.company_name,
               AVG(fci.usage_market_share_pct)    AS usage_share,
               AVG(fci.preference_share_pct)       AS preference_share,
               AVG(fci.download_market_share_pct)  AS download_share,
               AVG(fci.influence_score)             AS influence_score
        FROM star_schema.fact_company_influence fci
        JOIN star_schema.dim_date dd ON fci.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fci.company_id = dc.company_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
        GROUP BY dd.year, dd.quarter_name, dc.company_name, dd.quarter
        ORDER BY dd.year, dd.quarter
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)

    # Latest influence ranking (table)
    ranking = fetch_all(f"""
        SELECT DISTINCT ON (dc.company_name)
               dc.company_name, fci.influence_score, fci.influence_rank,
               fci.active_models_count, fci.influence_growth_pct,
               dd.year, dd.quarter_name
        FROM star_schema.fact_company_influence fci
        JOIN star_schema.dim_company dc ON fci.company_id = dc.company_id
        JOIN star_schema.dim_date dd ON fci.date_id = dd.date_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY dc.company_name, dd.full_date DESC
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)
    ranking = sorted(ranking, key=lambda r: r["influence_score"] or 0, reverse=True)

    return jsonify({
        "kpis": kpis[0] if kpis else {},
        "share_trend": share_trend,
        "ranking": ranking
    })


# ============================================================
#  6. COMPANY PROFILE  (drill-down per company)
# ============================================================
@app.route("/api/company-profile/<company_name>")
def api_company_profile(company_name):
    year = request.args.get("year", "all")
    clause, params = year_filter_clause(year)

    if company_name not in COMPANIES_IN_SCOPE:
        return jsonify({"error": "Company not found"}), 404

    info = fetch_all("""
        SELECT company_id, company_name, country, founded_year,
               company_type, hq_city, website
        FROM star_schema.dim_company
        WHERE company_name = %s
    """, [company_name])

    if not info:
        return jsonify({"error": "Company not found"}), 404

    market_share = fetch_all(f"""
        SELECT fci.usage_market_share_pct, fci.preference_share_pct,
               fci.download_market_share_pct, fci.influence_score,
               fci.influence_rank, fci.active_models_count,
               fci.influence_growth_pct,
               dd.year, dd.quarter, dd.quarter_name, dd.full_date
        FROM star_schema.fact_company_influence fci
        JOIN star_schema.dim_date dd ON fci.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fci.company_id = dc.company_id
        WHERE dc.company_name = %s
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY dd.full_date DESC
        LIMIT 1
    """, [company_name, YEAR_MIN, YEAR_MAX] + params)

    latest_market = market_share[0] if market_share else None

    if latest_market and latest_market.get("active_models_count") is not None:
        model_count_value = latest_market["active_models_count"]
        model_count_source = "influence_snapshot"
    else:
        dim_count = fetch_all("""
            SELECT COUNT(DISTINCT dm.model_id) AS model_count
            FROM star_schema.dim_model dm
            WHERE dm.company_name = %s
        """, [company_name])
        model_count_value = dim_count[0]["model_count"] if dim_count else 0
        model_count_source = "dimension"

    influence_trend = fetch_all(f"""
        SELECT dd.year, dd.quarter, dd.quarter_name,
               fci.influence_score
        FROM star_schema.fact_company_influence fci
        JOIN star_schema.dim_date dd ON fci.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fci.company_id = dc.company_id
        WHERE dc.company_name = %s
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY dd.year, dd.quarter
    """, [company_name, YEAR_MIN, YEAR_MAX] + params)

    top_preference_model = fetch_all(f"""
        SELECT dm.model_name, fhp.elo_rating,
               dd.year, dd.quarter_name, dd.full_date
        FROM star_schema.fact_human_preference fhp
        JOIN star_schema.dim_model dm ON fhp.model_id = dm.model_id
        JOIN star_schema.dim_date dd ON fhp.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fhp.company_id = dc.company_id
        WHERE dc.company_name = %s
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY dd.full_date DESC, fhp.elo_rating DESC
        LIMIT 1
    """, [company_name, YEAR_MIN, YEAR_MAX] + params)

    top_performance_model = fetch_all(f"""
        SELECT dm.model_name, db.benchmark_name, fmp.score,
               dd.year, dd.quarter_name, dd.full_date
        FROM star_schema.fact_model_performance fmp
        JOIN star_schema.dim_model dm ON fmp.model_id = dm.model_id
        JOIN star_schema.dim_benchmark db ON fmp.benchmark_id = db.benchmark_id
        JOIN star_schema.dim_date dd ON fmp.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fmp.company_id = dc.company_id
        WHERE dc.company_name = %s
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY dd.full_date DESC, fmp.score DESC
        LIMIT 1
    """, [company_name, YEAR_MIN, YEAR_MAX] + params)

    performance = fetch_all(f"""
        SELECT db.benchmark_name, AVG(fmp.score) AS avg_score,
               MAX(fmp.score) AS best_score,
               COUNT(*) FILTER (WHERE fmp.is_sota) AS sota_count
        FROM star_schema.fact_model_performance fmp
        JOIN star_schema.dim_benchmark db ON fmp.benchmark_id = db.benchmark_id
        JOIN star_schema.dim_date dd ON fmp.date_id = dd.date_id
        JOIN star_schema.dim_company dc ON fmp.company_id = dc.company_id
        WHERE dc.company_name = %s
          AND dd.year BETWEEN %s AND %s
          {clause}
        GROUP BY db.benchmark_name
        ORDER BY avg_score DESC
    """, [company_name, YEAR_MIN, YEAR_MAX] + params)

    competitors = fetch_all(f"""
        SELECT DISTINCT ON (dc.company_name)
               dc.company_name, fci.influence_score, fci.influence_rank,
               dd.year, dd.quarter_name, dd.full_date
        FROM star_schema.fact_company_influence fci
        JOIN star_schema.dim_company dc ON fci.company_id = dc.company_id
        JOIN star_schema.dim_date dd ON fci.date_id = dd.date_id
        WHERE dc.company_name = ANY(%s)
          AND dd.year BETWEEN %s AND %s
          {clause}
        ORDER BY dc.company_name, dd.full_date DESC
    """, [COMPANIES_IN_SCOPE, YEAR_MIN, YEAR_MAX] + params)
    competitors = sorted(
        competitors,
        key=lambda r: r["influence_score"] or 0,
        reverse=True
    )

    latest_adoption_model = fetch_all("""
        SELECT dm.model_name, fma.hf_downloads
        FROM star_schema.fact_model_adoption fma
        JOIN star_schema.dim_model dm ON fma.model_id = dm.model_id
        JOIN star_schema.dim_company dc ON fma.company_id = dc.company_id
        WHERE dc.company_name = %s
        ORDER BY fma.hf_downloads DESC
        LIMIT 1
    """, [company_name])

    return jsonify({
        "selected_year": year,
        "info": info[0],
        "model_count": model_count_value,
        "model_count_source": model_count_source,
        "top_preference_model": (
            top_preference_model[0] if top_preference_model else None
        ),
        "top_performance_model": (
            top_performance_model[0] if top_performance_model else None
        ),
        "latest_adoption_model": (
            latest_adoption_model[0] if latest_adoption_model else None
        ),
        "influence_trend": influence_trend,
        "performance": performance,
        "market_share": latest_market,
        "competitors": competitors
    })
# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("  AI Intelligence Dashboard — Flask API Server")
    print("  Open your browser at: http://localhost:5000")
    print("=" * 60)
    app.run(debug=True, port=5000)
