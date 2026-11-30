# Validation report

- Repository: pallets/click @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (tag 8.5.1)
- Baseline test suite: `2434 passed, 24 skipped, 31000 deselected, 1 xfailed in 4.95s`
- Generation backend: `replay` (model: `claude-opus-5-5`)
- Tasks produced: 5; discarded: 0

## Validation matrix

| Task | F2P | P2P | nop reward | oracle reward | mutants killed | Harbor nop / oracle |
|---|---|---|---|---|---|---|
| click-duration-param-type | 30 | 2434 | 0.0 | 1.0 | 10/10 | not run |
| click-command-aliases | 11 | 2434 | 0.0 | 1.0 | 7/9 | not run |
| click-prompt-max-attempts | 8 | 2435 | 0.0 | 1.0 | 5/5 | not run |
| click-mutually-exclusive-params | 13 | 2434 | 0.0 | 1.0 | 6/6 | not run |
| click-intrange-step | 13 | 2434 | 0.0 | 1.0 | 10/10 | not run |

## Variation

Maximum pairwise TF-IDF cosine similarity between instructions: **0.287**

| Pair | instruction cosine | touched-files Jaccard |
|---|---|---|
| click-duration-param-type vs click-command-aliases | 0.059 | 0.0 |
| click-duration-param-type vs click-prompt-max-attempts | 0.095 | 0.0 |
| click-duration-param-type vs click-mutually-exclusive-params | 0.069 | 0.0 |
| click-duration-param-type vs click-intrange-step | 0.136 | 0.5 |
| click-command-aliases vs click-prompt-max-attempts | 0.062 | 0.5 |
| click-command-aliases vs click-mutually-exclusive-params | 0.287 | 1.0 |
| click-command-aliases vs click-intrange-step | 0.027 | 0.0 |
| click-prompt-max-attempts vs click-mutually-exclusive-params | 0.086 | 0.5 |
| click-prompt-max-attempts vs click-intrange-step | 0.066 | 0.0 |
| click-mutually-exclusive-params vs click-intrange-step | 0.036 | 0.0 |

## Surviving mutants (tests did not catch these)

- `click-command-aliases` src/click/core.py:1843 (statement deletion): `pass`
- `click-command-aliases` src/click/core.py:2159 (and -> or): `if cmd is not None or cmd_name not in self.commands:`
