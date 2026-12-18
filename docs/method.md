# P52 — Method, definitions and honest limits

SAMPLE throughout: Gujranwala HomeCart Online is fictional, the
495 documents are synthetic (seed 52) with planted defects, and
no embedding model and no LLM was run — retrieval is a plain
BM25 lexical baseline. This document is the spec
`src/analysis.py` implements and `src/checks.py` independently
recomputes.

## 1. Data and planted ground truth

`data/raw/documents_SAMPLE.csv`: 495 documents — 360 base
documents (8 categories: Delivery, Returns & Refunds, Payments,
Warranty, Account & Login, Product Care, Orders & Tracking,
Promotions; 4 source types: help_article, product_faq,
support_macro, policy_doc; English, Roman Urdu and Urdu-script
bodies) plus planted defects recorded in
`data/raw/planted_defects_SAMPLE.csv`:

| Defect | Planted |
|---|---|
| Exact duplicates (same title/body/version) | 40 |
| Near-duplicates (span dropped, words swapped) | 35 |
| Stale older versions (same title, lower version, old date) | 30 |
| Empty/stub docs (incl. 5 PII-only fragments) | 30 |
| HTML / entity / whitespace / mojibake junk | 80 docs |
| PII items (email/phone/CNIC-like/order id) | 143 in 75 docs |
| Missing metadata | category ~12%, language ~15%, owner ~20% |

Planted copies can themselves receive junk/PII/missing metadata,
so a planted exact copy may surface as a near-duplicate, and the
kept representative of a duplicate cluster may be the copy rather
than the original (the representative is chosen on quality, not
arrival order). Scoring therefore checks that no duplicate pair
both survive, not that a specific id survives.

## 2. Pipeline spec

In order; every raw document ends with exactly one disposition.

1. **Clean.** Script/style blocks removed whole, real tags
   stripped before entity unescaping (so literal `&lt;b&gt;`
   text survives), HTML-unescape twice for double-encoded
   entities, mojibake repaired (`â€™` → `'`, `â€“` → `-`, stray
   `Â` removed), NFC normalise, Eastern-Arabic/Urdu digits
   transliterated to ASCII, smart quotes straightened,
   bidi-control/zero-width characters dropped (ZWNJ/ZWJ kept —
   meaningful in Urdu), whitespace collapsed. A document is
   counted as junk if the raw body contains tags, entities,
   mojibake, tabs/CR or double spaces.
2. **Redact PII** (every document — body, title and tags —
   before any drop): CNIC-like dashed/spaced/bare 13-digit →
   `[CNIC]`, email including `(at)`/`(dot)` obfuscation →
   `[EMAIL]`, Pakistani mobile (`03xx-…`, `0321-123 4567`,
   `(0321) …`, dotted, `+92`/`0092`/`92`/bare forms) and
   landline (`042-…`, `+92 42 …`) → `[PHONE]`, order id
   `ORD-…`/`ord…`/`ORD …` → `[ORDER_ID]`. Digit-boundary guards
   prevent partial matches inside longer numbers. Order
   matters: CNIC is matched before phone. Findings store type,
   placeholder and a masked preview only — never the raw value.
3. **Stub drop.** Fewer than 8 content tokens after redaction,
   placeholders excluded. A document that is only an email and a
   phone number is a stub, however real the contact details were.
4. **Stale drop.** Within one normalised title (case/whitespace
   variants are one page), documents whose version is below the
   group's maximum are stale — unless they carry a different
   stated category from the newest version, which makes them a
   different page that happens to share a generic title.
5. **Exact dedupe.** SHA-256 over normalised title + clean text.
   Title is part of the key: identical boilerplate under two
   different titles is two pages, not a duplicate.
6. **Near dedupe.** Word 3-gram shingles over lowercase
   alphanumeric/Urdu-script tokens; Jaccard similarity;
   threshold **0.80**; union-find clusters. Candidate pairs come
   from a shingle inverted index (pairs sharing no shingle cannot
   reach 0.80). Representative = best metadata completeness,
   then version, then updated date, then length; ties break to
   the lowest doc_id, so the choice is deterministic. Chaining
   caveat: union-find can in principle chain A~B~C where A≁C;
   in this SAMPLE every removed member's similarity to its
   representative is itself ≥ 0.80 (verified in checks), but on
   real data the cluster table should be eyeballed.
7. **Metadata repair.** Missing language → detected (Urdu-script
   letter share > 30% ⇒ `ur`; ≥ 3 Roman Urdu stopwords ⇒
   `roman_ur`, or a short text where stopwords are ≥ 25% of
   tokens; else `en`). Missing category → keyword-rule
   inference over title + text, ASCII keywords on word
   boundaries ("accountant" is not Account & Login); a tie for
   first place leaves the category missing rather than guessing. Both flagged per document
   (`language_detected`, `category_inferred`). Owner is never
   invented. Completeness = % of {category, language, owner,
   source_type, updated_at} present.
