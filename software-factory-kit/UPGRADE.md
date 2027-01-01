# Upgrading a project to Software Factory Kit 3.5.1

**First, every chat saves.** In each role folder: `cd <role>/state && ./sync.sh <role> "before the upgrade"`. The upgrade replaces the state tool on the shared branch, and a folder that still holds work of its own meets it half way. Setup looks at the folder `team` beside the repository (another place: `--team <folder>`) and at the records on the server, and stops with the name of each folder that has not saved. It cannot see folders on another computer: ask there.

The kit was called "agent team kit" before; the upgrade finds an earlier version by the marks it left, whatever its name. Put the installer beside the repository, not inside it, and run the same command as for a new project, from the root of the repository:

```bash
bash ../software-factory-kit-3.5.1.sh . <your development branch>
```

What it does, and what it never does:

1. It first proves that this computer can run the kit: about a minute, with a line for each stage. If something fails, it stops, shows it and commits nothing. A computer that is busy only takes longer: what could not be judged for that reason is said, and the install goes on. All long tests of the kit, for whoever maintains it: `--full-tests` in front of the folder (half an hour or more; it says first how much room it needs in the temporary folder).
2. It replaces the state tool on the branch `team-state`. Every record is kept: cards, messages, verdicts, lessons.
2a. A tool file of the older version that this version does not have is removed. A tool file your project changed is named (`CHANGED by your project`) and kept in `archive/tool-<version>/` on the state branch: put your change into the new file if it is still needed.
3. It replaces the hooks, skills and checker agents. Your old copies go to `.claude/kit-backup`. Your `.claude/settings.json` is not replaced: the kit's rules and hooks are joined into it and your own lines stay. A hook entry of an earlier kit version is replaced, not added a second time; each one removed is printed.
3a. It fills the project's name, your development branch, the rules file and the paths of your documents into every installed instruction file. A role's own rules under "Project additions" are moved into `.claude/skills/<role>/PROJECT.md`, which the kit never replaces, and are put back into the skill at every install.
3b. It records each setting this version needs: carried over from your state, else worked out from the repository, else asked for. It prints each one it adds. To see them without changing anything: `bash ../software-factory-kit-3.5.1.sh --verify . <your development branch>`.
4. It never overwrites rules you changed. When your `CLAUDE.md` differs from the new one, the new one is placed beside it as `CLAUDE.kit-3.5.md`, and setup prints what changed in the kit's rules (all of it in `.claude/kit-backup/rules-3.2.diff`). To keep the team rules out of `CLAUDE.md`, run setup with `KIT_RULES=.claude/rules/team.md`: `CLAUDE.md` is then not touched.
5. If no project is recorded yet, it asks for it: name, goal, details file, task list, builder account, reviewer account. What you leave open is owed to the coordinator.
6. It commits nothing on your development branch, pushes nothing and never touches `main`.

**To take an upgrade back:** the upgrade prints one command (`setup.sh --undo`) before it changes anything. It brings the records, the tool and the agent files back to what they were, by a commit of its own, as long as nothing was saved with the new version, here or by another chat. The server is asked for that; when it does not answer, or git cannot compare, the command stops and changes nothing. What other chats saved with the earlier version before you uploaded the upgrade is kept: the records go back to where those chats are.

**When the upload of the upgrade is refused** because somebody saved meanwhile: the two branches go up together or not at all, so the server still holds the earlier version whole. The last lines of the upgrade print the command that takes that save in (`./sync.sh coordinator "the upgrade"` in the state folder); then type the same upload again.

After the upgrade:

1. Merge what setup printed as changed into your rules file. The section "Questions and blockers go to the coordinator" must be taken whole.
2. Check each `.claude/skills/<role>/PROJECT.md`: it holds that role's own rules from now on.
3. Commit on the development branch and push both branches.
4. In the state folder of each role, once: `git checkout -q -- BOARD.md board.json 2>/dev/null; git pull -q --rebase origin team-state && ./sync.sh <role> "after the upgrade"`. It takes the new tool first and then saves with it.
5. Tell every chat the wake line that the save printed: `new record from coordinator <save>`. Each agent then pulls, sees `READ FIRST`, and reads the project once.

