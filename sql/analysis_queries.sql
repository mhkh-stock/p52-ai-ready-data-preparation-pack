-- P52 AI-Ready Data Preparation Pack -- analysis queries.
-- SQLite dialect, run against data/processed/kb.db
-- (built locally by src/build_db.py; SAMPLE data).
-- Every query is executed and value-checked by src/checks.py.

-- Q1: corpus funnel -- where every raw document ended up
SELECT status, docs FROM v_disposition_counts
ORDER BY docs DESC, status;

-- Q2: PII redacted, by type (masked findings only; the raw
-- values are never stored in pii_findings)
SELECT pii_type, findings, docs_affected FROM v_pii_by_type
ORDER BY findings DESC, pii_type;

-- Q3: kept corpus by category and language
SELECT category, language, docs FROM v_category_counts
ORDER BY category, language;

-- Q4: chunking shape -- chunks per document and token lengths
SELECT COUNT(*) AS chunks,
       COUNT(DISTINCT doc_id) AS docs_chunked,
       ROUND(AVG(token_count), 1) AS avg_tokens,
       MIN(token_count) AS min_tokens,
       MAX(token_count) AS max_tokens
FROM chunks;

-- Q5: split sizes (kept documents)
SELECT split, kept_docs FROM v_split_counts
ORDER BY CASE split WHEN 'train' THEN 1
                    WHEN 'dev' THEN 2 ELSE 3 END;

-- Q6: leakage audit -- clusters or documents in more than one
-- split (must return 0 / 0)
SELECT
  (SELECT COUNT(*) FROM (
      SELECT cluster_id FROM splits
      GROUP BY cluster_id HAVING COUNT(DISTINCT split) > 1))
      AS clusters_crossing_splits,
  (SELECT COUNT(*) FROM (
      SELECT doc_id FROM splits
      GROUP BY doc_id HAVING COUNT(DISTINCT split) > 1))
      AS docs_crossing_splits;

-- Q7: metadata repair -- inferred categories, detected
-- languages, owners still missing (never invented)
SELECT SUM(category_inferred) AS categories_inferred,
       SUM(language_detected) AS languages_detected,
       SUM(CASE WHEN owner IS NULL OR owner = ''
                THEN 1 ELSE 0 END) AS owners_missing,
       ROUND(AVG(metadata_score_pct), 1) AS mean_metadata_pct
FROM clean_docs;

-- Q8: dedupe clusters -- how many removed members per role
SELECT role, COUNT(*) AS docs,
       ROUND(AVG(similarity_to_representative), 3)
           AS avg_similarity
FROM dedupe_clusters GROUP BY role ORDER BY role;

-- Q9: BM25 baseline on the labelled eval set (lexical floor,
-- no embedding model or LLM was run)
SELECT COUNT(*) AS questions,
       ROUND(AVG(hit_at_1), 4) AS hit_at_1,
       ROUND(AVG(hit_at_5), 4) AS hit_at_5,
       ROUND(AVG(reciprocal_rank), 4) AS mrr
FROM eval_questions;

-- Q10: readiness rubric, before vs after (5 x 20 points)
SELECT component, before_pct, after_pct FROM readiness
ORDER BY component;

-- Q11: documents still needing a human owner, by category
SELECT category, COUNT(*) AS docs_without_owner
FROM clean_docs
WHERE owner IS NULL OR owner = ''
GROUP BY category ORDER BY docs_without_owner DESC, category;

-- Q12: longest kept documents (chunking load check)
SELECT doc_id, category, chunk_count, metadata_score_pct
FROM clean_docs ORDER BY chunk_count DESC, doc_id LIMIT 10;
