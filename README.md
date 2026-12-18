# P52 — AI-Ready Data Preparation Pack: turn a messy support knowledge base into a corpus an AI system can actually use

**Client (SAMPLE):** Gujranwala HomeCart Online — fictional Pakistani
e-commerce company · **Corpus:** 495 documents (help articles,
product FAQs, support macros, policy docs) · **Status: SAMPLE
delivery on DEMO data**
**Tools:** Python (standard library + pandas) · SQLite · Excel live
formulas · reportlab · matplotlib
**Deliverable:** `outputs/ai_ready_workbook_SAMPLE.xlsx` (dashboard,
funnel, PII, readiness, eval, clean docs, chunks) +
`outputs/ai_ready_report_SAMPLE.pdf` + 4 charts + clean corpus,
chunks, PII findings, dedupe clusters, dispositions, splits and
eval CSVs + summary JSON

> ⚠️ **What this is and is not.** Gujranwala HomeCart Online is a
> fictional business and the 495 documents are synthetic (seed 52),
> generated with defects planted on purpose — exact duplicates,
> near-duplicates, stale versions, empty stubs, HTML/encoding junk,
> missing metadata, and invented PII (emails, phone numbers,
> CNIC-like numbers, order ids) — so every pipeline step can be
> scored against known ground truth. No real business, person,
> phone or email is involved, and this is never claimed as real
> client work. The method — clean, redact, dedupe, repair metadata,
> chunk, split without leakage, and measure retrieval on a labelled
> eval set — is the product.
>
> ⚠️ **No AI model was run.** No embedding model and no LLM is used
> anywhere in this pack. The retrieval numbers below are a plain
> BM25 lexical baseline implemented in `src/analysis.py`, stated
> honestly as a floor and a regression test — not a claim about
> any chatbot. Embedding the chunks with a chosen model is a
> deployment step after the data is ready (see PACKAGE-NOTE.md).

## Business question it answers

> "We want an AI assistant on our help centre, but our articles are
> a mess — duplicates, old policy versions, customer phone numbers
> pasted into macros, half the pages missing categories. How do we
> get from that to data we can safely hand to an AI system, and
> how do we know it worked?"

Answer: run a measured preparation pipeline, not a copy-paste.
Every document gets a disposition (kept / stub / stale / exact
duplicate / near duplicate — with 5 measured near-duplicate
misses reported below, not hidden), every PII item is redacted
and counted
by type, metadata is repaired where it can be derived and flagged
where it cannot, chunks carry full metadata, the train/dev/test
split is leakage-checked at document and near-duplicate-cluster
level, and a labelled question set proves retrieval works before
any model is paid for. In this SAMPLE: **495 raw docs → 365 kept,
143 PII items redacted, 890 chunks, readiness 75.5 → 99.2 / 100,
BM25 hit@1 0.82, hit@5 1.00, MRR 0.8950** on 50 templated
questions.

## Findings (computed from the SAMPLE data)

- **26% of the corpus should never reach an AI system.** Of 495
  raw docs, 30 are empty/stub (including 5 that are nothing but
  customer contact details), 30 are stale older versions of a
  current page, 27 are exact duplicates and 43 are near-duplicates
  (word 3-gram shingle Jaccard ≥ 0.80). 365 documents survive —
  and every dropped document is listed with its reason in
  `outputs/dispositions_SAMPLE.csv`, so nothing vanishes silently.
  Honest miss: 5 of the 35 planted near-duplicate pairs both
  survive, because PII appended to one side pushed their
  similarity to 0.73-0.78, below the 0.80 threshold — and distinct
  template documents reach 0.785, so lowering the threshold to
  catch them would merge distinct pages. The threshold trade-off
  is measured, not guessed.
- **PII was hiding in 75 documents.** 143 planted items redacted
  before any document was dropped (so duplicates and stubs cannot
  leak): 38 emails, 39 phone numbers, 32 CNIC-like numbers, 34
  order ids. Findings store masked previews only; a regex sweep
  of the clean corpus and all 890 chunks finds zero PII patterns.
  80 documents also carried HTML/entity/mojibake junk, cleaned by
  normalisation.
- **Metadata can be repaired, not invented.** Category inferred by
  keyword rules for 41 kept docs, language detected (Urdu script /
  Roman Urdu stopwords / English) for 59. Mean metadata
  completeness rises 93.9% → 95.9% — and stops there, because 75
  kept docs still have no owner and an owner must never be
  invented. They are listed for human follow-up (SQL Q11), and
  they cap the readiness score below 100 on purpose.
- **The kept corpus is mixed-language, like a real Pakistani help
  centre:** 318 English, 32 Roman Urdu, 15 Urdu-script documents
  across 8 categories (Delivery 54, Promotions 47, Account &
  Login / Payments / Product Care / Returns & Refunds / Warranty
  45 each, Orders & Tracking 39) and 4 source types.
- **Chunking is boring on purpose:** fixed 80-token window,
  20-token overlap, 890 chunks (2.44 per doc, average 68.9 tokens,
  min 21, max 80), each chunk carrying doc_id, chunk_index,
  category, language and char/token counts. Coverage and overlap
  are verified word-for-word in `src/checks.py`.
- **Split without leakage:** train 294 / dev 36 / test 35 at
  document level, assigned by near-duplicate cluster and
  stratified by category. Removed duplicate members inherit their
  representative's split. I also force kept near-copy pairs
  (similarity ≥ 0.70, below the dedupe threshold — 16 such pairs
  here, including the 5 measured misses above) into the same
  split, because a near-copy of a test doc in train is leakage
  even when both copies legitimately survive dedupe. The audit
  proves **0 doc ids, 0 clusters and 0 near pairs ≥ 0.70 cross
  splits**.
