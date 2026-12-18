# P52 — Package Note (Fiverr-ready)

**Gig title:** I will clean, deduplicate, redact and chunk your help centre or document library into an AI-ready corpus with a measured retrieval baseline

**What the client gets:** their messy documents (help articles,
FAQs, support macros, policy pages — CSV/Excel/export) turned into
a corpus that is safe to hand to an AI system: HTML/encoding junk
normalised, PII (emails, phone numbers, CNIC/ID-like numbers,
order ids) redacted and counted by type, empty stubs and stale
versions dropped with reasons, exact and near duplicates removed
(shingle Jaccard, threshold stated), missing category/language
metadata repaired by auditable rules (owner never invented —
missing owners listed for follow-up), fixed-window chunks with
full metadata (doc id, index, category, language, token counts),
a leakage-checked train/dev/test split, a labelled evaluation set
(question → expected document/chunks), and a plain BM25 retrieval
baseline (hit@1/hit@5/MRR) so they can see the floor before
paying for embeddings or a chatbot. Excel workbook with
live-formula dashboard, PDF report, charts, SQLite database,
SQL queries, and the rerunnable Python pipeline. A before/after
readiness score on a defined rubric shows exactly what improved.

**Honest note (in the repo, stated plainly):** this is a sample
delivery on synthetic data — Gujranwala HomeCart Online, a
fictional business, 495 documents with defects planted on purpose
(duplicates, stale versions, stubs, junk, missing metadata,
invented PII) so the pipeline can be scored against known ground
truth. The skill and the method are real, the business is not.
The sample proves the method works: 495 → 365 kept documents,
143 PII items redacted across 75 docs, 890 chunks, split leakage
0 (doc ids, clusters and near-copy pairs ≥ 0.70), readiness 75.5 → 99.2 / 100, BM25 hit@1 0.82 / hit@5 1.00 /
MRR 0.8950 on 50 templated questions. Two more honest limits,
stated in the repo: 5 of 35 planted near-duplicates survive both
copies (similarity pushed below the 0.80 threshold by appended
PII; distinct pages reach 0.785, so the threshold is a measured
trade-off, reported not hidden); **no embedding model and no LLM
was run** —
BM25 is a lexical baseline, and templated questions are easier
than real user questions, so the eval set must be rebuilt from
real (anonymised) questions on a paid deployment; and regex
redaction catches patterned PII, not free-text names/addresses,
so a sampled human review is part of the service, not an extra.

## Tiers (Hashir's band)

| Tier | Price | Delivery | Includes |
|---|---|---|---|
| Basic | $20 | 2 days | Clean + redact + dedupe one document export (up to ~500 docs): dispositions with reasons, PII counts by type, clean corpus CSV, Excel workbook |
| Standard | $65 | 4 days | Everything in Basic + metadata repair and completeness scoring, chunking with metadata, leakage-checked split, labelled eval set with BM25 hit@1/hit@5/MRR baseline, readiness score, PDF report + charts |
| Premium | $140 | 6 days | Everything in Standard + rerunnable Python + SQL pipeline, SQLite database, eval set rebuilt from their real (anonymised) support questions, owner follow-up list, documented method, and 1 revision round |

**What's NOT included:** building or hosting the chatbot/RAG
system itself, embedding/vector-database costs, or any guarantee
about a downstream AI model's answer quality (the pack measures
the data and the retrieval floor — anyone promising answer
quality from data prep alone is guessing); writing new help
content to fill gaps (gaps are listed, authorship is theirs);
legal/compliance certification of PII removal (patterned-PII
redaction plus sampled review, stated as such); assigning
document owners inside their organisation.

**Delivery time note:** counts from the day the client shares
their document export (CSV/Excel/JSON with title, body and
whatever metadata exists) and confirms the PII patterns and
retention rules that apply to them — not from order placement.
If documents live in a help-centre tool, the export step and its
limits are agreed first; no scraping of systems they do not own.

**Proof this service works:** this repo's SAMPLE — 495 documents
with planted defects, 365 kept, 30 stubs + 30 stale + 27 exact +
43 near duplicates dropped with reasons, 143 PII items redacted
(38 emails, 39 phones, 32 CNIC-like, 34 order ids) with zero PII
patterns left in the clean corpus/chunks, 890 chunks verified
for coverage/overlap, split leakage 0 doc ids / 0 clusters / 0 near-copy pairs ≥ 0.70,
readiness 75.5 → 99.2, BM25 hit@1 0.82 / hit@5 1.00 / MRR
0.8950, live Excel dashboard, and a verification suite that
recomputes every number independently from the raw data.
