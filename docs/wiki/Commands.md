# Commands

This page lists every command of the state tool `team.py`, by who uses it, and the other programs you may type. You do not have to know them: the agents type them. They help when you want to look something up.

Write each command with its path, in a folder of code that has the folder `state` beside it:

```bash
python3 ../state/team.py plan --next
```

The tables leave out `python3 ../state/`. Task numbers, roles, names and texts are examples. `<...>` is a value from your project. The option `--help` prints all options of a command. The option `--dry-run` tries a command and writes nothing.

## For you: look, change nothing

| Command | Shows |
|---|---|
| `team.py cycle` | The goal, each agent, and what the coordinator has to do |
| `team.py plan` | What is wrong in the plan. `--next`: what starts next. `--chain`: the longest chain. `--all`, `--json` |
| `team.py next` | Tasks that can start, tasks that wait and why, free builders |
| `team.py runway` | The tasks that start soon, and who still owes their acceptance lists. `lists.ahead` sets how far it looks (2) |
| `team.py ready coordinator` | What is missing before the plan, the building and a merge, and who takes care of it |
| `team.py usage` | The tokens each agent used, the model that answered, and the cost at your prices |
| `team.py release coordinator first` | The tasks behind a goal: what is missing, what is not needed, which link has no reason |
| `team.py definition builder-1` | The twelve parts of an agent, what this one lacks, and how often it was right |
| `team.py deadline coordinator` | The five limits, how probable your time is, and the smallest change that meets it |
| `team.py proven` | One line for each requirement: works, partly proven, failing, not begun |
| `team.py impact product-manager R3` | The tasks that rest on a requirement |
| `team.py known builder-1 sums` | Answers about the code that were found before, with their files. `--question "..."` asks the investigator |
| `team.py trouble coordinator` | Refusals that come again and again. `--settled 1 --reason "..."` after their cause was changed |
| `team.py history 02` | Everything that happened on one task |
| `team.py search "order number" --task 02` | Records that hold every word. Also `--role`, `--kind`, `--since`, `--full` |
| `team.py metrics` | Reviews, turns and questions for each task |
| `team.py moves` | The steps and the table of moves. `--doc`: the whole flow as a document |
| `team.py settings` | Every setting and its value |
| `team.py setting --get hold_limit` | One setting |
| `team.py doctor` | What the install still lacks |
| `team.py plain README.md` | Whether a document reads as plain business language |

## For every role: start and work

| Command | What it does |
|---|---|
| `team.py brief builder-1` | A few lines: task, goal, next action, open messages |
| `team.py show builder-1` | The whole context of a role |
| `team.py due builder-1` | What the role has to do now |
| `team.py read builder-1` | Prints the project and records that the role read it |
| `team.py preflight builder-1` | The commands the chat will need. `--done` records that they ran once, `--refused` one that was not allowed |
| `team.py expect builder-1 03 --text "The page lists both orders, seen with the order test"` | Writes down what will come out, before the work |
| `team.py exam builder-1` | Questions with known answers. `--answer K1=c` gives one. The coordinator adds one with `--add` |
| `team.py part builder-1 03 --done "the form" --left "the mail" --give "the mail text" --files src/mail.py --commit <commit>` | Gives a part of a long task away. The helper ends it with `--commit` or `--found`; `--nothing "<why>"` says that no part can go |
| `team.py interface builder-1 06 --commit <commit> --files src/price.py` | Records the interface that others may build on. `team.py interface-read builder-2 06` is the reading by another role |
| `team.py candidate merger --ahead` | Joins the reported tasks while they are reviewed. With `--move` they land once each has its PASS |
| `team.py heard coordinator` | Run by the hook, not by you: a mark of what a person typed, on this computer only |
| `team.py preflight builder-1 --host-check` | What the account of this chat may do on GitHub, and how the branches are protected. `--policy` prints what the kit expects |
| `team.py start builder-1 03` | Begins the step of a card the role holds |
| `team.py status builder-1 --task 03 --step "3 Report" --doing "building the list" --next "report"` | What the role does and will do. `--blocked` names an obstacle |
| `team.py inbox builder-1` | Open messages |
| `team.py ack builder-1 <message id>` | Marks one as read |
| `team.py ack builder-1 --before 2026-12-26` | Marks all of before that day as read. Open questions stay |
| `team.py send builder-1 --to coordinator --type question --task 03 --subject "which orders are listed" --need "today or all"` | A message to the coordinator. Types: see [Messages between agents](Messages-between-agents.md) |
| `team.py note builder-1 --task 03 --text "the list is sorted by time"` | A fact for whoever works on the task next |
| `team.py note product-manager --kind risk --text "the supplier may be late"` | A planning note without a task, shown on the dashboard. Kinds: `question`, `proposal`, `risk`, `assumption`, `milestone`, `first-use`, `full-release`, `estimate`, `actual-cost`, `shared-allowance`, `subscription`, `operating-cost`, `architecture`, `environment`, `design-review` |
| `team.py reflect builder-1 --task 03 --step "3 Report" --well "clear task" --wrong "nothing" --weakest "long lists"` | What went well and what did not |
| `team.py finish builder-1 --task 03 --result done --subject "order list is ready" --well "small change" --ref pr=3 --ref commit=<commit> --attacked "an empty list" --not-attacked "a very long list" --probe "<question id>=<what you tried>"` | Ends a step: notes and hand-over in one. This form is a builder's first report. `--open-question` adds a question to it |
| `team.py takeover builder-1` | All that a new chat needs to continue the role |
| `team.py code "order number"` | Lines of the code that hold every word |
| `team.py unsaved builder-1` | Commands that are not shared yet. `--drop 1 --reason "not needed"` gives up a refused one |

