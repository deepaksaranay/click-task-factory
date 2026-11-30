"""Command-line entry point: ``python -m taskfactory run``."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import tomllib
from pathlib import Path

from . import analyzer, generator, ideation
from .llm import LLMError, get_backend
from .repo import ensure_clone, git, worktree
from .similarity import jaccard, similarity_matrix
from .validator import ValidationError, ensure_runner_env, validate

ROOT = Path(__file__).resolve().parent.parent


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def load_config(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def baseline_check(repo: Path, cfg: dict, cache: Path, evidence: Path) -> dict:
    """The base commit must build and pass its own test suite."""
    bin_dir = ensure_runner_env(cache, cfg)
    with worktree(repo, cfg["repo"]["base_commit"], cache / "worktrees" / "baseline") as wt:
        # Install the base commit once so package metadata exists (some tests
        # read importlib.metadata). Each trial then shadows the code through
        # PYTHONPATH with its own worktree, like the editable install in Docker.
        subprocess.run([str(bin_dir / "python"), "-m", "pip", "install", "-q",
                        "--no-deps", str(wt)], check=True)
        env ={"PATH": f"{bin_dir}:/usr/bin:/bin",
               "PYTHONPATH": str(wt / Path(cfg["repo"]["source_dir"]).parent)}
        p = subprocess.run(["python", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            cfg["repo"]["tests_dir"]], cwd=wt, env=env,
                           capture_output=True, text=True)
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "baseline_pytest.log").write_text(p.stdout + p.stderr)
    tail = (p.stdout.strip().splitlines() or ["?"])[-1]
    if p.returncode != 0:
        raise SystemExit(f"Baseline test suite fails at base commit: {tail}")
    return {"base_commit": cfg["repo"]["base_commit"], "pytest": tail}


def variation_report(specs: list, out: Path) -> dict:
    ids = [s.id for s in specs]
    matrix = similarity_matrix([s.instruction for s in specs])
    files = {s.id: set(s.touched_files) for s in specs}
    symbols = {s.id: set(s.new_symbols) for s in specs}
    pairs = []
    for i in range(len(specs)):
        for j in range(i + 1, len(specs)):
            pairs.append({"a": ids[i], "b": ids[j], "instruction_cosine": matrix[i][j],
                          "touched_files_jaccard": round(jaccard(files[ids[i]], files[ids[j]]), 3),
                          "new_symbols_overlap": sorted(symbols[ids[i]] & symbols[ids[j]])})
    data = {"tasks": ids, "categories": {s.id: s.category for s in specs},
            "instruction_similarity_matrix": matrix, "pairs": pairs,
            "max_instruction_cosine": max((p["instruction_cosine"] for p in pairs), default=0)}
    out.write_text(json.dumps(data, indent=2))
    return data


def write_markdown_report(path: Path, baseline: dict, reports: list, variation: dict,
                          failures: list, backend: str, model: str) -> None:
    lines = ["# Validation report", "",
             f"- Repository: pallets/click @ `{baseline['base_commit']}` (tag 8.5.1)",
             f"- Baseline test suite: `{baseline['pytest']}`",
             f"- Generation backend: `{backend}` (model: `{model}`)",
             f"- Tasks produced: {len(reports)}; discarded: {len(failures)}", "",
             "## Validation matrix", "",
             "| Task | F2P | P2P | nop reward | oracle reward | mutants killed | Harbor nop / oracle |",
             "|---|---|---|---|---|---|---|"]
    for r in reports:
        killed = sum(m["killed"] for m in r.mutants)
        h = r.harbor
        harbor = (f"{h.get('nop')} / {h.get('oracle')}" if "nop" in h
                  else h.get("skipped", "not run"))
        lines.append(f"| {r.task_id} | {r.f2p} | {r.p2p} | {r.nop_reward} | "
                     f"{r.oracle_reward} | {killed}/{len(r.mutants)} | {harbor} |")
    lines += ["", "## Variation", "",
              f"Maximum pairwise TF-IDF cosine similarity between instructions: "
              f"**{variation['max_instruction_cosine']}**", "",
              "| Pair | instruction cosine | touched-files Jaccard |", "|---|---|---|"]
    for p in variation["pairs"]:
        lines.append(f"| {p['a']} vs {p['b']} | {p['instruction_cosine']} | "
                     f"{p['touched_files_jaccard']} |")
    lines += ["", "## Surviving mutants (tests did not catch these)", ""]
    any_survivor = False
    for r in reports:
        for m in r.mutants:
            if not m["killed"]:
                any_survivor = True
                lines.append(f"- `{r.task_id}` {m['file']}:{m['line']} "
                             f"({m['operator']}): `{m['mutated'].strip()}`")
    if not any_survivor:
        lines.append("None.")
    if failures:
        lines += ["", "## Discarded tasks", ""]
        lines += [f"- `{f['id']}`: {f['error'][:300]}" for f in failures]
    path.write_text("\n".join(lines) + "\n")


def cmd_run(args) -> int:
    cfg = load_config(Path(args.config))
    cache = ROOT / ".cache"
    gens = ROOT / "generations" / cfg["repo"]["name"]
    gens.mkdir(parents=True, exist_ok=True)
    tasks_dir = Path(args.out).resolve()
    evidence = ROOT / "validation"

    log(f"Cloning {cfg['repo']['url']} and checking base commit")
    repo = ensure_clone(cfg["repo"]["url"], Path(args.repo).resolve() if args.repo
                        else cache / "repos" / cfg["repo"]["name"], cfg["repo"]["base_commit"])

    log("Baseline: running the existing test suite at the base commit")
    baseline = baseline_check(repo, cfg, cache, evidence)
    log(f"Baseline OK: {baseline['pytest']}")

    log("Analysing repository")
    with worktree(repo, cfg["repo"]["base_commit"], cache / "worktrees" / "analyze") as wt:
        profile = analyzer.analyze(wt, cfg["repo"]["source_dir"], cfg["repo"]["tests_dir"])
    analyzer.write_profile(profile, evidence / "repo_profile.json")
    log(f"{len(profile['public_api'])} public names, "
        f"{len(profile['extension_points'])} extension points")

    backend = get_backend(args.backend, gens, args.model)
    log(f"LLM backend: {backend.name} ({backend.model})")

    ideas = ideation.run(backend, repo, profile, cfg, gens, evidence)
    if args.only:
        ideas = [i for i in ideas if i["id"] in args.only.split(",")]
    log(f"Selected {len(ideas)} ideas: {[i['id'] for i in ideas]}")

    specs, reports, failures = [], [], []
    for idea in ideas:
        log(f"--- {idea['id']}")
        try:
            spec = generator.generate(backend, repo, cfg, idea, gens,
                                      cache / "worktrees" / "gen")
        except LLMError as e:
            failures.append({"id": idea["id"], "error": f"generation: {e}"})
            continue
        for round_ in range(cfg["generation"]["max_repair_rounds"] + 1):
            try:
                task_dir, rep = validate(spec, repo, cfg, tasks_dir, evidence / "tasks",
                                         cache, mutants=args.mutants,
                                         use_harbor=args.harbor)
                log(f"OK nop={rep.nop_reward} oracle={rep.oracle_reward} "
                    f"f2p={rep.f2p} p2p={rep.p2p} mutation score={rep.mutation_score}")
                specs.append(spec)
                reports.append(rep)
                break
            except ValidationError as e:
                log(f"validation failed (round {round_}): {str(e)[:200]}")
                if round_ == cfg["generation"]["max_repair_rounds"]:
                    failures.append({"id": spec.id, "error": str(e)})
                    break
                try:
                    spec = generator.repair(backend, repo, cfg, spec, str(e), gens,
                                            cache / "worktrees" / "gen")
                except LLMError as le:
                    failures.append({"id": spec.id, "error": f"{e}\nrepair: {le}"})
                    break

    variation = variation_report(specs, evidence / "variation_report.json")
    summary = {
        "base_commit": cfg["repo"]["base_commit"], "baseline": baseline,
        "backend": backend.name, "model": backend.model,
        "tasks": [{"id": r.task_id, "nop_reward": r.nop_reward,
                   "oracle_reward": r.oracle_reward, "fail_to_pass": r.f2p,
                   "pass_to_pass": r.p2p, "mutants": len(r.mutants),
                   "mutants_killed": sum(m["killed"] for m in r.mutants),
                   "harbor": r.harbor} for r in reports],
        "discarded": failures,
        "max_instruction_cosine": variation["max_instruction_cosine"],
    }
    (evidence / "summary.json").write_text(json.dumps(summary, indent=2))
    for r in reports:
        (evidence / "tasks" / r.task_id / "mutants.json").write_text(
            json.dumps(r.mutants, indent=2))
    write_markdown_report(evidence / "REPORT.md", baseline, reports, variation,
                          failures, backend.name, backend.model)
    log(f"Done: {len(reports)} tasks in {tasks_dir}; report in validation/REPORT.md")
    return 0 if len(reports) >= 1 and not failures else 1


def cmd_analyze(args) -> int:
    cfg = load_config(Path(args.config))
    repo = ensure_clone(cfg["repo"]["url"], ROOT / ".cache" / "repos" / cfg["repo"]["name"],
                        cfg["repo"]["base_commit"])
    with worktree(repo, cfg["repo"]["base_commit"], ROOT / ".cache" / "worktrees" / "an") as wt:
        profile = analyzer.analyze(wt, cfg["repo"]["source_dir"], cfg["repo"]["tests_dir"])
    print(analyzer.summarize(profile))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="taskfactory",
                                 description="Harbor coding-task factory for pallets/click")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="full pipeline: analyse, ideate, generate, validate")
    r.add_argument("--config", default=str(ROOT / "config" / "click.toml"))
    r.add_argument("--repo", help="existing local clone of click (optional)")
    r.add_argument("--out", default=str(ROOT / "tasks"))
    r.add_argument("--backend", default="auto",
                   choices=["auto", "anthropic", "openai", "replay"])
    r.add_argument("--model", help="override the model name")
    r.add_argument("--mutants", type=int, default=8, help="mutants per task (0 = off)")
    r.add_argument("--harbor", action="store_true",
                   help="also run real `harbor run` nop/oracle trials (needs Docker)")
    r.add_argument("--only", help="comma-separated idea ids to (re)build")
    r.set_defaults(func=cmd_run)
    a = sub.add_parser("analyze", help="print the repository profile")
    a.add_argument("--config", default=str(ROOT / "config" / "click.toml"))
    a.set_defaults(func=cmd_analyze)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
