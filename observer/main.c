#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <asm/unistd.h>
#include <linux/types.h>
#include <bpf/libbpf.h>

#include "observer.h"
#include "observer.skel.h"

#define SAMPLE_INTERVAL_SEC 1

static volatile sig_atomic_t stopping;

static void on_signal(int sign)
{
	(void)sign;
	stopping = 1;
}

static int parse_pid(const char *str, pid_t *pid)
{
	char *end;
	long val;

	errno = 0;
	val = strtol(str, &end, 10);
	if (errno || end == str || *end || val <= 0 || val > INT_MAX)
		return -1;

	*pid = (pid_t)val;
	return 0;
}

static int parse_targets(int argc, char **argv, pid_t *pids, int *ntargets)
{
	int count = argc - 1;
	int i, j;

	if (count < 1 || count > MAX_TARGETS)
		return -1;

	for (i = 0; i < count; i++) {
		if (parse_pid(argv[i + 1], &pids[i]) != 0)
			return -1;

		for (j = 0; j < i; j++) {
			if (pids[j] == pids[i]) {
				fprintf(stderr, "Duplicate PID: %d\n", pids[i]);
				return -1;
			}
		}
	}

	*ntargets = count;
	return 0;
}

static void stats_add(struct syscall_stats *dst,
			  const struct syscall_stats *src)
{
	int b;

	// core stats
	for (b = 0; b < SYSCALL_HIST_BUCKETS; b++)
		dst->duration_hist[b] += src->duration_hist[b];

	dst->errors += src->errors;
	dst->unmatched_exits += src->unmatched_exits;
	dst->start_failures += src->start_failures;

	// I/O stats
	dst->read_bytes += src->read_bytes;
	dst->write_bytes += src->write_bytes;
	dst->read_operations += src->read_operations;
	dst->write_operations += src->write_operations;
	dst->io_errors += src->io_errors;
	for (b = 0; b < IO_HIST_BUCKETS; b++)
		dst->io_duration_hist[b] += src->io_duration_hist[b];

	// latency stats
	dst->futex_time_ns += src->futex_time_ns;
	dst->wait_time_ns += src->wait_time_ns;
	dst->io_time_ns += src->io_time_ns;
	dst->other_time_ns += src->other_time_ns;
	dst->involuntary_switches += src->involuntary_switches;
}

static void stats_sub(struct syscall_stats *dst,
			  const struct syscall_stats *src)
{
	int b;

	// core stats
	for (b = 0; b < SYSCALL_HIST_BUCKETS; b++)
		dst->duration_hist[b] -= src->duration_hist[b];

	dst->errors -= src->errors;
	dst->unmatched_exits -= src->unmatched_exits;
	dst->start_failures -= src->start_failures;

	// I/O stats
	dst->read_bytes -= src->read_bytes;
	dst->write_bytes -= src->write_bytes;
	dst->read_operations -= src->read_operations;
	dst->write_operations -= src->write_operations;
	dst->io_errors -= src->io_errors;
	for (b = 0; b < IO_HIST_BUCKETS; b++)
		dst->io_duration_hist[b] -= src->io_duration_hist[b];

	// latency stats
	dst->futex_time_ns -= src->futex_time_ns;
	dst->wait_time_ns -= src->wait_time_ns;
	dst->io_time_ns -= src->io_time_ns;
	dst->other_time_ns -= src->other_time_ns;
	dst->involuntary_switches -= src->involuntary_switches;
}

// read the current worst-syscall outlier for a target slot
// then reset the slot to zero for the next interval
static int read_and_reset_outlier(const struct bpf_map *map, __u32 slot,
				  struct outlier *out)
{
	struct outlier zero_outlier = {0};
	int err;

	err = bpf_map__lookup_elem(map, &slot, sizeof(slot), out, sizeof(*out), 0);

	bpf_map__update_elem(map, &slot, sizeof(slot),
			     &zero_outlier, sizeof(zero_outlier), 0);

	return err;
}

// approximate percentile (in microseconds) from a bucketed histogram
// using linear interpolation inside the bucket that contains the target rank
static double percentile_us(const __u64 *hist, double pct)
{
	// upper bounds of buckets 0..3 (<10us, <100us, <1ms, <10ms); bucket 4 is >=10ms
	static const __u64 bounds_us[SYSCALL_HIST_BUCKETS - 1] = {
		10, 100, 1000, 10000
	};
	__u64 total = 0, cumsum = 0, target;
	int b;

	// sum all buckets to get total sample count in this interval
	for (b = 0; b < SYSCALL_HIST_BUCKETS; b++)
		total += hist[b];
	if (total == 0)
		return 0.0;

	// target sample rank for the requested percentile (e.g. 0.50, 0.99, 0.999)
	target = (__u64)(total * pct);

	// walk bounded buckets until cumulative count reaches target
	for (b = 0; b < SYSCALL_HIST_BUCKETS - 1; b++) {
		__u64 lo, hi;
		double pos;

		// skip empty buckets or buckets that still fall below target rank
		if (hist[b] == 0 || cumsum + hist[b] < target) {
			cumsum += hist[b];
			continue;
		}

		// interpolate linearly between this bucket's lower and upper bounds
		lo = (b == 0) ? 0 : bounds_us[b - 1];
		hi = bounds_us[b];
		pos = (target - cumsum) / (double)hist[b];
		return lo + pos * (double)(hi - lo);
	}

	// if target fell in the unbounded >=10ms bucket, return its lower bound
	return (double)bounds_us[SYSCALL_HIST_BUCKETS - 2];
}

