#!/usr/bin/env python3
"""Build data/processed/kb.db (SQLite, SAMPLE) from the CSVs.

The database is a local, rebuildable artefact: it is gitignored
and never uploaded. Built in a temp file and atomically
replaced, so a bad input never destroys the previous good DB.
Inputs are validated (files present, key columns, row counts
agree with outputs/readiness_summary.json) before building.

Run: python3 src/build_db.py   (after src/analysis.py)
"""
import csv
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "outputs"
DB = ROOT / "data" / "processed" / "kb.db"

# table -> (csv path, columns in schema order)
TABLES = {
    "raw_docs": (RAW / "documents_SAMPLE.csv",
                 ["doc_id", "title", "body", "source_type",
                  "category", "language", "owner", "updated_at",
                  "version", "tags"]),
    "clean_docs": (OUT / "clean_docs_SAMPLE.csv",
                   ["doc_id", "title", "clean_text", "source_type",
                    "category", "category_inferred", "language",
                    "language_detected", "owner", "updated_at",
                    "version", "tags", "metadata_score_pct",
                    "cluster_id", "split", "chunk_count"]),
    "chunks": (OUT / "chunks_SAMPLE.csv",
               ["chunk_id", "doc_id", "chunk_index", "category",
                "language", "char_count", "token_count", "text"]),
    "pii_findings": (OUT / "pii_findings_SAMPLE.csv",
                     ["doc_id", "pii_type", "placeholder",
                      "masked_preview"]),
    "dedupe_clusters": (OUT / "dedupe_clusters_SAMPLE.csv",
                        ["cluster_id", "doc_id", "role",
                         "similarity_to_representative"]),
    "dispositions": (OUT / "dispositions_SAMPLE.csv",
                     ["doc_id", "status", "related_doc_id",
                      "detail"]),
    "splits": (OUT / "splits_SAMPLE.csv",
               ["doc_id", "cluster_id", "split", "kept"]),
    "eval_questions": (OUT / "eval_questions_SAMPLE.csv",
                       ["question_id", "question", "language",
                        "expected_doc_id", "expected_chunk_ids",
                        "top1_chunk_id", "top5_chunk_ids",
                        "rank_of_first_expected", "hit_at_1",
                        "hit_at_5", "reciprocal_rank"]),
    "readiness": (OUT / "readiness_SAMPLE.csv",
                  ["component", "weight_points", "before_pct",
                   "after_pct", "definition"]),
}


def load(path, columns):
    if not path.exists():
        raise SystemExit(f"missing input {path} "
                         f"(run src/analysis.py first)")
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if rows and list(rows[0]) != columns:
        raise SystemExit(f"{path.name}: columns {list(rows[0])} "
                         f"!= expected {columns}")
    return [[row[c] for c in columns] for row in rows]


def main():
    summary_path = OUT / "readiness_summary.json"
    if not summary_path.exists():
        raise SystemExit("missing readiness_summary.json "
                         "(run src/analysis.py first)")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    data = {t: load(p, cols) for t, (p, cols) in TABLES.items()}
    expected = {
        "raw_docs": summary["funnel"]["raw_docs"],
        "clean_docs": summary["funnel"]["after_near_dedupe_kept"],
        "chunks": summary["chunks"]["total"],
        "pii_findings": summary["pii"]["total_redacted"],
        "eval_questions": summary["eval_bm25_baseline"]
        ["questions"],
        "dispositions": summary["funnel"]["raw_docs"],
    }
    for table, n in expected.items():
        if len(data[table]) != n:
            raise SystemExit(f"{table}: {len(data[table])} rows "
                             f"!= summary {n}; refusing to build")
    DB.parent.mkdir(parents=True, exist_ok=True)
    tmp = DB.with_suffix(".db.tmp")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    try:
        con.executescript(
            (ROOT / "data" / "schema.sql").read_text(
                encoding="utf-8"))
        for table, (_, columns) in TABLES.items():
            marks = ",".join("?" * len(columns))
            con.executemany(
                f"INSERT INTO {table} ({','.join(columns)}) "
                f"VALUES ({marks})", data[table])
        con.commit()
        bad = con.execute("PRAGMA foreign_key_check").fetchall()
        if bad:
            raise SystemExit(f"foreign key violations: {bad}")
        counts = {t: con.execute(
            f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in TABLES}
    finally:
        con.close()
    os.replace(tmp, DB)
    print("built data/processed/kb.db: " + ", ".join(
        f"{t}={n}" for t, n in counts.items()))


if __name__ == "__main__":
    sys.exit(main())
