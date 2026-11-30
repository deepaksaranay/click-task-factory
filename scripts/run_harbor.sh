#!/usr/bin/env bash
# Run the Harbor validation matrix (nop -> 0.0, oracle -> 1.0) for every task.
# Needs Docker running and: pip install "harbor==0.25.*"
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-harbor-runs}"
for task in tasks/*/; do
  name=$(basename "$task")
  for agent in nop oracle; do
    echo "=== $name / $agent"
    harbor run -p "$task" -a "$agent" -k 1 -o "$OUT/$name/$agent" --no-delete -y
  done
done
python3 scripts/collect_rewards.py "$OUT"
