# Support mutually exclusive parameters on commands

CLIs often have options that must not be combined, such as `--json`, `--yaml` and `--csv`. Add first-class support for declaring this on a command.

## API

- `click.Command.__init__` accepts a new keyword argument `mutually_exclusive`: a sequence of groups, where each group is a sequence of **parameter names** (the Python names, e.g. `"as_json"` for `@click.option("--json", "as_json")`). Default `None`.
- Store it on the instance as `cmd.mutually_exclusive`, a **list of tuples** (`[]` when not given).
- Because `Group` subclasses `Command` and the decorators forward keyword arguments, `@click.command(mutually_exclusive=...)` and `@click.group(mutually_exclusive=...)` must both work.
- Validate the groups in the constructor and raise `ValueError` if:
  - a group has fewer than two names, or
  - a name doesn't match any parameter in the command's `params`.

## Runtime rules

- After a command's parameters are parsed, check each group. A parameter counts as *given* only when its value came from the **command line** or an **environment variable** (`ParameterSource.COMMANDLINE` / `ParameterSource.ENVIRONMENT`). Defaults and default maps don't count.
- If two or more parameters of the same group are given, raise a `click.UsageError` (exit code 2) with exactly this message:
  `Options {labels} are mutually exclusive.`
  - Labels appear in the order the names were declared in the group, not the order the user typed them.
  - The label of an option is its first declared flag (`--json`). The label of an argument is its human-readable name (`SRC`).
  - Join two labels with ` and `. Join three or more as `a, b and c`.
  - Examples: `Options --json and --yaml are mutually exclusive.` and `Options --json, --yaml and --csv are mutually exclusive.`
- Skip the check during resilient parsing (shell completion), and don't let it interfere with `--help`.

Existing behaviour must not change, and the existing test suite must keep passing.
