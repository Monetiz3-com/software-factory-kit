# Troubleshooting

Start with this. It names each fault and who does what:

```bash
python3 ../state/team.py doctor
```

```mermaid
flowchart TB
  A[Something is wrong] --> B[Run team.py doctor]
  B --> C{Does it name a fault?}
  C -- yes --> D[Do what the line says,<br/>or tell the coordinator]
  C -- no --> E{What do you see?}
  E --> F[A task does not start:<br/>team.py lacks NN]
  E --> G[Nothing moves:<br/>look at Waiting for you]
  E --> H[A command is refused:<br/>search its text on this page]
  D --> I[Still wrong: see Support]
  F --> I
  G --> I
  H --> I
```

## Install

| You see | Do this |
|---|---|
| `Git does not know your name and email` | Copy the two lines it prints, with your data, and run the install again |
| `state already exists and belongs to something else` | Give the project a parent folder of its own. The message prints the command |
| `The server (origin) cannot be reached` | Run it again when the server answers |
| `Git could not move to the branch dev` | Commit your open changes or put them aside, then run it again |
| `The kit does not work on this computer as it is. Nothing was changed.` | Open an issue with the lines above it. Remove private names and paths first |
| `NOT COMPLETE: an installed file still holds a placeholder` | Correct the line it names, then run the install again |
| `This repository has no server` after `--role` | Copy the two lines it prints. A folder on your computer is enough as a server |
| `The server does not hold both branches yet` | `git push -u --atomic origin dev team-state` |
| `The role could not be stored` after `--role` | Run it without `TEAM_STATE_DIR` in front, and take the half-made role folder away first |

## In a chat

| You see | It means | Do this |
|---|---|---|
| `Ignoring ... permissions.allow entries` | The folder is not trusted | Open the folder once in Claude Code and accept the trust question |
| `REFUSED ...` | A rule is not met | Read the rest of the line. It says what is missing. The agent does this by itself |
| `blocked: unknown role needs a role name` | The first message named no role | Type: You are builder-1. Read CLAUDE.md and begin. |
| `This folder holds the role ...` | One folder is one role | Use the folder of the other role |
| `BRIEF as before` | Nothing changed since the last turn | Nothing |
| `TO BE TAKEN OUT task ...` | You decided that finished work stays out, but it is already joined | A new task takes it out. The line says how to keep it instead |
| `BRIEF: what is new or changed` | The rest is as in the last turn | Nothing. `team.py brief <role>` prints all of it |
| `RESTS ...` | The coordinator or you let this role rest | Nothing, or say "go on" in the coordinator's chat |
| `KIT VERSIONS DIFFER` | The chat has the hooks of another version | Run `git pull` in the code folder of that role, in a terminal, and start the chat again. Some chats may not change files under `.claude` themselves |
| `PAUSED by the owner` | You stopped the team | Say "go on" in the coordinator's chat |
| A chat asks you a question about the project | Questions belong to the coordinator | Tell it to send the question to the coordinator |

## A task does not start

```bash
python3 ../state/team.py plan --next
```

What it still needs, all at once and with the role that owes it:

```bash
python3 ../state/team.py lacks coordinator 03
```

In the first list, the line of the task says why it waits: a need, an incomplete card, an acceptance list that is not final, a limit, a person, a pause, or a lane that no builder has.

## `no reviewer account is named (holds the building, not the planning)`

Go on with the plan. Before the first task starts, record the second account: `team.py project coordinator --reviewers <login>`.

## A task has its PASS and is not merged

It was built on another task that has no PASS, or that was sent back. This names the task and the reason:

```bash
python3 ../state/team.py route coordinator --all
```

## Codex does not start a role

The launcher says what is missing: trust in the project, the review of its five hooks, a model or a permission profile. This checks a role without starting it:

```bash
python3 ../team/coordinator/code/.codex/start-role ../team/coordinator --doctor
```

## Nothing moves

1. Look at **Waiting for you** on the dashboard.
2. Look at the agents. A chat that is *not started* needs its first message. A chat that is *stalled* may need a new chat: see [FAQ](FAQ.md).
3. No chat wakes by itself. See [Getting started](Getting-started.md), step 6.

## The dashboard shows old numbers

You may be looking at the copy beside your project. Open `../team/coordinator/state/DASHBOARD.html`, or refresh the copy from your project folder:

```bash
git -C ../state pull origin team-state
```

## A save is refused

The line names the file and the reason. Do not repair the state folder by hand and do not reset it. The agent repeats its command in a form that is allowed, or drops it:

```bash
python3 ../state/team.py unsaved builder-1
python3 ../state/team.py unsaved builder-1 --drop 1 --reason "not needed any more"
```

A save that waited 15 minutes for its turn stops and says so. Run it again; nothing is lost.

A save that was stopped half way loses nothing. The next save says so and makes the records again that were not shared.

If a record was changed by hand or cannot be read, this takes the shared copy and makes your records that were not shared yet again, by their own commands:

```bash
../state/sync.sh builder-1 --remake
```

## After an upgrade, old work stands as open

The cycle of the coordinator prints a line for finished tasks and for questions of the version before, with the command. Look at the list first, then settle all of it with one reason:

```bash
python3 ../state/team.py earlier coordinator
python3 ../state/team.py earlier coordinator --merged all --reason "finished before the upgrade"
python3 ../state/team.py earlier coordinator --answered all --reason "answered before the upgrade"
python3 ../state/team.py lesson coordinator --retire all --keep L3,L9 --reason "rules of the time before"
```

## An upgrade stops

| You see | Do this |
|---|---|
| `STOPPED ... needs up to ... MB in the temporary folder` | Make room on the disk, or name a temporary folder on another disk with `export TMPDIR=<folder>`, then run it again |
| `BUSY ... could not be judged` | The computer had too much else to do for this test. No fault was found and the install goes on |
| `These chats hold work that the others do not have yet` | In each folder it names, run `./sync.sh <role> "before the upgrade"`, then upgrade again |
| `SKILL.md.kit-3.5.1` lies beside a skill | Your project has its own text for this role. Put your lines into `PROJECT.md` of that skill, take over the new file, run `bash .claude/hooks/check-skills.sh`, then the setup again |
| The upload of the upgrade is refused | Somebody saved meanwhile. In the `state` folder run `./sync.sh coordinator "the upgrade"`, then upload again |

## The checks say `not_run`

No test command is named yet. **Coordinator:**

```bash
python3 ../state/team.py setting coordinator --key checks.full.tests --value "pytest -q"
```

## The checks say `NOT A RESULT`

A time-out on a busy computer, or a full disk. It says nothing about the task. Run the check again. A test that fails by itself is a failure, however busy the computer is.

## The heavy tests do not run on the CI machine

```bash
python3 ../state/team.py ci coordinator
python3 ../state/team.py doctor
```

The first shows the setting, the runs and the money of the month. The second names what is wrong: the sign-in, a workflow that cannot be started by hand, a machine label that does not exist, or your yes that is missing. One run on this computer: `../state/checks.sh full --here`. Back for good: `team.py ci coordinator --where local`.

## The checks wait

At first one heavy run at a time is allowed on a computer. Short runs and database runs have places of their own. This shows who has the place, and a larger number when the computer has room:

```bash
../state/checks.sh queue
```

---

← [Glossary](Glossary.md) · [Documentation](Home.md) · [FAQ](FAQ.md) →
