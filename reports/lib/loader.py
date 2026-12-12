from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BUCKET_LABELS = ["<10us", "<100us", "<1ms", "<10ms", ">=10ms"]
BASE_FIELDS = {
    "timestamp",
    "pid",
    "syscall_count",
    "syscall_errors",
    "unmatched_exits",
    "start_failures",
    "syscall_duration_histogram",
}
IO_FIELDS = {
    "read_bytes",
    "write_bytes",
    "read_operations",
    "write_operations",
    "io_errors",
    "io_duration_histogram_us",
}
KNOWN_FIELDS = BASE_FIELDS | IO_FIELDS
IPC_ORDER = ["shm", "unix", "net"]
WORKLOAD_ORDER = ["market-data", "cpu-intensive", "io-intensive"]


@dataclass
class RunData:
    workload: str
    ipc: str
    role: str
    path: Path
    samples: list[dict[str, Any]]
    elapsed_sec: list[int]
    syscalls_per_sec: list[int]
    errors_per_sec: list[int]
    total_syscalls: int
    avg_syscalls_per_sec: float
    peak_syscalls_per_sec: int
    total_errors: int
    total_unmatched_exits: int
    total_start_failures: int
    histogram_totals: list[int]
    histogram_pct: list[float]
    has_io_stats: bool = False
    read_bytes_per_sec: list[int] = field(default_factory=list)
    write_bytes_per_sec: list[int] = field(default_factory=list)
    read_ops_per_sec: list[int] = field(default_factory=list)
    write_ops_per_sec: list[int] = field(default_factory=list)
    io_errors_per_sec: list[int] = field(default_factory=list)
    total_read_bytes: int = 0
    total_write_bytes: int = 0
    total_read_ops: int = 0
    total_write_ops: int = 0
    total_io_errors: int = 0
    io_histogram_totals: list[int] = field(default_factory=lambda: [0] * len(BUCKET_LABELS))
    io_histogram_pct: list[float] = field(default_factory=lambda: [0.0] * len(BUCKET_LABELS))
    extra_metrics: dict[str, list[float]] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"{self.workload} / {self.ipc} ({self.role})"

    @property
    def duration_sec(self) -> int:
        return len(self.samples)


def parse_filename(path: Path) -> tuple[str, str, str] | None:
    """Parse '<workload>-<ipc>-<role>.json' from the right."""
    parts = path.stem.rsplit("-", 2)
    if len(parts) != 3:
        return None
    workload, ipc, role = parts
    return workload, ipc, role


