#!/usr/bin/env python3
"""Build outputs/ai_ready_report_SAMPLE.pdf (reportlab).

Run: python3 src/build_report.py  (after analysis + charts)
"""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"


def table(data, widths):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f1f5f9")]),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def main():
    s = json.loads((OUT / "readiness_summary.json")
                   .read_text(encoding="utf-8"))
    f, ev, rd = s["funnel"], s["eval_bm25_baseline"], s["readiness"]
    styles = getSampleStyleSheet()
    h1, h2, body = styles["Title"], styles["Heading2"], \
        styles["BodyText"]
    body.spaceAfter = 6
    story = [
        Paragraph("P52 — AI-Ready Data Preparation Pack", h1),
        Paragraph("From a messy support knowledge base to a "
                  "clean, deduplicated, redacted, chunked and "
                  "evaluated corpus", styles["Heading3"]),
        Spacer(1, 4 * mm),
        Paragraph(
            "<b>SAMPLE delivery.</b> Gujranwala HomeCart Online "
            "is a fictional Pakistani e-commerce company and "
            f"all {f['raw_docs']} documents are synthetic "
            "(seed 52), with defects planted on purpose: exact "
            "and near duplicates, stale versions, empty stubs, "
            "HTML/encoding junk, missing metadata and invented "
            "PII (emails, phone numbers, CNIC-like numbers, "
            "order ids). Nothing here is real client work. "
            "<b>No embedding model and no LLM was run</b> — the "
            "retrieval numbers are a plain BM25 lexical "
            "baseline, stated so a client can see the floor "
            "before paying for any AI system.", body),
        Paragraph("What was done", h2),
        Paragraph(
            "Ingest, clean/normalise (HTML, entities, mojibake, "
            "whitespace), redact PII with counts by type, drop "
            "empty/stub documents and stale older versions, "
            "exact dedupe by normalised-text hash, near dedupe "
            "by word 3-gram shingle Jaccard at threshold "
            f"{s['near_dedupe']['threshold']:.2f}, repair "
            "metadata (language detected, category inferred, "
            "owner never invented), chunk at "
            f"{s['chunks']['window_tokens']} tokens with "
            f"{s['chunks']['overlap_tokens']} overlap, split "
            "train/dev/test at document/cluster level with a "
            "leakage check, and score a labelled eval set with "
            "BM25. Full spec: docs/method.md.", body),
        Paragraph("Corpus funnel", h2),
        table([["Stage", "Documents", "Dropped"],
               ["Raw documents ingested", f["raw_docs"], "—"],
               ["After empty/stub drop", f["after_stub_drop"],
                s["dropped"]["empty_or_stub"]],
               ["After stale-version drop",
                f["after_stale_drop"],
                s["dropped"]["stale_version"]],
               ["After exact dedupe", f["after_exact_dedupe"],
                s["dropped"]["exact_duplicate"]],
               ["Kept after near dedupe",
                f["after_near_dedupe_kept"],
                s["dropped"]["near_duplicate"]]],
              [80 * mm, 35 * mm, 35 * mm]),
        Spacer(1, 3 * mm),
        Image(str(OUT / "corpus_funnel.png"), width=160 * mm,
              height=84 * mm),
        Paragraph("PII redaction", h2),
        Paragraph(
            f"{s['pii']['total_redacted']} planted PII items "
            f"redacted across {s['pii']['docs_with_pii']} "
            "documents, before any document was dropped, so "
            "duplicates and stubs cannot leak PII into the "
            "kept corpus. Findings store masked previews only; "
            "the raw values are never written to the findings "
            "table. A regex sweep of the clean corpus and "
            "chunks in src/checks.py must find zero PII "
            "patterns.", body),
        table([["PII type", "Items redacted"]] +
              [[k, v] for k, v in s["pii"]["by_type"].items()],
              [80 * mm, 40 * mm]),
        Paragraph("Metadata, chunks and splits", h2),
        Paragraph(
            f"Category inferred for "
            f"{s['metadata']['inferred_category']} kept docs, "
            f"language detected for "
            f"{s['metadata']['detected_language']}; "
            f"{s['metadata']['owner_missing_kept']} kept docs "
            "still have no owner — that is a human follow-up, "
            "not something to invent. Mean metadata "
            f"completeness {s['metadata']['mean_score_before_pct']}%"
            f" -> {s['metadata']['mean_score_after_pct']}%. "
            f"{s['chunks']['total']} chunks "
            f"({s['chunks']['avg_per_doc']} per doc, average "
            f"{s['chunks']['avg_tokens']} tokens), each carrying "
            "doc_id, chunk_index, category, language and "
            "char/token counts. Splits: "
            f"train {s['splits_kept_docs']['train']}, dev "
            f"{s['splits_kept_docs']['dev']}, test "
            f"{s['splits_kept_docs']['test']}; leakage check: "
            f"{s['leakage']['doc_ids_crossing_splits']} doc ids, "
            f"{s['leakage']['clusters_crossing_splits']} "
            "near-dup clusters and "
            f"{s['leakage']['near_pairs_ge_0.70_crossing_splits']} "
            "near-copy pairs (similarity >= 0.70) cross splits.",
            body),
        Paragraph("Retrieval baseline (BM25, honest floor)", h2),
        Paragraph(
            f"{ev['questions']} templated questions drawn from "
            "test-split documents, each labelled with the "
            "expected document and chunk ids. BM25 over "
            f"title + chunk text: hit@1 {ev['hit_at_1']:.4f}, "
            f"hit@5 {ev['hit_at_5']:.4f}, MRR {ev['mrr']:.4f}. "
            "Templated questions share vocabulary with their "
            "source documents, so they are easier than real "
            "user questions — treat this as a sanity floor and "
            "a regression test for future corpus changes, not "
            "as a promise about any chatbot. On a real "
            "deployment the eval set should be rebuilt from "
            "real (anonymised) support questions.", body),
        Image(str(OUT / "chunk_lengths.png"), width=160 * mm,
              height=84 * mm),
        Paragraph("Readiness score", h2),
        Paragraph(
            "Five components, 20 points each (usable content, "
            "duplicate-free, PII-free, metadata completeness, "
            "retrieval-ready; definitions in docs/method.md). "
            f"Score {rd['before_score']} -> "
            f"{rd['after_score']} / 100. The after score is "
            "capped below 100 by the missing owners, on "
            "purpose: the rubric must not reward inventing "
            "metadata.", body),
        table([["Component", "Before %", "After %"]] +
              [[k.replace("_", " "), rd["before"][k],
                rd["after"][k]] for k in rd["before"]],
              [70 * mm, 35 * mm, 35 * mm]),
        Spacer(1, 3 * mm),
        Image(str(OUT / "readiness_before_after.png"),
              width=160 * mm, height=88 * mm),
        Paragraph("Honest limits and next steps", h2),
        Paragraph(
            "Synthetic SAMPLE corpus; planted-defect rates are "
            "chosen, not measured from a real knowledge base. "
            "Near-dedupe threshold 0.80 is a stated choice — "
            "lower it and distinct-but-similar policy pages "
            "start merging; raise it and light edits survive. "
            "Category inference is keyword rules, language "
            "detection is script/stopword rules; both are "
            "flagged per document so a human can audit them. "
            "Regex PII redaction catches patterned PII "
            "(emails, phones, CNIC-like, order ids), not "
            "free-text names or addresses — a real deployment "
            "needs a sampled human review. Next steps on real "
            "data: connect the source system, rebuild the eval "
            "set from real questions, assign the missing "
            "owners, then — only then — embed the chunks with "
            "the client's chosen model and re-score hit@k/MRR "
            "against this BM25 floor.", body),
    ]
    path = OUT / "ai_ready_report_SAMPLE.pdf"
    SimpleDocTemplate(str(path), pagesize=A4,
                      title="P52 AI-Ready Data Preparation "
                            "Pack (SAMPLE)",
                      author="Muhammad Hashir").build(story)
    print(f"wrote outputs/{path.name}")


if __name__ == "__main__":
    main()
