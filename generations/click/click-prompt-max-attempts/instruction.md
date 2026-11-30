# Limit the number of invalid answers in `click.prompt`

Today `click.prompt` keeps asking forever while the user types invalid values. Scripts and CI jobs that feed input need a way to give up. Add an attempt limit.

## `click.prompt(..., max_attempts=None)`

- Add a new keyword argument `max_attempts: int | None = None` to `click.termui.prompt`, as the last parameter. Update the typing overloads to match.
- `None` keeps today's behaviour: keep prompting until the input is valid.
- If `max_attempts` is less than 1, raise `ValueError` before prompting.
- A **failed attempt** is either:
  1. an answer that fails conversion or validation (the existing `Error: ...` message is still printed), or
  2. a confirmation value (with `confirmation_prompt`) that doesn't match. The existing `Error: The two entered values do not match.` message is still printed.
- Empty input that just causes a re-prompt, when there is no default, does **not** count as an attempt.
- When the number of failed attempts reaches `max_attempts`, print `Error: Too many invalid attempts.` (to the same stream as the other errors, honouring `err`) and raise `click.Abort`. When run through a command, this leads to the usual `Aborted!` output and exit code 1.
- A valid answer before the limit is reached is returned normally.

## Options

- `click.Option` accepts a new keyword argument `prompt_max_attempts: int | None = None`, stored as `option.prompt_max_attempts`. When the option prompts for its value, this is passed to `prompt` as `max_attempts`.
- Do not add the new attribute to `to_info_dict()`.

Existing behaviour must not change, and the existing test suite must keep passing.
