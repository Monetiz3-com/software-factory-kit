# How a task moves

This file is written by the tool (`team.py moves --doc`) from its own table of moves. Do not change it by hand: change the table and build it again.

## The steps and the moves

```
  Created -> 1 Assign -> 2 Confirm pickup -> 3 Report -> 4 Settle -> 5 Independently verify -> 6 Close -> 7 Refresh dashboard -> 8 Select next work
  Created -> 2 Confirm pickup   [assign] needs: the card is complete (goal, requirement, component, reviewer; an acceptance list that passed its check, is called final and was read by the reviewer) and every need is Done
  2 Confirm pickup -> 3 Report   [pickup] needs: a record of the builder itself on this task: its status, its note of the step or its acknowledged assign
  3 Report -> 4 Settle   [report] needs: the builder's hand-over with the head commit (or the text of the report), the results of the checks, what it attacked and did not attack (--attacked, --not-attacked), an answer to each question of the card (--probe) and, as its depth asks, faults that team.py prove planted and a test caught, and a design another role has read
  4 Settle -> 5 Independently verify   [settle] needs: the report is there, the card names a reviewer and every numbered question of the report has a decision (--settled); the tool makes this move only when no question message of the builder on the task is unanswered
  5 Independently verify -> 6 Close   [pass] needs: a verdict PASS of the card's reviewer, with caught proofs of its own as the depth asks (team.py prove) and an answer to each question of the card (--probe); where the project names a full check, one recorded pass of it on the tree of that commit, by any role, once (team.py checked; with checks.full_at = train a pass of the quick check, and the full one on the joined commit)
  6 Close -> 7 Refresh dashboard   [close] needs: a PASS on one commit, the record of the merge of that task (team.py landed), every task of --passes-after Done, and tests the reviewer wrote itself read by the builder; where the base moved and the project names a full check, one recorded pass of it on the merged tree
  7 Refresh dashboard -> 8 Select next work   [done] needs: every required document is recorded, the documents are checked by a role that did not write them (team.py docs-check), and then each commit a document was updated at is merged (the code's merge, or team.py landed ... --for documents); the tool rebuilds the dashboard and runs the scheduler
  5 Independently verify => 3 Report   [return: not pass] needs: a verdict NOT PASS of the card's reviewer
  3 Report => 5 Independently verify   [return: fix] needs: the builder's hand-over after a NOT PASS, which answers every defect (--fixed); Settle is passed because the defect list is closed
  6 Close => 5 Independently verify   [return: late push] needs: a report of the builder that names another commit than the one the PASS stands on, or the PASS taken back before its merge
  6 Close => 3 Report   [return: merge fail] needs: a failed check that the merge role recorded for this task alone, after the last PASS (team.py checked; a batch that failed is split first, a void run says nothing)
  2 Confirm pickup => Created   [return: withdrawn] needs: a start that the state does not allow once the records of the others are joined (a word of the owner, a need, a limit, a list that changed), before it is shared; or a limit that was lowered before the builder began
  any place before the merge => Cancelled   [cancel] needs: a recorded decision that names the task (D<n>), no merge record of it, no open card that needs it or passes after it; a requirement loses its last card only by a decision of the owner (--by owner)
```

Any other change of step is refused for every role. The evidence of a move is a record of the role that owns the step. The only way around is the owner's word, which only the coordinator records (`--owner-said`).

## Each move