static int read_totals(const struct bpf_map *map, __u32 slot,
			   struct syscall_stats *percpu, int ncpus,
			   struct syscall_stats *total)
{
	int cpu;
	int err;
	size_t value_size = (size_t)ncpus * sizeof(*percpu);

	err = bpf_map__lookup_elem(map, &slot, sizeof(slot), percpu, value_size, 0);
	if (err)
		return err;

	// initialise syscall_stats struct fields to 0
	memset(total, 0, sizeof(*total));
	// add stats for each cpu
	for (cpu = 0; cpu < ncpus; cpu++)
		stats_add(total, &percpu[cpu]);

	return 0;
}

static const char *syscall_name(unsigned int nr)
{
	switch (nr) {
	case __NR_read:			return "read";
	case __NR_write:		return "write";
	case __NR_pread64:		return "pread64";
	case __NR_pwrite64:		return "pwrite64";
	case __NR_readv:		return "readv";
	case __NR_writev:		return "writev";
	case __NR_preadv:		return "preadv";
	case __NR_pwritev:		return "pwritev";
	case __NR_fsync:		return "fsync";
	case __NR_fdatasync:	return "fdatasync";
	case __NR_futex:		return "futex";
	case __NR_epoll_wait:	return "epoll_wait";
	case __NR_epoll_pwait:	return "epoll_pwait";
	case __NR_poll:			return "poll";
	case __NR_ppoll:		return "ppoll";
	case __NR_select:		return "select";
	case __NR_pselect6:		return "pselect6";
	case __NR_mmap:			return "mmap";
	case __NR_munmap:		return "munmap";
	case __NR_openat:		return "openat";
	case __NR_close:		return "close";
	case __NR_nanosleep:	return "nanosleep";
	case __NR_recvfrom:		return "recvfrom";
	case __NR_sendto:		return "sendto";
	case __NR_recvmsg:		return "recvmsg";
	case __NR_sendmsg:		return "sendmsg";
	default:				return NULL;
	}
}

static const char *diagnose(const struct syscall_stats *s,
			    double futex_pct, double wait_pct,
			    double io_pct)
{
	if (futex_pct > 30.0) {
		if (s->involuntary_switches > 0)
			return "futex_with_preemption";
		return "futex_contended";
	}
	if (io_pct > 40.0)
		return "io_bound";
	if (wait_pct > 50.0)
		return "blocked_in_wait";
	return "none";
}

static void print_sample(time_t ts, pid_t pid, const struct syscall_stats *s,
			 const struct outlier *worst)
{
	unsigned long long calls = 0;
	unsigned long long total_time_ns;
	double p50, p99, p999;
	double futex_pct = 0.0, wait_pct = 0.0, io_pct = 0.0;
	const char *name;
	int b;

	for (b = 0; b < SYSCALL_HIST_BUCKETS; b++)
		calls += s->duration_hist[b];

	p50 = percentile_us(s->duration_hist, 0.50);
	p99 = percentile_us(s->duration_hist, 0.99);
	p999 = percentile_us(s->duration_hist, 0.999);

	total_time_ns = s->futex_time_ns + s->wait_time_ns +
			s->io_time_ns + s->other_time_ns;
	if (total_time_ns > 0) {
		futex_pct = 100.0 * (double)s->futex_time_ns / (double)total_time_ns;
		wait_pct = 100.0 * (double)s->wait_time_ns / (double)total_time_ns;
		io_pct = 100.0 * (double)s->io_time_ns / (double)total_time_ns;
	}

	// core stats
	printf("{\"timestamp\":%lld,\"pid\":%d", (long long)ts, pid);
	printf(",\"syscall_count\":%llu", calls);
	printf(",\"syscall_errors\":%llu", (unsigned long long)s->errors);
	printf(",\"unmatched_exits\":%llu",
		   (unsigned long long)s->unmatched_exits);
	printf(",\"start_failures\":%llu",
		   (unsigned long long)s->start_failures);
	printf(",\"syscall_duration_histogram\":[");
	for (b = 0; b < SYSCALL_HIST_BUCKETS; b++)
		printf("%s%llu", b ? "," : "",
			   (unsigned long long)s->duration_hist[b]);
	printf("]");

	// I/O stats
	printf(",\"read_bytes\":%llu", (unsigned long long)s->read_bytes);
	printf(",\"write_bytes\":%llu", (unsigned long long)s->write_bytes);
	printf(",\"read_operations\":%llu",
		   (unsigned long long)s->read_operations);
	printf(",\"write_operations\":%llu",
		   (unsigned long long)s->write_operations);
	printf(",\"io_errors\":%llu", (unsigned long long)s->io_errors);
	printf(",\"io_duration_histogram_us\":[");
	for (b = 0; b < IO_HIST_BUCKETS; b++)
		printf("%s%llu", b ? "," : "",
			   (unsigned long long)s->io_duration_hist[b]);
	printf("]");

	// percentile stats
	printf(",\"p50_us\":%.1f", p50);
	printf(",\"p99_us\":%.1f", p99);
	printf(",\"p999_us\":%.1f", p999);

	// time budget stats
	printf(",\"time_in_futex_pct\":%.1f", futex_pct);
	printf(",\"time_in_wait_pct\":%.1f", wait_pct);
	printf(",\"time_in_io_pct\":%.1f", io_pct);
	printf(",\"involuntary_switches\":%llu",
		   (unsigned long long)s->involuntary_switches);

	// worst syscall information
	printf(",\"worst_syscall\":{\"nr\":%u",
		   (unsigned int)worst->nr);
	name = syscall_name(worst->nr);
	if (name)
		printf(",\"name\":\"%s\"", name);
	printf(",\"duration_us\":%llu,\"ret\":%d}",
		   (unsigned long long)(worst->duration_ns / 1000),
		   worst->ret);

	// single sentence diagnosis
	printf(",\"diagnosis\":\"%s\"", diagnose(s, futex_pct, wait_pct, io_pct));

	printf("}\n");
	fflush(stdout);
}

