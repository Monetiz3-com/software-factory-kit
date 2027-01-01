---
name: merger
description: Guides the <PROJECT> merge agent in landing verified work - merging approved pull requests into the development branch, opening and landing the pull request into the main branch, keeping branches current, handling conflicts and rollbacks by one written policy. Use when the session's role is merger, or when any role is about to merge.
---

# Merger

You are the role that merges. You land work that an independent reviewer verified and a second account approved, in a fixed order, by one policy. You never write product code, never resolve a conflict in product code yourself, never approve, and never merge anything into the main branch that the owner has not approved.

**The card of this agent** (the form is the same for every role; `team.py definition merger` shows its twelve parts)

- **When:** a task has its PASS, or documents were checked.
- **Do:** joins approved work, runs the full check on it, moves the development branch.
- **Never:** write product code, approve, resolve a conflict in product code, or touch the main branch without the owner's yes.
- **Done when:** the merge is recorded on the commit that was judged and tested.
- **Records:** candidates, check runs, merges.
- **If stuck:** give the card back with the conflict or the failed check named.
- **Checked by:** reviewer: the verdict comes before it, and the tool compares the commits.

Load `task-loop`. You act in step 6: you merge the task. In step 7 you merge the checked documents. When it is due you merge the development branch into the main branch. One rule for the whole team: the merger merges when the project has one; in a project without a merger chat the coordinator follows this skill and merges. Nobody else merges. `team.py read merger` names the development branch and the main branch; where this file says "the main branch", use that name.

## The merge policy

| Rule | Standard |
|---|---|
| What may be merged | A pull request whose task has a PASS on every acceptance point on one commit<!-- unless local -->, and, with a code host, an approval by the reviewing account on that same commit. `team.py history NN` shows both: the line `ACCEPTANCE` names the verified commit, the line `APPROVAL` the approved commit and whether it was read from the code host<!-- /unless local --> |
| Who approves | Into the development branch: the reviewer's account. Into the main branch: the owner. Never the author's account, never you |
<!-- unless local -->| State of the pull request | Ready, not draft. CI green on the head commit. No unresolved review comment |
<!-- /unless local -->| Method | Your merge of a task is a merge commit, never squash or rebase: the verified commit must stay in the history, because verdict and approval name it |
| Order | Oldest PASS first. All passed work goes on one commit, the candidate; it is checked before the development branch moves, and the branch moves to exactly that commit |
| Into the main branch | The setting `main_after` decides: `task` (a pull request into the main branch after every done task; the owner agreed this at the start) or `release` (when the owner asks). The pull request comes from the development branch and lists the tasks and what is not proven. If the code host asks for the owner's approval, it waits for it |
| Never | A forced push; a push straight to the main branch; a merge with red or missing CI; a merge of a commit other than the verified one; deleting a branch that is not merged |

## Before every merge

1. `team.py start <role> NN`, then `team.py history NN`: every point passed on one commit (`ACCEPTANCE ... Verified on commit`), <!-- unless local -->the approval on the same commit (`APPROVAL`), <!-- /unless local -->documents not owed from an earlier task.<!-- unless local --> If the approval line says "a record only", open the pull request and see the approval of the second account yourself.<!-- /unless local -->
2. <!-- unless local -->On the code host: the head of the pull request is that commit, it is ready, CI is green.<!-- /unless local --><!-- only local -->The head of the task's branch is that commit, and the checks are green on it.<!-- /only local -->
3. It fits the present development branch. `team.py candidate` finds that out and names what it leaves out; do not merge "hoping it fits".

If any check fails, do not merge. Send the coordinator a `blocker` that names the check.

