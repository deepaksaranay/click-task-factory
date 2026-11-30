import pytest

import click


def test_step_accepts_values_on_grid():
    ty = click.IntRange(0, 100, step=5)
    for value in ("0", "5", "50", "100"):
        assert ty.convert(value, None, None) == int(value)


def test_step_rejects_values_off_grid():
    ty = click.IntRange(0, 100, step=5)
    with pytest.raises(click.BadParameter) as exc:
        ty.convert("7", None, None)
    assert "7 is not a valid step of 5 from 0." in exc.value.message


def test_step_grid_starts_at_min():
    ty = click.IntRange(min=1, step=2)
    assert ty.convert("1", None, None) == 1
    assert ty.convert("7", None, None) == 7
    with pytest.raises(click.BadParameter, match="is not a valid step of 2 from 1"):
        ty.convert("4", None, None)


def test_step_grid_with_open_min():
    ty = click.IntRange(min=0, min_open=True, step=3)
    assert ty.convert("1", None, None) == 1
    assert ty.convert("4", None, None) == 4
    with pytest.raises(click.BadParameter, match="from 1"):
        ty.convert("3", None, None)


def test_step_without_min_uses_zero():
    ty = click.IntRange(max=100, step=10)
    assert ty.convert("-20", None, None) == -20
    with pytest.raises(click.BadParameter, match="from 0"):
        ty.convert("15", None, None)


def test_range_error_still_takes_priority():
    ty = click.IntRange(0, 10, step=5)
    with pytest.raises(click.BadParameter, match="is not in the range"):
        ty.convert("15", None, None)


def test_clamp_moves_onto_grid():
    ty = click.IntRange(0, 10, step=3, clamp=True)
    assert ty.convert("50", None, None) == 9
    assert ty.convert("-5", None, None) == 0
    with pytest.raises(click.BadParameter, match="is not a valid step"):
        ty.convert("4", None, None)


@pytest.mark.parametrize("step", [0, -1])
def test_invalid_step_raises(step):
    with pytest.raises(ValueError):
        click.IntRange(0, 10, step=step)


def test_describe_and_repr():
    ty = click.IntRange(0, 100, step=5)
    assert ty._describe_range() == "0<=x<=100, step 5"
    assert repr(ty) == "<IntRange 0<=x<=100, step 5>"


def test_info_dict_includes_step_only_when_set():
    assert click.IntRange(0, 10, step=2).to_info_dict()["step"] == 2
    assert "step" not in click.IntRange(0, 10).to_info_dict()


def test_step_in_help_and_cli(runner):
    @click.command()
    @click.option("--port", type=click.IntRange(8000, 8100, step=10), show_default=True)
    def cli(port):
        click.echo(port)

    result = runner.invoke(cli, ["--help"])
    assert "8000<=x<=8100, step 10" in result.output

    result = runner.invoke(cli, ["--port", "8030"])
    assert result.exit_code == 0
    assert result.output == "8030\n"

    result = runner.invoke(cli, ["--port", "8035"])
    assert result.exit_code == 2
    assert "8035 is not a valid step of 10 from 8000." in result.output


def test_step_of_one_accepts_every_integer():
    ty = click.IntRange(0, 5, step=1)
    assert [ty.convert(str(v), None, None) for v in range(6)] == list(range(6))
