from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .loader import BUCKET_LABELS, IPC_ORDER, WORKLOAD_ORDER, RunData

IPC_COLORS = {
    "shm": "#2a9d8f",
    "unix": "#e9c46a",
    "net": "#e76f51",
    "iovec": "#457b9d",
}
BUCKET_COLORS = ["#264653", "#2a9d8f", "#e9c46a", "#f4a261", "#e76f51"]


def _ordered(values: set[str], preferred: list[str]) -> list[str]:
    known = [v for v in preferred if v in values]
    extra = sorted(v for v in values if v not in preferred)
    return known + extra


def _save(fig: plt.Figure, out_path: Path, rect: tuple[float, float, float, float] | None = None) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if rect is not None:
        fig.tight_layout(rect=rect)
    else:
        fig.tight_layout()
    fig.savefig(out_path, dpi=200)
    plt.close(fig)
    return out_path


def _fmt_compact(val: float) -> str:
    abs_v = abs(val)
    if abs_v >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if abs_v >= 1_000:
        return f"{val / 1_000:.1f}k"
    if val == int(val):
        return f"{int(val)}"
    return f"{val:.1f}"


def _fmt_bytes(val: float) -> str:
    abs_v = abs(val)
    for unit in ("B", "KB", "MB", "GB"):
        if abs_v < 1024.0 or unit == "GB":
            return f"{int(val)}{unit}" if unit == "B" else f"{val:.1f}{unit}"
        val /= 1024.0
        abs_v /= 1024.0
    return f"{val:.1f}GB"


def _fmt_us(val: float) -> str:
    if val >= 1_000_000:
        return f"{val / 1_000_000:.2f}s"
    if val >= 1_000:
        return f"{val / 1_000:.1f}ms"
    return f"{val:.0f}us"


def _apply_y_scale(ax: plt.Axes, values: list[float], log_scale: bool) -> None:
    max_v = max(values, default=0)
    if log_scale and max_v > 0:
        ax.set_yscale("symlog", linthresh=1)
        ax.set_ylim(bottom=0, top=max_v * 12)
    elif max_v > 0:
        ax.set_ylim(bottom=0, top=max_v * 1.28)


def plot_ipc_syscalls(
    runs: list[RunData],
    role: str,
    out_dir: Path,
    fmt: str,
    log_scale: bool = False,
) -> Path | None:
    role_runs = [r for r in runs if r.role == role]
    if not role_runs:
        return None

    workloads = _ordered({r.workload for r in role_runs}, WORKLOAD_ORDER)
    ipcs = _ordered({r.ipc for r in role_runs}, IPC_ORDER)
    lookup = {(r.workload, r.ipc): r for r in role_runs}

    x = np.arange(len(workloads))
    width = 0.72 / max(len(ipcs), 1)

    fig, (ax_tot, ax_avg) = plt.subplots(1, 2, figsize=(14, 5.4))
    all_totals: list[float] = []
    all_avgs: list[float] = []

    for idx, ipc in enumerate(ipcs):
        offset = (idx - (len(ipcs) - 1) / 2) * width
        color = IPC_COLORS.get(ipc, None)

        totals = [
            lookup[(w, ipc)].total_syscalls if (w, ipc) in lookup else 0
            for w in workloads
        ]
        avgs = [
            lookup[(w, ipc)].avg_syscalls_per_sec if (w, ipc) in lookup else 0.0
            for w in workloads
        ]
        all_totals.extend(totals)
        all_avgs.extend(avgs)

        bars_tot = ax_tot.bar(x + offset, totals, width, label=ipc, color=color)
        bars_avg = ax_avg.bar(x + offset, avgs, width, label=ipc, color=color)

        ax_tot.bar_label(
            bars_tot,
            labels=[_fmt_compact(v) for v in totals],
            padding=4,
            fontsize=8,
            rotation=35,
        )
        ax_avg.bar_label(
            bars_avg,
            labels=[_fmt_compact(v) for v in avgs],
            padding=4,
            fontsize=8,
            rotation=35,
        )

    scale_suffix = " [log]" if log_scale else ""
    for ax, title, ylabel, vals in [
        (ax_tot, f"Total Syscalls by IPC ({role}){scale_suffix}", "Total Syscalls", all_totals),
        (ax_avg, f"Avg Syscalls / sec by IPC ({role}){scale_suffix}", "Syscalls / sec", all_avgs),
    ]:
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_xticks(x, workloads)
        _apply_y_scale(ax, vals, log_scale)
        ax.grid(axis="y", linestyle="--", alpha=0.4)

    handles, labels = ax_tot.get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        title="IPC",
        loc="upper center",
        ncol=len(ipcs),
        bbox_to_anchor=(0.5, 0.99),
    )

    return _save(fig, out_dir / f"ipc_syscalls_{role}.{fmt}", rect=(0.0, 0.0, 1.0, 0.87))


