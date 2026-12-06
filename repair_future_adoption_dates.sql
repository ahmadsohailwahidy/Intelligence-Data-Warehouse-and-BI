-- AI Intelligence DW
-- One-time repair for Hugging Face adoption facts accidentally dated in the future.
-- Run in pgAdmin while connected to ai_intelligence_dw.

BEGIN;

DO $$
DECLARE
    v_today_date_id INTEGER;
BEGIN
    SELECT date_id
      INTO v_today_date_id
      FROM star_schema.dim_date
     WHERE full_date = CURRENT_DATE;

    IF v_today_date_id IS NULL THEN
        RAISE EXCEPTION 'CURRENT_DATE (%) is missing from star_schema.dim_date', CURRENT_DATE;
    END IF;

    UPDATE star_schema.fact_model_adoption f
       SET date_id = v_today_date_id
     WHERE EXISTS (
           SELECT 1
             FROM star_schema.dim_date d
            WHERE d.date_id = f.date_id
              AND d.full_date > CURRENT_DATE
     );
END $$;

COMMIT;

SELECT d.full_date,
       COUNT(*) AS adoption_rows,
       SUM(f.hf_downloads) AS total_downloads
  FROM star_schema.fact_model_adoption f
  JOIN star_schema.dim_date d ON d.date_id = f.date_id
 GROUP BY d.full_date
 ORDER BY d.full_date DESC;