- **Retrieval floor, measured:** 50 templated questions drawn from
  test-split docs, each labelled with expected doc/chunk ids.
  BM25 over title + chunk text: **hit@1 0.82, hit@5 1.00, MRR
  0.8950**. Templated questions share vocabulary with their source
  docs, so they are easier than real user questions — this is a
  sanity floor and a regression test for corpus changes, not a
  chatbot promise.
- **Readiness 75.5 → 99.2 / 100** on a defined 5-component rubric
  (usable content, duplicate-free, PII-free, metadata
  completeness, retrieval-ready; 20 points each). The before score
  is dragged down by retrieval-ready at 41.2% — most raw docs
  cannot be used as-is. The after score stays below 100 because
  of the missing owners.

## The method (plainly stated)

1. **Ingest + clean.** HTML tags/entities, mojibake (`Â`, `â€“`),
   smart quotes and whitespace normalised (NFC). Junk documents
   are counted, not silently fixed.
2. **PII redaction.** Regexes for CNIC-like numbers (dashed,
   spaced or bare 13-digit), emails (including `(at)`/`(dot)`
   obfuscation), Pakistani numbers (`03xx-…`, `0321-123 4567`,
   `(0321) …`, `+92`/`0092` forms, landlines, Urdu-script digits)
   and order ids (`ORD-…`, `ord…`), replaced with `[CNIC]` /
   `[EMAIL]` / `[PHONE]` / `[ORDER_ID]` and counted by type —
   body, title and tags, for every document, before any drop.
   Digit-boundary guards stop partial matches inside longer
   numbers.
3. **Stub + stale drops.** Fewer than 8 content tokens after
   redaction (placeholders don't count) = stub. Same title with a
   lower version than the current page = stale.
4. **Exact dedupe.** SHA-256 of normalised title + text; the best
   representative is kept (metadata completeness, version, date,
   length).
5. **Near dedupe.** Word 3-gram shingle Jaccard ≥ 0.80,
   union-find clusters, one representative kept. Candidate pairs
   come from a shingle inverted index (65,209 pairs checked, 44 at
   or above threshold, 64 clusters with removed members).
6. **Metadata repair + scoring.** Language detection and category
   inference, each flagged per document; completeness scored over
   5 fields. Owner is never invented.
7. **Chunking.** 80 whitespace tokens, 20 overlap; a short
   document yields one chunk, an empty one none.
8. **Split.** Cluster-level, category-stratified, deterministic
   hash order, with kept pairs at similarity ≥ 0.70 forced into
   one split; leakage audited in SQL and in checks.
9. **Eval + BM25 baseline.** Templated labelled questions from
   test docs; BM25 (k1 = 1.5, b = 0.75) over title + chunk text;
   hit@1 / hit@5 / MRR reported as a lexical floor.
10. **Readiness rubric.** Before/after on the same 5 components,
    definitions in `docs/method.md`.

## What is inside

- `data/raw/documents_SAMPLE.csv` — 495 messy SAMPLE documents;
  `data/raw/planted_defects_SAMPLE.csv` — the planted-defect
  ledger the pipeline is scored against (SAMPLE only).
- `data/schema.sql` + `data/processed/kb.db` (built locally, not
  in repo) — raw_docs, clean_docs, chunks, pii_findings,
  dedupe_clusters, dispositions, splits, eval_questions,
  readiness + views.
- `sql/analysis_queries.sql` — 12 queries (funnel, PII, chunks,
  leakage audit, metadata repair, BM25 metrics, readiness,
  owner follow-up list).
- `outputs/` — workbook (live-formula dashboard), PDF report,
  4 charts, and CSVs: clean docs, chunks, PII findings (masked),
  dedupe clusters, dispositions, splits, eval questions,
  readiness + `readiness_summary.json`.
- `src/` — generate_data, analysis, build_db, build_charts,
  build_workbook, build_report, checks, run_all.

## How to rerun

```bash
python3 src/run_all.py            # rebuild SAMPLE + all checks
python3 src/run_all.py --skip-generate   # client mode: pipeline
                                  # on documents already in
                                  # data/raw (never regenerates)
```

I wrote `src/checks.py` to independently recompute the headline numbers
from the raw data and outputs (its own cleaning/redaction/Jaccard/
BM25 code), verifies chunk coverage and overlap word-for-word,
split leakage, workbook formulas, SQL query values, PDF/PNG
deliverables, the canonical LICENSE, and edge cases (empty doc,
doc shorter than the chunk window, PII-only doc).

## Honest limits

- Synthetic SAMPLE corpus; planted-defect rates are chosen, not
  measured from a real knowledge base.
- No embedding model or LLM was run; BM25 is a lexical baseline
  and templated questions are easier than real user questions.
  A real deployment rebuilds the eval set from real (anonymised)
  support questions.
- Regex redaction catches patterned PII, not free-text names or
  addresses — a real deployment needs sampled human review.
- Near-dedupe threshold 0.80 is a stated choice: lower merges
  distinct-but-similar policy pages, higher lets light edits
  survive. Category inference and language detection are rules,
  flagged per document for audit.
- Missing owners stay missing. Data preparation cannot assign
  accountability; it can only list exactly who needs to.
