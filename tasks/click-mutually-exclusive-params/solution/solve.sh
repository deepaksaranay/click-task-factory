#!/bin/bash
# Oracle solution: apply the reference implementation patch.
set -euo pipefail
APP_DIR="${APP_DIR:-/app}"
SOLUTION_DIR="${SOLUTION_DIR:-/solution}"
cd "$APP_DIR"
git apply --whitespace=nowarn "$SOLUTION_DIR/solution.patch"
echo "Applied reference solution for click-mutually-exclusive-params"
