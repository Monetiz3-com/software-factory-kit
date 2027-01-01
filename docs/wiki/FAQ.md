# FAQ

**Do I have to be an engineer?**
No, to lead the team: you use one chat and one page. Yes, or with help, to install it and to protect the branches.

**Do I need a code host such as GitHub?**
No. A folder on your computer can be the server. Then there is no approval by a second account, and the verdict of the reviewer is the proof.

**Do I need two accounts?**
With a code host, yes. One writes, one approves. You can plan before the second one exists; building waits for it. The tool refuses the approval of the author's own account.

**How many chats do I start?**
Five: coordinator, product manager, one builder, one reviewer, release and docs. See [The agents](Roles.md).

**Does the team work at night?**
Only if you turn that on. Chats do not wake by themselves. See [Getting started](Getting-started.md), step 6. How it behaves with real chats was not measured.

**What does it cost?**
The kit is free. The chats use your Claude or Codex plan or account. Several chats use more tokens than one. `team.py usage` shows the tokens of each agent. Tell the coordinator the prices of your models, and it shows the cost too: a sum of tokens and your prices, not a bill. The team can also write down forecasts and other costs. The dashboard shows them; the kit does not check them.

**A chat stopped or got very long. What now?**
Open a new chat in the same folder and type:

```text
You are builder-1. Read CLAUDE.md, run team.py takeover builder-1 and continue.
```

**Can an agent change my main branch?**
A hook refuses the direct push, and the record of a merge into main needs your word unless you agreed to it for every finished task. The real lock is the branch protection of your code host. Turn it on. Without a code host you move the main branch yourself; the tool prints the commands.

**Can I still write code myself?**
Yes, on a branch of your own. A change without a card passes no step and is not on the dashboard. Better ask the coordinator for a card.

**Will it overwrite my `CLAUDE.md`?**
No. The kit puts its rules beside it, and you copy them in. Your settings file keeps its lines.

**Can I change the rules?**
Yes. Put your own under "Project additions" in `CLAUDE.md` or in `.claude/skills/<role>/PROJECT.md`. Settings are changed with `team.py setting`.

**Why did a small task need so many steps?**
Each step leaves proof. For a small task the coordinator can choose the depth `light`, which asks for less.

**Does it work on a Mac?**
It was installed and tested on one Mac, and no fault of the tool was found. In a very large project it is slower there. See "Tested" and "Known limits" on [Safety and limits](Safety-and-limits.md).

**Does it work with other agent programs?**
With Claude Code and, since version 3.5, with Codex. Both use the same tasks, checks and approvals. See the [Codex setup](../../codex/README.md). Other programs are not supported.

**Can Claude Code and Codex work in one team?**
The installer can set up both (`--runtime both`). Each role folder then belongs to one of them. A team with both at work was not tested.

**How do I remove it?**
See [Remove the kit](../USAGE.md#remove-the-kit).

---

← [Troubleshooting](Troubleshooting.md) · [Documentation](Home.md) · [Safety and limits](Safety-and-limits.md) →
