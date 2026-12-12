# Test Environment
* OS: Fedora Linux 45 (KDE Plasma Desktop Edition) (Linux `7.3.8-300.fc45.x86_64`)
* CPU: AMD Ryzen AI 9 465 w/ Radeon 880M (20 logical CPUs)
* Storage: NVMe SSD (`YMTC YMSS2ED08B89MC`)

---

# Implementation Overview

## Observer

### ./observer/observer.h
* shared definitions between kernel and user space: `MAX_TARGETS` (maximum simultaneously watched PIDs), histogram bucket counts, and `struct syscall_stats`

### ./observer/observer.bpf.c
* kernel-side half that attaches functions to 4 tracepoints, checks watched processes in `target_slots` (`tgid -> slot`), and writes to `syscall_start`, multi-slot `stats`, and per-target `worst_syscall` maps
* execution flow:
	- `on_sys_enter` runs when a thread makes a syscall : if its `tgid` exists in `target_slots`, it saves the timestamp of entry in `syscall_start` or increments `start_failures` in that target's `stats` slot on error
	- `on_sys_exit` runs when a syscall returns : if the thread belongs to a watched `tgid`, it logs core stats, I/O stats, per-category time budgets, and updates that target's `worst_syscall` outlier
	- `on_thread_exit` runs when a thread stops : if it belongs to any watched `tgid`, it cleans up any possible orphaned `syscall_start` entries - these can happen if a thread is killed before the syscall it made gets to finish (for example `exit_group` which never returns to user space)
	- `on_sched_switch` runs on context switches : if a watched thread is preempted while still runnable (`prev_state == 0`), it increments `involuntary_switches` in that target's `stats` slot
* data:
	- Core data:
		- histogram of duration calculated as the difference between exit and entry timestamps (`<10us`, `<100us`, `<1ms`, `<10ms`, `>=10ms`)
		- counters for syscall errors, unmatched exits, and start failures
	- I/O data:
		- counters for number of read/written bytes, number of read/write operations, and I/O errors
		- histogram of duration only for I/O syscalls
	- Diagnostic data:
		- time budgets - accumulate deltas for every syscall into the category they belong to
		- percentiles - linear interpolation within each histogram bucket
		- counter for involuntary context switches
		- worst syscall per interval for determining which call is the tail

### ./observer/main.c
* user-space half that loads and attaches the kernel-side eBPF program, registers `1 .. MAX_TARGETS` target PIDs in `target_slots` before attaching, and once per second reads each target's slot from `stats` and `worst_syscall`, converts cumulative counters into per-interval deltas, and emits one JSON line per watched PID
* execution flow:
	- `parse_targets` validates `1 .. MAX_TARGETS` CLI PIDs and rejects duplicates
	- `stats_sub` subtracts every field of `src` from the corresponding field of `dst`, mirroring `stats_add`
	- `read_totals` reads a given target `slot` from the per-CPU `stats` map, then loops over every CPU and sums them via `stats_add` into a single total
	- `read_and_reset_outlier` reads and zeroes each target's `worst_syscall` slot for the next interval
	- `percentile_us` linearly interpolates `p50`, `p99`, and `p99.9` from the duration histogram; `syscall_name` resolves common syscall numbers; `diagnose` classifies each interval (`none`, `io_bound`, `futex_contended`, `futex_with_preemption`, `blocked_in_wait`)
	- sampling loop keeps `prev[slot]` per watched process and prints all watched PIDs with the same 1-second tick timestamp

### ./observer/BUILD.bazel
* generates `vmlinux.h` via `bpftool btf dump`, compiles `observer.bpf.c` with `clang -g -O2 -target bpf -fms-extensions -Wno-microsoft-anon-tag` (preserving unnamed embedded structs in modern kernel BTF without extension warnings), generates `observer.skel.h`, and links `main.c` with `-lbpf`

## Reports