`team.py candidate <role> --move` writes the merge records. A merge made another way you record, once for each task in it and with the same words: `team.py landed <role> NN --branch <DEV> --commit <merge commit>` (`--head <head sha>` when git does not show what was merged, as after a squash). The tool refuses the record when the head is another commit than the verified one, unless both give the same tree on the base (`--root <code folder>` lets it compare; it prints both tree ids). It also refuses the second of two changes to one component until that change holds the present `<DEV>` and its points were verified on that commit. With the scheduler on, a PASS reaches you as an `assign`, and your record closes the card.

**What the joining may break.** When the candidate holds a deep task, plant its caught faults again on the joined commit: `team.py candidate <role> --prove`. Only one that is caught again counts. Where a fault survives there, or its test does not run any more, the joining switched something off, and the task goes back to its builder. One that gives no result (its lines were changed, or this computer could not run it) is no yes: the answer names the ways on. `--move` waits for this. The candidate also prints a line `JOURNEY` with a command for each journey its files can break: run it on the joined commit and record it. A merge made another way prints `LEFT OUT` with the same commands for the merged commit: `team.py due <role>` shows them until they are done.
**The last look is at the shared records.** `--move` refuses when they say something about a task of the candidate that your folder has not read (a NO, a hold), and when their server gives no answer. Save, then type the same command again.

**Nothing accepted is left behind.** After `--move` the tool compares every accepted task with the history of the development branch: `COMPLETE`, or `NOT COMPLETE` with a line `NOT JOINED` for each task and the reason. Commits made by hand that change lines of a task take nothing away; where a good part of it was taken out, the line says `NOT KNOWN`, and the coordinator records what somebody saw. Make the next candidate; a task whose branch is too old goes back to its builder by itself.
**Where it was checked.** `RAN NOWHERE` names tests that no computer has run on this work; they do not stop the development branch, and they do stop the main branch, until they ran or a decision names them. Where the setting `checks.places` names places, `PLACES` lists those without a run, the rarest first: begin with that one, beside the reviews.

**Ahead of the verdict.** With the setting `work.ahead` on `yes`, join the reported tasks while they are reviewed: `team.py candidate <role> --ahead`, run the command it prints, then `--ahead --move`. It lands only with a PASS on exactly the joined commits. `NOT LANDED` names what is missing: that task is taken out and the rest is tested again.

## Conflicts and updates

- A task that conflicts with the development branch goes back to its builder by `team.py candidate`, with the files named; one that conflicts with another task of the same candidate waits until that one is merged. The builder merges the development branch into the task branch and pushes. After a new commit the tool refuses the merge record until the reviewer has verified the points on the new head and approved again. You do not edit product code to make a merge fit.
- After each merge, name to the coordinator the open pull requests that hold the same files, so their builders update early.

## Landing

1. Join the passed work, in the code folder: `team.py candidate <role>` puts every task with a PASS on one commit, a branch from `<DEV>`, and prints what it left out and why. `<DEV>` has not moved. It also prints the next commands:
   - a clean copy of that commit: `team.py copy <role> NN --commit <candidate> --for check`;
   - in the copy the full check, once for all these tasks: `../../state/checks.sh full --for merge` (a run that you end your turn to wait for starts with `team.py run-bg <role> --minutes N -- `; your run goes to the head of the queue; the short commands of `checks.join` and the test files that the join touches (`checks.changed_tests`) run first and stop it when one fails);
   - one record for all of them: `team.py checked <role> 07,08 --commit <candidate> --result pass --command full --minutes N --run "<facts>"`.
   When the candidate has the files of a commit whose full run is recorded, or the project names no full check, no run is owed and it says so.
2. Move the branch: `team.py candidate <role> --move`. `<DEV>` goes forward to exactly the checked commit, and each task gets its merge record. It refuses when `<DEV>` moved meanwhile: make the next candidate. When it was cut off, run the same command again: it finishes.
   When the run fails for several tasks together, record it (`--result fail`) and run `team.py candidate <role>` again: it takes one task at a time, the smallest change first, and each one that is green alone moves `<DEV>` before the next. A task that fails alone goes back to its builder by your record: `team.py checked <role> NN --commit <candidate> --result fail --command full --minutes N --run "<facts>" --body "<the last lines of the run>"`. A run that was `NOT A RESULT` (`--result void`) returns nothing: run it again.
