# Add a `click.Duration` parameter type

Click has no built-in way to accept human-readable time spans such as `30s` or `1h30m`. Add a new parameter type, `click.Duration`, that converts these strings into `datetime.timedelta` objects.

## Public API

- Add the class `Duration` to `click.types` and export it from the top-level package, so `click.Duration` works.
- Constructor: `Duration(min: timedelta | None = None, max: timedelta | None = None)`.
  - `min` and `max` are optional **inclusive** bounds.
  - If both are given and `min > max`, raise `ValueError`.
- `Duration.name` must be `"duration"` and `repr(Duration())` must be `"DURATION"`.
- `to_info_dict()` must include the usual param type keys (`param_type` is `"Duration"`, `name` is `"duration"`) plus `"min"` and `"max"`, holding the bound values (or `None`).

## Parsing rules

- A value is one or more `<number><unit>` parts with no separators, e.g. `1h30m`, `2d4h`, `1m30s500ms`.
- The units are `d` (days), `h` (hours), `m` (minutes), `s` (seconds) and `ms` (milliseconds).
- Parts must appear in strictly decreasing unit order (`d`, `h`, `m`, `s`, `ms`), and each unit may appear at most once. `30m1h` and `1h1h` are invalid.
- `<number>` is a non-negative integer or decimal (`1.5h` = 90 minutes). A decimal point must have digits after it (`1.h` is invalid). Negative values are invalid.
- A bare number with no unit (`90`, `2.5`) means seconds.
- Whitespace inside the value is invalid (`1 h`, `1h 30m`). The empty string is invalid.
- If the value is already a `timedelta`, return it unchanged.

## Errors

- If the value can't be parsed, fail with the message `'<value>' is not a valid duration.` (the value is formatted with `repr`, e.g. `'soon' is not a valid duration.`). On the command line this is a usage error with exit code 2.
- If the parsed value is outside `min`/`max`, fail with `{value} is not in the range {range}.`. Here `{value}` is the parsed `timedelta` formatted with `str()`, and `{range}` is:
  - `x>={min}` when only `min` is set,
  - `x<={max}` when only `max` is set,
  - `{min}<=x<={max}` when both are set.

  Each bound is also formatted with `str()`, e.g. `0:00:01<=x<=0:05:00`. `min == max` is allowed.

## Example

```python
@click.command()
@click.option("--timeout", type=click.Duration(), default="30s")
def cli(timeout):
    click.echo(repr(timeout))
```

`cli --timeout 1h2m` prints `datetime.timedelta(seconds=3720)`.

Existing behaviour must not change, and the existing test suite must keep passing.