### ./reports/lib/app_latency.py
* parses `[latency: N ns]` lines from `io-intensive`'s `updates.log` into compact `results/app_latency-<workload>-<ipc>.json` summaries (`count`, `mean_us`, `p50_us`, `p95_us`, `p99_us`, `max_us`)

### ./reports/lib/loader.py
* loads outputs of the eBPF scans (found in `./results`) into the Python scripts and attaches matching `app_latency` summaries onto `consumer` runs
* uses a `RunData` dataclass covering core syscall metrics, first-class I/O metrics, latency/time-budget/diagnosis metrics, app latency, and auto-detected extra numeric fields

### ./reports/lib/charts.py
* generates comparison charts from `RunData` with `matplotlib`: IPC syscall totals/rates, duration histograms, syscalls over time, I/O charts (`io_bytes`, `io_ops`, `io_histogram_overview`), latency/time-budget/outlier charts (`latency_percentiles`, `time_budget`, `preemption_and_outliers`), `app_vs_kernel_latency`, and `baseline_vs_stress`

### ./reports/lib/markdown.py
* generates `reports/out/summary.md` grouping syscall tables, I/O tables, latency/diagnosis tables, app-vs-kernel correlation, baseline-vs-stress impact, and embedded charts

### ./reports/generate.py
* main Python CLI script coordinating loading, plotting (`--log-scale`, `--format`, workload/IPC/role filters), and Markdown summary generation

### ./reports/compare_tools.py
* benchmarks wall-clock runtime and syscall counts across 3 modes (`none` baseline, eBPF `observer`, and `strace -c`), saving `results/tool_comparison.json`, `reports/out/tool_comparison.md`, and overhead/validation charts

### ./reports/run.sh
* creates the Python environment (`reports/env`) and installs required libs if absent
* supports `--benchmark`, `--stress` (runs under `stress-ng --cpu 0`), and `--benchmark-all` (including `io-intensive/net-sock-iovec` as `iovec` and automatic `updates.log` latency extraction)
* supports `--all-roles`, attaching a single multi-PID `observer` instance to both `consumer` and `producer` in the same run and splitting the output by `pid` into separate result files
* supports `--compare-tools` (runs `compare_tools.py`) and `--run-all` (single command that cleans, runs all baseline + stressed benchmarks for both roles, runs the `strace -c` overhead comparison, and generates all plots and Markdown summaries)

## Root

### ./clean.sh
* cleans outputs generated by the program (`results/`, `reports/out/`, `updates.log`, `__pycache__`) in order to prepare for clean runs or git commits
* permits `--dry-run` flag that shows what would be deleted without removing anything, plus `--env`, `--bazel`, and `--all`

---

# LLM Usage & Thought Process
* **Workflow & guardrails**:
	- enforced a strict review-before-write workflow for the agent (every external fact had to be verified against documentation, and every code change was reviewed as a diff before being applied), as well as reading, debating and manually adding personal taste changes to all code before accepting any addition.
* **How we used the LLM across the project**:
	- **Crunching the new concepts and assisting with coding**: used it to understand how eBPF works, what the assignment implies, and then used it for prototyping and understanding the solution one snippet at a time; at all times it worked as a reviwer and instructor over the codebase, while the changes and additions themselves were added gradually and commented by hand
	- **Environment debugging**: used it to map out the Bazel + `libbpf` skeleton build pipeline and diagnose three environment/kernel issues we hit along the way:
		- modern kernel BTF unnamed embedded structs causing `-Wmissing-declarations` / `-Wmicrosoft-anon-tag` warnings in `vmlinux.h` (fixed cleanly with `-fms-extensions -Wno-microsoft-anon-tag` in `observer/BUILD.bazel`)
		- a BPF verifier rejection (`dereference of modified ctx ptr`) after merging latency tracking into `on_sys_exit`, fixed by caching `ctx->id` and `ctx->ret` into local variables once
	- **Visual reporting (`reports/`)**: designed the Python architecture step by step (`loader.py` → `charts.py` → `markdown.py` → `generate.py` → `run.sh`), walking through each file individually before writing it, then iteratively refining chart readability
	- **Bonus feature design & verification**: helped with brainstorming bonus scenarios (`stress-ng --cpu 0`, `strace -c` overhead comparison, `updates.log` app-latency correlation, `net-sock-iovec`, multi-PID `target_slots`) and smoke-tested each script/build change before running the full suite on native Fedora KDE
