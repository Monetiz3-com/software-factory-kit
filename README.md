# Software Factory Kit

In a local Codex or Claude Code session, open the project folder, attach your brief and give the coordinator the repository URL. Ask it to read back the goal, exclusions and open questions before you agree to the plan. For a new installation, follow the [Codex setup guide](codex/README.md) or the [Claude Code quick start](#quick-start).

**A software team made of AI agents. You say what you want. They plan it, build it, check each other's work and show you proof. You decide what ships.**

Most people use an AI coding assistant as one very fast pair of hands in one chat. Software Factory Kit turns Codex or Claude Code sessions into a team: a coordinator, a product manager, builders, a reviewer, and agents for documents, quality and operations. Each chat is one agent with one job, its own workspace and its own limits. They share one plan, hand work to each other and keep a written record. You talk to one of them, and you see everything on one page.

![The dashboard of an invented project, a small shop: how many tasks are done, the owner summary, the progress over time and four numbers](docs/images/dashboard-top.png)

*The dashboard of an invented project. The kit builds it from the team's own records.*

## Why it is different

| The usual way | With the kit |
|---|---|
| **One chat does everything.** It plans, builds and says "done". | **A team with separate duties.** The agent that builds is never the one that approves. |
| **"Done" is a sentence in a chat.** | **"Done" is proof.** Each step needs a record that a tool checks: a commit, a test run, a verdict. |
| **Tests pass, and nobody knows if they test anything.** | **The tests are tested.** The kit breaks the code on purpose, in a copy, and records whether a test noticed. |
| **When the chat ends, its knowledge is gone.** | **The team remembers.** Plans, decisions and lessons are kept outside the chats. A new chat takes over a role with one command. |
| **You are the messenger** between chats, reviews and tools. | **The work moves by itself.** A finished report goes to the reviewer, a defect goes back to the builder, the next ready task starts. |
| **Rules are wishes in a prompt.** | **Rules are built in.** A tool refuses a skipped step, and a guard stops forbidden commands before they run. |
| **You read everything, or you trust blindly.** | **You see one page** and answer the questions that are really yours, each with a recommendation. |

The idea behind it is simple: **do not trust an agent's word, and you do not have to. Ask for proof, and let the next agent and a tool check it.** Read the whole story on [Why it is different](docs/wiki/Why-it-is-different.md).

## Meet the agents

Each role runs in its own Codex or Claude Code session. It reads your code, writes and changes files, runs commands and tests, looks for the cause of a fault, and uses git. The kit gives that ability a job, a border and colleagues.

| Agent | What it can do for you | What it may never do |
|---|---|---|
| **Coordinator** | Turns your goal into a running project, gives out work, solves hold-ups, reports to you in plain words | Build or approve work |
| **Product manager** | Breaks a goal into tasks and writes how each can be tested, before anybody builds | Write the code |
| **Builders** | Design, write and test the software, try to break their own work, repair defects. Several work side by side on parts that do not collide | Approve or merge their own work |
| **Reviewer** | Runs the work in a clean copy, attacks it, plants faults, and says PASS or NOT PASS | Repair what it reviews |
| **Merger** | Joins finished work, checks it as a whole, and only then moves it on | Write code or approve |
| **Quality** | Tries the whole product the way a user would | Repair the code |
| **Release and docs** | Keeps readme, guide and change list true to what was built | Change what the software does |
| **Infrastructure** | Looks after what the software runs on | Spend your money without your recorded yes |
| **Investigator** | Makes a reported fault fail with a test and finds its cause. Answers questions about the code, with the files each answer stands on | Repair the code |

Start with five; add the others when there is work for them. More on [The agents](docs/wiki/Roles.md). What makes a chat an agent, in twelve parts: **[What an agent is](docs/AGENT-DEFINITION.md)**.

## A truly agentic way to build

- **They act; they do not only answer.** An agent takes a task, does it with real tools, sees the result and corrects itself.
- **They work together.** Chats exchange short, typed messages: a question, a hand-over, a verdict. Each one is saved, so nothing depends on who was awake.
- **They check each other.** Plan, build, review, merge and documents are done by different agents.
- **They keep going.** The next step is always known. A chat that stops is noticed, and another one continues from the records.
- **They learn as a team.** A mistake becomes a lesson, and where possible a check that runs every time.
- **They know where to stop.** The goal, the plan, money and your main branch are yours.

## What stays with you

You agree the goal and the plan. You answer the few questions that only you can answer. By default nothing reaches your main branch without your word. Say "stop" and the team stops. Every decision, verdict and merge has a name, a time and a reason, so you can always ask why.

## Quick start

You need `git`, `bash`, `python3`, Claude Code or Codex, and a git repository with a first commit and a server (`origin`). The server can be a code host or a folder on your computer.

Download the file `software-factory-kit-3.5.sh` from this repository and put it **beside** your project folder. Then, inside your project folder:

```bash
KIT=../software-factory-kit-3.5.sh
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

These steps are for Claude Code. For Codex, follow the [setup guide](codex/README.md) from here. Open the folder `../team/coordinator/code` in Claude Code, accept the trust question, and type:

```text
You are coordinator. Read CLAUDE.md and begin.
```

The coordinator reads your project, asks what is missing, says the goal back to you and waits for your yes. Then make the folders of the other roles in the same way: `product-manager`, `builder-1`, `reviewer-1`, `release-docs`. [Getting started](docs/wiki/Getting-started.md) has every step, also for a project without a server.

## Using it is a conversation

After the start you talk to the coordinator as you would to a project lead:

| You say | What happens |
|---|---|
| "I want customers to be able to order gift wrapping." | It becomes a task with a clear test for "finished", and joins the plan |
| "Where are we?" | You get the state in a few lines, and the dashboard has the rest |
| "This one is urgent." | It goes to the front |
| "What do you need from me?" | You get the open questions, each with a recommendation |
| "Stop for today." / "Go on." | The team rests, and continues where it was |

All situations with their commands: [Usage](docs/USAGE.md).

## With Codex or Claude Code

Start a local coding session in your project, attach its brief and ask the assistant to rehearse the installation of the kit. For Codex, the [setup guide](codex/README.md) covers the rest. What was checked for this version, and what was not: [Safety and limits](docs/wiki/Safety-and-limits.md).

## New in 3.5

- **One clear definition of an agent.** Every agent has the same twelve parts: who it is, what it may do, what it remembers, who checks it, how sure it is and how it learns. The tool checks them. [Read the definition](docs/AGENT-DEFINITION.md).
- **Will it be done in time?** Name what must work and by when. `team.py deadline` shows what holds the project back most, how probable the time is, and the smallest change that meets it. It learns from the tasks your own team has finished.
- **Work side by side.** A task can start as soon as the interface it needs is agreed. A task that takes too long gives a part to a free agent. Finished work is joined, tested and documented while it is reviewed.
- **More proof where more can go wrong.** Money, sign-in, private data and deletion are tested with a planted fault for every point.
- **You decide only what needs you.** What you decided once is not asked again. Small things go by a default on a named day, unless you object. Several questions come as one proposal. Money, permissions and the live version always wait for you.
- **See what is built and proven.** The dashboard has one row for each requirement: works, partly proven, failing or not begun.
- **One agent that finds out why.** The new investigator makes a fault fail with a test and finds its cause before anybody repairs it. It also answers questions about the code, with the files each answer stands on.
- **No running in circles.** An agent that is started three times without a result is stopped, and somebody looks at the cause.
- **Your yes is your own.** For money, permissions and the live version, the team needs words that you typed yourself.

Version 3.4 was never published by itself. This came with it:

- **Codex and Claude Code.** Both use the same tasks, checks and approvals. [Codex setup](codex/README.md).
- **Refused work stays out.** A task built on another one is merged only when the one below has passed. Its builder is told at once when the one below is sent back.
- **Clear starting points.** A builder sees which version of the code to build on. You choose whether the next task starts when the one before it is reported, has passed, or is done.
- **Less waiting.** The team prepares the acceptance lists of the next two tasks in a row early, two tasks may share a file in a fixed order, saves keep their place in the queue, and an agent that stopped while new work waits is woken after 15 minutes instead of 60.
- **Planning before the second person joins.** The plan can be made while you still look for a reviewer. Building waits until there is one.
- **One list from the first idea to the first merge.** `team.py ready` shows what is still missing and which agent takes care of it: contradictions in the requirements, two ways to build it with their cost, the kind of data, the programs on each computer, the reach of each sign-in, and whether the reviewer can approve. In a new project the plan, the first task and a merge wait for it. You can add rows of your own.
- **You see what each agent used.** `team.py usage` counts the tokens and names the model that really answered. With your prices it shows the cost.
- **More on the dashboard.** The phase, forecasts, costs and risks the team recorded, your decisions in one list, and a notice when the plan changed after you agreed to it.

## New in 3.3

- **Quick in large projects.** The more tasks a team had finished, the longer the coordinator waited for its overview and every save. That is over: in a test project with 2,100 cards the overview went from more than 100 seconds to 2.
- **Less confirming.** Finished tasks can be joined and checked together, and nobody has to confirm the joined version. The tool compares it with what was reported, and says so when anything else is in it.
- **Nothing slips in.** A task that was checked together with others reaches the code only when each of them is approved.
- **A team can always start.** No rule waits for a proof that only an earlier success could give: a new CI machine and a project whose tests are red from its first day both have a way to begin.

## New in 3.2

- **Heavy tests can run on a CI machine.** One question at setup: on your computer, in the cloud, or in the cloud with your computer as the fallback. A monthly limit for the cost, and every run is tied to one exact version of the code.
- **See whether the team is fast.** One line on the dashboard shows the tasks done, the time of each step and where work waits.
- **Less waiting.** Short tests no longer queue behind long ones, and saving is quicker when many agents work at once.
- **A wrong approval can be taken back** before the merge, and small findings go to the task they belong to.

## Under the hood

The kit is a set of text files, small hook scripts and one command-line tool, `team.py`. It needs no server and no database. The records live on a branch of your own repository, apart from your code.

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
| Hooks | Refuse forbidden commands; hold a turn that leaves work open | Claude Code or Codex runs them in each role's folder |
| Dashboard | Shows the records on one page | Built by the tool, never edited |
| Installer | Installs and upgrades | You start it |

Every part in detail: [Architecture](docs/ARCHITECTURE.md).

## The life of a task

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

## What it does not promise

- **Windows:** nothing was run there. What ran on a Mac is on [Safety and limits](docs/wiki/Safety-and-limits.md).
- **No real project has done its daily work with 3.2 or later.** Two ran version 3.1, and one of them was upgraded to 3.2.1. The later versions repair what was reported. The repairs were tested by scripts, with real git and with stand-ins for the agents and for the CI machine. With 3.4, one real task went through all eight steps with Codex; no team of Claude Code chats has run it. What the projects showed is on [Safety and limits](docs/wiki/Safety-and-limits.md).
- The kit gives your agents a way of working. It does not promise a good product, less time or less cost. Several chats use more tokens than one.
- That a team gets more done, or gets done sooner, was not measured.
- The kit protects against skipped steps and mistakes. It does not stop a person or program that writes to the shared branch directly and goes around the hooks.
- The tool checks records. It cannot see whether a chat really did what it wrote, or whether words recorded as yours are yours.
- An approval is a record of two names, unless it is read from GitHub with `--verify`. Reading it there was not tested against the real host. Protect your branches on the code host.
- A hook cannot see every way to spend money, for example a script or a web page.

The full list: [Safety and limits](docs/wiki/Safety-and-limits.md).

## Documentation

| Read | To |
|---|---|
| [Why it is different](docs/wiki/Why-it-is-different.md) | Understand the ideas in five minutes |
| [Getting started](docs/wiki/Getting-started.md) | Install and start the team |
| [Codex setup](codex/README.md) | Start the team with Codex |
| [Usage](docs/USAGE.md) | Know what to say, and find a command |
| [The agents](docs/wiki/Roles.md) | See what each agent can do |
| [Product description](docs/PRD.md) | See every feature and how you can tell that it works |
| [Architecture](docs/ARCHITECTURE.md), [Build flow](docs/BUILD-FLOW.md) | Understand how it works inside |
| [Commands](docs/wiki/Commands.md) | Look up a command |
| [Troubleshooting](docs/wiki/Troubleshooting.md), [FAQ](docs/wiki/FAQ.md), [Glossary](docs/wiki/Glossary.md) | Get help |

## Contributing

Changes are made here, by pull request: [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem: [SECURITY.md](SECURITY.md).

## Licence

Software Factory Kit is published under the [Apache License 2.0](LICENSE).

This is an independent project. It is not made, supported or endorsed by Anthropic or OpenAI. Claude and Claude Code are names of Anthropic. Codex is a name of OpenAI.
