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
	- **Crunching the new concepts and assisting with coding**: used it to understand how eBPF works, what the assignment implies, and then used it for prototyping and understanding the solution one snippet at a time; at all times it worked as a reviewer and instructor over the codebase, while the changes and additions themselves were added gradually and commented by hand
	- **Environment debugging**: used it to map out the Bazel + `libbpf` skeleton build pipeline and diagnose two environment/kernel issues we hit along the way:
		- modern kernel BTF unnamed embedded structs causing `-Wmissing-declarations` / `-Wmicrosoft-anon-tag` warnings in `vmlinux.h` (fixed cleanly with `-fms-extensions -Wno-microsoft-anon-tag` in `observer/BUILD.bazel`)
		- a BPF verifier rejection (`dereference of modified ctx ptr`) after merging latency tracking into `on_sys_exit`, fixed by caching `ctx->id` and `ctx->ret` into local variables once
	- **Visual reporting (`reports/`)**: designed the Python architecture step by step (`loader.py` → `charts.py` → `markdown.py` → `generate.py` → `run.sh`), walking through each file individually before writing it, then iteratively refining chart readability
	- **Bonus feature design & verification**: helped with brainstorming bonus scenarios (`stress-ng --cpu 0`, `strace -c` overhead comparison, `updates.log` app-latency correlation, `net-sock-iovec`, multi-PID `target_slots`) and smoke-tested each script/build change before running the full suite on native Fedora KDE
* **Team split & verification**:
	- we split work between us in two halves:
		- **bulk C coding** (most of the code for TODO 1-6 and all the bonus logging features)
		- **visual & refinement** (features that have to do with visual reporting as well as applying bug fixes to the codebase, and prototyping new ideas before investing the time to implement them)
	- the split allowed us to work seamlessly and face very few bottlenecks, having frequent checkup sessions to review how each of us is dealing with his task at hand and brainstorm with every opportunity
	- conclusions in this report come directly from empirical runs on our Fedora machine

---

# Analysis

## Summary Table

| Workload | IPC | Role | Samples (s) | Total Syscalls | Avg/s | Peak/s | Errors | Unmatched | Start Fail |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| market-data | unix | consumer | 1 | 0 | 0.0 | 0 | 0 | 0 | 0 |
| market-data | unix | producer | 1 | 0 | 0.0 | 0 | 0 | 0 | 0 |
| market-data | net | consumer | 1 | 0 | 0.0 | 0 | 0 | 0 | 0 |
| market-data | net | producer | 1 | 0 | 0.0 | 0 | 0 | 0 | 0 |
| cpu-intensive | shm | consumer | 40 | 8 | 0.2 | 8 | 1 | 0 | 0 |
| cpu-intensive | shm | producer | 40 | 7 | 0.2 | 7 | 1 | 0 | 0 |
| cpu-intensive | unix | consumer | 9 | 15 | 1.7 | 9 | 1 | 1 | 0 |
| cpu-intensive | unix | producer | 9 | 15 | 1.7 | 15 | 0 | 0 | 0 |
| cpu-intensive | net | consumer | 6 | 9,955 | 1,659.2 | 2,224 | 1 | 0 | 0 |
| cpu-intensive | net | producer | 6 | 9,952 | 1,658.7 | 2,441 | 0 | 0 | 0 |
| io-intensive | shm | consumer | 7 | 29,864 | 4,266.3 | 5,723 | 0 | 1 | 0 |
| io-intensive | shm | producer | 7 | 19,821 | 2,831.6 | 3,824 | 1 | 1 | 0 |
| io-intensive | unix | consumer | 7 | 29,944 | 4,277.7 | 5,378 | 0 | 1 | 0 |
| io-intensive | unix | producer | 7 | 9,814 | 1,402.0 | 1,898 | 0 | 1 | 0 |
| io-intensive | net | consumer | 7 | 30,054 | 4,293.4 | 5,262 | 0 | 1 | 0 |
| io-intensive | net | producer | 7 | 0 | 0.0 | 0 | 0 | 0 | 0 |
| io-intensive | iovec | consumer | 7 | 20,172 | 2,881.7 | 3,805 | 0 | 0 | 0 |
| io-intensive | iovec | producer | 7 | 0 | 0.0 | 0 | 0 | 0 | 0 |

