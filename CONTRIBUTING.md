# Contributing

Software Factory Kit is developed in this repository. Every change comes as a pull request.

```mermaid
flowchart TB
  A[Issue, for a new<br/>feature or rule] --> B[Branch or fork] --> C[Change, test<br/>and documents] --> D[Run the tests] --> E[Pull request] --> F[Review] --> G([Merged])
  F -- change asked --> C
```

## Before you start

- For a small correction, open a pull request at once.
- For a new feature or a changed rule, open an issue first. Say what goes wrong today and for whom.
- For a security problem, do not open an issue. See [SECURITY.md](SECURITY.md).

## Make the change

1. Fork the repository, or make a branch if you have write access.
2. Keep to one subject for each pull request.
3. If you change a rule of the tool, add a test that fails without your change.
4. If you change a command, an option or a message, change the documents that name it too.
5. Run the tests of the kit on your computer. In the folder `software-factory-kit`:

   ```bash
   (cd team-state && ./selftest.sh && ./attack.sh && ./test_tools.sh && ./e2e.sh)
   dev/.claude/hooks/test-hooks.sh
   dev/.claude/hooks/check-skills.sh --kit
   ```

   If you changed the Codex adapter, also run its tests from the top folder: `python3 codex/test_adapter.py`, `python3 codex/test_cost.py` and `python3 codex/test_dispatch.py`.

6. In the pull request, say what you changed, why, what you ran and on which system. Say also what you did not test.

### Pictures

The drawings in `docs/images` are made by a script. Change a word or a number there, then run `python3 tools/doc-pictures.py`. Every picture needs an alternative text that says the same.

## What we look for

- Simple code: no file of the tool over 400 lines, one job for each function, no new dependency without a reason.
- Shell scripts that also run with bash 3.2, and Python that needs only its standard library.
- Text in short, plain sentences. No claim without a test or a source.
- Invented examples only. No names of companies, customers or people, no keys, no private paths.

## Reports that help most

Nothing was run on Windows, and no team of real Claude Code chats has run version 3.4 or 3.5. Two teams ran 3.1, and one of these projects was upgraded to 3.2.1. With Codex, one real task went through all eight steps of 3.4. What ran on a Mac is on [Safety and limits](docs/wiki/Safety-and-limits.md). A report from any of these is welcome: your system, the versions of git, bash and Python, the exact command and its full output. Remove private names and paths first.

## Licence

By contributing, you agree that your contribution is published under the [Apache License 2.0](LICENSE).