## For every role: copies, programs, checks

| Command | What it does |
|---|---|
| `team.py copy reviewer-1 03` | A clean copy of the code for a task. `--for` says for what: `build`, `review`, `check`, `helper` |
| `team.py copies reviewer-1` | Lists the copies. `--remove 03`, `--remove-ended` |
| `team.py helper builder-1 03` | The text for the instructions of a helper. Needs a copy made with `--for helper` |
| `team.py run-bg builder-1 --minutes 30 -- <command>` | Starts a program in the background. With `--minutes`, the role counts as waiting for its own job. After twice that time it is woken, also if the job died |
| `team.py programs builder-1` | Programs that still run. `--stop-mine` ends them, `--minutes` gives a job more time |
| `team.py checked --show 03` | The recorded test runs of a task |
| `team.py checked reviewer-1 03 --commit <commit> --result pass --command full --minutes 1 --run "<facts of the RUN line>"` | Records one test run |
| `team.py arch builder-1 --root .` | Where the code leaves the agreed architecture |

## Builder

The builder uses `start`, `status`, `finish`, `note`, `copy` and `checked` from above, and:

| Command | What it does |
|---|---|
| `team.py card builder-1 03 --branch claude/task-03 --pr 3` | Writes branch and pull request on its card |
| `team.py prove builder-1 03 --point A1 --fault break.patch --chosen-by reviewer-1 -- pytest -rA tests/test_orders.py` | Runs a test without and with a planted fault, in a copy, and records both. `--red-on <commit>` uses an older commit that has the defect |
| `team.py design builder-1 03 --file design.txt` | The ways a deep task can fail, before the code. `--cause` after several NOT PASS |
| `team.py finish builder-1 --task 02 --result done --subject "order number is shown" --well "one line" --ref pr=2 --ref commit=<commit> --fixed "1=<commit>"` | Answers each defect of a NOT PASS |

## Reviewer

| Command | What it does |
|---|---|
| `team.py list-check reviewer-1 03 --result pass --evidence "each point names a command and a result"` | Checks an acceptance list |
| `team.py list-read reviewer-1 03` | Says that it has read the final list. `--fault` names what the builder must break, `--traits-add` adds a kind of risk |
| `team.py design-read reviewer-1 03 --result pass` | Reads the design of a task. `--result gaps --text "..."` says what is missing |
| `team.py prove reviewer-1 03 --point A1 --fault break.patch -- pytest -rA tests/test_orders.py` | A proof with the reviewer's own fault |
| `team.py verify reviewer-1 03 --id A1 --passes yes --evidence "ran it and saw the line" --commit <commit>` | Records one acceptance point |
| `team.py arch reviewer-1 --root ../copies/03-1 --task 03 --commit <commit>` | Records the architecture check |
| `team.py approval reviewer-1 03 --pr 3 --author dev-login --approver review-login --commit <commit>` | Records the approval by the second account. `--verify owner/name` reads it from GitHub |
| `team.py finish reviewer-1 --task 03 --result PASS --subject "order list verified" --well "one test was missing" --ref commit=<commit> --own-test "<test>=<the rule it fails without>"` | A PASS on a commit that adds only a test the reviewer wrote |
| `team.py finish reviewer-1 --task 03 --result PASS --subject "order list verified" --well "every point ran" --ref pr=3 --ref commit=<commit>` | The verdict PASS |
| `team.py finish reviewer-1 --task 03 --result "NOT PASS" --subject "orders lose the number" --well "found it fast" --ref pr=3 --ref commit=<commit> --defect "acceptance: the number is not shown"` | The verdict NOT PASS. `--follow-up` makes a card of a smaller finding |
| `team.py docs-check reviewer-1 03 --evidence "compared each record with the verdict"` | Records the check of the documents |