def plot_histogram_overview(runs: list[RunData], role: str, out_dir: Path, fmt: str) -> Path | None:
    role_runs = [r for r in runs if r.role == role]
    if not role_runs:
        return None

    labels = [f"{r.workload}\n({r.ipc})" for r in role_runs]
    y = np.arange(len(role_runs))

    fig, ax = plt.subplots(figsize=(10, max(3.5, 0.65 * len(role_runs) + 1.5)))
    left = np.zeros(len(role_runs))

    for b_idx, b_label in enumerate(BUCKET_LABELS):
        vals = np.array([r.histogram_pct[b_idx] for r in role_runs])
        ax.barh(y, vals, left=left, label=b_label, color=BUCKET_COLORS[b_idx])
        left += vals

    for row_idx, r in enumerate(role_runs):
        if sum(r.histogram_totals) == 0:
            ax.text(
                2.0,
                row_idx,
                "no syscalls captured",
                va="center",
                fontsize=8,
                style="italic",
                color="#666666",
            )

    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Percentage of Completed Syscalls (%)")
    ax.set_title(f"Syscall Duration Distribution Across Workloads & IPC ({role})")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    ax.legend(title="Duration Bucket", bbox_to_anchor=(1.02, 1), loc="upper left")

    return _save(fig, out_dir / f"histogram_overview_{role}.{fmt}")


def plot_workload_histograms(runs: list[RunData], role: str, out_dir: Path, fmt: str) -> list[Path]:
    generated: list[Path] = []
    by_workload: dict[str, list[RunData]] = defaultdict(list)
    for r in runs:
        if r.role == role:
            by_workload[r.workload].append(r)

    for workload, w_runs in by_workload.items():
        x = np.arange(len(BUCKET_LABELS))
        width = 0.8 / max(len(w_runs), 1)
        fig, ax = plt.subplots(figsize=(9, 4.5))

        if all(sum(r.histogram_totals) == 0 for r in w_runs):
            ax.text(
                0.5,
                0.5,
                "No syscalls captured\n(process exited before observer attached)",
                transform=ax.transAxes,
                ha="center",
                va="center",
                fontsize=11,
                style="italic",
                color="#666666",
            )
        else:
            for idx, r in enumerate(w_runs):
                offset = (idx - (len(w_runs) - 1) / 2) * width
                bars = ax.bar(
                    x + offset,
                    r.histogram_pct,
                    width,
                    label=r.ipc,
                    color=IPC_COLORS.get(r.ipc, None),
                )
                lbls = [f"{v:.1f}%" if v > 0 else "" for v in r.histogram_pct]
                ax.bar_label(bars, labels=lbls, padding=2, fontsize=7)
            ax.legend(title="IPC")

        ax.set_xticks(x, BUCKET_LABELS)
        ax.set_ylabel("Share of Syscalls (%)")
        ax.set_title(f"{workload} — Syscall Duration Histogram ({role})")
        ax.set_ylim(0, 110)
        ax.grid(axis="y", linestyle="--", alpha=0.4)

        generated.append(_save(fig, out_dir / f"histogram_{workload}_{role}.{fmt}"))
    return generated


