#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include "observer.h"

#define NSEC_PER_USEC 1000ULL
#define NSEC_PER_MSEC 1000000ULL

char LICENSE[] SEC("license") = "Dual BSD/GPL";

const volatile __u32 target_tgid;

/* Syscall entry time per thread */
struct {
	__uint(type, BPF_MAP_TYPE_HASH);
	__uint(max_entries, 16384);
	__type(key, __u64);   /* pid_tgid */
	__type(value, __u64); /* entry time, ns */
} syscall_start SEC(".maps");

struct {
	__uint(type, BPF_MAP_TYPE_PERCPU_ARRAY);
	__uint(max_entries, 1);
	__type(key, __u32);
	__type(value, struct syscall_stats);
} stats SEC(".maps");

static __always_inline bool is_target(__u64 pid_tgid)
{
	return (pid_tgid >> 32) == target_tgid;
}

static __always_inline struct syscall_stats *this_cpu_stats(void)
{
	__u32 zero = 0;

	return bpf_map_lookup_elem(&stats, &zero);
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
	// < 10 ms -> bucker 3
	if (ns < 10ULL * NSEC_PER_MSEC)
		return 3;
	// >= 10 ms (no upper bound) -> bucket 4
	return 4;
}

SEC("tracepoint/raw_syscalls/sys_enter")
int on_sys_enter(void *ctx)
{
	// pid of process that triggered the tracepoint
	__u64 pid_tgid = bpf_get_current_pid_tgid();
	if (!is_target(pid_tgid)) // filter out if not target
		return 0;

	// timestamp of entry
	__u64 ts = bpf_ktime_get_ns();

	// insert timestamp into syscall_start map
	int err = bpf_map_update_elem(&syscall_start, &pid_tgid, &ts, BPF_ANY);
	if (err) {
		// get current CPU's struct syscall_stats
		struct syscall_stats *s = this_cpu_stats();
		if (s) // mandatory for epbf verifier
			s->start_failures += 1;
	}

	return 0;
}

SEC("tracepoint/raw_syscalls/sys_exit")
int on_sys_exit(struct trace_event_raw_sys_exit *ctx)
{
	// pid of process that triggered the tracepoint
	__u64 pid_tgid = bpf_get_current_pid_tgid();
	if (!is_target(pid_tgid)) // filter out if not target
		return 0;

	// get current CPU's struct syscall_stats
	struct syscall_stats *s = this_cpu_stats();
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

	return 0;
}

SEC("tracepoint/sched/sched_process_exit")
int on_thread_exit(void *ctx)
{
	// pid of process that triggered the tracepoint
	__u64 pid_tgid = bpf_get_current_pid_tgid();
	if (!is_target(pid_tgid)) // filter out if not target
		return 0;

	// delete possible orphaned entry
	bpf_map_delete_elem(&syscall_start, &pid_tgid);
	return 0;
}