**A folder of version 3.0 that did not save before the upgrade** stops at its next save with a conflict in `BOARD.md`. Nothing is lost. In that state folder, once:

```bash
git rebase --abort 2>/dev/null; git add -A; git commit -qm "records from before the upgrade"
git fetch -q origin && git reset -q --soft "$(git merge-base HEAD origin/team-state)"
git rm -q --cached --ignore-unmatch BOARD.md board.json; git commit -qm "records from before the upgrade"
git rebase -q origin/team-state && ./sync.sh <role> "after the upgrade"
```

The two files are built on each computer from now on, so only the records go to the others.

New rules that can stop work until you act:

| Rule | What to do |
|---|---|
| No task starts until the project has a name, goal, details and, with a code host, two different accounts | `team.py project coordinator --name ... --goal ... --details <file> --builders <login> --reviewers <login>` |
| With a code host, a task closes only after the reviewer's account approved the merge | The reviewer approves on the host, then `team.py approval ...` |
| A document for people must read as plain business language | `team.py plain <file>` names the long sentences |
| A builder can no longer name the reviewer of its own task | Only the coordinator sets `--reviewer` |
| Only the merger records a merge; in a project without a merger, the coordinator. The product manager no longer merges | The coordinator routes each accepted task to the merge and records it with `team.py landed` |
| A merge into the main branch needs the owner's words, unless the setting `main_after` is `task` | `team.py landed <role> NN --branch <main branch> ... --owner-said "..."` |
| The plan cannot be agreed before the vision and the requirements are recorded | The product manager records them (`team.py vision`, `team.py requirement`) |
| A record whose text looks like a key or password is refused | Name where the secret is stored, never the value |
| One full check or heavy run at a time on one computer, two thirds of the processors for it; quick checks have places too, and every project on the computer shares one queue | Nothing, or your own numbers: `checks.parallel`, `checks.workers`, `checks.light`. Numbers you recorded before stay |
| No check and no heavy run starts under 10 GB of free disk (or a twentieth of the disk, when that is less) | Make room, or set `disk_floor_gb`; 0 turns it off |

## From 3.5 to 3.5.1

Repairs of safety, of speed after a very large merge (nothing to do for that one) and for Codex.

Safety: where the team asks the owner before the main branch, the answer is now recorded with a fixed yes or no: `team.py owner coordinator --answer <id> --text "<the owner's words>" --given yes|no`. Only `--given yes` opens one merge. In 3.5 an answer counted as a yes unless it began with "no", "not", "nein" or "wait", so a no in other words opened the branch.

Codex: print the permission profile of each role again with `codex/permissions.py` and put it in the place of the old one. On Linux the old one did not start any tool. On a Mac the new one closes more: the settings and hooks of Git, the sign-in of Codex and the logs of its chats. Run `git pull` in each code folder yourself after the upgrade: a role in the sandbox cannot change its own instruction files. A role without a registered reasoning effort starts with the product's own: `team.py role coordinator --name <role> --model <model> --effort medium` registers one.

An answer about the main branch that 3.5 recorded opens nothing after the upgrade, also when it was a yes: the coordinator asks the owner once more. Nothing else changes, and no record is changed.

Where `agents.definition` is `must`, as in a new install of 3.5, a role whose rules the upgrade changed takes its exam again before it acts: the coordinator and the merger. `team.py definition <role>` says so, and `team.py exam <role>` is the exam.

## From 3.4 to 3.5, or from 3.3 to 3.5

Two rules hold after the upgrade too:

- A card that nobody has started needs a list that was checked, called final and read, also when 3.3 or an older version wrote it. `team.py lacks coordinator NN` names what is missing and who owes it.
- `team.py card ... --needs` with a list that leaves a need out is refused. Take one off with `--need-drop NN --reason "..."`, or say `--replace-needs`.

These are off after an upgrade. Turn them on one by one, with `team.py setting coordinator --key <key> --value <value>`:

