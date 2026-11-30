"""Validation: derive fail_to_pass / pass_to_pass, then prove the matrix.

Local mode runs the package's own ``solution/solve.sh`` and ``tests/test.sh``
against a clean git worktree at the base commit, i.e. the exact scripts Harbor
runs in the container, with paths injected through APP_DIR / TESTS_DIR /
SOLUTION_DIR / LOGS_DIR. Harbor mode shells out to ``harbor run`` with the
``nop`` and ``oracle`` agents (needs Docker).
"""

from __future__ import annotations

import ast
import io
import json
import os
import re
import shutil
import subprocess
import tokenize
import venv
from dataclasses import dataclass, field
from pathlib import Path

from .generator import TaskSpec
from .packager import FEATURE_TEST_NAME, write_package
from .repo import git, worktree


class ValidationError(RuntimeError):
    pass


@dataclass
class RunResult:
    reward: float | None
    results: dict
    summary: dict
    log: str


@dataclass
class Report:
    task_id: str
    nop_reward: float | None = None
    oracle_reward: float | None = None
    f2p: int = 0
    p2p: int = 0
    mutants: list[dict] = field(default_factory=list)
    harbor: dict = field(default_factory=dict)
    ok: bool = False
    error: str = ""

    @property
    def mutation_score(self) -> float | None:
        if not self.mutants:
            return None
        return sum(m["killed"] for m in self.mutants) / len(self.mutants)


def ensure_runner_env(cache: Path, cfg: dict) -> Path:
    """A venv with the test runner pinned the same as in the Docker image."""
    env_dir = cache / "venv"
    py = env_dir / ("Scripts" if os.name == "nt" else "bin") / "python"
    if not py.exists():
        venv.create(env_dir, with_pip=True)
        pins = [p for p in cfg["environment"]["install"].split() if "==" in p]
        subprocess.run([str(py), "-m", "pip", "install", "-q", *pins], check=True)
    return py.parent


