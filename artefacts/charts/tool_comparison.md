# Observer Overhead & `strace -c` Comparison

## 1. Runtime & Overhead Summary

| Workload | IPC | Baseline (ms) | eBPF Observer (ms) | eBPF Overhead | `strace -c` (ms) | `strace` Overhead |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| cpu-intensive | shm | 39,381.9 | 39,461.0 | +0.2% | 39,295.4 | -0.2% |
| cpu-intensive | unix | 8,604.1 | 8,671.8 | +0.8% | 8,585.3 | -0.2% |
| cpu-intensive | net | 4,528.3 | 4,546.2 | +0.4% | 4,818.9 | +6.4% |
| io-intensive | shm | 5,735.9 | 5,690.1 | -0.8% | 5,989.3 | +4.4% |
| io-intensive | unix | 5,713.9 | 5,783.8 | +1.2% | 5,913.5 | +3.5% |
| io-intensive | net | 5,761.0 | 5,699.5 | -1.1% | 5,829.7 | +1.2% |

## 2. Syscall Count Validation & Top Syscalls (`strace -c`)

| Workload | IPC | eBPF Syscalls | `strace -c` Syscalls | Top Syscalls (`strace -c`) |
| :--- | :--- | ---: | ---: | :--- |
| cpu-intensive | shm | 8 | 39 | `mmap` (8), `close` (3), `fstat` (3), `mprotect` (3), `brk` (3) |
| cpu-intensive | unix | 15 | 47 | `readv` (10), `mmap` (7), `close` (3), `fstat` (3), `mprotect` (3) |
| cpu-intensive | net | 9,829 | 10,038 | `recvfrom` (10,001), `mmap` (7), `mprotect` (3), `fstat` (3), `brk` (3) |
| io-intensive | shm | 29,693 | 38,843 | `futex` (19,523), `write` (10,066), `fsync` (10,001), `mmap` (8), `openat` (4) |
| io-intensive | unix | 29,757 | 30,106 | `write` (10,066), `fsync` (10,001), `recvfrom` (10,001), `mmap` (7), `close` (4) |
| io-intensive | net | 29,800 | 30,108 | `write` (10,066), `recvfrom` (10,003), `fsync` (10,001), `mmap` (7), `close` (4) |

## 3. Charts

![tool overhead comparison](tool_overhead_comparison.png)

![tool syscall validation](tool_syscall_validation.png)