| Key and value | What it does |
|---|---|
| `work.ahead` `yes` | Reported tasks are joined, tested and documented while they are reviewed |
| `proof` `risk` | A planted fault for every point that touches a risk; the reviewer plants three among the others |
| `agents.definition` `must` | An agent that lacks one of the twelve parts of the definition starts no work, and each hand-over says how sure it is. First let every role take its exam: `team.py exam <role>` |
| `owner.typed` `must` | A yes to money, to a permission or to the main branch needs words that the owner typed in the coordinator's chat |

Help for long tasks is on: 4 hours of building, 3 of review, 30 minutes of silence. A value of 0 turns one off (`help.build_hours`, `help.review_hours`, `help.silent_minutes`).

**Going back to 3.4 or 3.3** loses no record; they do not use the folders `releases`, `deadlines`, `interfaces`, `parts`, `expected` and `exams`. They do not know `--needs-interface`: let such tasks finish first, or give them the need in full.

From 3.3, the next part holds too.

## From 3.3 to 3.4

Nothing to do by hand, and no record changes its form. A task that has its PASS may now wait, because it was built on work of another task that has none. `team.py route coordinator --all` names that task. A merge that is recorded already stays as it is: the tool does not look back. When your tasks start on reported work (`work.needs_from = review`), look once whether a task that was sent back in the past came along with another one.

A save now keeps its place in the queue for up to 15 minutes. When its turn does not come, it stops and says so; nothing is lost, and the next save takes the work along.

The new choices are off or keep the old order until you use them: `work.needs_from = pass`, a shared file with `--share-after`, and the planning notes. A card may carry two new fields, `stands_on` and `shared_files`.

`team.py ready` shows what has to be true before the plan, the building and a merge. After an upgrade it holds nothing. To let it hold: `team.py setting coordinator --key readiness.hold --value yes`. From the first save on, each role records the tokens it used (`team.py usage`).

**Going back to 3.3** loses no record; 3.3 does not use the two new fields, nor the folders `ready` and `usage`. It does not know `work.needs_from = pass` and shared files either: set `work.needs_from` back and let tasks that share a file finish first. 3.3 does not hold such a task back, so look at the waiting ones before you merge.

## From 3.2.1 to 3.3

Nothing to decide and nothing to do by hand. No record changes its form, and cards that are under way go on where they are. A builder who has confirmed a joined commit by hand already has done nothing wrong: that record counts as before. When you changed the line with the temporary folder in `.claude/hooks/session-start.sh` by hand, you need that change no more: the installer puts in the kit's file, and yours is kept in `.claude/kit-backup`.

The first overview after the upgrade may take a little longer in a project that lists its tests with a command (`checks.list_probe`): the answer for each commit is asked once and then kept on this computer.

**Going back to 3.2.1** loses no record. A verdict that was given on a joined commit without a word of the builder, and whose task is not merged yet, is not understood by 3.2.1: it says that the task moved to another commit. There the builder names the joined commit, and the reviewer gives the verdict once more. Merge such tasks before you go back, or do that.

## From 3.2 to 3.2.1

Two repairs of speed: a save after a very large merge, and the brief of the coordinator in a large project. Nothing to decide and nothing to do by hand. A project that repaired `team_content.py` by itself is told that this file differs; take the kit's file.

## From 3.1.1 to 3.2

No record is changed by hand, and every setting stays as it is. Upload the upgrade, then each role folder takes it in at its next turn.

| What you may meet | What to do |
|---|---|
| Setup asks once where the heavy tests run (`KIT_WHERE=1`, `2` or `3` answers it) | Press Enter for this computer: everything runs as before. Later: `team.py ci coordinator --where ...` |
| With the scheduler off a card that waits is no longer moved by the save of another role | The coordinator moves it: `team.py route coordinator --all`. Or turn the scheduler on: `team.py setting coordinator --key schedule --value auto` |
| A card that is Closed and has no check of its documents does not become Done | Its reviewer checks them: `team.py docs-check <role> NN --evidence "..."`, then the documents are merged. A card that is Done stays Done |
| The cycle names a number for `checks.parallel` | It fits the size of this computer. Type the command it prints, or name your own number |
| A command that you started with `--light` takes a heavy place, or a heavy one a short place | It took more, or less, than `checks.short_seconds` the last time it ran here |
| A failed test counts as a failure at any load | Nothing. A time-out on a busy computer is still no result |
| Commands without the role in front (`clear`, `lesson`, `decide`) | They are read for one more version, with a note |