def plot_timeseries(
    runs: list[RunData],
    role: str,
    out_dir: Path,
    fmt: str,
    log_scale: bool = False,
) -> list[Path]:
    generated: list[Path] = []
    by_workload: dict[str, list[RunData]] = defaultdict(list)
    for r in runs:
        if r.role == role:
            by_workload[r.workload].append(r)

    scale_suffix = " [log]" if log_scale else ""
    for workload, w_runs in by_workload.items():
        fig, ax = plt.subplots(figsize=(9, 4.2))
        all_vals: list[float] = []
        max_t = 0
        for r in w_runs:
            all_vals.extend(r.syscalls_per_sec)
            if r.elapsed_sec:
                max_t = max(max_t, max(r.elapsed_sec))
            single_point = len(r.elapsed_sec) == 1
            ax.plot(
                r.elapsed_sec,
                r.syscalls_per_sec,
                marker="o",
                markersize=6 if single_point else 3,
                linewidth=1.8,
                label=r.ipc,
                color=IPC_COLORS.get(r.ipc, None),
            )
        if max_t == 0:
            ax.set_xlim(-0.5, 1.5)
            ax.set_xticks([0, 1])
        if not any(v > 0 for v in all_vals):
            ax.set_ylim(0, 10)
            ax.text(
                0.5,
                0.5,
                "0 syscalls captured",
                transform=ax.transAxes,
                ha="center",
                va="center",
                fontsize=11,
                style="italic",
                color="#666666",
            )
        ax.set_xlabel("Elapsed Time (s)")
        ax.set_ylabel("Syscalls / sec")
        ax.set_title(f"{workload} — Syscalls Over Time ({role}){scale_suffix}")
        _apply_y_scale(ax, all_vals, log_scale)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(title="IPC")

        generated.append(_save(fig, out_dir / f"timeseries_{workload}_{role}.{fmt}"))
    return generated


def _plot_paired_ipc_bars(
    runs: list[RunData],
    role: str,
    out_path: Path,
    left_title: str,
    left_ylabel: str,
    left_getter,
    right_title: str,
    right_ylabel: str,
    right_getter,
    formatter,
    log_scale: bool,
) -> Path | None:
    role_runs = [r for r in runs if r.role == role and r.has_io_stats]
    if not role_runs:
        return None

    workloads = _ordered({r.workload for r in role_runs}, WORKLOAD_ORDER)
    ipcs = _ordered({r.ipc for r in role_runs}, IPC_ORDER)
    lookup = {(r.workload, r.ipc): r for r in role_runs}

    x = np.arange(len(workloads))
    width = 0.72 / max(len(ipcs), 1)
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(14, 5.4))
    all_l: list[float] = []
    all_r: list[float] = []

    for idx, ipc in enumerate(ipcs):
        offset = (idx - (len(ipcs) - 1) / 2) * width
        color = IPC_COLORS.get(ipc, None)
        l_vals = [left_getter(lookup[(w, ipc)]) if (w, ipc) in lookup else 0 for w in workloads]
        r_vals = [right_getter(lookup[(w, ipc)]) if (w, ipc) in lookup else 0 for w in workloads]
        all_l.extend(l_vals)
        all_r.extend(r_vals)

        b_l = ax_l.bar(x + offset, l_vals, width, label=ipc, color=color)
        b_r = ax_r.bar(x + offset, r_vals, width, label=ipc, color=color)
        ax_l.bar_label(b_l, labels=[formatter(v) for v in l_vals], padding=4, fontsize=8, rotation=35)
        ax_r.bar_label(b_r, labels=[formatter(v) for v in r_vals], padding=4, fontsize=8, rotation=35)

    scale_suffix = " [log]" if log_scale else ""
    for ax, title, ylabel, vals in [
        (ax_l, f"{left_title} ({role}){scale_suffix}", left_ylabel, all_l),
        (ax_r, f"{right_title} ({role}){scale_suffix}", right_ylabel, all_r),
    ]:
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_xticks(x, workloads)
        _apply_y_scale(ax, vals, log_scale)
        ax.grid(axis="y", linestyle="--", alpha=0.4)

    handles, labels = ax_l.get_legend_handles_labels()
    fig.legend(handles, labels, title="IPC", loc="upper center", ncol=len(ipcs), bbox_to_anchor=(0.5, 0.99))
    return _save(fig, out_path, rect=(0.0, 0.0, 1.0, 0.87))


