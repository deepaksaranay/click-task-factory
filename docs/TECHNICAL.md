# Technical explanation

## Goal

Read a local clone of `pallets/click` at a pinned upstream commit and automatically produce
Harbor 0.25.x feature-development task packages. A package is accepted only if:

- the untouched repository scores **0.0** (the `nop` agent),
- the reference implementation scores **1.0** (the `oracle` agent),
- the existing test suite keeps passing with the reference implementation, and
- the feature tests catch broken versions of the reference implementation (mutation testing).

## Baseline commit

| | |
|---|---|
| Repository | https://github.com/pallets/click |
| Release | tag `8.5.1` |
| `base_commit` | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Existing suite at that commit | 2434 passed, 24 skipped, 1 xfailed (stress tests deselected by the project's own `addopts`) |

The pipeline re-runs the suite at the base commit before doing anything else and stops if it fails
(`validation/baseline_pytest.log`).

## Pipeline stages

1. **Clone and baseline** (`repo.py`, `cli.baseline_check`). Clones the repo, resolves the full
   40-character hash, and runs the existing tests in a clean worktree.
2. **Static analysis** (`analyzer.py`). Walks the AST of `src/click/*.py` to collect the public API
   (the exports in `__init__.py`), classes with their constructor parameters, functions, and which
   test files reference which modules. Rule-based detectors turn these into *extension points*
   grouped into categories (`new-param-type`, `param-type-behaviour`, `command-dispatch`,
   `command-validation`, `option-behaviour`, `interactive-io`, `output-styling`, `formatting`,
   `testing-utilities`). Output: `validation/repo_profile.json`.
3. **Ideation** (`ideation.py`). The LLM receives the profile and proposes twice as many candidate
   features as needed. Three automatic filters follow:
   - *Scope*: a regex rejects bug fixes, refactors, docs-only, deprecations and performance work.
   - *Novelty*: every new public symbol must be absent (`git grep`) both at the base commit and on
     the newest upstream branch (`origin/main`), so the feature doesn't already exist upstream.
   - *Diversity*: a greedy selector prefers uncovered categories and modules, and rejects ideas
     whose TF-IDF cosine similarity to an already selected idea is above 0.55.

   Output: `validation/ideation_report.json`, which lists every rejected idea with the reason.
4. **Generation** (`generator.py`). For each idea the LLM gets the target module's source at the
   base commit and an example test file, and returns JSON with the instruction, search/replace
   edits, a pytest module and the touched files. Edits are applied to a clean worktree and
   `git diff` becomes `solution/solution.patch`. The model never writes diffs itself, so the patches
   are never malformed.
5. **Packaging** (`packager.py`). Writes the Harbor layout from templates in `taskfactory/templates/`.
6. **Validation** (`validator.py`):
   1. A provisional package is run as `nop` and `oracle`. A small pytest plugin
      (`tests/harbor_report.py`) records the outcome of every test node ID.
   2. `fail_to_pass` = feature tests that fail on `nop` and pass on `oracle`. `pass_to_pass` =
      every test that passes in both runs. The task is rejected if the reference breaks any
      existing test, if any feature test fails with the reference, or if there are fewer than
      3 fail-to-pass tests.
   3. The final package is re-run: `nop` must give exactly 0.0 and `oracle` exactly 1.0.
   4. **Mutation testing**: single-line mutants of the code the patch adds (comparison flips,
      `and`/`or` swaps, `not` removal, boolean flips, off-by-one changes, and deleting a
      `return`/`raise`). Docstring and comment lines are skipped using `tokenize`, and mutants
      that don't compile are dropped. Each mutant runs through the real `test.sh`. A mutant is
      *killed* if its reward is below 1.0.
   5. With `--harbor`, the same matrix also runs through the real `harbor run` CLI in Docker.
7. **Repair loop**. When validation fails, the error log goes back to the LLM (up to 2 rounds) for a
   corrected spec. If it still fails, the task is discarded and listed in the report.
8. **Variation report**. Pairwise TF-IDF cosine similarity of the final instructions, plus Jaccard
   overlap of touched files and new symbols (`validation/variation_report.json`).

## Reward (tests/compute_reward.py)

```
any pass_to_pass test not passed (or a collection error)  -> 0.0
otherwise                                                 -> passed(fail_to_pass) / len(fail_to_pass)
no test report (environment crash)                        -> no reward written -> null
```

`test.sh` first restores the original `tests/` directory from the base commit, so an agent can't
change the reward by editing or deleting existing tests. The feature tests are copied into
the repo only at verification time. `instruction.md` is the only task file the agent sees.

## Design decisions and assumptions

- **Standard library only** for the pipeline (no Jinja, scikit-learn or LLM SDKs), which makes the
  judges' Docker run trivial. LLM calls use `urllib` against the Anthropic or OpenAI HTTP APIs.
  Keys are only read from environment variables.
- **Recorded generations** (`generations/click/`): the five submitted tasks were generated with
  Claude Opus 5.5 working as a coding agent on a worktree at the base commit, using the same
  output contract as `generator.py`. `--backend replay` re-runs every downstream stage (analysis,
  filtering, packaging, f2p/p2p derivation, nop/oracle validation, mutation testing, variation
  report) on these recorded outputs. With an API key, `--backend anthropic` or `--backend openai`
  generates new tasks end to end.
- **Local trial emulation**: Harbor trials need Docker images. The local validator runs the
  package's own `solve.sh` and `test.sh` (the same files Harbor copies into the container) against
  a fresh git worktree, with the paths injected as environment variables. Python (3.13) and pytest
  (9.2.0) match the versions in the task Dockerfile.
- **Environment**: `python:3.13-slim`, git clone of click checked out at `base_commit`, then
  `pip install -e . pytest==9.2.0`. No network is needed at verification time.
- **Task scope**: only new features or changes to existing behaviour. Bug fixes are filtered out
  at ideation.

## Variation strategy

The five tasks touch different subsystems and require different kinds of reasoning:

| Task | Subsystem | Kind of change |
|---|---|---|
| click-duration-param-type | `types.py` | New public type: parser with ordering rules, bounds, info dict |
| click-intrange-step | `types.py` | Changes existing behaviour: grid validation that interacts with open bounds and clamping |
| click-command-aliases | `core.py` (Group) | Command dispatch: lookup, conflict detection, help rendering, `invoked_subcommand` |
| click-prompt-max-attempts | `termui.py` + `Option` | Interactive I/O state machine: attempt counting, Abort, plumbing through `Option` |
| click-mutually-exclusive-params | `core.py` (Command) | Cross-parameter validation using `ParameterSource`, applies to groups too |

## Tools and models used (declared)

- Claude Opus 5.5 (Anthropic) as a coding agent: pipeline code, and the recorded ideation and
  generation outputs.
- Harbor 0.25.0, pytest 9.2.0, Python 3.13, Git, Docker.

## Known limitations

- The novelty check works at the symbol level. A feature could exist upstream under a different
  name. Ideation prompts and the upstream `git grep` reduce, but don't eliminate, this risk.
- Some surviving mutants are *equivalent* (they don't change behaviour, e.g. deleting
  `return None` at the end of a function), so a 100% mutation score isn't always reachable.
  Survivors are listed in `validation/REPORT.md` for review.
