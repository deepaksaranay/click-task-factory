import pytest

import click


def make_cli():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"])
    @click.argument("name")
    def remove(name):
        """Remove an item."""
        click.echo(f"removed {name}")

    @cli.command()
    def status():
        """Show status."""
        click.echo("ok")

    return cli


def test_command_stores_aliases():
    cmd = click.Command("remove", aliases=("rm", "del"))
    assert cmd.aliases == ["rm", "del"]
    assert click.Command("plain").aliases == []


def test_invoke_by_primary_name_and_aliases(runner):
    cli = make_cli()
    for name in ("remove", "rm", "del"):
        result = runner.invoke(cli, [name, "x"])
        assert result.exit_code == 0, result.output
        assert result.output == "removed x\n"


def test_get_command_resolves_alias():
    cli = make_cli()
    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "rm") is cli.commands["remove"]
        assert cli.get_command(ctx, "nope") is None


def test_list_commands_only_primary_names():
    cli = make_cli()
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["remove", "status"]


def test_invoked_subcommand_is_primary_name(runner):
    seen = {}

    @click.group()
    @click.pass_context
    def cli(ctx):
        seen["invoked"] = ctx.invoked_subcommand

    @cli.command(aliases=["ls"])
    @click.pass_context
    def list_items(ctx):
        seen["info_name"] = ctx.info_name

    result = runner.invoke(cli, ["ls"])
    assert result.exit_code == 0, result.output
    assert seen == {"invoked": "list-items", "info_name": "list-items"}


def test_help_shows_aliases(runner):
    result = runner.invoke(make_cli(), ["--help"])
    assert result.exit_code == 0
    assert "remove (rm, del)" in result.output
    assert "Remove an item." in result.output
    lines = [line.strip() for line in result.output.splitlines()]
    assert any(line.startswith("status") and "(" not in line for line in lines)


def test_alias_conflicts_with_existing_command_name():
    cli = make_cli()
    with pytest.raises(ValueError):
        cli.add_command(click.Command("other", aliases=["status"]))


def test_alias_conflicts_with_existing_alias():
    cli = make_cli()
    with pytest.raises(ValueError):
        cli.add_command(click.Command("erase", aliases=["rm"]))


def test_name_conflicts_with_existing_alias():
    cli = make_cli()
    with pytest.raises(ValueError):
        cli.add_command(click.Command("rm"))


def test_reregistering_same_name_is_allowed():
    cli = make_cli()
    replacement = click.Command("remove", aliases=["rm"])
    cli.add_command(replacement)
    assert cli.commands["remove"] is replacement


def test_unknown_command_still_errors(runner):
    result = runner.invoke(make_cli(), ["r"])
    assert result.exit_code == 2
    assert "No such command 'r'" in result.output
