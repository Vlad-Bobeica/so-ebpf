#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lib.charts import generate_all_charts
from lib.loader import load_all_runs
from lib.markdown import write_markdown_summary


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Generate comparison charts and Markdown summary from observer JSONL results."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=repo_root / "results",
        help="Directory containing <workload>-<ipc>-<role>.json files (default: results/)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "out",
        help="Output directory for charts and summary.md (default: reports/out/)",
    )
    parser.add_argument("--workload", help="Filter to a single workload")
    parser.add_argument("--ipc", help="Filter to a single IPC variant (shm, unix, net)")
    parser.add_argument("--role", help="Filter to a single role (consumer, producer)")
    parser.add_argument(
        "--format",
        choices=["png", "svg"],
        default="png",
        help="Chart image format (default: png)",
    )
    parser.add_argument(
        "--log-scale",
        action="store_true",
        help="Use symmetric log y-axis on syscall bar and time-series charts",
    )
    args = parser.parse_args()

    if not args.input.is_dir():
        print(f"Input directory not found: {args.input}", file=sys.stderr)
        return 1

    runs = load_all_runs(
        args.input,
        workload=args.workload,
        ipc=args.ipc,
        role=args.role,
    )
    if not runs:
        print(f"No valid runs found in {args.input}", file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    charts = generate_all_charts(
        runs,
        args.out,
        fmt=args.format,
        log_scale=args.log_scale,
    )
    summary = write_markdown_summary(runs, charts, args.out)

    print(f"Loaded {len(runs)} run(s) from {args.input}")
    print(f"Generated {len(charts)} chart(s) and {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
