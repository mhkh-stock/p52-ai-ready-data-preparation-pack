-- P52 AI-Ready Data Preparation Pack -- SQLite schema (SAMPLE).
-- Built locally by src/build_db.py into data/processed/kb.db;
-- the .db file is rebuildable and is NOT uploaded to the repo.
-- raw_docs.body still contains the planted invented SAMPLE PII
-- (that is the point of the exercise); clean_docs / chunks are
-- redacted. Never put real PII in raw_docs on a client run
-- without the client's own retention rules.

CREATE TABLE raw_docs (
    doc_id      TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    body        TEXT NOT NULL,
    source_type TEXT NOT NULL,
    category    TEXT,
    language    TEXT,
    owner       TEXT,
    updated_at  TEXT,
    version     INTEGER NOT NULL,
    tags        TEXT
);

CREATE TABLE clean_docs (
    doc_id             TEXT PRIMARY KEY,
    title              TEXT NOT NULL,
    clean_text         TEXT NOT NULL,
    source_type        TEXT NOT NULL,
    category           TEXT,
    category_inferred  INTEGER NOT NULL DEFAULT 0,
    language           TEXT NOT NULL,
    language_detected  INTEGER NOT NULL DEFAULT 0,
    owner              TEXT,
    updated_at         TEXT,
    version            INTEGER NOT NULL,
    tags               TEXT,
    metadata_score_pct REAL NOT NULL,
    cluster_id         TEXT NOT NULL,
    split              TEXT NOT NULL
                       CHECK (split IN ('train', 'dev', 'test')),
    chunk_count        INTEGER NOT NULL
);

CREATE TABLE chunks (
    chunk_id    TEXT PRIMARY KEY,
    doc_id      TEXT NOT NULL REFERENCES clean_docs (doc_id),
    chunk_index INTEGER NOT NULL,
    category    TEXT,
    language    TEXT NOT NULL,
    char_count  INTEGER NOT NULL,
    token_count INTEGER NOT NULL,
    text        TEXT NOT NULL,
    UNIQUE (doc_id, chunk_index)
);

CREATE TABLE pii_findings (
    doc_id         TEXT NOT NULL,
    pii_type       TEXT NOT NULL
                   CHECK (pii_type IN
                          ('email', 'phone', 'cnic', 'order_id')),
    placeholder    TEXT NOT NULL,
    masked_preview TEXT NOT NULL
);

CREATE TABLE dedupe_clusters (
    cluster_id TEXT NOT NULL,
    doc_id     TEXT NOT NULL,
    role       TEXT NOT NULL
               CHECK (role IN ('representative',
                               'removed_exact', 'removed_near')),
    similarity_to_representative REAL NOT NULL,
    PRIMARY KEY (cluster_id, doc_id)
);

CREATE TABLE dispositions (
    doc_id         TEXT PRIMARY KEY,
    status         TEXT NOT NULL
                   CHECK (status IN ('kept', 'empty_or_stub',
                                     'stale_version',
                                     'exact_duplicate',
                                     'near_duplicate')),
    related_doc_id TEXT,
    detail         TEXT
);

CREATE TABLE splits (
    doc_id     TEXT PRIMARY KEY,
    cluster_id TEXT NOT NULL,
    split      TEXT NOT NULL
               CHECK (split IN ('train', 'dev', 'test')),
    kept       INTEGER NOT NULL
);

CREATE TABLE eval_questions (
    question_id            TEXT PRIMARY KEY,
    question               TEXT NOT NULL,
    language               TEXT NOT NULL,
    expected_doc_id        TEXT NOT NULL,
    expected_chunk_ids     TEXT NOT NULL,
    top1_chunk_id          TEXT,
    top5_chunk_ids         TEXT,
    rank_of_first_expected INTEGER NOT NULL,
    hit_at_1               INTEGER NOT NULL,
    hit_at_5               INTEGER NOT NULL,
    reciprocal_rank        REAL NOT NULL
);

CREATE TABLE readiness (
    component     TEXT PRIMARY KEY,
    weight_points INTEGER NOT NULL,
    before_pct    REAL NOT NULL,
    after_pct     REAL NOT NULL,
    definition    TEXT NOT NULL
);

CREATE INDEX idx_chunks_doc ON chunks (doc_id);
CREATE INDEX idx_pii_doc ON pii_findings (doc_id);
CREATE INDEX idx_clean_split ON clean_docs (split);
CREATE INDEX idx_clean_category ON clean_docs (category);

CREATE VIEW v_disposition_counts AS
SELECT status, COUNT(*) AS docs
FROM dispositions GROUP BY status;

CREATE VIEW v_pii_by_type AS
SELECT pii_type, COUNT(*) AS findings,
       COUNT(DISTINCT doc_id) AS docs_affected
FROM pii_findings GROUP BY pii_type;

CREATE VIEW v_category_counts AS
SELECT category, language, COUNT(*) AS docs
FROM clean_docs GROUP BY category, language;

CREATE VIEW v_split_counts AS
SELECT split, COUNT(*) AS kept_docs
FROM clean_docs GROUP BY split;
