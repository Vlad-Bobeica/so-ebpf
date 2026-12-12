#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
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

static void print_sample(time_t ts, pid_t pid, const struct syscall_stats *s)
{
	unsigned long long calls = 0;
	int b;

	for (b = 0; b < SYSCALL_HIST_BUCKETS; b++)
		calls += s->duration_hist[b];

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

	printf("}\n");
	fflush(stdout);
}

int main(int argc, char **argv)
{
	struct syscall_stats prev[MAX_TARGETS] = {0}, cur, delta;
	struct syscall_stats *percpu = NULL;
	struct observer_bpf *skel = NULL;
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
			delta = cur;
			stats_sub(&delta, &prev[i]);
			prev[i] = cur;
			print_sample(now, pids[i], &delta);
		}
	}
	ret = 0;

out:
	observer_bpf__destroy(skel);
	free(percpu);
	return ret;
}
