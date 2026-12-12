#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np

LATENCY_RE = re.compile(r"\[latency:\s*(-?\d+)\s*ns\]")


def summarize_updates_log(log_path: Path) -> dict[str, Any] | None:
    values_ns: list[int] = []
    with log_path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            m = LATENCY_RE.search(line)
            if m:
                val = int(m.group(1))
                if val >= 0:
                    values_ns.append(val)

    if not values_ns:
        return None

    arr_us = np.array(values_ns, dtype=np.float64) / 1000.0
    return {
        "count": int(arr_us.size),
        "mean_us": round(float(np.mean(arr_us)), 2),
        "p50_us": round(float(np.percentile(arr_us, 50)), 2),
        "p95_us": round(float(np.percentile(arr_us, 95)), 2),
        "p99_us": round(float(np.percentile(arr_us, 99)), 2),
        "max_us": round(float(np.max(arr_us)), 2),
    }


def load_app_latencies(input_dir: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Load results/app_latency-<workload>-<ipc>.json keyed by (workload, ipc)."""
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for path in sorted(input_dir.glob("app_latency-*.json")):
        stem = path.stem.removeprefix("app_latency-")
        parts = stem.rsplit("-", 1)
        if len(parts) != 2:
            continue
        workload, ipc = parts
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("count", 0) > 0:
            result[(workload, ipc)] = data
    return result


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: app_latency.py <updates.log> <out.json>", file=sys.stderr)
        return 1
    summary = summarize_updates_log(Path(sys.argv[1]))
    if summary is None:
        return 0
    out_path = Path(sys.argv[2])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
