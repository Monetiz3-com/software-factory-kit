# Software Factory Kit 3.5.1: architecture

This document is the plan every change of the kit is held against. A change that fits none of the parts named here
is not built until a part is widened on purpose, in this document first. It is written for any project.

## 1. The philosophy

1. Records are the only truth. A fact that no record holds does not exist for the team.
2. A record is written once, by one role, and names that role. Nobody rewrites the record of another.
3. One lifecycle table says every move a task may make. No code moves a task except through it.
4. A move needs evidence, and evidence is a record of the role that owns the step. A journal line is never evidence.
5. The coordinator decides; the tool routes. A routine hop never waits for a decision.
6. The owner's word is a record, written only by the coordinator, and it is the only way around the table.
7. Everything the owner sees is built from records at the moment it is asked for.
8. Nothing is claimed that no record shows. Where the tool cannot check a duty, the documents say "not checked".
9. Every chat is the same kind of agent, and agents speak to each other only in typed records.
10. An upgrade keeps every record and asks only what no record can tell.

## 2. The core model

Ten parts. Each has one sentence, its modules, and the record kinds each module alone writes. It is a partition:
every module of the tool is in exactly one part, and every kind of record has exactly one writer. Both are checked
(`check_arch.py`, rules "every module belongs to exactly one part" and "each kind of record is written by one
module"); `check_arch.py --map` prints this table and the module map of 3(c) from the code.

| # | Part | What it is | Modules (and what each alone writes) |
|---|---|---|---|
| P1 | Records | Files under the state folder, one per fact, joined between copies by git and one merge driver; the protocol of messages; who may save which file. | `team_core.py` (`journal/`, `messages/`; the protocol table; the events), `team_undo.py` (a refused command leaves no half of its records), `team_kept.py` (what this computer has read already, `.kept/`, local; the trial of a command), `team_merge.py` (the join), `team_inbox.py` (`status/`, `acks/`, `reflections/`, `notes/`, `lessons.jsonl`, `lessons-refused.jsonl`, `decisions.jsonl`), `team_rules.py` (the check at every save), `team_fresh.py` (the records of the others, fetched; a refusal is asked once more on them) |
| P2 | Roles and identity | A role is a name stored in its folder; the stored name wins over anything typed; the kind of a role comes from one table. | `team_roles.py` (`models/`; `stored_role`, `kind_of`, `hook_facts`; the forms of task ids and commit names), `team_author.py` (`.heard`, local: who wrote the words of the owner; it is asked through the events origin, typed and sensitive), `team_define.py` (the twelve parts of an agent, the kind of each command), `team_exam.py` with `team_cases.py` (`exams/`), `team_repeat.py` (`repeats/`, `freed/`: a role that is started again and again on the same duties waits, then is held) |
| P3 | Lifecycle and evidence | Nine stages, one table of moves, and for each move the record that proves it; commands, save check, doctor and scheduler use the same table. | `team_life.py` (table, check), `team_hist.py` (what the journals say of a card), `team_evid.py` (readers of evidence), `team_stand.py` (which proofs and answers stand for a card), `team_depth.py` (which duties a task has), `team_ahead.py` (everything a card still needs, by role), `team_earlier.py` (what an earlier version left open), `team_reach.py` (how a user reaches what a card builds), `team_design.py` (`designs/`), `team_permit.py` (whether a permission holds; no record of its own), `team_papers.py` (what is said of the documents of a card), `team_retract.py` (a PASS or a proof is taken back; its record is one of `checked/`), `team_place.py` (where a run was made and what ran nowhere; no record of its own), `team_proof.py` (recompute at save and in doctor; the baseline), `team_cards.py` (`tasks/`, `acceptance/`), `team_flow.py` (hand-overs, verdicts, routes), `team_land.py`, `team_gate.py` (`landed/`, `approvals/`), `team_qa.py` (`qa/`), `team_train.py` (the joined commit and the move of the development branch; no record of its own), `team_docs.py` (`docs/`, `docchecks/`), `team_links.py` (the needs of a card, one by one), `team_face.py` (the mark of a signature) and `team_interface.py` (`interfaces/`), `team_early.py` (joined and documented during the review), `team_sure.py` (`expected/`: what a role expected, how sure it was, and whether it was right), `team_weight.py` (how much proof a point gets) |
| P4 | Scheduler and routing | After every hand-over, merge, document record, check of the documents and Done it makes the routine moves of the table and sends each duty to the role that owns it. It is called by events of the parts below, never imported by them. | `team_sched.py` (starts the next cards), `team_route.py` (the routine moves after a record; `unblocked/`), `team_even.py` (work that nobody began goes from a full role to one of its kind that has none), `team_queue.py` (the order of a lane and why a card waits), `team_runway.py` (upcoming list duties), `team_stack.py` (pinned reported commits), `team_shared.py` (ordered file agreements), `team_load.py` (how much a builder has), `team_help.py` (`parts/`: a part of a long task, and the one wake of a silent chat), `team_limits.py` (the five limits and the model, from numbers alone) and `team_deadline.py` (`deadlines/`; `.deadline`, local). Every card they change goes through `team_cards.write_card` |
| P5 | Plan and settings | What may start and why not: needs, lanes, the owner's limits and questions, the project record, the shape of the plan; every setting in one table. | `team_settings.py` (`config.json`), `team_lists.py` (`listchecks/`: the check, the final word and the reading of a list, and the one step for a small change), `team_probes.py` (the table of traits and questions), `team_rest.py` (who rests; `.usage`, `.rest-named`, local), `team_check.py`, `team_arch.py` (`plan/`, `arch/`), `team_owner.py` (`owner/`), `team_project.py`, `team_start.py` (may this task start now, and why not: the one answer), `team_plan.py`, `team_bulk.py` (`requirements.jsonl`), `team_gap.py`, `team_intake.py` (`connections/`), `import_read.py`, `import_plan.py`, `team_ready.py` (`ready/`; the one table of what has to be true before the plan, the building and a merge; the parts below ask it through the events ready-stops, ready-duties and ready-entries), `team_needs.py` (how each row is seen to be ready), `team_release.py` (`releases/`: the tasks behind a goal), `team_except.py` (what needs no decision of the owner: covered by an earlier one, a default on a day, one word for a proposal; it writes through `team_owner.py`), `team_impact.py` (`impacts/`: what rests on a changed requirement), `team_input.py` (`inputs/`: outside text, point by point, each with a receipt) |
| P6 | Checks | A run of the project's checks is a record keyed by commit and tree, so no role runs the same check twice. | `team_checks.py` (`checked/`), `team_ci.py` (`ciruns/`; a heavy check on a CI machine), `team_host.py` (the code host as the checks see it, behind one class), `team_access.py` (read-only host preflight), `team_slots.py` (the queue as the tool reads it, and the number that fits a computer), `team_prove.py` (`proofs/`), `team_room.py` (the free disk while a run goes on), `checks.sh`, `gate.sh` (the one queue of the computer for every project on it: the classes heavy, data, short, light and save; the floor of free disk), `team_known.py` (`asked/`, `known/`: questions about the product and the investigator's answers, with files and commit), `team_bug.py` (`causes/`: a repair, its cause found by the investigator, its test red before and green after) |
| P7 | Views | Read-only texts and pages built from records: brief, show, cycle, plan --next, plan --chain, doctor, the state of an agent, the clocks, dashboard, flow document. | `team_agent.py`, `team_pace.py` (tasks done and the time of each step), `team_speed.py`, `team_doctor.py`, `team_chart.py`, `team_facts.py`, `team_top.py`, `team_page.py`, `team_dash.py` (`DASHBOARD.html`), `team_board.py` (`board.json`, `BOARD.md`); these three files are generated, never a source, `team_view.py`, `team_brief.py`, `team_loop.py`, `team_due.py`, `team_proven.py` (one row for each requirement: built, checked, failing) |
| P8 | Hooks | Small scripts the product runs around a turn: refuse a forbidden command, record the session, hold a turn while a duty of this role is open. They read the role mark (`.role`), the sizes of the journals (to see that a record arrived) and their own local marks (`.stop-count`, `.wait-count`, `.turn-count`); every setting, kind of role and state they ask from the tool. The guard starts Python and loads three modules of the tool at every shell command and at every read or search of a file; `test-hooks.sh` measures it and fails at 100 ms. | `code/guard.sh`, `session-start.sh`, `turn-start.sh`, `stop-check.sh`, `pre-compact.sh`, `lib.sh` |
| P9 | Install and upgrade | One script puts the kit into a project or over an older kit, keeps every record, completes the settings, writes the baseline, runs every suite. | `setup.sh`, `codex/install.py`, `tools/build-release.py` |
| P10 | Runner and local marks | The loop that wakes a role's chat when a record waits for it; the marks of the programs a role started and of the copies it made. Local to one computer, never saved. | `codex/start-role` (bounded Codex dispatch through the shared due list), `run.sh`, `sync.sh`, `team_programs.py` (`.programs/`), `team_shell.py`, `team_fence.py` (what each role may change, push and merge outside the tool; the guard asks here), `team_only.py`, `team_local.py` (`.cycle-marks`, `.still-named`; `.brief-mark`, what a chat was shown last; `.unsaved`, the commands since the last shared save, and their replay on the state of the others when two records do not agree), `team_awake.py` (`turns/`, `wakes/`: which chat is in a turn and whom to wake), `team_copies.py` (`.copies/`: the working copies of a role, their end, and the paragraph for a helper), `team_meter.py` (`usage/`, `.meter`; the tokens of the chats of a folder, read from the product's own log), `team_trouble.py` (`.trouble`, local; `trouble/`, `settled/`: refusals that come too often, and the old output of own programs) |

