"""Git and filesystem helpers."""

from __future__ import annotations

import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class CommandError(RuntimeError):
    pass


def run(cmd: list[str], cwd: Path | str | None = None, check: bool = True,
        env: dict | None = None, timeout: int | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                          timeout=timeout)
    if check and proc.returncode != 0:
        raise CommandError(
            f"{' '.join(cmd)} failed ({proc.returncode})\n{proc.stdout}\n{proc.stderr}"
        )
    return proc


def git(repo: Path, *args: str, check: bool = True) -> str:
    return run(["git", *args], cwd=repo, check=check).stdout.strip()


def ensure_clone(url: str, dest: Path, base_commit: str) -> Path:
    """Clone ``url`` into ``dest`` (if needed) and verify ``base_commit`` exists."""
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--quiet", url, str(dest)])
    else:
        git(dest, "fetch", "--quiet", "--tags", "origin", check=False)
    full = git(dest, "rev-parse", f"{base_commit}^{{commit}}")
    if len(full) != 40:
        raise CommandError(f"Could not resolve base commit {base_commit}")
    return dest


def upstream_ref(repo: Path) -> str:
    """Return the newest upstream branch ref, used for the novelty check."""
    for ref in ("origin/main", "origin/master", "origin/HEAD"):
        if git(repo, "rev-parse", "--verify", "--quiet", ref, check=False):
            return ref
    return "HEAD"


@contextmanager
def worktree(repo: Path, commit: str, path: Path) -> Iterator[Path]:
    """A throw-away detached worktree at ``commit``."""
    if path.exists():
        git(repo, "worktree", "remove", "--force", str(path), check=False)
        shutil.rmtree(path, ignore_errors=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    git(repo, "worktree", "add", "--quiet", "--detach", str(path), commit)
    try:
        yield path
    finally:
        git(repo, "worktree", "remove", "--force", str(path), check=False)
        shutil.rmtree(path, ignore_errors=True)
        git(repo, "worktree", "prune", check=False)