| From | To | Name | Who makes it | Command | The scheduler (`schedule = auto`) |
|---|---|---|---|---|---|
| Created | 2 Confirm pickup | assign | coordinator | team.py card coordinator NN --status "In progress" --held-by <builder> (the card itself: team.py card coordinator NN --title ... ; team.py criterion product-manager NN --id A1 --text ...) | starts the next ready card of each lane for a builder with room, with the assign |
| 2 Confirm pickup | 3 Report | pickup | builder | team.py start <builder> NN | nothing: the pickup is the builder's own record |
| 3 Report | 4 Settle | report | builder | team.py finish <builder> --task NN --result done --ref commit=<head> --attacked ... --not-attacked ... --probe ... | passes Settle and gives the card to its reviewer |
| 4 Settle | 5 Independently verify | settle | product manager, coordinator | team.py finish product-manager --task NN --result done --settled "1=<decision>,2=..." ... | made with the report when it has no open question, else with the last decision |
| 5 Independently verify | 6 Close | pass | reviewer | team.py verify <reviewer> NN --id A1 --passes yes/no ... ; team.py finish <reviewer> --task NN --result PASS ... , or --result "NOT PASS" --defect "<class>: ..." --follow-up ... | a PASS gives the card to the merger; a NOT PASS gives it back to its builder |
| 6 Close | 7 Refresh dashboard | close | merger (the coordinator when the project has none) | team.py landed <role> NN --branch <branch> --commit <id> --head <id> | the merge record closes the card and sends each document owner its duty |
| 7 Refresh dashboard | 8 Select next work | done | document owners, then the reviewer | team.py doc <role> NN --file <document> --state updated/no-change ... ; team.py docs-check <reviewer> NN --evidence ... | the last document record asks the reviewer to check them; its hand-over makes the card Done |
| 5 Independently verify | 3 Report | not pass | reviewer | team.py finish <reviewer> --task NN --result "NOT PASS" --defect "<class>: ..." | gives the card back to its builder |
| 3 Report | 5 Independently verify | fix | builder | team.py finish <builder> --task NN --result done --ref commit=<head> --fixed ... | gives the card to its reviewer again |
| 6 Close | 5 Independently verify | late push | builder, or the reviewer | team.py finish <builder> --task NN --result done --ref commit=<new head> ... ; team.py retract <reviewer> NN --reason "..." | gives the card back to its reviewer |
| 6 Close | 3 Report | merge fail | merger (the coordinator when the project has none) | team.py checked <role> NN --commit <id> --result fail --command ... --minutes N --body "<its last lines>" | gives the card back to its builder with the command, the load, the minutes and the last lines of that run |
| 2 Confirm pickup | Created | withdrawn | scheduler | no command: the tool makes it at a sync | takes the later start back |
| any place before the merge | Cancelled | cancel | coordinator | team.py decide coordinator --task NN ... ; team.py card coordinator NN --status Cancelled --decision D<n> | nothing: it is a decision |

## Each step

