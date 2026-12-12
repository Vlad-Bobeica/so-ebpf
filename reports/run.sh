#!/usr/bin/env bash
# Usage: ./reports/run.sh [--run-all] [--benchmark] [--stress] [--benchmark-all] [--all-roles] [--compare-tools] [generate.py flags...]
# Examples:
#   ./reports/run.sh --run-all
#   ./reports/run.sh --log-scale
#   ./reports/run.sh --benchmark --log-scale
#   ./reports/run.sh --stress --log-scale
#   ./reports/run.sh --benchmark-all --log-scale
#   ./reports/run.sh --benchmark-all --all-roles --log-scale
#   ./reports/run.sh --compare-tools

set -euo pipefail

script_dir=$(cd "$(dirname "$0")" && pwd)
repo_root=$(cd "$script_dir/.." && pwd)
env_dir="$script_dir/env"
req_file="$script_dir/requirements.txt"
stamp_file="$env_dir/.requirements.installed"

run_clean=0
run_benchmarks=0
run_stress=0
all_roles=0
run_compare=0
gen_args=()

while [ $# -gt 0 ]; do
	case "$1" in
	--run-all)
		run_clean=1
		run_benchmarks=1
		run_stress=1
		all_roles=1
		run_compare=1
		gen_args+=(--log-scale)
		shift
		;;
	--benchmark)
		run_benchmarks=1
		shift
		;;
	--stress)
		run_stress=1
		shift
		;;
	--benchmark-all)
		run_benchmarks=1
		run_stress=1
		shift
		;;
	--all-roles)
		all_roles=1
		shift
		;;
	--compare-tools)
		run_compare=1
		shift
		;;
	*)
		gen_args+=("$1")
		shift
		;;
	esac
done

if [ "$run_clean" -eq 1 ]; then
	echo "Cleaning previous outputs..."
	"$repo_root/clean.sh"
fi

sudo_cmd=sudo
[ "$(id -u)" -eq 0 ] && sudo_cmd=

stress_pid=""
active_pids=()
tmp_out=""

cleanup() {
	if [ "${#active_pids[@]}" -gt 0 ]; then
		kill "${active_pids[@]}" 2>/dev/null || true
		wait "${active_pids[@]}" 2>/dev/null || true
		active_pids=()
	fi
	if [ -n "$stress_pid" ]; then
		kill "$stress_pid" 2>/dev/null || true
		wait "$stress_pid" 2>/dev/null || true
		stress_pid=""
	fi
	if [ -n "$tmp_out" ] && [ -f "$tmp_out" ]; then
		rm -f "$tmp_out"
		tmp_out=""
	fi
}
trap cleanup EXIT

run_one_pair() {
	local out_workload="$1"
	local workload="$2"
	local ipc="$3"
	local prefix dir bin out_dir producer consumer obs c_out p_out

	case "$workload" in
	market-data) prefix=md ;;
	cpu-intensive) prefix=cpuint ;;
	io-intensive) prefix=io ;;
	esac

	case "$ipc" in
	shm) dir=shm ;;
	unix) dir=unix-sock ;;
	net) dir=net-sock ;;
	esac

	bin="$repo_root/bazel-bin"
	out_dir="$repo_root/results"
	mkdir -p "$out_dir"

	pushd "$repo_root/$workload/$dir" >/dev/null

	"$bin/$workload/$prefix-$ipc-producer" >/dev/null &
	producer=$!
	active_pids=("$producer")
	sleep 0.5

	"$bin/$workload/$prefix-$ipc-consumer" >/dev/null &
	consumer=$!
	active_pids+=("$consumer")

	if [ "$all_roles" -eq 1 ]; then
		tmp_out=$(mktemp)
		$sudo_cmd "$bin/observer/observer" "$consumer" "$producer" >"$tmp_out" &
		obs=$!
		active_pids+=("$obs")

		wait "$consumer" "$producer" 2>/dev/null || true
		sleep 1.5
		kill "$obs" 2>/dev/null || true
		wait "$obs" 2>/dev/null || true

		c_out="$out_dir/$out_workload-$ipc-consumer.json"
		p_out="$out_dir/$out_workload-$ipc-producer.json"
		grep -F "\"pid\":$consumer," "$tmp_out" >"$c_out" || : >"$c_out"
		grep -F "\"pid\":$producer," "$tmp_out" >"$p_out" || : >"$p_out"
		rm -f "$tmp_out"
		tmp_out=""
		echo "  -> $c_out ($(wc -l <"$c_out") samples), $p_out ($(wc -l <"$p_out") samples)"
	else
		c_out="$out_dir/$out_workload-$ipc-consumer.json"
		$sudo_cmd "$bin/observer/observer" "$consumer" >"$c_out" &
		obs=$!
		active_pids+=("$obs")

		wait "$consumer" "$producer" 2>/dev/null || true
		sleep 1.5
		kill "$obs" 2>/dev/null || true
		wait "$obs" 2>/dev/null || true
		echo "  -> $c_out ($(wc -l <"$c_out") samples)"
	fi

	active_pids=()
	popd >/dev/null
}