## 1. Which IPC mechanism makes the most system calls? Why?
* **Result**:
	- `cpu-intensive` (consumer): `net` = `9,955` (`1,659.2`/s), `unix` = `15` (`1.7`/s), `shm` = `8` (`0.2`/s)
	- `io-intensive` (consumer): `net` = `30,054` (`4,293.4`/s), `unix` = `29,944` (`4,277.7`/s), `shm` = `29,864` (`4,266.3`/s), `iovec` = `20,172` (`2,881.7`/s)
	- Across both workloads, unbatched **`net` (TCP sockets)** makes the most system calls on the consumer (`9,955` in `cpu-intensive` and `30,054` in `io-intensive`), while `shm` makes the fewest (`8` in `cpu-intensive` and `29,864` in `io-intensive`, where file `write` + `fsync` dominate all three unbatched IPCs).
* **Why**:
	- `net` (TCP loopback) and `unix` (AF_UNIX stream) require explicit syscalls (`send`/`recv` or `writev`/`readv`) to copy each message or batch across the user/kernel boundary; in `cpu-intensive`, `net-sock` sends/receives one 4-byte `uint32_t` per syscall (~10,000 `recvfrom`/`sendto` calls), whereas `unix-sock` batches all 10,000 integers via scatter-gather `writev`/`readv` (`IOV_MAX = 1024`, ~10 syscalls)
	- `net` additionally traverses the full TCP/IP loopback stack, whereas `unix` copies directly between local kernel socket buffers
	- `shm` transfers data directly in mapped user-space memory and only enters the kernel on synchronization contention (`futex`) — in `io-intensive`, each of the 10,000 updates triggers `write` + `fsync` (~20,000 file syscalls) plus ~1 IPC syscall (`recvfrom` for `unix`/`net`, or `futex` wakeups for `shm` because the `fsync`-bound consumer keeps the shared ring buffer full)

![IPC syscalls comparison (consumer)](artefacts/charts/ipc_syscalls_consumer.png)
![IPC syscalls comparison (producer)](artefacts/charts/ipc_syscalls_producer.png)

## 2. Why does the `shm` variant behave differently from the socket ones?
* **Shared memory architecture**:
	- `shm` maps a shared memory region (`mmap` with `MAP_SHARED`) into both processes' address spaces, so reading and writing packets are ordinary user-space memory accesses rather than syscalls
	- in `market-data/shm` and `io-intensive/shm`, synchronization uses a `PTHREAD_PROCESS_SHARED` mutex + condition variable (kernel `futex` calls happen only when a thread blocks on an empty/full ring buffer or wakes the peer)
	- in `cpu-intensive/shm`, the consumer spin-polls under a mutex without a condition variable (and processes `MAX_VALUES_PRODUCED = 50000` items vs `10000` in `unix`/`net`), so once running it spends almost all its time in user-space Collatz computation with minimal syscalls
* **Observed effect**:
	- in `cpu-intensive`, `shm` emits **0 syscalls/s for 39 consecutive seconds** and only `8` teardown syscalls in the final second (40s total for 50k items), whereas `net` sustains ~2,000 syscalls/s throughout its 6s streaming run and `unix` shows two small spikes (`9` batched `readv` syscalls once the producer finishes computing, then `6` teardown syscalls)
	- in `io-intensive`, the `shm` producer stays tightly coupled to the consumer via the bounded ring buffer (`19,821` syscalls, mostly `futex` waits/wakes), `unix` producer blocks intermittently when the ~212 KB UNIX socket buffer fills (`9,814` syscalls), and `net`/`iovec` producers dump all ~400 KB into Linux's multi-megabyte loopback TCP buffer and exit in milliseconds before `observer` finishes attaching (`0` captured producer syscalls)
	- note on `market-data`: because `market-data/updates.txt` only has 100 updates, the process finishes in a few milliseconds — before `observer` finishes loading/attaching its eBPF programs, yielding `0` captured syscalls (and empty `market-data-shm-*.json` files)