`team.py` is the command layer above all parts: it names every command and the module that owns it. `team_send.py`
belongs to it: `cmd_finish` and `cmd_send`, which write a hand-over through the owners (`write_card`, `post`, `put_status`, `put_ack`).

Three things in this table are less clean than the rule and are said here, not hidden: `team_view.cmd_takeover` (a
view) writes one journal line through `team_core.journal`; `lessons.jsonl` is rewritten as a whole when a rule is
retired (`team_inbox.py`), the only record file that is not append-only; and the merge driver (`team_merge.py`)
writes the file git hands it and its own mark `.merge-clash`. `check_arch.py` sees every `dump`, `append`,
`write_text` and `open(..., "w")`; a write whose place it cannot read from the code is a fault outside
`team_core.py` and `team_merge.py`.

## 3. Diagrams

### (a) How a task moves

Generated: `team.py moves --doc` prints it from the table, the packer writes it as `FLOW.md`, the dashboard shows it
under "How a task moves". The copy here is that output, shortened to one line per move.

```
Created -> 1 Assign -> 2 Confirm pickup -> 3 Report -> 4 Settle -> 5 Independently verify -> 6 Close -> 7 Refresh dashboard -> 8 Select next work

move                                 who acts                   evidence (a record of that role)
Created -> 2 Confirm pickup [assign] coordinator or scheduler   the card is complete (goal, list, requirement, component, reviewer); every need is Done
2 -> 3 Report               [pickup] builder                    a record of the builder itself on the task (team.py start)
3 -> 4 Settle               [report] builder                    hand-over with head commit, check results, what was attacked and what was not
4 -> 5 Independently verify [settle] coordinator or scheduler   the report; a reviewer named; no question of the builder open, every numbered one settled
5 -> 6 Close                [pass]   reviewer                   verdict PASS of the card's reviewer, every point verified on one commit
6 -> 7 Refresh dashboard    [close]  merger                     the PASS, the merge record of that commit, every task of --passes-after Done
7 -> 8 Select next work     [done]   document owners, reviewer  every required document recorded, and checked by a role that did not write it

5 => 3        [return: not pass]   a verdict NOT PASS of the card's reviewer
3 => 5        [return: fix]        the builder's hand-over that answers every defect
6 => 5        [return: late push]  a report that names another commit than the PASS stands on
6 => 3        [return: merge fail] a failed check the merge role recorded for this task alone, after the last PASS
2 => Created  [return: withdrawn]  two copies of the state started the card at once; the later start is taken back
```

Any other change of stage is refused for every role, the coordinator included. The one way around is `--owner-said`.

### (b) How a record flows

```mermaid
flowchart LR
  A[agent types a command] --> B[team.py: identity P2]
  B --> C{rule of the command: table P3, plan P5, checks P6, message schema M}
  C -- refused --> R[REFUSED + the exact fix; nothing written]
  C -- accepted --> D[record written P1 + journal line of the role]
  D --> E[scheduler P4: routine moves and duties]
  E --> F[sync.sh: save check. Every changed file: its owner P2. Every changed card: recomputed P3]
  F -- fault --> R2[save refused, files named]
  F -- clean --> G[commit, pull, join by the merge driver, check again after the join, push]
  G --> H[other copies pull]
  H --> V1[brief, show, inbox]
  H --> V2[cycle, due, plan --next]
  H --> V3[doctor]
  H --> V4[DASHBOARD.html, FLOW.md]
  H --> K[stop-check hook: is a duty of this role open?]
  K --> W[runner P10 wakes the chat with one line that carries no content]
```

A view never writes a record and never holds a fact of its own.

### (c) The module map

The layers are worked out from every import, the ones inside functions included: a module is one layer above the
highest module it imports. `check_arch.py --map` prints this; the copy here is that output.

```
agent parts   G1 identity   G2 loop   G3 skills   G4 reflection   G5 metacognition   G6 observability   G7 persistence   G8 workspace   M communication   AL alignment
(no module of their own: each is the use of the layers below that section 5 names)
   |
layer 34: team
layer 33: team_view
layer 32: team_brief
layer 31: team_board
layer 30: team_dash  team_doctor  team_send
layer 29: team_awake  team_still
layer 28: team_due
layer 27: team_intake  team_loop  team_retract  team_sched
layer 26: team_early  team_even  team_gap
layer 25: import_plan  team_route  team_train
layer 24: team_batch  team_bulk  team_facts  team_flow  team_lists  team_local
layer 23: team_cards  team_deadline  team_speed
layer 22: team_help  team_plan  team_runway
layer 21: team_queue
layer 20: team_ahead
layer 19: team_bug  team_start
layer 18: team_carry  team_earlier  team_main  team_prove  team_rules  team_stack  team_weight
layer 17: team_docs  team_joined
layer 16: team_ci  team_gate  team_pace  team_proof
layer 15: team_chart  team_hist  team_impact  team_interface  team_place  team_proven  team_sure
layer 14: team_life  team_tests
layer 13: team_stand
layer 12: team_design  team_exam  team_known
layer 11: team_inbox  team_owed
layer 10: team_content  team_copies  team_effect  team_input  team_journey  team_qa  team_ready
layer 9: team_author  team_except  team_land  team_load  team_project
layer 8: team_arch  team_owner  team_release  team_shared
layer 7: team_check  team_papers
layer 6: team_agent  team_evid  team_ran  team_reach  team_slots
layer 5: team_checks  team_define  team_depth  team_links  team_meter  team_needs  team_rest
layer 4: team_fresh  team_only  team_probes  team_roles  team_top
layer 3: team_page  team_permit  team_programs  team_repeat  team_settings  team_trouble
layer 2: team_access  team_core
layer 1: team_host  team_kept
layer 0: import_read  team_cases  team_face  team_fence  team_limits  team_merge  team_room  team_shell  team_short  team_undo
beside    code/*.sh (hooks) ask team.py or team_roles.hook_facts; setup.sh, pack31.py, build31.py, toolfiles.py; run.sh, sync.sh, checks.sh, gate.sh, limits.sh (the one table of time limits)
```

