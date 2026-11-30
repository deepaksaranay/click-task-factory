# Add command aliases to Click groups

Let users invoke a subcommand by alternative names, for example `rm` or `del` for `remove`.

## API

- `click.Command.__init__` accepts a new keyword argument `aliases` (a sequence of strings, default `None`). It is stored on the instance as `cmd.aliases`, always as a **list** (`[]` when not given). Because the decorators forward extra keyword arguments, `@click.command(aliases=[...])` and `@group.command(aliases=[...])` must both work.

## Group behaviour

- `Group.get_command(ctx, name)` returns the registered command when `name` is its registered name **or** one of its aliases. It returns `None` for unknown names.
- `Group.list_commands(ctx)` keeps returning only the registered (primary) names.
- When a command is invoked through an alias:
  - `ctx.invoked_subcommand` on the parent is the **primary registered name**, not the alias.
  - the subcommand's `ctx.info_name` is the primary registered name.
- Unknown names still produce the normal `No such command '<name>'.` usage error.

## Conflicts

`Group.add_command` must raise `ValueError` when registering a command whose:
- alias equals the registered name of a different command,
- alias equals an alias of a different command, or
- name equals an alias of a different command.

Re-registering a command under the same name (replacing it) is still allowed.

## Help output

In the `Commands:` section of a group's help, list a command that has aliases as `name (alias1, alias2)`, keeping the declared order. For example: `remove (rm, del)  Remove an item.` Commands without aliases are shown exactly as before.

Existing behaviour must not change, and the existing test suite must keep passing.
