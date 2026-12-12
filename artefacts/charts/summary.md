# eBPF Observer — Visual Report Summary

## 1. Syscall Activity Summary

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
| stress-cpu-intensive | shm | consumer | 90 | 8 | 0.1 | 8 | 1 | 0 | 0 |
| stress-cpu-intensive | shm | producer | 90 | 7 | 0.1 | 7 | 1 | 0 | 0 |
| stress-cpu-intensive | unix | consumer | 16 | 15 | 0.9 | 9 | 1 | 1 | 0 |
| stress-cpu-intensive | unix | producer | 16 | 15 | 0.9 | 15 | 0 | 0 | 0 |
| stress-cpu-intensive | net | consumer | 11 | 9,927 | 902.5 | 1,227 | 1 | 0 | 0 |
| stress-cpu-intensive | net | producer | 11 | 9,911 | 901.0 | 1,191 | 0 | 0 | 0 |
| stress-io-intensive | shm | consumer | 75 | 31,264 | 416.9 | 595 | 0 | 1 | 0 |
| stress-io-intensive | shm | producer | 75 | 21,226 | 283.0 | 408 | 0 | 1 | 0 |
| stress-io-intensive | unix | consumer | 78 | 29,971 | 384.2 | 535 | 0 | 1 | 0 |
| stress-io-intensive | unix | producer | 78 | 9,815 | 125.8 | 212 | 0 | 1 | 0 |
| stress-io-intensive | net | consumer | 75 | 29,982 | 399.8 | 577 | 0 | 1 | 0 |
| stress-io-intensive | net | producer | 75 | 0 | 0.0 | 0 | 0 | 0 | 0 |
| stress-io-intensive | iovec | consumer | 77 | 20,167 | 261.9 | 371 | 0 | 1 | 0 |
| stress-io-intensive | iovec | producer | 77 | 0 | 0.0 | 0 | 0 | 0 | 0 |

## 2. Syscall Duration Distribution (%)

| Workload | IPC | Role | <10us | <100us | <1ms | <10ms | >=10ms |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| market-data | unix | consumer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| market-data | unix | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| market-data | net | consumer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| market-data | net | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | shm | consumer | 75.0% | 25.0% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | shm | producer | 85.7% | 0.0% | 14.3% | 0.0% | 0.0% |
| cpu-intensive | unix | consumer | 33.3% | 66.7% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | unix | producer | 86.7% | 13.3% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | net | consumer | 99.9% | 0.1% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | net | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| io-intensive | shm | consumer | 66.5% | 0.1% | 33.3% | 0.0% | 0.0% |
| io-intensive | shm | producer | 50.2% | 0.0% | 49.7% | 0.0% | 0.0% |
| io-intensive | unix | consumer | 66.6% | 0.1% | 33.2% | 0.0% | 0.0% |
| io-intensive | unix | producer | 99.5% | 0.0% | 0.0% | 0.0% | 0.5% |
| io-intensive | net | consumer | 66.6% | 0.1% | 33.2% | 0.0% | 0.0% |
| io-intensive | net | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| io-intensive | iovec | consumer | 50.4% | 0.2% | 49.4% | 0.0% | 0.0% |
| io-intensive | iovec | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | shm | consumer | 75.0% | 12.5% | 12.5% | 0.0% | 0.0% |
| stress-cpu-intensive | shm | producer | 57.1% | 42.9% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | unix | consumer | 26.7% | 73.3% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | unix | producer | 26.7% | 73.3% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | net | consumer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | net | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-io-intensive | shm | consumer | 67.3% | 0.8% | 0.7% | 31.0% | 0.2% |
| stress-io-intensive | shm | producer | 53.5% | 0.1% | 1.0% | 44.8% | 0.7% |
| stress-io-intensive | unix | consumer | 65.9% | 0.9% | 0.4% | 32.5% | 0.3% |
| stress-io-intensive | unix | producer | 99.5% | 0.0% | 0.0% | 0.0% | 0.5% |
| stress-io-intensive | net | consumer | 65.8% | 1.0% | 0.3% | 32.7% | 0.3% |
| stress-io-intensive | net | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-io-intensive | iovec | consumer | 48.3% | 2.2% | 0.4% | 48.7% | 0.4% |
| stress-io-intensive | iovec | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## 3. I/O Activity Summary

