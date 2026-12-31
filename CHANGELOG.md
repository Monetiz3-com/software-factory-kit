# Changelog

## Not released yet

**Repaired:** a task could bring work to the development branch that a reviewer had sent back. It happened where a task starts before the one it needs is finished: with `work.needs_from = review`, or with `--passes-after`. The second task was built on the reported code of the first. When the first was sent back and the second passed, the merge of the second brought the refused code of the first along.

- Such a task now waits until the task below it has its approval. Both can then go together, the one below first.
- When the repair is a new version that does not contain the refused one, the task above goes back to its builder, who takes the refused part out.
- The builder of the task above gets a message at once when the task below is sent back or loses its approval.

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
