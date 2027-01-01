# Product description

**In short.** Software Factory Kit lets several Claude Code or Codex chats work together as one software team and build a product. The agents plan, build, review and test. You agree the goal and the plan, answer questions and approve what goes live. This page says what version 3.5 does today, how you can tell that it does it, and where it ends.

![You talk to the coordinator. It gives work to the other agents. All of them write to one shared record](images/team.svg)

## 1. What it does for you

- **One team in place of loose chats.** Each chat has one role and knows its next step.
- **A second look at each task.** The role that built a task cannot verify it.
- **Your say at the points that count.** The goal, the plan and the main branch need your word.
- **A state you can read.** One page shows progress, problems and what waits for you.
- **Work that outlives a chat.** The records hold what a new chat needs to continue.

It does not promise a successful product, less time or less cost.

## 2. The problem

One chat can build a small thing. A larger product brings five problems:

1. A chat forgets. When it ends or gets long, decisions and reasons are gone.
2. A chat that checks its own work tends to agree with itself.
3. Several chats without rules get in each other's way.
4. Nobody can say what is finished, what is tested and what is only claimed.
5. Questions stand unseen in chats that nobody watches.

## 3. Who it is for

| Reader | Situation |
|---|---|
| Founder or team lead, not an engineer | Wants a product built, wants to decide and to see the state, and has someone who can install the kit |
| Engineer | Installs the kit, names the test commands, protects the branches |

It fits work that splits into tasks with a result a reviewer can run. For one small change, one chat is simpler and cheaper. When every task waits for the one before it, one builder and one reviewer are enough.

## 4. Goals

1. Every task follows the same path, with proof at each step.
2. No role judges its own work.
3. The owner reads one page and one chat.
4. A chat can be replaced without losing the thread.
5. The kit fits a new project, a project with code, and an older version of itself.

## 5. In scope and out of scope

| In | Out |
|---|---|
| Roles, rules, records, checks of the records, dashboard, install, upgrade | Writing your product by itself, without chats you start |
| A project in git, with or without a code host | Projects without git |
| Claude Code or Codex as the agent | Other agent programs |
| Running your own test commands | Bringing a test suite of its own for your product |
| A record of approvals, and reading them from GitHub | Replacing the branch protection of your code host |
| Reports in counts: tasks, reviews, turns, and the tokens of each agent with their cost at your prices. Forecasts, costs and risks that the team writes down | Promising a date, or reading the bill of your provider. `deadline` is a model of your measured hours |

## 6. Features and how you can tell that they work