![Syscalls over time — cpu-intensive (consumer)](artefacts/charts/timeseries_cpu-intensive_consumer.png)
![Syscalls over time — io-intensive (consumer)](artefacts/charts/timeseries_io-intensive_consumer.png)

## 3. How does the histogram change between `cpu-intensive` and `io-intensive`?
* **Observed distribution**:
	- `cpu-intensive` (consumer):
		- `shm`: `75.0%` `<10us`, `25.0%` `<100us`, `0.0%` `<1ms`, `0.0%` `<10ms`, `0.0%` `>=10ms`
		- `unix`: `33.3%` `<10us`, `66.7%` `<100us`, `0.0%` `<1ms`, `0.0%` `<10ms`, `0.0%` `>=10ms`
		- `net`: `99.9%` `<10us`, `0.1%` `<100us`, `0.0%` `<1ms`, `0.0%` `<10ms`, `0.0%` `>=10ms`
	- `io-intensive` (consumer):
		- `shm`: `66.5%` `<10us`, `0.1%` `<100us`, `33.3%` `<1ms`, `0.0%` `<10ms`, `0.0%` `>=10ms`
		- `unix`: `66.6%` `<10us`, `0.1%` `<100us`, `33.2%` `<1ms`, `0.0%` `<10ms`, `0.0%` `>=10ms`
		- `net`: `66.6%` `<10us`, `0.1%` `<100us`, `33.2%` `<1ms`, `0.0%` `<10ms`, `0.0%` `>=10ms`
		- `iovec`: `50.4%` `<10us`, `0.2%` `<100us`, `49.4%` `<1ms`, `0.0%` `<10ms`, `0.0%` `>=10ms`
* **Why**:
	- `cpu-intensive` spends most of its lifetime in user-space Collatz loops; 100% of its completed syscalls finish in `<100us` (`99.9%` `<10us` for `net` loopback reads)
	- `io-intensive` writes every single update to `updates.log` and calls `fsync()` on every update (`SYNC_INTERVAL = 1`), creating a textbook bimodal distribution: in `shm`/`unix`/`net`, `2/3` (`~66.6%`) of syscalls are fast `<10us` page-cache `write` + IPC calls, while `1/3` (`~33.3%`, ~10,000 calls) are NVMe `fsync` flushes landing in `<1ms` (and in `iovec`, removing ~9,840 socket reads makes `fsync` `~49.4%` of all syscalls; under `stress-ng`, that `fsync` peak shifts further right into `<10ms`)

![Syscall duration distribution overview (consumer)](artefacts/charts/histogram_overview_consumer.png)
![cpu-intensive duration histogram (consumer)](artefacts/charts/histogram_cpu-intensive_consumer.png)
![io-intensive duration histogram (consumer)](artefacts/charts/histogram_io-intensive_consumer.png)

---

# Bonus Features

## 1. I/O Activity Metrics
* **What it does**: tracks per-process `read_bytes`, `write_bytes`, `read_operations`, `write_operations`, `io_errors`, and `io_duration_histogram_us` alongside core syscall stats
* **How it was measured**: `classify_io_syscall()` in `observer/observer.bpf.c` inspects `ctx->id` on `raw_syscalls/sys_exit` for file/pipe and socket I/O families (`read`/`pread64`/`readv`/`preadv`/`recvfrom`/`recvmsg`, `write`/`pwrite64`/`writev`/`pwritev`/`sendto`/`sendmsg`, and `fsync`/`fdatasync`/`sync_file_range`), counts bytes from successful return values (`ret >= 0`), and buckets I/O durations in `io_duration_hist`
* **Example output** (from `artefacts/results/io-intensive-net-consumer.json`):
```json
{"timestamp":1797084838,"pid":4653,"syscall_count":5193,"syscall_errors":0,"unmatched_exits":0,"start_failures":0,"syscall_duration_histogram":[3459,7,1725,2,0],"read_bytes":46629,"write_bytes":133925,"read_operations":1728,"write_operations":1738,"io_errors":0,"io_duration_histogram_us":[3459,7,1725,2,0],"p50_us":7.5,"p99_us":973.9,"p999_us":997.9,"time_in_futex_pct":0.0,"time_in_wait_pct":0.0,"time_in_io_pct":100.0,"involuntary_switches":0,"worst_syscall":{"nr":74,"name":"fsync","duration_us":5812,"ret":0},"diagnosis":"io_bound"}
```
* **What it shows**:
	- `shm` consumers record `0 B` / `0` kernel read ops (payloads arrive via user-space shared memory) and `~741.9 KB` across `10,030` write ops (`10,000` `updates.log` writes + buffered `stdout` flushes), whereas `unix` (`311.2 KB`, `9,959` reads) and `net` (`263.5 KB`, `9,997` reads) explicitly account for per-packet socket reads
	- `io_duration_histogram_us` cleanly isolates I/O latency from synchronization (`futex`): for `io-intensive/shm` consumer, excluding the ~10,000 `futex` calls leaves an exact 50/50 split between `<10us` `write()` calls (`50.0%`) and `<1ms` `fsync()` calls (`49.8%`)