**To go back:** run setup with `--undo`. It brings the records, the tool and the files of the agents back as they were, as long as nothing was saved with the new version. After that only a person can go back, with the folders that setup kept. To take back just the CI machine: `team.py ci coordinator --where local`, at any time.

## From 3.1 to 3.1.1

3.1.1 repairs what the first two real projects met. No record is changed by hand, and no started card gets a new duty. Upload the upgrade, then each role folder takes it in at its next turn.

| What you may meet | What to do |
|---|---|
| Setup asks whether the team is stopped now (`KIT_PAUSED=yes` or `no` answers it) | Say `yes` when nobody works: the pause is recorded, and no chat is called silent or stalled. `team.py resume coordinator --owner-said "..."` ends it |
| Tasks that an earlier version finished still stand as owed to the main branch, or its old questions as owed replies | The cycle prints one line for each kind with its command: `team.py earlier coordinator --merged all --reason "<why>"` and `--answered all --reason "<why>"`. Look at the list first; single ones are named in place of `all` |
| Hundreds of old lessons count as rules in force | Retire many at once: `team.py lesson coordinator --retire all --keep L3,L9 --reason "<why>"`, or `--retire L1-L200`. A retired rule stays in the file with its reason |
| A chat whose product refuses every change under `.claude` cannot take the new hooks and skills | It does not change them itself. A person runs `git pull` in the code folder of that role, in a terminal, and starts the chat again. The person who runs setup commits and uploads the development branch, also from a terminal. Give no chat the right to change `.claude`: the guard lives there |
| A role's own rules (`PROJECT.md`) speak of a step or an option that this version does not have | Setup names such a line. Take it out: where a line of the project and the kit differ about how the tool works, the tool is right |
| The state folder holds `.kept` and `.trials` | Nothing. They are of this computer only, git ignores them, and the tool makes them again when they are gone |
| A start needs no second command | `--status "In progress" --held-by <builder>` sets the step too; a command that names the step works as before |
| The model of a chat was chosen by the owner | `team.py role coordinator --name <role> --model any`: nobody is told of it any more |

## From 3.0 to 3.1

Nothing in the records has to be changed by hand. What changes for a team in work:

