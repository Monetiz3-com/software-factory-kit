# Team state

Structured records of the agent team. Written with `team.py`, saved with `sync.sh`.
`team.py --help` lists the commands; `team.py <command> --help` lists the options of one.

## What 3.1 changed

Every rule below is a check of the tool: a command that breaks it is answered with `REFUSED` and one sentence that says what to add.

| Command | New or changed in 3.1 |
|---|---|
| any command | `--dry-run` (anywhere on the line): every check runs in a copy of the state, nothing is written, and the last line says what it would write. |
| `send`, `finish` | `--subject` has three words or more. A hand-over or an info with `--ref pr=<n>` also carries `--ref commit=<sha>` (the head of the pull request, never the merge commit). |
| `send`, `finish` with `--result "NOT PASS"` | `--defects <N>` (1 or more). From round 2 of a task, N above the N of round 1 needs `--severe "<why>"`; any other new finding goes in `--followup "<text>"`, which writes the card `<task>-f<n>` for the coordinator. The tool gives the card back to its builder at step 3 and writes the builder's assign. |
| `send`, `finish` with `--result done` after a NOT PASS | `--fixed "1=<commit>,2=declined:<why>,..."`, one entry for each defect of the latest verdict. The tool gives the card to its reviewer at step 5 and writes the reviewer's assign. |
| `prove` | New. The tool plants a fault in a copy of the commit, runs the test without and with it, and writes `proofs/`. A first report asks one caught proof on a standard card and three on a deep one; the reviewer brings as many of its own to a PASS. |
| `send`, `finish`: the builder's first report (step 3) | An answer to each question of the card's traits (`--probe`); `--faults "planted=<n> caught=<n> chosen-by=<role>"` only where the project names no check command. Not asked on a card marked `--kind documents`. |
| `list-final`, `list-read` | `--traits` (or `"none: <why>"`) with the final word; `--traits-add` and `--fault` by the reviewer. |
| `design`, `design-read` | New. The ways to fail of a deep card, and of any card after `rethink_after` verdicts NOT PASS, with the reading by another role (`designs/`). |
| `owner` | `--permit`, `--for`, `--until`, `--given`, `--withdraw`: a permission with a border. `send` and `finish` name it with `--permit`. |
| `lesson` | `--as probe\|gate\|setting\|test\|text`, `--class`, `--instead-of`. |
| `card` | `--urgent "<why>"`. |
| `pause`, `resume` | `--roles` and `--until`. |
| `candidate` | `--prove`: the caught faults of deep tasks again on the joined commit. `--move` needs them, or `--without-proofs "<why>"`. |
| `decide` | `--effect <kind>=<what> --answer yes\|no`: only this lets something pass. |
| `finish` | `--gone "<test>=<why>"` for each test that the commit no longer has. |
| `still` | New. Why nothing can move, and when that ends. |
| `card` | `--uses "<thing>, <thing>"` or `--uses none` must be given before a task starts. A task starts only when every task it needs is Done. The product manager may set `--needs`, `--uses` and `--provides` on a card whose status is Specified. `--kind code\|documents` (coordinator). The card stores its `builder` when the coordinator gives it to a role at steps 1 to 3. `--status Closed` writes each document owner its assign. |
| `landed` | Refused while the pull request has moved to another commit than the one the points were verified on. |
| `lesson` | `--check "<path of the script or test>"` or `--check "none: <why>"` is required, and `--scope` says where the rule holds. |
| `cycle`, `due` | No `OWED lesson` and no `OWED documents`. A routed verdict or fix is the coordinator's copy: `OWED info`. `OWED approach` after 2 failed rounds. |
| `board`, `sync.sh` | `BOARD.md` and `board.json` are built on each computer and not saved. `DASHBOARD.html` (built by `team_dash.py` from the numbers of `team_facts.py`, with the one look of `team_page.py`) is saved only when something other than the time and the agents' lines changed. A lost push prints `Another agent saved first; trying again.` |

## The lifecycle: eight steps and one table of moves

Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify > 6 Close > 7 Refresh dashboard > 8 Select next work. `team.py moves` prints the table, which is in `team_life.py` and nowhere else: the card command, the hand-over, the save check, `doctor`, the dashboard and the scheduler all read it.

