#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

WORKLOAD_PREFIX = {
    "market-data": "md",
    "cpu-intensive": "cpuint",
    "io-intensive": "io",
}
IPC_DIR = {
    "shm": "shm",
    "unix": "unix-sock",
    "net": "net-sock",
}


def _sudo_prefix() -> list[str]:
    return [] if os.geteuid() == 0 else ["sudo"]


def _fmt_compact(val: float) -> str:
    abs_v = abs(val)
    if abs_v >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if abs_v >= 1_000:
        return f"{val / 1_000:.1f}k"
    if val == int(val):
        return f"{int(val)}"
    return f"{val:.1f}"


def parse_strace_summary(text: str) -> dict[str, Any]:
    """Parse `strace -c` summary table into total calls, errors, and top syscalls."""
    total_calls = 0
    total_errors = 0
    syscalls: list[dict[str, Any]] = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("%") or line.startswith("-"):
            continue
        parts = line.split()
        if len(parts) not in (5, 6):
            continue
        try:
            pct = float(parts[0])
            secs = float(parts[1])
            calls = int(parts[3])
            if len(parts) == 6:
                errors = int(parts[4])
                name = parts[5]
            else:
                errors = 0
                name = parts[4]
        except ValueError:
            continue

        if name == "total":
            total_calls = calls
            total_errors = errors
        else:
            syscalls.append({"name": name, "calls": calls, "errors": errors, "seconds": secs, "pct": pct})

    syscalls.sort(key=lambda x: x["calls"], reverse=True)
    return {
        "syscalls": total_calls,
        "errors": total_errors,
        "top_syscalls": syscalls[:5],
    }


def parse_observer_jsonl(path: Path) -> tuple[int, int]:
    total_calls = 0
    total_errors = 0
    if not path.is_file():
        return 0, 0
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        total_calls += int(obj.get("syscall_count", 0))
        total_errors += int(obj.get("syscall_errors", 0))
    return total_calls, total_errors


