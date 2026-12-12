from __future__ import annotations

from pathlib import Path

from .loader import BUCKET_LABELS, RunData


def _fmt_bytes(val: int) -> str:
    v = float(val)
    for unit in ("B", "KB", "MB", "GB"):
        if abs(v) < 1024.0 or unit == "GB":
            return f"{int(v):,} {unit}" if unit == "B" else f"{v:,.1f} {unit}"
        v /= 1024.0
    return f"{v:,.1f} GB"


def write_markdown_summary(
    runs: list[RunData],
    charts: list[Path],
    out_dir: Path,
) -> Path:
    lines: list[str] = ["# eBPF Observer — Visual Report Summary", ""]

    lines.append("## 1. Syscall Activity Summary")
    lines.append("")
    lines.append(
        "| Workload | IPC | Role | Samples (s) | Total Syscalls | Avg/s | Peak/s | Errors | Unmatched | Start Fail |"
    )
    lines.append(
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    for r in runs:
        lines.append(
            f"| {r.workload} | {r.ipc} | {r.role} | {r.duration_sec} | "
            f"{r.total_syscalls:,} | {r.avg_syscalls_per_sec:,.1f} | "
            f"{r.peak_syscalls_per_sec:,} | {r.total_errors:,} | "
            f"{r.total_unmatched_exits:,} | {r.total_start_failures:,} |"
        )
    lines.append("")

    lines.append("## 2. Syscall Duration Distribution (%)")
    lines.append("")
    header_buckets = " | ".join(BUCKET_LABELS)
    sep_buckets = " | ".join("---:" for _ in BUCKET_LABELS)
    lines.append(f"| Workload | IPC | Role | {header_buckets} |")
    lines.append(f"| :--- | :--- | :--- | {sep_buckets} |")
    for r in runs:
        pcts = " | ".join(f"{p:.1f}%" for p in r.histogram_pct)
        lines.append(f"| {r.workload} | {r.ipc} | {r.role} | {pcts} |")
    lines.append("")

    section_num = 3
    io_runs = [r for r in runs if r.has_io_stats]
    if io_runs:
        lines.append(f"## {section_num}. I/O Activity Summary")
        lines.append("")
        lines.append(
            "| Workload | IPC | Role | Read Bytes | Write Bytes | Read Ops | Write Ops | I/O Errors |"
        )
        lines.append(
            "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |"
        )
        for r in io_runs:
            lines.append(
                f"| {r.workload} | {r.ipc} | {r.role} | "
                f"{_fmt_bytes(r.total_read_bytes)} | {_fmt_bytes(r.total_write_bytes)} | "
                f"{r.total_read_ops:,} | {r.total_write_ops:,} | {r.total_io_errors:,} |"
            )
        lines.append("")
        section_num += 1

        lines.append(f"## {section_num}. I/O Duration Distribution (%)")
        lines.append("")
        lines.append(f"| Workload | IPC | Role | {header_buckets} |")
        lines.append(f"| :--- | :--- | :--- | {sep_buckets} |")
        for r in io_runs:
            pcts = " | ".join(f"{p:.1f}%" for p in r.io_histogram_pct)
            lines.append(f"| {r.workload} | {r.ipc} | {r.role} | {pcts} |")
        lines.append("")
        section_num += 1

    lat_runs = [r for r in runs if r.has_latency_stats]
    if lat_runs:
        lines.append(f"## {section_num}. Latency Percentiles, Time Budget & Diagnosis")
        lines.append("")
        lines.append(
            "| Workload | IPC | Role | p50 (us) | p99 (us) | p99.9 (us) | Futex % | Wait % | I/O % | Invol. Switches | Worst Syscall | Diagnosis |"
        )
        lines.append(
            "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |"
        )
        for r in lat_runs:
            worst_str = (
                f"`{r.worst_syscall_name}` ({r.worst_syscall_us:,} us)"
                if r.worst_syscall_us > 0
                else "—"
            )
            lines.append(
                f"| {r.workload} | {r.ipc} | {r.role} | "
                f"{r.avg_p50_us:,.1f} | {r.avg_p99_us:,.1f} | {r.avg_p999_us:,.1f} | "
                f"{r.avg_futex_pct:.1f}% | {r.avg_wait_pct:.1f}% | {r.avg_io_pct:.1f}% | "
                f"{r.total_involuntary_switches:,} | {worst_str} | `{r.primary_diagnosis}` |"
            )
        lines.append("")
        section_num += 1

    app_runs = [r for r in runs if r.role == "consumer" and r.app_latency]
    if app_runs:
        lines.append(f"## {section_num}. Application vs. Kernel Latency Correlation")
        lines.append("")
        lines.append(
            "| Workload | IPC | Messages | App p50 (us) | App p95 (us) | App p99 (us) | App Max (us) | Kernel p99 (us) | Kernel I/O % | Diagnosis |"
        )
        lines.append(
            "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |"
        )
        for r in app_runs:
            al = r.app_latency
            assert al is not None
            lines.append(
                f"| {r.workload} | {r.ipc} | {int(al['count']):,} | "
                f"{float(al['p50_us']):,.1f} | {float(al['p95_us']):,.1f} | "
                f"{float(al['p99_us']):,.1f} | {float(al['max_us']):,.1f} | "
                f"{r.avg_p99_us:,.1f} | {r.avg_io_pct:.1f}% | `{r.primary_diagnosis}` |"
            )
        lines.append("")
        section_num += 1

    by_key = {(r.workload, r.ipc, r.role): r for r in runs}
    stress_pairs = [
        (r, by_key[(f"stress-{r.workload}", r.ipc, r.role)])
        for r in runs
        if not r.workload.startswith("stress-")
        and (f"stress-{r.workload}", r.ipc, r.role) in by_key
    ]
    if stress_pairs:
        lines.append(f"## {section_num}. Baseline vs. Stress Impact (`stress-ng --cpu 0`)")
        lines.append("")
        lines.append(
            "| Workload | IPC | Role | Avg/s (Base → Stress) | p99 us (Base → Stress) | Invol. Switches (Base → Stress) |"
        )
        lines.append(
            "| :--- | :--- | :--- | ---: | ---: | ---: |"
        )
        for b, s in stress_pairs:
            rate_pct = (
                f" ({((s.avg_syscalls_per_sec - b.avg_syscalls_per_sec) / b.avg_syscalls_per_sec * 100.0):+.1f}%)"
                if b.avg_syscalls_per_sec > 0
                else ""
            )
            lines.append(
                f"| {b.workload} | {b.ipc} | {b.role} | "
                f"{b.avg_syscalls_per_sec:,.1f} → {s.avg_syscalls_per_sec:,.1f}{rate_pct} | "
                f"{b.avg_p99_us:,.1f} → {s.avg_p99_us:,.1f} | "
                f"{b.total_involuntary_switches:,} → {s.total_involuntary_switches:,} |"
            )
        lines.append("")
        section_num += 1

    extra_keys = sorted({k for r in runs for k in r.extra_metrics})
    if extra_keys:
        lines.append(f"## {section_num}. Bonus Metrics Summary (mean / max)")
        lines.append("")
        header_extra = " | ".join(extra_keys)
        sep_extra = " | ".join("---:" for _ in extra_keys)
        lines.append(f"| Workload | IPC | Role | {header_extra} |")
        lines.append(f"| :--- | :--- | :--- | {sep_extra} |")
        for r in runs:
            cells: list[str] = []
            for k in extra_keys:
                vals = r.extra_metrics.get(k)
                if vals:
                    mean_v = sum(vals) / len(vals)
                    max_v = max(vals)
                    cells.append(f"{mean_v:,.2f} / {max_v:,.2f}")
                else:
                    cells.append("—")
            lines.append(f"| {r.workload} | {r.ipc} | {r.role} | {' | '.join(cells)} |")
        lines.append("")
        section_num += 1

    if charts:
        lines.append(f"## {section_num}. Generated Charts")
        lines.append("")
        for chart in charts:
            rel = chart.relative_to(out_dir)
            title = chart.stem.replace("_", " ")
            lines.append(f"### {title}")
            lines.append("")
            lines.append(f"![{title}]({rel.as_posix()})")
            lines.append("")

    out_path = out_dir / "summary.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