| Workload | IPC | Role | Read Bytes | Write Bytes | Read Ops | Write Ops | I/O Errors |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| market-data | unix | consumer | 0 B | 0 B | 0 | 0 | 0 |
| market-data | unix | producer | 0 B | 0 B | 0 | 0 | 0 |
| market-data | net | consumer | 0 B | 0 B | 0 | 0 | 0 |
| market-data | net | producer | 0 B | 0 B | 0 | 0 | 0 |
| cpu-intensive | shm | consumer | 0 B | 35 B | 0 | 1 | 0 |
| cpu-intensive | shm | producer | 0 B | 35 B | 0 | 1 | 0 |
| cpu-intensive | unix | consumer | 35.1 KB | 35 B | 9 | 1 | 0 |
| cpu-intensive | unix | producer | 0 B | 39.1 KB | 0 | 11 | 0 |
| cpu-intensive | net | consumer | 38.9 KB | 35 B | 9,949 | 1 | 0 |
| cpu-intensive | net | producer | 0 B | 38.9 KB | 0 | 9,949 | 0 |
| io-intensive | shm | consumer | 0 B | 741.9 KB | 0 | 10,030 | 0 |
| io-intensive | shm | producer | 90.2 KB | 262.6 KB | 24 | 66 | 0 |
| io-intensive | unix | consumer | 311.2 KB | 746.3 KB | 9,959 | 10,024 | 0 |
| io-intensive | unix | producer | 90.2 KB | 562.4 KB | 24 | 9,785 | 0 |
| io-intensive | net | consumer | 263.5 KB | 760.9 KB | 9,997 | 10,060 | 0 |
| io-intensive | net | producer | 0 B | 0 B | 0 | 0 | 0 |
| io-intensive | iovec | consumer | 262.0 KB | 759.6 KB | 160 | 10,037 | 0 |
| io-intensive | iovec | producer | 0 B | 0 B | 0 | 0 | 0 |
| stress-cpu-intensive | shm | consumer | 0 B | 35 B | 0 | 1 | 0 |
| stress-cpu-intensive | shm | producer | 0 B | 35 B | 0 | 1 | 0 |
| stress-cpu-intensive | unix | consumer | 35.1 KB | 35 B | 9 | 1 | 0 |
| stress-cpu-intensive | unix | producer | 0 B | 39.1 KB | 0 | 11 | 0 |
| stress-cpu-intensive | net | consumer | 38.8 KB | 35 B | 9,921 | 1 | 0 |
| stress-cpu-intensive | net | producer | 0 B | 38.8 KB | 0 | 9,908 | 0 |
| stress-io-intensive | shm | consumer | 0 B | 751.4 KB | 0 | 10,025 | 0 |
| stress-io-intensive | shm | producer | 90.2 KB | 262.6 KB | 24 | 66 | 0 |
| stress-io-intensive | unix | consumer | 311.5 KB | 758.5 KB | 9,968 | 10,033 | 0 |
| stress-io-intensive | unix | producer | 90.2 KB | 562.4 KB | 24 | 9,786 | 0 |
| stress-io-intensive | net | consumer | 262.9 KB | 769.9 KB | 9,973 | 10,036 | 0 |
| stress-io-intensive | net | producer | 0 B | 0 B | 0 | 0 | 0 |
| stress-io-intensive | iovec | consumer | 262.0 KB | 769.7 KB | 160 | 10,035 | 0 |
| stress-io-intensive | iovec | producer | 0 B | 0 B | 0 | 0 | 0 |

## 4. I/O Duration Distribution (%)

