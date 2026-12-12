/* Types shared by observer.bpf.c and main.c. */
#ifndef OBSERVER_H
#define OBSERVER_H

/* Maximum number of PIDs observed simultaneously by one instance. */
#define MAX_TARGETS 16

/* <10us, <100us, <1ms, <10ms, >=10ms */
#define SYSCALL_HIST_BUCKETS 5
#define IO_HIST_BUCKETS SYSCALL_HIST_BUCKETS

struct syscall_stats {
	/* Completed syscalls, bucketed by duration. */
	__u64 duration_hist[SYSCALL_HIST_BUCKETS];
	/* Negative return values. */
	__u64 errors;
	/* Exits without a recorded entry. */
	__u64 unmatched_exits;
	/* Entry timestamps that could not be stored. */
	__u64 start_failures;

	// number of bytes moved into user space
	__u64 read_bytes;
	// number of bytes moved into kernel space
	__u64 write_bytes;
	// number of operations that move bytes into user space
	__u64 read_operations;
	// number of operations that move bytes into kernel space
	__u64 write_operations;
	// separate error counter for I/O operations
	__u64 io_errors;
	// histogram array for completed I/O operations, bucketed by duration
	__u64 io_duration_hist[IO_HIST_BUCKETS];

	// time budgets per category
	__u64 futex_time_ns;
    __u64 wait_time_ns;
    __u64 io_time_ns;
    __u64 other_time_ns;

    // number of involuntary context switches
    __u64 involuntary_switches;
};

// worst syscall in a given interval
struct outlier {
    __u64 duration_ns;
    __u32 nr;
    __s32 ret;
};

#endif /* OBSERVER_H */