## Product manager

| Command | What it does |
|---|---|
| `team.py vision product-manager --text "A visitor orders in one minute."` | The vision |
| `team.py requirement product-manager --id R1 --text "A visitor can see the goods"` | One requirement. `--from reqs.csv` reads many |
| `team.py component product-manager --name orders --purpose "Takes orders" --paths "src/orders.py" --uses catalog` | One component |
| `team.py flow product-manager --name "Place an order" --steps "catalog > orders > admin"` | One flow through the components |
| `team.py criterion product-manager 03 --id A1 --text "The list shows the orders of today with their number" --check "python3 src/admin.py" --expect "one line for each order"` | One acceptance point. `--moved-to` moves it to another task |
| `team.py list-final product-manager 03 --traits "once,limit"` | Calls a checked list final and names its kinds of risk. `--traits "none: <why>"` |
| `team.py finish product-manager --task 03 --result done --subject "question 1 is settled" --well "quick" --settled "1=no, they are left out"` | Decides the questions of a report |

## Owners of documents

| Command | What it does |
|---|---|
| `team.py doc release-docs 03 --file README.md --state no-change --reason "nothing a reader sees changed"` | Records that a document needs no change |
| `team.py doc release-docs 03 --file README.md --state updated --commit <commit> --root .` | Records that it was updated |

## Merger, or the coordinator when there is no merger

| Command | What it does |
|---|---|
| `team.py candidate merger` | Joins the passed tasks on one commit; the development branch does not move. Task numbers after the role pick some |
| `team.py candidate merger --prove` | Plants the caught faults of its deep tasks again on that commit |
| `team.py candidate merger --move` | Moves the development branch to the checked commit and records each merge |
| `team.py landed merger 03 --branch dev --pr 3 --commit <merge commit> --root .` | Records a merge, once for each task in it. After a squash: `--head <verified commit>`. `--for documents` records the merge of documents |

## Quality

| Command | What it does |
|---|---|
| `team.py qa qa --commit <commit> --result pass --ran "listed goods, placed an order" --not-run "payment"` | Records a test of the whole product |

## Investigator

| Command | What it does |
|---|---|
| `team.py cause investigator 09 --seen-on <commit where it is wrong> --commit <with the failing test> --text "The sum is rounded twice" --sources src/sum.py --sure certain -- pytest -rA tests/test_sum.py` | Records why a fault comes, with a test that fails. The tool runs the test. The commit may add tests only, no repair |
| `team.py cause investigator 09 --not-seen "Ran the order test ten times, the total was right each time"` | Records that the fault could not be seen, and what was tried |
| `team.py known investigator --to A1-builder-1 --answer "The page does" --sources src/page.py --sure certain` | Answers a question about the code. The answer is kept with its files |

The card must say what was seen (`--bug`, under Coordinator). In a team without an investigator, the builder names the cause in its report: `team.py finish ... --cause "..."`.

## Coordinator

