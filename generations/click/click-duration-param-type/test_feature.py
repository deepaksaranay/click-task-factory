from datetime import timedelta

import pytest

import click


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("90", timedelta(seconds=90)),
        ("2.5", timedelta(seconds=2.5)),
        ("45s", timedelta(seconds=45)),
        ("10m", timedelta(minutes=10)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("1.5h", timedelta(hours=1, minutes=30)),
        ("2d4h", timedelta(days=2, hours=4)),
        ("250ms", timedelta(milliseconds=250)),
        ("1m30s500ms", timedelta(minutes=1, seconds=30, milliseconds=500)),
        ("1d2h3m4s5ms", timedelta(days=1, hours=2, minutes=3, seconds=4, milliseconds=5)),
    ],
)
def test_duration_parses_valid_values(value, expected):
    assert click.Duration().convert(value, None, None) == expected


@pytest.mark.parametrize(
    "value", ["", "abc", "h", "1h1h", "30m1h", "1 h", "1h 30m", "-5", "5x", "1.h"]
)
def test_duration_rejects_invalid_values(value):
    with pytest.raises(click.BadParameter, match="is not a valid duration"):
        click.Duration().convert(value, None, None)


def test_duration_passes_timedelta_through():
    td = timedelta(minutes=3)
    assert click.Duration().convert(td, None, None) is td


def test_duration_option_end_to_end(runner):
    @click.command()
    @click.option("--timeout", type=click.Duration(), default="30s")
    def cli(timeout):
        click.echo(repr(timeout))

    result = runner.invoke(cli, ["--timeout", "1h2m"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == repr(timedelta(hours=1, minutes=2))

    result = runner.invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == repr(timedelta(seconds=30))


def test_duration_invalid_on_command_line(runner):
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    result = runner.invoke(cli, ["--timeout", "soon"])
    assert result.exit_code == 2
    assert "'soon' is not a valid duration." in result.output


def test_duration_bounds():
    ty = click.Duration(min=timedelta(seconds=1), max=timedelta(minutes=5))
    assert ty.convert("1s", None, None) == timedelta(seconds=1)
    assert ty.convert("5m", None, None) == timedelta(minutes=5)

    with pytest.raises(click.BadParameter, match="is not in the range"):
        ty.convert("500ms", None, None)

    with pytest.raises(click.BadParameter, match="is not in the range"):
        ty.convert("5m1s", None, None)


def test_duration_min_greater_than_max_raises():
    with pytest.raises(ValueError):
        click.Duration(min=timedelta(hours=1), max=timedelta(minutes=1))


def test_duration_metadata():
    ty = click.Duration(max=timedelta(hours=1))
    assert ty.name == "duration"
    assert repr(ty) == "DURATION"
    info = ty.to_info_dict()
    assert info["param_type"] == "Duration"
    assert info["name"] == "duration"
    assert info["min"] is None
    assert info["max"] == timedelta(hours=1)


def test_duration_equal_bounds_allowed():
    ty = click.Duration(min=timedelta(minutes=1), max=timedelta(minutes=1))
    assert ty.convert("60", None, None) == timedelta(minutes=1)


@pytest.mark.parametrize(
    ("kwargs", "value", "expected"),
    [
        ({"min": timedelta(seconds=1)}, "0", "0:00:00 is not in the range x>=0:00:01."),
        ({"max": timedelta(minutes=5)}, "6m", "0:06:00 is not in the range x<=0:05:00."),
        (
            {"min": timedelta(seconds=1), "max": timedelta(minutes=5)},
            "1h",
            "1:00:00 is not in the range 0:00:01<=x<=0:05:00.",
        ),
    ],
)
def test_duration_range_message(kwargs, value, expected):
    with pytest.raises(click.BadParameter) as exc:
        click.Duration(**kwargs).convert(value, None, None)
    assert exc.value.message == expected
