import pytest

import click


def test_prompt_aborts_after_max_attempts(runner):
    @click.command()
    def cli():
        value = click.prompt("Age", type=int, max_attempts=2)
        click.echo(f"age={value}")

    result = runner.invoke(cli, input="x\ny\n20\n")
    assert result.exit_code == 1
    assert "age=" not in result.output
    assert result.output.count("is not a valid integer") == 2
    assert "Error: Too many invalid attempts." in result.output
    assert "Aborted!" in result.output


def test_prompt_succeeds_before_limit(runner):
    @click.command()
    def cli():
        value = click.prompt("Age", type=int, max_attempts=3)
        click.echo(f"age={value}")

    result = runner.invoke(cli, input="x\ny\n20\n")
    assert result.exit_code == 0, result.output
    assert "age=20" in result.output
    assert "Too many invalid attempts" not in result.output


def test_prompt_without_limit_keeps_asking(runner):
    @click.command()
    def cli():
        value = click.prompt("Age", type=int)
        click.echo(f"age={value}")

    result = runner.invoke(cli, input="a\nb\nc\nd\n7\n")
    assert result.exit_code == 0
    assert "age=7" in result.output


def test_empty_input_does_not_count(runner):
    @click.command()
    def cli():
        value = click.prompt("Name", max_attempts=1)
        click.echo(f"name={value}")

    result = runner.invoke(cli, input="\n\nbob\n")
    assert result.exit_code == 0, result.output
    assert "name=bob" in result.output


def test_confirmation_mismatch_counts_as_attempt(runner):
    @click.command()
    def cli():
        value = click.prompt("Password", confirmation_prompt=True, max_attempts=2)
        click.echo(f"pw={value}")

    result = runner.invoke(cli, input="a\nb\nc\nd\n")
    assert result.exit_code == 1
    assert result.output.count("The two entered values do not match.") == 2
    assert "Too many invalid attempts" in result.output


@pytest.mark.parametrize("value", [0, -3])
def test_invalid_max_attempts(value):
    with pytest.raises(ValueError):
        click.prompt("x", max_attempts=value)


def test_option_prompt_max_attempts(runner):
    @click.command()
    @click.option("--count", type=int, prompt=True, prompt_max_attempts=1)
    def cli(count):
        click.echo(f"count={count}")

    result = runner.invoke(cli, input="nope\n5\n")
    assert result.exit_code == 1
    assert "count=" not in result.output
    assert "Too many invalid attempts" in result.output


def test_option_prompt_max_attempts_default_unlimited(runner):
    @click.command()
    @click.option("--count", type=int, prompt=True)
    def cli(count):
        click.echo(f"count={count}")

    assert cli.params[0].prompt_max_attempts is None
    result = runner.invoke(cli, input="a\nb\n5\n")
    assert result.exit_code == 0
    assert "count=5" in result.output