* **Team split & verification**:
	- we split work between us in two halves:
		- **bulk C coding** (most of the code for TODO 1-6 and all the bonus logging features)
		- **visual & refinment** (features that have to do with visual reporting as well as applying bug fixes to the codebase, and protyping new ideas before investing the time to implement them)
	- the split allowed us to work seamlessly and face very few bottlenecks, having frequent checkup sessions to review how each of us is dealing with his task at hand and brainstorm with every opportunity
	- conclusions in this report come directly from empirical runs on our Fedora machine

---

# Analysis

## Summary Table
*Paste the generated tables from `artefacts/charts/summary.md` here:*

| Workload | IPC | Role | Samples (s) | Total Syscalls | Avg/s | Peak/s | Errors |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| market-data | shm / unix / net | consumer | `<N>` | `<TOTAL>` | `<AVG>` | `<PEAK>` | `<ERR>` |
| cpu-intensive | shm | consumer | `<N>` | `<TOTAL>` | `<AVG>` | `<PEAK>` | `<ERR>` |
| cpu-intensive | unix | consumer | `<N>` | `<TOTAL>` | `<AVG>` | `<PEAK>` | `<ERR>` |
| cpu-intensive | net | consumer | `<N>` | `<TOTAL>` | `<AVG>` | `<PEAK>` | `<ERR>` |
| io-intensive | shm | consumer | `<N>` | `<TOTAL>` | `<AVG>` | `<PEAK>` | `<ERR>` |
| io-intensive | unix | consumer | `<N>` | `<TOTAL>` | `<AVG>` | `<PEAK>` | `<ERR>` |
| io-intensive | net | consumer | `<N>` | `<TOTAL>` | `<AVG>` | `<PEAK>` | `<ERR>` |

## 1. Which IPC mechanism makes the most system calls? Why?
* **Result**:
	- `cpu-intensive` (consumer): `net` = `<N>` (`<AVG>`/s), `unix` = `<N>` (`<AVG>`/s), `shm` = `<N>` (`<AVG>`/s)
	- `io-intensive` (consumer): `net` = `<N>` (`<AVG>`/s), `unix` = `<N>` (`<AVG>`/s), `shm` = `<N>` (`<AVG>`/s)
	- `<1-2 sentence conclusion naming the highest-syscall IPC in your runs>`
* **Why**:
	- `net` (TCP loopback) and `unix` (AF_UNIX stream) require explicit syscalls (`send`/`recv` or `writev`/`readv`) to copy each message or batch across the user/kernel boundary
	- `net` additionally traverses the full TCP/IP loopback stack, whereas `unix` copies directly between local kernel socket buffers
	- `shm` transfers data directly in mapped user-space memory and only enters the kernel on synchronization contention (`futex`)

![IPC syscalls comparison (consumer)](artefacts/charts/ipc_syscalls_consumer.png)
![IPC syscalls comparison (producer)](artefacts/charts/ipc_syscalls_producer.png)

## 2. Why does the `shm` variant behave differently from the socket ones?
* **Shared memory architecture**:
	- `shm` maps a shared memory region (`mmap` with `MAP_SHARED`) into both processes' address spaces, so reading and writing packets are ordinary user-space memory accesses rather than syscalls
	- in `market-data/shm` and `io-intensive/shm`, synchronization uses a `PTHREAD_PROCESS_SHARED` mutex + condition variable (kernel `futex` calls happen only when a thread blocks on an empty/full ring buffer or wakes the peer)
	- in `cpu-intensive/shm`, the consumer spin-polls under a mutex without a condition variable, so once running it spends almost all its time in user-space Collatz computation with minimal syscalls