| Move | Evidence the tool asks for |
|---|---|
| Created to 2 Confirm pickup (the assign; it passes 1 Assign) | The card is complete: goal, acceptance list, reviewer, and the requirement and component where the project records them |
| 2 Confirm pickup to 3 Report | A record of the builder on the task: its own move (kept in its status), its status, a reflection, a message or the assign it acknowledged |
| 3 Report to 4 Settle | A hand-over of the card's builder with its evidence (the head commit). A hand-over of any other role is no report |
| 4 Settle to 5 Independently verify | The report; for the scheduler also no open question of the builder |
| 5 Independently verify to 6 Close | The last verdict is a PASS, and newer than the last return from step 6. A verdict is a hand-over of the card's reviewer with PASS or NOT PASS, on the commit the builder reported, with every point verified on it |
| 6 Close to 7 Refresh dashboard (status Closed) | Every point passed on one commit, and the record of the merge (`landed`) |
| 7 Refresh dashboard to 8 Select next work (status Done) | Every required document is recorded |
| Return: 5 to 3 (not pass) | The last verdict is a NOT PASS |
| Return: 3 to 5 (fix) | A NOT PASS, and the builder's hand-over after it |
| Return: 6 to 5 (late push) | A message of the builder or the coordinator after the PASS that names another commit than the verified one, with or without a pull request number |
| Return: 6 to 3 (merge fail) | A failed check that the merge role recorded for this task alone, after its last PASS. A run for several tasks is split first; a run that was no result is none |
| Return: 2 to Created (withdrawn) | Only the scheduler: two copies of the state each started a card for one builder, and the later start is over the limit |

Any other change of step is refused for every role. `team.py card coordinator NN --step "<step>" --owner-said "<the owner's words>"` is the only way around: only the coordinator, only with words that are not blank. The move is written to the coordinator's journal and copied to the card (`owner_moves`); `history` and the dashboard read it from the journal, and a card whose list differs from the journal is a fault.

What the lifecycle rests on, in one place (`team_proof.py`):

- **The journal of a role proves nothing.** Evidence is a record of the right author that this role's save could have written. The save check (`team.py check`, run by `sync.sh`) refuses a role that writes another role's files, and a record that names another author than the role whose file it is (message, reflection, acknowledgement, merge record, document record, verified point, journal line).
- **Every card is recomputed at each save and in `doctor`.** From the last saved card to the new one, each step must be a move of the table with its evidence in the records. For the step a card is at, the evidence of every step before it must exist. A move the scheduler made is accepted only if the same recomputation allows it. `doctor` prints `FAULT lifecycle broken: task N is at X, and its last recorded move ended at Y`, or names the evidence that is missing.
- **Status and step are one value.** Specified fits 1 Assign; In progress fits steps 1 to 5; In review fits 4 to 6; Closed fits 7; Done fits 8. Any other pair is refused. `team_merge.py` joins the pair from one side; after a pull that changed the state `sync.sh` runs `team.py check <role> --joined` on the joined result and shares nothing when it fails.
- **Evidence only at its step.** `verify` and a verdict at 5 Independently verify, by the card's reviewer; `landed` at 6 Close after a PASS; `doc` from 7 Refresh dashboard on. A new card is always Created; it may be incomplete while Created (the dashboard says "Created, incomplete: missing ...") and cannot leave Created until it is complete.
- **A baseline for older cards.** `team.py baseline coordinator` (setup runs it at install and at upgrade) writes one journal line per card with the step it is at. From then on a hand change to such a card is a fault. Without a baseline `doctor` prints `NOTE older history` and says to run it. A baseline line that names another step than the shared card is refused at the save.
- **Order.** Journal lines carry the time to the second (`at`) and a number per card (`n`); the check compares the card with the end of that chain.
- **One role per folder.** The stored `.role` wins; `TEAM_ROLE` that names another role is refused.
- **Names.** A task id is letters, digits, dot and dash, at most 32 characters, starting with a letter or digit. A commit is a hexadecimal id of 7 to 40 characters and two names are the same commit when one is the start of the other. A holder, reviewer or receiver is a role of the team: a standard role name, a configured role, or one that has a status.
- **Without a server** the check compares with the last commit `sync.sh` or setup made (kept in the git folder as `team-saved`), not with HEAD.

## The scheduler (setting `schedule`)

`auto` (a new install) or `coordinator` (after an upgrade, and when the setting is missing). Any other value is refused. With `auto` the tool makes these moves inside the command of the role that acted, and journals each with `by: scheduler`; that mark gives a move no right, because the check recomputes it like any other:

