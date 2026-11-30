# click-task-factory

An automated **Coding Task Factory** for the Innodata AI Hackathon. It reads a local clone of
[`pallets/click`](https://github.com/pallets/click) at a pinned upstream release commit and
produces **Harbor 0.25.x** feature-development task packages. Every package is validated
automatically: the untouched repo must score 0.0, the reference implementation must score 1.0,
the existing suite must keep passing, and mutation testing must show the tests catch broken
implementations.

- **Target repo:** pallets/click, tag `8.5.1`, `base_commit = cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Output:** 5 distinct feature tasks in [`tasks/`](tasks/)
- **Evidence:** [`validation/REPORT.md`](validation/REPORT.md), with logs in [`validation/`](validation/)
- **Design write-up:** [`docs/TECHNICAL.md`](docs/TECHNICAL.md)

## Pipeline

```mermaid
flowchart LR
    A[Clone click\n@ base_commit] --> B[Baseline check\nexisting suite passes]
    B --> C[AST analysis\npublic API + extension points]
    C --> D[LLM ideation]
    D --> E{Filters\nscope / novelty vs upstream /\ndiversity}
    E --> F[LLM generation\ninstruction + edits + tests]
    F --> G[Apply edits on worktree\ngit diff = solution.patch]
    G --> H[Package Harbor task]
    H --> I[nop + oracle trials\nderive fail_to_pass / pass_to_pass]
    I --> J{nop = 0.0\noracle = 1.0?}
    J -- no --> K[Repair loop\nerror log back to LLM] --> F
    J -- yes --> L[Mutation testing]
    L --> M[Variation report\n+ REPORT.md]
```

## Results (from `validation/REPORT.md`)

| Task | Subsystem | F2P tests | P2P tests | nop | oracle | mutants killed |
|---|---|---|---|---|---|---|
| `click-duration-param-type` | new `click.Duration` type | 30 | 2434 | 0.0 | 1.0 | 10/10 |
| `click-intrange-step` | `IntRange(step=…)` behaviour change | 13 | 2434 | 0.0 | 1.0 | 10/10 |
| `click-command-aliases` | `Group` dispatch + help | 11 | 2434 | 0.0 | 1.0 | 7/9 * |
| `click-prompt-max-attempts` | `click.prompt` + `Option` | 8 | 2435 | 0.0 | 1.0 | 5/5 |
| `click-mutually-exclusive-params` | `Command` validation | 13 | 2434 | 0.0 | 1.0 | 6/6 |

\* Both surviving mutants are equivalent: they don't change behaviour (see the report).

The highest pairwise TF-IDF cosine similarity between task instructions is **0.29**. Ideation
rejected 3 candidates: one already existed at the base commit (`Choice(case_sensitive)`), one was a
bug fix, and one was a near-duplicate of the `IntRange` step idea.

## Task package layout (Harbor 0.25)

```
tasks/<task-id>/
├── instruction.md            # the only file the coding agent sees
├── task.toml                 # metadata: repo, base_commit, license, category, counts
├── environment/Dockerfile    # python:3.13-slim + click cloned at base_commit, pip install -e .
├── solution/
│   ├── solve.sh              # oracle: git apply solution.patch
│   └── solution.patch        # reference implementation
└── tests/
    ├── test.sh               # restores original tests, runs pytest, writes reward
    ├── test_feature.py       # new feature tests (copied in at verification time only)
    ├── fail_to_pass.json     # SWE-bench style
    ├── pass_to_pass.json     # SWE-bench style (full existing suite)
    ├── regression_tests.txt  # existing test files guarding against regressions
    ├── compute_reward.py     # reward rules below
    └── harbor_report.py      # pytest plugin recording per-test outcomes
```

**Reward:** any regression failure → 0.0. All feature tests pass → 1.0. Otherwise → the share of
passing feature tests. A crashed environment writes no reward (null).

## Quick start

Requirements: Python 3.11+, Git. Docker plus `pip install "harbor==0.25.*"` are needed only for
real Harbor trials.

### Linux / macOS / WSL

```bash
git clone https://github.com/deepaksaranay/click-task-factory
cd click-task-factory

# Reproduce the submitted tasks from the recorded model outputs (no API key needed)
python3 -m taskfactory run --backend replay

# Generate new tasks with a live model
export ANTHROPIC_API_KEY=...        # or OPENAI_API_KEY=...
python3 -m taskfactory run --backend anthropic --out tasks-new

# Real Harbor validation matrix (Docker must be running)
pip install "harbor==0.25.*"
./scripts/run_harbor.sh             # or add --harbor to the run command
```

### Windows (PowerShell)

The pipeline's validator runs `bash` scripts, so run the pipeline in WSL or Docker. The Harbor
trials work directly from PowerShell with Docker Desktop:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_harbor.ps1
```

### Docker (standardised environment)

```bash
docker build -t click-task-factory .
docker run --rm -v "$PWD/out:/work/out" click-task-factory
# live generation:
docker run --rm -e ANTHROPIC_API_KEY -v "$PWD/out:/work/out" click-task-factory --backend anthropic --out /work/out/tasks
```

### Single Harbor commands

```bash
harbor run -p tasks/click-command-aliases -a nop    -k 1 -o jobs/nop    --no-delete -y   # expect 0.0
harbor run -p tasks/click-command-aliases -a oracle -k 1 -o jobs/oracle --no-delete -y   # expect 1.0
```

## CLI

```
python3 -m taskfactory run [--backend auto|anthropic|openai|replay] [--model NAME]
                           [--repo PATH_TO_LOCAL_CLONE] [--out DIR]
                           [--mutants N] [--harbor] [--only id1,id2]
python3 -m taskfactory analyze          # print the repository profile
```

## Repository map

| Path | Purpose |
|---|---|
| `taskfactory/repo.py` | clone, base-commit check, throw-away git worktrees |
| `taskfactory/analyzer.py` | AST profile of the public API and extension points |
| `taskfactory/ideation.py` | LLM ideation plus scope, novelty and diversity filters |
| `taskfactory/generator.py` | LLM spec generation as search/replace edits, and the repair loop |
| `taskfactory/packager.py` | writes the Harbor task layout from `templates/` |
| `taskfactory/validator.py` | nop/oracle trials, f2p/p2p derivation, mutation testing, Harbor runs |
| `taskfactory/similarity.py` | TF-IDF cosine used for variation checks |
| `generations/click/` | recorded model outputs, replayable without API keys |
| `validation/` | baseline log, repo profile, ideation and variation reports, per-trial logs |

## Validation evidence

- `validation/baseline_pytest.log`: existing suite at the base commit
- `validation/tasks/<id>/{nop,oracle}/`: `pytest.log`, `summary.json`, `reward.txt`, `test_results.json`
- `validation/tasks/<id>/mutants/` and `mutants.json`: every mutant and its reward
- `validation/ideation_report.json`: every rejected idea with the reason
- `validation/variation_report.json`: pairwise similarity matrix
- `validation/harbor_lint.txt`: `harbor lint` output. The only finding is `shared-verifier`, which
  is intentional: the verifier must inspect the agent's modified workspace. `test.sh` restores the
  original tests before running, so editing tests can't change the reward.
- `validation/pipeline_run.log`: console log of the run that produced `tasks/`

No manual fixes were applied to the generated packages.

## Declared tools and models

Claude Opus 5.5 (Anthropic) was used as the coding agent to write the pipeline and to produce the
recorded ideation and generation outputs in `generations/click/`. Other tools: Harbor 0.25.0,
pytest 9.2.0, Python 3.13, Git, Docker.

## License

The pipeline code is MIT-licensed. The generated patches modify Click, which is BSD-3-Clause
(recorded in each `task.toml`).
