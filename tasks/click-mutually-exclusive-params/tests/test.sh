#!/bin/bash
# Verifier for task click-mutually-exclusive-params.
# Reward rules:
#   any pass_to_pass (regression) test fails -> 0.0
#   otherwise -> fraction of fail_to_pass (feature) tests that pass
#   no test report (environment crash)       -> no reward written (null)
set -uo pipefail
APP_DIR="${APP_DIR:-/app}"
TESTS_DIR="${TESTS_DIR:-/tests}"
LOGS_DIR="${LOGS_DIR:-/logs/verifier}"
mkdir -p "$LOGS_DIR"
cd "$APP_DIR"

# Restore the original test suite so edits to existing tests cannot game the reward.
git checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 -- tests >/dev/null 2>&1 || true
cp "$TESTS_DIR/test_feature.py" "tests/test_harbor_feature.py"

export PYTHONPATH="$TESTS_DIR${PYTHONPATH:+:$PYTHONPATH}"
export HARBOR_REPORT="$LOGS_DIR/test_results.json"
python -m pytest -p harbor_report -p no:cacheprovider -q -rfE tests \
    > "$LOGS_DIR/pytest.log" 2>&1
echo "pytest exit code: $?" >> "$LOGS_DIR/pytest.log"
tail -n 25 "$LOGS_DIR/pytest.log"

python "$TESTS_DIR/compute_reward.py" \
    --results "$HARBOR_REPORT" \
    --fail-to-pass "$TESTS_DIR/fail_to_pass.json" \
    --pass-to-pass "$TESTS_DIR/pass_to_pass.json" \
    --reward-file "$LOGS_DIR/reward.txt" \
    --summary-file "$LOGS_DIR/summary.json"