| Step | Who acts | Command | Evidence to leave the step | The scheduler (`schedule = auto`) | Goes to the coordinator | Goes to the owner |
|---|---|---|---|---|---|---|
| Created | coordinator | team.py card coordinator NN --status "In progress" --held-by <builder> (the card itself: team.py card coordinator NN --title ... ; team.py criterion product-manager NN --id A1 --text ...) | the card is complete (goal, requirement, component, reviewer; an acceptance list that passed its check, is called final and was read by the reviewer) and every need is Done | starts the next ready card of each lane for a builder with room, with the assign | an incomplete card; a need that is not real | the goal and the plan, once |
| 1 Assign | coordinator | team.py card coordinator NN --status "In progress" --held-by <builder> | the card has a builder | the same start, with the assign | a start a rule refuses (NOT SCHEDULED) | nothing |
| 2 Confirm pickup | builder | team.py start <builder> NN | a record of the builder itself on this task: its status, its note of the step or its acknowledged assign | nothing: the pickup is the builder's own record | a question or a blocker of the builder | nothing |
| 3 Report | builder | team.py finish <builder> --task NN --result done --ref commit=<head> --attacked ... --not-attacked ... --probe ... | the builder's hand-over with the head commit (or the text of the report), the results of the checks, what it attacked and did not attack (--attacked, --not-attacked), an answer to each question of the card (--probe) and, as its depth asks, faults that team.py prove planted and a test caught, and a design another role has read | passes Settle and gives the card to its reviewer | a report whose builder has an open question | nothing |
| 4 Settle | product manager, coordinator | team.py finish product-manager --task NN --result done --settled "1=<decision>,2=..." ... | the report is there, the card names a reviewer and every numbered question of the report has a decision (--settled); the tool makes this move only when no question message of the builder on the task is unanswered | made with the report when it has no open question, else with the last decision | every open question | a question only the owner can answer (team.py owner coordinator --ask ...) |
| 5 Independently verify | reviewer | team.py verify <reviewer> NN --id A1 --passes yes/no ... ; team.py finish <reviewer> --task NN --result PASS ... , or --result "NOT PASS" --defect "<class>: ..." --follow-up ... | a verdict PASS of the card's reviewer, with caught proofs of its own as the depth asks (team.py prove) and an answer to each question of the card (--probe); where the project names a full check, one recorded pass of it on the tree of that commit, by any role, once (team.py checked; with checks.full_at = train a pass of the quick check, and the full one on the joined commit) | a PASS gives the card to the merger; a NOT PASS gives it back to its builder | a copy of the verdict | nothing |
| 6 Close | merger (the coordinator when the project has none) | team.py landed <role> NN --branch <branch> --commit <id> --head <id> | a PASS on one commit, the record of the merge of that task (team.py landed), every task of --passes-after Done, and tests the reviewer wrote itself read by the builder; where the base moved and the project names a full check, one recorded pass of it on the merged tree | the merge record closes the card and sends each document owner its duty | a task that needs a person; a head that is not the verdict's commit | the merge into the main branch |
| 7 Refresh dashboard | document owners, then the reviewer | team.py doc <role> NN --file <document> --state updated/no-change ... ; team.py docs-check <reviewer> NN --evidence ... | every required document is recorded, the documents are checked by a role that did not write them (team.py docs-check), and then each commit a document was updated at is merged (the code's merge, or team.py landed ... --for documents); the tool rebuilds the dashboard and runs the scheduler | the last document record asks the reviewer to check them; its hand-over makes the card Done | documents that stay owed | nothing |
| 8 Select next work | nobody: the task is Done | none | the last step: the task is Done | names what the task unblocks, closes what waited for it, starts the next cards | nothing | the goal when every task is Done |

## Two kinds of need

`--needs`: the other task must be Done before this one STARTS. `--passes-after`: this task may start now, on an agreed interface, and cannot be CLOSED before the other is Done.

## The two side flows

**Follow-up card.** A finding that is no defect of a class (`acceptance`: fails an acceptance point; `data`: loses data; `safety`: breaks safety; `users`: hurts a running user; `input`: wrong result on input the project really has) does not return the task: `--follow-up "<text>"` on the verdict writes a card of its own, Created, linked to the task. After the first full review the defect list is closed: a new defect needs one of the classes data, safety, users.

**Amendment.** The acceptance list freezes at the assign. After that only the product manager changes a point, with `team.py criterion product-manager NN --id <point> --text ... --amend --reason ...`; each one is counted and shown. A new point after the start is a follow-up card.

## The depth of a task

| Duty | light | standard | deep | Checked by the tool |
|---|---|---|---|---|
| the report says what the builder attacked (--attacked) and what it did not (--not-attacked) | one --attacked line | --attacked and --not-attacked | --attacked and --not-attacked | yes |
| faults planted and run by the tool (team.py prove), each caught by a test: the builder's own before its first report, and others of the reviewer's own before a PASS; where the project names no check command, the builder types --faults | none | at least one | at least three | yes |
| the traits of the card, named when its list is called final (--traits), and an answer to each question they bring, in the first report and in a PASS (--probe) | no | yes | yes | yes |
| the review | the reviewer reads the difference and runs the task's own test | the reviewer verifies every acceptance point on the head commit | as standard, and the verdict names the reviewer's own attacks (--attacked) | yes |
| the acceptance list before the assign | written | checked with a pass (team.py list-check), called final (list-final) and read by the card's reviewer (list-read) | as standard | yes |
| the ways to fail, written by the builder before the code (team.py design) and read by another role (team.py design-read); after so many verdicts NOT PASS (setting rethink_after) it is written anew at every depth, with the one cause | no | no | yes | yes |
| a second reader on the risky part | no | no | yes: the coordinator names one, and its note is cited in the verdict | no: a matter of the skills |
| runs of the checks, where the project names the commands: the builder records the quick check of the commit it reports; a PASS stands on one recorded pass of the full check on that tree, run by a role that runs it (setting checks.full_by); the merger runs it once on the commit that joins the passed work, before the development branch moves (team.py candidate), when that is another tree | one for each tree, by any role (team.py checked --show before a run) | one for each tree (team.py checked --show before a run) | one for each tree, and the merger runs it on the merged tree | yes |
| a full run of its own at the review, also where the full check is made once for all passed work (setting checks.full_at = train) | no | no | yes | yes |
| documents | a record for each required document; no-change where the task changes no behaviour | every required document | every required document | yes |
| the check of the documents before Done | the reviewer or the product manager | the card's reviewer | the card's reviewer | yes |

## The three clocks

- **Wait for the coordinator**: `team.py cycle` and `team.py plan --next` print the oldest record that waits for it. Above `wait_limit_minutes` any role's next command that runs the scheduler makes the routine hop itself; what needs a decision stays and is shown as a challenge with its age.
- **Wait for a builder**: `team.py plan --next` and `team.py plan --chain` print how long each free task has waited, and the command that adds a lane.
- **Check minutes**: `team.py checked <role> NN --commit <id> --result pass|fail --command ... --minutes N` records a run of the full check; `team.py checked --show NN` says whether the same tree already passed, so nobody runs it twice.

## The settings

- `schedule` (default `coordinator`): auto: the tool makes the routine moves; coordinator: the coordinator makes them
- `schedule_build` (default `1`): cards one builder may have in build at once
- `schedule_review` (default `2`): cards of one builder that may be in review at once
- `schedule_small` (default `3`): small cards (depth light, size under small_size) one builder may have in build at once, counted beside schedule_build
- `small_size` (default `200`): a card of depth light whose size is under this many lines is a small card
- `heavy` (default `[]`): patterns a heavy command begins with; such a command takes a place in the queue of the computer: the guard refuses one typed bare and names checks.sh run -- <command>; the full check commands are heavy without being listed
- `counters` (default `{}`): files that every task may change by a rule, for example a shared list with a number: counters.<path> = a pattern of the lines that may change or go. Such a file is held by no card against another
- `schedule_order` (default `{}`): for a lane, the order in which its cards start: schedule_order.<lane> = "id,id"
- `wait_limit_minutes` (default `30`): after this many minutes with the coordinator, any role's run of the scheduler makes the routine hop itself
- `idle_minutes` (default `45`): after this many minutes without a turn and without a record, a role that holds a task in work is an owed action of the coordinator
- `hold_limit` (default `3`): how many times in a row the stop hook holds a turn before it lets the turn end
- `rules_max` (default `25`): the most rules (accepted lessons) in force at once; one more needs one retired
- `depth_default` (default `standard`): the depth of a card that names none: light, standard or deep
- `depth` (default `{}`): the depth table: depth.<depth>.<duty> = yes|no
- `risk` (default `{}`): what makes a card deep whatever depth was typed: risk.money, risk.data, risk.machine, risk.access = a list of paths, component:<name>, trait:<name>
- `rethink_after` (default `3`): after this many verdicts NOT PASS on one task its builder writes the design anew, with the one cause, before it reports again
- `urgent_minutes` (default `5`): an urgent card that nobody began after this many minutes goes to a free role of the same kind; where none is free, the coordinator owes it
- `never` (default `['\\b(aws|awscli|gcloud|az|doctl|hcloud|linode-cli|oci|scw|vultr-cli|flyctl|fly|heroku)\\b[^|;&]*\\b(create|run-instances|start|stop|delete|destroy|terminate|resize|scale|launch|deploy|purchase|reboot)\\b', '(?:^|[|;&(`]\\s*|\\b(?:ba|z|da|k)?sh\\s+(?:-\\w+\\s+)*-\\w*c\\s+[\\"\'])(?:(?:sudo|uvx|pipx\\s+run|python3?\\s+-m)\\s+)?(?:\\S*/)?(vastai|runpodctl|sky|modal|brev|pspace|paperspace|gradient|tnr|dstack|jl|cwic|nebius|yc|prime|lambda-cloud|verda|datacrunch)\\s([^|;&]*\\s)?(create|start|stop|launch|rent|deploy|run|up|serve|apply|resume|reserve|provision|terminate|destroy|delete|remove|down|kill)\\b', '\\bcurl\\b(?=[^|;&]*\\b(runpod\\.io|vast\\.ai|lambdalabs\\.com|lambda\\.ai|paperspace\\.com|modal\\.com|coreweave\\.com|jarvislabs\\.ai|datacrunch\\.io|nebius\\.cloud)\\b)[^|;&]*\\s(-X\\s*(POST|PUT|PATCH|DELETE)|--request(?: |=)(POST|PUT|PATCH|DELETE)|-d|--data\\S*|--json)\\b', '\\b(terraform|tofu|pulumi)\\s+(apply|destroy|up|import)\\b', '\\bkubectl\\s+(delete|scale|drain)\\s+(node|nodes|deployment|statefulset)\\b', '\\b(shutdown|reboot|poweroff|halt)\\b', '\\bsystemctl\\s+(start|stop|restart|enable|disable|poweroff|reboot)\\b', '\\bdocker\\s+(machine|swarm)\\b', '\\b(stripe|paypal)\\b[^|;&]*\\b(charge|charges|pay|payout|payouts|create)\\b']`): command patterns the guard refuses for every role (the owner's standing rules); a list of regular expressions
- `tracker` (default `none`): issues (the issues of the code host) or none (notes on the task card)
- `host` (default `local`): the code host: local, or the name of the host; any other than local needs a second account's approval
- `disk_floor_gb` (default `10`): the free disk in GB under which no check and no heavy run starts (the smaller of this and a twentieth of the disk); 0 turns it off
- `private` (default `[]`): folders of this computer, as absolute paths, that no role reads; the installer with --role writes a deny rule for each into the settings of a role's folder
- `build_folders` (default `['node_modules', '.venv', 'venv', '__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.tox', '.gradle', '.next', 'build', 'dist', 'target', '*.egg-info']`): names of folders that a tool fills again (dependencies, builds): what git ignores inside them keeps no working copy; every other ignored file does
- `probes` (default `{}`): the traits of a card and the questions they bring: the project's own traits, words and questions
- `usage_probe` (default ``): the project's own command that prints how much of the product's usage limit is used, in percent, and if known when it starts anew: 83 2030-01-31 18:00 (UTC)
- `usage_finish_at` (default `80`): from this percentage of the usage limit on nothing new starts and what is finished is landed
- `usage_save_at` (default `95`): from this percentage of the usage limit on every role saves and rests
- `wait_seconds` (default `0`): how long the stop hook waits for a record before it lets a turn end
- `owner_items_max` (default `5`): the most open questions for the owner at once
- `qa_every` (default `5`): a test of the whole product is owed after this many done tasks; 0: never
- `main_after` (default `release`): when done tasks go to the main branch
- `publish` (default `{}`): the health page for people who are elsewhere: publish.command, publish.url
- `merge` (default `{}`): the names of the branches: merge.dev, merge.main
- `profile` (default `standard`): the kind of project, for the plan checks
- `accounts` (default `{}`): the accounts that write and that review: accounts.builders, accounts.reviewers
- `required_docs` (default `{'README.md': 'release-docs', 'docs/GUIDE.md': 'release-docs', 'CHANGELOG.md': 'release-docs', 'docs/TASKS.md': 'release-docs', 'docs/PRD.md': 'product-manager', 'docs/ARCHITECTURE.md': 'product-manager'}`): the documents every task records, and the role that records each
- `business_docs` (default `[]`): documents for people, checked for plain language
- `checks` (default `{}`): the check commands and their runs: checks.quick.<name>, checks.full.<name>, checks.time_limit_seconds (600), checks.parallel (heavy runs at once on one computer; 1), checks.database_parallel (runs against a database at once; 1), checks.short_parallel (short runs at once; as checks.light) and checks.short_seconds (a command that ended within this time the last time is short; 120), checks.light (quick checks and light runs at once; processors / 6), checks.workers (workers one heavy command may start, given to it as KIT_WORKERS; two thirds of the processors, divided by the places), checks.slow_fraction (0.6: a command over this share of the limit is named slow), checks.full_by (the kinds of role that run the full check: reviewer, merger, qa), checks.full_at (review: a PASS stands on a full run of its commit; train: on the quick one, and the full check is made once for all passed work before it is merged; review), checks.join (named commands that run first on work that was joined: generated files, types, and the tests of the rules that hold for the whole repository), checks.changed_tests (a command that runs the test files named after it: before the full check it gets every one that the joined work adds or changes), checks.full_wait_minutes (30: waiting full runs together over this, and the cycle names train), checks.flaky (checks that are run once more, alone, after a time-out), checks.serial_vars (NAME= forms no command may set), checks.timings_probe, checks.list_probe, checks.limit_probe (the project's own commands that print test times, the tests a command starts, the framework's limit per test), checks.test_paths (where the tests of the project lie, for a reviewer that writes missing ones: <folder>/ at any depth, a pattern for a file name, or a path from the top; the usual names), checks.clean_first (true: a full check does not start beside files that git ignores and that lie in no folder of build_folders; false: it names them), checks.prepare (the project's own command that makes a fresh copy ready to run, by linking or installing what git does not hold; it runs in the top folder of the copy, more than once, and KIT_CODE is the code folder of the role), checks.fails_probe (a command that gets the output of a test run as $1 and prints the name of each failed test on a line of its own), checks.passes_probe (the same for each passed test: a planted fault counts as caught only by a test that this command named without the fault), checks.place (a command that prints the project's own words for the computer it runs on, kept with each full run), checks.skips_probe (a command that gets the output of a full run as $1 and prints the name of each skipped test on a line of its own), checks.journeys (a user's ways through the product: {name: {paths, run}}; a joined commit that changes one of the paths needs a recorded pass of that command before the branch moves), checks.guards (short tests that look at the whole repository, by name: they run in every quick check and on joined work), checks.ties ({name: {paths, run}}: when a changed file is one of the paths, the quick check runs that command too: a changed query, the tests that install an older database), checks.install_words (a regular expression for the line with which the product's own installation refuses to go on: a planted fault that it stops before any test runs counts as caught, by that line), checks.where (local, ci or ci-then-local: where the heavy checks run; checks.where_full, checks.where_database and checks.where_long go before it for one kind; team.py ci sets it), checks.ci (the machine: repository, workflow, workflow_database, workflow_long, label, prefix check/, parallel 1, jobs, inputs, wait_minutes 15, limit_minutes 60, per_minute, month_most, host github), checks.needs (what the tests need on every machine: {programs, database, branches}; the name of the file that holds an example password, never the password), checks.places (a list of words, each a place a joined commit is checked on before it goes to the main branch: a run counts when the place in its record holds the word), checks.preflight (a list: the project's own commands that touch something the product may guard; team.py preflight prints them)
- `roles` (default `{}`): the roles of the team (team.py role)
- `project` (default `{}`): the project record (team.py project)
- `only` (default `[]`): the owner's limit (team.py only)
- `only_said` (default ``): the owner's words for the limit
- `plan_agreed_for` (default `[]`): the tasks of the plan the owner agreed
- `import_fields` (default `{}`): columns of an imported plan and the card fields they fill (import_fields.after: the column that only orders the work)
- `rules` (default ``): the file that holds the team rules
- `docs` (default `{}`): where the kit's documents live in this project
- `size` (default `{}`): the size rule: size.limit, size.include; size.findings_max: the most findings of the architecture check one record keeps (5,000)
- `work` (default `{}`): the tasks under way: work.open_max (how many may be started and not Done before the tool starts no new one; two for each builder), work.still_hours (3: so many hours of recorded work without a closed task, and the project is said to stand still), work.batch_most and work.batch_minutes (8 and 120: a candidate of the merge role takes no more tasks when it holds so many, or when its first one has waited so long), work.needs_from (done: a card starts when the tasks it needs are Done; review: when they are reported and in review, and it closes after them; done), work.reach (must: no PASS on a code card that does not say how a user reaches what it built, the field reach of a card; note)
- `paused` (default `{}`): the owner's pause (team.py pause)
- `wake` (default `{}`): what starts the turn of a role when work arrives: runner (run.sh runs), person (a person starts every turn), or wake.command (the project's own command wakes a chat); wait_seconds needs none of it
