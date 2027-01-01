# The agents

An agent here is a Claude Code or Codex chat with a job. It reads and changes code, runs programs and tests, searches for causes, uses git and corrects itself. The kit adds what one chat does not have: a place in a team, a border, and a colleague who checks the result.

| Every agent has | So that |
|---|---|
| One role, stored in its folder | It cannot act in the name of another |
| Its own copy of the code | Several work at the same time without disturbing each other |
| A short brief at each start: its task, its messages, the next step | It never begins from nothing |
| A list of what it must prove | "Done" means the same for all |
| A guard before each command | Forbidden commands do not run |
| An heir | A new chat continues when this one stops |

![You talk to the coordinator. It gives work to the other agents. All of them write to one shared record](../images/team.svg)

## Who does what

Each chat has one role, and each role has one folder. The tool refuses a record that is written in the name of another role.

| Role | Name of the chat | Does | Never does | Suggested model |
|---|---|---|---|---|
| Coordinator | `coordinator` | Agrees goal and plan with you, assigns, decides the next step, reports to you | Build, review | `opus` |
| Product manager | `product-manager` | Requirements, components, tasks, acceptance lists; settles questions | Write product code, merge | `sonnet` |
| Builder | `builder-1`, `builder-2` | Builds one main task at a time, with tests and documentation of the code | Review or merge its own work | `sonnet` |
| Reviewer | `reviewer-1` | Runs the work in a clean copy, tries to break it, gives PASS or NOT PASS; may add a missing test | Repair the work | `opus` |
| Release and docs | `release-docs` | Keeps readme, guide, changelog and task list true | Change what the code does, merge | `haiku` |
| Merger, optional | `merger` | Merges verified and approved work and records it | Write code, approve | `sonnet` |
| Quality, optional | `qa` | Tests the whole product across tasks | Fix code, approve a merge | `sonnet` |
| Infrastructure, optional | `infra` | Owns what the software runs on | Create or delete a paid resource without your recorded yes | `sonnet` |
| Investigator, optional | `investigator` | Finds the cause of a fault with a test that fails, answers questions about the code with sources | Repair code, build, review | `opus` |

The model names are short names of Claude Code. With Codex, name a model of your account when you make the role folder (`--model`). The coordinator records the model of each role, and the dashboard shows it.

## You, the owner

You are not a chat, but you have a part. You talk to the coordinator only. You agree the goal and the plan, answer questions, give access to outside services and approve what goes to the main branch. See [Owner's decisions](Owner's-decisions.md).

## How they work together

1. **They write, they do not chat.** A message has a type: a question, an answer, a hand-over, a decision, a blocker. The receiver knows what is asked of it, and the sender sees when it was read.
2. **Work goes from hand to hand.** The tool sends a report to the reviewer, a defect to the builder and passed work to the merge.
3. **They wake each other.** Each save names the chat that has something to do now.
4. **Disagreement is wanted.** The reviewer says NOT PASS with numbered defects. After repeated failures the tool asks for a new approach, not for another patch.
5. **What they cannot settle goes to the coordinator,** and only what is yours goes to you.

## How powerful, and how far

You choose the model of each role: a stronger one where judgement counts, a lighter one for routine work. You choose how much goes by itself: the scheduler can make the routine moves, a runner can start turns while you are away, up to a number of turns or, with Claude Code, a sum of money. And you choose what is always yours. An agent that meets such a border stops and asks.

## Which team to start with

Start with the five roles that are not optional. Add:

- `builder-2`, when `python3 ../state/team.py plan --chain` shows more free tasks than builders;
- `merger`, when merging takes the coordinator's time;
- `qa`, when there is something a user can use from start to end;
- `infra`, when the software runs on servers or cloud services;
- `investigator`, when faults come in from users, or when several agents keep reading the same code to answer the same questions.

A larger team costs more. When every task waits for the one before it, one builder and one reviewer are enough.

## Helpers

A chat may start a helper for one small piece of work. The helper is no role: it writes no record, and the role that started it answers for the work. The tool prints the text for its instructions. Whether the hooks also act on a helper was not tested.

## Own rules

Rules that only your project has go in `CLAUDE.md` under "Project additions". Rules for one role go in `.claude/skills/<role>/PROJECT.md`. An upgrade keeps both.

---

← [Dashboard](Dashboard.md) · [Documentation](Home.md) · [Life of a task](Life-of-a-task.md) →
