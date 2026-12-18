#!/usr/bin/env python3
"""Build outputs/ai_ready_workbook_SAMPLE.xlsx (live formulas).

Dashboard numbers are Excel formulas over the data sheets
(Funnel / PII / Readiness / Eval / CleanDocs / Chunks), never
typed values, so the workbook stays true if a sheet is edited.
src/checks.py verifies the formula cells exist and that the
values they must produce match the CSVs.

Run: python3 src/build_workbook.py   (after src/analysis.py)
"""
import csv
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
HEADER_FILL = PatternFill("solid", fgColor="0F766E")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14)
BOLD = Font(bold=True)


def read_csv(name):
    with open(OUT / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def safe_text(value):
    """A title/question starting with = + - @ would become a live
    Excel formula; prefix it so it stays text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-",
                                                "@", "\t", "\r"):
        return "'" + value
    return value


def sheet(wb, title, headers, rows, widths):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for cell in ws[1]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
    for row in rows:
        ws.append(row)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = (f"A1:{get_column_letter(len(headers))}"
                          f"{len(rows) + 1}")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    return ws


def main():
    s = json.loads((OUT / "readiness_summary.json")
                   .read_text(encoding="utf-8"))
    clean = read_csv("clean_docs_SAMPLE.csv")
    chunks = read_csv("chunks_SAMPLE.csv")
    eval_rows = read_csv("eval_questions_SAMPLE.csv")
    readiness = read_csv("readiness_SAMPLE.csv")
    wb = Workbook()

    # --- data sheets first (Dashboard formulas point at them) ---
    f = s["funnel"]
    funnel_rows = [
        ["Raw documents ingested", f["raw_docs"]],
        ["After empty/stub drop", f["after_stub_drop"]],
        ["After stale-version drop", f["after_stale_drop"]],
        ["After exact dedupe", f["after_exact_dedupe"]],
        ["Kept after near dedupe", f["after_near_dedupe_kept"]],
    ]
    ws = wb.active
    ws.title = "Funnel"
    ws.append(["Stage", "Documents", "Dropped at stage"])
    for cell in ws[1]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
    for i, (stage, n) in enumerate(funnel_rows):
        r = i + 2
        dropped = "" if i == 0 else f"=B{r - 1}-B{r}"
        ws.append([stage, n, dropped])
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 18

    pii = s["pii"]["by_type"]
    ws = sheet(wb, "PII", ["PII type", "Items redacted"],
               [[k, v] for k, v in pii.items()], [18, 16])
    total_row = len(pii) + 2
    ws.cell(row=total_row, column=1, value="Total").font = BOLD
    c = ws.cell(row=total_row, column=2,
                value=f"=SUM(B2:B{total_row - 1})")
    c.font = BOLD

    ws = sheet(wb, "Readiness",
               ["Component", "Before %", "After %", "Gain (pp)",
                "Definition"],
               [[r["component"], float(r["before_pct"]),
                 float(r["after_pct"]),
                 f"=C{i + 2}-B{i + 2}", r["definition"]]
                for i, r in enumerate(readiness)],
               [26, 12, 12, 12, 70])
    avg_row = len(readiness) + 2
    ws.cell(row=avg_row, column=1,
            value="Readiness score / 100").font = BOLD
    for col in ("B", "C"):
        c = ws.cell(row=avg_row, column=2 if col == "B" else 3,
                    value=f"=AVERAGE({col}2:{col}{avg_row - 1})")
        c.font = BOLD
        c.number_format = "0.0"

    sheet(wb, "Eval",
          ["Question ID", "Question", "Language",
           "Expected doc", "Rank of first expected",
           "Hit@1", "Hit@5", "Reciprocal rank"],
          [[r["question_id"], safe_text(r["question"]), r["language"],
            r["expected_doc_id"],
            int(r["rank_of_first_expected"]),
            int(r["hit_at_1"]), int(r["hit_at_5"]),
            float(r["reciprocal_rank"])] for r in eval_rows],
          [12, 64, 12, 14, 20, 9, 9, 16])

    sheet(wb, "CleanDocs",
          ["Doc ID", "Title", "Category", "Language", "Owner",
           "Split", "Metadata %", "Chunks"],
          [[r["doc_id"], safe_text(r["title"]), r["category"],
            r["language"], safe_text(r["owner"]), r["split"],
            float(r["metadata_score_pct"]),
            int(r["chunk_count"])] for r in clean],
          [12, 58, 20, 12, 18, 10, 12, 10])

    sheet(wb, "Chunks",
          ["Chunk ID", "Doc ID", "Category", "Language",
           "Tokens", "Chars"],
          [[r["chunk_id"], r["doc_id"], r["category"],
            r["language"], int(r["token_count"]),
            int(r["char_count"])] for r in chunks],
          [18, 12, 20, 12, 10, 10])

    # --- Dashboard (all values are live formulas) ---
    dash = wb.create_sheet("Dashboard", 0)
    dash.column_dimensions["A"].width = 44
    dash.column_dimensions["B"].width = 18
    dash.column_dimensions["C"].width = 72
    dash["A1"] = ("P52 AI-Ready Data Preparation Pack — SAMPLE "
                  "dashboard")
    dash["A1"].font = TITLE_FONT
    dash["A2"] = ("Gujranwala HomeCart Online is fictional; all "
                  "data is synthetic SAMPLE data. No embedding "
                  "model or LLM was run — retrieval numbers are "
                  "a plain BM25 baseline on templated questions.")
    dash["A2"].alignment = Alignment(wrap_text=True)
    dash.row_dimensions[2].height = 42
    n_eval = len(eval_rows) + 1
    n_clean = len(clean) + 1
    n_chunks = len(chunks) + 1
    lines = [
        ("Raw documents ingested", "=Funnel!B2", "0",
         "Messy SAMPLE knowledge base (help articles, FAQs, "
         "macros, policy docs)"),
        ("Documents kept (AI-ready corpus)", "=Funnel!B6", "0",
         "After stub, stale-version, exact and near dedupe"),
        ("Documents dropped in total", "=B4-B5", "0",
         "See Funnel sheet for the stage-by-stage drop"),
        ("PII items redacted", f"=PII!B{total_row}", "0",
         "Emails, phones, CNIC-like numbers, order ids "
         "(planted SAMPLE values)"),
        ("Chunks produced", f"=COUNTA(Chunks!A2:A{n_chunks})",
         "0", "80-token window, 20-token overlap"),
        ("Average chunk tokens",
         f"=AVERAGE(Chunks!E2:E{n_chunks})", "0.0",
         "Whitespace tokens; final chunk of a doc may be short"),
        ("Train documents",
         f'=COUNTIF(CleanDocs!F2:F{n_clean},"train")', "0",
         "Document/cluster-level split, leakage-checked"),
        ("Dev documents",
         f'=COUNTIF(CleanDocs!F2:F{n_clean},"dev")', "0", ""),
        ("Test documents",
         f'=COUNTIF(CleanDocs!F2:F{n_clean},"test")', "0",
         "Eval questions are drawn from test-split docs"),
        ("Mean metadata completeness % (kept)",
         f"=AVERAGE(CleanDocs!G2:G{n_clean})", "0.0",
         "Owner is never invented; missing owners cap this"),
        ("Kept docs still missing an owner",
         f"=COUNTBLANK(CleanDocs!E2:E{n_clean})", "0",
         "Human follow-up list (see SQL Q11)"),
        ("Readiness score before / 100",
         f"=Readiness!B{avg_row}", "0.0",
         "5-component rubric, docs/method.md"),
        ("Readiness score after / 100",
         f"=Readiness!C{avg_row}", "0.0", ""),
        ("Eval questions (templated)",
         f"=COUNTA(Eval!A2:A{n_eval})", "0",
         "Question -> expected doc/chunks, labelled"),
        ("BM25 hit@1", f"=AVERAGE(Eval!F2:F{n_eval})", "0.0000",
         "Lexical baseline only; easier than real questions"),
        ("BM25 hit@5", f"=AVERAGE(Eval!G2:G{n_eval})", "0.0000",
         ""),
        ("BM25 MRR", f"=AVERAGE(Eval!H2:H{n_eval})", "0.0000",
         "Mean reciprocal rank of first expected chunk"),
    ]
    r = 4
    for label, formula, fmt, note in lines:
        dash.cell(row=r, column=1, value=label).font = BOLD
        c = dash.cell(row=r, column=2, value=formula)
        c.number_format = fmt
        dash.cell(row=r, column=3, value=note).alignment = \
            Alignment(wrap_text=True)
        r += 1
    dash.cell(row=r + 1, column=1,
              value="How to read this workbook").font = BOLD
    dash.cell(row=r + 2, column=1, value=(
        "Every Dashboard number is a live formula over the "
        "Funnel / PII / Readiness / Eval / CleanDocs / Chunks "
        "sheets. Full chunk text and clean document text are in "
        "outputs/chunks_SAMPLE.csv and "
        "outputs/clean_docs_SAMPLE.csv; method and honest "
        "limits are in docs/method.md.")).alignment = \
        Alignment(wrap_text=True)
    dash.merge_cells(start_row=r + 2, start_column=1,
                    end_row=r + 4, end_column=3)

    path = OUT / "ai_ready_workbook_SAMPLE.xlsx"
    wb.save(path)
    print(f"wrote outputs/{path.name} "
          f"({len(wb.sheetnames)} sheets, Dashboard formulas "
          f"live)")


if __name__ == "__main__":
    main()