8. **Chunking.** Fixed window of 80 whitespace tokens, 20-token
   overlap (step 60). Shorter than the window ⇒ exactly one
   chunk; empty ⇒ none; the final chunk may be short; chunks
   cover every word exactly once plus the overlaps. Chunk
   metadata: chunk_id (`DOC-xxxx-Cnn`), doc_id, chunk_index,
   category, language, char_count, token_count.
9. **Split.** Train/dev/test ≈ 80/10/10, assigned at
   near-duplicate-cluster level, stratified by representative
   category, ordered by SHA-256(seed:cluster_id). Removed
   cluster members inherit the representative's split in
   `splits_SAMPLE.csv` so the leakage audit covers them.
   Kept pairs with similarity ≥ 0.70 (below the dedupe
   threshold, so both survive) are unioned into one split
   group: a near-copy of a test document in train is leakage.
   Leakage = any doc_id, cluster_id or ≥ 0.70 pair crossing
   splits; required value 0 (16 such kept pairs here).
10. **Eval set + BM25.** 50 templated questions generated from
    test-split documents (product + city + category from the
    title; Roman Urdu / Urdu-script templates for those
    languages), each labelled with expected doc_id and all its
    chunk ids. BM25 (k1 = 1.5, b = 0.75, standard idf) over
    title + chunk text for all kept chunks — the production
    index; the questions, not the corpus, are the held-out part.
    hit@k = an expected chunk in the top k; MRR = mean
    reciprocal rank of the first expected chunk (rank searched
    to 10, else 0).
11. **Readiness rubric.** Five components, 20 points each,
    scored before (raw corpus) and after (kept corpus):
    usable content (% ≥ 8 content tokens and junk-free),
    duplicate-free (% not exact/near duplicate or stale),
    PII-free (% with no PII pattern), metadata completeness
    (mean %), retrieval-ready (before: % of raw docs usable
    as-is — kept, PII-free, junk-free, full metadata; after: %
    of kept docs chunked with chunk metadata). Score = mean of
    the five percentages. It is a preparation checklist score,
    not a model-quality score; components that the pipeline
    fixes by construction (duplicate-free, PII-free after) are
    labelled as such by their definitions.

## 3. Results on the SAMPLE (computed)

495 raw → 465 after stub drop (−30) → 435 after stale drop
(−30) → 408 after exact dedupe (−27) → **365 kept** after near
dedupe (−43). PII redacted 143 (email 38, phone 39, cnic 32,
order_id 34) in 75 docs; junk cleaned in 80 docs. Category
inferred 41, language detected 59, owners still missing 75,
metadata 93.9% → 95.9%. Kept by language: en 318, roman_ur 32,
ur 15. Chunks 890 (2.44/doc, avg 68.9 tokens, min 21, max 80).
Splits train 294 / dev 36 / test 35, leakage 0 / 0 / 0 (doc ids / clusters / ≥0.70 pairs). BM25 on 50
templated questions: hit@1 0.82, hit@5 1.00, MRR 0.8950.
Readiness 75.5 → 99.2 (before components: usable 77.8,
duplicate-free 79.8, PII-free 84.8, metadata 93.9,
retrieval-ready 41.2; after: 100 / 100 / 100 / 95.9 / 100).

## 4. Honest limits

- Synthetic SAMPLE; defect rates are chosen, not measured.
- No embedding model or LLM was run. BM25 + templated questions
  overstate real-world retrieval: questions share vocabulary
  with source titles. Rebuild the eval set from real
  (anonymised) user questions before trusting hit@k.
- Regex PII redaction misses free-text names, addresses and
  obfuscated contacts ("zero three two one…"). Sampled human
  review is required on real data; this pack proves the
  patterned-PII layer only.
- Threshold 0.80, window 80/20 and the readiness weights are
  stated choices, not laws. The cluster table, dispositions and
  rubric definitions exist so a client can challenge them.
  Measured trade-off on this SAMPLE: 5 of 35 planted near-dup
  pairs both survive (similarity 0.73-0.78 after PII was appended
  to one side), while distinct template documents reach 0.785 —
  a lower threshold would catch the misses and merge distinct
  pages. `src/checks.py` asserts exactly this measured count.
- Category/language rules are heuristics, flagged per document.
  Urdu-script and Roman Urdu coverage in the SAMPLE is thinner
  than English (15 / 32 kept docs), mirroring many real help
  centres and limiting per-language conclusions.
- Missing owners (75) are reported, not resolved. Assigning
  accountability is an organisational act, not a data step.