def load_run(path: Path) -> RunData | None:
    if path.name == "tool_comparison.json":
        return None
    parsed = parse_filename(path)
    if parsed is None:
        print(f"[warn] Skipping unrecognized filename: {path.name}", file=sys.stderr)
        return None
    workload, ipc, role = parsed

    samples: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                print(
                    f"[warn] {path.name}:{lineno}: invalid JSON ({exc})",
                    file=sys.stderr,
                )
                continue
            if isinstance(obj, dict):
                samples.append(obj)

    if not samples:
        print(f"[warn] Skipping empty run: {path.name}", file=sys.stderr)
        return None

    t0 = samples[0].get("timestamp")
    elapsed_sec: list[int] = []
    for idx, s in enumerate(samples):
        ts = s.get("timestamp")
        if isinstance(t0, (int, float)) and isinstance(ts, (int, float)):
            elapsed_sec.append(int(ts - t0))
        else:
            elapsed_sec.append(idx)

    syscalls_per_sec = [int(s.get("syscall_count", 0)) for s in samples]
    errors_per_sec = [int(s.get("syscall_errors", 0)) for s in samples]

    total_syscalls = sum(syscalls_per_sec)
    avg_syscalls = total_syscalls / len(samples)
    peak_syscalls = max(syscalls_per_sec)
    total_errors = sum(errors_per_sec)
    total_unmatched = sum(int(s.get("unmatched_exits", 0)) for s in samples)
    total_start_fail = sum(int(s.get("start_failures", 0)) for s in samples)

    hist_totals = [0] * len(BUCKET_LABELS)
    for s in samples:
        hist = s.get("syscall_duration_histogram", [])
        for i in range(min(len(hist), len(hist_totals))):
            hist_totals[i] += int(hist[i])

    hist_sum = sum(hist_totals)
    hist_pct = [
        (100.0 * count / hist_sum) if hist_sum > 0 else 0.0
        for count in hist_totals
    ]

    # First-class I/O stats (present when observer includes I/O tracking)
    has_io_stats = any(k in s for s in samples for k in IO_FIELDS)
    read_bytes_per_sec = [int(s.get("read_bytes", 0)) for s in samples]
    write_bytes_per_sec = [int(s.get("write_bytes", 0)) for s in samples]
    read_ops_per_sec = [int(s.get("read_operations", 0)) for s in samples]
    write_ops_per_sec = [int(s.get("write_operations", 0)) for s in samples]
    io_errors_per_sec = [int(s.get("io_errors", 0)) for s in samples]

    io_hist_totals = [0] * len(BUCKET_LABELS)
    for s in samples:
        io_hist = s.get("io_duration_histogram_us", [])
        for i in range(min(len(io_hist), len(io_hist_totals))):
            io_hist_totals[i] += int(io_hist[i])

    io_hist_sum = sum(io_hist_totals)
    io_hist_pct = [
        (100.0 * count / io_hist_sum) if io_hist_sum > 0 else 0.0
        for count in io_hist_totals
    ]

    # Auto-detect any extra numeric bonus metrics present in samples
    extra_keys: set[str] = set()
    for s in samples:
        for k, v in s.items():
            if k not in KNOWN_FIELDS and isinstance(v, (int, float)) and not isinstance(v, bool):
                extra_keys.add(k)

    extra_metrics: dict[str, list[float]] = {
        k: [float(s.get(k, 0.0)) for s in samples] for k in sorted(extra_keys)
    }

    return RunData(
        workload=workload,
        ipc=ipc,
        role=role,
        path=path,
        samples=samples,
        elapsed_sec=elapsed_sec,
        syscalls_per_sec=syscalls_per_sec,
        errors_per_sec=errors_per_sec,
        total_syscalls=total_syscalls,
        avg_syscalls_per_sec=avg_syscalls,
        peak_syscalls_per_sec=peak_syscalls,
        total_errors=total_errors,
        total_unmatched_exits=total_unmatched,
        total_start_failures=total_start_fail,
        histogram_totals=hist_totals,
        histogram_pct=hist_pct,
        has_io_stats=has_io_stats,
        read_bytes_per_sec=read_bytes_per_sec,
        write_bytes_per_sec=write_bytes_per_sec,
        read_ops_per_sec=read_ops_per_sec,
        write_ops_per_sec=write_ops_per_sec,
        io_errors_per_sec=io_errors_per_sec,
        total_read_bytes=sum(read_bytes_per_sec),
        total_write_bytes=sum(write_bytes_per_sec),
        total_read_ops=sum(read_ops_per_sec),
        total_write_ops=sum(write_ops_per_sec),
        total_io_errors=sum(io_errors_per_sec),
        io_histogram_totals=io_hist_totals,
        io_histogram_pct=io_hist_pct,
        extra_metrics=extra_metrics,
    )


def _sort_key(run: RunData) -> tuple[int, str, int, str, str]:
    w_idx = WORKLOAD_ORDER.index(run.workload) if run.workload in WORKLOAD_ORDER else 99
    i_idx = IPC_ORDER.index(run.ipc) if run.ipc in IPC_ORDER else 99
    return (w_idx, run.workload, i_idx, run.ipc, run.role)


def load_all_runs(
    input_dir: Path,
    workload: str | None = None,
    ipc: str | None = None,
    role: str | None = None,
) -> list[RunData]:
    runs: list[RunData] = []
    for path in sorted(input_dir.glob("*.json")):
        run = load_run(path)
        if run is None:
            continue
        if workload and run.workload != workload:
            continue
        if ipc and run.ipc != ipc:
            continue
        if role and run.role != role:
            continue
        runs.append(run)
    runs.sort(key=_sort_key)
    return runs