| Change | What to do |
|---|---|
| A task that starts after the upgrade needs caught faults from `team.py prove`, traits on its list and an answer to each question | Nothing for the cards that have started: they keep the rules they began with to their end. A list that is final stays final. A card without named traits says so and is not stopped for it |
| A proof runs in a fresh copy of the commit | Where your tests need installed packages, name the command that links or installs them: `team.py setting coordinator --key checks.prepare --value "<command>"`. `team.py doctor` says so after the first proof that ended for this reason |
| A deep card needs a design that another role has read, before its report | Nothing for started cards. To switch a duty off: `team.py setting coordinator --key depth.deep.design --value no` |
| After three verdicts NOT PASS the builder writes a new design | Nothing. A decision of the coordinator on the task, newer than the last verdict, stands in its place |
| Risks, places, the usage limit and urgent cards are known to the tool | Nothing: none of these settings is set by an upgrade |
| A read or search in a folder of the setting `private`, and a search that starts above the role's own folder, is refused | Nothing while no folder is named. To name one: `team.py setting coordinator --key private --value '["/path"]'`, then run `setup.sh --role <role>` again for each role folder |
| No new task starts while two tasks for each builder are started and not Done (`work.open_max`) | Nothing is stopped: what is started goes on, and new starts wait until enough of it is Done. Set another number, or start one with a recorded decision (`--decision D<n>`) |
| Passed work is joined on one commit, which is checked before the development branch moves (`team.py candidate`) | The merger follows its skill. A merge made another way is recorded with `team.py landed`, as before; for a deep task or a journey it also prints what is owed on the merged commit |
| A planted fault counts only when a test failed that the same command named as passed without the fault | Call the test tool so that it names each passed test (for example `pytest -rA`, `go test -v`, `python3 -m unittest -v`), or name a command: `team.py setting coordinator --key checks.passes_probe --value "<command>"`. Proofs that were recorded before stay valid |
| The full check stays at each review (`checks.full_at` = `review`) | Nothing, or `train` where the full check is long and several tasks pass close together |
| A reviewer may push tests, not only documents | Name your test folders when they have other names: `team.py setting coordinator --key checks.test_paths --value '["tests/", "*_check.py"]'` |
| Clean checkouts are made with `team.py copy` and end with the hand-over | Older clones have no mark: the tool never removes them, and `team.py doctor` names those of this project. Remove them yourself |
| A command started with `checks.sh run` ends at the time limit of the checks (`checks.time_limit_seconds`) | A command that needs longer names its own limit: `../state/checks.sh run --limit 3600 -- <command>` |
| Where a quick check is named, `checks.sh full` is refused for every role but the reviewer, the merge role and qa | Nothing, or name your own kinds of role: `team.py setting coordinator --key checks.full_by --value '["reviewer", "merger", "builder"]'` |
| Open questions of version 3.0 hold nothing, as before: the upgrade writes that into each one and prints it | Show the list to the owner once. Ask one that must stop its task again with `--holds task` |
| A question to the owner that names no task no longer counts against the limit of open questions | For one that must stop all work, record it with `--holds all` |
| A task merged into the main branch by a squash or a rebase gets its merge record by itself | Where the page says "not known", look at the main branch and record it with the command the page names |
| Cards made before 3.1 are not gated on `--uses`; new cards are | State `--uses` (or `--uses none`) on each new card |
| A task started before the upgrade needs no fault count and no `--fixed` for a verdict given before it | Nothing |
| A task Closed before the upgrade with documents still open gets no new `assign` | Its document owners see it in `team.py due <role>`; the coordinator sees `OWED route` when the records are there |
| `BOARD.md` and `board.json` are no longer saved | Nothing. Setup stops tracking them; each computer builds its own |
| The code host is recorded from the remote address when your state has none | Read the lines "Settings recorded". If the host is wrong: `team.py project coordinator --host github|gitlab|other|local` |
| The code host is recorded as `local` but the repository has a server | Setup prints a `NOTE` and changes nothing. With `local`, no second-account approval is asked: correct it if that is not meant |
| The tracker is `issues` when your cards name issues, otherwise `none` | To change it: `team.py setting coordinator --key tracker --value issues` |
| A reviewer can push documents only; a push to a merged branch is refused | Open a new branch from the development branch |
| A source file that was already over the size limit | Not a fault unless it grows: `team.py arch` lists it as `ARCH OLD`. The limit and the files that count: settings `size.limit`, `size.include`, `size.exclude`, `size.grace` |
| Your documents have other paths than the kit's | Nothing, when your setting `required_docs` names them: setup works each path out from it by file name and prints "(worked out from your required documents)". A document that is not named there goes into the folder of your requirements document. Read the lines and correct a wrong one: `team.py setting coordinator --key docs.<name> --value <path>`, then run setup again. To name the paths yourself, run setup with `KIT_DOCS="requirements=<path>,architecture=<path>"`; the names are in `setup.sh` |
| Your own rules name your code host, your issues or a branch called `dev` | Nothing. The rules "one code host" and "say the tracker" are for whoever writes the kit: `check-skills.sh` applies them only with `--kit`, never in an installed project. The branch name is checked in the kit's lines only: not in `.claude/skills/<role>/PROJECT.md`, not under "Project additions", and not in a rules file you kept as your own. A placeholder in capitals between angle brackets still fails everywhere |
| The two accounts were given with `KIT_BUILDER` and `KIT_REVIEWER` | The line `accounts` under "Settings recorded" shows them with "(your answer)". Accounts your settings already hold are kept and not printed |
| The owner wants the team to stop | Say so to the coordinator: `team.py pause`; `team.py resume` to go on |
| The stop hook was listed twice after some upgrades | Setup removes the old entry and prints it |
| The model of a chat is no longer confirmed by hand | Nothing. The option `--verified` of `team.py role` is gone. Each chat's session start records it; a chat on another model than the configured one stands on the list `WAITS FOR A PERSON` |
| The ways of a user through the product are a setting (`checks.journeys`), and `team.py doctor` says when there is none | The coordinator names each with the files that can break it and the command that walks it. Until then no join asks for a walk |
| The architecture check that a reviewer records reads the files of the commit | Nothing. Files that a run of the tests left there are named and left out; a changed file of the commit is refused by name |
| Setup ends with a preflight | Read its `FAULT` lines: each names who does what. The same at any time: `python3 ../state/team.py doctor` |
| A turn is held although the role has nothing to build | A message for it is not read or a line is due (`team.py due <role>`): read it, acknowledge it, save. The stop hook holds once for the same reason |
| A working copy is kept because of a file that git ignores | Save what you need from it, then `team.py copies <role> --remove NN`. A project whose tools make ignored files outside the folders of the setting `build_folders` must name those folders there, otherwise its copies stay; the line prints the command with the folder's name |
| The product ignores the allow list in a folder it was not told to trust ("Ignoring N permissions.allow entries") | Open each role's folder once in the product and accept the trust question |
| A README or guide that the plain-language check would refuse | Setup prints one line for each. Add the summary or shorten the sentences before the next document record |
| Nothing is recorded about what wakes a role | `team.py setting coordinator --key wait_seconds --value 600`, or `--key wake --value runner` when `run.sh` runs, or `--key wake --value person` when a person starts every turn |
| The owner's limit is lifted with a word of its own | `team.py only coordinator --lift --owner-said "..."`. Without `--tasks` and without `--lift` the command is refused and says so |
| The dashboard is built by its own tool files | Nothing. Setup copies them and the next save builds the page. To show flows: `team.py flow product-manager --name "..." --steps "a > b"` |
| The scheduler exists and is off after an upgrade (`schedule = coordinator`) | Nothing: the coordinator makes every routine move as before. To let the tool make them: `team.py setting coordinator --key schedule --value auto`; `team.py plan --next` shows first what it would start |
| No step is skipped any more, by any role | A card moves one step at a time (`team.py moves` prints the table); the standard moves are one command, `team.py route coordinator --all`. A move outside the table needs `--owner-said "<the owner's words>"` |
| A card is closed only with the record of its merge | `team.py landed <role> NN --branch <branch> --commit <sha> --head <sha>`, then `team.py card coordinator NN --status Closed` |
| Cards that were moved before the upgrade | Nothing. They stay where they are, and setup records where each one is (`Baseline written for N cards`); from then on a card changed by hand is a fault in `team.py doctor` and is refused at the save. A card that was Closed with its step number at 6 becomes Done at step 8 |
| The guard blocks a push to the branch of a task between its PASS and its merge | Nothing while no one pushes there. A commit that is needed after the PASS is reported to the coordinator (`--ref commit=<sha>`); the card goes back to step 5 and the reviewer verifies that commit |
| A verdict is a hand-over of the card's reviewer, and `--result` is refused on any other message | Send a PASS or NOT PASS with `team.py finish <reviewer> --task NN --result ...`, while the card is at step 5 and on the commit the builder reported |
| Evidence is taken only at its step | Verify points at step 5, record the merge after the PASS, record documents after the card is Closed |
| Commits are named by their hexadecimal id (7 to 40 characters); a task id is letters, digits, dot and dash | Use the id `git rev-parse --short HEAD` prints. A card with another kind of id stays readable; new commands on it are refused, so give its work a new card |
| The stored role of a folder wins | Do not set `TEAM_ROLE` to another role in a role's folder: the tool and the save refuse it. A second role works in a folder of its own (`setup.sh --role <name>`) |
| There is no separate accept step at Close | Nothing. The reviewer's PASS with every acceptance point verified on one commit is the acceptance; the product manager records its documents and the retro |
| While the team is paused the tool hands no card on | After `resume`, hand on the cards it lists; reports and verdicts sent during the pause are recorded |
| A merge record names the head that was merged | Add `--head <sha>` when the recorded commit is a merge commit; add `--root <code folder>` when the head is another commit than the verdict's |
| Two roles changed the same field of one card at the same moment | The save names the field and both values, takes the shared copy and runs your commands since the last save again. Look at what it prints: a value you set again replaces the other one; a command that is refused now is yours to repeat or to drop (`team.py unsaved`) |
| What waits for a person stands on one list | Nothing. `WAITS FOR A PERSON` takes the place of `WAITS FOR OWNER`, `OWED model`, `OWED plan-agreed` and `OWED person`. In each chat, once, while a person is there: `team.py preflight <role>`; until then `team.py doctor` has a note, never a fault |
| The coordinator types no command for a routine move any more | With `schedule` = `coordinator`: `team.py route coordinator --all` in each turn, then what it leaves. A verdict NOT PASS, the fix after it and a failed merge check move the card by themselves in both modes |
| A report from before the upgrade has no numbered questions | Nothing. It is read as having none beyond the `question` messages of its builder, which still hold the review until they are answered |
| A failed check that was recorded before the upgrade | Nothing. It does not say after which PASS it ran, so it returns no card. Record the run again when it still fails |
| `team.py start` is refused while a card is still at "1 Assign" | The coordinator (or the scheduler) moves the card to "2 Confirm pickup" and names the builder; then the builder starts it |
| The pickup is `team.py start <builder> NN` | The old form, `team.py card <builder> NN --step "3 Report"`, is read for one version and prints a NOTE |
| A begun card is given to another role only with `--reason` | Nothing for the cards you have: one that is in work at step 3 or later, or that its builder has recorded work on, counts as begun |
| A task can be Cancelled | Nothing by the upgrade, which guesses nothing. For each card that stands as Specified and is no longer needed, or that was closed on the owner's word though nothing was built: `team.py decide coordinator --task NN ...`, then `team.py card coordinator NN --status Cancelled --decision D<n>`. Until then such a card counts as open |
| A project without a code host | Run setup again after a change of the host: it writes the rules file and the skills for that host, and `team.py doctor` names a host that changed since the last install |

