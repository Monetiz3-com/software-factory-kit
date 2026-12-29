# Templates for the task loop

Copy the template for your step. Keep every line. Write "none" where there is nothing. Paste real output.<!-- unless local --> Without a code host, write the branch where a line says "pull request".<!-- /unless local -->

## 1. Assign (coordinator)

```
LOOP Task NN | 1 Assign | coordinator
Task: NN <title>
Builder: <role>   Reviewer: <role>
Branch: claude/task-NN-<short-name>, from <DEV>
Holds these files or packages: <paths>
Needs, all done: <task numbers>   Uses: <things, or none>
Acceptance list: version of <date>
```

## 2. Confirm pickup (builder)

```
LOOP Task NN | 2 Confirm pickup | <role>
Read: acceptance list (<count> points), DESIGN.md, ARCHITECTURE.md, the lessons
Design note:
- Parts and their interfaces: <list>
- Pattern used and why: <one line each>
- Libraries: <considered, chosen, version, release date>
- At ten times the load: <what holds, what would change>
Plan: <numbered steps>
Files I will change: <paths>
Shared files I need changed: <paths, or none>
Questions: <numbered, or none>   Blocking: <yes, numbers, sent to the coordinator as message <id> | no, starting now>
```

## 3. Report (builder)

```
LOOP Task NN | 3 Report | <role>
Pull request: <number>, head commit <sha>, CI: <green | red>
What a user can now do: <one line each, with the exact command and real output>
Acceptance list: <point>: done, test <name> | not done, <reason>
Planted faults: <what team.py prove printed for each: CAUGHT or SURVIVED, and its id>
Questions of the card: <id>: <what you tried, and what happened>
Design as built: <interfaces added or changed; pattern; any difference from the design note and why>
Documentation: <modules, public functions and guide lines added>
Attacked before the review: <what, and how>. Not attacked: <what>
Old wording searched: <the words>; hits, uncut: <file:line list, or none>
Documented commands run in a clean copy: <each command, real output>
Largest source file: <path>, <lines> lines
Defects answered (after NOT PASS): <number>: commit, root cause, test that fails without the fix | declined, why
Not done: <list, or none>
Weakest point of this work: <one line>
Not tested on real hardware or a real service: <list, or none>
Questions for the product manager: <numbered, or none>
```

## 4. Settle (product manager)

```
LOOP Task NN | 4 Settle | product-manager
Answers: Question <n>: <decision>, because <one line>
Amendments: A<n> (<date>): point <n> now reads "<new>". Was: "<old>". Reason: <one line>
Left for the owner: <question and the id of the message sent to the coordinator, or none>
```

## 5. Verdict (reviewer)

```
LOOP Task NN | 5 Independently verify | <role>
Verdict: PASS | NOT PASS, round <n>
Checked: pull request <number> at head commit <sha>, in a clean copy
Acceptance list: <count> of <count> pass
Planted fault: <what I broke> -> caught by <test> | not caught (defect)
Used as a user: <what I ran, what I saw>
Engineering standard: interfaces <ok | defect>, pattern <ok | defect>, documentation <ok | defect>, 400 lines <ok | defect>, boundaries <ok | defect>
Pull request hygiene: one task, clear title and body, no stray files, no secrets, no private names <ok | defect>
Tried to break it: <case>: <result>
Defects, numbered 1..N:
1. <class>: <title>. Steps: <commands>. Expected: <...>. Got: <real output>
Answers checked (round 2 and later): <number>: fixed, the new test fails without the fix | not fixed | declined, accepted or not
Follow-ups (findings of no class, and after round 1 every new one that is not data, safety or users): <list, or none>
Text-only fixes I applied to documents: <file, old -> new, or none>
Not verified: <list with reason, or none>
```

## 6. Close

```
LOOP Task NN | 6 Close | <merger, or coordinator when the project has no merger>
Merged: pull request <number> into <DEV> as <sha>, a merge commit. Recorded with team.py landed.
```

```
LOOP Task NN | 7 Refresh dashboard | release-docs
Documents pull request: <number>. Changed: <files>. Every command was run in a clean copy: <yes | which not, why>
Old wording searched: <the words>; hits, uncut: <file:line list, or none>
Checked by: <reviewer>. Merged by: <merger, or coordinator when the project has no merger>.
Ready for the main branch: <DEV> at <sha>, CI green: <yes | no>, tasks <numbers>. Not proven: <list, or none>.
```

```
LOOP Task NN | 7 Refresh dashboard | product-manager
Documents: <each document of yours: updated at <sha>, or no change and why>
Retro - Went well: <line>  Went wrong: <line>  Change: <one rule, or none>
```

## To the owner (coordinator, at most five lines)

```
Task NN is closed. A user can now: <one line>.
Waiting for you: <one question>. I recommend: <answer, why>.
Next: Task MM.
Counts (team.py metrics): <tasks done of all, verdicts, first-time pass rate>. No dates or times.
Not proven: <one line, or none>.
```
