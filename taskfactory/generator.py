"""Turn a selected idea into a task spec: instruction, reference patch, tests.

The model never writes a diff directly (diffs written by models are often
malformed). It returns search/replace edits, which are applied to a clean
worktree at the base commit; ``git diff`` then produces the reference patch.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .llm import Backend, LLMError, ReplayBackend
from .repo import git, worktree

GEN_SYSTEM = """You are an expert Python engineer and maintainer of Click.
You write precise feature specifications, minimal high-quality implementations
in Click's code style, and thorough pytest tests. You never weaken or modify
existing tests."""

GEN_PROMPT = """Base commit: {base_commit}

Feature idea:
{idea}

Relevant source files at the base commit:
{sources}

Example of the project's test style (tests/conftest.py provides a `runner`
fixture that is a click.testing.CliRunner):
{test_example}

Produce a JSON object with:
- "instruction": Markdown task description for a developer who has only the
  repository. It must fully specify the public API (names, signatures,
  defaults), rules, edge cases and EXACT error messages that tests assert on.
  Do not mention the tests or the solution.
- "edits": list of {{"path": "src/click/...", "search": "exact existing text",
  "replace": "new text"}}. Each search string must occur exactly once.
- "feature_tests": a complete pytest module (string). At least 8 tests. Most
  must FAIL on the base commit and PASS with your edits. Cover happy paths,
  edge cases and error messages. No network, no sleeps, deterministic.
- "touched_files": list of paths you edited.
- "new_symbols": public identifiers you introduced.
Reply with JSON only."""

REPAIR_PROMPT = """Your previous task spec failed validation:

{error}

Previous spec:
{spec}

Return a corrected JSON object with the same keys. Keep the feature the same;
fix the implementation, the tests or the instruction so that:
- every feature test fails on the base commit and passes with the edits,
- the existing test suite still passes with the edits,
- the instruction specifies everything the tests check."""


@dataclass
class TaskSpec:
    id: str
    title: str
    category: str
    difficulty: str
    instruction: str
    patch: str
    feature_tests: str
    touched_files: list[str]
    new_symbols: list[str] = field(default_factory=list)
    model: str = "unknown"
    edits: list[dict] = field(default_factory=list)

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "instruction.md").write_text(self.instruction, encoding="utf-8")
        (directory / "solution.patch").write_text(self.patch, encoding="utf-8")
        (directory / "test_feature.py").write_text(self.feature_tests, encoding="utf-8")
        meta = {k: getattr(self, k) for k in
                ("id", "title", "category", "difficulty", "touched_files",
                 "new_symbols", "model")}
        (directory / "spec.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> "TaskSpec":
        meta = json.loads((directory / "spec.json").read_text(encoding="utf-8"))
        return cls(
            instruction=(directory / "instruction.md").read_text(encoding="utf-8"),
            patch=(directory / "solution.patch").read_text(encoding="utf-8"),
            feature_tests=(directory / "test_feature.py").read_text(encoding="utf-8"),
            **meta,
        )


def _sources_for(repo: Path, base_commit: str, idea: dict) -> str:
    paths = {idea["target_module"], "src/click/__init__.py"}
    chunks = []
    for p in sorted(paths):
        text = git(repo, "show", f"{base_commit}:{p}", check=False)
        if text:
            chunks.append(f"=== {p} ===\n{text}")
    return "\n\n".join(chunks)


def apply_edits(repo: Path, base_commit: str, edits: list[dict], scratch: Path) -> str:
    """Apply search/replace edits on a clean worktree and return the git diff."""
    with worktree(repo, base_commit, scratch) as wt:
        for e in edits:
            target = wt / e["path"]
            text = target.read_text(encoding="utf-8") if target.exists() else ""
            if e.get("search"):
                count = text.count(e["search"])
                if count != 1:
                    raise LLMError(
                        f"search text for {e['path']} found {count} times (need 1)")
                text = text.replace(e["search"], e["replace"], 1)
            else:
                text = e["replace"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        git(wt, "add", "-A")
        return git(wt, "diff", "--cached") + "\n"


def generate(backend: Backend, repo: Path, cfg: dict, idea: dict,
             generations_dir: Path, scratch: Path) -> TaskSpec:
    cache = generations_dir / idea["id"]
    if isinstance(backend, ReplayBackend):
        return TaskSpec.load(cache)

    base = cfg["repo"]["base_commit"]
    prompt = GEN_PROMPT.format(
        base_commit=base,
        idea=json.dumps(idea, indent=2),
        sources=_sources_for(repo, base, idea),
        test_example=git(repo, "show", f"{base}:tests/test_defaults.py")[:3000],
    )
    raw = backend.complete_json(GEN_SYSTEM, prompt, max_tokens=32000)
    spec = _spec_from_raw(backend, repo, base, idea, raw, scratch)
    spec.save(cache)
    return spec


def repair(backend: Backend, repo: Path, cfg: dict, spec: TaskSpec, error: str,
           generations_dir: Path, scratch: Path) -> TaskSpec:
    if isinstance(backend, ReplayBackend):
        raise LLMError("Replay backend cannot repair; recorded spec failed validation")
    base = cfg["repo"]["base_commit"]
    prompt = REPAIR_PROMPT.format(error=error[-6000:], spec=json.dumps({
        "instruction": spec.instruction, "edits": spec.edits,
        "feature_tests": spec.feature_tests, "touched_files": spec.touched_files,
        "new_symbols": spec.new_symbols}))
    raw = backend.complete_json(GEN_SYSTEM, prompt, max_tokens=32000)
    idea = {"id": spec.id, "title": spec.title, "category": spec.category,
            "difficulty": spec.difficulty}
    new = _spec_from_raw(backend, repo, base, idea, raw, scratch)
    new.save(generations_dir / spec.id)
    return new


def _spec_from_raw(backend, repo, base, idea, raw, scratch) -> TaskSpec:
    for key in ("instruction", "edits", "feature_tests"):
        if key not in raw:
            raise LLMError(f"model output missing '{key}'")
    patch = apply_edits(repo, base, raw["edits"], scratch)
    if not patch.strip():
        raise LLMError("edits produced an empty patch")
    return TaskSpec(
        id=idea["id"], title=idea["title"], category=idea.get("category", "feature"),
        difficulty=idea.get("difficulty", "medium"), instruction=raw["instruction"],
        patch=patch, feature_tests=raw["feature_tests"],
        touched_files=raw.get("touched_files") or [e["path"] for e in raw["edits"]],
        new_symbols=raw.get("new_symbols", idea.get("new_symbols", [])),
        model=backend.model, edits=raw["edits"],
    )