* **Observed effect**:
	- `<describe exact difference seen in your shm vs unix/net numbers and time-series>`
	- note on `market-data`: because `market-data/updates.txt` only has 100 updates, the process finishes in a few milliseconds — often before `observer` finishes loading/attaching its eBPF programs in `run.sh`, which can yield `0` captured syscalls

![Syscalls over time — cpu-intensive (consumer)](artefacts/charts/timeseries_cpu-intensive_consumer.png)
![Syscalls over time — io-intensive (consumer)](artefacts/charts/timeseries_io-intensive_consumer.png)

## 3. How does the histogram change between `cpu-intensive` and `io-intensive`?
* **Observed distribution**:
	- `cpu-intensive` (consumer): `<% <10us>`, `<% <100us>`, `<% <1ms>`, `<% <10ms>`, `<% >=10ms>`
	- `io-intensive` (consumer): `<% <10us>`, `<% <100us>`, `<% <1ms>`, `<% <10ms>`, `<% >=10ms>`
* **Why**:
	- `cpu-intensive` spends most of its lifetime in user-space Collatz loops; its occasional IPC syscalls mostly complete quickly (`<10us` / `<100us`) unless blocking waiting for the peer
	- `io-intensive` writes every single update to `updates.log` and calls `fsync()` on every update (`SYNC_INTERVAL = 1`), forcing durable storage flushes that shift a large fraction of syscalls into `<100us`, `<1ms`, `<10ms`, and `>=10ms`

![Syscall duration distribution overview (consumer)](artefacts/charts/histogram_overview_consumer.png)
![cpu-intensive duration histogram (consumer)](artefacts/charts/histogram_cpu-intensive_consumer.png)
![io-intensive duration histogram (consumer)](artefacts/charts/histogram_io-intensive_consumer.png)

---

# Bonus Features

## 1. I/O Activity Metrics
* **What it does**: tracks per-process `read_bytes`, `write_bytes`, `read_operations`, `write_operations`, `io_errors`, and `io_duration_histogram_us` alongside core syscall stats
* **How it was measured**: `classify_io_syscall()` in `observer/observer.bpf.c` inspects `ctx->id` on `raw_syscalls/sys_exit` for read/write/fsync syscall families, counts bytes from successful return values (`ctx->ret >= 0`), and buckets I/O durations in `io_duration_hist`
* **Example output** (*paste 1–2 real JSON lines from `artefacts/results/io-intensive-net-consumer.json`*):
```json
<PASTE REAL JSON LINE HERE>
```
* **What it shows**:
	- `<describe read/write bytes and ops across shm, unix, and net, and how io_duration_histogram_us isolates fsync/write latency>`

![I/O bytes comparison (consumer)](artefacts/charts/io_bytes_consumer.png)
![I/O operations comparison (consumer)](artefacts/charts/io_ops_consumer.png)
![I/O duration distribution overview (consumer)](artefacts/charts/io_histogram_overview_consumer.png)

## 2. Multi-Process Observation
* **What it does**: extends `observer` to monitor `1 .. MAX_TARGETS` (16) PIDs simultaneously in a single eBPF program (`sudo ./bazel-bin/observer/observer <PID1> [PID2 ...]`) while staying backwards-compatible with single-PID `./run.sh`
* **How it was measured**: `target_slots` (`BPF_MAP_TYPE_HASH`, `tgid -> slot`) maps each watched process to its own entry in the `MAX_TARGETS`-entry `PERCPU_ARRAY` `stats`; `reports/run.sh --all-roles` attaches one `observer` to both `consumer` and `producer` during the same run and demultiplexes the JSONL stream by `"pid"`
* **Example output** (*paste 2 real JSON lines from the same `timestamp`: one consumer, one producer*):
```json
<PASTE CONSUMER JSON LINE HERE>
<PASTE PRODUCER JSON LINE HERE>
```
* **What it shows**:
	- direct correlation of producer and consumer behavior during the exact same execution window (`<note what differs between producer and consumer in your run>`)
	- halves `--all-roles` benchmark time and avoids running two BPF tracepoint programs per kernel syscall

