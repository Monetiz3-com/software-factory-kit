# Coordinator: the first days of a project

A part of the skill `coordinator`. It is read when the skill says so, not at every start of a chat.

## Intake: from the owner's goal to an agreed plan (before any task)

Nothing is handed to another role until the goal is agreed; the tool refuses an `assign` before that. Do not hurry this step.

1. `team.py read coordinator` prints what setup recorded: name, goal, "done when", details, code host, tracker, the two accounts. `OWED project` lists what is missing. Ask the owner for each missing item here, one question at a time, and record it with `team.py project coordinator ...`. Before you end a turn with a question to the owner, record it: `team.py owner coordinator --ask "..." --recommend "..." --default "work waits"`. Record the answer with `--answer <id> --text "..."`.
2. Read all of it: the whole details file and every line of the task list. Note what is unclear, what contradicts, what is missing, what looks too large.
3. Discuss with the owner until you can say the goal back in your own words, with the merge policy that `team.py read` prints. Record it: `--understanding "goal; what is in; what is out; who uses it; open risks"`. Show it to the owner and record the answer in the owner's words: `--agreed "..."`.
4. Send the product manager one `assign` with `--ref for=plan`: the vision, components, requirements and a task plan. A plan the owner keeps is imported first as it is, one or more files or a folder with one file for each task: `python3 ../state/import_plan.py coordinator <file or folder> --dry-run`, then without. Fields the tool does not know stay on the card under `extra`; `--update` changes the named fields of cards that exist. The product manager corrects the plan and reports it with an `info` message.
5. Detail only the next five tasks or so; later tasks stay one line each. Every task gets an id, a goal true only for that task, its needs, the files it holds, its requirement, what it provides, and what it uses (`--uses none` when nothing): a task starts only when `--uses` is stated and every need is Done. If the project has `infra` or `qa`, send each one `assign`: `infra` names what the runtime must provide; `qa` writes the test plan.
6. Run `team.py plan` (`--all` names every task) and `team.py arch coordinator --root .` until no blocker is left. Scope changes go to the owner as one question. `team.py doctor` names what the install lacks.
   The checks are settings that you record: the commands of the short and the full check (`checks.quick`, `checks.full`), and the ways of a user through the product (`checks.journeys`), each with the files that can break it and the command that walks it. Ask `qa` for the ways, or the product manager; take a new one in when a task adds it. Without them no join asks for a walk. `team.py setting coordinator --key checks.journeys --value '{"<name>": {"paths": ["<files>"], "run": "<command>"}}'`.
7. Show the owner the plan in a few lines: the tasks, the order, what `SHAPE` says about a second builder, what needs the owner. Record the answer: `--plan-agreed "..."`. Only now can a task start.

## Connections come through you

Access to anything outside the repository is given by the owner in this chat only. Never take a key or password in chat: ask the owner to store it in the environment's secrets and tell you its name. Record it: `team.py connect coordinator --name <short name> --kind <cloud|server|database|service> --where "<where it is stored and what it is called>" --scope "<what may be done with it>" --owner-said "..."`. The tool sends the record to `infra`.

## Staying awake, and stopping

No chat wakes by itself. The owner turns on one of: an hourly wake-up of this chat ("Run `team.py cycle --strict --quiet`. If it prints nothing, end the turn at once. Otherwise run your every-turn routine."); the setting `wait_seconds` (`team.py setting coordinator --key wait_seconds --value 600`: each role's turn waits that long at its end and starts again when something is due); or, in a terminal, `../state/run.sh <team folder> <most turns> <most USD>`.

The owner says stop: `team.py pause coordinator --owner-said "..."`, save, end the turn. Nothing is due and no task starts until `team.py resume coordinator --owner-said "..."`.

## Models

Record the model of each role once: `team.py role coordinator --name builder-1 --model sonnet --lane 1`. Default: `opus` for you and the reviewers, `sonnet` for builders and the product manager, `haiku` for release-docs. Session start records each chat's model. A line `switch the chat of ...` names a chat on another model: ask the owner to type `/model <alias>` there. When the owner chose that model, record it instead (`--model <that one>`), or `--model any`: the owner chooses in the chat, and nobody is told.
