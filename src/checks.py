#!/usr/bin/env python3
"""Verification suite for P52 -- independent recompute, 0 trust.

Re-reads the raw SAMPLE CSVs and re-implements cleaning,
redaction, shingle Jaccard and BM25 with its own code, then
cross-checks: the funnel and every disposition against the
planted-defect ledger, PII totals by type and zero PII patterns
left in clean text/chunks, exact/near dedupe similarities,
chunk coverage/overlap/metadata, split leakage, all 50 eval
ranks and the hit@1/hit@5/MRR metrics, the readiness rubric,
the SQLite tables and all 12 SQL queries, the workbook's live
formulas, the PDF/PNG deliverables, README/PACKAGE-NOTE/method
numbers, the canonical LICENSE, and unit edge cases (empty doc,
doc shorter than the chunk window, PII-only doc, each PII type,
HTML/entity/mojibake cleaning, language detection, BM25).

Prints total checks and failures; exits non-zero on any failure.
Run: python3 src/checks.py   (after the other run_all steps)
"""
import base64
import csv
import hashlib
import html as html_mod
import json
import math
import re
import sqlite3
import struct
import sys
import unicodedata
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "outputs"
sys.path.insert(0, str(ROOT / "src"))

CHECKS = 0
FAILURES = []


def check(name, condition, detail=""):
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(f"{name}: {detail}")


def load(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---- independent re-implementations (not imported) -------------
def my_clean(text):
    t = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ",
               text or "", flags=re.I | re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html_mod.unescape(html_mod.unescape(t))
    t = (t.replace("â€™", "'").replace("â€“", "-")
          .replace("Â", "").replace("â€œ", '"')
          .replace("â€\x9d", '"'))
    t = unicodedata.normalize("NFC", t)
    digits = {ord(a) + i: str(i)
              for a in ("\u0660", "\u06f0") for i in range(10)}
    t = t.translate(digits)
    t = (t.replace("’", "'").replace("‘", "'")
          .replace("“", '"').replace("”", '"'))
    t = re.sub(r"[\u200b\u2060\ufeff\u202a-\u202e"
               r"\u2066-\u2069]", "", t)
    t = re.sub(r"(?<=\d)[\u2013\u2014](?=\d)", "-", t)
    return re.sub(r"\s+", " ", t).strip()


# mirror of the analysis.py spec (variants included), written
# independently here so a pattern edit on one side fails checks
PII = [("cnic", re.compile(r"(?<!\d)\d{5}[- ]?\d{7}[- ]?\d(?!\w)"),
        "[CNIC]"),
       ("email", re.compile(
           r"(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]*[\w](?![\w-])"),
        "[EMAIL]"),
       ("email", re.compile(
           r"(?<![\w.+-])[\w.+-]+\s*(?:\(at\)|\[at\])\s*[\w-]+"
           r"(?:\s*(?:\(dot\)|\[dot\]|\.)\s*[\w-]+)+", re.I),
        "[EMAIL]"),
       ("phone", re.compile(
           r"(?<!\d)(?:(?:\+92|0092|92)[\s.\-]?\(?|\(?0?)"
           r"(3\d{2})\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\w)"),
        "[PHONE]"),
       ("phone", re.compile(
           r"(?<!\d)(?:(?:\+92|0092)[\s.\-]?(?:2[1-9]|[3-9]\d)"
           r"[\s.\-]?\d{7,8}"
           r"|0(?:2[1-9]|[3-9]\d)[\- ]\d{7,8})(?!\w)"),
        "[PHONE]"),
       ("order_id", re.compile(
           r"(?<![A-Za-z0-9])ORD[- ]?\d{5,}(?!\d)", re.I),
        "[ORDER_ID]")]


def my_redact(text):
    counts = Counter()
    out = text
    for kind, pattern, placeholder in PII:
        out, n = pattern.subn(placeholder, out)
        counts[kind] += n
    return out, counts


def my_tokens(text):
    return [t.lower() for t in
            re.findall(r"[A-Za-z0-9\u0600-\u06FF]+", text or "")]


def my_shingles(text):
    toks = my_tokens(text)
    return {tuple(toks[i:i + 3]) for i in range(len(toks) - 2)}


def my_bm25_rank(corpus_tokens, query, top=10):
    n = len(corpus_tokens)
    avg = sum(len(d) for d in corpus_tokens) / n
    df = Counter()
    for d in corpus_tokens:
        df.update(set(d))
    scores = []
    for i, doc in enumerate(corpus_tokens):
        tf = Counter(doc)
        score = 0.0
        for t in set(query):
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5)
                               / (df[t] + 0.5))
                f = tf[t]
                score += idf * f * 2.5 / (
                    f + 1.5 * (0.25 + 0.75 * len(doc) / avg))
        scores.append((score, i))
    scores.sort(key=lambda x: (-x[0], x[1]))
    return [i for s, i in scores[:top] if s > 0]