int main(int argc, char **argv)
{
	struct syscall_stats prev[MAX_TARGETS] = {0}, cur, delta;
	struct syscall_stats *percpu = NULL;
	struct observer_bpf *skel = NULL;
	struct outlier worst;
	pid_t pids[MAX_TARGETS];
	int ntargets = 0;
	int ret = 1;
	int ncpus;
	int err;
	int i;

	if (parse_targets(argc, argv, pids, &ntargets) != 0) {
		fprintf(stderr, "Usage: %s PID [PID ...] (up to %d PIDs)\n",
			argv[0], MAX_TARGETS);
		return 1;
	}

	ncpus = libbpf_num_possible_cpus();
	if (ncpus <= 0) {
		fprintf(stderr, "Cannot determine CPU count: %s\n",
			strerror(-ncpus));
		return 1;
	}

	percpu = calloc(ncpus, sizeof(*percpu));
	if (!percpu) {
		perror("calloc");
		goto out;
	}

	skel = observer_bpf__open();
	if (!skel) {
		fprintf(stderr, "Failed to open BPF object\n");
		goto out;
	}

	err = observer_bpf__load(skel);
	if (err) {
		fprintf(stderr, "Failed to load BPF programs: %s\n",
			strerror(-err));
		goto out;
	}

	/* Populate target_slots before attaching so no initial events are missed. */
	for (i = 0; i < ntargets; i++) {
		__u32 tgid = (__u32)pids[i];
		__u32 slot = (__u32)i;

		err = bpf_map__update_elem(skel->maps.target_slots,
					   &tgid, sizeof(tgid),
					   &slot, sizeof(slot), BPF_ANY);
		if (err) {
			fprintf(stderr, "Failed to register PID %d: %s\n",
				pids[i], strerror(-err));
			goto out;
		}
	}

	err = observer_bpf__attach(skel);
	if (err) {
		fprintf(stderr, "Failed to attach BPF programs: %s\n",
			strerror(-err));
		goto out;
	}

	signal(SIGINT, on_signal);
	signal(SIGTERM, on_signal);
	fprintf(stderr, "Watching %d PID(s):", ntargets);
	for (i = 0; i < ntargets; i++)
		fprintf(stderr, " %d", pids[i]);
	fprintf(stderr, "; Ctrl-C to stop.\n");

	while (!stopping) {
		time_t now;

		sleep(SAMPLE_INTERVAL_SEC);
		if (stopping)
			break; /* don't emit a partial interval */

		now = time(NULL);
		for (i = 0; i < ntargets; i++) {
			err = read_totals(skel->maps.stats, (__u32)i,
					  percpu, ncpus, &cur);
			if (err) {
				fprintf(stderr, "Failed to read stats for PID %d: %s\n",
					pids[i], strerror(-err));
				goto out;
			}
			err = read_and_reset_outlier(skel->maps.worst_syscall, (__u32)i, &worst);
			if (err) {
				// not fatal because outlier is informational
				// zero it so we still print
				memset(&worst, 0, sizeof(worst));
			}
			delta = cur;
			stats_sub(&delta, &prev[i]);
			prev[i] = cur;
			print_sample(now, pids[i], &delta, &worst);
		}
	}
	ret = 0;

out:
	observer_bpf__destroy(skel);
	free(percpu);
	return ret;
}