def run_once(repo_root: Path, workload: str, ipc: str, mode: str) -> dict[str, Any]:
    prefix = WORKLOAD_PREFIX[workload]
    ipc_dir = IPC_DIR[ipc]
    cwd = repo_root / workload / ipc_dir
    bin_dir = repo_root / "bazel-bin"
    prod_bin = str(bin_dir / workload / f"{prefix}-{ipc}-producer")
    cons_bin = str(bin_dir / workload / f"{prefix}-{ipc}-consumer")
    obs_bin = str(bin_dir / "observer" / "observer")

    prod: subprocess.Popen[bytes] | None = None
    cons: subprocess.Popen[bytes] | None = None
    obs: subprocess.Popen[bytes] | None = None

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        obs_file = tmp_path / "observer.json"
        strace_file = tmp_path / "strace.txt"

        try:
            prod = subprocess.Popen(
                [prod_bin], cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            time.sleep(0.5)

            t0 = time.perf_counter()
            if mode == "strace":
                cons = subprocess.Popen(
                    ["strace", "-c", "-f", "-o", str(strace_file), cons_bin],
                    cwd=cwd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                cons = subprocess.Popen(
                    [cons_bin], cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )

            if mode == "observer":
                with obs_file.open("w", encoding="utf-8") as f_out:
                    obs = subprocess.Popen(
                        _sudo_prefix() + [obs_bin, str(cons.pid)],
                        cwd=cwd,
                        stdout=f_out,
                        stderr=subprocess.DEVNULL,
                    )
                    cons.wait()
                    t1 = time.perf_counter()
                    prod.wait()
                    time.sleep(1.5)
                    obs.send_signal(signal.SIGTERM)
                    try:
                        obs.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        obs.kill()
                        obs.wait()
            else:
                cons.wait()
                t1 = time.perf_counter()
                prod.wait()
        finally:
            for p in (obs, cons, prod):
                if p is not None and p.poll() is None:
                    p.kill()
                    p.wait()

        elapsed_ms = (t1 - t0) * 1000.0
        result: dict[str, Any] = {"elapsed_ms": elapsed_ms}
        if mode == "observer":
            calls, errs = parse_observer_jsonl(obs_file)
            result["syscalls"] = calls
            result["errors"] = errs
        elif mode == "strace":
            parsed = parse_strace_summary(strace_file.read_text(encoding="utf-8") if strace_file.is_file() else "")
            result.update(parsed)
        return result


def aggregate_trials(trials: list[dict[str, Any]]) -> dict[str, Any]:
    times = [t["elapsed_ms"] for t in trials]
    agg: dict[str, Any] = {
        "mean_ms": statistics.mean(times),
        "stdev_ms": statistics.stdev(times) if len(times) > 1 else 0.0,
        "trials_ms": times,
    }
    if "syscalls" in trials[0]:
        agg["mean_syscalls"] = statistics.mean(t["syscalls"] for t in trials)
        agg["mean_errors"] = statistics.mean(t["errors"] for t in trials)
    if "top_syscalls" in trials[0]:
        agg["top_syscalls"] = trials[-1]["top_syscalls"]
    return agg


def plot_comparison(records: list[dict[str, Any]], out_dir: Path, fmt: str) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []
    labels = [f"{r['workload']}\n({r['ipc']})" for r in records]
    x = np.arange(len(records))

    # 1. Runtime & Overhead Comparison
    fig, ax = plt.subplots(figsize=(max(10, 1.8 * len(records) + 2), 5.4))
    width = 0.25
    modes = [
        ("none", "Baseline (no tracer)", "#264653"),
        ("observer", "eBPF observer", "#2a9d8f"),
        ("strace", "strace -c", "#e76f51"),
    ]
    all_max = 0.0
    for idx, (mode, label, color) in enumerate(modes):
        offset = (idx - 1) * width
        means = [r["modes"][mode]["mean_ms"] for r in records]
        stds = [r["modes"][mode]["stdev_ms"] for r in records]
        all_max = max(all_max, max((m + s for m, s in zip(means, stds)), default=0.0))

        bars = ax.bar(x + offset, means, width, yerr=stds, capsize=3, label=label, color=color)
        bar_labels: list[str] = []
        for r, m in zip(records, means):
            base = r["modes"]["none"]["mean_ms"]
            if mode == "none" or base <= 0:
                bar_labels.append(f"{m:.0f}ms")
            else:
                pct = ((m - base) / base) * 100.0
                sign = "+" if pct >= 0 else ""
                bar_labels.append(f"{m:.0f}ms\n({sign}{pct:.1f}%)")
        ax.bar_label(bars, labels=bar_labels, padding=4, fontsize=7.5)

    ax.set_xticks(x, labels)
    ax.set_ylabel("Consumer Wall-Clock Time (ms)")
    ax.set_title("Tracer Overhead Comparison: Baseline vs eBPF Observer vs strace -c")
    if all_max > 0:
        ax.set_ylim(0, all_max * 1.28)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(loc="upper left")
    fig.tight_layout()
    p1 = out_dir / f"tool_overhead_comparison.{fmt}"
    fig.savefig(p1, dpi=200)
    plt.close(fig)
    generated.append(p1)

    # 2. Syscall Count Cross-Validation (eBPF observer vs strace -c)
    fig, ax = plt.subplots(figsize=(max(9, 1.6 * len(records) + 2), 5.0))
    width = 0.34
    obs_calls = [r["modes"]["observer"].get("mean_syscalls", 0.0) for r in records]
    strace_calls = [r["modes"]["strace"].get("mean_syscalls", 0.0) for r in records]
    b1 = ax.bar(x - width / 2, obs_calls, width, label="eBPF observer", color="#2a9d8f")
    b2 = ax.bar(x + width / 2, strace_calls, width, label="strace -c", color="#e76f51")
    ax.bar_label(b1, labels=[_fmt_compact(v) for v in obs_calls], padding=4, fontsize=8, rotation=30)
    ax.bar_label(b2, labels=[_fmt_compact(v) for v in strace_calls], padding=4, fontsize=8, rotation=30)

    max_calls = max(obs_calls + strace_calls, default=0.0)
    ax.set_xticks(x, labels)
    ax.set_ylabel("Total Syscalls Counted")
    ax.set_title("Syscall Count Cross-Validation: eBPF Observer vs strace -c")
    if max_calls > 0:
        ax.set_ylim(0, max_calls * 1.25)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend()
    fig.tight_layout()
    p2 = out_dir / f"tool_syscall_validation.{fmt}"
    fig.savefig(p2, dpi=200)
    plt.close(fig)
    generated.append(p2)

    return generated


def write_markdown(records: list[dict[str, Any]], charts: list[Path], out_dir: Path) -> Path:
    lines = ["# Observer Overhead & `strace -c` Comparison", ""]
    lines.append("## 1. Runtime & Overhead Summary")
    lines.append("")
    lines.append("| Workload | IPC | Baseline (ms) | eBPF Observer (ms) | eBPF Overhead | `strace -c` (ms) | `strace` Overhead |")
    lines.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: |")
    for r in records:
        b = r["modes"]["none"]["mean_ms"]
        o = r["modes"]["observer"]["mean_ms"]
        s = r["modes"]["strace"]["mean_ms"]
        o_pct = ((o - b) / b * 100.0) if b > 0 else 0.0
        s_pct = ((s - b) / b * 100.0) if b > 0 else 0.0
        lines.append(
            f"| {r['workload']} | {r['ipc']} | {b:,.1f} | {o:,.1f} | {o_pct:+.1f}% | {s:,.1f} | {s_pct:+.1f}% |"
        )
    lines.append("")

    lines.append("## 2. Syscall Count Validation & Top Syscalls (`strace -c`)")
    lines.append("")
    lines.append("| Workload | IPC | eBPF Syscalls | `strace -c` Syscalls | Top Syscalls (`strace -c`) |")
    lines.append("| :--- | :--- | ---: | ---: | :--- |")
    for r in records:
        oc = r["modes"]["observer"].get("mean_syscalls", 0.0)
        sc = r["modes"]["strace"].get("mean_syscalls", 0.0)
        top = ", ".join(
            f"`{t['name']}` ({t['calls']:,})"
            for t in r["modes"]["strace"].get("top_syscalls", [])
        )
        lines.append(f"| {r['workload']} | {r['ipc']} | {oc:,.0f} | {sc:,.0f} | {top or '—'} |")
    lines.append("")

    lines.append("## 3. Charts")
    lines.append("")
    for chart in charts:
        rel = chart.relative_to(out_dir).as_posix()
        title = chart.stem.replace("_", " ")
        lines.append(f"![{title}]({rel})")
        lines.append("")

    md_path = out_dir / "tool_comparison.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return md_path


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="Measure eBPF observer overhead vs baseline and strace -c."
    )
    parser.add_argument(
        "--workloads",
        nargs="+",
        default=["cpu-intensive", "io-intensive"],
        choices=list(WORKLOAD_PREFIX),
    )
    parser.add_argument(
        "--ipcs",
        nargs="+",
        default=["shm", "unix", "net"],
        choices=list(IPC_DIR),
    )
    parser.add_argument("--repeats", type=int, default=3, help="Trials per mode (default: 3)")
    parser.add_argument(
        "--json",
        type=Path,
        default=repo_root / "results" / "tool_comparison.json",
        help="Path to save/load comparison JSON",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "out",
        help="Output directory for charts and Markdown summary",
    )
    parser.add_argument("--format", choices=["png", "svg"], default="png")
    parser.add_argument("--plot-only", action="store_true", help="Re-plot from existing --json file")
    args = parser.parse_args()

    if args.plot_only:
        records = json.loads(args.json.read_text(encoding="utf-8"))
    else:
        print("Building Bazel targets...")
        subprocess.run(["bazel", "build", "//..."], cwd=repo_root, check=True, stdout=subprocess.DEVNULL)
        records = []
        for workload in args.workloads:
            for ipc in args.ipcs:
                mode_results: dict[str, Any] = {}
                for mode in ("none", "observer", "strace"):
                    print(f"Running {workload}/{ipc} [{mode}] x{args.repeats}...")
                    trials = [run_once(repo_root, workload, ipc, mode) for _ in range(args.repeats)]
                    mode_results[mode] = aggregate_trials(trials)
                records.append({"workload": workload, "ipc": ipc, "modes": mode_results})

        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(records, indent=2), encoding="utf-8")

    charts = plot_comparison(records, args.out, args.format)
    md = write_markdown(records, charts, args.out)
    print(f"Wrote {args.json}, {len(charts)} chart(s), and {md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
