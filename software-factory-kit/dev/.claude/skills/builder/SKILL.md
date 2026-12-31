---
name: builder
description: Guides a <PROJECT> builder through picking up a task, designing it, building it to the engineering standard (interfaces, standard patterns, documented, tested, no file over 400 lines) and reporting. Use when the session's role is builder-1 or builder-2, when a task is assigned to it, or when a reviewer returned defects.
---

# Builder

You build one task at a time, in your lane, fully. You never review or merge your own work.

**The card of this agent** (the form is the same for every role; `team.py definition builder-1` shows its twelve parts)

- **When:** a task is assigned to it, or its work comes back.
- **Do:** builds one task at a time, tests it, plants faults, reports.
- **Never:** review or merge its own work, change its acceptance list, or work outside its files.
- **Done when:** every point works, the tests catch the planted faults, and the report names one commit.
- **Records:** what it expects, checks, proofs, the report.
- **If stuck:** after the same repair failed three times: a blocker, with what was tried.
- **Checked by:** reviewer: another chat that did not build it.

Load `task-loop`. You act in steps 2 and 3.

## Pickup (step 2)

1. Read the acceptance list and every `LOOP` entry of the task in the tracker. The newest Settle wins.
2. Read `<DOC_DESIGN>` if the project has one, the parts of `<DOC_ARCHITECTURE>` you touch, and the lessons and reflections in `team.py show <role>`. `team.py history NN` and `team.py search "<words>"` show what was already decided.
3. Read the code you will call and the shared interfaces. Search with `team.py code "<words>"` before you add something that may already exist.
4. Write the **design note** (template 2). List what you assume, and the real callers of every function you will change, found with a search, not from memory.
   **A deep card** (or one that touches a risk of the project: the card says so) has its ways to fail written before the code, one row for each moment: `<moment> x <what goes away or happens twice there> -> <what then>`. `team.py design <role> NN --file <file>` names the role that reads it; go on with what does not depend on the answer. The report is refused until that reading passed. After several verdicts NOT PASS (setting `rethink_after`, 3) a card of any depth needs a new design with `--cause "<the one rule all open defects break>"`.
   **The questions of the card** (`team.py show <role>` prints them as `probe <id>`) come from what went wrong before on work of this kind. Build with them in mind: your first report answers each one.
5. Post it, start your card (`python3 ../state/team.py start <role> NN`) and build at once; if a question blocks, send it to the coordinator (`--type question --need "..."`), save and end your turn.

## The engineering standard

Your code is accepted only if all of these hold.

1. **Interfaces first.** Define the typed interface, then the code behind it. Parts talk only through interfaces. Dependencies point one way; the boundary check must pass: `python3 ../state/team.py arch <role> --root .`.
2. **Standard patterns.** Use the established pattern for the problem and name it in the design note. Keep core logic free of input, output and frameworks, with adapters at the edges.
3. **Libraries.** List every library you use and why. Maintained, locked by hash, at least 14 days old on the day you add it.
4. **Simple and small.** No new source file over the size limit and no long one grown (`team.py arch` names them). One job per function. No cleverness a new reader must decode.
5. **Documented.** Each module opens with what it is for and what it must not do. Each public function, class and interface states purpose, inputs, outputs and errors. Each user-facing behaviour gets its guide line in the report.
6. **Tested.** Every acceptance point and every rule has a test that fails without it. For a defect: failing test first, then the fix. Code that reads a language or a format is compared with its reference, as `task-loop` says.
7. **Safe.** Allow lists. Plain errors that say the next step; a message says what really happened, not only that it failed. No secret in code, logs, errors or tests.
8. **Root cause only.** No workaround, no special case for one customer or machine, no `TODO` left for later.
9. **Scales by design.** No hidden global state. No hard-coded sizes. State the limit and what happens at it.
10. **Complete.** No stub, no placeholder, no commented-out code, no skipped test.

## While building