def plot_io_charts(
    runs: list[RunData],
    role: str,
    out_dir: Path,
    fmt: str,
    log_scale: bool = False,
) -> list[Path]:
    role_runs = [r for r in runs if r.role == role and r.has_io_stats]
    if not role_runs:
        return []

    generated: list[Path] = []
    for maybe in [
        _plot_paired_ipc_bars(
            runs,
            role,
            out_dir / f"io_bytes_{role}.{fmt}",
            "Total Read Bytes by IPC",
            "Bytes Read",
            lambda r: r.total_read_bytes,
            "Total Write Bytes by IPC",
            "Bytes Written",
            lambda r: r.total_write_bytes,
            _fmt_bytes,
            log_scale,
        ),
        _plot_paired_ipc_bars(
            runs,
            role,
            out_dir / f"io_ops_{role}.{fmt}",
            "Total Read Operations by IPC",
            "Read Ops",
            lambda r: r.total_read_ops,
            "Total Write Operations by IPC",
            "Write Ops",
            lambda r: r.total_write_ops,
            _fmt_compact,
            log_scale,
        ),
    ]:
        if maybe is not None:
            generated.append(maybe)

    # 100% stacked horizontal I/O duration histogram overview
    labels = [f"{r.workload}\n({r.ipc})" for r in role_runs]
    y = np.arange(len(role_runs))
    fig, ax = plt.subplots(figsize=(10, max(3.5, 0.65 * len(role_runs) + 1.5)))
    left = np.zeros(len(role_runs))
    for b_idx, b_label in enumerate(BUCKET_LABELS):
        vals = np.array([r.io_histogram_pct[b_idx] for r in role_runs])
        ax.barh(y, vals, left=left, label=b_label, color=BUCKET_COLORS[b_idx])
        left += vals
    for row_idx, r in enumerate(role_runs):
        if sum(r.io_histogram_totals) == 0:
            ax.text(
                2.0,
                row_idx,
                "no I/O syscalls captured",
                va="center",
                fontsize=8,
                style="italic",
                color="#666666",
            )
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Percentage of Completed I/O Syscalls (%)")
    ax.set_title(f"I/O Syscall Duration Distribution Across Workloads & IPC ({role})")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    ax.legend(title="Duration Bucket", bbox_to_anchor=(1.02, 1), loc="upper left")
    generated.append(_save(fig, out_dir / f"io_histogram_overview_{role}.{fmt}"))

    return generated


