"""Compute the Harbor reward from per-test outcomes.

any regression (pass_to_pass) failure -> 0.0
all feature (fail_to_pass) tests pass  -> 1.0
otherwise                              -> share of passing feature tests
missing / empty results                -> exit 1 without a reward (null)
"""

import argparse
import json
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--fail-to-pass", required=True)
    ap.add_argument("--pass-to-pass", required=True)
    ap.add_argument("--reward-file", required=True)
    ap.add_argument("--summary-file")
    a = ap.parse_args()

    try:
        with open(a.results, encoding="utf-8") as f:
            results = json.load(f)
    except (OSError, ValueError) as e:
        print(f"No test results ({e}); environment failure, reward is null.")
        return 1
    if not results:
        print("Empty test results; environment failure, reward is null.")
        return 1

    with open(a.fail_to_pass, encoding="utf-8") as f:
        f2p = json.load(f)
    with open(a.pass_to_pass, encoding="utf-8") as f:
        p2p = json.load(f)

    collect_errors = sorted(k for k, v in results.items() if v == "error")
    p2p_failed = [t for t in p2p if results.get(t) != "passed"]
    f2p_passed = [t for t in f2p if results.get(t) == "passed"]

    if p2p_failed or collect_errors:
        reward = 0.0
    else:
        reward = len(f2p_passed) / len(f2p) if f2p else 0.0

    summary = {
        "reward": reward,
        "fail_to_pass_total": len(f2p),
        "fail_to_pass_passed": len(f2p_passed),
        "pass_to_pass_total": len(p2p),
        "pass_to_pass_failed": len(p2p_failed),
        "pass_to_pass_failed_examples": p2p_failed[:20],
        "collection_errors": collect_errors[:20],
        "feature_tests_failing": [t for t in f2p if t not in f2p_passed],
    }
    print(json.dumps(summary, indent=2))
    if a.summary_file:
        with open(a.summary_file, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
    with open(a.reward_file, "w", encoding="utf-8") as f:
        f.write(f"{reward:.4f}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
