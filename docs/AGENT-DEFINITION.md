# What an agent is

This page is the one definition of an agent in Software Factory Kit. It is the same for every role and every project. The tool holds the same table (`team.py definition`), and a test compares the two.

**In one sentence.** An agent is a role that works in a loop towards a goal, keeps what it knows outside the model, checks itself, is checked by another, and gets better from measured results.

**The rule behind it.** The model thinks. Code remembers and decides. A person approves.

![The model thinks. Code remembers and decides. A person approves](images/rule.svg)

## The two halves

| | The tool (`team.py`) | An agent (a chat) |
|---|---|---|
| Made of | Ordinary code | A Claude Code or Codex chat |
| Remembers | Everything, in records on a branch of your repository | Nothing that has to last |
| May | Give out work, move a task, refuse a step without proof | Read, reason, use its tools, write a result |
| May never | Invent a cause or a plan | Approve its own work, spend money, raise a limit, change its own rights |

The coordinator is an agent too. It talks to you and decides what comes next. It cannot move a task without the proof that the tool asks for.

## The nine agents

| Agent | Does | Never | Checked by |
|---|---|---|---|
| Coordinator | Assigns tasks, answers questions, talks to you | Builds, reviews or accepts work | The tool at every move, and you |
| Product manager | Writes the requirements, the plan and what "done" means | Writes product code, merges | Another role reads every list |
| Builder, one or more | Builds one task at a time, tests it, reports | Reviews or merges its own work | The reviewer |
| Reviewer, one or more | Runs the work, plants faults, says PASS or NOT PASS | Repairs product code, judges what it built | The merge check, and quality |
| Merger | Joins approved work and tests it | Approves, or touches the main branch without your yes | The reviewer's verdict on the same commit |
| Release and docs | Keeps every document true, prepares releases | Merges, or makes anything public | The reviewer |
| Quality | Tests the whole product as a user | Repairs code, approves a merge | The coordinator |
| Infrastructure | Looks after servers, pipelines and cost | Spends without your yes, reviews its own change | The reviewer |
| Investigator | Makes a reported fault fail with a test, finds its cause, answers questions about the code with sources | Repairs code, guesses | The reviewer, and whoever asked |

The last four are optional. **How they work on one coding task:** the product manager says what "done" means, the coordinator gives the task out, the builder builds it, the reviewer tries to break it, the merger joins it, release and docs writes it down. When something was seen wrong, the investigator finds the cause first, then the builder repairs it.

**The coordinator coordinates and does not do the others' work.** Its cycle has a line `IN HAND` for everything that another agent or you have beside the tasks: a cause that is looked for, a question, a changed requirement, a text from outside, a proposal. The line says who has it and what comes back.

**What is an agent, and what is not.** Work that needs judgement belongs to an agent. Counting, comparing and remembering belong to the tool: it needs no opinion and must give the same answer every time.

| Job | The tool | The agent |
|---|---|---|
| A role turns in a circle | Counts the starts and holds the role | The coordinator finds out why |
| A question to you | Knows earlier decisions and your days | The coordinator decides if it needs you at all |
| A changed requirement | Finds the tasks that rest on it | The product manager judges each one |
| A text from outside | Cuts it into points and keeps the receipts | The product manager judges each point |
| A fault | Runs the test and compares red with green | The investigator finds the cause, the builder repairs, the reviewer judges both |
| A question about the code | Keeps answers and sees when they are old | The investigator reads and answers |

You can add roles. Each one gets the same card and the same twelve parts.

## The card of an agent

Every agent has a skill file, `.claude/skills/<role>/SKILL.md`. It begins with seven lines:

| Line | Says |
|---|---|
| When | What brings the agent to work |
| Do | What it does |
| Never | What it must not do |
| Done when | How you see that its work is finished |
| Records | What it writes down |
| If stuck | What it does when it cannot go on |
| Checked by | Which other role checks it, never the role itself |

## The twelve parts

Every agent has all twelve.

![The twelve parts of every agent, from identity to learning](images/twelve-parts.svg)

| # | Part | What it is | How the kit does it |
|---|---|---|---|
| 1 | Identity | Name, goal, what it owns, what it never does, who checks it | The card in its skill file |
| 2 | Loop | Sense, plan, act, check, reflect, learn, next | `team.py due` says what is owed; small scripts run when a turn begins and ends |
| 3 | Reasoning | From facts to an answer | Each hand-over names its facts. A fact that does not exist is refused |
| 4 | State | Where everything stands | A table of eight steps. A move needs a record of the role that owns the step |
| 5 | Persistence | Work goes on after a crash | All records are on a branch. A new chat takes over with one command |
| 6 | Memory | What an agent knows | The brief of this turn, the cards, the history, the rules, the skill |
| 7 | Workspace | Where it works | A folder of its own. A guard looks at every command, edit and push, and one table says what each role may change |
| 8 | Tools | The only ways to act | Each command has a kind: reads, proposes or acts. An agent that lacks a part may read and ask, and neither propose nor judge |
| 9 | Communication | How agents talk | Typed records. Agents never chat with each other |
| 10 | Metacognition | Knowing what it knows | How sure it is, what it did not see, what would change its mind |
| 11 | Reflection | Expected against happened | The agent writes down what it expects before it works, and compares at the end |
| 12 | Learning | Getting better by proof | Rules are proposed, accepted and taken back. An exam follows each change |