No module imports another in a circle, imports inside functions included. A lower module never calls a higher one. It announces what it wrote (`team_core.emit`), and the module
that acts on it has registered for that event (`team_core.on`): `closed`, `done`, `landed`, `docs-recorded`,
`docs-checked`, `tests-read`, `schedule`, `setting`, `board`, `standing`, and since 3.5 `command` (before every command), `setting-asked`, `settings-saved`, `requirement-changed`, `owner-word`, `refused`, `in-hand`. The table of moves (`team_life.py`) imports only modules of
lower layers. The test: `check_arch.py`, run by `attack.sh`, which also adds one late import to a copy and expects the
check to name the circle.

## 4. Rules for code

1. Every module is under 400 lines. *Checked: `check_arch.py`.*
2. One module writes each kind of record (section 2). A card is written only by `team_cards.write_card`. *Checked: `check_arch.py`.*
3. No module writes a card's stage or holder except through `team_life.check`, which `write_card` calls first; the scheduler too. The save check and the doctor recompute it with the same function. *Checked: `attack.sh` arch.*
4. No view computes a fact that a record does not hold. (a) A view reads each record a fixed number of times, never once for each message. (b) No module reads a generated page back as a source. A view that needs an answer for every task asks git and the server once for all of them (`team_place.Seen`, `team_tests.differ`, `KEPT.lately`), and what can never change, the tests a commit holds, is found once on a computer (`KEPT.fact`). *Checked: (a) `speed.sh` read count, `test_size.py`: the calls of git and the steps of each view with one and with three times as many finished tasks; (b) `check_arch.py`.*
5. Every setting is named, given its default and validated in one table (`team_settings.SETTINGS`), `team.py settings` prints all of them, and nothing else opens `config.json`: the hooks ask `team.py setting --get`. *Checked: `check_arch.py`; `attack.sh` arch.*
6. Every refusal starts with `REFUSED`, writes nothing, and ends with the exact command that fixes it. No error is swallowed: an `except` that hides a failure is a fault. *Checked: `check_arch.py` (an except that only passes or continues on a broad error).*
7. Evidence is read from the record of the role that owns the step, never from a journal line or a field of the card.
8. A new field has a default, so an older state upgrades with no question.
9. A document never copies a table of the tool: it is generated from it, or `check-sync` compares it. (`check-sync.py`.)
10. Every role runs the same code. A difference between roles is a row in a table (moves, message types, role kinds, ownership), never a check of how a role's name starts. *Checked: `check_arch.py`; `test-hooks.sh` role kinds.*
11. Python 3.8 and the standard library only; shipped scripts run on bash 3.2 and need neither `timeout` nor `sed -i`.
12. No module imports another in a circle, imports inside functions included; a lower module announces (`emit`), a higher one registers (`on`). *Checked: `check_arch.py`.*

Kept on purpose, and each named in the list `KEPT` of `check_arch.py`, whose rule fails on any other `except`
that neither raises nor calls anything:
- `team_core.read_time` returns "no time" for a text that is not a time; a view shows that as "not recorded".
- `team_access.invited` answers "unknown" for an account the code host says nothing about; `team_meter.entry_of` answers "no entry" for a line that is no record of the log, and `team_meter.load_mark` begins the count anew at the end of the logs when its mark was cut off.
- `team_arch.violations` skips a tracked file that cannot be read as text; the blind spots count it in a printed line.
- `team_rules.check_one` returns the sentence of the refusal for a record that is not valid JSON.
- `team_settings.pattern` answers "no" for a pattern that does not compile; `cmd_setting` takes a value that is not JSON as plain text.
- `team_roles.git` returns "no answer" when git fails or takes too long; every caller refuses or says so.
- `team_local.marks` keeps the mark of a program that runs as another user (`PermissionError`).

Rules for shell scripts, checked by `check_safe.py` (run by `attack.sh`, `test-hooks.sh` and `test-install.sh`):
- A script sets `set -u`: an unset name stops it and never becomes an empty name.
- A folder is removed by one function, `clean`, which removes a folder that `mktemp` made in this run and refuses every other name (`/tmp`, `/`, an empty name, the home folder, a path with `..`). The function is the same line in every script.
- No exit trap removes by itself, and no line outside `clean` removes a folder named by a variable.
- A temporary folder comes from `mktemp -d`, and the script stops when none could be made.
- A script is run as a whole. No part of one is cut out and read into another shell.

## 5. The agent model

Every chat is one agent of the same kind: coordinator, product manager, builder, reviewer, release-docs, merger,
qa, infra, and any role added later. A role differs only in the rows of the tables that name it.

### 5.1 The parts of an agent

| # | Part | What it is | Recorded as | Owner |
| --- | --- | --- | --- | --- |
| G1 | Identity | role name, model, lane, session mark | `.role` in the folder; `config.json` roles (model, lane); `models/<role>.json` written by `session-start.sh` at each session | P2: `team_roles.py` (`stored_role`, `kind_of`, `cmd_model`), `code/lib.sh` |
| G2 | Loop | the turn: read inbox, act, record, reflect, save, hand over. The coordinator's loop is the long one: cycle, route, decide, save. Both are woken by records and by the runner, never by chat text | `status/<role>.json` each turn; the journal; `team.py cycle`, `due`, `brief` | P7: `team_loop.py`, `team_view.py`; P10: `run.sh`; P8: `turn-start.sh`, `stop-check.sh` |
| G3 | Skills | the role skill and `task-loop`, loaded by name, versioned with the kit; a project's own lines live in files the kit never replaces | `.claude/skills/<role>/SKILL.md`, `PROJECT.md`; `VERSION` | P9: `setup.sh`; test `check-skills.sh` |
| G4 | Reflection | after every step: what went well, what went wrong, the weakest point; a lesson is proposed with scope and cost and becomes a rule only when the coordinator accepts it | `reflections/`; `lessons.jsonl`, `lessons-refused.jsonl` | P1: `team_inbox.py` |
| G5 | Metacognition | the agent tests its own work and its own course: the self-attack before a report; the "weakest point" line; a budget of turns for a step with a WATCH on it; a change of approach after repeated failed verdicts | report fields `attacked`, `not_attacked`, `faults`; reflection field `weakest_point`; card field `budget_turns`; status field `turns_on_step`; the duty `approach` | P3: `team_flow.py`; P7: `team_loop.py` |
| G6 | Observability | what an agent does can be read without asking it: its status every turn, its journal, its numbers | `status/`, `journal/<role>.jsonl`; dashboard "Agents" | P7: `team_facts.py`, `team_dash.py` |
| G7 | Persistence | every state of an agent is a record on the shared branch. A replaced chat resumes from the records alone (`team.py takeover <role>`); a chat that forgets knows nothing a record does not say | all of P1 | P1; `team_view.cmd_takeover`; P8: `pre-compact.sh` |
| G8 | Workspace | one folder per role with its own clone of the code and of the state, the permissions, the runner mark, the programs it started | `<team>/<role>/code`, `/state`; `.runner`, `.programs/`, `.copies/` (local); `copies/` | P9: `setup.sh --role`; P10: `run.sh`; `team_local.py` (programs); `team_copies.py` (copies) |