def _run_script(script: Path, app: Path, task_dir: Path, logs: Path,
                bin_dir: Path, source_dir: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(
        APP_DIR=str(app), TESTS_DIR=str(task_dir / "tests"),
        SOLUTION_DIR=str(task_dir / "solution"), LOGS_DIR=str(logs),
        PATH=f"{bin_dir}{os.pathsep}{env.get('PATH', '')}",
        PYTHONPATH=str(app / Path(source_dir).parent),
        PYTHONDONTWRITEBYTECODE="1",
    )
    logs.mkdir(parents=True, exist_ok=True)
    return subprocess.run(["bash", str(script)], cwd=app, env=env,
                          capture_output=True, text=True, timeout=1800)


def run_trial(repo: Path, cfg: dict, task_dir: Path, agent: str, logs: Path,
              bin_dir: Path, scratch: Path, mutate=None) -> RunResult:
    """Emulate one Harbor trial: fresh repo -> agent -> verifier."""
    if logs.exists():
        shutil.rmtree(logs)
    logs.mkdir(parents=True)
    with worktree(repo, cfg["repo"]["base_commit"], scratch) as app:
        transcript = []
        if agent == "oracle":
            p = _run_script(task_dir / "solution" / "solve.sh", app, task_dir, logs,
                            bin_dir, cfg["repo"]["source_dir"])
            transcript.append(p.stdout + p.stderr)
            if p.returncode != 0:
                raise ValidationError(f"solve.sh failed:\n{p.stdout}\n{p.stderr}")
            if mutate:
                mutate(app)
        p = _run_script(task_dir / "tests" / "test.sh", app, task_dir, logs,
                        bin_dir, cfg["repo"]["source_dir"])
        transcript.append(p.stdout + p.stderr)
    (logs / "trial.log").write_text("\n".join(transcript), encoding="utf-8")
    reward_file = logs / "reward.txt"
    reward = float(reward_file.read_text()) if reward_file.exists() else None
    results = json.loads((logs / "test_results.json").read_text()) \
        if (logs / "test_results.json").exists() else {}
    summary = json.loads((logs / "summary.json").read_text()) \
        if (logs / "summary.json").exists() else {}
    return RunResult(reward, results, summary, "\n".join(transcript))


def derive_test_lists(nop: dict, oracle: dict) -> tuple[list[str], list[str]]:
    errors = [k for k, v in {**nop, **oracle}.items() if v == "error"]
    if errors:
        raise ValidationError(f"collection errors: {errors[:5]}")
    feature = sorted(k for k in oracle if FEATURE_TEST_NAME in k)
    broken_by_solution = sorted(k for k, v in nop.items()
                                if v == "passed" and oracle.get(k) != "passed")
    if broken_by_solution:
        raise ValidationError(
            f"reference solution breaks existing tests: {broken_by_solution[:10]}")
    failing_with_oracle = [k for k in feature if oracle[k] != "passed"
                           and oracle[k] != "skipped"]
    if failing_with_oracle:
        raise ValidationError(
            f"feature tests fail with the reference solution: {failing_with_oracle}")
    f2p = [k for k in feature if nop.get(k) != "passed" and oracle[k] == "passed"]
    p2p = sorted(k for k, v in oracle.items() if v == "passed" and nop.get(k) == "passed")
    if len(f2p) < 3:
        raise ValidationError(f"only {len(f2p)} fail-to-pass tests; need at least 3")
    return f2p, p2p


# --- mutation testing -------------------------------------------------------

MUTATIONS = [
    (r" == ", " != "), (r" != ", " == "), (r" <= ", " < "), (r" >= ", " > "),
    (r" < ", " <= "), (r" > ", " >= "), (r" and ", " or "), (r" or ", " and "),
    (r"\bnot ", ""), (r"\bTrue\b", "False"), (r"\bFalse\b", "True"),
    (r" \+ 1\b", " - 1"), (r" -= ", " += "), (r"\+= 1\b", "+= 2"),
]


def added_lines(patch: str) -> list[tuple[str, int, str]]:
    """(file, new line number, text) for every added line in a unified diff."""
    out, path, lineno = [], None, 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            lineno = int(re.search(r"\+(\d+)", line).group(1))
        elif path and line.startswith("+"):
            out.append((path, lineno, line[1:]))
            lineno += 1
        elif path and not line.startswith("-"):
            lineno += 1
    return out


def _non_code_lines(source: str) -> set[int]:
    """Line numbers that hold only strings (docstrings) or comments."""
    skip: set[int] = set()
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, SyntaxError):
        return skip
    for tok in toks:
        if tok.type == tokenize.STRING and tok.start[0] != tok.end[0]:
            skip.update(range(tok.start[0], tok.end[0] + 1))
        elif tok.type == tokenize.COMMENT and not tok.line[: tok.start[1]].strip():
            skip.add(tok.start[0])
    return skip


def _compiles(source: str, lineno: int, new_line: str) -> bool:
    lines = source.split("\n")
    lines[lineno - 1] = new_line
    try:
        ast.parse("\n".join(lines))
    except SyntaxError:
        return False
    return True


def make_mutants(patch: str, files: dict[str, str], limit: int) -> list[dict]:
    """Single-line mutants of the code the reference patch adds.

    ``files`` maps each touched path to its content after the patch. Docstring
    and comment lines are skipped, and mutants that do not compile are dropped,
    so each surviving mutant is a real behavioural change the tests should catch.
    """
    skip = {path: _non_code_lines(text) for path, text in files.items()}
    candidates = []
    for path, lineno, text in added_lines(patch):
        stripped = text.strip()
        if (path not in files or lineno in skip[path] or not stripped
                or stripped.startswith(("#", "def ", "class ", "from ", "import ", "@"))):
            continue
        options = []
        for pat, rep in MUTATIONS:
            if re.search(pat, text):
                options.append((re.sub(pat, rep, text, count=1),
                                f"{pat.strip()} -> {rep.strip() or 'del'}"))
                break
        if stripped.startswith(("raise ", "return ")):
            indent = text[: len(text) - len(text.lstrip())]
            options.append((f"{indent}pass", "statement deletion"))
        for mutated, op in options:
            if mutated != text and _compiles(files[path], lineno, mutated):
                candidates.append({"file": path, "line": lineno, "original": text,
                                   "mutated": mutated, "operator": op})
    if len(candidates) <= limit:
        return candidates
    step = len(candidates) / limit
    return [candidates[int(i * step)] for i in range(limit)]