| When | The tool |
|---|---|
| a builder's first report, with no open question of that builder | passes Settle and gives the card to its reviewer with an `assign` that cites the report |
| a PASS | gives the card to the merger (the coordinator when the project has none) at 6 Close, with the merge duty. It merges nothing |
| the record of the merge (`landed`) | closes the card and sends each document owner its `assign` |
| the last document record | gives the card to the reviewer with an `assign` to check the documents; its hand-over makes the card Done |
| a card becomes Done | writes `unblocked/NN.json` with every card it unblocks and those that still wait, and starts the next ready card of each lane |
| a hand-over, a merge record, a document record, `resume`, `only`, the plan agreement, a `schedule` setting | starts the next ready card of each lane for a builder with room |

Limits: `schedule_build` (1) cards in build and `schedule_review` (2) in review for each builder, whole numbers from 1; never a card with `person_step`, never while paused, never an incomplete card, never a card in a circle of needs. `schedule_order.<lane>` pins the order of a lane. `team.py plan --next` prints what starts next and why each waiting card waits (need, circle, limit, person, pause, blocked, incomplete), a line `PAUSED ...` while the team is paused and `OVER THE LIMIT <builder> ...` for a builder with more cards in build than its limit; `doctor` has a fault for a circle and for a builder over its limit. Two copies of the state can each start a card for one builder: the next run on the joined state (every save after a pull) takes the later start back to Created, prints `WITHDRAWN ...` and sends the coordinator a message. Only a start the scheduler made and the builder has not picked up is taken back.

**The pause holds starts and routine moves.** While the team is paused the tool starts no card and hands no card on. A report, a verdict, a merge record and a document record are still accepted, so nothing in flight is lost: the card waits with the coordinator, and `resume` lists the cards that waited so the coordinator hands each on.

 `team.py schedule coordinator` runs the scheduler by hand. `landed` takes `--head <sha>` (the head that was merged), `--root <code folder>` and `--base <branch>`: a head that is not the verdict's commit is accepted only when both give the same tree on the base, and the second change to one component only when it holds the present base and was verified there. With a code folder (`--root`, or the project folder) both names are resolved there and the tree ids printed; a head the folder does not hold is refused unless it equals the verdict's commit exactly. Without one the names are compared and the record says `checked: names only`. `import_plan.py --update` changes only cards that are still Created.

## Who gets the card after a hand-over

With `schedule = coordinator`:

| Hand-over | The card goes to | The coordinator |
|---|---|---|
| plan (step 2), first report (step 3), PASS, acceptance, merge | the coordinator, who routes one step at a time | reads, acts, acknowledges |
| NOT PASS by the reviewer | the card's builder, step 3, with an assign that cites the verdict | acknowledges its copy; gives the card to another role to override |
| fix by the builder after a NOT PASS | the card's reviewer, step 5, with an assign that cites the fix | the same |

## Added in 3.1 after the first installs

| What | Rule |
|---|---|
| The owner's limit | With `team.py only`, nothing is owed for a task outside the limit and what it needs: no route, plan, approach or unblock line. Their plan findings are one `PLAN` line. The agreement to the plan holds for the limit it was given under; lift the limit and the plan is agreed again. The stop hook holds a turn once for the same unchanged reason |
| Code host | A settings file without `host` reads as `unknown` and counts as a code host: the approval of the second account is required. `team.py project coordinator --host <host>` records it |
| Tracker | Setting `tracker`: `issues` or `none` (the default). With `none`, plans, reports and verdicts are notes on the card (`team.py note`), cited with `--ref note=<id>`, and no line asks for an issue |
| Plan import | `import_plan.py` reads one file (CSV, markdown table, JSON, YAML) or a folder with one file for each task. The setting `import_fields.<field>` adds your own names for a field (`--key import_fields.goal --value "purpose|why"`). An unknown field is kept on the card under `extra` (`team.py history NN` shows it). The last line counts tasks, fields mapped, fields kept, lines not read. It refuses only when no task id is found |

