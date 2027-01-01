# Changelog

| Version | Date | In one line | Released |
|---|---|---|---|
| [3.5.1](#351) | 1 January 2027 | The answer about the main branch, speed after a very large merge, Codex on Linux | [Download](https://github.com/Monetiz3-com/software-factory-kit/releases/tag/v3.5.1) |
| [3.5](#35) | 1 January 2027 | One definition of an agent, a finish by a given time, the investigator, Codex | [Download](https://github.com/Monetiz3-com/software-factory-kit/releases/tag/v3.5) |
| [3.4](#34) | | Codex, refused work stays out, one list of what must be ready | Internal, part of 3.5 |
| [3.3](#33) | 30 December 2026 | Large projects are quick again, less to confirm | [Download](https://github.com/Monetiz3-com/software-factory-kit/releases/tag/v3.3) |
| [3.2.1](#321) | 30 December 2026 | Saves after a very large merge | [Download](https://github.com/Monetiz3-com/software-factory-kit/releases/tag/v3.2.1) |
| [3.2](#32) | 29 December 2026 | Heavy tests on a CI machine, safer results, less waiting | [Download](https://github.com/Monetiz3-com/software-factory-kit/releases/tag/v3.2) |
| [3.1.1](#311-first-public-version) | 29 December 2026 | First public version | [Download](https://github.com/Monetiz3-com/software-factory-kit/releases/tag/v3.1.1) |
| [3.1](#31) | | The team, the eight steps and the shared record | Before the first public version |

## 3.5.1

**A repair of safety: the owner's answer about the main branch**

- Where the team asks the owner before the main branch (`main_after` is not `task`), 3.5 took every answer as a yes unless it began with "no", "not", "nein" or "wait". "Absolutely not" or "Please hold off" opened the branch for one merge.
- The answer to a question with `--about main` now carries a fixed field: `team.py owner coordinator --answer <id> --text "<the owner's words>" --given yes|no`. Without it the answer is refused. Only `--given yes` opens one merge; the owner's words are kept beside it and never read for it.
- **Changed:** an answer about the main branch that 3.5 recorded opens nothing after the upgrade, also a yes. The owner is asked once more.
- The rules of the coordinator and the merger changed. Where `agents.definition` is `must`, both take their exam again after the upgrade (`team.py exam <role>`).

**A repair of speed: after a very large merge**

- Whether the work of a merged task still stands is worked out from the files. The same files and lines were read again for each open task and each later commit, so after a merge of about 80 pull requests the list of duties took a minute and a save longer. Each content is now read once in a run, and each line is judged once. The answers are the same.

**Repairs for Codex**

- **Linux:** the permission profile that `codex/permissions.py` prints opened single files of Git, also locks that do not exist yet. The sandbox of Codex on Linux cannot open such a file, so no tool of a role started at all. The profile now opens folders and closes single files in them: fetch, commit, publish, copies and saves work for six roles at once. **Changed:** the settings and hooks of Git, the hooks of the kit, the merged branch, the sign-in of Codex and the logs of its chats are closed, and only the role that joins may write beside the branches of the origin. Print the profiles again after the upgrade.
- A save writes the settings of Git only where they differ, so it works where those settings are closed.
- **Tokens:** where the tools of a role may not open the logs of its chats, the step after the join failed on older versions of Python, and on newer ones the use was silently missing. Now the launcher counts each turn from outside (`team.py usage --read <role>`), the next save records it, once, and what is not counted is named, also on the page.
- **Reasoning effort:** `start-role` hands the registered effort to Codex and prints it with the model. A role without one is started with the product's own, and that is said.
- **Safety:** a turn that the Codex launcher began (`--due`, `--turn`, `--max-turns`) was taken for a message that the owner typed, so a text of a program could stand for the owner's yes to money, a permission or the main branch. The launcher now says that nobody typed it, as the one of Claude Code did already. **Changed:** an automated start that hands such a yes over in `--turn` is asked for the owner's own words.
- `codex/test_linux.py` runs six roles in the real sandbox. The three older tests of the adapter run with the suite again; one of them had not kept up with the launcher.

**Also**

- An agent writes down what it expects before it works. 3.5 compared that with the first commit to the minute alone, so an honest agent was refused as "too late" when it began in the same minute as an older commit and the minute changed. The start of a task now holds its second, and the comparison is made to the second, both ways.
- The coordinator's first days name the investigator (`START.md`).

## 3.5

**One definition of an agent**

- Every role follows one definition with twelve parts (`docs/AGENT-DEFINITION.md`, `team.py definition`). Its skill begins with a card of seven lines. With `agents.definition = must`, as a new install has it, an agent that lacks a part starts no work.
- An agent writes down what it expects before it works (`team.py expect`). Its hand-over says what happened, how sure it is, on which facts, what it did not see and what would change its mind.
- The tool compares how sure an agent was with how often it was right. One that is often certain and wrong gets one task at a time.
- An exam with known answers follows each change of model, skill or rule (`team.py exam`). It holds for every role: without it a role reads and asks, and neither builds, judges nor decides.
- One table says what each role may change, push and merge outside the tool. The guard asks it before every command, and now also before every edit of a file. **Changed:** only the merge role merges a pull request or brings code into the development branch, records are shared by `sync.sh` alone, and a merge into the main branch needs your recorded yes.
- A chat cannot give its folder another role. The tool knows a folder whose role was changed by hand.
- **Changed:** the coordinator cannot switch a protection off without your words (`--owner-said`).
- A proposed lesson is owed until the coordinator accepts or refuses it. A task that reads like a repair says whether it is one.
- An audit is part of the tests: it plays agents that ignore their instructions.

**Finish by a given time**

- `team.py deadline` names the narrowest of five limits (lists, hands, the chain, long tasks, the computer), plays the rest of the project 60 times with the measured hours of its own finished tasks, and searches the smallest set of changes that meets the time. While the time is not probable, the coordinator owes one next command.
- `team.py release` computes the tasks behind a goal. What is missing stops the word "ready".
- A task can start on the recorded interface of another one (`team.py interface`, `--needs-interface`). A changed signature stops the report of the task above.
- A task that takes too long gives a part away (`team.py part`). A silent chat is woken once and then named.
- Reported tasks are joined, tested and documented while they are reviewed (`work.ahead`).
- Needs change one by one (`--need-add`, `--need-drop`). **Changed:** a list of needs that leaves one out is refused without `--replace-needs`.
- Proof by risk (`proof = risk`): a planted fault for each point at risk, three of the reviewer among the others.
- Each answer of the owner says who wrote it. With `owner.typed = must`, money, permissions and the main branch need words that the owner typed.
- **Changed:** a card of an earlier version starts only when its list was checked, called final and read.

**A team that is not watched**

- A runner does not start a role again and again on the same duties. The third start waits, then the role is held and the coordinator is told (`team.py again`).
- The owner decides by exception: an earlier decision closes a question, a small thing goes by its default on a named day unless the owner objects, and one word settles a whole proposal. Never for money, permissions or the main branch.
- A changed requirement stops only the tasks that rest on it, until each was looked at (`team.py impact`).
- A text from outside is taken in point by point, each with a receipt, and without addresses and long numbers (`team.py input`).
- **A new optional agent, the investigator.** It makes a reported fault fail with a test and finds the cause (`team.py cause`); it never repairs. With it in the team a repair starts only with a cause, and its test may not be changed. It also answers questions about the code (`team.py known`).
- A repair is reported on a test that was seen failing first (`--bug`). Without an investigator the builder names the cause (`--cause`).
- The coordinator's cycle shows what other agents and the owner have in hand beside the tasks (`IN HAND`).
- Answers about the code are kept with their files and commit, and say when they are old (`team.py known`).
- One row for each requirement: built, checked, failing or not begun (`team.py proven` and the dashboard).
- The tool names a refusal that comes too often (`team.py trouble`) and removes the old output of its own programs.
- **Repaired:** each kind of record has its line in the rules of what may be saved. A check of the code stops the build when one is missing.
- **Repaired:** documents of one task that were recorded at two commits kept the task from Done. The second merge record now keeps what the first one covered.
- **Repaired:** a long journal could stop every command when its last part began inside a takeover line.
- **Repaired:** a PASS on a later commit than the reported one is refused as before, and the refusal now prints the command with which the builder names that commit.
- **Repaired:** two test runs recorded in the same second, on two computers, count as two.

## 3.4

An internal version, never published by itself. All of it is part of 3.5.

Codex and Claude share the task engine, role instructions and approval rules. Builders see the base commit, and projects can require a lower PASS before starting. The coordinator can record ordered work on a shared file. The work queue shows upcoming acceptance lists, saves wait in order, and the scheduler can wake a stopped turn earlier.

**Repaired:** a task could bring work to the development branch that a reviewer had sent back. It happened where a task starts before the one it needs is finished: with `work.needs_from = review`, or with `--passes-after`. The second task was built on the reported code of the first. When the first was sent back and the second passed, the merge of the second brought the refused code of the first along. Versions 3.2.1 and 3.3 have this fault.

- Such a task now waits until the task below it has its approval. Both can then go together, the one below first.
- When the repair is a new version that does not contain the refused one, the task above goes back to its builder, who takes the refused part out.
- The builder of the task above gets a message at once when the task below is sent back or loses its approval.
- When the task below is cancelled, a task that started with 3.4 on its reported code goes back to its builder.
- Not seen: the code of a cancelled task under a card that started before 3.4 or with `--passes-after`, and a commit that no report and no verdict names.

**What has to be ready**

- One table names what must be true before the plan is agreed, before a task starts and before a merge: `team.py ready`. Each row has a kind of role that takes care of it and a check. The agents find their rows in `team.py due`, a person finds what only a person can do in the list of what waits for a person, and the dashboard shows all of it.
- The rows: contradictions in the requirements, ways to build it, forecasts, the repository, the kind of data, the programs of each computer, the account and reach of each sign-in, the reviewing account, and designs. A project adds its own with `readiness.topics`.
- The owner's word counts for the content it was given for. When that changes, it is asked again.
- A new installation holds the work until the rows are ready (`readiness.hold = yes`). An upgrade shows the list and holds nothing.

**What was used**

- `team.py usage` adds up the tokens of each agent by the model that answered. It reads the log that Claude Code or Codex keeps on the computer, for the folders of this project alone, and records only sums. With prices from the owner (`prices.<model>`) it shows the cost; without them it says that the cost is unknown.

**Planning**

- On a code host the plan can be made before a reviewer account is named. Work for a builder, and every start, still wait for two different accounts.
- Questions, risks, forecasts and costs can be recorded before the first task exists: `team.py note <role> --kind ... --text ...`.
- The dashboard shows them, with one list of the owner's decisions and a notice when the plan changed after the agreement.
- `team.py preflight <role> --host-check` reads what the account of a chat may do and how the branches are protected. What it cannot read it calls unknown.

To upgrade, run the new installer the same way.

## 3.3

**Large projects are quick again**

- The overview of the coordinator, every save and the daily check of the setup asked the same questions once more for each finished task. Now each is asked once for all. In a test project with 2,100 cards and 14,000 messages the overview went from more than 100 seconds to 2, and a save from 65 to 7. The answers are the same.
- A new test counts the work of each view, so that this cannot come back unnoticed.

**Less confirming**

- Finished tasks can be joined before they are checked. The approval counts on the joined version when it holds the reported work unchanged; the builder does not have to confirm it. A line written by hand on the way, or a change that nobody reported, is refused with the reason.
- A task that was checked together with others goes on only when each of them has its own approval.
- Every task of one merge is recorded with the same command. The second one needs no extra option.

**Starting for the first time**

- A CI machine that is new to a project can be used by a team whose own computers cannot run the tests. You say so once (`team.py ci coordinator --measure`).
- In a project whose tests are red from the first day, the tool says what goes first.
- A new test starts empty projects with every strict rule switched on and follows them to the last task.

**Repaired**

- An upload of the dashboard that fails leaves no changed file behind, so the next update goes through.
- No hook of the kit names a folder of your computer any more, which the checks of some projects forbid.

To upgrade, run the new installer the same way.

## 3.2.1

**Repaired:** after a very large merge, saves could run into their time limit, and then no chat could save (`NOT SHARED`). It happened in a real project after a merge of 74 pull requests. In a test with 200 files the slow step went from 279 seconds to under one, with the same answers. The brief of the coordinator, which 3.2 had made slower in large projects, is as quick as in 3.1.1 again. Two faults of a test suite, found by a run on a Mac, are repaired as well. Nothing else changed.

To upgrade, run the new installer the same way.

## 3.2

**Heavy tests where you want them**

- On your computer, on a CI machine, or there with your computer as the fallback. One question at setup, one command later, a limit for the month's cost.
- Every run belongs to one exact version of the code. A run that was cancelled, got no machine or ran out of time counts neither for nor against a task.

**Safer results**

- No task is finished without the check of its documents, whatever version it began under.
- A wrong approval can be taken back before the merge.
- A failed test counts as a failure, however busy the computer is.
- Short tests that look at the whole project can run with every quick check.

**Less waiting**

- Short tests and database tests have places of their own in the queue, and the kit suggests how many fit your computer.
- Saving is quicker when many agents work at once.
- A small change of an acceptance list takes one step, and a small finding goes to the task it belongs to.
- The brief of an agent begins with its task and its messages.

**New to see:** how fast the team is, and where work waits (`team.py pace`, and one line on the dashboard).

**Repaired:** `--undo` typed after the folder name was passed over in silence. An option counts wherever it stands, and an unknown one stops setup.

**Documents:** a new README, [Why it is different](docs/wiki/Why-it-is-different.md), a page about [the agents](docs/wiki/Roles.md), and a [Usage](docs/USAGE.md) page that begins with plain words.

To upgrade, run the new installer the same way. Every record and setting stays. `--undo` goes back.

## 3.1.1 (first public version)

Repairs what the first two real projects reported about 3.1:

- Everything a task still needs is named at once, with the role that owes it (`team.py lacks`).
- What an older version left open is settled with one command for each kind (`team.py earlier`, `team.py lesson --retire all`).
- Commands open only the files that changed, so large projects wait less.
- A card says how a user reaches what it builds, so a part that nobody can reach is not called finished.
- Free disk space is measured, old messages are closed in one command, and work may start on reported code where a project wants it.
- The right chats are woken, and the coordinator can let a role rest.
- After the first turn, a chat is shown only what is new.
- The never list knows commands that rent graphics processors, and cloud tools started through Python.

## 3.1

- One team of Claude Code chats with fixed roles: coordinator, product manager, builders, reviewers, release and documents, and when needed merger, quality and infrastructure.
- Eight fixed steps for each task, held by the tool. Each move needs a record as its proof.
- A shared record on a branch of your own repository, with a dashboard, search, lessons and decisions.
- A scheduler for the routine moves, and passed work that is joined and checked before the development branch moves.
- Planted faults: the tool breaks the code on purpose and records whether a test noticed.
- Hooks that refuse a push to the main branch, a forced push, and plain commands that rent or stop servers or spend money.
- An installer that also upgrades earlier versions and keeps the records.

What was tested, and what was not: [Safety and limits](docs/wiki/Safety-and-limits.md).
