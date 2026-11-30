import pytest

import click


def make_cli(**extra):
    @click.command(mutually_exclusive=[("as_json", "as_yaml", "as_csv")], **extra)
    @click.option("--json", "as_json", is_flag=True)
    @click.option("--yaml", "as_yaml", is_flag=True, envvar="OUT_YAML")
    @click.option("--csv", "as_csv", is_flag=True)
    @click.option("--verbose", is_flag=True)
    def cli(as_json, as_yaml, as_csv, verbose):
        click.echo(f"json={as_json} yaml={as_yaml} csv={as_csv} verbose={verbose}")

    return cli


def test_attribute_is_normalised():
    cli = make_cli()
    assert cli.mutually_exclusive == [("as_json", "as_yaml", "as_csv")]
    assert click.Command("x").mutually_exclusive == []


def test_single_option_allowed(runner):
    result = runner.invoke(make_cli(), ["--json", "--verbose"])
    assert result.exit_code == 0, result.output
    assert "json=True yaml=False csv=False verbose=True" in result.output


def test_none_given_allowed(runner):
    result = runner.invoke(make_cli(), [])
    assert result.exit_code == 0, result.output


def test_two_options_conflict(runner):
    result = runner.invoke(make_cli(), ["--json", "--yaml"])
    assert result.exit_code == 2
    assert "Options --json and --yaml are mutually exclusive." in result.output


def test_three_options_conflict_listed_in_group_order(runner):
    result = runner.invoke(make_cli(), ["--csv", "--yaml", "--json"])
    assert result.exit_code == 2
    assert "Options --json, --yaml and --csv are mutually exclusive." in result.output


def test_environment_variable_counts_as_explicit(runner):
    result = runner.invoke(make_cli(), ["--json"], env={"OUT_YAML": "1"})
    assert result.exit_code == 2
    assert "mutually exclusive" in result.output


def test_defaults_do_not_count(runner):
    @click.command(mutually_exclusive=[("a", "b")])
    @click.option("--a", default="x")
    @click.option("--b", default="y")
    def cli(a, b):
        click.echo(f"{a}{b}")

    result = runner.invoke(cli, ["--b", "z"])
    assert result.exit_code == 0, result.output
    assert result.output == "xz\n"


def test_argument_label(runner):
    @click.command(mutually_exclusive=[("src", "url")])
    @click.argument("src", required=False)
    @click.option("--url")
    def cli(src, url):
        pass

    result = runner.invoke(cli, ["file.txt", "--url", "http://x"])
    assert result.exit_code == 2
    assert "Options SRC and --url are mutually exclusive." in result.output


def test_unknown_parameter_name_raises():
    with pytest.raises(ValueError):

        @click.command(mutually_exclusive=[("a", "missing")])
        @click.option("--a")
        def cli(a):
            pass


def test_group_of_one_raises():
    with pytest.raises(ValueError):
        click.Command("x", params=[click.Option(["--a"])], mutually_exclusive=[("a",)])


def test_help_not_blocked(runner):
    result = runner.invoke(make_cli(), ["--json", "--yaml", "--help"])
    assert result.exit_code == 0
    assert "--json" in result.output


def test_works_on_groups(runner):
    @click.group(mutually_exclusive=[("quiet", "loud")])
    @click.option("--quiet", is_flag=True)
    @click.option("--loud", is_flag=True)
    def cli(quiet, loud):
        pass

    @cli.command()
    def sub():
        click.echo("sub")

    result = runner.invoke(cli, ["--quiet", "--loud", "sub"])
    assert result.exit_code == 2
    assert "Options --quiet and --loud are mutually exclusive." in result.output
    assert runner.invoke(cli, ["--quiet", "sub"]).output == "sub\n"


def test_resilient_parsing_skips_check():
    cli = make_cli()
    ctx = cli.make_context("cli", ["--json", "--yaml"], resilient_parsing=True)
    assert ctx.params["as_json"] is True
    assert ctx.params["as_yaml"] is True