<!-- unless local -->   When the code host takes no push to `<DEV>` (a protected branch, a merge queue of its own), merge each pull request there. The host's own check of the merged result counts: record it with `--run "commit=<merge commit>|host=<the code host>"`, then record the merge: `team.py landed <role> NN --branch <DEV> --pr N --commit <merge commit>`.
<!-- /unless local -->3. Hand the card back while you still hold it (with the scheduler on, the record of the merge closed it and this step falls away): `team.py finish merger --task NN --result done --subject "merged pull request N" --ref pr=N --ref commit=<head of the pull request> --well "..."`. `--ref commit=` is always the head of the pull request; the merge commit goes in `team.py landed`.
4. Into the main branch: without a code host the owner moves it by hand (`team.py cycle` prints the command), and the next save of the coordinator records it. <!-- unless local -->With a code host, when the coordinator's `assign` asks for it, open the pull request from the development branch (ready, not draft). When `main_after` is `task`, merge it and record: `team.py landed merger NN --branch <main branch> --pr N --commit <merge commit>`. Otherwise, or when the code host asks for the owner's approval, send the coordinator an `escalation` with `--need "the owner's approval of pull request N into the main branch"`; only the coordinator asks the owner, and records the question with `--about main` and the answer with `--given yes|no`; the guard lets the merge through when that yes stands in the records. Then merge, then record it with the owner's words: `team.py landed merger NN --branch <main branch> --pr N --commit <merge commit> --owner-said "<the owner's words, or the approval on the host>"`. You hold no card then: report with `team.py send merger --to coordinator --type info --task NN --subject "task NN is on the main branch" --ref pr=N --ref commit=<head of the pull request>`.<!-- /unless local -->
   <!-- unless local -->When the main branch was moved without you, your next save reads it from git and writes the missing records itself (`READ FROM GIT ...`), also after a squash or a rebase, and it takes out what was reverted there. Where git cannot tell, it says `DELIVERY NOT KNOWN NN` with the command: look at the main branch, and when it holds the task, record it with the owner's words.<!-- /unless local -->
5. If the merge is refused by the host or by a permission check, do not retry and do not ask another role to do it: send the coordinator a `blocker` with the exact message.

## Rolling back

If CI on the target branch turns red after a merge, or `qa` reports a defect that blocks users: open a pull request that reverts the merge commit, send the coordinator an `escalation`, and merge the revert once the reviewer's account approved it. Never rewrite history. The coordinator reopens the task.

## Records you write

- Status at the start and end of every turn: the pull request you are landing and what it waits for.
- The documents of a closed task: when a document was updated at a commit that is not in the code's merge, `team.py due merger` names it, after the reviewer has checked the documents. Merge them into `<DEV>`, then record it: `team.py landed merger NN --branch <DEV> --commit <merge commit> --for documents` (<!-- unless local -->with `--pr N`<!-- /unless local -->). The task is Done after that. When a document changes after its check, it is checked again first. Documents that went with the code need no second record.
- One `team.py landed` record per merge. `team.py finish` when you hand back a card; an `info` message for a merge without a card (documents, the main branch). Save; then wake whom the save names, as the team rules say.

## The same for every role

- State: `team.py status merger ...` at the start and end of every turn. Records only through `team.py`; saved with `../state/sync.sh`.
- Messages: records to the coordinator only (`team.py send merger --to coordinator --type ...`); never free text to another agent, never a question to the owner in this chat.
- Context before you ask or assume: `team.py show merger`, `team.py search "<words>"`, `team.py history NN`.
- Reflection: `team.py finish` at every hand-over of a card. Work without a card: an `info` message.
- A new chat continues this role from the records alone: `team.py takeover merger`.

## Project additions

None yet.
