"""Write a task spec out as a Harbor 0.25 task package."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from string import Template

from .generator import TaskSpec

TEMPLATES = Path(__file__).parent / "templates"
FEATURE_TEST_NAME = "test_harbor_feature.py"


def _render(name: str, **values) -> str:
    return Template((TEMPLATES / name).read_text(encoding="utf-8")).substitute(**values)


def _toml_list(items: list[str]) -> str:
    return json.dumps(list(items))


def write_package(spec: TaskSpec, cfg: dict, out_dir: Path,
                  f2p: list[str], p2p: list[str]) -> Path:
    repo, env, harbor = cfg["repo"], cfg["environment"], cfg["harbor"]
    task_dir = out_dir / spec.id
    if task_dir.exists():
        shutil.rmtree(task_dir)
    (task_dir / "environment").mkdir(parents=True)
    (task_dir / "solution").mkdir()
    (task_dir / "tests").mkdir()

    (task_dir / "instruction.md").write_text(spec.instruction.rstrip() + "\n", encoding="utf-8")

    (task_dir / "task.toml").write_text(_render(
        "task.toml.tmpl",
        org=harbor["org"], task_id=spec.id, title=spec.title.replace('"', "'"),
        keywords=_toml_list(["click", "python", "feature", spec.category]),
        repo_slug="pallets/click", repo_url=repo["url"],
        base_commit=repo["base_commit"], base_ref=repo["ref"],
        license=repo["license"], category=spec.category,
        difficulty=spec.difficulty, touched_files=_toml_list(spec.touched_files),
        f2p_count=len(f2p), p2p_count=len(p2p), model=spec.model,
        verifier_timeout=harbor["verifier_timeout_sec"],
        agent_timeout=harbor["agent_timeout_sec"],
        build_timeout=harbor["build_timeout_sec"],
    ), encoding="utf-8")

    (task_dir / "environment" / "Dockerfile").write_text(_render(
        "Dockerfile.tmpl", repo_name=repo["name"], base_image=env["base_image"],
        repo_url=repo["url"], base_commit=repo["base_commit"], install=env["install"],
    ), encoding="utf-8")

    (task_dir / "solution" / "solution.patch").write_text(spec.patch, encoding="utf-8")
    solve = task_dir / "solution" / "solve.sh"
    solve.write_text(_render("solve.sh.tmpl", task_id=spec.id), encoding="utf-8")

    tests = task_dir / "tests"
    test_sh = tests / "test.sh"
    test_sh.write_text(_render(
        "test.sh.tmpl", task_id=spec.id, base_commit=repo["base_commit"],
        tests_dir=repo["tests_dir"], feature_test_name=FEATURE_TEST_NAME,
    ), encoding="utf-8")
    (tests / "test_feature.py").write_text(spec.feature_tests, encoding="utf-8")
    shutil.copy(TEMPLATES / "compute_reward.py", tests / "compute_reward.py")
    shutil.copy(TEMPLATES / "harbor_report.py", tests / "harbor_report.py")
    (tests / "fail_to_pass.json").write_text(json.dumps(f2p, indent=1), encoding="utf-8")
    (tests / "pass_to_pass.json").write_text(json.dumps(p2p, indent=1), encoding="utf-8")
    regression = sorted({t.split("::")[0] for t in p2p
                         if FEATURE_TEST_NAME not in t})
    (tests / "regression_tests.txt").write_text("\n".join(regression) + "\n", encoding="utf-8")

    for script in (solve, test_sh):
        script.chmod(0o755)
    return task_dir
