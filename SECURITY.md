# Security

## Report a problem

Please do not open a public issue. Use GitHub's private vulnerability reporting: open the **Security** tab of this repository and choose **Report a vulnerability**.

Tell us the version, your system, the steps to see the problem, and what an attacker could do with it. Do not send real keys, passwords or private data.

## What counts

- A way to run a command that the guard hook is meant to refuse, with a plain shell command.
- A way to move a task without its proof, using only the kit's own tools.
- A way to read a folder named in the setting `private`, with the read or search tools of Claude Code or a plain shell command. With Codex, private folders also need the permission profile from the [setup guide](codex/README.md).
- A key or password that the tool writes into a record although it has a known form.
- A script of the kit that changes or removes files it should not touch.

## Known limits

![Five walls around your main branch: the guard, the tool, another agent, your code host, and you](docs/images/walls.svg)

These are described, not hidden. See [Safety and limits](docs/wiki/Safety-and-limits.md).

- Someone with write access to the shared branch can rewrite records and go around the hooks.
- The hooks read plain commands. They do not see what a script, another tool or a web page does.
- The kit is a way of working, not a sandbox. Keep secrets and private files away from the computer or account the agents use.

## Versions

Only the newest version gets corrections.