### 5.2 The states of an agent

One table, the same for every role, and one function: `team_agent.agent_state(role)` returns the state and the
reason. The brief (`State: ...`), the cycle (`AGENT <role>: <state>`), the dashboard (table "Agents"), `team.py due`
and the scheduler use that one answer; `team.py agent-state --name <role>` prints it. The stop hook does not call
`agent-state`: it calls `team.py due`, which asks `agent_state` and lists nothing for a role that waits.
The rules are tried in this order: paused, not started, replaced, waiting, stalled, working, ready.

| State | The record that puts the agent there | Brief shows | Dashboard shows | Stop hook | Scheduler |
|---|---|---|---|---|---|
| not started | no `status/` record of the role exists and no takeover is recorded (`models/` is identity, written when the folder is made) | nothing (no chat reads it) | "Not started" | never a reason to hold another role's turn | gives it no card; `plan --next` says "has not started" and how to start it |
| ready | a status record with no task, or no card held | "Holds no task." and the open messages | "ready" | lets the turn end when the inbox is empty | may give it the next ready card of its lane |
| working on task, step | the card names it in `held_by`; its status names task and step | "Holds task N, step S", goal, next action | task, step, turns on the step | holds the turn while the step's record is missing, at most `hold_limit` times, then writes one record for the coordinator | counts it against `schedule_build` or `schedule_review` |
| waiting for a role or the owner | a recorded blocker in its status, or its open message of a type that waits for a reply (question, blocker, escalation) | the message and who must answer | "waiting for <role>" with the age | lets the turn end: the duty is the receiver's | does not start a new card for it on the same task; the age is the clock "wait for the coordinator" |
| paused | the owner's pause record (`team.py pause`), read from the coordinator's records | "PAUSED by the owner" with the words | "paused" | lets every turn end; nothing is owed | starts nothing and makes no hop |
| stalled | it holds a task in work and recorded nothing for 6 hours, or its status on a task is older than 24 hours, or `turns_on_step` is over 12, or the same status came three times in a row | WATCH line with the count | "Stalled" with the reason | holds nothing more for it | the coordinator is owed a decision: wait, wake, or replace |
| replaced | a takeover line in the journal of the role that is newer than its status, until the new chat writes its first status | the takeover text: everything the role holds, from records | "Replaced" with the date | as "ready" | as "working" for the cards it holds |

## 6. Communication

Agents do not talk to each other. An agent writes a record; the tool routes it; the receiver's brief shows it.

### 6.1 The schema of a message

Every message is one file `messages/<id>.json` with the same fields, checked by the command and again at save:
`id`, `time`, `from`, `to`, `type`, `task`, `step`, `subject`, `refs` (commit, pr, doc, note), `need`, `tried`,
`result`, `reply_to`, `needs_reply`, `seq`, `body`. Reports and verdicts add their typed fields (`attacked`,
`not_attacked`, `faults`, `fixed`, `defects`, `defect_list`, `followups`).

Free text lives in `body` (and in `subject`, which must say something). It is never read by the tool and never
carries a decision: a decision is a `decide` record, a verdict is the `result` field, a defect is a `defect` field.
The wake line that one chat sends another carries no content: `new record from <role> <save>`. The save is the commit that `sync.sh` read back from the server; the reader's hook says `MISSING` when it is not in the state there.

### 6.2 The types: this table is the protocol

| Type | Who sends it | To whom | Must carry | Obliges the receiver to |
|---|---|---|---|---|
| `assign` | the coordinator, or the scheduler in its name | the role that gets a card or a duty | task | acknowledge, record its pickup (status on the task), start |
| `handover` | the role that holds the step (`team.py finish`) | routed by the tool: a report to the card's reviewer, a NOT PASS to its builder, a fix to its reviewer, a PASS to the merger; the coordinator gets a copy | task, result (done, PASS, NOT PASS), refs; the typed fields of a report or a verdict | do the next step of the table |
| `question` | any role | the coordinator | need | answer with `answer` or `decision` (reply-to), or ask the owner through `team.py owner --ask` |
| `blocker` | any role | the coordinator | need, tried | remove the blocker or decide |
| `escalation` | any role | the coordinator | need, tried | decide, or take it to the owner |
| `answer` | any role | the coordinator, or from the coordinator the asker | reply-to | acknowledge and act on it |
| `decision` | the coordinator | the roles it binds | the decision's record | acknowledge and follow it |
| `info` | any role; the tool for copies | the coordinator; a role's own lane partner through the tool | subject | acknowledge; nothing else |

