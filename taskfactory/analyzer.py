"""Static analysis of the target repository.

Builds a ``repo_profile.json`` describing the public API, the classes and
functions in each module, constructor signatures and which test files exercise
which modules. The profile drives ideation (what can be extended) and
diversity (which module or category each task targets).
"""

from __future__ import annotations

import ast
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


def _signature(fn: ast.FunctionDef) -> list[str]:
    args = fn.args
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    if args.vararg:
        names.append("*" + args.vararg.arg)
    if args.kwarg:
        names.append("**" + args.kwarg.arg)
    return [n for n in names if n not in ("self", "cls")]


def _public_exports(init_file: Path) -> list[str]:
    tree = ast.parse(init_file.read_text(encoding="utf-8"))
    names = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.append(alias.asname or alias.name)
    return sorted(set(n for n in names if not n.startswith("_")))


def _bases(node: ast.ClassDef) -> list[str]:
    out = []
    for b in node.bases:
        if isinstance(b, ast.Subscript):
            b = b.value
        out.append(ast.unparse(b))
    return out


def analyze_module(path: Path, root: Path) -> dict:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    classes, functions = [], []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = {}
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    methods[item.name] = _signature(item)
            classes.append({
                "name": node.name,
                "bases": _bases(node),
                "line": node.lineno,
                "init_params": methods.get("__init__", []),
                "methods": sorted(m for m in methods if not m.startswith("__")),
                "doc": (ast.get_docstring(node) or "").split("\n\n")[0][:200],
            })
        elif isinstance(node, ast.FunctionDef) and not any(
            isinstance(d, ast.Name) and d.id == "overload" or
            isinstance(d, ast.Attribute) and d.attr == "overload"
            for d in node.decorator_list
        ):
            functions.append({
                "name": node.name,
                "line": node.lineno,
                "params": _signature(node),
                "doc": (ast.get_docstring(node) or "").split("\n\n")[0][:200],
            })
    return {
        "path": str(path.relative_to(root)),
        "lines": src.count("\n") + 1,
        "classes": classes,
        "functions": functions,
    }


def map_tests(tests_dir: Path, modules: list[str], root: Path) -> dict[str, list[str]]:
    """Map each module to the test files that reference its public names."""
    usage: dict[str, list[str]] = defaultdict(list)
    test_files = sorted(tests_dir.rglob("test_*.py"))
    for tf in test_files:
        text = tf.read_text(encoding="utf-8", errors="ignore")
        for mod in modules:
            stem = Path(mod).stem.lstrip("_")
            if re.search(rf"\b{re.escape(stem)}\b", text):
                usage[mod].append(str(tf.relative_to(root)))
    return dict(usage)


# Heuristics that turn the raw profile into extension points: places where
# new behaviour can be added without rewriting the library.
EXTENSION_RULES = [
    ("new-param-type", lambda c: any("ParamType" in b for b in c["bases"])),
    ("param-type-behaviour", lambda c: "Range" in c["name"]),
    ("command-dispatch", lambda c: c["name"] in {"Group", "CommandCollection"}),
    ("command-validation", lambda c: c["name"] == "Command"),
    ("option-behaviour", lambda c: c["name"] in {"Option", "Argument", "Parameter"}),
    ("formatting", lambda c: "Formatter" in c["name"]),
    ("testing-utilities", lambda c: c["name"] in {"CliRunner", "Result"}),
]

FUNCTION_RULES = [
    ("interactive-io", re.compile(r"^(prompt|confirm|pause|edit|launch|getchar)$")),
    ("output-styling", re.compile(r"^(style|secho|echo_via_pager|progressbar)$")),
]


def extension_points(modules: list[dict]) -> list[dict]:
    points = []
    for mod in modules:
        for cls in mod["classes"]:
            for category, rule in EXTENSION_RULES:
                if rule(cls):
                    points.append({"category": category, "module": mod["path"],
                                   "symbol": cls["name"], "line": cls["line"]})
        for fn in mod["functions"]:
            for category, rx in FUNCTION_RULES:
                if rx.match(fn["name"]):
                    points.append({"category": category, "module": mod["path"],
                                   "symbol": fn["name"], "line": fn["line"]})
    return points


def analyze(repo: Path, source_dir: str, tests_dir: str) -> dict:
    src = repo / source_dir
    modules = [analyze_module(p, repo) for p in sorted(src.glob("*.py"))]
    exports = _public_exports(src / "__init__.py")
    points = extension_points(modules)
    return {
        "source_dir": source_dir,
        "public_api": exports,
        "modules": modules,
        "tests_by_module": map_tests(repo / tests_dir, [m["path"] for m in modules], repo),
        "test_file_count": len(list((repo / tests_dir).rglob("test_*.py"))),
        "extension_points": points,
        "categories": dict(Counter(p["category"] for p in points)),
    }


def summarize(profile: dict, max_items: int = 60) -> str:
    """Compact text rendering for LLM prompts."""
    lines = [f"Public API ({len(profile['public_api'])} names): "
             + ", ".join(profile["public_api"])]
    lines.append("Extension points:")
    for p in profile["extension_points"][:max_items]:
        lines.append(f"  - [{p['category']}] {p['module']}:{p['line']} {p['symbol']}")
    for m in profile["modules"]:
        if m["lines"] < 100:
            continue
        cls = ", ".join(f"{c['name']}({', '.join(c['init_params'][:6])})"
                        for c in m["classes"][:12])
        fns = ", ".join(f["name"] for f in m["functions"][:15])
        lines.append(f"Module {m['path']} ({m['lines']} lines): classes {cls}; functions {fns}")
    return "\n".join(lines)


def write_profile(profile: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
