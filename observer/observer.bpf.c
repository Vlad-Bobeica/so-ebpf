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

// each interval reports its worst per target, not the worst since program start
struct {
	__uint(type, BPF_MAP_TYPE_ARRAY);
	__uint(max_entries, MAX_TARGETS);
	__type(key, __u32);
	__type(value, struct outlier);
} worst_syscall SEC(".maps");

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
	// file and pipe reads
	case __NR_read:
	case __NR_pread64:
	case __NR_readv:
	case __NR_preadv:
	// socket reads
	case __NR_recvfrom:
	case __NR_recvmsg:
		return IO_READ;
	// file and pipe writes
	case __NR_write:
	case __NR_pwrite64:
	case __NR_writev:
	case __NR_pwritev:
	// socket writes
	case __NR_sendto:
	case __NR_sendmsg:
		return IO_WRITE;
	case __NR_fsync:
	case __NR_fdatasync:
	case __NR_sync_file_range:
		return IO_OTHER;
	default:
		return IO_NONE;
	}
}

static __always_inline bool is_wait_syscall(long nr)
{
	switch (nr) {
	case __NR_epoll_wait:
	case __NR_epoll_pwait:
	case __NR_poll:
	case __NR_ppoll:
	case __NR_select:
	case __NR_pselect6:
		return 1;
	default:
		return 0;
	}
}

static __always_inline void track_worst(__u32 slot, __u64 delta, __u32 nr, __s32 ret)
{
	struct outlier *cur;

	// get pointer to current outlier for this target slot
	cur = bpf_map_lookup_elem(&worst_syscall, &slot);
	if (!cur)
		return;
	// if new delta isn't worse, do nothing
	if (delta <= cur->duration_ns)
		return;

	// update the worst syscall
	cur->duration_ns = delta;
	cur->nr = nr;
	cur->ret = ret;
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

	// read ctx fields once into locals so clang never forms a modified ctx ptr
	long syscall_id = ctx->id;
	long ret = ctx->ret;

	// check if syscall produced error
	if (ret < 0)
		s->errors += 1;

	// get type of I/O syscall (IO_NONE if not I/O)
	enum io_type io_syscall = classify_io_syscall(syscall_id);

	// increment time budgets depending on syscall type
	if (io_syscall != IO_NONE)
		s->io_time_ns += delta;
	else if (syscall_id == __NR_futex)
		s->futex_time_ns += delta;
	else if (is_wait_syscall(syscall_id))
		s->wait_time_ns += delta;
	else
		s->other_time_ns += delta;

	// update the worst syscall
	track_worst(*slot, delta, (__u32)syscall_id, (__s32)ret);
	
	// abort I/O logic if syscall isn't relevant
	if (io_syscall == IO_NONE)
		return 0;

	// increment number of read or write operations
	if (io_syscall == IO_READ)
		s->read_operations += 1;
	else if (io_syscall == IO_WRITE)
		s->write_operations += 1;

	// on successful syscall, get return value which represents number of bytes read/written
	if (ret < 0) {
		s->io_errors += 1;
	} else {
		if (io_syscall == IO_READ)
			s->read_bytes += (__u64)ret;
		else if (io_syscall == IO_WRITE)
			s->write_bytes += (__u64)ret;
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

SEC("tracepoint/sched/sched_switch")
int on_sched_switch(struct trace_event_raw_sched_switch *ctx)
{
	// pid of process that triggered the tracepoint
	__u64 pid_tgid = bpf_get_current_pid_tgid();
	__u32 *slot = lookup_target_slot(pid_tgid);
	if (!slot)
		return 0;

	// prev_state == 0 means the task was still runnable but the scheduler took the CPU away
	// if not 0, it means the switch was voluntary
	if (ctx->prev_state != 0)
		return 0;

	// get current CPU's struct syscall_stats for this target's slot
	struct syscall_stats *s = slot_cpu_stats(*slot);
	if (s)
		s->involuntary_switches += 1;

	return 0;
}
