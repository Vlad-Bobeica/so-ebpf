#!/usr/bin/env bash
# Usage: ./clean.sh [--dry-run] [--env] [--bazel] [--all]
#   (default)   Remove results/, reports/out/, workload updates.log, and __pycache__
#   --env       Also remove reports/env/ (Python virtual environment)
#   --bazel     Also run 'bazel clean'
#   --all       Remove everything above (--env + --bazel)
#   --dry-run   Show what would be removed without deleting anything

set -euo pipefail

root=$(cd "$(dirname "$0")" && pwd)
dry_run=0
clean_env=0
clean_bazel=0

for arg in "$@"; do
	case "$arg" in
	--dry-run | -n) dry_run=1 ;;
	--env) clean_env=1 ;;
	--bazel) clean_bazel=1 ;;
	--all)
		clean_env=1
		clean_bazel=1
		;;
	-h | --help)
		sed -n '2,7p' "$0"
		exit 0
		;;
	*)
		echo "Unknown option: $arg" >&2
		exit 1
		;;
	esac
done

remove_path() {
	local target="$1"
	if [ -e "$target" ]; then
		if [ "$dry_run" -eq 1 ]; then
			echo "[dry-run] rm -rf $target"
		else
			rm -rf "$target"
			echo "Removed $target"
		fi
	fi
}

# 1. Observer results and generated visual reports
remove_path "$root/results"
remove_path "$root/reports/out"

# 2. Workload runtime logs (io-intensive)
while IFS= read -r -d '' log_file; do
	remove_path "$log_file"
done < <(find "$root/io-intensive" -name 'updates.log' -print0 2>/dev/null || true)

# 3. Python bytecode caches in reports/
while IFS= read -r -d '' cache_dir; do
	remove_path "$cache_dir"
done < <(find "$root/reports" -maxdepth 3 -name '__pycache__' -type d -print0 2>/dev/null || true)

# 4. Optional: Python venv
if [ "$clean_env" -eq 1 ]; then
	remove_path "$root/reports/env"
fi

# 5. Optional: Bazel build outputs
if [ "$clean_bazel" -eq 1 ]; then
	if [ "$dry_run" -eq 1 ]; then
		echo "[dry-run] (cd $root && bazel clean)"
	else
		(cd "$root" && bazel clean)
	fi
fi