def plot_latency_charts(
    runs: list[RunData],
    role: str,
    out_dir: Path,
    fmt: str,
    log_scale: bool = False,
) -> list[Path]:
    role_runs = [r for r in runs if r.role == role and r.has_latency_stats]
    if not role_runs:
        return []

    generated: list[Path] = []
    labels = [f"{r.workload}\n({r.ipc})" for r in role_runs]
    x = np.arange(len(role_runs))
    scale_suffix = " [log]" if log_scale else ""

    # 1. Latency Percentiles (p50, p99, p99.9)
    fig, ax = plt.subplots(figsize=(max(10, 1.5 * len(role_runs) + 2), 5.2))
    width = 0.25
    p_series = [
        ("p50", [r.avg_p50_us for r in role_runs], "#2a9d8f"),
        ("p99", [r.avg_p99_us for r in role_runs], "#f4a261"),
        ("p99.9", [r.avg_p999_us for r in role_runs], "#e76f51"),
    ]
    all_p: list[float] = []
    for idx, (name, vals, color) in enumerate(p_series):
        all_p.extend(vals)
        bars = ax.bar(x + (idx - 1) * width, vals, width, label=name, color=color)
        ax.bar_label(
            bars,
            labels=[_fmt_us(v) if v > 0 else "0" for v in vals],
            padding=4,
            fontsize=7.5,
            rotation=35,
        )
    ax.set_xticks(x, labels, fontsize=8)
    ax.set_ylabel("Latency (us)")
    ax.set_title(f"Syscall Latency Percentiles (p50 / p99 / p99.9) ({role}){scale_suffix}")
    _apply_y_scale(ax, all_p, log_scale)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(title="Percentile")
    generated.append(_save(fig, out_dir / f"latency_percentiles_{role}.{fmt}"))

    # 2. Time Budget Breakdown (Futex / Wait / I/O / Other)
    y = np.arange(len(role_runs))
    fig, ax = plt.subplots(figsize=(11, max(3.5, 0.65 * len(role_runs) + 1.5)))
    left = np.zeros(len(role_runs))
    budget_parts = [
        ("Futex", [r.avg_futex_pct for r in role_runs], "#e76f51"),
        ("Wait", [r.avg_wait_pct for r in role_runs], "#f4a261"),
        ("I/O", [r.avg_io_pct for r in role_runs], "#2a9d8f"),
        ("Other", [r.avg_other_pct for r in role_runs], "#264653"),
    ]
    for name, vals, color in budget_parts:
        arr = np.array(vals)
        ax.barh(y, arr, left=left, label=name, color=color)
        left += arr
    for row_idx, r in enumerate(role_runs):
        if r.avg_futex_pct + r.avg_wait_pct + r.avg_io_pct == 0:
            ax.text(
                2.0,
                row_idx,
                "no syscall time captured",
                va="center",
                fontsize=8,
                style="italic",
                color="#666666",
            )
        elif r.primary_diagnosis != "none":
            ax.text(
                101.5,
                row_idx,
                r.primary_diagnosis,
                va="center",
                fontsize=8,
                color="#333333",
            )
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 128)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("Share of Total Syscall Time (%)")
    ax.set_title(f"Syscall Time Budget & Diagnosis ({role})")
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    ax.legend(title="Category", bbox_to_anchor=(1.02, 1), loc="upper left")
    generated.append(_save(fig, out_dir / f"time_budget_{role}.{fmt}"))

    # 3. Involuntary Context Switches + Worst Syscall Outlier
    h_labels = [f"{r.workload} ({r.ipc})" for r in role_runs]
    fig_h = max(4.5, 0.45 * len(role_runs) + 1.5)
    fig, (ax_sw, ax_out) = plt.subplots(1, 2, figsize=(14, fig_h), sharey=True)
    sw_vals = [r.total_involuntary_switches for r in role_runs]
    out_vals = [r.worst_syscall_us for r in role_runs]
    b_sw = ax_sw.barh(y, sw_vals, color="#457b9d")
    b_out = ax_out.barh(y, out_vals, color="#e76f51")
    ax_sw.bar_label(b_sw, labels=[_fmt_compact(v) for v in sw_vals], padding=4, fontsize=8)
    ax_out.bar_label(
        b_out,
        labels=[
            f"{r.worst_syscall_name} ({_fmt_us(r.worst_syscall_us)})"
            if r.worst_syscall_us > 0
            else "0"
            for r in role_runs
        ],
        padding=4,
        fontsize=8,
    )
    ax_sw.set_yticks(y, h_labels, fontsize=8.5)
    ax_sw.invert_yaxis()
    for ax, title, xlabel, vals in [
        (ax_sw, f"Involuntary Context Switches ({role}){scale_suffix}", "Switches", sw_vals),
        (ax_out, f"Worst Syscall Outlier ({role}){scale_suffix}", "Max Duration (us)", out_vals),
    ]:
        ax.set_title(title)
        ax.set_xlabel(xlabel)
        max_v = max(vals, default=0)
        if log_scale and max_v > 0:
            ax.set_xscale("symlog", linthresh=1)
            ax.set_xlim(left=0, right=max_v * 18)
        elif max_v > 0:
            ax.set_xlim(left=0, right=max_v * 1.38)
        ax.grid(axis="x", linestyle="--", alpha=0.4)
    generated.append(_save(fig, out_dir / f"preemption_and_outliers_{role}.{fmt}"))

    return generated