## 3. Visual Reporting & Automation Tooling (`reports/` + `clean.sh`)
* **What it does**: automates environment setup (`reports/env`), benchmark execution (`--benchmark`, `--stress`, `--benchmark-all`, `--all-roles`), chart generation (`reports/generate.py` with `--log-scale`), Markdown table summaries (`reports/out/summary.md`), and workspace cleanup (`clean.sh`)
* **How it was measured**: reads `results/<workload>-<ipc>-<role>.json` JSONL files produced by `observer`, computes per-run totals, rates, and normalized latency distributions, and renders 200 DPI PNG/SVG figures
* **What it shows**: provides reproducible side-by-side comparisons across workloads, IPC mechanisms, roles, and stress conditions (embedded throughout this report)

## 4. Extra CPU Load Scenario (`stress-ng --cpu 0`)
* **What it does**: runs `cpu-intensive` and `io-intensive` under full CPU saturation (`stress-ng --cpu 0`) via `./reports/run.sh --benchmark-all --all-roles --log-scale` and saves outputs as `results/stress-<workload>-<ipc>-<role>.json` without overwriting baselines
* **How it was measured**: `reports/run.sh` starts `stress-ng --cpu 0` in the background (with an `EXIT` trap for clean teardown), runs each workload/IPC pair, and plots `stress-*` alongside baseline runs
* **Example output** (*paste 1 baseline vs 1 stressed JSON line or table rows from `artefacts/charts/summary.md`*):
```json
<PASTE BASELINE JSON LINE HERE>
<PASTE STRESSED JSON LINE HERE>
```
* **What it shows**:
	- `<describe throughput drop (avg syscalls/s), longer run duration, jump in involuntary context switches, and right-shift in p99 latency under CPU contention>`

![Baseline vs. Stress impact (consumer)](artefacts/charts/baseline_vs_stress_consumer.png)

## 5. Observer Overhead & `strace -c` Comparison
* **What it does**: measures the runtime overhead of our eBPF `observer` relative to an unobserved baseline and compares both overhead and total syscall counts against `strace -c`
* **How it was measured**: `reports/compare_tools.py` (or `./reports/run.sh --compare-tools` / `--run-all`) runs `cpu-intensive` and `io-intensive` across `shm`, `unix`, and `net` for 3 trials in each mode (`none`, `observer`, `strace -c`), recording mean ± stddev wall-clock time, `%` overhead, syscall count agreement, and the top syscalls reported by `strace -c`
* **Example output** (*paste the generated tables from `artefacts/charts/tool_comparison.md`*):

| Workload | IPC | Baseline (ms) | eBPF Observer (ms) | eBPF Overhead | `strace -c` (ms) | `strace` Overhead |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| cpu-intensive | shm / unix / net | `<MS>` | `<MS>` | `<+X.X%>` | `<MS>` | `<+X.X%>` |
| io-intensive | shm / unix / net | `<MS>` | `<MS>` | `<+X.X%>` | `<MS>` | `<+X.X%>` |

* **What it shows**:
	- `<describe eBPF overhead % vs strace -c slowdown (ptrace context-switch overhead) and how closely the syscall counts match>`
	- `<list the dominant syscalls reported by strace -c for shm vs unix/net>`

![Tracer overhead comparison](artefacts/charts/tool_overhead_comparison.png)
![Syscall count cross-validation](artefacts/charts/tool_syscall_validation.png)