| Without a code host | `finish --body-file <file>` carries the report or verdict, and `history NN` prints it. `landed` needs no `--pr`. `approval` is refused as not needed. The owed lines name the branch, not a pull request |
| Plan import, more | Several files or a pattern; `--strict` refuses unknown fields; `--update` changes named fields of cards that exist; a requirement that is only named is recorded with the task's title for the product manager |
| Pause | `team.py pause coordinator --owner-said "..."`: nothing is due for any role and no task starts until `team.py resume coordinator --owner-said "..."`. `cycle`, `due` and `brief` print one `PAUSED` line |
| Runner | `run.sh <team folder> <most turns> <most USD>` starts one turn for each role with something due; it stops at a limit; where nothing moves in two rounds it waits for a rest or a usage limit that ends by itself, and ends where a person is needed, with what that person does. The setting `wait_seconds` lets the stop hook wait and start the next turn. Both are off by default |
| Size rule | Settings `size.limit` (400), `size.include`, `size.exclude`, `size.grace`. A file already over the limit on the development branch is a fault only when it grew; otherwise `team.py arch` prints it as `ARCH OLD` |
| Components | Worked out from the paths a card holds; `--components` overrides. A card outside every component is a `WARNING`, not a refusal |
| Rules file, documents | The setting `rules` names the file with the team rules (default `CLAUDE.md`); `docs` maps each document's purpose to its path. Setup fills both into the instruction files |

| Many cards | `team.py cards <role> --from <file>` sets fields of many cards from a CSV or JSON file: one journal line, and one wrong line refuses the whole file. `team.py requirement product-manager --from <file>` records many requirements |
| Plan report | `team.py plan` prints what blocks a start first and one line for the same finding on many tasks; `--all` names every task, `--json` prints data. Cards with fewer needs than their row of the imported plan file are one finding |
| Models | `team.py model <role> --seen <model>` is written by the session-start hook. A line on the list `WAITS FOR A PERSON` appears only when the seen model differs from the configured one. `team.py preflight <role>` prints the commands the chat will need; `--done` records in the same file that they were run |
| Preflight | `team.py doctor [<role>] [--code <code folder>]`: one line for each thing an install needs; exit 3 with a `FAULT` line for each fault. The setting `wake` (`runner` or `person`) says how roles are woken without `wait_seconds` |
| Saves at the same time | `sync.sh` joins two versions of a record file when both only added entries. It stops only when both wrote the same entry differently, and names the entry. Two changes to one task card are joined field by field; one field set to two values stops the save, which names the field and both values |
| Speed | `speed.sh` builds 1,700 cards and 3,000 messages in a temporary folder and fails when a read command takes a second or prints too much, or when a save takes more than 3 seconds or asks the server more than twice |
| Standstill | `states.py [how many] [first number]` makes small projects from numbers (builders, lanes, needs, limits, blocks, questions differ), lets each role do only what its due lines print, and fails when a task is left and nobody owes or is asked anything, or when a printed command is refused |
| Old tool files | `CHECKSUMS` lists the tool files of each version. At an upgrade a file your project changed is kept in `archive/tool-<version>/` |

## A state from before 3.1

Nothing has to be changed by hand.

- A card made before 3.1 has no entry for `uses` and starts as before. Only cards made with 3.1 need `--uses`.
- A card started before 3.1 stores no builder: its first report needs no `--faults`, and a NOT PASS finds its builder in the journal.
- A verdict from before 3.1 has no defect count: the fix after it needs no `--fixed`, and it does not close the list.
- Records without a commit reference still load; the moved-head check looks only at records that name one.
- A task that was Closed before the upgrade and still lacks document records gets no new assign; its owners still see it in `team.py due <role>`.
- A copy that still tracks `BOARD.md` and `board.json` stops tracking them at its next save.
- A card moved before the table of moves existed stays where it is. The upgrade records where each card is (`team.py baseline coordinator`); from there it moves by the table, and a hand change is a fault. A card that is Closed with its step number still at 6 is at the step Refresh dashboard and becomes Done at step 8.
- The setting `schedule` is `coordinator` after an upgrade: nothing is scheduled by the tool until the coordinator records `auto`.

## The parts of the tool

`ARCHITECTURE.md` in the kit names the ten core parts, the module that owns each, the kinds of record each module writes, the seven states of an agent and the table of message types. `python3 check_arch.py` reads the code against it: no circle of imports, one writer for each kind of record, one table of settings (`team.py settings`), no kind of role read from a name, no swallowed error, every module under 400 lines. `attack.sh` runs it and breaks each rule once.

`python3 check_safe.py <script or folder>...` reads the shell scripts against the removal rules: `set -u` in every script; a folder is removed only by the function `clean`, which removes a folder that `mktemp` made and refuses every other name; no exit trap removes by itself. `attack.sh`, `test-hooks.sh` and the installer's trials run it.