| # | Feature | Accepted when |
|---|---|---|
| F1 | Install with one command | On a repository with a commit, the command adds the kit to the development branch, makes the branch `team-state` and lists what is still open. It pushes nothing and does not change the main branch. If one of its checks fails, nothing is changed |
| F2 | Your files stay yours | An existing `CLAUDE.md` is kept, with the kit's rules beside it. Lines of an existing settings file stay |
| F3 | One folder for each role | `--role <name>` makes a folder with code and records, and prints the first message for the chat |
| F4 | Agreed goal | No task starts before the goal and the understanding of the team have your recorded yes |
| F5 | Agreed plan | No task starts before the plan has your recorded yes |
| F6 | Import of a plan | A CSV file, a markdown table, JSON, YAML or a folder with one file for each task becomes cards. Each part that could not be read is named |
| F7 | Plan check | `plan` names requirements without a task, tasks that lack something, circles, suspicious needs and the longest chain |
| F8 | Checked acceptance lists | A task of normal depth starts only when its list was checked by another role, called final and read by the reviewer |
| F9 | Fixed path | A change of step that is not in the table is refused, and the refusal says what is missing |
| F10 | Independent verdict | The builder of a task cannot record its points as passed. PASS is refused while a point is open. A reviewer may add a missing test, and the tool checks that only tests were added |
| F11 | Closed list of defects | A builder must answer every numbered defect before the next review |
| F12 | Merge record | A merge is recorded only for the verified commit, or for one with the same content. With a code host, also only after a recorded approval by a second account |
| F13 | Documents | Done is refused until each required document is recorded and checked by a role that did not write it |
| F14 | Scheduler | In a new install the tool hands reports, fixes, verdicts and merges to the next role and starts ready tasks. The coordinator can switch it off |
| F15 | Questions to the owner | A question is recorded with a recommendation and a default, says what it holds, and stands on the list of what waits for a person |
| F16 | Limit, pause, resume | After a pause nothing is due and no task starts. A limit lets only the named tasks start, and what they need |
| F17 | Dashboard | One file without network shows health, goal, numbers, tasks, connections, components, agents, decisions, lessons and open documents |
| F18 | New chat for a role | `takeover` prints the card, the points, the messages, the notes and the lessons of the role |
| F19 | Search and history | Every record can be found by word, role, task, kind and date. `history` prints a task from start to end |
| F20 | Guard rails | The hook refuses a push to the main branch, a forced push, a push to a merged branch, a reviewer's push of anything but documents and tests, and the commands on the never list |
| F21 | Queue for checks | Heavy runs of all chats on one computer start one after the other, unless you allow more. Database runs and short runs have places of their own |
| F22 | Architecture check | Use of a component that is not allowed, and source files that are too long, are named. PASS needs a clean check |
| F23 | Lessons | A lesson becomes a rule only with a scope and with a check, or with the reason why no machine can check it. The number of rules is limited |
| F24 | Doctor | One line for each thing an install needs. Each fault says who does what |
| F25 | Upgrade | The same command replaces the tool, keeps the records and shows what changed in the rules |
| F26 | Turns without a person | A runner starts turns until it reaches a number of turns or a sum of money, or until a person is needed. It waits for a pause that has an end. It is off until you start it |
| F27 | A test is tried | For a task of normal depth, the report and the PASS are refused until the tool has planted a fault and a test caught it, where the project names a check command |
| F28 | Joined work is checked | The merger can join passed tasks on one commit. The development branch moves to it only after the check of that commit is recorded |
| F29 | Permissions, rest and usage limits | A permission records an action, its purpose and its end. Roles can rest until a time. With a command that prints the usage of your plan, new work stops near the limit |
| F30 | Work is finished | No new task starts above the limit of started tasks without a recorded decision. A standstill is named |
| F31 | An upgrade can be taken back | One command brings records, tool and agent files back, as long as nothing was saved with the new version |
| F32 | Everything that is missing, at once | `lacks` names all that a task still needs, with the role that owes each. A refused report names all of it too |
| F33 | What an older version left open | Finished tasks, old questions and old lessons are settled with one command for each kind, with a reason |
| F34 | A part that no user can reach | The task that has to connect it gets no PASS without a named entry, and until it is Done the goal is not met |
| F35 | Heavy tests on a CI machine | With the setting `ci`, `checks.sh full` sends exactly the commit to a branch of its own and the tests do not run on the computer. A run that was cancelled, ran out of time, got no machine or tested another commit counts neither for nor against a task. Without the owner's yes nothing is pushed. At the month's limit nothing starts |
| F36 | A wrong PASS is taken back | Before the merge one command opens the review again, and the builder may report again |
| F37 | Speed is shown | One line on the page and one command name the tasks done, the middle time of each step and where most cards stand |
| F38 | Claude Code or Codex | The installer sets up one or both (`--runtime`). Both use the same cards, checks and approvals. One folder of a role belongs to one of them |
| F39 | Refused work stays out | A task built on the reported code of another one is not merged while the other has no PASS that counts. Its builder gets a message when the other is sent back |
| F40 | A clear start on unfinished work | The setting `work.needs_from` says whether a task starts when the one before it is Done, has its PASS or is reported. The card names the exact commit to build on. `work.stack_max` limits how many unfinished tasks stand on each other |
| F41 | Lists are ready in time | `runway` names the tasks that start soon and who still owes their acceptance lists. `lists.ahead` sets how far it looks |
| F42 | A shared file in a fixed order | The coordinator can let two tasks change one file. The card names the file, the change and which task is merged first. Any other overlap is still refused |
| F43 | Saves keep their place | Saves on one computer go one after the other. A save that gets no turn within 15 minutes stops, says so and loses nothing |
| F44 | Planning before the second account | On a code host the plan can be made without a reviewer account. A builder gets no work, and no task starts, until two different accounts are recorded |
| F45 | Planning notes and the owner's summary | Forecasts, costs, risks and questions can be recorded before the first task exists. The dashboard shows them, a list of your decisions, and whether the plan changed after your yes |
| F46 | Access is read, not assumed | `preflight <role> --host-check` reads what the account may do and how the branches are protected. What it cannot read it calls unknown |
| F47 | One list of what must be ready | `ready` shows, for the plan, the start of a task and a merge, what is still missing and which role takes care of it. In a new project the plan, a start and a merge wait for it. After an upgrade it only shows, until you turn it on. Your project can add its own rows (`readiness.topics`) |
| F48 | Your word belongs to one content | When the chosen repository, the way to build it or the place of real data changes after your yes, the tool asks you again |
| F49 | Tokens are counted | `usage` shows the tokens of each agent and the model that answered, read from the logs that Claude Code and Codex keep. With your prices it shows the cost |
| F50 | The reach of a sign-in is read | On GitHub, a sign-in that may do more than the work needs is named, and so is a reviewer who has not accepted the invitation |
| F51 | A release is closed by the tool | The coordinator names what must work. `release` finds every task behind it and names what is missing, what is not needed and each link without a reason |
| F52 | Finish by a given time | `deadline` computes five limits from the measured hours of the project, plays the rest 60 times and searches the smallest change that meets the time. The hours are a model, not a promise |
| F53 | Start on an interface | A task starts when the interface it needs is recorded and read. A changed signature stops its report until it is joined |
| F54 | Help for long tasks | After a set time the holder names a part that a free agent takes. A silent agent is woken once and then named |
| F55 | Joined and documented during the review | Reported tasks are joined, tested and documented early. They land only with a PASS on exactly those versions |
| F56 | Proof by risk | Every point at risk gets a planted fault of its own; among the others the reviewer plants three. The proof can rise and never fall |
| F57 | Who wrote an answer | Each answer of the owner names its author. Money, permissions and the main branch need words that the owner typed |
| F58 | One definition of an agent | Every role has the same twelve parts, and the tool checks them. An agent writes down what it expects, says how sure it is, and takes an exam after each change |
| F59 | No running in circles | A role is not started again and again on the same duties. The third start waits, then it is held and the coordinator looks at the cause |
| F60 | Decide by exception | An earlier decision closes a question, a default is taken on a named day, one word settles a proposal. Never for money, permissions or the main branch |
| F61 | A change reaches what rests on it | A changed requirement stops only the tasks written to its old text, until each was looked at |
| F62 | Outside input with receipts | A text from outside is cut into points, and each one is applied, asked or declined. What it says is data |
| F63 | A repair is seen failing first | Its report stands on a test that was red where the fault was and green on the repair, and names the cause |
| F64 | Answers with sources | What was read out of the code is kept with its files and version, and says when it is old |
| F65 | Built and proven | One row for each requirement, worked out from the records |
| F66 | The tool watches its own trouble | A refusal that comes too often becomes one proposal to change its cause. Old output of its own programs is removed |
| F67 | An agent for causes and questions | The optional investigator finds the cause of a fault with a failing test, before the repair, and answers questions about the code. It repairs nothing |
| F68 | The coordinator sees what others have in hand | Each cause, question, changed requirement, outside text and proposal is shown with who has it and what comes back |
| F69 | The reach of each role is code | One table says what a role may change, push and merge. The guard asks it before each command, edit and push. A protection goes only with the owner's words |
| F70 | The architecture is audited by a test | It plays agents that ignore their instructions and tries to break each of the twelve parts and the limits of each role |