| Workload | IPC | Role | <10us | <100us | <1ms | <10ms | >=10ms |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| market-data | unix | consumer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| market-data | unix | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| market-data | net | consumer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| market-data | net | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | shm | consumer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | shm | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | unix | consumer | 10.0% | 90.0% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | unix | producer | 90.9% | 9.1% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | net | consumer | 99.9% | 0.1% | 0.0% | 0.0% | 0.0% |
| cpu-intensive | net | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| io-intensive | shm | consumer | 50.0% | 0.1% | 49.8% | 0.0% | 0.0% |
| io-intensive | shm | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| io-intensive | unix | consumer | 66.6% | 0.1% | 33.2% | 0.0% | 0.0% |
| io-intensive | unix | producer | 99.5% | 0.0% | 0.0% | 0.0% | 0.5% |
| io-intensive | net | consumer | 66.6% | 0.1% | 33.2% | 0.0% | 0.0% |
| io-intensive | net | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| io-intensive | iovec | consumer | 50.4% | 0.2% | 49.4% | 0.0% | 0.0% |
| io-intensive | iovec | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | shm | consumer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | shm | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | unix | consumer | 10.0% | 90.0% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | unix | producer | 18.2% | 81.8% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | net | consumer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-cpu-intensive | net | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-io-intensive | shm | consumer | 49.0% | 1.2% | 1.0% | 48.4% | 0.4% |
| stress-io-intensive | shm | producer | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-io-intensive | unix | consumer | 65.9% | 0.9% | 0.4% | 32.5% | 0.3% |
| stress-io-intensive | unix | producer | 99.5% | 0.0% | 0.0% | 0.0% | 0.5% |
| stress-io-intensive | net | consumer | 65.8% | 1.0% | 0.3% | 32.7% | 0.3% |
| stress-io-intensive | net | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| stress-io-intensive | iovec | consumer | 48.3% | 2.2% | 0.4% | 48.7% | 0.4% |
| stress-io-intensive | iovec | producer | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## 5. Latency Percentiles, Time Budget & Diagnosis

| Workload | IPC | Role | p50 (us) | p99 (us) | p99.9 (us) | Futex % | Wait % | I/O % | Invol. Switches | Worst Syscall | Diagnosis |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| market-data | unix | consumer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |
| market-data | unix | producer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |
| market-data | net | consumer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |
| market-data | net | producer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |
| cpu-intensive | shm | consumer | 0.2 | 1.4 | 1.4 | 0.0% | 0.0% | 0.0% | 384 | `munmap` (83 us) | `none` |
| cpu-intensive | shm | producer | 0.1 | 0.2 | 0.2 | 0.0% | 0.0% | 0.0% | 110 | `munmap` (227 us) | `none` |
| cpu-intensive | unix | consumer | 6.2 | 11.1 | 11.1 | 0.0% | 0.0% | 11.4% | 51 | `readv` (28 us) | `io_bound` |
| cpu-intensive | unix | producer | 0.6 | 6.1 | 6.1 | 0.0% | 0.0% | 8.7% | 59 | `writev` (17 us) | `io_bound` |
| cpu-intensive | net | consumer | 4.2 | 8.2 | 20.8 | 0.0% | 0.0% | 79.2% | 20 | `recvfrom` (380 us) | `io_bound` |
| cpu-intensive | net | producer | 4.2 | 8.2 | 8.3 | 0.0% | 0.0% | 77.7% | 50 | `sendto` (32 us) | `io_bound` |
| io-intensive | shm | consumer | 6.4 | 834.3 | 855.2 | 0.1% | 0.0% | 85.6% | 0 | `fsync` (5,736 us) | `io_bound` |
| io-intensive | shm | producer | 8.6 | 842.0 | 855.9 | 85.7% | 0.0% | 0.0% | 0 | `futex` (5,755 us) | `futex_contended` |
| io-intensive | unix | consumer | 6.4 | 834.6 | 855.5 | 0.0% | 0.0% | 85.7% | 1 | `fsync` (5,738 us) | `io_bound` |
| io-intensive | unix | producer | 4.3 | 8.5 | 8,571.4 | 0.0% | 0.0% | 85.7% | 1 | `sendto` (127,680 us) | `io_bound` |
| io-intensive | net | consumer | 6.4 | 834.8 | 855.5 | 0.0% | 0.0% | 85.7% | 0 | `fsync` (5,812 us) | `io_bound` |
| io-intensive | net | producer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |
| io-intensive | iovec | consumer | 8.5 | 842.1 | 856.3 | 0.0% | 0.0% | 85.7% | 0 | `fsync` (5,672 us) | `io_bound` |
| io-intensive | iovec | producer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |
| stress-cpu-intensive | shm | consumer | 0.1 | 1.1 | 1.1 | 0.0% | 0.0% | 0.0% | 2,778 | `nr#87` (118 us) | `none` |
| stress-cpu-intensive | shm | producer | 0.1 | 0.8 | 0.8 | 0.0% | 0.0% | 0.0% | 2,800 | `munmap` (32 us) | `none` |
| stress-cpu-intensive | unix | consumer | 3.6 | 9.1 | 9.1 | 0.0% | 0.0% | 6.3% | 235 | `nr#12` (28 us) | `io_bound` |
| stress-cpu-intensive | unix | producer | 2.2 | 5.7 | 5.7 | 0.0% | 0.0% | 4.9% | 252 | `writev` (34 us) | `io_bound` |
| stress-cpu-intensive | net | consumer | 4.5 | 9.0 | 17.3 | 0.0% | 0.0% | 88.2% | 622 | `close` (68 us) | `io_bound` |
| stress-cpu-intensive | net | producer | 4.1 | 8.1 | 12.3 | 0.0% | 0.0% | 80.2% | 303 | `nr#48` (49 us) | `io_bound` |
| stress-io-intensive | shm | consumer | 7.5 | 9,741.0 | 9,959.3 | 0.0% | 0.0% | 100.0% | 2,805 | `fsync` (19,981 us) | `io_bound` |
| stress-io-intensive | shm | producer | 9.3 | 9,753.1 | 9,854.0 | 98.7% | 0.0% | 0.0% | 1 | `futex` (19,997 us) | `futex_contended` |
| stress-io-intensive | unix | consumer | 7.5 | 9,651.0 | 9,845.9 | 0.0% | 0.0% | 98.7% | 1 | `fsync` (36,614 us) | `io_bound` |
| stress-io-intensive | unix | producer | 3.0 | 6.0 | 7.2 | 0.0% | 0.0% | 60.3% | 0 | `sendto` (1,771,783 us) | `io_bound` |
| stress-io-intensive | net | consumer | 7.5 | 9,640.4 | 9,842.4 | 0.0% | 0.0% | 98.7% | 0 | `fsync` (36,284 us) | `io_bound` |
| stress-io-intensive | net | producer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |
| stress-io-intensive | iovec | consumer | 66.8 | 9,721.4 | 9,836.7 | 0.0% | 0.0% | 98.7% | 0 | `fsync` (22,612 us) | `io_bound` |
| stress-io-intensive | iovec | producer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0 | — | `none` |