| Command | What it does |
|---|---|
| `team.py project coordinator --goal "Orders can be taken and listed" --done-when "The owner lists an order"` | The project. Also `--understanding`, `--agreed`, `--plan-agreed`, `--details`, `--builders`, `--reviewers`, `--host` |
| `team.py project coordinator --readiness` | What is missing for the planning, and what for the building |
| `team.py ready coordinator --topic data --field "place=development=invented"` | One answer of the list. `--owner-said` records your word, `--not-needed` leaves a row out with a reason, `--name` names a design |
| `team.py card coordinator 06 --title "Gift wrapping" --goal "A visitor can ask for gift wrapping" --needs 02 --holds src/gift.py --reviewer reviewer-1 --uses none` | Writes or changes a card. `--urgent "<why>"` puts it first |
| `team.py card coordinator 07 --share-after 06 src/gift.py "adds the price"` | Two tasks may change one file. 07 is merged after 06 |
| `team.py release coordinator first --targets 03,R2` | Names what must work. Then `team.py deadline coordinator --release first --by "2027-02-01 18:00"` records your time (UTC) |
| `team.py card coordinator 07 --need-add 06="src/price.py"` | Adds one need with what it is for. `--need-drop 06 --reason "..."` takes one off. `--replace-needs` is for a whole new list |
| `team.py card coordinator 07 --needs-interface 06` | 07 starts on the interface of 06, once it is recorded and read |
| `team.py card coordinator 06 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --decision D3` | Gives a card to a builder. `--decision` is for a start over the limit of started tasks |
| `team.py cards coordinator --from cards.csv` | Changes many cards from a file |
| `team.py route coordinator --all` | Makes the routine move of every card that waits with the coordinator |
| `team.py lacks coordinator 03` | Everything the task still needs before its start, its report and its verdict, with the role that owes each. Every role may ask it |
| `team.py card coordinator 03 --reach "shop order"` | How a user reaches what the task builds. `--reach "not yet: 07"` names the open task that will connect it |
| `team.py schedule coordinator` | Starts what can start now |
| `team.py owner coordinator --ask "Do visitors pay on the site?" --recommend "No" --default "no payment"` | A question to you. `--answer <question id> --text "No"` records your answer. A permission: `--permit "<action>" --for "<what>" --until "YYYY-MM-DD HH:MM"`; answer with `--given yes` or `no`, take back with `--withdraw <id>` |
| `team.py owner coordinator --answer <question id> --covered-by D3` | An earlier decision answers it. With `--ask`: `--object-by "<time>"` takes the default on that day, `--group looks` makes it part of a proposal |
| `team.py owner coordinator --answer-group looks --verdict approve --text "Yes"` | One word for a proposal. Also `changes` with `--but <id>="<answer>"`, and `return` |
| `team.py input product-manager --file notes.md --source "the meeting"` | Takes a text in point by point. The receipt of one point: `I1 --point 1 --as applied --where R3` |
| `team.py card coordinator 09 --bug "the sum is wrong"` | A repair: its report needs a test that was red before, and a cause |
| `team.py role coordinator --name investigator --model opus` | Adds the agent that finds causes and answers questions about the code |
| `team.py again coordinator --free builder-1 --reason "the list is there now"` | Lets a role start again that was held because nothing moved |
| `team.py owner coordinator --answer <question id> --text "You decide" --delegate-to product-manager` | Your answer that another role decides |
| `team.py decide coordinator --asked-by owner --question "How do visitors pay?" --decision "At the door" --reason "keeps it small" --by owner` | A decision. `--task 03` ties it to a task |
| `team.py only coordinator --tasks 03,04 --owner-said "Only these two"` | A limit. `--lift` ends it |
| `team.py pause coordinator --owner-said "Stop for today"` | Stops the team. `--roles builder-1` lets some roles rest, `--until "YYYY-MM-DD HH:MM"` (UTC) ends it by itself |
| `team.py resume coordinator --owner-said "Go on"` | Lets it go on. `--roles` for some roles |
| `team.py pause coordinator --roles builder-1 --reason "it waits for the new files"` | The coordinator's own order that a role rests. `resume` with the same words ends it |
| `team.py connect coordinator --name mail --kind service --where "secret MAIL_KEY in the environment" --scope "send messages" --owner-said "You may use it"` | An outside service you gave access to |
| `team.py role coordinator --name builder-2 --model sonnet --lane 2` | Model and lane of a role |
| `team.py setting coordinator --key main_after --value release` | Changes a setting. `team.py settings` lists them |
| `team.py setting coordinator --key work.needs_from --value pass` | When the next task may start: `done` (default), `pass` or `review` of the one before it. `work.stack_max` limits how many unfinished tasks stand on each other (3) |
| `team.py lesson coordinator --task 02 --text "Every page shows the order number" --check "none: a person looks at the page" --scope kind:code` | A lesson that becomes a rule. `--refuse`, `--retire` |
| `team.py lesson coordinator --retire all --keep L3,L9 --reason "rules of the time before"` | Takes many rules out of force. Also `--retire L1-L40` |
| `team.py earlier coordinator --merged all --reason "finished before the upgrade"` | Settles finished tasks of an older version. `--answered all` does it for old questions. Without an option it lists them |
| `team.py clear coordinator builder-2` | Marks an agent as answered |