def _apply_mutant(m: dict):
    def apply(app: Path):
        f = app / m["file"]
        lines = f.read_text(encoding="utf-8").split("\n")
        assert lines[m["line"] - 1] == m["original"], "mutant location drifted"
        lines[m["line"] - 1] = m["mutated"]
        f.write_text("\n".join(lines), encoding="utf-8")
    return apply


# --- Harbor -----------------------------------------------------------------

def harbor_available() -> bool:
    if not shutil.which("harbor") or not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def harbor_trial(task_dir: Path, agent: str, out_dir: Path) -> float | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["harbor", "run", "-p", str(task_dir), "-a", agent, "-k", "1",
           "-o", str(out_dir), "--no-delete", "-y"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    (out_dir / f"harbor_{agent}.log").write_text(p.stdout + p.stderr, encoding="utf-8")
    for result in out_dir.rglob("result.json"):
        try:
            data = json.loads(result.read_text())
        except ValueError:
            continue
        vr = data.get("verifier_result") or {}
        rewards = vr.get("rewards") or {}
        if "reward" in rewards:
            return float(rewards["reward"])
    return None


# --- orchestration ----------------------------------------------------------

def validate(spec: TaskSpec, repo: Path, cfg: dict, tasks_dir: Path,
             evidence_dir: Path, cache: Path, mutants: int = 8,
             use_harbor: bool = False) -> tuple[Path, Report]:
    report = Report(spec.id)
    bin_dir = ensure_runner_env(cache, cfg)
    scratch = cache / "worktrees" / spec.id
    ev = evidence_dir / spec.id
    staging = cache / "staging"

    # 1. Provisional package with empty lists, to observe raw outcomes.
    prov = write_package(spec, cfg, staging, [], [])
    nop = run_trial(repo, cfg, prov, "nop", ev / "derive_nop", bin_dir, scratch)
    oracle = run_trial(repo, cfg, prov, "oracle", ev / "derive_oracle", bin_dir, scratch)
    if not nop.results or not oracle.results:
        raise ValidationError("environment failure: no test results\n" + oracle.log[-3000:])
    f2p, p2p = derive_test_lists(nop.results, oracle.results)
    report.f2p, report.p2p = len(f2p), len(p2p)

    # 2. Final package, then the validation matrix.
    task_dir = write_package(spec, cfg, tasks_dir, f2p, p2p)
    nop = run_trial(repo, cfg, task_dir, "nop", ev / "nop", bin_dir, scratch)
    oracle = run_trial(repo, cfg, task_dir, "oracle", ev / "oracle", bin_dir, scratch)
    report.nop_reward, report.oracle_reward = nop.reward, oracle.reward
    if nop.reward != 0.0:
        raise ValidationError(f"nop reward {nop.reward}, expected 0.0\n{nop.log[-3000:]}")
    if oracle.reward != 1.0:
        raise ValidationError(f"oracle reward {oracle.reward}, expected 1.0\n{oracle.log[-3000:]}")

    # 3. Mutation testing: broken variants of the reference must not score 1.0.
    with worktree(repo, cfg["repo"]["base_commit"], scratch) as wt:
        (wt / ".oracle.patch").write_text(spec.patch, encoding="utf-8")
        git(wt, "apply", ".oracle.patch")
        patched = {f: (wt / f).read_text(encoding="utf-8") for f in spec.touched_files
                   if (wt / f).exists()}
    for i, m in enumerate(make_mutants(spec.patch, patched, mutants)):
        r = run_trial(repo, cfg, task_dir, "oracle", ev / "mutants" / f"m{i:02d}",
                      bin_dir, scratch, mutate=_apply_mutant(m))
        report.mutants.append({**m, "reward": r.reward,
                               "killed": r.reward is not None and r.reward < 1.0})
        # Keep summary.json / reward.txt / pytest.log; the raw per-test map
        # (~2.5k entries) is only kept for the nop and oracle trials.
        (ev / "mutants" / f"m{i:02d}" / "test_results.json").unlink(missing_ok=True)

    # 4. Real Harbor runs when Docker is available.
    if use_harbor:
        if harbor_available():
            for agent in ("nop", "oracle"):
                report.harbor[agent] = harbor_trial(task_dir, agent, ev / f"harbor_{agent}")
        else:
            report.harbor["skipped"] = "harbor or docker daemon not available"

    report.ok = True
    shutil.rmtree(staging, ignore_errors=True)
    return task_dir, report