## 6. Application vs. Kernel Latency Correlation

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

## 7. Baseline vs. Stress Impact (`stress-ng --cpu 0`)

| Workload | IPC | Role | Avg/s (Base → Stress) | p99 us (Base → Stress) | Invol. Switches (Base → Stress) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| cpu-intensive | shm | consumer | 0.2 → 0.1 (-55.6%) | 1.4 → 1.1 | 384 → 2,778 |
| cpu-intensive | shm | producer | 0.2 → 0.1 (-55.6%) | 0.2 → 0.8 | 110 → 2,800 |
| cpu-intensive | unix | consumer | 1.7 → 0.9 (-43.8%) | 11.1 → 9.1 | 51 → 235 |
| cpu-intensive | unix | producer | 1.7 → 0.9 (-43.8%) | 6.1 → 5.7 | 59 → 252 |
| cpu-intensive | net | consumer | 1,659.2 → 902.5 (-45.6%) | 8.2 → 9.0 | 20 → 622 |
| cpu-intensive | net | producer | 1,658.7 → 901.0 (-45.7%) | 8.2 → 8.1 | 50 → 303 |
| io-intensive | shm | consumer | 4,266.3 → 416.9 (-90.2%) | 834.3 → 9,741.0 | 0 → 2,805 |
| io-intensive | shm | producer | 2,831.6 → 283.0 (-90.0%) | 842.0 → 9,753.1 | 0 → 1 |
| io-intensive | unix | consumer | 4,277.7 → 384.2 (-91.0%) | 834.6 → 9,651.0 | 1 → 1 |
| io-intensive | unix | producer | 1,402.0 → 125.8 (-91.0%) | 8.5 → 6.0 | 1 → 0 |
| io-intensive | net | consumer | 4,293.4 → 399.8 (-90.7%) | 834.8 → 9,640.4 | 0 → 0 |
| io-intensive | net | producer | 0.0 → 0.0 | 0.0 → 0.0 | 0 → 0 |
| io-intensive | iovec | consumer | 2,881.7 → 261.9 (-90.9%) | 842.1 → 9,721.4 | 0 → 0 |
| io-intensive | iovec | producer | 0.0 → 0.0 | 0.0 → 0.0 | 0 → 0 |