## Used by the hooks, the save and the setup

You do not need these. They are here so that the list is complete.

| Command | What it does |
|---|---|
| `team.py turn` | Marks the start or end of a turn |
| `team.py turn-text` | Prints the brief, or one line when nothing changed |
| `team.py model` | Records the model of the chat |
| `team.py role-kind` | Prints the kind of a role |
| `team.py agent-state` | Prints the state of a role and the reason |
| `team.py check` | Checks the changed records before a save |
| `team.py after-join` | Makes the moves that are possible after a save, and names who is woken |
| `team.py replay` | Runs the commands of a role again when a save met other changes |
| `team.py board` | Builds the board and the dashboard |
| `team.py still` | Says why nothing moves and until when, for the runner |
| `team.py publish` | Runs your copy command for the dashboard |
| `team.py baseline` | Records at an upgrade where each card stands |

## Where the heavy tests run, and how fast the team is

| Command | What it does |
|---|---|
| `team.py ci coordinator` | Shows where the heavy tests run, the minutes and the cost of the month, and the last runs |
| `team.py ci coordinator --where ci --repository <owner/name> --workflow <file> --label <label> --month-most 20 --per-minute 0.01` | Sends them to a CI machine. `ci-then-local`: to your computer when the machine does not answer |
| `team.py ci coordinator --where local` | Back to your computer. Every record stays |
| `team.py ci coordinator --may-push --owner-said "..."` | Records your yes to push branches that begin with `check/`, and nothing else |
| `team.py ci coordinator --measure "<why>" --owner-said "..."` | Records your word that this machine decides alone, because no computer of the team can run the tests |
| `team.py ci coordinator --clean` | Deletes the check branches of the kit whose run is recorded |
| `team.py pace` | Tasks done, the middle time of each step, and where most cards stand |
| `team.py retract reviewer-1 07 --reason "..."` | Takes back a PASS that is not merged yet |

## Other programs of the kit

| Command | What it does |
|---|---|
| `../state/sync.sh coordinator "goal agreed"` | Checks, saves and shares the records |
| `../state/sync.sh coordinator --remake` | After a record was changed by hand or cannot be read: takes the shared copy and makes your unshared records again |
| `../state/checks.sh full` | Runs your project's checks. `quick`: the short set. `join`: the short commands for joined work. `queue`: who runs and who waits |
| `../state/checks.sh full --here` | On this computer, also when the heavy tests are set to run on a CI machine |
| `../state/checks.sh run -- <command>` | Runs a heavy command in the queue. `--light`, `--kind database`, `--limit <seconds>` |
| `../state/run.sh ../team 40 20` | Starts turns without a person: at most 40 turns and 20 US dollars |
| `python3 ../state/import_plan.py coordinator plan.csv --dry-run` | Shows what an import would do. Without `--dry-run`: imports |
| `.claude/hooks/session-start.sh builder-1` | A new chat stores its role. `--replace` gives a folder another role on purpose |

## The installer

`KIT=../software-factory-kit-3.5.1.sh`, in your project folder. `dev` is your development branch.

| Command | What it does |
|---|---|
| `bash "$KIT" . dev` | Installs, or upgrades an older version |
| `bash "$KIT" --runtime codex . dev` | Installs for Codex. `both`: for Codex and Claude Code. Without the option: Claude Code |
| `bash "$KIT" --verify . dev` | Changes nothing; shows each setting and where it comes from |
| `bash "$KIT" --full-tests . dev` | All tests of the kit first (half an hour or more, 1 GB free disk and another 1 GB for each processor), then the install |
| `bash "$KIT" --undo . dev` | Takes the last upgrade back, while nothing was saved after it |
| `bash "$KIT" --role builder-1` | Makes the folder of one role. `--team <folder>`, `--model <name>` |

---

← [Messages between agents](Messages-between-agents.md) · [Documentation](Home.md) · [Glossary](Glossary.md) →
