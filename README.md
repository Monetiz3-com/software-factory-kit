# Software Factory Kit

**Turn several Claude Code chats into one software team: agents that plan, build, review and test your product together, while you keep the final say.**

Every chat has one role: coordinator, product manager, builder, reviewer and more. They work from one shared plan and one shared record, and each task passes eight fixed steps. You talk to one chat, the coordinator, and you see the state of the project on one page. When a chat stops, a new one reads the records and continues.

![The dashboard of an invented project, a small shop: how many tasks are done, the progress over time, four numbers and what waits for the owner](docs/images/dashboard-top.png)

*The dashboard of an invented project. The tool builds it from the team's records.*

## Quick start

You need `git`, `bash`, `python3`, Claude Code, and a git repository with a first commit and a server (`origin`). The server can be a code host or a folder on your computer.

Download the file `software-factory-kit-3.1.1.sh` from this repository and put it **beside** your project folder. Then, inside your project folder:

```bash
KIT=../software-factory-kit-3.1.1.sh
bash "$KIT" . dev
```

The kit first checks that your computer can run it, in about a minute. Then it asks for the goal and a few names. Press Enter to leave an answer open. It pushes nothing and does not touch your main branch. Its last lines say what to do next. Save and upload the two branches:

```bash
git add -A && git commit -m "Software Factory Kit"
git push -u --atomic origin dev team-state
```

Make the folder of the first chat:

```bash
bash "$KIT" --role coordinator
```

Open the folder `../team/coordinator/code` in Claude Code, accept the trust question, and type:

```text
You are coordinator. Read CLAUDE.md and begin.
```

The coordinator reads your project, asks what is missing, says the goal back to you and waits for your yes. Then make the folders of the other roles in the same way: `product-manager`, `builder-1`, `reviewer-1`, `release-docs`. [Getting started](docs/wiki/Getting-started.md) has every step, also for a project without a server.

## What you gain

| For your business | How the kit does it |
|---|---|
| **You decide, the team works.** | The goal and the plan need your recorded yes before any task starts. By default, work goes to the main branch only with your word. |
| **No agent approves its own work.** | A task needs a PASS from a reviewer role before its merge is recorded. The tool refuses a check by the role that built the task. |
| **One place to look.** | A dashboard shows progress, open questions and what waits for you. |
| **One place to talk.** | Agents bring questions to the coordinator. The coordinator asks you, with a recommendation. |
| **Work does not depend on one chat.** | Plans, reports, decisions and lessons are saved outside the chats. A new chat takes over a role from them. |
| **You can see why.** | Decisions, verdicts and merges are records with a name, a time, and a reason or a commit. |
| **Documents are part of the work.** | A task is not Done until each required document is recorded as updated or as needing no change, and checked by a role that did not write it. |
| **You can stop at any time.** | Say stop to the coordinator. No task starts and the tool moves no card until you say go on. |

The kit gives your agents a way of working. It does not promise a good product, less time or less cost. Several chats use more tokens than one.

## What it does

- **Intake and plan.** Your goal, your description and an existing task list become requirements, components and tasks. The tool shows gaps, circles and tasks that only a person can do.
- **A fixed path for each task.** From Created to Select next work. A task cannot skip a step. The only way around is your recorded word, and the dashboard shows it.
- **Routine moves by itself.** The tool sends a report to the reviewer, opens the merge after a PASS and starts the next ready task of each builder.
- **Independent review.** The reviewer works in a clean copy, checks each acceptance point on one commit and gives PASS or NOT PASS. There is no "pass with comments".
- **Tests that are tried.** For a task of normal depth, where you named your test command, the tool breaks the code on purpose and records that a test noticed it.
- **Checked before it is joined.** Passed work can be joined and checked first. The development branch then moves to exactly what was checked.
- **Test of the whole product.** An optional quality role tests across tasks and records what ran and what did not.
- **Second account.** With a code host, a task closes only after an approval by a second account is recorded.
- **Guard rails.** Hooks refuse a push to the main branch, a forced push, and plain commands that rent or stop servers or spend money.
- **One queue for heavy work.** Test runs of all chats on one computer wait their turn.
- **Memory.** Search, task history, lessons, and one command that gives a new chat all it needs.
- **Upgrade in place.** The same command upgrades an older version and keeps the records.

## How it is built

The kit is a set of text files, hooks and one command-line tool, `team.py`. It needs no server and no database of its own. The records live on a branch of your repository, `team-state`, apart from your code.