## 6. Latency Percentiles, Time Budgets, Preemption & Automatic Diagnosis
* **What it does**: extends `observer` with interpolated `p50_us`/`p99_us`/`p999_us` latency percentiles, per-category syscall time budgets (`time_in_futex_pct`, `time_in_wait_pct`, `time_in_io_pct`), `involuntary_switches` via `sched_switch`, per-interval `worst_syscall` outlier tracking, and an automatic `diagnosis` label (`io_bound`, `futex_contended`, `futex_with_preemption`, `blocked_in_wait`, `none`)
* **How it was measured**: accumulated per-category nanosecond durations and `worst_syscall` in `on_sys_exit`, counted involuntary preemptions (`prev_state == 0`) in `on_sched_switch`, and computed percentiles/percentages/diagnosis in `observer/main.c`
* **Example output** (*paste the Latency Percentiles, Time Budget & Diagnosis table from `artefacts/charts/summary.md`*):

| Workload | IPC | Role | p50 (us) | p99 (us) | p99.9 (us) | Futex % | Wait % | I/O % | Invol. Switches | Worst Syscall | Diagnosis |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| cpu-intensive | shm / unix / net | consumer | `<P50>` | `<P99>` | `<P999>` | `<%>` | `<%>` | `<%>` | `<N>` | `<NAME> (<US> us)` | `<DIAG>` |
| io-intensive | shm / unix / net / iovec | consumer | `<P50>` | `<P99>` | `<P999>` | `<%>` | `<%>` | `<%>` | `<N>` | `<NAME> (<US> us)` | `<DIAG>` |

* **What it shows**:
	- `<highlight which workloads diagnose as io_bound vs futex_contended/futex_with_preemption, what the worst outlier syscall is, and how stress-ng drives involuntary switches up>`

![Syscall latency percentiles (consumer)](artefacts/charts/latency_percentiles_consumer.png)
![Syscall time budget & diagnosis (consumer)](artefacts/charts/time_budget_consumer.png)
![Involuntary context switches & worst syscall outlier (consumer)](artefacts/charts/preemption_and_outliers_consumer.png)

## 7. Application-Level Latency Correlation (`updates.log`)
* **What it does**: parses per-message end-to-end latencies (`[latency: N ns]`) logged by `io-intensive` consumers to `updates.log` and correlates application `p50`/`p95`/`p99` against kernel syscall `p99` and I/O time
* **How it was measured**: after each `io-intensive` run, `reports/run.sh` invokes `reports/lib/app_latency.py` to summarize `updates.log` into `results/app_latency-<workload>-<ipc>.json`; `reports/generate.py` joins it with the matching eBPF consumer run
* **Example output** (*paste the Application vs. Kernel Latency Correlation table from `artefacts/charts/summary.md`*):

| Workload | IPC | Messages | App p50 (us) | App p95 (us) | App p99 (us) | App Max (us) | Kernel p99 (us) | Kernel I/O % | Diagnosis |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| io-intensive | shm / unix / net / iovec | `<10,000>` | `<US>` | `<US>` | `<US>` | `<US>` | `<US>` | `<%>` | `<DIAG>` |

* **What it shows**:
	- `<explain how kernel fsync/I/O tail latency directly drives end-to-end market-data message latency, and how stress-ng shifts both>`

![Application vs. kernel latency correlation](artefacts/charts/app_vs_kernel_latency.png)

## 8. Batched Vector I/O (`io-intensive/net-sock-iovec`)
* **What it does**: benchmarks the 64-packet batched `writev`/`readv` TCP variant (`net-iovec-{producer,consumer}`) alongside single-packet `net` (`send`/`recv`), `unix`, and `shm`
* **How it was measured**: wired into `reports/run.sh` as IPC `iovec` (for both baseline and `stress-io-intensive`), producing `results/io-intensive-iovec-*.json` and `results/app_latency-io-intensive-iovec.json`
* **Example output**: see `iovec` rows in the Syscall Activity, I/O Activity, and Application vs. Kernel Latency tables above
* **What it shows**:
	- `<compare net vs iovec syscall counts, read/write ops, and whether batching socket reads/writes improves end-to-end latency while per-message fsync remains the bottleneck>`
