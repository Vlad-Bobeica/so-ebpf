#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <asm/unistd.h> // defines for syscall numbers
#include "observer.h"

#define NSEC_PER_USEC 1000ULL
#define NSEC_PER_MSEC 1000000ULL

char LICENSE[] SEC("license") = "Dual BSD/GPL";

/* Watched process TGIDs mapped to their stats slot [0, MAX_TARGETS). */
struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, MAX_TARGETS);
	__type(key, __u32);   /* tgid */
	__type(value, __u32); /* slot index */
} target_slots SEC(".maps");

/* Syscall entry time per thread */
struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, 16384);
	__type(key, __u64);   /* pid_tgid */
	__type(value, __u64); /* entry time, ns */
} syscall_start SEC(".maps");

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, MAX_TARGETS);
	__type(key, __u32);
	__type(value, struct syscall_stats);
} stats SEC(".maps");

static __always_inline __u32 *lookup_target_slot(__u64 pid_tgid)
{
	__u32 tgid = (__u32)(pid_tgid >> 32);

	return bpf_map_lookup_elem(&target_slots, &tgid);
}

static __always_inline struct syscall_stats *slot_cpu_stats(__u32 slot)
{
	return bpf_map_lookup_elem(&stats, &slot);
}

static __always_inline __u32 duration_bucket(__u64 ns)
{
	// < 10 us -> bucket 0
	if (ns < 10ULL * NSEC_PER_USEC)
		return 0;
	// < 100 us -> bucket 1
	if (ns < 100ULL * NSEC_PER_USEC)
		return 1;
	// < 1 ms -> bucket 2
	if (ns < NSEC_PER_MSEC)
		return 2;
	// < 10 ms -> bucket 3
	if (ns < 10ULL * NSEC_PER_MSEC)
		return 3;
	// >= 10 ms (no upper bound) -> bucket 4
	return 4;
}

// for classification of syscall by which I/O type it is
enum io_type {
	IO_NONE = 0, // not an I/O syscall
	IO_READ,     // moves bytes into user space
	IO_WRITE,    // moves bytes out of user space
	IO_OTHER,    // I/O op with no byte count (fsync family)
};

static __always_inline enum io_type classify_io_syscall(long nr)
{
	switch (nr) {
	case __NR_read:
	case __NR_pread64:
	case __NR_readv:
	case __NR_preadv:
		return IO_READ;
	case __NR_write:
	case __NR_pwrite64:
	case __NR_writev:
	case __NR_pwritev:
		return IO_WRITE;
	case __NR_fsync:
	case __NR_fdatasync:
	case __NR_sync_file_range:
		return IO_OTHER;
	default:
		return IO_NONE;
	}
}

SEC("tracepoint/raw_syscalls/sys_enter")
int on_sys_enter(void *ctx)
{
	// pid of process that triggered the tracepoint
	__u64 pid_tgid = bpf_get_current_pid_tgid();
	__u32 *slot = lookup_target_slot(pid_tgid);
	if (!slot) // filter out if not a watched target
		return 0;

	// timestamp of entry
	__u64 ts = bpf_ktime_get_ns();

	// insert timestamp into syscall_start map
	int err = bpf_map_update_elem(&syscall_start, &pid_tgid, &ts, BPF_ANY);
	if (err) {
		// get current CPU's struct syscall_stats for this target's slot
		struct syscall_stats *s = slot_cpu_stats(*slot);
		if (s) // mandatory for ebpf verifier
			s->start_failures += 1;
	}

	return 0;
}

SEC("tracepoint/raw_syscalls/sys_exit")
int on_sys_exit(struct trace_event_raw_sys_exit *ctx)
{
	// pid of process that triggered the tracepoint
	__u64 pid_tgid = bpf_get_current_pid_tgid();
	__u32 *slot = lookup_target_slot(pid_tgid);
	if (!slot) // filter out if not a watched target
		return 0;

	// get current CPU's struct syscall_stats for this target's slot
	struct syscall_stats *s = slot_cpu_stats(*slot);
	if (!s)
		return 0;

	// look for the pointer to the entry timestamp
	__u64 *tsp = bpf_map_lookup_elem(&syscall_start, &pid_tgid);
	if (!tsp) {
		s->unmatched_exits += 1;
		return 0;
	}

	__u64 delta = bpf_ktime_get_ns() - *tsp;
	// need to delete entry on syscall exit
	bpf_map_delete_elem(&syscall_start, &pid_tgid);

	// get bucket for given duration and add data to the histogram
	__u32 bucket = duration_bucket(delta);
	s->duration_hist[bucket] += 1;

	// check if syscall produced error
	if (ctx->ret < 0)
		s->errors += 1;

	// get type of I/O syscall (IO_NONE if not I/O)
	enum io_type io_syscall = classify_io_syscall(ctx->id);
	if (io_syscall == IO_NONE)
		return 0;

	// increment number of read or write operations
	if (io_syscall == IO_READ)
		s->read_operations += 1;
	else if (io_syscall == IO_WRITE)
		s->write_operations += 1;

	// on successful syscall, get return value which represents number of bytes read/written
	if (ctx->ret < 0) {
		s->io_errors += 1;
	} else {
		if (io_syscall == IO_READ)
			s->read_bytes += (__u64)ctx->ret;
		else if (io_syscall == IO_WRITE)
			s->write_bytes += (__u64)ctx->ret;
	}

	// add data to I/O histogram
	s->io_duration_hist[bucket] += 1;

	return 0;
}

SEC("tracepoint/sched/sched_process_exit")
int on_thread_exit(void *ctx)
{
	// pid of process that triggered the tracepoint
	__u64 pid_tgid = bpf_get_current_pid_tgid();
	if (!lookup_target_slot(pid_tgid)) // filter out if not a watched target
		return 0;

	// delete possible orphaned entry
	bpf_map_delete_elem(&syscall_start, &pid_tgid);
	return 0;
}