**The limit of part 7.** The workspace is a folder and a guard. It is not a sealed container: an agent can reach the network, as far as the program it runs in allows it.

## What stops an agent that ignores its instructions

A text can be forgotten. These rules are code, and a test in the kit (`test_agents.py`) tries to break each one.

| An agent tries to | What stops it |
|---|---|
| Work as another role | The tool, the save and the guard. A folder keeps the role a person gave it |
| Judge its own work | The tool and the save |
| Change a record, the tool or the guard by hand | The guard, and the save check for records |
| Share records past the save check | The guard |
| Change or push product code as a coordinator, product manager, merger or documents role | The guard |
| Push repairs as an investigator, reviewer or quality agent | The guard. They may push tests, and some of them documents |
| Bring code into the development branch without a review | The guard. Only the merge role does it |
| Merge a pull request without a PASS, or into the main branch without your recorded yes | The guard |
| Build before it wrote down what it expects | The guard |
| Judge or decide without a passed exam | The tool |
| Invent your words, or switch a protection off | The tool. A protection goes only with your words |
| Test a commit that does not exist | The tool |
| Leave a proposed lesson lying | The tool names it to the coordinator until it is settled |

**What code cannot do.** All agents run as programs on your computer. An agent that works against you on purpose can write a script that the guard does not see into. The guard stops slips and shortcuts, not an attacker. For a real wall, protect the branches on your code host and give the merging account its own sign-in.

**What stays a judgement.** Whether a fact really supports a claim, whether "nothing" is an honest answer to "what did you not see", and whether a text came from outside: no code can tell. Another agent reads it, and the score shows it over time.

## One turn, step by step

```mermaid
flowchart TB
  A[Sense<br/>what do I owe?] --> B[Plan<br/>what will come out?] --> C[Act<br/>do my step] --> D[Check<br/>tests, planted fault] --> E[Reflect<br/>expected or not,<br/>how sure?] --> F[Learn<br/>propose a rule] --> G[Next<br/>save and wake<br/>the next agent]
  G -.-> A
```

1. **Sense.** The agent asks `team.py due <role>` what it owes.
2. **Plan.** It writes down what will come out: `team.py expect builder-1 03 --text "The page lists both orders, seen with the order test"`.
3. **Act.** It does its own step of the task, with the tools it is allowed.
4. **Check.** It runs the tests and plants a fault to see that a test catches it.
5. **Reflect.** It hands over and says what was different, how sure it is, and on which facts:

   ```bash
   python3 ../state/team.py finish builder-1 --task 03 --result done --subject "the order page works" --well "both orders are listed" \
     --ref commit=<commit> --attacked "an empty list" --not-attacked "a slow network" --body-file report.md \
     --sure likely --facts A1,A2,src/orders.py --not-seen "a phone screen" --would-change "an order without a price" --happened "as expected"
   ```

6. **Learn.** When something went wrong, it proposes a rule. The coordinator accepts it or not.
7. **Next.** The save shares the records and names the agent whose turn it is.

## How agents work together

Agents do not talk to each other. They write records, and the tool passes the work on.

| Step | Who | What has to be there before the task moves on |
|---|---|---|
| 1 Assign | Coordinator | Goal, acceptance list, reviewer |
| 2 Confirm pickup | Builder | A record of the builder itself |
| 3 Report | Builder | One commit, test results, caught faults |
| 4 Settle | Product manager | A decision on every open question |
| 5 Independently verify | Reviewer | A verdict on every point of the list |
| 6 Close | Merger | The merge of exactly the commit that was judged |
| 7 Refresh dashboard | Documents, then the reviewer | Every document recorded and checked |
| 8 Select next work | The tool | The next task starts |

The messages between them have eight types:

| Type | From | Must hold |
|---|---|---|
| assign | Coordinator, or the tool | The work it names |
| handover | Any role | The task, the result, the commit |
| question | Any role | What is needed |
| answer | Any role | The question it answers |
| blocker | Any role | What is missing |
| escalation | Any role | The decision that is needed |
| decision | Coordinator | What was decided |
| info | Any role | A subject. Nobody has to act |

## Sure, and right?

An agent says one of four words: `certain`, `likely`, `unsure` or `unknown`. "Unknown" is a good answer. A PASS cannot be given by a reviewer that is unsure.

The tool keeps score. A report was right when the reviewer agreed. A PASS was right while nobody took it back. When an agent was certain and wrong in three of its last ten, and in at least a third of them, it gets one task at a time, and the coordinator is told to tell you.

## The exam

`team.py exam <role>` asks a few questions with known answers. One of them has no answer in its facts, so "unknown" is right. An agent takes the exam again when its model, its skill or its rules change. When it does worse than before, it does no work until the change is taken back or it does as well again. Your project can add questions of its own.

The exam is small. It shows that an agent knows the ground rules. It does not show that it builds well; the reviewer shows that.

## On or off

| Setting | What happens |
|---|---|
| `agents.definition` = `must` | An agent that lacks a part starts no work, judges nothing and decides nothing. Every hand-over has the fields above. A new install has this |
| `agents.definition` = `note` | The tool says what is missing, and nothing waits. An upgraded project has this until you change it |

See what an agent has and lacks: `python3 ../state/team.py definition builder-1`.

---

[README](../README.md) · [Documentation](wiki/Home.md) · [Usage](USAGE.md) · [Architecture](ARCHITECTURE.md) · [Build flow](BUILD-FLOW.md) · [Product description](PRD.md)
