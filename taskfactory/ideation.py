"""Feature ideation: propose, filter and select diverse feature tasks.

Filters applied to every candidate idea:
1. Scope:     bug fixes, refactors, docs-only and performance changes are rejected.
2. Novelty:   the new public symbols / parameters must not already exist at the
              base commit nor on the newest upstream branch (``git grep``).
3. Diversity: greedy selection that maximises distinct categories and target
              modules and rejects ideas too similar to already selected ones.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import analyzer
from .llm import Backend, ReplayBackend
from .repo import git, upstream_ref
from .similarity import cosine, tfidf_vectors

IDEATION_SYSTEM = """You are a senior maintainer of the Python library Click.
You design realistic, self-contained FEATURE requests (new behaviour or a change
to existing behaviour, never bug fixes) that a contributor could implement in
one pull request of 30-200 lines, testable with pytest without network access."""

IDEATION_PROMPT = """Repository profile:
{profile}

Propose {n} candidate feature tasks. Requirements:
- Each must add NEW public behaviour (new class, new keyword argument, new rule).
- They must differ in behaviour, rules or interactions (not renamed variants).
- Spread them across different categories/modules from the extension points.
- No bug fixes, refactors, docs-only, typing-only or performance work.
- Do not propose features that already exist in Click.

Reply with a JSON array; each item:
{{"id": "kebab-case-id", "title": "...", "category": "<extension point category>",
  "target_module": "src/click/<file>.py", "summary": "2-3 sentences",
  "new_symbols": ["identifiers that must not exist yet, e.g. Duration, max_attempts"],
  "difficulty": "easy|medium|hard"}}"""

OUT_OF_SCOPE = re.compile(
    r"\b(fix(es|ed)?|bug|crash|regression|typo|refactor|rename|docs? only|"
    r"performance|speed ?up|deprecat\w*)\b", re.I)


def propose(backend: Backend, profile: dict, n: int, generations_dir: Path) -> list[dict]:
    if isinstance(backend, ReplayBackend):
        return json.loads((generations_dir / "ideas.json").read_text())
    prompt = IDEATION_PROMPT.format(profile=analyzer.summarize(profile), n=n)
    ideas = backend.complete_json(IDEATION_SYSTEM, prompt)
    (generations_dir / "ideas.json").write_text(json.dumps(ideas, indent=2))
    return ideas


def scope_check(idea: dict) -> str | None:
    text = f"{idea.get('title', '')} {idea.get('summary', '')}"
    m = OUT_OF_SCOPE.search(text)
    return f"out of scope (mentions '{m.group(0)}')" if m else None


def novelty_check(repo: Path, idea: dict, base_commit: str, upstream: str,
                  source_dir: str) -> str | None:
    for sym in idea.get("new_symbols", []):
        pattern = rf"\b{re.escape(sym)}\b"
        for ref in (base_commit, upstream):
            hit = git(repo, "grep", "-n", "-E", pattern, ref, "--", source_dir,
                      check=False)
            if hit:
                where = "base commit" if ref == base_commit else upstream
                return f"'{sym}' already exists at {where}: {hit.splitlines()[0][:120]}"
    return None


def select(ideas: list[dict], n: int, max_similarity: float) -> tuple[list[dict], list[dict]]:
    """Greedy diverse selection. Returns (selected, rejected-with-reason)."""
    texts = [f"{i['title']} {i['summary']} {' '.join(i.get('new_symbols', []))}"
             for i in ideas]
    vecs = tfidf_vectors(texts)
    selected: list[int] = []
    rejected = []
    # Prefer ideas whose category / module are not yet covered.
    remaining = list(range(len(ideas)))
    while remaining and len(selected) < n:
        def score(i):
            cats = {ideas[j]["category"] for j in selected}
            mods = {ideas[j]["target_module"] for j in selected}
            return ((ideas[i]["category"] not in cats) * 2
                    + (ideas[i]["target_module"] not in mods))
        remaining.sort(key=score, reverse=True)
        i = remaining.pop(0)
        sims = [cosine(vecs[i], vecs[j]) for j in selected]
        if sims and max(sims) > max_similarity:
            rejected.append({**ideas[i], "rejected_because":
                             f"too similar to selected idea (cosine {max(sims):.2f})"})
            continue
        selected.append(i)
    for i in remaining:
        sims = [cosine(vecs[i], vecs[j]) for j in selected]
        if sims and max(sims) > max_similarity:
            reason = f"too similar to selected idea (cosine {max(sims):.2f})"
        else:
            reason = "not needed (quota reached)"
        rejected.append({**ideas[i], "rejected_because": reason})
    return [ideas[i] for i in selected], rejected


def run(backend: Backend, repo: Path, profile: dict, cfg: dict,
        generations_dir: Path, report_dir: Path) -> list[dict]:
    n = cfg["generation"]["tasks_per_repo"]
    ideas = propose(backend, profile, n * 2, generations_dir)
    upstream = upstream_ref(repo)
    accepted, rejected = [], []
    for idea in ideas:
        reason = scope_check(idea) or novelty_check(
            repo, idea, cfg["repo"]["base_commit"], upstream, cfg["repo"]["source_dir"])
        if reason:
            rejected.append({**idea, "rejected_because": reason})
        else:
            accepted.append(idea)
    selected, not_selected = select(accepted, n, cfg["generation"]["max_similarity"])
    report = {"upstream_ref": upstream, "candidates": len(ideas),
              "selected": selected, "rejected": rejected + not_selected}
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "ideation_report.json").write_text(json.dumps(report, indent=2))
    return selected