def main():
    summary = json.loads((OUT / "readiness_summary.json")
                         .read_text(encoding="utf-8"))
    raw = load(RAW / "documents_SAMPLE.csv")
    planted = {r["doc_id"]: r
               for r in load(RAW / "planted_defects_SAMPLE.csv")}
    clean = load(OUT / "clean_docs_SAMPLE.csv")
    chunks = load(OUT / "chunks_SAMPLE.csv")
    findings = load(OUT / "pii_findings_SAMPLE.csv")
    clusters = load(OUT / "dedupe_clusters_SAMPLE.csv")
    dispositions = {r["doc_id"]: r for r in
                    load(OUT / "dispositions_SAMPLE.csv")}
    splits = load(OUT / "splits_SAMPLE.csv")
    eval_rows = load(OUT / "eval_questions_SAMPLE.csv")
    readiness_rows = load(OUT / "readiness_SAMPLE.csv")
    raw_by_id = {r["doc_id"]: r for r in raw}
    clean_by_id = {r["doc_id"]: r for r in clean}

    # ---- funnel + dispositions vs planted ledger ----
    f = summary["funnel"]
    check("raw count", len(raw) == f["raw_docs"] == 495)
    check("planted ledger covers raw",
          set(planted) == set(raw_by_id))
    check("dispositions cover raw",
          set(dispositions) == set(raw_by_id))
    status_counts = Counter(r["status"]
                            for r in dispositions.values())
    for status, key in [("empty_or_stub", "empty_or_stub"),
                        ("stale_version", "stale_version"),
                        ("exact_duplicate", "exact_duplicate"),
                        ("near_duplicate", "near_duplicate")]:
        check(f"dropped {status}",
              status_counts[status] == summary["dropped"][key],
              f"{status_counts[status]} vs "
              f"{summary['dropped'][key]}")
    check("kept count", status_counts["kept"]
          == f["after_near_dedupe_kept"] == len(clean))
    check("funnel arithmetic",
          f["raw_docs"] - summary["dropped"]["empty_or_stub"]
          == f["after_stub_drop"]
          and f["after_stub_drop"]
          - summary["dropped"]["stale_version"]
          == f["after_stale_drop"]
          and f["after_stale_drop"]
          - summary["dropped"]["exact_duplicate"]
          == f["after_exact_dedupe"]
          and f["after_exact_dedupe"]
          - summary["dropped"]["near_duplicate"]
          == f["after_near_dedupe_kept"])
    for doc_id, p in planted.items():
        if p["planted_stub"] == "1":
            check(f"planted stub dropped {doc_id}",
                  dispositions[doc_id]["status"]
                  == "empty_or_stub")
        if p["planted_stale_of"]:
            check(f"planted stale dropped {doc_id}",
                  dispositions[doc_id]["status"]
                  == "stale_version")

    # ---- cleaning + PII recompute over all raw docs ----
    my_pii_total = Counter()
    my_clean_text = {}
    junk_docs = 0
    for doc in raw:
        cleaned = my_clean(doc["body"])
        redacted, counts = my_redact(cleaned)
        for field in ("title", "tags"):
            _r, extra = my_redact(my_clean(doc[field])
                                  if field == "title"
                                  else doc[field])
            counts.update(extra)
        my_clean_text[doc["doc_id"]] = redacted
        my_pii_total.update(counts)
        if doc["body"].strip() and re.search(
                r"<[a-zA-Z/][^>]*>|&(?:nbsp|amp|lt|gt);|â€|Â"
                r"|\r|\t|  +", doc["body"]):
            junk_docs += 1
    planted_pii = Counter()
    for p in planted.values():
        for kind in ("email", "phone", "cnic", "order_id"):
            planted_pii[kind] += int(p[f"planted_pii_{kind}"])
    for kind in ("email", "phone", "cnic", "order_id"):
        check(f"PII planted==found {kind}",
              planted_pii[kind] == my_pii_total[kind]
              == summary["pii"]["by_type"][kind],
              f"planted {planted_pii[kind]} found "
              f"{my_pii_total[kind]} summary "
              f"{summary['pii']['by_type'][kind]}")
        check(f"PII findings rows {kind}",
              sum(1 for r in findings if r["pii_type"] == kind)
              == summary["pii"]["by_type"][kind])
    check("PII total", len(findings)
          == summary["pii"]["total_redacted"]
          == sum(my_pii_total.values()))
    check("PII docs affected",
          len({r["doc_id"] for r in findings})
          == summary["pii"]["docs_with_pii"])
    check("junk docs", junk_docs
          == summary["junk_docs_cleaned"]
          == sum(1 for p in planted.values()
                 if p["planted_junk"] == "1"))
    for row in findings:
        check(f"masked preview has no raw PII {row['doc_id']}",
              not any(p.search(row["masked_preview"])
                      for _, p, _ in PII))
    # zero PII patterns left in clean docs / chunks
    for name, rows, field in [("clean", clean, "clean_text"),
                              ("clean titles", clean, "title"),
                              ("clean tags", clean, "tags"),
                              ("chunks", chunks, "text")]:
        hits = sum(1 for r in rows for _, p, _ in PII
                   if p.search(r[field]))
        check(f"zero PII patterns in {name}", hits == 0,
              f"{hits} hits")
    # kept clean text equals independent clean+redact
    mismatched = [d for d in clean
                  if my_clean_text[d["doc_id"]]
                  != d["clean_text"]]
    check("clean text recompute all kept", not mismatched,
          f"{len(mismatched)} mismatched")

    # Planted duplicate pairs: normally at most one of
    # {source, copy} survives. The honest exception, measured
    # here: 5 planted near-dup pairs both survive because PII
    # appended to one side pushed their shingle Jaccard to
    # 0.73-0.78, below the 0.80 threshold -- and distinct
    # template documents reach 0.785, so lowering the threshold
    # to catch them would merge distinct pages. Any both-kept
    # pair must therefore be a near pair below threshold.
    both_kept_pairs = []
    for doc_id, p in planted.items():
        for key in ("planted_exact_dup_of",
                    "planted_near_dup_of"):
            if p[key] and dispositions[doc_id]["status"] == "kept" \
                    and dispositions[p[key]]["status"] == "kept":
                both_kept_pairs.append((doc_id, p[key], key))
    check("both-kept dup pairs are the 5 measured near misses",
          len(both_kept_pairs) == 5
          and all(k == "planted_near_dup_of"
                  for _, _, k in both_kept_pairs),
          str(both_kept_pairs))
    for doc_id, src_id, _ in both_kept_pairs:
        a = my_shingles(my_clean_text[doc_id])
        b = my_shingles(my_clean_text[src_id])
        sim = len(a & b) / len(a | b)
        check(f"both-kept pair below threshold {doc_id}",
              0.70 < sim < 0.80, f"{sim:.3f}")

    # ---- dedupe clusters ----
    reps = {r["cluster_id"] for r in clusters
            if r["role"] == "representative"}
    check("cluster representatives kept",
          reps <= set(clean_by_id))
    check("cluster count", len(reps)
          == summary["near_dedupe"]
          ["clusters_with_removed_members"])
    removed = [r for r in clusters if r["role"] != "representative"]
    check("cluster removed = exact+near dropped",
          len(removed) == summary["dropped"]["exact_duplicate"]
          + summary["dropped"]["near_duplicate"])
    for r in removed:
        rep_text = my_clean_text[r["cluster_id"]]
        doc_text = my_clean_text[r["doc_id"]]
        if r["role"] == "removed_exact":
            check(f"exact dup identical {r['doc_id']}",
                  raw_by_id[r["doc_id"]]["title"]
                  == raw_by_id[r["cluster_id"]]["title"]
                  and doc_text == rep_text)
        else:
            a, b = my_shingles(doc_text), my_shingles(rep_text)
            sim = len(a & b) / len(a | b)
            check(f"near sim recompute {r['doc_id']}",
                  abs(sim - float(
                      r["similarity_to_representative"]))
                  < 0.001, f"{sim:.4f}")
            check(f"near sim at threshold {r['doc_id']}",
                  sim >= 0.80, f"{sim:.4f}")

    # ---- metadata ----
    fields = ["category", "language", "owner", "source_type",
              "updated_at"]
    for d in clean:
        present = sum(1 for x in fields if d[x].strip())
        check(f"metadata score {d['doc_id']}",
              abs(float(d["metadata_score_pct"])
                  - 100 * present / 5) < 0.01)
    check("inferred category count",
          sum(int(d["category_inferred"]) for d in clean)
          == summary["metadata"]["inferred_category"])
    check("detected language count",
          sum(int(d["language_detected"]) for d in clean)
          == summary["metadata"]["detected_language"])
    check("owner missing kept",
          sum(1 for d in clean if not d["owner"].strip())
          == summary["metadata"]["owner_missing_kept"])
    check("no category missing kept",
          all(d["category"].strip() for d in clean))
    check("languages valid",
          {d["language"] for d in clean}
          <= {"en", "roman_ur", "ur"})
    for lang, n in summary["kept_by_language"].items():
        check(f"kept language {lang}",
              sum(1 for d in clean if d["language"] == lang) == n)
    for cat, n in summary["kept_by_category"].items():
        check(f"kept category {cat}",
              sum(1 for d in clean if d["category"] == cat) == n)

    # ---- chunks: coverage, overlap, metadata ----
    check("chunk total", len(chunks) == summary["chunks"]["total"])
    by_doc = defaultdict(list)
    for r in chunks:
        by_doc[r["doc_id"]].append(r)
    check("every kept doc chunked",
          set(by_doc) == set(clean_by_id))
    for doc_id, rows in by_doc.items():
        rows.sort(key=lambda r: int(r["chunk_index"]))
        doc = clean_by_id[doc_id]
        check(f"chunk count {doc_id}",
              len(rows) == int(doc["chunk_count"]))
        check(f"chunk indexes {doc_id}",
              [int(r["chunk_index"]) for r in rows]
              == list(range(len(rows))))
        # reconstruct: first chunk + each later chunk minus the
        # 20-token overlap must equal the document words
        words = rows[0]["text"].split()
        for r in rows[1:]:
            words += r["text"].split()[20:]
        check(f"chunk coverage {doc_id}",
              words == doc["clean_text"].split())
        for prev, cur in zip(rows, rows[1:]):
            check(f"chunk overlap {cur['chunk_id']}",
                  prev["text"].split()[-20:]
                  == cur["text"].split()[:20])
    for r in chunks[:80]:
        doc = clean_by_id[r["doc_id"]]
        check(f"chunk tokens {r['chunk_id']}",
              int(r["token_count"]) == len(r["text"].split())
              <= 80)
        check(f"chunk chars {r['chunk_id']}",
              int(r["char_count"]) == len(r["text"]))
        check(f"chunk metadata {r['chunk_id']}",
              r["category"] == doc["category"]
              and r["language"] == doc["language"])
    lengths = [int(r["token_count"]) for r in chunks]
    check("chunk avg tokens",
          abs(sum(lengths) / len(lengths)
              - summary["chunks"]["avg_tokens"]) < 0.05)
    check("chunk min/max tokens",
          min(lengths) == summary["chunks"]["min_tokens"]
          and max(lengths) == summary["chunks"]["max_tokens"]
          == 80)

    # ---- splits + leakage ----
    split_counts = Counter(d["split"] for d in clean)
    for split in ("train", "dev", "test"):
        check(f"split size {split}",
              split_counts[split]
              == summary["splits_kept_docs"][split])
    check("split proportions sane",
          0.75 < split_counts["train"] / len(clean) < 0.86
          and split_counts["dev"] > 0
          and split_counts["test"] > 0)
    cluster_splits = defaultdict(set)
    for r in splits:
        cluster_splits[r["cluster_id"]].add(r["split"])
    check("no cluster crosses splits",
          all(len(v) == 1 for v in cluster_splits.values()))
    kept_split_ids = defaultdict(set)
    for d in clean:
        kept_split_ids[d["split"]].add(d["doc_id"])
    check("no doc crosses splits",
          not (kept_split_ids["train"] & kept_split_ids["dev"])
          and not (kept_split_ids["train"]
                   & kept_split_ids["test"])
          and not (kept_split_ids["dev"]
                   & kept_split_ids["test"]))
    check("leakage summary zero",
          summary["leakage"]["doc_ids_crossing_splits"] == 0
          and summary["leakage"]["clusters_crossing_splits"] == 0
          and summary["leakage"]
          ["near_pairs_ge_0.70_crossing_splits"] == 0)
    # independent guard audit: every kept pair with shingle
    # Jaccard >= 0.70 must share a split (near-copies below the
    # dedupe threshold are still leakage across train/test)
    kept_shingles = {d["doc_id"]: my_shingles(d["clean_text"])
                     for d in clean}
    guard_cross = guard_pairs = 0
    kept_list = sorted(kept_shingles)
    for i, a in enumerate(kept_list):
        for b in kept_list[i + 1:]:
            sa, sb = kept_shingles[a], kept_shingles[b]
            if sa and sb and len(sa & sb) / len(sa | sb) >= 0.70:
                guard_pairs += 1
                if clean_by_id[a]["split"] \
                        != clean_by_id[b]["split"]:
                    guard_cross += 1
    check("no near pair >=0.70 crosses splits", guard_cross == 0,
          f"{guard_cross} crossing of {guard_pairs}")
    check("guard pair count recompute",
          guard_pairs == summary["leakage"]
          ["near_pairs_ge_0.70_kept"],
          f"{guard_pairs}")
    check("splits rows = kept + removed cluster members",
          len(splits) == len(clean) + len(removed))

    # ---- eval set + BM25 recompute ----
    check("eval questions", len(eval_rows) == 50
          == summary["eval_bm25_baseline"]["questions"])
    check("eval questions all distinct",
          len({r["question"] for r in eval_rows}) == 50)
    corpus = [my_tokens(clean_by_id[r["doc_id"]]["title"]
                        + " " + r["text"]) for r in chunks]
    chunk_ids = [r["chunk_id"] for r in chunks]
    for r in eval_rows:
        check(f"eval doc in test split {r['question_id']}",
              clean_by_id[r["expected_doc_id"]]["split"]
              == "test")
        expected = r["expected_chunk_ids"].split(";")
        check(f"eval expected chunks belong to doc "
              f"{r['question_id']}",
              {c.rsplit("-C", 1)[0] for c in expected}
              == {r["expected_doc_id"]})
        ranked = [chunk_ids[i] for i in
                  my_bm25_rank(corpus, my_tokens(r["question"]))]
        rank = next((i + 1 for i, c in enumerate(ranked)
                     if c in expected), 0)
        check(f"eval rank recompute {r['question_id']}",
              rank == int(r["rank_of_first_expected"]),
              f"recomputed {rank}")
        check(f"eval hits {r['question_id']}",
              int(r["hit_at_1"]) == int(rank == 1)
              and int(r["hit_at_5"]) == int(1 <= rank <= 5)
              and abs(float(r["reciprocal_rank"])
                      - (1 / rank if rank else 0)) < 0.001)
    ev = summary["eval_bm25_baseline"]
    check("hit@1 recompute",
          abs(sum(int(r["hit_at_1"]) for r in eval_rows) / 50
              - ev["hit_at_1"]) < 0.0001)
    check("hit@5 recompute",
          abs(sum(int(r["hit_at_5"]) for r in eval_rows) / 50
              - ev["hit_at_5"]) < 0.0001)
    check("MRR recompute",
          abs(sum(float(r["reciprocal_rank"])
                  for r in eval_rows) / 50 - ev["mrr"]) < 0.0001)

    # ---- readiness recompute ----
    rd = summary["readiness"]
    check("readiness rows", len(readiness_rows) == 5
          and all(int(r["weight_points"]) == 20
                  for r in readiness_rows))
    for r in readiness_rows:
        check(f"readiness {r['component']}",
              float(r["before_pct"])
              == rd["before"][r["component"]]
              and float(r["after_pct"])
              == rd["after"][r["component"]])
    check("readiness scores are component means",
          abs(sum(rd["before"].values()) / 5
              - rd["before_score"]) < 0.05
          and abs(sum(rd["after"].values()) / 5
                  - rd["after_score"]) < 0.05)
    check("readiness after capped by missing owners",
          rd["after"]["metadata_completeness"] < 100
          and rd["after_score"] < 100)

    # ---- database + SQL queries ----
    db = ROOT / "data" / "processed" / "kb.db"
    check("db exists", db.exists())
    con = sqlite3.connect(db)
    for table, n in [("raw_docs", len(raw)),
                     ("clean_docs", len(clean)),
                     ("chunks", len(chunks)),
                     ("pii_findings", len(findings)),
                     ("dedupe_clusters", len(clusters)),
                     ("dispositions", len(raw)),
                     ("splits", len(splits)),
                     ("eval_questions", len(eval_rows)),
                     ("readiness", 5)]:
        got = con.execute(
            f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        check(f"db table {table}", got == n, f"{got} vs {n}")
    check("db foreign keys",
          con.execute("PRAGMA foreign_key_check").fetchall()
          == [])
    sql = (ROOT / "sql" / "analysis_queries.sql").read_text(
        encoding="utf-8")
    sql_code = "\n".join(
        line for line in sql.splitlines()
        if not line.strip().startswith("--"))
    queries = [q.strip() for q in sql_code.split(";")
               if "SELECT" in q.upper()]
    check("12 SQL queries", len(queries) == 12,
          f"{len(queries)}")
    results = []
    for i, q in enumerate(queries, 1):
        try:
            results.append(con.execute(q).fetchall())
            check(f"SQL Q{i} executes", True)
        except sqlite3.Error as e:
            results.append([])
            check(f"SQL Q{i} executes", False, str(e))
    check("SQL Q6 leakage zero", results[5] == [(0, 0)],
          str(results[5]))
    q9 = results[8][0]
    check("SQL Q9 eval metrics",
          q9[0] == 50 and abs(q9[1] - ev["hit_at_1"]) < 0.001
          and abs(q9[3] - ev["mrr"]) < 0.001, str(q9))
    con.close()

    # ---- workbook live formulas ----
    wb = load_workbook(OUT / "ai_ready_workbook_SAMPLE.xlsx")
    check("workbook sheets",
          wb.sheetnames == ["Dashboard", "Funnel", "PII",
                            "Readiness", "Eval", "CleanDocs",
                            "Chunks"], str(wb.sheetnames))
    dash = wb["Dashboard"]
    formula_cells = [c for row in dash.iter_rows() for c in row
                     if isinstance(c.value, str)
                     and c.value.startswith("=")]
    check("dashboard formula count", len(formula_cells) >= 17,
          f"{len(formula_cells)}")
    dash_text = " ".join(str(c.value) for row in dash.iter_rows()
                         for c in row if c.value)
    for needle in ("=Funnel!B2", "=Funnel!B6", "COUNTIF",
                   "AVERAGE(Eval!", "COUNTBLANK"):
        check(f"dashboard formula {needle}", needle in dash_text)
    check("funnel dropped formulas",
          all(str(wb["Funnel"].cell(row=r, column=3).value)
              .startswith("=") for r in range(3, 7)))
    check("pii total formula",
          str(wb["PII"].cell(row=6, column=2).value)
          .startswith("=SUM"))
    check("readiness gain formulas",
          all(str(wb["Readiness"].cell(row=r, column=4).value)
              .startswith("=") for r in range(2, 7)))
    check("workbook eval rows",
          wb["Eval"].max_row == 51)
    check("workbook clean rows",
          wb["CleanDocs"].max_row == len(clean) + 1)
    check("workbook chunk rows",
          wb["Chunks"].max_row == len(chunks) + 1)

    # ---- PDF + charts ----
    pdf = (OUT / "ai_ready_report_SAMPLE.pdf").read_bytes()
    check("pdf header/size",
          pdf.startswith(b"%PDF") and len(pdf) > 20000)
    text = ""
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf,
                         re.S):
        raw_stream = m.group(1).strip()
        for decode in (lambda b: zlib.decompress(b),
                       lambda b: zlib.decompress(
                           base64.a85decode(b, adobe=True))):
            try:
                text += decode(raw_stream).decode(
                    "latin-1", "ignore")
                break
            except Exception:
                continue
    for needle in ("Gujranwala", "SAMPLE", "BM25"):
        check(f"pdf contains {needle}", needle in text)
    for name in ("corpus_funnel.png", "pii_by_type.png",
                 "readiness_before_after.png",
                 "chunk_lengths.png"):
        data = (OUT / name).read_bytes()
        ok = data[:8] == b"\x89PNG\r\n\x1a\n"
        w, h = struct.unpack(">II", data[16:24]) if ok else (0, 0)
        check(f"chart {name}", ok and w > 600 and h > 300,
              f"{w}x{h}")

    # ---- LICENSE canonical ----
    lic = (ROOT / "LICENSE").read_bytes()
    check("license 270 bytes", len(lic) == 270)
    check("license canonical sha256",
          hashlib.sha256(lic).hexdigest()
          == "a9558a36a46a778cbe40c70efaaddab24a02"
             "b3160e84227e4c5f5bdcd4a52893")

    # ---- docs carry the computed numbers + honest limits ----
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    package = (ROOT / "PACKAGE-NOTE.md").read_text(
        encoding="utf-8")
    method = (ROOT / "docs" / "method.md").read_text(
        encoding="utf-8")
    needles = [str(f["raw_docs"]), str(f["after_near_dedupe_kept"]),
               str(summary["pii"]["total_redacted"]),
               str(summary["chunks"]["total"]),
               f"{ev['hit_at_1']:.2f}", f"{ev['mrr']:.4f}",
               str(rd["before_score"]), str(rd["after_score"])]
    for needle in needles:
        check(f"README number {needle}", needle in readme)
    for doc_name, doc in [("README", readme),
                          ("PACKAGE-NOTE", package),
                          ("method", method)]:
        check(f"{doc_name} SAMPLE labelled",
              "SAMPLE" in doc and "fictional" in doc.lower())
        check(f"{doc_name} no-embedding honesty",
              "No embedding" in doc or "no embedding" in doc)
    for tier in ("$20", "$65", "$140"):
        check(f"package tier {tier}", tier in package)
    banned = ["TO" + "DO", "FIX" + "ME", "lorem " + "ipsum"]
    for path in [ROOT / "README.md", ROOT / "PACKAGE-NOTE.md",
                 ROOT / "docs" / "method.md",
                 ROOT / "data" / "README.md"]:
        content = path.read_text(encoding="utf-8").lower()
        for term in banned:
            check(f"no {term} in {path.name}",
                  term.lower() not in content)

    # ---- unit edge cases (pipeline functions) ----
    import analysis as A
    check("edge empty clean", A.clean_text("") == ""
          and A.clean_text(None) == "")
    check("edge empty chunk", A.chunk_text("") == [])
    check("edge empty stub", A.is_stub(""))
    short = "one two three four five six seven eight nine ten"
    check("edge short doc one chunk",
          A.chunk_text(short) == [short])
    exact = " ".join(f"w{i}" for i in range(80))
    check("edge 80-token doc one chunk",
          len(A.chunk_text(exact)) == 1)
    over = " ".join(f"w{i}" for i in range(81))
    pieces = A.chunk_text(over)
    check("edge 81-token doc two chunks overlap",
          len(pieces) == 2
          and pieces[0].split()[-20:] == pieces[1].split()[:20]
          and pieces[1].split()[-1] == "w80")
    try:
        A.chunk_text(short, size=20, overlap=20)
        check("edge chunk size<=overlap raises", False)
    except ValueError:
        check("edge chunk size<=overlap raises", True)
    redacted, found = A.redact_pii(
        "ahmed.khan42@example-mail.pk 0321-1234567 "
        "35202-1234567-1 ORD-123456")
    check("edge all PII types redacted",
          {k for k, _, _ in found}
          == {"email", "phone", "cnic", "order_id"}
          and "1234567" not in redacted)
    check("edge PII-only doc is stub",
          A.is_stub(A.redact_pii(
              "ahmed.khan42@example-mail.pk 0321-1234567")[0]))
    check("edge +92 phone",
          A.redact_pii("+92 321 1234567")[1][0][0] == "phone")
    check("edge html/entities cleaned",
          A.clean_text("<p>Delivery&nbsp; &amp; returns</p>")
          == "Delivery & returns")
    check("edge mojibake cleaned",
          "Â" not in A.clean_text("PKRÂ 249 â€“ fee"))
    check("edge urdu detected",
          A.detect_language(
              "ترسیل کے چارجز دو سو روپے ہیں اور آرڈر کی "
              "تصدیق سے پہلے دکھائے جاتے ہیں") == "ur")
    check("edge roman urdu detected",
          A.detect_language(
              "delivery mein kitne din lagte hain aur charges "
              "kya hain") == "roman_ur")
    check("edge english detected",
          A.detect_language(
              "delivery takes three working days") == "en")
    check("edge category inference",
          A.infer_category("Warranty cover",
                           "warranty claim at service centre")
          == "Warranty")
    check("edge jaccard identical",
          A.jaccard(A.shingles(short), A.shingles(short)) == 1.0)
    check("edge jaccard disjoint",
          A.jaccard(A.shingles(short),
                    A.shingles("alpha beta gamma delta")) == 0.0)
    check("edge metadata score",
          A.metadata_score({"category": "Delivery",
                            "language": "en", "owner": "",
                            "source_type": "help_article",
                            "updated_at": "2026-01-01"}) == 80.0)
    bm = A.BM25([["delivery", "charges", "lahore"],
                 ["warranty", "claim", "karachi"]])
    check("edge bm25 obvious rank",
          bm.rank(["warranty", "claim"])[0][0] == 1)
    check("edge placeholder tokens not content",
          A.content_token_count("[EMAIL] [PHONE] hello") == 1)
    # --- regression: PII variants (real-world formats) ---
    for text, kind in [
            ("0321-123 4567", "phone"), ("0092 321 1234567", "phone"),
            ("92 321 1234567", "phone"), ("(0321) 1234567", "phone"),
            ("0321.1234567", "phone"), ("3211234567", "phone"),
            ("042-35781234", "phone"), ("021 34567890", "phone"),
            ("+92 42 35781234", "phone"),
            ("3520212345671", "cnic"), ("35202 1234567 1", "cnic"),
            ("35202\u20131234567\u20131", "cnic"),
            ("ahmed(at)example(dot)pk", "email"),
            ("ahmed [at] example.pk", "email"),
            ("ord-123456", "order_id"), ("ORD123456", "order_id"),
            ("ORD 123456", "order_id")]:
        got = A.redact_pii(A.clean_text("contact " + text))[1]
        check(f"variant {text}", [k for k, _, _ in got] == [kind],
              str(got))
    check("variant urdu digits phone",
          A.redact_pii(A.clean_text(
              "فون ۰۳۲۱۱۲۳۴۵۶۷"))[1][0][0] == "phone")
    for text in ["id 103211234567", "call 032112345678",
                 "PKR 150,000, 30-month, 2026-02-08, 12:30",
                 "serial 12345-1234567-1x"]:
        check(f"no false PII {text}",
              A.redact_pii(A.clean_text(text))[1] == [])
    check("edge script block removed",
          A.clean_text("<p>Hi</p><script>alert(1)</script>")
          == "Hi")
    check("edge literal entity tag kept",
          A.clean_text("use &lt;b&gt; bold") == "use <b> bold")
    check("edge bidi control removed, ZWNJ kept",
          "\u202e" not in A.clean_text("a\u202eb")
          and "\u200c" in A.clean_text("اردو\u200cمتن"))
    check("edge placeholder glued to label",
          A.content_token_count("email:[EMAIL] ([PHONE]). hi")
          == 2)
    try:
        A.chunk_text(short, size=10, overlap=-5)
        check("edge negative overlap raises", False)
    except ValueError:
        check("edge negative overlap raises", True)
    check("edge short roman urdu",
          A.detect_language("delivery charges hain")
          == "roman_ur")
    check("edge category word boundary",
          A.infer_category("", "accountant and filtering") == "")
    check("edge category tie is missing, not a guess",
          A.infer_category("", "delivery return") == "")

    print(f"P52 checks: {CHECKS} run, {len(FAILURES)} failed")
    for failure in FAILURES[:40]:
        print("FAIL", failure)
    if FAILURES:
        raise SystemExit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