![I/O bytes comparison (consumer)](artefacts/charts/io_bytes_consumer.png)
![I/O operations comparison (consumer)](artefacts/charts/io_ops_consumer.png)
![I/O duration distribution overview (consumer)](artefacts/charts/io_histogram_overview_consumer.png)

## 2. Multi-Process Observation
* **What it does**: extends `observer` to monitor `1 .. MAX_TARGETS` (16) PIDs simultaneously in a single eBPF program (`sudo ./bazel-bin/observer/observer <PID1> [PID2 ...]`) while staying backwards-compatible with single-PID `./run.sh`
* **How it was measured**: `target_slots` (`BPF_MAP_TYPE_HASH`, `tgid -> slot`) maps each watched process to its own entry in the `MAX_TARGETS`-entry `PERCPU_ARRAY` `stats`; `reports/run.sh --all-roles` attaches one `observer` to both `consumer` and `producer` during the same run and demultiplexes the JSONL stream by `"pid"`
* **Example output** (same `timestamp: 1797084822` from `io-intensive-shm-consumer.json` and `io-intensive-shm-producer.json`):
```json
{"timestamp":1797084822,"pid":4567,"syscall_count":4970,"syscall_errors":0,"unmatched_exits":0,"start_failures":0,"syscall_duration_histogram":[3309,8,1650,3,0],"read_bytes":0,"write_bytes":126800,"read_operations":0,"write_operations":1664,"io_errors":0,"io_duration_histogram_us":[1658,6,1650,3,0],"p50_us":7.5,"p99_us":974.4,"p999_us":998.9,"time_in_futex_pct":0.1,"time_in_wait_pct":0.0,"time_in_io_pct":99.9,"involuntary_switches":0,"worst_syscall":{"nr":74,"name":"fsync","duration_us":5736,"ret":0},"diagnosis":"io_bound"}
{"timestamp":1797084822,"pid":4565,"syscall_count":3321,"syscall_errors":0,"unmatched_exits":0,"start_failures":0,"syscall_duration_histogram":[1668,0,1649,4,0],"read_bytes":16384,"write_bytes":45056,"read_operations":4,"write_operations":11,"io_errors":0,"io_duration_histogram_us":[15,0,0,0,0],"p50_us":10.0,"p99_us":983.6,"p999_us":1000.0,"time_in_futex_pct":100.0,"time_in_wait_pct":0.0,"time_in_io_pct":0.0,"involuntary_switches":0,"worst_syscall":{"nr":202,"name":"futex","duration_us":5741,"ret":0},"diagnosis":"futex_contended"}
```
* **What it shows**:
	- direct lockstep correlation between peer processes in the exact same 1-second window: while consumer PID `4567` executes `1,653` slow `fsync` flushes (`diagnosis: "io_bound"`, worst `fsync` = `5,736 us`), producer PID `4565` blocks `1,653` times on the full ring buffer (`diagnosis: "futex_contended"`, worst `futex` = `5,741 us` — matching the consumer's `fsync` stall within `5 us`)
	- halves `--all-roles` benchmark time and avoids running two BPF tracepoint programs per kernel syscall

## 3. Visual Reporting & Automation Tooling (`reports/` + `clean.sh`)
* **What it does**: automates environment setup (`reports/env`), benchmark execution (`--benchmark`, `--stress`, `--benchmark-all`, `--all-roles`), chart generation (`reports/generate.py` with `--log-scale`), Markdown table summaries (`reports/out/summary.md`), and workspace cleanup (`clean.sh`)
* **How it was measured**: reads `results/<workload>-<ipc>-<role>.json` JSONL files produced by `observer`, computes per-run totals, rates, and normalized latency distributions, and renders 200 DPI PNG/SVG figures
* **What it shows**: provides reproducible side-by-side comparisons across workloads, IPC mechanisms, roles, and stress conditions (embedded throughout this report)

## 4. Extra CPU Load Scenario (`stress-ng --cpu 0`)
* **What it does**: runs `cpu-intensive` and `io-intensive` under full CPU saturation (`stress-ng --cpu 0`) via `./reports/run.sh --benchmark-all --all-roles --log-scale` and saves outputs as `results/stress-<workload>-<ipc>-<role>.json` without overwriting baselines
* **How it was measured**: `reports/run.sh` starts `stress-ng --cpu 0` in the background (with an `EXIT` trap for clean teardown), runs each workload/IPC pair, and plots `stress-*` alongside baseline runs
* **Example output** (baseline `io-intensive-shm-consumer.json` vs stressed `stress-io-intensive-shm-consumer.json`):
```json
{"timestamp":1797084822,"pid":4567,"syscall_count":4970,"syscall_errors":0,"unmatched_exits":0,"start_failures":0,"syscall_duration_histogram":[3309,8,1650,3,0],"read_bytes":0,"write_bytes":126800,"read_operations":0,"write_operations":1664,"io_errors":0,"io_duration_histogram_us":[1658,6,1650,3,0],"p50_us":7.5,"p99_us":974.4,"p999_us":998.9,"time_in_futex_pct":0.1,"time_in_wait_pct":0.0,"time_in_io_pct":99.9,"involuntary_switches":0,"worst_syscall":{"nr":74,"name":"fsync","duration_us":5736,"ret":0},"diagnosis":"io_bound"}
{"timestamp":1797084979,"pid":4898,"syscall_count":432,"syscall_errors":0,"unmatched_exits":0,"start_failures":0,"syscall_duration_histogram":[296,3,1,128,4],"read_bytes":0,"write_bytes":6691,"read_operations":0,"write_operations":133,"io_errors":0,"io_duration_histogram_us":[130,3,1,128,4],"p50_us":7.3,"p99_us":9929.7,"p999_us":10000.0,"time_in_futex_pct":0.0,"time_in_wait_pct":0.0,"time_in_io_pct":100.0,"involuntary_switches":66,"worst_syscall":{"nr":74,"name":"fsync","duration_us":11525,"ret":0},"diagnosis":"io_bound"}
```
* **What it shows**:
	- in `cpu-intensive`, CPU saturation roughly doubles wall-clock duration (`shm`: `40s → 90s`, `unix`: `9s → 16s`, `net`: `6s → 11s`), drops syscall throughput by `43.8%–55.6%`, and drives involuntary context switches up sharply (`shm` consumer: `384 → 2,778`, `net` consumer: `20 → 622`) without changing total syscall counts
	- in `io-intensive`, scheduler wakeup delays on `fsync` completion slash syscall throughput by `~90–91%` (`~4,280/s → ~384–417/s`, extending runtime from `7s` to `75–78s`), shift consumer `p99` syscall latency by over `11×` (`~835 us → ~9,640–9,741 us`, moving the `fsync` bucket from `<1ms` into `<10ms`), and push `shm` consumer involuntary switches from `0 → 2,805`

![Baseline vs. Stress impact (consumer)](artefacts/charts/baseline_vs_stress_consumer.png)

## 5. Observer Overhead & `strace -c` Comparison
* **What it does**: measures the runtime overhead of our eBPF `observer` relative to an unobserved baseline and compares both overhead and total syscall counts against `strace -c`
* **How it was measured**: `reports/compare_tools.py` (or `./reports/run.sh --compare-tools` / `--run-all`) runs `cpu-intensive` and `io-intensive` across `shm`, `unix`, and `net` for 3 trials in each mode (`none`, `observer`, `strace -c`), recording mean ± stddev wall-clock time, `%` overhead, syscall count agreement, and the top syscalls reported by `strace -c`
* **Example output** (from `artefacts/charts/tool_comparison.md`):

| Workload | IPC | Baseline (ms) | eBPF Observer (ms) | eBPF Overhead | `strace -c` (ms) | `strace` Overhead | eBPF Syscalls | `strace -c` Syscalls |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cpu-intensive | shm | 39,381.9 | 39,461.0 | +0.2% | 39,295.4 | -0.2% | 8 | 39 |
| cpu-intensive | unix | 8,604.1 | 8,671.8 | +0.8% | 8,585.3 | -0.2% | 15 | 47 |
| cpu-intensive | net | 4,528.3 | 4,546.2 | +0.4% | 4,818.9 | +6.4% | 9,829 | 10,038 |
| io-intensive | shm | 5,735.9 | 5,690.1 | -0.8% | 5,989.3 | +4.4% | 29,693 | 38,843 |
| io-intensive | unix | 5,713.9 | 5,783.8 | +1.2% | 5,913.5 | +3.5% | 29,757 | 30,106 |
| io-intensive | net | 5,761.0 | 5,699.5 | -1.1% | 5,829.7 | +1.2% | 29,800 | 30,108 |

* **What it shows**:
	- our eBPF `observer` runs in-kernel with negligible overhead (`-1.1%` to `+1.2%`, within normal run-to-run noise), whereas `strace -c` incurs measurable `ptrace` stop/resume overhead on high-syscall workloads (`+6.4%` on `cpu-intensive/net`, `+4.4%` on `io-intensive/shm`, `+3.5%` on `io-intensive/unix`)
	- syscall totals match within `~1–2%` on steady-state socket workloads (`29,757` vs `30,106` on `io-intensive/unix`, `29,800` vs `30,108` on `io-intensive/net`; the ~30–300 difference is `execve`/dynamic-linker startup before `observer` attaches), while on `io-intensive/shm` `strace -c` perturbs thread timing enough to trigger nearly twice as many `futex` contentions (`19,523` `futex` calls, inflating total syscalls to `38,843` vs `29,693` under eBPF)
	- dominant syscalls reported by `strace -c` confirm our diagnosis: `recvfrom (10,001)` on `cpu-intensive/net`, `readv (10)` on `cpu-intensive/unix`, `futex + write (10,066) + fsync (10,001)` on `io-intensive/shm`, and `write (10,066) + recvfrom (10,001–10,003) + fsync (10,001)` on `io-intensive/{unix,net}`

![Tracer overhead comparison](artefacts/charts/tool_overhead_comparison.png)
![Syscall count cross-validation](artefacts/charts/tool_syscall_validation.png)

## 6. Latency Percentiles, Time Budgets, Preemption & Automatic Diagnosis
* **What it does**: extends `observer` with interpolated `p50_us`/`p99_us`/`p999_us` latency percentiles, per-category syscall time budgets (`time_in_futex_pct`, `time_in_wait_pct`, `time_in_io_pct`), `involuntary_switches` via `sched_switch`, per-interval `worst_syscall` outlier tracking, and an automatic `diagnosis` label (`io_bound`, `futex_contended`, `futex_with_preemption`, `blocked_in_wait`, `none`)
* **How it was measured**: accumulated per-category nanosecond durations and `worst_syscall` in `on_sys_exit`, counted involuntary preemptions (`prev_state == 0`) in `on_sched_switch`, and computed percentiles/percentages/diagnosis in `observer/main.c`
* **Example output** (from `artefacts/charts/summary.md`):

| Workload | IPC | Role | p50 (us) | p99 (us) | p99.9 (us) | Futex % | Wait % | I/O % | Invol. Switches | Worst Syscall | Diagnosis |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| cpu-intensive | shm | consumer | 0.2 | 1.4 | 1.4 | 0.0% | 0.0% | 0.0% | 384 | `munmap` (83 us) | `none` |
| cpu-intensive | unix | consumer | 6.2 | 11.1 | 11.1 | 0.0% | 0.0% | 11.4% | 51 | `readv` (28 us) | `io_bound` |
| cpu-intensive | net | consumer | 4.2 | 8.2 | 20.8 | 0.0% | 0.0% | 79.2% | 20 | `recvfrom` (380 us) | `io_bound` |
| io-intensive | shm | consumer | 6.4 | 834.3 | 855.2 | 0.1% | 0.0% | 85.6% | 0 | `fsync` (5,736 us) | `io_bound` |
| io-intensive | shm | producer | 8.6 | 842.0 | 855.9 | 85.7% | 0.0% | 0.0% | 0 | `futex` (5,755 us) | `futex_contended` |
| io-intensive | unix | consumer | 6.4 | 834.6 | 855.5 | 0.0% | 0.0% | 85.7% | 1 | `fsync` (5,738 us) | `io_bound` |
| io-intensive | unix | producer | 4.3 | 8.5 | 8,571.4 | 0.0% | 0.0% | 85.7% | 1 | `sendto` (127,680 us) | `io_bound` |
| io-intensive | net | consumer | 6.4 | 834.8 | 855.5 | 0.0% | 0.0% | 85.7% | 0 | `fsync` (5,812 us) | `io_bound` |
| io-intensive | iovec | consumer | 8.5 | 842.1 | 856.3 | 0.0% | 0.0% | 85.7% | 0 | `fsync` (5,672 us) | `io_bound` |
| stress-io-intensive | shm | consumer | 7.5 | 9,741.0 | 9,959.3 | 0.0% | 0.0% | 100.0% | 2,805 | `fsync` (19,981 us) | `io_bound` |
| stress-io-intensive | unix | consumer | 7.5 | 9,651.0 | 9,845.9 | 0.0% | 0.0% | 98.7% | 1 | `fsync` (36,614 us) | `io_bound` |
| stress-io-intensive | net | consumer | 7.5 | 9,640.4 | 9,842.4 | 0.0% | 0.0% | 98.7% | 0 | `fsync` (36,284 us) | `io_bound` |

* **What it shows**:
	- every `io-intensive` consumer diagnoses automatically as `io_bound` (`85.6%–100.0%` of syscall time in I/O) with `fsync` (`5.7–5.8 ms` baseline, `20.0–36.6 ms` stressed) pinpointed as the worst tail-latency syscall
	- `io-intensive/shm` producer diagnoses as `futex_contended` (`85.7%` futex time, worst `futex` = `5,755 us`), while `io-intensive/unix` producer reveals socket-buffer backpressure via `sendto` outliers (`127.7 ms` baseline, `1.77 s` stressed), and `cpu-intensive/shm` diagnoses as `none` (pure user-space CPU bound, where `stress-ng` spikes involuntary preemptions from `384 → 2,778`)

![Syscall latency percentiles (consumer)](artefacts/charts/latency_percentiles_consumer.png)
![Syscall time budget & diagnosis (consumer)](artefacts/charts/time_budget_consumer.png)
![Involuntary context switches & worst syscall outlier (consumer)](artefacts/charts/preemption_and_outliers_consumer.png)

## 7. Application-Level Latency Correlation (`updates.log`)
* **What it does**: parses per-message end-to-end latencies (`[latency: N ns]`) logged by `io-intensive` consumers to `updates.log` and correlates application `p50`/`p95`/`p99` against kernel syscall `p99` and I/O time
* **How it was measured**: after each `io-intensive` run, `reports/run.sh` invokes `reports/lib/app_latency.py` to summarize `updates.log` into `results/app_latency-<workload>-<ipc>.json`; `reports/generate.py` joins it with the matching eBPF consumer run
* **Example output** (from `artefacts/charts/summary.md`):

| Workload | IPC | Messages | App p50 (us) | App p95 (us) | App p99 (us) | App Max (us) | Kernel p99 (us) | Kernel I/O % | Diagnosis |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| io-intensive | shm | 10,000 | 58,900.6 | 62,882.7 | 463,207.5 | 532,229.8 | 834.3 | 85.6% | `io_bound` |
| io-intensive | unix | 10,000 | 98,018.7 | 152,294.2 | 158,899.8 | 186,043.3 | 834.6 | 85.7% | `io_bound` |
| io-intensive | net | 10,000 | 2,934,450.0 | 5,565,392.5 | 5,788,503.8 | 5,850,517.1 | 834.8 | 85.7% | `io_bound` |
| io-intensive | iovec | 10,000 | 2,713,997.8 | 5,261,087.6 | 5,486,823.4 | 5,558,011.2 | 842.1 | 85.7% | `io_bound` |
| stress-io-intensive | shm | 10,000 | 779,995.9 | 842,822.0 | 864,980.5 | 1,011,683.9 | 9,741.0 | 100.0% | `io_bound` |
| stress-io-intensive | unix | 10,000 | 1,328,862.5 | 2,092,801.6 | 2,219,750.7 | 2,328,762.9 | 9,651.0 | 98.7% | `io_bound` |
| stress-io-intensive | net | 10,000 | 38,197,623.8 | 70,260,893.6 | 73,444,498.5 | 74,192,372.2 | 9,640.4 | 98.7% | `io_bound` |
| stress-io-intensive | iovec | 10,000 | 38,016,057.7 | 72,459,926.2 | 75,102,925.4 | 76,049,834.0 | 9,721.4 | 98.7% | `io_bound` |

* **What it shows**:
	- although per-syscall kernel `p99` is nearly identical across all four IPCs (`~834–842 us` baseline, `~9.6–9.7 ms` stressed — dictated by `fsync`), end-to-end application message latency differs by nearly **2 orders of magnitude** across IPCs (`58.9 ms` `shm` and `98.0 ms` `unix` p50 vs `2.93 s` `net` and `2.71 s` `iovec` p50) because producers stamp `PacketData.timestamp` right before enqueueing/sending: `shm`'s small ring buffer and `unix`'s ~212 KB socket buffer backpressure the producer so timestamps stay fresh, whereas TCP buffers all 10,000 already-timestamped packets in kernel memory while the consumer drains them at ~1,700 `fsync`s/s over ~5.8s
	- under `stress-ng`, the `~11.6×` jump in kernel `fsync` `p99` (`~835 us → ~9.7 ms`) propagates directly into an `~11–14×` jump in end-to-end application latency across every IPC (`net` p99: `5.79 s → 73.44 s`, `unix` p99: `158.9 ms → 2.22 s`)

![Application vs. kernel latency correlation](artefacts/charts/app_vs_kernel_latency.png)

## 8. Batched Vector I/O (`io-intensive/net-sock-iovec`)
* **What it does**: benchmarks the 64-packet batched `writev`/`readv` TCP variant (`net-iovec-{producer,consumer}`) alongside single-packet `net` (`send`/`recv`), `unix`, and `shm`
* **How it was measured**: wired into `reports/run.sh` as IPC `iovec` (for both baseline and `stress-io-intensive`), producing `results/io-intensive-iovec-*.json` and `results/app_latency-io-intensive-iovec.json`
* **Example output**: see `iovec` rows in the Syscall Activity, I/O Activity, and Application vs. Kernel Latency tables above
* **What it shows**:
	- batching 64 packets per `readv` cuts consumer socket read operations by `98.4%` (`9,997 → 160` read ops for the same `~262 KB` payload) and reduces total consumer syscalls by `32.9%` (`30,054 → 20,172`)
	- however, total runtime (`7s` baseline, `77s` stressed) and end-to-end message latency improve by only `~5–7%` (`App p99`: `5.79 s → 5.49 s`) because `classify_io_syscall` and `time_in_io_pct` (`85.7%`) show that the `10,000` per-message `fsync()` calls — not socket read syscall overhead — remain the true bottleneck