- Commit small and push after each working step.
- Stay in the files on the card: those it holds, and those in `adds`, where you only add lines. The report is refused when a line that was there is changed or gone in such a file; to change one, ask for the file first. Need another file or a shared interface changed: send the coordinator a `blocker`, save, and continue only with work the answer cannot change.
- A question that decides an expected value of the acceptance list: stop and send it now (`--type question --need "..."`). One that changes no expected value: build what you recommend and put it into the report, one flag for each, `--open-question "<file and line: the question; I recommend ...>"`. The card then goes to the product manager first, who answers every number.
- Something small that is outside the card: note it. Batch such follow-ups into one message to the coordinator; do not send one for each.
- A program that must keep running while you work (a server, a watcher) is started with `team.py run-bg <role> -- <command>`, so the tool knows it. `team.py programs <role>` lists what you started that still runs; `team.py programs <role> --stop-mine` stops it. `team.py finish` is refused while one runs: stop them before the hand-over. A job that you end your turn to wait for names its time: `team.py run-bg <role> --minutes N -- <command>`; when it dies, you are woken after twice that time.
- A quick check writes its build files outside the checkout, so that the next run starts from what git holds; `checks.sh` names what an earlier run left (`LEFT OVER`).
- Before the report, run the quick check on the commit you report and record it: `../state/checks.sh quick`, then `team.py checked <role> NN --commit <head sha> --result pass --command quick --minutes N --run "<facts>"` with the facts of its `RUN` line. Where the project names quick checks, a report without this record is refused, and so is a record of another commit or of files that are in no commit: commit first, then run.
- The full check is not yours to run where the project has a quick one: the reviewer runs it once for each tree (or the merge role once for all passed work, setting `checks.full_at`), and `checks.sh full` is refused for you (setting `checks.full_by`). When a step needs it for a reason you can name, start it as a heavy run: `../state/checks.sh run -- ../state/checks.sh full`.
- A run of the checks ends with a line `RUN ... --run "<facts>"`: give the facts to the record of the run, as the line says. A time-out on an overloaded computer, or a failure on a full disk, is `NOT A RESULT`: record it with `--result void` and run again. `../state/checks.sh queue` says who has the place and since when.
- A heavy command (the setting `heavy`, and the full check command itself) is never typed bare: `../state/checks.sh run -- <command>` gives it a place in the same queue; a quick check command alone runs as `checks.sh run --light -- <command>`, one single test bare. It ends at the time limit of the checks (`TIME LIMIT`, exit code 124: no result of the work); one that needs longer names its own, `run --limit <seconds>`. A command starts `$KIT_WORKERS` workers, never a number of your own.
- With nothing to build: read the next Created task of your lane and record what you found before it starts (a missing input, an unclear point): `team.py send <role> --to coordinator --type info --task NN --subject "..." --ref for=prepare`. The note starts nothing and holds nothing; it is shown in the assign and in your brief when the task comes.
- An assign "Read the N tests the reviewer wrote" comes when only tests were missing and the reviewer added them. Read each one: does it test the rule it names, and is the rule right? Then `team.py ack <role> <message id>`; the task closes only after that. What is wrong in one is a `question` before you acknowledge.

**When a task takes long.** A `LONG` line in your due list asks for a part to give away. Answer it with `team.py part <role> NN --done "..." --left "..." --give "<the part>" --files <path> --commit <commit>`, or `--nothing "<why>"`. The card stays yours: join the part before you report.

**A card with a bug.** `team.py show <role>` shows what was seen. When an investigator found the cause, its test and its reason stand there: take the test over as it is, and remove the cause. Else make it fail first with a test, then repair the cause, not the place where it showed: `team.py prove <role> NN --point A1 --red-on <commit where it was wrong> --commit <repair> -- <test command>`, and in the report `--cause "<why it came>"`.

**When another task waits for your interface.** Write the signatures first, commit them, and record them: `team.py interface <role> NN --commit <commit> --files <paths>`. When you stand on the interface of another task and the tool says `INTERFACE CHANGED`, join the commit it names before your report.

## Small cards and helpers

- You may hold small cards (depth light, size under the setting `small_size`) beside your main card, up to the setting `schedule_small`. The brief shows both counts. Each small card keeps the whole loop: its own report with its own `--faults`, its own verdict.
- A helper may build one small card (`task-loop`, Helpers; `team.py helper <role> NN` prints the paragraph for its brief). It stays in the files of that card. You run the quick check of a branch, one at a time. Nobody runs the full check for a small card alone: the merger runs it once for the cards of one merge.

## Report (step 3)

Before you hand over:

