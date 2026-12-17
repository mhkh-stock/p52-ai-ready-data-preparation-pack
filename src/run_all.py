#!/usr/bin/env python3
"""Rebuild the whole P52 pack and run every check, in order.

Default rebuilds the SAMPLE data from seed 52 first -- that
OVERWRITES data/raw/*.csv, so never run the default on real
client data. For a client document export already in data/raw
(same columns as documents_SAMPLE.csv; planted-defect ledger
absent), use `python3 src/run_all.py --skip-generate`: that runs
the pipeline, database, charts and workbook only. The PDF
report and checks.py are the scored SAMPLE deliverable and are
not regenerated for a client run.

Unknown arguments are an error, never silently ignored -- a
mistyped --skip-generate must not regenerate the SAMPLE data
over a client's file.

Run: python3 src/run_all.py [--skip-generate]
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_STEPS = ["generate_data.py", "analysis.py", "build_db.py",
                "build_charts.py", "build_workbook.py",
                "build_report.py", "checks.py"]
CLIENT_STEPS = ["analysis.py", "build_db.py", "build_charts.py",
                "build_workbook.py"]


def main(argv=None):
    # allow_abbrev=False: --skip-generat must error, not be
    # accepted as an abbreviation of --skip-generate
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Rebuild the P52 pack (SAMPLE by default).")
    parser.add_argument(
        "--skip-generate", action="store_true",
        help="client mode: do not regenerate SAMPLE data; run "
             "pipeline + database + charts + workbook on the "
             "file already in data/raw")
    args = parser.parse_args(argv)
    steps = CLIENT_STEPS if args.skip_generate else SAMPLE_STEPS
    for step in steps:
        print(f"== src/{step}")
        r = subprocess.run([sys.executable, str(ROOT / "src" / step)],
                           cwd=ROOT)
        if r.returncode != 0:
            print(f"FAIL: src/{step} exited {r.returncode}",
                  file=sys.stderr)
            raise SystemExit(r.returncode)
    if args.skip_generate:
        print("P52 client rebuild complete: pipeline, database, "
              "charts and workbook regenerated. The PDF report "
              "and checks are the scored SAMPLE deliverable and "
              "were NOT regenerated.")
    else:
        print("P52 rebuild complete - all checks passed.")


if __name__ == "__main__":
    main()
