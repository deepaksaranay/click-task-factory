# Add a `step` option to `click.IntRange`

Some integer options only make sense in fixed increments, such as ports in blocks of 10 or percentages in steps of 5. Extend `click.IntRange` so it can require values to land on a step grid.

## API

`IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)`

- `step` is a new keyword argument and must be the last parameter. `None` (the default) keeps today's behaviour exactly.
- If `step` is given and is less than 1, raise `ValueError` from the constructor. `step=1` is valid and accepts every integer in the range.
- `FloatRange` is unchanged.

## Grid rules

- The grid starts at the **base**:
  - `min` when `min` is set and closed,
  - `min + 1` when `min` is set and `min_open=True`,
  - `0` when `min` is `None`.
- A value is valid when `(value - base) % step == 0`.
- The normal range check runs first. A value outside the range still fails with the existing `... is not in the range ...` message.
- A value inside the range but off the grid fails with exactly:
  `{value} is not a valid step of {step} from {base}.`
  For example: `7 is not a valid step of 5 from 0.`
- With `clamp=True`, a value outside the range is clamped as usual. If the clamped value is off the grid, move it **inwards** to the nearest grid value. For example, `IntRange(0, 10, step=3, clamp=True)` turns `50` into `9` and `-5` into `0`. Values that are inside the range but off the grid still fail, even with `clamp=True`.

## Display

- When `step` is set, append `, step {step}` to the range description returned by `_describe_range()`. For example, `IntRange(0, 100, step=5)._describe_range() == "0<=x<=100, step 5"` and `repr()` gives `<IntRange 0<=x<=100, step 5>`. Option help text shows the same string, e.g. `[8000<=x<=8100, step 10]`.
- `to_info_dict()` includes a `"step"` key **only** when `step` is set. Without `step`, the info dict must stay exactly as it is today.

Existing behaviour must not change, and the existing test suite must keep passing.