| A merge into the main branch that somebody made by hand is found | Nothing. The first save of the merge role after the upgrade (without a code host, of the coordinator) reads the main branch from git and writes the missing merge records, marked `read from git`. A squash or a rebase keeps no commit and is not seen: record such a merge with `team.py landed ... --commit <sha>` |
| A document updated for a second task before the first batch is merged | Its branch is cut from the commit of the first batch. `team.py due <role>` names the commit; a record beside it is refused |

## From 2.0 to 3.1

Tested with the real 2.0 installer and records written by the 2.0 tool. Every record is kept as it is; setup writes only the settings, and one status and journal line as the coordinator. The code host is worked out from the address of your server. A 2.0 `CLAUDE.md` that holds no line of yours is replaced by the new rules (your file goes to `.claude/kit-backup`); one you changed is kept and the new rules are put beside it. Cards in work continue: a hand-over and a verdict are recorded with the 3.1 commands. The coordinator then owes the project record, as after any upgrade of a project in work. Upload both branches before the first agent saves: until then a save by another role than the coordinator is refused, because the new tool files are not on the server yet.

Your `required_docs` setting stays as it is, and the paths of your documents are worked out from it. Setup ends with "NOT COMPLETE" and names file and line when an installed instruction file still holds a placeholder or the wrong branch name. Your own lines (a role's additions, and a rules file you kept) are checked for a placeholder only. Correct the lines it names, then run setup again.

## From 1.0 or 1.1 to 3.1

The upgrade from 1.1 is tested with the real 1.1 kit and records written by its tool: every card, message, hand-over note, decision, lesson, acceptance list and document record is kept and read by `cycle`, `plan`, `brief` and `history`. The tool files of 1.0 and 1.1 are known by their checksums, so only a file your project changed is kept in `archive/`. The upgrade from 1.0 has no trial of its own. What "From 2.0 to 3.1" says holds here too.
