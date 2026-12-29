# Architecture

**In short.** Several chats work on one project. They never rely on what another chat said. Everything that counts is a record on a branch of your repository. One tool checks each record, moves each task by one table, and builds every view from the records.

This page explains the design. [Build flow](BUILD-FLOW.md) follows a task through it. The kit's own `ARCHITECTURE.md` is the detailed version for people who change the code.

## The ideas behind it

1. Records are the only truth. A fact that no record holds does not exist for the team.
2. One role writes a record, once, and the record names that role.
3. One table says every move a task may make.
4. A move needs proof, and the proof is a record of the role that owns the step.
5. The coordinator decides. The tool routes. A routine move does not wait for a decision.
6. The owner's word is a record too. It is the only way around the table.
7. Everything the owner sees is built from records.
8. Where the tool cannot check something, it says so.

## The parts

| Part | What it is | Who owns it |
|---|---|---|
| Records | Small files on the branch `team-state`, one for each fact: cards, messages, verdicts, proofs, decisions, lessons | The role that writes each one |
| Roles and identity | One folder holds one role. The stored role wins over anything typed later | The folder; the coordinator records the kind and the model |
| Life of a task | Created and then eight steps, one table of moves, and the proof for each move | The tool |
| Scheduler and routing | Makes the routine moves and sends each duty to the role that has it | The tool; the coordinator sets it on or off |
| Plan and settings | What may start and why not; every setting in one table | The coordinator; the product manager for requirements, components and lists |
| Checks | Your project's own test commands, run through one queue on each computer, or on a CI machine for exactly one commit; a run is recorded for a version of the code, so it need not be repeated | The coordinator names them; reviewer, merger and quality run the full set, unless you set `checks.full_by` |
| Views | The brief, the cycle, the plan report, the doctor, the dashboard | Nobody: they are built, never edited |
| Hooks | Small scripts that Claude Code runs around a turn | The installer places them; no agent edits them |
| Install and upgrade | One script for both | You start it |
| Runner and local marks | Optional loop that starts turns without a person; notes that stay on one computer | You start it |

```mermaid
flowchart TB
  subgraph role [Folder of one role]
    CODE[code: your repository]
    STATE[state: branch team-state]
    HK{{hooks in code/.claude}}
  end
  CHAT[Claude Code chat] --> HK
  HK --> TOOL[state/team.py]
  TOOL -- writes a checked record --> STATE
  STATE -- sync.sh --> SERVER[(Server of the repository)]
  SERVER --> OTHER[Folders of the other roles]
  CHAT -- branches --> CODE
  CODE -- git push --> SERVER
  STATE --> VIEW[Dashboard and board]
```

## The folders

After the install and `--role`, a project looks like this:

```text
parent folder/
  your-project/            your repository, on the development branch
  state/                   the records: branch team-state
  team/
    coordinator/code/      the chat of the coordinator opens here
    coordinator/state/     its copy of the records
    builder-1/code/
    builder-1/state/
```

Each role has its own copy of the code and of the records, so chats do not overwrite each other's files. They share work through the server of the repository.

## The agents

Every chat is the same kind of agent. A role adds a skill file, a model and rights.

| Role | Needed | Its duty | It never |
|---|---|---|---|
| Coordinator | yes | Agrees goal and plan with you, assigns, decides, reports | builds, reviews |
| Product manager | yes | Requirements, components, acceptance lists | writes product code, merges |
| Builder | one or more | Builds one main task at a time | reviews or merges its own work |
| Reviewer | one or more | Verifies in a clean copy, gives the verdict; may add a missing test | repairs the work |
| Release and docs | yes | Keeps readme, guide, changelog and task list true | changes what the code does, merges |
| Merger | optional | Merges verified work and records it. Without it, the coordinator merges | writes code, approves |
| Quality (`qa`) | optional | Tests the whole product across tasks | fixes code, approves a merge |
| Infrastructure (`infra`) | optional | Owns what the software runs on | creates or deletes a paid resource without your recorded yes |

An agent is always in one of seven states: not started, ready, working, waiting, paused, stalled, replaced. The tool works the state out from the records.

## The shared record

```mermaid
flowchart LR
  A[An agent types a command] --> C{Does it fit<br/>the rules?}
  C -- no --> R[Refused, with the reason<br/>and what to do]
  C -- yes --> W[Record written]
  W --> S[Save: every changed record<br/>is checked again]
  S -- fault --> N[Nothing is shared;<br/>the file is named]
  S -- clean --> P[Joined with the records of the others<br/>and sent to the server]
  P --> K[The save names the role<br/>that has something to do]
```

- When two roles change different fields of one card, both changes stay.
- When they set the same field to different values, the save takes the shared copy, runs your commands on it again and names each one that is refused now.
- A text that looks like a key or a password is refused. The check knows common forms only.

### Messages

Agents do not write to each other freely. A message is a record with a type. A role writes to the coordinator, or gets a message from it. The tool itself sends the messages of the routine moves.

| Type | Sent by | Means |
|---|---|---|
| `assign` | coordinator or tool | This card or duty is yours |
| `handover` | the role that holds the step | The step is finished; here is the proof |
| `question` | any role | I need an answer |
| `blocker` | any role | I cannot go on; this is what I tried |
| `escalation` | any role | Somebody has to decide |
| `answer` | any role to the coordinator, or the coordinator | The reply to one message |
| `decision` | coordinator | This holds from now on |
| `info` | any role | For your information |

## A large project

The records grow for as long as the project lives. A command that reads all of them again gets slower every week, so each folder keeps, on its own computer, what it has read (`.kept/`). A file is read again only when it changed. The check of a save never uses this copy: it reads the records themselves.

## The hooks

| When | What the hook does |
|---|---|
| A session starts | Loads the records, stores the role, prints the state |
| A turn starts | Prints the brief: task, goal, next action, open messages. After the first turn, only what is new or changed |
| Before a shell command, a read or a search | Refuses forbidden pushes, commands on the never list, and private folders |
| A turn ends | Holds the turn while something is not saved, not read or not handed over. It holds at most three times in a row (setting `hold_limit`) |
| The chat is shortened | Says what must be kept |

The hooks work in a folder that holds a role. A folder you did not mark as trusted ignores the kit's list of allowed commands, so accept the trust question once.

## The scheduler

With the setting `schedule` on `auto`, which a new install has, the tool makes the routine moves inside the command of the role that did the work, and a save starts what is ready. The scheduler never merges and never decides. It starts no card that needs a person, no card that is not complete, and nothing during a pause. After an upgrade it is off until the coordinator turns it on.

## The dashboard

`DASHBOARD.html` is one file. It needs no network. The tool builds it at a save when something it shows has changed, or when a role's own line on it is older than 10 minutes. An open page reads the file again every 30 seconds. Nothing on it is typed by hand. See [Dashboard](wiki/Dashboard.md).

## Trust, and where it ends

| The kit can | The kit cannot |
|---|---|
| Refuse a move without its proof | Know whether the proof tells the truth |
| Find a card that was changed by hand | Stop someone who rewrites the records of several roles on the server |
| Refuse a plain push to the main branch in a role's chat | Replace the branch protection of your code host |
| Refuse to name one account as author and approver | Prove that two different people used them |
