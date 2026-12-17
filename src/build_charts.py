#!/usr/bin/env python3
"""Build the 4 P52 charts (PNG, SAMPLE) from the summary + CSVs.

Run: python3 src/build_charts.py   (after src/analysis.py)
"""
import csv
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
TEAL, AMBER, GREY, RED = "#0f766e", "#d97706", "#64748b", "#b91c1c"
plt.rcParams.update({"font.size": 10, "axes.titlesize": 12,
                     "figure.dpi": 150})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name)
    plt.close(fig)
    print(f"wrote outputs/{name}")


def main():
    s = json.loads((OUT / "readiness_summary.json")
                   .read_text(encoding="utf-8"))

    # 1. funnel
    f = s["funnel"]
    labels = ["Raw docs", "After stub\ndrop", "After stale\nversion drop",
              "After exact\ndedupe", "Kept after\nnear dedupe"]
    values = [f["raw_docs"], f["after_stub_drop"],
              f["after_stale_drop"], f["after_exact_dedupe"],
              f["after_near_dedupe_kept"]]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    bars = ax.bar(labels, values,
                  color=[GREY, GREY, GREY, AMBER, TEAL])
    for b, v in zip(bars, values):
        ax.text(b.get_x() + b.get_width() / 2, v + 8, str(v),
                ha="center", fontweight="bold")
    ax.set_ylim(0, max(values) * 1.15)
    ax.set_ylabel("Documents")
    ax.set_title("P52 SAMPLE corpus funnel: messy KB -> AI-ready "
                 "corpus")
    save(fig, "corpus_funnel.png")

    # 2. PII by type
    by_type = s["pii"]["by_type"]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    bars = ax.bar(list(by_type), list(by_type.values()),
                  color=RED)
    for b, v in zip(bars, by_type.values()):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.6, str(v),
                ha="center", fontweight="bold")
    ax.set_ylim(0, max(by_type.values()) * 1.2)
    ax.set_ylabel("Items redacted")
    ax.set_title(f"Planted SAMPLE PII redacted by type "
                 f"(total {s['pii']['total_redacted']} in "
                 f"{s['pii']['docs_with_pii']} docs)")
    save(fig, "pii_by_type.png")

    # 3. readiness before/after
    before, after = s["readiness"]["before"], s["readiness"]["after"]
    names = [k.replace("_", " ") for k in before]
    y = range(len(names))
    fig, ax = plt.subplots(figsize=(8, 4.4))
    ax.barh([i + 0.2 for i in y], list(before.values()),
            height=0.4, color=GREY, label="Before")
    ax.barh([i - 0.2 for i in y], list(after.values()),
            height=0.4, color=TEAL, label="After")
    ax.set_yticks(list(y), names)
    ax.invert_yaxis()
    ax.set_xlim(0, 108)
    ax.set_xlabel("% (each component is 20 of 100 points)")
    ax.set_title(f"Readiness rubric: {s['readiness']['before_score']}"
                 f" -> {s['readiness']['after_score']} / 100 "
                 f"(SAMPLE)")
    ax.legend()
    save(fig, "readiness_before_after.png")

    # 4. chunk token-length histogram + eval baseline inset text
    with open(OUT / "chunks_SAMPLE.csv", newline="",
              encoding="utf-8") as fh:
        lengths = [int(r["token_count"])
                   for r in csv.DictReader(fh)]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.hist(lengths, bins=range(0, 91, 10), color=TEAL,
            edgecolor="white")
    ax.axvline(s["chunks"]["window_tokens"], color=AMBER,
               linestyle="--",
               label=f"window {s['chunks']['window_tokens']} "
                     f"tokens, overlap "
                     f"{s['chunks']['overlap_tokens']}")
    ax.set_xlabel("Chunk length (whitespace tokens)")
    ax.set_ylabel("Chunks")
    ev = s["eval_bm25_baseline"]
    ax.set_title(f"{s['chunks']['total']} chunks from "
                 f"{f['after_near_dedupe_kept']} docs; BM25 "
                 f"baseline hit@1 {ev['hit_at_1']:.2f}, "
                 f"hit@5 {ev['hit_at_5']:.2f}, "
                 f"MRR {ev['mrr']:.3f} ({ev['questions']} "
                 f"templated questions)")
    ax.legend()
    save(fig, "chunk_lengths.png")


if __name__ == "__main__":
    main()
