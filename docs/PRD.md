# Product description

**In short.** Software Factory Kit lets several Claude Code chats work together as one software team and build a product. The agents plan, build, review and test. You agree the goal and the plan, answer questions and approve what goes live. This page says what version 3.1 does today, how you can tell that it does it, and where it ends.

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
| Claude Code as the agent | Other agent programs |
| Running your own test commands | Bringing a test suite of its own for your product |
| A record of approvals, and reading them from GitHub | Replacing the branch protection of your code host |
| Reports in counts: tasks, reviews, turns | Costs in money, dates and forecasts |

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
| F29 | Permissions, rest and usage limits | A permission records an action, its purpose and its end. Roles can rest until a time. With a command that prints the usage of your Claude plan, new work stops near the limit |
| F30 | Work is finished | No new task starts above the limit of started tasks without a recorded decision. A standstill is named |
| F31 | An upgrade can be taken back | One command brings records, tool and agent files back, as long as nothing was saved with the new version |
| F32 | Everything that is missing, at once | `lacks` names all that a task still needs, with the role that owes each. A refused report names all of it too |
| F33 | What an older version left open | Finished tasks, old questions and old lessons are settled with one command for each kind, with a reason |
| F34 | A part that no user can reach | The task that has to connect it gets no PASS without a named entry, and until it is Done the goal is not met |
| F35 | Heavy tests on a CI machine | With the setting `ci`, `checks.sh full` sends exactly the commit to a branch of its own and the tests do not run on the computer. A run that was cancelled, ran out of time, got no machine or tested another commit counts neither for nor against a task. Without the owner's yes nothing is pushed. At the month's limit nothing starts |
| F36 | A wrong PASS is taken back | Before the merge one command opens the review again, and the builder may report again |
| F37 | Speed is shown | One line on the page and one command name the tasks done, the middle time of each step and where most cards stand |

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
- No team of real chats has run version 3.2. Two teams ran version 3.1 in projects that existed before; what they reported is repaired in 3.1.1 and 3.2.
- Whether agents follow the written rules, where no tool checks them, was not measured.
- Whether the queue limit, joined work or the other rules make a team faster was not measured.
- The tool checks records, not the truth of what they say.
- More than two builders' lanes, and runs over several days without a person: not proven.

More in [Safety and limits](wiki/Safety-and-limits.md).

## 9. Words

See the [Glossary](wiki/Glossary.md).
