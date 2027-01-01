# Usage

**You need no commands for daily work.** Talk to the coordinator's chat in your own words. It knows the commands.

![What always waits for you, what goes by a default unless you object, and what the team settles itself](images/decide.svg)

| You want to | Say to the coordinator, for example |
|---|---|
| Start something new | "I want visitors to be able to ask for gift wrapping. I will see it on the order." |
| Know the state | "Where are we, and what waits for me?" |
| Change the order | "The payment page first, it is urgent." |
| Work on a few things only | "Only tasks 3 and 4 this week." |
| Take something back | "We do not need gift wrapping any more." |
| Know why | "Why did task 5 come back twice?" |
| Release | "Yes, this may go to the main branch." |
| Stop and go on | "Stop for today." "Go on." |
| Run heavy tests in the cloud | "Run the heavy tests on our CI machine, at most 20 a month." |
| Know what is forecast | "When can we use the first part, and what will it cost to run?" |
| Know whether it is fast | "How fast is the team, and where does work wait?" |

You set up a project once, with two commands: see [the start](#a-new-project). The rest of this page is for looking things up.

# By situation

**In short.** Find your situation, copy the command, compare what you see. You run the commands marked **You** in a terminal. The commands marked **Coordinator** are typed by the coordinator's chat after you told it what you want. You can also read them to understand what it does.

Two things hold for the whole page:

```bash
KIT=../software-factory-kit-3.5.1.sh
```

- `KIT` names the installer file. It lies beside your project folder. Set it once in each new terminal, inside your project folder.
- Every `python3 ../state/team.py ...` runs in a folder of code that has a `state` folder beside it: your project folder, or `../team/<role>/code`.

Task numbers, names and texts are examples. Many paths in the output are shortened here.

## Start and stop

### A new project

**You.** The repository needs a first commit.

```bash
bash "$KIT" . dev
```

You see three checks run, in about a minute. Then come the questions, `Settings recorded`, and at the end `Next steps` and `Checked with team.py doctor`. The last lines are the steps you do now. What is still blank, and how the parts work, is in `../state/.install.txt`. An answer you leave open is asked again by the coordinator. If you see `STOPPED, nothing was changed`, the line after it says what to do.

`--full-tests` in front of the folder runs all tests of the kit first. That takes half an hour or more, and free disk space of 1 GB plus 1 GB for each processor. It is meant for people who maintain the kit.

If the repository has no server, make a folder on your computer the server:

```bash
git clone -q --bare . ../shared.git && git remote add origin "$(cd .. && pwd)/shared.git"
```

Then save and upload:

```bash
git add -A && git commit -m "Software Factory Kit"
git push -u --atomic origin dev team-state
```

Make one folder for each role and open one chat in each:

```bash
bash "$KIT" --role coordinator
bash "$KIT" --role product-manager
bash "$KIT" --role builder-1
bash "$KIT" --role reviewer-1
bash "$KIT" --role release-docs
```

You see `Made the folder of ...` and `First message for its chat: You are ... Read CLAUDE.md and begin.` Start the coordinator first and alone. Stay with each new chat until it has printed `PREFLIGHT DONE`: that is when Claude Code asks for its permissions.

### With Codex

**You.** The same installer sets up Codex, or both:

```bash
bash "$KIT" --runtime codex . dev
bash "$KIT" --runtime both . dev
```

Then make each role folder with the model it uses. The command prints how to start the role:

```bash
bash "$KIT" --runtime codex --role coordinator --model <model>
```

Codex asks you to trust the project and to review its five hooks. A role also needs a permission profile. The [setup guide](../codex/README.md) has each step. One role folder belongs to one program: Claude Code or Codex.

### A project that already has code

**You.** The same command. Finish or put aside open changes first.

```bash
bash "$KIT" . dev
```

You see `KEPT your CLAUDE.md` when you have one. The kit's rules are then in `CLAUDE.kit-3.5.md`: copy them into your file, keep your own lines, delete the copy. Your `.claude/settings.json` keeps its lines, and the kit's are joined in.

To keep the team rules out of your `CLAUDE.md`:

```bash
KIT_RULES=.claude/rules/team.md bash "$KIT" . dev
```

If your development branch has another name, write it in place of `dev`.

### What is missing before we can start

**Coordinator.**

```bash
python3 ../state/team.py ready coordinator
```

You see what the plan, the building and a merge still wait for, who takes care of each, and in the last line the next step. In a new project the work waits for this list. What needs your word also stands on the dashboard. Say it in the coordinator's chat:

```bash
python3 ../state/team.py ready coordinator --topic architecture --field "choice=One server" --owner-said "One server is enough"
```

### What did it use

**Coordinator.**

```bash
python3 ../state/team.py usage
```

You see the tokens of each agent and the model that answered. Tell the coordinator the prices of your models to see the cost. It is a sum of tokens and your prices, not a bill.

### No reviewer yet

**Coordinator.** On a code host the plan can be made before the second person has an account.

```bash
python3 ../state/team.py project coordinator --readiness
```

You see `holds the building, not the planning` behind each missing account. Builders get no work until two different accounts are recorded: `team.py project coordinator --reviewers <login>`.

### An existing task list

**Coordinator**, or you before the start. First look, then import:

```bash
python3 ../state/import_plan.py coordinator plan.csv --dry-run
python3 ../state/import_plan.py coordinator plan.csv
```

You see one line for each card and a last line with the counts. `NOT MAPPED` names what the product manager has to add.

### Install without questions

**You.** Write the answers in front of the command:

```bash
KIT_NAME="Shop" KIT_GOAL="Orders can be taken and listed" \
KIT_DONE="The shop owner lists an order taken a minute ago" \
KIT_DETAILS=docs/PRD.md KIT_PLAN=plan.csv \
KIT_BUILDER=dev-login KIT_REVIEWER=review-login \
bash "$KIT" . dev
```

You see `Project 'Shop' recorded`. What is missing is listed. More answers: `KIT_MAIN_AFTER` (`task` or `release`), `KIT_HOST` (`local`, `github`, `gitlab`, `other`), `KIT_TRACKER` (`issues` or `none`), `KIT_RULES`, `KIT_DOCS`.

### Upgrade

**First, every chat saves.** Ask each chat to save, or do it yourself in each role folder:

```bash
( cd ../team/builder-1/state && ./sync.sh builder-1 "before the upgrade" )
```

The upgrade replaces the state tool. When a role folder on this computer holds work that is not shared, the upgrade stops and names the folder. It cannot see folders on another computer: ask there.

**You.** Choose a quiet moment, when no task is in the middle of a step. Look first, then upgrade with the installer of the new version:

```bash
bash "$KIT" --verify . dev
bash "$KIT" . dev
```

The first command changes nothing and shows each setting. The second keeps your records. If you changed the rules file, the differences are printed. At the end it prints what to do next: save and upload as after the install. After an upgrade from a version before 3.1 the scheduler is off. To turn it on, tell the coordinator:

```bash
python3 ../state/team.py setting coordinator --key schedule --value auto
```

To take the upgrade back, as long as nothing was saved with the new version:

```bash
bash "$KIT" --undo . dev
```

The upgrade asks whether the team is stopped now. Say yes when no chat works: then no chat is called silent, until you say "go on".

The upgrade prints the command that takes it back before it changes anything. If your role folders are not in `../team`, add `--team <folder>` to the upgrade. All changes and what to do about them are in [UPGRADE.md](../software-factory-kit/UPGRADE.md) of the kit.

### Is everything in place?

**You** or any role:

```bash
python3 ../state/team.py doctor
```

You see lines with `ok`, `NOTE` and `FAULT`. Each fault says who does what.

## Work with the team

### Agree the goal and the plan

Say it in the coordinator's chat, in your own words. **Coordinator** records it:

```bash
python3 ../state/team.py project coordinator --understanding "Goal: orders are taken and listed. Out: payment. Risk: none open."
python3 ../state/team.py project coordinator --agreed "Yes, that is the goal"
python3 ../state/team.py project coordinator --plan-agreed "Yes, build it in this order"
```

After the second command you see `The project is complete.` The third comes later: it is refused until the product manager has made the plan, and the refusal names what is missing.

### Give the team a task

Tell the coordinator what you want and how you will see that it is finished. For example: "A visitor can ask for gift wrapping. I see it on the order."

**Coordinator** writes the card:

```bash
python3 ../state/team.py card coordinator 06 --title "Gift wrapping" --goal "A visitor can ask for gift wrapping" --lane 2 --needs 02 --holds src/gift.py --requirements R2 --reviewer reviewer-1 --uses none
```

You see `Card of task 06 written`. The product manager adds the acceptance list. The task starts when it is complete and a builder is free.

### Plan ahead

**Coordinator** or **product manager** writes down what is known before the first task exists. You see it on the dashboard:

```bash
python3 ../state/team.py note product-manager --kind first-use --text "Two weeks, if the review starts this week"
python3 ../state/team.py note product-manager --kind risk --text "the supplier may be late"
```

Which acceptance lists are needed next, and who owes them:

```bash
python3 ../state/team.py runway
```

### Finish by a given time

```mermaid
flowchart TB
  A[You name what must work<br/>and by when] --> B[The tool finds every<br/>task behind it]
  B --> C[It measures five limits:<br/>lists, hands, longest chain,<br/>longest task, computer]
  C --> D{Is the time<br/>probable?}
  D -- yes --> E([Go on. It computes<br/>again at each save])
  D -- no --> F[The smallest change<br/>that meets it]
  F --> C
```

Say what must work, and by when. **Coordinator:**

```bash
python3 ../state/team.py release coordinator first --targets 03,R2 --owner-said "orders must be listed"
python3 ../state/team.py deadline coordinator --release first --by "2027-02-01 18:00"
```

The first command names every task behind the goal and what is missing. The second one shows the five limits, the largest first, and the smallest change that meets the time. The time is in UTC. With fewer than 20 finished tasks you get a range only.

### Bring in notes, a document or a comment

Give the coordinator the text as a file. **Product manager:**

```bash
python3 ../state/team.py input product-manager --file notes.md --source "the meeting of Monday"
python3 ../state/team.py input product-manager I1 --point 1 --as applied --where R3
```

Each point gets a receipt: `applied`, `asked` or `declined`, with the place or the reason. Addresses and long numbers are replaced before the text is stored. A newer text of the same source: add `--next-version`, and only what is new comes in.

### Change a requirement in the middle of the work

See first what rests on it, then change it. **Product manager:**

```bash
python3 ../state/team.py impact product-manager R3
python3 ../state/team.py requirement product-manager --id R3 --text "the list shows the price"
python3 ../state/team.py impact product-manager R3 --task 05 --holds "the price was there already"
```

Only the tasks that rest on the old text wait. For each one say `--holds` or `--changed`.

### Repair a fault

```mermaid
flowchart TB
  A[Somebody saw<br/>a fault] --> B[A test that fails<br/>because of it] --> C[The cause] --> D[The repair:<br/>the same test passes] --> E[The reviewer<br/>judges both]
```

**Coordinator**, on the card, then the **builder**:

```bash
python3 ../state/team.py card coordinator 09 --bug "the sum of two orders is wrong"
python3 ../state/team.py prove builder-1 09 --point A1 --red-on <commit where it is wrong> --commit <repair> -- <test command>
```

The report also names the cause: `--cause "..."`.

With an investigator in the team, it finds the cause first, and the builder repairs on its test. **Coordinator** once, then the **investigator**:

```bash
python3 ../state/team.py role coordinator --name investigator --model opus
python3 ../state/team.py cause investigator 09 --seen-on <commit where it is wrong> --commit <with the failing test> --text "<why it comes>" --sources src/sum.py --sure certain -- <test command>
```

### Ask how the product works

Any role asks, the investigator answers from the code, and the answer comes back to who asked:

```bash
python3 ../state/team.py known builder-1 --question "Who rounds the total?"
python3 ../state/team.py known investigator --to A1-builder-1 --answer "The page does" --sources src/page.py --sure certain
```

### See what works

```bash
python3 ../state/team.py proven
```

One line for each requirement, with the points that passed. The dashboard shows the same.

### Start the next task earlier

Normally a task starts when the one before it is Done. Tell the coordinator if you want it earlier. **Coordinator:**

```bash
python3 ../state/team.py setting coordinator --key work.needs_from --value pass
```

`pass` starts it after the PASS, `review` already after the report. `done` is the normal order. The merge still waits for the task before it.

### Take a task back

Tell the coordinator. It records your decision, then cancels the card. The first command prints a number, here `D2`, and the second names it:

```bash
python3 ../state/team.py decide coordinator --task 06 --asked-by owner --question "Do we need gift wrapping?" --decision "No, not in this version" --reason "nobody asked for it" --by owner
python3 ../state/team.py card coordinator 06 --status Cancelled --decision D2
```

### Answer a question

The coordinator asks you in its chat. Answer there. It records the question and your words:

```bash
python3 ../state/team.py owner coordinator --ask "Do visitors pay on the site?" --recommend "No, they pay at the door" --default "no payment on the site"
python3 ../state/team.py owner coordinator --answer <question id> --text "Right, no payment in the first version"
```

The first command prints the question id. You see the question on the dashboard under "Waiting for you" until it is answered.

To be asked less often, tell the coordinator. It can close a question with a decision you made before (`--answer <id> --covered-by D3`), name a day on which the default is taken unless you object (`--object-by "2027-02-01 18:00"`), and put questions that belong together into one proposal (`--group looks`). You settle a proposal with one word:

```bash
python3 ../state/team.py owner coordinator --answer-group looks --verdict approve --text "Yes, all of it"
```

Money, permissions and the main branch are never settled this way.

### Approve

| What | Where you do it |
|---|---|
| Goal and plan | In the coordinator's chat |
| A single change, with a code host | The reviewer's account approves it on the host, after the PASS |
| Work for the main branch | In the coordinator's chat, and on the code host if it asks for your approval |

If every finished task may go to the main branch without a new question, say so once. **Coordinator:**

```bash
python3 ../state/team.py setting coordinator --key main_after --value task
```

You see on the dashboard how many tasks are on the main branch.

**Without a code host** nobody but you moves the main branch. When finished work is ready for it, the list of what waits for you names the tasks and the exact command: one `git` line to type in your code folder. The next save of the coordinator reads the move from git and records it. While something stops the move (a task you decided against that is still in the development branch, an open question, a missing test run, or a main branch that is ahead), the list says what, and prints no command.

### Work on some tasks only

Say it to the coordinator. **Coordinator:**

```bash
python3 ../state/team.py only coordinator --tasks 03,04 --owner-said "Only these two this week"
python3 ../state/team.py only coordinator --lift --owner-said "Everything again"
```

You see `Limit stored` and `Limit lifted`. After the lifting the plan needs your yes again.

### Stop and go on

Say "stop" to the coordinator. **Coordinator:**

```bash
python3 ../state/team.py pause coordinator --owner-said "Stop for today"
python3 ../state/team.py resume coordinator --owner-said "Go on"
```

Each role reads `PAUSED by the owner` and ends its turn. You can also let only some roles rest: see [Owner's decisions](wiki/Owner's-decisions.md).

### Look at the dashboard

**You.** Open this file in a browser:

```text
../team/coordinator/state/DASHBOARD.html
```

It is as new as the last save or update of that folder. What waits for you is near the top. The copy in the folder `state` beside your project does not follow by itself. Refresh it from your project folder:

```bash
git -C ../state pull origin team-state
```

### See one task from start to end

```bash
python3 ../state/team.py history 02
```

You see its step, its verified commit, its approval, its merge, its documents and each message.

## Change the team

### Open one role

**You:**

```bash
bash "$KIT" --role qa
```

You see the folder and the first message. The command can be repeated: a folder that exists is left as it is.

### Add a builder

First see whether a second builder has something to do:

```bash
python3 ../state/team.py plan --chain
```

You see the longest chain and the number of tasks that are free to start. If tasks are free, **you** make the folder and open the chat:

```bash
bash "$KIT" --role builder-2
```

**Coordinator** gives it a lane, the group of tasks it works on:

```bash
python3 ../state/team.py role coordinator --name builder-2 --model sonnet --lane 2
```

A task with a lane starts only when a builder has that lane. So `builder-1` needs `--lane 1` the same way.

### Replace a chat that stopped

**You.** Open a new chat in the same folder, here `../team/builder-1/code`, and type:

```text
You are builder-1. Read CLAUDE.md, run team.py takeover builder-1 and continue.
```

The chat prints what the role holds and goes on. You do not have to explain anything.

### Two projects on one computer

Give each project a parent folder of its own. This is the simple way:

```text
work/shop-home/shop/
work/blog-home/blog/
```

If two projects must share a parent folder, name another folder for the records at the install, and another team folder for the roles:

```bash
TEAM_STATE_DIR="$(cd .. && pwd)/blog-state" bash "$KIT" . dev
bash "$KIT" --role builder-1 --team ../blog-team
```

`TEAM_STATE_DIR` belongs in front of the install and of an upgrade of that project, not of `--role`. A role folder has its own records. Without it, the install stops and changes nothing when the folder `state` belongs to another project. For an upgrade of the second project, also give its team folder:

```bash
TEAM_STATE_DIR="$(cd .. && pwd)/blog-state" bash "$KIT" --team ../blog-team . dev
```

### Let the team work without you

**You.** Install Claude Code for the terminal and make the role folders first. Then, from your project folder:

```bash
../state/run.sh ../team 40 20
```

The numbers are the most turns and the most US dollars. You see `turn 1: ...` for each turn it starts. It ends at the limit of turns or money. When nothing moves, it waits for a rest or a usage limit that ends at a known time. Otherwise it stops and says what a person has to do. With Codex, use the launcher from the [setup guide](../codex/README.md) instead; it takes a number of turns and no sum of money.

Turns cost money. The money limit relies on the cost that Claude Code reports, and it was tested only with a stand-in.

## Remove the kit

**You.** Close the chats first, and look that no chat has unsaved work:

```bash
for d in ../team/*/code; do git -C "$d" status --short --branch; done
```

The kit has no command to remove itself; these are plain git commands. The first keeps the records under a name, in case you want them later.

```bash
git tag team-state-archive team-state
git worktree remove ../state
git branch -D team-state
git push origin --delete team-state
```

If your code host protects `team-state`, take that rule away first.

Then take the kit's files out of the development branch. If you committed them alone, as "Software Factory Kit", one command does it:

```bash
git revert --no-edit "$(git log --format=%h --grep='^Software Factory Kit$' -1)"
```

If you upgraded or changed these files since, delete them by hand: the kit's folders under `.claude/`, its lines in `.claude/settings.json`, and its rules in `CLAUDE.md`. At last, delete the folder `../team`.

---

[README](../README.md) · [Documentation](wiki/Home.md) · [What an agent is](AGENT-DEFINITION.md) · [Architecture](ARCHITECTURE.md) · [Build flow](BUILD-FLOW.md) · [Product description](PRD.md)
