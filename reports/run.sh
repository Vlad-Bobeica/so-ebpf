#!/usr/bin/env bash
# Usage: ./reports/run.sh [--benchmark] [--stress] [--benchmark-all] [--all-roles] [generate.py flags...]
# Examples:
#   ./reports/run.sh --log-scale
#   ./reports/run.sh --benchmark --log-scale
#   ./reports/run.sh --stress --log-scale
#   ./reports/run.sh --benchmark-all --log-scale
#   ./reports/run.sh --benchmark-all --all-roles --log-scale

set -euo pipefail

script_dir=$(cd "$(dirname "$0")" && pwd)
repo_root=$(cd "$script_dir/.." && pwd)
env_dir="$script_dir/env"
req_file="$script_dir/requirements.txt"
stamp_file="$env_dir/.requirements.installed"

run_benchmarks=0
run_stress=0
roles=(consumer)
gen_args=()

while [ $# -gt 0 ]; do
	case "$1" in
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
		roles=(consumer producer)
		shift
		;;
	*)
		gen_args+=("$1")
		shift
		;;
	esac
done

stress_pid=""
active_orig=""
active_bak=""
cleanup_stress() {
	if [ -n "$stress_pid" ]; then
		kill "$stress_pid" 2>/dev/null || true
		wait "$stress_pid" 2>/dev/null || true
		stress_pid=""
	fi
	if [ -n "$active_bak" ] && [ -f "$active_bak" ]; then
		mv "$active_bak" "$active_orig" 2>/dev/null || true
		active_bak=""
		active_orig=""
	fi
}
trap cleanup_stress EXIT

if [ "$run_benchmarks" -eq 1 ]; then
	workloads=(market-data cpu-intensive io-intensive)
	ipcs=(shm unix net)
	total=$((${#workloads[@]} * ${#ipcs[@]} * ${#roles[@]}))
	idx=0

	for workload in "${workloads[@]}"; do
		for ipc in "${ipcs[@]}"; do
			for role in "${roles[@]}"; do
				idx=$((idx + 1))
				echo "[baseline $idx/$total] Running $workload / $ipc / $role..."
				"$repo_root/run.sh" "$workload" "$ipc" "$role"
			done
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
	total=$((${#stress_workloads[@]} * ${#ipcs[@]} * ${#roles[@]}))
	idx=0

	echo "Starting stress-ng (--cpu 0)..."
	stress-ng --cpu 0 >/dev/null 2>&1 &
	stress_pid=$!
	sleep 1

	for workload in "${stress_workloads[@]}"; do
		for ipc in "${ipcs[@]}"; do
			for role in "${roles[@]}"; do
				idx=$((idx + 1))
				orig="$repo_root/results/$workload-$ipc-$role.json"
				bak="$orig.baseline.tmp"
				stressed="$repo_root/results/stress-$workload-$ipc-$role.json"

				if [ -f "$orig" ]; then
					mv "$orig" "$bak"
					active_orig="$orig"
					active_bak="$bak"
				fi
				echo "[stress $idx/$total] Running stress-$workload / $ipc / $role..."
				"$repo_root/run.sh" "$workload" "$ipc" "$role"
				mv "$orig" "$stressed"
				if [ -f "$bak" ]; then
					mv "$bak" "$orig"
				fi
				active_orig=""
				active_bak=""
			done
		done
	done
	cleanup_stress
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

exec "$env_dir/bin/python" "$script_dir/generate.py" "${gen_args[@]}"