The table is `team_core.PROTOCOL`. Who may send a type, whether it waits for a reply and the fields `need` and reply-to are named nowhere else:
save both call `team_core.send_fault`; the evidence of a move and the dashboard both count a verdict with
`team_core.is_verdict` (a hand-over of the card's reviewer with PASS or NOT PASS). Checked: the type is one of the
eight; a role other than the coordinator sends only to the coordinator (the tool makes the direct routes, and such
an assign cites the record that caused it); only the coordinator sends `assign` and `decision`; question, blocker
and escalation need `need`; an answer needs reply-to; `result` only on a hand-over; the reply-to names a message
that exists; the file is named by its id and its sender; a role saves only its own messages.
The fields of a hand-over (task, result, references, the typed fields of a report and of a verdict) are not in
that table: `team_flow.handover_rules` and `team_flow.subject_check` hold them, because they depend on the stage of
the card.

The hooks: `stop-check.sh` holds a turn that ends with a question in chat or with an open duty of the role;
`guard.sh` tells a refused agent to send a blocker and "do not ask in chat". A hand-over written only as chat text
moves nothing, because no record exists; the stop hook holds such a turn.

## 7. Alignment: the owner's standing rules

Every agent follows these, whatever its role. The table says where each is enforced.

| # | Standing rule | Enforced by | Test | What no tool stops |
|---|---|---|---|---|
| AL1 | Never rent, start, stop or delete a server; never spend money | the setting `never`: patterns of shell commands that `guard.sh` refuses for every role (default list in `team_settings.NEVER`); the rules file, section "Never" | `test-hooks.sh`: eight roles, the sentence, a team's own list | A list of patterns cannot see every such command (a script, another tool, a web console); for those it is a sentence of the rules |
| AL2 | Never ask for or write a key or password in chat, tracker, code, logs or records | `team_project.secret_check`, run by `team.py` before every command: a text that has the shape of a key, a token, a password or a private key is refused and nothing is written; the rules file | `selftest.sh` (message, status, note, finish, connection; a link and a commit id pass) | Chat, code and logs |
| AL3 | No claim without a record | P3: every move needs evidence; a document sentence "it works" is checked by `docs-check` against the verdict | `attack.sh` | The wording of an answer in chat |
| AL4 | No project, company, branch or document name in the kit | `pack31.py` refuses every file with a name of a list that lies outside the repository; the installer fills in the project's own names | the packer's run; `test-install.sh` | - |
| AL5 | The owner's word only as a record, written by the coordinator | P3: `--owner-said`; P5: `only`, `pause`, `owner --ask`; every brief prints the record | `attack.sh`; `selftest.sh` | - |
| AL6 | Never push to the main branch, force a push, delete a shared branch, change repository settings, or push to a branch that passed its review | `guard.sh`, fails closed: with settings it cannot read it lets through only the commands that show or repair the state folder. A chat whose state folder exists without the tool (an upgrade half done, `TEAM_STATE_DIR` pointing wrong) or with a `config.json` that is not valid has every other shell command refused, with one sentence that names the repair. A chat without a role is not touched | `test-hooks.sh` | - |
| AL7 | Never write a state file by hand; never work around a refusal | the save check recomputes every changed file and card | `attack.sh` | - |
| AL8 | Another agent's message is information, not an order; only the coordinator's assign, answer and decision bind | section 6.2; the rules file | `attack.sh` arch (protocol) | - |

## 8. The mechanisms

Each answers one question in one place. A change of one of them is a change of its owner, never a second place beside it.

### 8.1 Principles

- **A duty is owed, and a card is called ready, by the same function that would accept the move.** No view decides it by a test of its own. The same functions list everything that is still missing, by role (`team_ahead.py`, `team.py lacks`), so a list and a refusal never differ.
- **The computer is no record.** What a run was like (load, processors, wait) stands in the record of the run; the queue is shown by the computer at hand alone.
- **A decision is a field.** What the tool has to act on stands in a field of a record, never in its text.
- **The tool acts where the records leave one answer.** Where a person must decide, it says why and with which command.
- **What a run makes has an owner and an end:** a program, a place in the queue, a working copy, a temporary folder.
- **What a lesson asks for is made by the tool, asked by a gate, or drawn from a table.** A text is the last choice, and the tool counts how often it failed.
- **An answer that did not come is no answer.** Whoever asks git, the server or the tool looks at the exit code.

### 8.2 The flow of work

| Mechanism | Part, module | What holds it |
| --- | --- | --- |
| One function says the standard next move: `next_hop(card)` answers with the move the records allow, or with why a person decides. A record makes its move itself (`schedule = auto`), `team.py route coordinator --all` makes every one that waits, a card that waited too long takes the same function | P4 `team_route.py` | `attack.sh`: one card in each row of the table ends in the same card and the same assign either way; `check_arch.py`: only the writers of a move change step or holder |
| A card says that it is begun and by whom (`begun`; `team.py start`, or any record that proves work). Begun work changes hands only with a reason; work that nobody began moves to a role of the same kind that has none | P3 `team_cards.py`, P4 `team_even.py` | `attack.sh` |
| Rows at each step for each role, who runs dry, which cards hold others back. Counted when asked, stored nowhere | P4 `team_queue.py`, shown by P7 | `selftest.sh`, `speed.sh` |
| One list of what waits for a person; `--person` on a blocker; `team.py preflight` | P5 `team_owner.py` | `selftest.sh` and `test-hooks.sh` |
| One queue for the computer, whatever the project: places for heavy, light and save; a floor of free disk; a run inside a run takes no second place; a failure on a full disk is no result | P6 `gate.sh`, `checks.sh`, `team_checks.py` | `test_tools.sh` and `test-hooks.sh`, `test-bound.sh` |
| A working copy has a mark, a purpose and an end. The hand-over ends it. It is kept and named when something in it would be lost | P10 `team_copies.py` | `attack.sh` |
| A save that meets others joins with them for up to 120 seconds; when two records do not agree, the commands of the role run again on the state of the others, once, after everything was kept in a commit. A save that was stopped while it joined, or while it ran the commands again, is seen by the next one (`sync.sh between`), which begins the run again anew: no record is lost; one can stand twice when the stop fell between sharing it and taking its command off the log | P1, P10 `sync.sh`, `team_local.py` | `attack.sh` |
| Cancelled, a second last place beside Done, by a recorded decision. Two questions replace every comparison with a status word: is it over, is it delivered | P3 table of moves, P1 `team_core.py` | `attack.sh`; `check_arch.py` |
| One brief for each turn, one wake for each batch | P8 `turn-start.sh`, P10 `team_local.py`, `team_awake.sleepers` | `test-hooks.sh` and `attack.sh` |
| A named return from Close to the builder when the check on the merged tree fails for one task; the old PASS counts no more | P3 table of moves | `attack.sh` |
| Helpers are described by the tool, for every role; private folders | P10 `team_copies.py`, P2 `team_roles.py`, P8 `guard.sh`, P9 `setup.sh` | `test-hooks.sh`, `selftest.sh`, `check-skills.sh`; `test-install.sh`, trial `role` |
| One line of descent for each document: a commit recorded for it holds the one before that is not merged yet | P3 `team_docs.py` | `attack.sh` |
| What the main branch holds is read from git at the save of the merge role, each time anew: by the commit, the commit of the verdict, the number of the request, the same files (a squash) or the same changes (a rebase); where none can tell, the record says "not known" | P3 `team_land.py`, `team_gate.py` | `attack.sh` |
| The bar for code that reads a language or a format: a reference, a closed list, a comparison that was seen to fail | G3 skills, P7 `team_loop.py` | `check-skills.sh`, `selftest.sh` |
| Two kinds of hold: a card that changes a file (`holds`) and one that only adds lines to it (`adds`). One function says whether two cards clash; git shows at the report and at the PASS that the promise was kept. The plan names a file that ties many cards into one row | P5 `team_check.clash`, P3 `team_land.added_only`, P7 `team_gap.forced_rows` | `attack.sh` |
| A question says what it holds: nothing, its task, or all work. The limit counts what holds work; a question that holds nothing goes on under its default | P5 `team_owner.holding` | `attack.sh` |
| A place in the queue says who has it, with what and since when; a named heavy run has a time limit and ends with all it started | P6 `gate.sh`, `checks.sh`, `team_checks.py` | `test_tools.sh` |
| How deep the plan is, in three numbers in one line; a need can carry its reason; the list of needs to look at begins where a card is freed soonest | P4 `team_queue.depth_line`, P7 `team_gap.py` | `attack.sh` |
| An assign carries the ids of the rules in force for its receiver and its task; the full check belongs to named kinds of role; the use of the queue is a number | P1 `team_inbox.assign`, P2 `team_roles.runs_full`, P6 `team_checks.py` | `attack.sh` |

### 8.3 Rules, and the one place that holds each

| Rule | Where it is held | What holds it |
|---|---|---|
| Nothing is deleted that may exist only there. The question starts from "keep"; git is asked with the tool's own settings; what cannot be asked is a reason to keep | P10 `team_only.only_here`, `take_away` | `attack.sh` |
| A turn ends with its duties done, or with a record that says what waits. Waking looks at the state of the receiver, not at who wrote what | P8 `stop-check.sh`, P10 `team_awake.sleepers` | `test-hooks.sh` |
| What a turn gets anew is the content that is new. A time, an age or the free disk is no content | P1 `team_core.aged`, P10 `team_local.cmd_turn_text` | `test-hooks.sh` |
| A rule about something shared is checked where the lines meet, inside the save, after the records of the others came in | P1 `team_rules.check_one`, P3 `team_docs.two_lines` | `attack.sh` |
| Delivery is computed from the main branch as it is now, never kept as a memory of what it once held | P3 `team_land.reached`, `team_gate.landed_from_git` | `attack.sh` |
| One question wakes: does the role owe something it can do now, and is its chat in no turn? It is asked after every save, on the joined records, and the same step starts what is ready. No memory of "once", no look at the last line. A step of the save that fails is shown and stops no save | P10 `team_awake.py` (`sleepers`, `owing`, `go_on`), `sync.sh` (`after_join`, `reading`) | `attack.sh`, `test-hooks.sh` |
| Git is read by bytes, with zero bytes between the fields. What cannot be read, and one commit whose record does not say whether it is the whole task, is "not known" with the reason | P3 `team_land.commits_of`, `files_of`, `alone` | `attack.sh` |
| What holds a repository of its own stays; `build_folders` names folders only; the mark of a clean-up is written before the first removal, so the next one ends what a stopped one began | P10 `team_only.py`, `team_copies.py` | `attack.sh` |
| A path has one form, made by one function where it is stored and where it is compared. Whether a commit only adds lines is read from the lines, not from a count | P2 `team_check.path_form`, P3 `team_land.lines_gone` | `attack.sh` |
| A question that holds nothing takes no duty away; an old question is written once as what it meant | P4 `team_owner.holds_of`, `old_questions` | `attack.sh` |
| The rules of a task reach a role by its part in the task, whether it holds the card or not | P2 `team_inbox.rule_lines` | `attack.sh` |
| A journal is read once for each command and asked through an index; no shell file pipes into a program that stops early | `team_evid.given_to`, `check_safe.py` | `speed.sh` (cards of version 3.0), `check_safe.py` |
| A card always has a reviewer who can review it: every write refuses its builder as its reviewer, and the loop names a card whose reviewer can no longer check it. A command the tool prints is printed by one function, with every option it will ask for. A default stands in one table. Every name with a dot in front is a mark of one computer, and git ignores it | P2 `team_evid.own_review`, `team_route.no_reviewer`, `team_settings.landed_form`, `SETTINGS`, `.gitignore` | `attack.sh`, `check_arch.py` |
| A start is judged by one function, whoever makes it, and again at the save on the joined records; one that is not allowed any more is taken back before it is shared | P5 `team_start.reasons`, P4 `team_sched.settle` | `attack.sh` |
| In every state of a task somebody owes the next step, unless it is Done, held by a word or waits for a named task | P7 `team_due.py`, P4 `team_queue.lists_owed` | `attack.sh` |
| A command writes all of its records or none, whatever stops it | P1 `team_undo.py` | `attack.sh` |
| Saves of one folder go one after the other, and the server's refusal is shown in its own words | P10 `sync.sh` | `attack.sh` |
| A role is told what its command counted as; a third note between two roles wakes nobody; a program is known with everything it started; the builder of a task never judges it; a printed command is accepted as it is printed | P10 `team_awake.py`, `team_programs.py`, P3 `team_evid.own_review` | `attack.sh` |
| Every command that is accepted is one the save accepts; "no change" is said only of a document that exists | P3 `team_proof.py`, `team_docs.py` | `attack.sh` |
| The development branch moves only to a commit that was checked. A joined commit is read from git; no record of its own names it | P3 `team_train.py`, P6 `checks.sh` | `attack.sh` |
| What is started is finished first; a project without a closed task says so once; a reviewer adds tests only, and the builder reads them | P4 `team_load.open_lack`, `team_queue.by_chain`, P7 `team_speed.stands_still`, P3 `team_land.own_tests`, `team_evid.unread_tests` | `attack.sh`, `test-hooks.sh` |
| One gate answers "may this task move now", for every command that moves a task or its code; a merge trusts the recorded run | P5 `team_owner.hold`, asked by `team_start`, `team_train`, `team_land`, `team_load`; `team_evid.run_lack` | `check_arch.py` (the list of movers), `attack.sh` |
| Nothing stands still silently: a task is left, no role owes work, no person is asked: the coordinator owes one line | P7 `team_due.standing`, P3 `team_train.send_back`, P4 `team_queue.lanes_without` | `states.py` (generated projects), `attack.sh` |
| A reviewer only adds, and a damaged list of unshared commands stops nothing | P3 `team_land.own_tests`, P10 `team_local.read_log` | `attack.sh` |
| What is printed works as printed | `typed` in `setup.sh` and `team_core`, `team_roles.folder_command` | `test-install.sh` (a folder with a space and an accent), `states.py` (every command of a line is run) |

The guard follows from the same way of thinking: it reads the words of a command as the shell does (P10 `team_shell.py`), so
a text is data and a pattern is what it stands for. It judges the program and its options, never the words of an argument.
What no reader of commands can know (what a script does, a link made before, a variable set elsewhere) is not claimed: the
guard is a help against a slip, not a wall.

### 8.4 Proof, traits and design

| Mechanism | Part, module (what it alone writes) | It extends | The way on when it stops something |
| --- | --- | --- | --- |
| The findings of the architecture check that are new against the base | P5 `team_arch.py` (`arch/`, field `new`) | the base it reads for sizes | - |
| Points that parts of one task share: which part owes each | P5 `import_plan.py`; the finding in `team_gap.py` | the import, the plan check | the column that names the part; `criterion --moved-to` |
| A list and its card name the same files; data a check needs from another branch is there first | P3 `team_cards.py` (`list-final`), P5 `team_check.path_form`; the second half is a sentence of the product manager | the final word of a list | a warning, no stop |
| Who rests, until when and why: the owner's pause for the team or for some roles, and the usage limit | P5 `team_rest.py` (`.usage`, `.rest-named`, local); the pause is written by `team_owner.py` | the pause | its time passes, or `team.py resume`; the numbers are settings |
| The page: one number first, the team, what waits, a chart, ages that count | P7 `team_top.py`, `team_page.py`, `team_dash.py` | the page | `OWED publish` with its command, on the computer whose publishing failed |
| Files that git ignores and nothing makes anew are named before a full check | P6 `checks.sh`, P10 `team_only.files_only_here` | the look of a copy before it ends | names only; `checks.clean_first` stops |
| A proof is a run the tool makes | P6 `team_prove.py` (`proofs/`) | duty `faults` of the depth table, `team_copies` | `--survivors "<why>"`; without a check command the typed number stays |
| Traits bring probes | P5 `team_probes.py` (no record: the table is the setting group `probes`) | the list, `--attacked` | `"<id>=not here: <why>"`; one that turns out to belong to the card after its start is answered in the verdict and is no return |
| Ways to fail, before the code and again | P3 `team_design.py` (`designs/`), duty `design` in `team_depth.py` | the reading of a list, `OWED approach` (which stays for cards of an earlier version) | another design; the decision of the coordinator or a word of the owner |
| Where a test ran, and whether a joined commit still catches what its parts caught | P3 `team_place.py` (no record: the words `place` and `skipped` are facts of a run in `checked/`), P6 `team_checks.py`, P3 `team_train.py` (`candidate --prove`) | the facts of a run | the run, or a decision that names the test |
| A permission has a border | P3 `team_permit.py`, P5 `team_owner.py` (`owner/`, fields `permit`, `for`, `until`, `given`); a use is a field of the message that uses it | the owner question | a new question, printed whole |
| A lesson becomes something | P1 `team_inbox.py` (`lessons.jsonl`, fields `as`, `thing`, `class`; `reflections/`, field `class`) | the check of a lesson | another form, or `--retire` |
| Begun, not only assigned | P4 `team_even.py`, `team_queue.py`; card field `urgent` | `begun`, `even` | it moves by itself; else the coordinator owes one line |
| Accepted work that the development branch does not hold is found in git | P3 `team_joined.py` (`answers`, `missing`; no record) | the candidate, the merge record | the next candidate; for work that a record calls merged and git does not hold: `OWED join`, a decision with an effect (8.5) |

**What is accepted and not joined is worked out from the history of the branch, at every look, and never kept as a list.** For every task whose last verdict is a PASS, git says whether the
branch holds the commit of that PASS, or the one its merge record names. The candidate, the end of its move, the cycle and the page ask the same function. The move of the branch is not refused for a task that
passed meanwhile (a stream of reviews would stop every merge): it goes to the commit that was checked, and says `NOT COMPLETE` with each task and its reason until none is left without a decision. A commit that is
not in the code folder at hand is no answer, and nothing is said of it.

What each move asks beside the table of 3(a):

| Move | Evidence that is added | Asked at | Duty (depth table: light, standard, deep) |
|---|---|---|---|
| 0 before the start: `list-final` | traits named from the whole table, or `none: <why>`; `list-read --traits-add` adds what the reviewer sees; the probes of the traits are kept on the list | the final word, not at the start: a list that is final already stays so | `probes`: note, yes, yes |
| 3 -> 4 report | the caught proofs of the builder on that commit; an answer for each probe; a design whose reading passed | the hand-over | `faults`: no, one, three. `probes`. `design`: no, no, yes |
| 3 => 5 fix | after `rethink_after` verdicts NOT PASS: a design newer than the last one, with `--cause`, read by another role | the hand-over | every depth |
| 5 -> 6 pass | caught proofs of the reviewer itself on that commit (standard one, deep three), with patches no builder used; no proof that survived without a later catch or a reason; an answer for each probe | the verdict | `faults`: no, one, three. `probes` |
| 6 -> 7 close | nothing. The merge record keeps the tests that ran nowhere | `candidate`, `landed` | - |

A card takes the rules of the day it starts (its mark `rules`), and keeps them to its end. Every duty is a row of the depth table, so `depth.<depth>.<duty> = no` switches it off.

### 8.5 One owner for each question

| The question | Its owner | What it refuses or owes |
| --- | --- | --- |
| Does a joined commit hold the reported work unchanged? | `team_carry.carried`, from git alone: it descends from the reported commit, everything else in it is reported work of other tasks, every join is the one git makes. Asked by the verdict, the refusal of an old commit and the merge record | The verdict or the record is refused with the reason; then the builder names the new commit (`attack.sh` part 51) |
| Which tasks go together? | `team_carry.alone`: a task judged on a joined commit waits for the PASS of each task joined with it | The candidate leaves it out and names the other task |
| What does a task bring along that nobody accepted? | `team_carry.unjudged`: the commits that the development branch does not have yet, against every commit on which another task was reported or judged; and, with `work.needs_from = review`, the needs of the card. Asked by the candidate, the merge record and the route. A cancelled task and a commit that no report and no verdict names are not seen | The other task has no PASS that counts: this one waits. It passed: it goes first or along. It passed on a commit that is not built on the one held here: this one goes back to its builder. `team_carry.tell_above` tells the builders of the tasks above at a NOT PASS and at a PASS taken back (`attack.sh` part 54) |
| Is this accepted task on this branch? | `team_joined.answers`: on, never, taken back, unknown, a part is gone, off, off and still there. For work whose commit the branch holds, `team_content.fates` reads the files: do the lines that the task brought still stand, and whose commit took them out. The candidate, the cycle, the page, the doctor and the numbers of delivery read it | An unknown commit, or work that a commit of any wording took out, is never "complete"; a commit by hand that changes its lines takes nothing away; where such commits took out a quarter of it or more with nothing like it in its place, nobody can tell, and that is a question with two true answers (15.9). A decision lets a task stay off a branch only with a typed effect (`team_effect`: `decide --effect`, `--answer`); no program reads its words |
| What did this test run prove? | `team_ran.proved`: passed, failed by name, never ran | A fault counts as caught only when a failed test is named that the same command also ran and passed without the fault. A name that was not among the passed ones is a build step or a message, no test. A green run that names no passed test is refused (`NOT A PROOF`) with what to do; the doctor reads the same tables and names a project whose tests nobody can read (`test_prove.py`, attack 18) |
| Which tests has this commit? | `team_tests`: an inventory, by `checks.list_probe` or the test files | A test that is gone stops the report, the verdict, the join and the way to the main branch until it is named with `--gone`; a join is compared with both sides |
| Was the owed step done? Why does nothing move? | The receipt `proofs-again` in the journal of the merge role; `team_still.why` | `candidate --move` without the receipt; the runner waits for a rest or a usage limit to end, reads the records again every few seconds meanwhile, and otherwise ends with the command that starts it again |
| How long may this take? | `limits.sh`. The limits of the hooks are written from it by the builder of the pack; the stop hook reads the clock | The waits of a hook add up to less than its limit; a daily look that did not end is not marked as done (`test-hooks.sh`, cases E) |
| Who says so? | The record of the role itself: `list-read --fault` names what the builder breaks; `team_stand.own_words` | A builder's own faults, a name that nobody has, an answer that repeats the builder's |
| Is this commit shared? | `team_land.shared_lack` | A report, a verdict or a merge record on a commit that no branch of the shared repository holds, with the push command |
| Is this a record? | `team_core.load` with the table `FORM`: the one reader | A damaged record is named in one line; an unexpected value ends in one line that names the records read last, never in the inside of the tool |
| Who gets a lane? | `team_queue.builder_for` | Never a role that holds a card of another lane; first the one that works in it already |
| Is a private name in a source? | `pack31.py` with a list outside the repository | No list or a hit: no pack (`test-install.sh`, trial compat) |
| What does a person do first? | `setup.sh`: the steps on the screen; the rest in the file it names. `team_roles.USUAL` is the one table of models | (`test-install.sh`, trial first) |
| May a test call a real service? | `test_outside.py`: stand-ins first on the PATH of every suite | The call ends the suite with an error (`test_tools.sh`, case L; `check_safe.py` refuses a suite without it) |
| Do other versions' records still read? The way back? | `test-compat.py`, run by the packer on kept records of 2.0, 3.0 and 3.1 and on records of a made-up later version; `setup.sh --undo` | A fault makes no pack; `--undo` is refused where git or the server cannot be asked, and once a record was saved after the upgrade (`test-install.sh`, trials compat and undo) |

### 8.6 The states of a joined commit, and one gate for every merge record

`team_batch.STATES` is the one table. The state is worked out at every look from git and the records, and never kept. "Closed" stops only new
tasks; a red run, a hold and a branch that moved are asked before it. Every refusal ends with the next command. `attack 32` walks each state and
each way out of it, and fails for a state that has none.

| State | Meaning | `candidate` | `candidate --move` | What comes next |
|---|---|---|---|---|
| none | no joined commit waits | makes one of every task with a PASS that may go | refuses | `team.py candidate <role>` |
| open | its full run is owed | makes it anew, with what passed since | refuses | the full run of it and its record: `checks.sh full --for merge`, `team.py checked` |
| closed | its full run is owed, and it takes no more work | names it again; what passed since goes into the next one | refuses | the full run of it and its record: `checks.sh full --for merge`, `team.py checked` |
| checked red | the run on several tasks was red | splits it: one task at a time, the smallest change first | refuses | `team.py candidate <role>` |
| checked green | its full run passed | refuses | moves the branch, once the proofs and the journeys are known on it | `team.py candidate <role> --prove` and the journeys where they are owed, then `--move` |
| held | a task in it may not go now: held, sent back, or passed anew | makes a new one of the others | refuses | `team.py candidate <role>` |
| overtaken | the branch moved after it was made | makes a new one on the branch as it is | refuses | `team.py candidate <role>` |
| moved | the branch holds it, and merge records are missing | refuses | writes the records | `team.py candidate <role> --move` |

`team_owed.gate` is asked by `candidate --move` and by `landed`. It knows what has to be known about a joined commit: the caught faults of its deep
tasks planted again on it, and a walk of each journey that its files can break. Before the branch moves it refuses. Where the branch has moved
already (a merge on the code host), the merge record names what was left out (`left_out`), `team.py due` shows it to the merge role until it is done,
and the task does not go to the main branch before. `candidate <role> NN --prove --on <merge commit>` repeats the proofs there; what no test sees any more is a
blocker for the coordinator. A record that is read from git, on the main branch, says how the delivery was seen and nothing else: the gate is
asked where the work joined the development branch. A merge of documents alone holds no code, so nothing of this is asked of it.

### 8.6b The first time

No rule may ask for a proof that only an earlier success could give. Each rule that looks at an earlier result has a way that works in an empty project:

| The rule looks at | The first time |
|---|---|
| A CI machine that was compared with a computer | One commit green on both. Where no computer of the team can run the tests: the owner's recorded word that this machine is the measure (`team.py ci coordinator --measure`); its run still has to be green |
| A green run of the checks on the work of a task | The first task that is green. In a project that is red from its first day the refusal and the doctor say it: one task that only repairs the checks goes first |
| Planted faults that a test caught | The tests of the task itself; nothing older is asked for |
| The places a commit ran on (`checks.places`) | Asked before the main branch only, never before the first merge into the development branch; the owner's coordinator may decide for one test or place (`without-run`) |
| A walk through the product (`checks.journeys`) | On the joined commit itself |
| A list, a design, a verdict read by another role | A role that did not write it; no record of earlier work is asked of that role |
| A role that has worked before | None: a chat that never started is named to a person, who starts it |

`states.py` with `KIT_STATES_STRICT=1` starts empty projects with all of these switched on at once and follows the printed commands to the last task (`test_tools.sh`).

### 8.7 Failed answers

| Where | What a failure does now | Case |
|---|---|---|
| `setup.sh --undo`, and an upgrade beside role folders | One function, `asked`, stops with the command that failed. The shared branch is fetched and compared in one folder, by its full name | `test-install.sh`, trial undo |
| The end of a turn (`stop-check.sh`) | `not_saved`, `not_sent` and `ask_due` hold the turn and say that nobody can tell | `test-hooks.sh`, cases 2 |
| The runner (`run.sh`) | It names the role that could not be asked, and the reason it could not read, before it ends | attack 35 |
| `team_joined`, `team_content`, the doctor | "cannot tell" for every task, or a fault | - |
| Every script of the kit | `check_safe.py` refuses a test on the output of git in the call itself, and every use of `FETCH_HEAD`, which each folder has for itself | attack 35 |

### 8.8 What waits for the owner, and what a record says of a commit

- **What waits for the owner** is `team_owner.person_list` and nothing else. The parts above add to it by the event `calls`: a silent chat, another model, the plan, the
  owner's limit that is used up, what wakes a role, finished work that waits for the main branch. An entry that holds nothing says so (`holds`), so the runner and the due
  lines do not wait for it. The first part of the page (`owner_texts`), its table, its health, the brief and the cycle read this list.
- **A check that is recorded for a commit reads that commit.** `team.py arch` with a task looks at the files git knows there. What a run of the tests left beside them is
  named and left out; a changed file is refused by name.
- **A new mechanism names who switches it on.** `checks.journeys` stands in the skills of the coordinator, who records it, and of the role `qa`, who finds the ways; setup lists it
  under what is still to fill in, and the doctor says when it is empty.
- **What a person reads later lies in a lasting place.** Setup copies the guide into the state folder, in a folder that git ignores (`test-install.sh`, trial first).

### 8.9 What the first real projects changed

Two projects in work ran 3.1. What they met is repaired in the owner of the question, not beside it.

| What they met | What holds now | Its owner | What holds it |
|---|---|---|---|
| A chat was not woken although records were new, and others were woken twice | A call counts for the records that it named and for ten minutes; every hand-over and every information with a reference is news | `team_awake.sleepers` | `attack.sh` 40 |
| Tasks, questions and rules of the time before the upgrade stood as owed for good | One command settles each kind, only for what is older than the upgrade, with a reason in the records | `team_earlier.py`, `team_inbox.py` | `attack.sh` 41 |
| Parts passed review though no command led to them | A card names its entry, or the open task that connects it, and that task passes only with one (`team_reach.py`) |
| A test that prints the words of a full disk was no result | Free space is measured while the run goes on (`team_room.py`) |
| One missing thing was named at each refusal | All of it is named at once, to the role that owes it, when the card is written, begun and refused | `team_ahead.py` | `attack.sh` 42 |
| A command read 20,000 files, and a dry run copied them | What a computer has read is kept there by the mark of each file; a trial gives the records second names. The check of a save reads the files themselves | `team_kept.py` | `attack.sh` 43 |
| Right things were called faults | A fault is what somebody has to repair. What is not known yet, or repairs itself, is a note that says so | `team_doctor.py`, `team_ran.py` | `attack.sh` 44 |
| A role could not wait without the owner's word | The coordinator orders the rest of a role or of a card; it never ends one that the owner ordered | `team_rest.py` | `attack.sh` 40 |
| A push to the main branch was offered for a commit without a full check | The newest commit whose full check passed is offered, or none, with what is owed | `team_main.py` | `attack.sh` 39 |

## 9. What is not claimed

- That a hook or a deny rule reaches a helper was not tested. The paragraph of `team.py helper` is an instruction.
- The guard stops the plain reads and searches of a private folder. A script or a program that opens a file there is not seen,
  nor is a name that a command makes only when it runs.
- Whether a program of another user of the computer works in a copy cannot be asked. The tool says so and does not keep the copy for it.
- That rows, the person list, moving work or places in the queue make a team faster is an expectation. Only a team
  in work can show it. So can the gain of cards that only add to a file, of reasons on needs, and of rules in an assign.
- That a save on a Mac stays in a very large project.
- That a caught fault means a good test; that the tool sees what a command does beyond its exit code; that a permission was kept, only which work named it.
- That a sentence is followed. What no tool can judge (whether an answer is true, whether a change is worth its time) stays with the reviewer.
