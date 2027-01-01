# Software Factory Kit: documentation

![Software Factory Kit: a software team made of AI agents](../images/banner.svg)

**A software team made of AI agents. You say what you want. They plan it, build it, check each other's work and show you proof. You decide what ships.**

One shared plan and record, eight fixed steps for each task, one dashboard, and work that survives when a chat stops.

![You talk to the coordinator. It gives work to the other agents. All of them write to one shared record](../images/team.svg)

## What you gain

- You talk to one chat, the coordinator. It asks you, with a recommendation.
- The goal, the plan and the main branch need your word.
- No role verifies what it built.
- You see the state of the project on one page.
- A new chat can take over from one that stopped.

The kit does not promise a good product, less time or less cost.

## How it works, in short

```mermaid
flowchart TB
  O([You]) <--> C[Coordinator]
  C --> P[Product manager:<br/>plan and lists]
  P --> B[Builder:<br/>builds and reports]
  B --> R[Reviewer:<br/>PASS or NOT PASS]
  R -- NOT PASS --> B
  R -- PASS --> M[Merge]
  M --> D[Documents]
  D --> N[Next task]
  C & P & B & R & M & D -.-> S[(Shared record)]
  S -.-> H[Dashboard]
  H -.-> O
```

![The dashboard of an invented online shop](images/dashboard-top.png)

*The one page you read. The shop is invented.*

## Where to go

| You want to | Page |
|---|---|
| Know what is new about it | [Why it is different](Why-it-is-different.md) |
| Install and start | [Getting started](Getting-started.md) |
| Start with Codex | [Codex setup](../../codex/README.md) |
| Know what makes a chat an agent, in twelve parts | [What an agent is](../AGENT-DEFINITION.md) |
| Know what each agent can do | [The agents](Roles.md) |
| Follow a task | [Life of a task](Life-of-a-task.md) |
| Know what you have to decide | [Owner's decisions](Owner's-decisions.md) |
| Read the page of the project | [Dashboard](Dashboard.md) |
| Look up a command | [Commands](Commands.md) |
| Understand how agents talk | [Messages between agents](Messages-between-agents.md) |
| Know what is safe and what is not tested | [Safety and limits](Safety-and-limits.md) |
| Solve a problem | [Troubleshooting](Troubleshooting.md), [FAQ](FAQ.md) |
| Look up a word | [Glossary](Glossary.md) |
| Know what to say in your situation | [Usage](../USAGE.md) |
| Look inside | [Architecture](../ARCHITECTURE.md), [Build flow](../BUILD-FLOW.md), [Product description](../PRD.md) |
| Know who is behind it and how it is run | [About the project](../ABOUT.md), [Support](../../SUPPORT.md) |

**Not tested:** Windows, and versions 3.4 to 3.5.1 with a team of real Claude Code chats. Two teams ran 3.1. One real task ran with Codex. See [Safety and limits](Safety-and-limits.md), also for what ran on a Mac.

---

[README](../../README.md) · [Why it is different](Why-it-is-different.md) →