def plot_app_latency_correlation(
    runs: list[RunData],
    out_dir: Path,
    fmt: str,
    log_scale: bool = False,
) -> Path | None:
    app_runs = [r for r in runs if r.role == "consumer" and r.app_latency]
    if not app_runs:
        return None

    labels = [f"{r.workload}\n({r.ipc})" for r in app_runs]
    x = np.arange(len(app_runs))
    scale_suffix = " [log]" if log_scale else ""

    fig, (ax_app, ax_corr) = plt.subplots(1, 2, figsize=(max(13, 1.8 * len(app_runs) + 4), 5.2))

    # Left: App end-to-end message latency (p50, p95, p99)
    width = 0.25
    app_series = [
        ("App p50", [float(r.app_latency["p50_us"]) for r in app_runs], "#2a9d8f"),
        ("App p95", [float(r.app_latency["p95_us"]) for r in app_runs], "#f4a261"),
        ("App p99", [float(r.app_latency["p99_us"]) for r in app_runs], "#e76f51"),
    ]
    all_app: list[float] = []
    for idx, (name, vals, color) in enumerate(app_series):
        all_app.extend(vals)
        bars = ax_app.bar(x + (idx - 1) * width, vals, width, label=name, color=color)
        ax_app.bar_label(
            bars,
            labels=[_fmt_us(v) if v > 0 else "0" for v in vals],
            padding=4,
            fontsize=7.5,
            rotation=35,
        )
    ax_app.set_title(f"App Message Latency (p50 / p95 / p99){scale_suffix}")
    ax_app.set_ylabel("Latency (us)")
    ax_app.set_xticks(x, labels, fontsize=8)
    _apply_y_scale(ax_app, all_app, log_scale)
    ax_app.grid(axis="y", linestyle="--", alpha=0.4)
    ax_app.legend()

    # Right: App p99 vs Kernel Syscall p99
    c_width = 0.34
    app_p99 = [float(r.app_latency["p99_us"]) for r in app_runs]
    kern_p99 = [r.avg_p99_us for r in app_runs]
    b1 = ax_corr.bar(x - c_width / 2, app_p99, c_width, label="App p99 (updates.log)", color="#e76f51")
    b2 = ax_corr.bar(x + c_width / 2, kern_p99, c_width, label="Kernel syscall p99 (eBPF)", color="#264653")
    ax_corr.bar_label(
        b1,
        labels=[_fmt_us(v) if v > 0 else "0" for v in app_p99],
        padding=4,
        fontsize=7.5,
        rotation=35,
    )
    ax_corr.bar_label(
        b2,
        labels=[_fmt_us(v) if v > 0 else "0" for v in kern_p99],
        padding=4,
        fontsize=7.5,
        rotation=35,
    )
    ax_corr.set_title(f"App p99 vs Kernel Syscall p99{scale_suffix}")
    ax_corr.set_ylabel("Latency (us)")
    ax_corr.set_xticks(x, labels, fontsize=8)
    _apply_y_scale(ax_corr, app_p99 + kern_p99, log_scale)
    ax_corr.grid(axis="y", linestyle="--", alpha=0.4)
    ax_corr.legend()

    return _save(fig, out_dir / f"app_vs_kernel_latency.{fmt}")


def plot_baseline_vs_stress(
    runs: list[RunData],
    role: str,
    out_dir: Path,
    fmt: str,
    log_scale: bool = False,
) -> Path | None:
    role_runs = {(r.workload, r.ipc): r for r in runs if r.role == role}
    pairs: list[tuple[RunData, RunData]] = []
    for r in runs:
        if r.role != role or r.workload.startswith("stress-"):
            continue
        stressed = role_runs.get((f"stress-{r.workload}", r.ipc))
        if stressed is not None:
            pairs.append((r, stressed))
    if not pairs:
        return None

    labels = [f"{b.workload}\n({b.ipc})" for b, _ in pairs]
    x = np.arange(len(pairs))
    width = 0.36
    scale_suffix = " [log]" if log_scale else ""

    fig, axes = plt.subplots(1, 3, figsize=(max(15, 2.0 * len(pairs) + 6), 5.2))
    panels = [
        (
            "Avg Syscalls / sec",
            "Syscalls / sec",
            [b.avg_syscalls_per_sec for b, _ in pairs],
            [s.avg_syscalls_per_sec for _, s in pairs],
            _fmt_compact,
        ),
        (
            "Syscall p99 Latency",
            "p99 (us)",
            [b.avg_p99_us for b, _ in pairs],
            [s.avg_p99_us for _, s in pairs],
            _fmt_us,
        ),
        (
            "Involuntary Switches",
            "Switches",
            [b.total_involuntary_switches for b, _ in pairs],
            [s.total_involuntary_switches for _, s in pairs],
            _fmt_compact,
        ),
    ]

    for ax, (title, ylabel, base_v, stress_v, fmt_fn) in zip(axes, panels):
        b1 = ax.bar(x - width / 2, base_v, width, label="Baseline", color="#2a9d8f")
        b2 = ax.bar(x + width / 2, stress_v, width, label="stress-ng --cpu 0", color="#e76f51")
        ax.bar_label(
            b1,
            labels=[fmt_fn(v) if v > 0 else "0" for v in base_v],
            padding=4,
            fontsize=7.5,
            rotation=35,
        )
        ax.bar_label(
            b2,
            labels=[fmt_fn(v) if v > 0 else "0" for v in stress_v],
            padding=4,
            fontsize=7.5,
            rotation=35,
        )
        ax.set_title(f"{title} ({role}){scale_suffix}")
        ax.set_ylabel(ylabel)
        ax.set_xticks(x, labels, fontsize=8)
        _apply_y_scale(ax, base_v + stress_v, log_scale)
        ax.grid(axis="y", linestyle="--", alpha=0.4)

    handles, leg_labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, leg_labels, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 0.99))
    return _save(fig, out_dir / f"baseline_vs_stress_{role}.{fmt}", rect=(0.0, 0.0, 1.0, 0.89))