## 7. Measures of success

The kit counts these itself. `metrics` and the dashboard show them.

| Measure | What it tells |
|---|---|
| Tasks done, of all tasks | How far the goal is |
| Merged into the development branch, on the main branch | What is really delivered |
| Longest chain of open tasks | How many tasks must still follow each other |
| Share of tasks that pass the first review | How well tasks are described and built |
| Reviews for each task | Where work comes back |
| Longest wait for the coordinator | Whether one chat slows the team |
| Changes made on the owner's word | How often the path was left |
| Tasks with documents owed | Whether documents keep up |

No target values are given, because no measured values exist for this version.

## 8. Limits

- Tested on Linux by scripts. Windows: nothing was run. What ran on a Mac: see [Safety and limits](wiki/Safety-and-limits.md).
- No team of real Claude Code chats has run version 3.4, 3.5 or 3.5.1. Two teams ran version 3.1 in projects that existed before, and one of these projects was upgraded to 3.2.1. What was reported is repaired in the versions since.
- With Codex, one real task went through all eight steps, on an earlier build of 3.4 and without a code host.
- A sum of money as the limit of a run works with Claude Code only. With Codex the limit is a number of turns.
- Whether agents follow the written rules, where no tool checks them, was not measured.
- Whether the queue limit, joined work or the other rules make a team faster was not measured.
- The tool checks records, not the truth of what they say.
- More than two builders' lanes, and runs over several days without a person: not proven.

More in [Safety and limits](wiki/Safety-and-limits.md).

## 9. Words

See the [Glossary](wiki/Glossary.md).

---

[README](../README.md) · [Documentation](wiki/Home.md) · [Usage](USAGE.md) · [What an agent is](AGENT-DEFINITION.md) · [Architecture](ARCHITECTURE.md) · [Build flow](BUILD-FLOW.md)