## 8. Generated Charts

### ipc syscalls consumer

![ipc syscalls consumer](ipc_syscalls_consumer.png)

### histogram overview consumer

![histogram overview consumer](histogram_overview_consumer.png)

### histogram market-data consumer

![histogram market-data consumer](histogram_market-data_consumer.png)

### histogram cpu-intensive consumer

![histogram cpu-intensive consumer](histogram_cpu-intensive_consumer.png)

### histogram io-intensive consumer

![histogram io-intensive consumer](histogram_io-intensive_consumer.png)

### histogram stress-cpu-intensive consumer

![histogram stress-cpu-intensive consumer](histogram_stress-cpu-intensive_consumer.png)

### histogram stress-io-intensive consumer

![histogram stress-io-intensive consumer](histogram_stress-io-intensive_consumer.png)

### timeseries market-data consumer

![timeseries market-data consumer](timeseries_market-data_consumer.png)

### timeseries cpu-intensive consumer

![timeseries cpu-intensive consumer](timeseries_cpu-intensive_consumer.png)

### timeseries io-intensive consumer

![timeseries io-intensive consumer](timeseries_io-intensive_consumer.png)

### timeseries stress-cpu-intensive consumer

![timeseries stress-cpu-intensive consumer](timeseries_stress-cpu-intensive_consumer.png)

### timeseries stress-io-intensive consumer

![timeseries stress-io-intensive consumer](timeseries_stress-io-intensive_consumer.png)

### io bytes consumer

![io bytes consumer](io_bytes_consumer.png)

### io ops consumer

![io ops consumer](io_ops_consumer.png)

### io histogram overview consumer

![io histogram overview consumer](io_histogram_overview_consumer.png)

### latency percentiles consumer

![latency percentiles consumer](latency_percentiles_consumer.png)

### time budget consumer

![time budget consumer](time_budget_consumer.png)

### preemption and outliers consumer

![preemption and outliers consumer](preemption_and_outliers_consumer.png)

### baseline vs stress consumer

![baseline vs stress consumer](baseline_vs_stress_consumer.png)

### ipc syscalls producer

![ipc syscalls producer](ipc_syscalls_producer.png)

### histogram overview producer

![histogram overview producer](histogram_overview_producer.png)

### histogram market-data producer

![histogram market-data producer](histogram_market-data_producer.png)

### histogram cpu-intensive producer

![histogram cpu-intensive producer](histogram_cpu-intensive_producer.png)

### histogram io-intensive producer

![histogram io-intensive producer](histogram_io-intensive_producer.png)

### histogram stress-cpu-intensive producer

![histogram stress-cpu-intensive producer](histogram_stress-cpu-intensive_producer.png)

### histogram stress-io-intensive producer

![histogram stress-io-intensive producer](histogram_stress-io-intensive_producer.png)

### timeseries market-data producer

![timeseries market-data producer](timeseries_market-data_producer.png)

### timeseries cpu-intensive producer

![timeseries cpu-intensive producer](timeseries_cpu-intensive_producer.png)

### timeseries io-intensive producer

![timeseries io-intensive producer](timeseries_io-intensive_producer.png)

### timeseries stress-cpu-intensive producer

![timeseries stress-cpu-intensive producer](timeseries_stress-cpu-intensive_producer.png)

### timeseries stress-io-intensive producer

![timeseries stress-io-intensive producer](timeseries_stress-io-intensive_producer.png)

### io bytes producer

![io bytes producer](io_bytes_producer.png)

### io ops producer

![io ops producer](io_ops_producer.png)

### io histogram overview producer

![io histogram overview producer](io_histogram_overview_producer.png)

### latency percentiles producer

![latency percentiles producer](latency_percentiles_producer.png)

### time budget producer

![time budget producer](time_budget_producer.png)

### preemption and outliers producer

![preemption and outliers producer](preemption_and_outliers_producer.png)

### baseline vs stress producer

![baseline vs stress producer](baseline_vs_stress_producer.png)

### app vs kernel latency

![app vs kernel latency](app_vs_kernel_latency.png)