if [ "$run_benchmarks" -eq 1 ] || [ "$run_stress" -eq 1 ] || [ "$run_compare" -eq 1 ]; then
	echo "Building Bazel targets..."
	(cd "$repo_root" && bazel build //... >/dev/null)
fi

if [ "$run_benchmarks" -eq 1 ]; then
	workloads=(market-data cpu-intensive io-intensive)
	ipcs=(shm unix net)
	total=$((${#workloads[@]} * ${#ipcs[@]}))
	idx=0

	for workload in "${workloads[@]}"; do
		for ipc in "${ipcs[@]}"; do
			idx=$((idx + 1))
			echo "[baseline $idx/$total] Running $workload / $ipc..."
			run_one_pair "$workload" "$workload" "$ipc"
		done
	done
fi

if [ "$run_stress" -eq 1 ]; then
	if ! command -v stress-ng >/dev/null 2>&1; then
		echo "Error: stress-ng not found. Install it (e.g. 'sudo dnf install -y stress-ng')." >&2
		exit 1
	fi

	stress_workloads=(cpu-intensive io-intensive)
	ipcs=(shm unix net)
	total=$((${#stress_workloads[@]} * ${#ipcs[@]}))
	idx=0

	echo "Starting stress-ng (--cpu 0)..."
	stress-ng --cpu 0 >/dev/null 2>&1 &
	stress_pid=$!
	sleep 1

	for workload in "${stress_workloads[@]}"; do
		for ipc in "${ipcs[@]}"; do
			idx=$((idx + 1))
			echo "[stress $idx/$total] Running stress-$workload / $ipc..."
			run_one_pair "stress-$workload" "$workload" "$ipc"
		done
	done

	kill "$stress_pid" 2>/dev/null || true
	wait "$stress_pid" 2>/dev/null || true
	stress_pid=""
fi

find_python() {
	for cmd in python python3; do
		if command -v "$cmd" >/dev/null 2>&1; then
			if "$cmd" -c 'import sys; sys.exit(0 if sys.version_info.major == 3 else 1)' 2>/dev/null; then
				echo "$cmd"
				return 0
			fi
		fi
	done
	return 1
}

if [ ! -x "$env_dir/bin/python" ]; then
	py=$(find_python) || {
		echo "Error: Python 3 not found (tried 'python' and 'python3')." >&2
		exit 1
	}
	echo "Creating virtual environment in $env_dir using $py..."
	"$py" -m venv "$env_dir"
fi

if [ ! -f "$stamp_file" ] || [ "$req_file" -nt "$stamp_file" ]; then
	echo "Installing requirements from $req_file..."
	"$env_dir/bin/pip" install --quiet -r "$req_file"
	touch "$stamp_file"
fi

if [ "$run_compare" -eq 1 ]; then
	if ! command -v strace >/dev/null 2>&1; then
		echo "Error: strace not found. Install it (e.g. 'sudo dnf install -y strace')." >&2
		exit 1
	fi
	"$env_dir/bin/python" "$script_dir/compare_tools.py"
fi

exec "$env_dir/bin/python" "$script_dir/generate.py" "${gen_args[@]}"
