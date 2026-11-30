"""Summarise Harbor job folders: python scripts/collect_rewards.py harbor-runs"""

import json
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "harbor-runs")
expected = {"nop": 0.0, "oracle": 1.0}
ok = True
print(f"{'task':40} {'agent':7} {'reward':>7}  expected")
for task in sorted(p for p in root.iterdir() if p.is_dir()):
    for agent in ("nop", "oracle"):
        reward = None
        for result in (task / agent).rglob("result.json"):
            try:
                data = json.loads(result.read_text())
            except ValueError:
                continue
            rewards = (data.get("verifier_result") or {}).get("rewards") or {}
            if "reward" in rewards:
                reward = float(rewards["reward"])
        good = reward == expected[agent]
        ok &= good
        print(f"{task.name:40} {agent:7} {str(reward):>7}  {expected[agent]}  {'OK' if good else 'MISMATCH'}")
sys.exit(0 if ok else 1)