```mermaid
flowchart TB
  O([You, the owner]) <--> C
  subgraph chats [Chats, one role each]
    C[Coordinator]
    PM[Product manager]
    B[Builders]
    R[Reviewer]
    X[Merger, documents, quality, infrastructure]
  end
  chats --> H{{Hooks: guard commands,<br/>show the brief, hold an unfinished turn}}
  H --> T[team.py: checks every record<br/>against the rules]
  T --> S[(Shared record:<br/>branch team-state)]
  S --> D[Dashboard]
  S --> Q[Scheduler:<br/>makes the routine moves]
  Q --> T
  D --> O
```

| Part | What it does | Who owns it |
|---|---|---|
| Roles and skills | Say what each chat does and never does | One skill file for each kind of role |
| Shared record | Holds cards, messages, verdicts, decisions, lessons | Each record names the role that wrote it |
| Life of a task | One table of allowed moves, and the proof each needs | The tool; no role can change a move |
| Scheduler | Makes the routine moves and starts ready tasks | The tool; the coordinator keeps the exceptions |
| Hooks | Refuse forbidden commands; hold a turn that leaves work open | Claude Code runs them in each role's folder |
| Dashboard | Shows the records on one page | Built by the tool, never edited |
| Installer | Installs and upgrades | You start it |

Every part in detail: [Architecture](docs/ARCHITECTURE.md).

## How work flows

```mermaid
flowchart TB
  A[Created<br/>card complete] --> B[1 Assign] --> C[2 Confirm pickup<br/>builder starts]
  C --> D[3 Report<br/>builder: commit and proof]
  D --> E[4 Settle<br/>open questions decided]
  E --> F[5 Independently verify<br/>reviewer: PASS or NOT PASS]
  F -- PASS --> G[6 Close<br/>merge recorded]
  F -- NOT PASS --> D
  G -- check of the merge fails --> D
  G -- new commit after the PASS --> F
  G --> H[7 Refresh dashboard<br/>documents recorded and checked]
  H --> I[8 Select next work<br/>task is Done]
  I -. your approval .-> M([Main branch])
```

One task of the invented shop, "Place an order":

1. The product manager writes the acceptance point: a visitor sends an order and sees its number. Another role checks the list, and the reviewer reads it.
2. The task it needs, "Show the goods", is Done. So the tool gives the card to `builder-1`.
3. The builder builds, tries to break its own work, and reports the commit.
4. The report has no open question. It goes straight to the reviewer.
5. The reviewer finds that the order number is missing: NOT PASS, with one numbered defect. The builder fixes it and names the commit. The second review ends in PASS.
6. The merger merges that commit into `dev` and records it. The tool closes the card.
7. The document owners record their documents. The reviewer checks them. The task is Done.
8. The tool starts the two tasks that waited for it. The work goes to `main` when you approve.

What proves each step, and what happens when a chat stops, a check fails or you are needed: [Build flow](docs/BUILD-FLOW.md).

## Limits

- **Windows:** nothing was run there. What ran on a Mac is on [Safety and limits](docs/wiki/Safety-and-limits.md).
- **Two real projects ran version 3.1, none has run 3.1.1 yet.** Version 3.1.1 repairs what they reported: tasks and questions of an older version that stood as open, chats that were not woken, and slow commands in a project of about 2,000 tasks. The repairs were tested by scripts, with real git and with stand-ins for the agents. What the projects showed is on [Safety and limits](docs/wiki/Safety-and-limits.md).
- That a team gets more done, or gets done sooner, was not measured.
- The kit protects against skipped steps and mistakes. It does not stop a person or program that writes to the shared branch directly and goes around the hooks.
- The tool checks records. It cannot see whether a chat really did what it wrote, or whether words recorded as yours are yours.
- An approval is a record of two names, unless it is read from GitHub with `--verify`. Reading it there was not tested against the real host. Protect your branches on the code host.
- A hook cannot see every way to spend money, for example a script or a web page.

The full list: [Safety and limits](docs/wiki/Safety-and-limits.md).

## Documentation

| Read | To |
|---|---|
| [Getting started](docs/wiki/Getting-started.md) | Install and start the team |
| [Usage](docs/USAGE.md) | Find the command for your situation |
| [Product description](docs/PRD.md) | See every feature and how you can tell that it works |
| [Architecture](docs/ARCHITECTURE.md), [Build flow](docs/BUILD-FLOW.md) | Understand how it works inside |
| [Commands](docs/wiki/Commands.md) | Look up a command |
| [Troubleshooting](docs/wiki/Troubleshooting.md), [FAQ](docs/wiki/FAQ.md), [Glossary](docs/wiki/Glossary.md) | Get help |

## Contributing

Changes are made here, by pull request: [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem: [SECURITY.md](SECURITY.md).

## Licence

Software Factory Kit is published under the [Apache License 2.0](LICENSE).

This is an independent project. It is not made, supported or endorsed by Anthropic. Claude and Claude Code are names of Anthropic.