def plot_bonus_metrics(runs: list[RunData], role: str, out_dir: Path, fmt: str) -> list[Path]:
    role_runs = [r for r in runs if r.role == role]
    metric_names = sorted({k for r in role_runs for k in r.extra_metrics})
    generated: list[Path] = []

    for metric in metric_names:
        matching = [r for r in role_runs if metric in r.extra_metrics]
        if not matching:
            continue

        fig, (ax_bar, ax_ts) = plt.subplots(1, 2, figsize=(12, 4.5))
        labels = [f"{r.workload}\n({r.ipc})" for r in matching]
        means = [float(np.mean(r.extra_metrics[metric])) for r in matching]

        bars = ax_bar.bar(range(len(matching)), means, color="#457b9d")
        ax_bar.bar_label(bars, fmt="%.2f", padding=3, fontsize=8)
        ax_bar.set_xticks(range(len(matching)), labels, fontsize=8)
        ax_bar.set_ylabel(f"Mean {metric}")
        ax_bar.set_title(f"{metric} — Mean Comparison ({role})")
        ax_bar.grid(axis="y", linestyle="--", alpha=0.4)

        for r in matching:
            ax_ts.plot(
                r.elapsed_sec,
                r.extra_metrics[metric],
                marker="o",
                markersize=2.5,
                label=f"{r.workload}/{r.ipc}",
            )
        ax_ts.set_xlabel("Elapsed Time (s)")
        ax_ts.set_ylabel(metric)
        ax_ts.set_title(f"{metric} — Over Time ({role})")
        ax_ts.grid(True, linestyle="--", alpha=0.4)
        ax_ts.legend(fontsize=8)

        generated.append(_save(fig, out_dir / f"bonus_{metric}_{role}.{fmt}"))
    return generated


def generate_all_charts(
    runs: list[RunData],
    out_dir: Path,
    fmt: str = "png",
    log_scale: bool = False,
) -> list[Path]:
    generated: list[Path] = []
    roles = sorted({r.role for r in runs})
    for role in roles:
        for maybe in [
            plot_ipc_syscalls(runs, role, out_dir, fmt, log_scale=log_scale),
            plot_histogram_overview(runs, role, out_dir, fmt),
        ]:
            if maybe is not None:
                generated.append(maybe)
        generated.extend(plot_workload_histograms(runs, role, out_dir, fmt))
        generated.extend(plot_timeseries(runs, role, out_dir, fmt, log_scale=log_scale))
        generated.extend(plot_io_charts(runs, role, out_dir, fmt, log_scale=log_scale))
        generated.extend(plot_latency_charts(runs, role, out_dir, fmt, log_scale=log_scale))
        delta_chart = plot_baseline_vs_stress(runs, role, out_dir, fmt, log_scale=log_scale)
        if delta_chart is not None:
            generated.append(delta_chart)
        generated.extend(plot_bonus_metrics(runs, role, out_dir, fmt))
    app_chart = plot_app_latency_correlation(runs, out_dir, fmt, log_scale=log_scale)
    if app_chart is not None:
        generated.append(app_chart)
    return generated