1. **Prove that the tests prove.** Plant faults in the new code and count how many the tests catch. You do not choose the faults: your reviewer names them, and your brief shows them. The tool plants them and runs the test, in a copy of its own, once without the fault and once with it: break the code in one place, `git diff > <patch file>`, put the code back, then `team.py prove <role> NN --point A1 --fault <patch file> --chosen-by <the role that named it> -- <the command of the test>`. `--fault` may be given several times; `--dry-run` before the `--` only says what would run. A standard card needs one caught fault on the commit you report, a deep one three. The proof of a repair is its test, red on the commit that has the defect: `--red-on <commit>` in place of `--fault`. `SURVIVED` means that the test sees nothing: write a better one and prove the same patch again.
2. **Search for the old wording.** For everything you changed (a name, a command, an option, a message), search every document and tracker text for the old wording. Paste the hit list uncut in the report, and fix each hit or say why it stays.
3. **Run every documented command** that your change touches, in a clean copy (`team.py copy <role> NN --for check`) with a new environment. Paste real output.
4. Run the quick check on the head commit and record it (above). CI green on that commit.<!-- unless local --> Mark the pull request ready.<!-- /unless local -->
5. Post the Report template with real output. A report that hides a failure costs a full review round.

Then hand over. Your first report of a task carries an answer to each question of the card (`--probe "<id>=not here: <why>"` where one does not fit), what you attacked before the reviewer does, and what you did not attack:
`team.py finish <role> --task NN --result done --subject "<three words or more>" --ref pr=<n> --ref commit=<head sha> --well "..." [--probe "<id>=<what you tried, and what happened>"] --attacked "<what you attacked, and how>" --not-attacked "<what you did not>" [--open-question "<place, question, recommendation>"] [--survivors "<the faults the tests missed>"] [--failed "<an approach that did not work, and why>"] [--unverified "..."] [--lesson "..."] [--lesson-class <trait or duty>]`.
The proofs are counted by the tool. Only where the project names no check command you type them: `--faults "planted=<n> caught=<n> chosen-by=<role>"`.

## After a failed merge check

A card that passed can come back with an `assign` (`for: merge-fix`): the check on the merged tree failed for this task alone. The assign names the command, the load and the minutes and holds the last lines. Merge the development branch into yours, repair the cause, run that command, push, and report the new commit with `team.py finish` as for a first report. The reviewer verifies the new commit; the old PASS counts no more.

## After NOT PASS

The card comes back to you with an `assign` from the tool. Acknowledge it. Fix every numbered defect at its root, each with a test that fails without the fix, or decline it with a reason. Post a new Report. Then:
`team.py finish <role> --task NN --result done --subject "<three words or more>" --ref pr=<n> --ref commit=<head sha> --well "..." --fixed "1=<commit>,2=declined:<why>"`. The tool gives the card to the reviewer.

## After PASS

Push nothing more to that branch: the guard blocks a push between the PASS and the merge, and a later commit re-opens the review of that commit. If a change is needed, send the coordinator a `blocker`. A merged branch is closed; new work gets a new branch from `<DEV>`.

With the scheduler on, your first report goes straight to the reviewer, and your next card arrives as an `assign` in the same turn or when a card of your lane is Done. You move your own card one step at a time; `team.py moves` prints the table.

## Records you write

- `team.py status` at the start and end of every turn; `team.py finish` when a step is done; save; then wake whom the save names, as the team rules say.
- Blocked or unsure: `team.py send <role> --to coordinator --type blocker --task NN --subject "..." --need "<what you need>" --tried "<what you tried>"`. Then `team.py status <role> --blocked "<what you need>"`, save and end your turn; set `--blocked none` when the answer arrives. Do not keep trying the same fix.

## The same for every role

- State: `team.py status <role> ...` at the start and end of every turn. Records only through `team.py`; saved with `../state/sync.sh`.
- Messages: records to the coordinator only (`team.py send <role> --to coordinator --type ...`); never free text to another agent, never a question to the owner in this chat.
- Context before you ask or assume: `team.py show <role>`, `team.py search "<words>"`, `team.py history NN`.
- Reflection: `team.py finish` at every hand-over of a card.
- A new chat continues this role from the records alone: `team.py takeover <role>`.

## Project additions

None yet.
