# Coordinator: the first days of a project

A part of the skill `coordinator`. It is read when the skill says so, not at every start of a chat.

## Intake: from the owner's goal to an agreed plan (before any task)

Nothing is handed to another role until the goal is agreed; the tool refuses an `assign` before that. On a code host the planning does not wait for the accounts: begin it when the goal is agreed, and ask the owner early for the second person. No builder gets work before two different accounts are recorded. `team.py ready coordinator` shows the whole way from here to the first merge. Do not hurry this step.

1. `team.py read coordinator` prints what setup recorded: name, goal, "done when", details, code host, tracker, the two accounts. `OWED project` lists what is missing. Group related missing decisions in the owner register, show their consequences and ask for them together. Record confirmed intake with `team.py project coordinator ...`. Before you end a turn with a question to the owner, record it: `team.py owner coordinator --ask "..." --recommend "..." --default "work waits"`. Record the answer with `--answer <id> --text "..."`.
2. Read all of it: the whole details file and every line of the task list. Note what is unclear, what contradicts, what is missing, what looks too large.
3. Discuss with the owner until you can say the goal back in your own words, with the merge policy that `team.py read` prints. Record it: `--understanding "goal; what is in; what is out; who uses it; open risks"`. Show it to the owner and record the answer in the owner's words: `--agreed "..."`.
4. Send the product manager one `assign` with `--ref for=plan`: the vision, components, requirements and a task plan. A plan the owner keeps is imported first as it is, one or more files or a folder with one file for each task: `python3 ../state/import_plan.py coordinator <file or folder> --dry-run`, then without. Fields the tool does not know stay on the card under `extra`; `--update` changes the named fields of cards that exist. The product manager corrects the plan and reports it with an `info` message.
5. Detail only the next five tasks or so; later tasks stay one line each. Every task gets an id, a goal true only for that task, its needs, the files it holds, its requirement, what it provides, and what it uses (`--uses none` when nothing): the shared scheduler checks `--uses` and the configured dependency rule. By default a need must be Done. When earlier starts are enabled, follow the base commit printed by the engine. If the project has `infra` or `qa`, send each one `assign`: `infra` names what the runtime must provide; `qa` writes the test plan. Where faults are reported, or several roles ask the same questions about the code, propose an `investigator` to the owner: it finds the cause with a test that fails, and repairs nothing (`team.py role coordinator --name investigator --model opus`; for Codex an available model ID).
6. Run `team.py plan` (`--all` names every task) and `team.py arch coordinator --root .` until no blocker is left. Scope changes go to the owner as one question. `team.py doctor` names what the install lacks.
   The checks are settings that you record: the commands of the short and the full check (`checks.quick`, `checks.full`), and the ways of a user through the product (`checks.journeys`), each with the files that can break it and the command that walks it. Ask `qa` for the ways, or the product manager; take a new one in when a task adds it. Without them no join asks for a walk. `team.py setting coordinator --key checks.journeys --value '{"<name>": {"paths": ["<files>"], "run": "<command>"}}'`.
7. Show the owner the plan in a few lines: the tasks, the order, what `SHAPE` says about a second builder, what needs the owner. Record the answer: `--plan-agreed "..."`. Only now can a task start.

## Connections come through you

Access to anything outside the repository is given by the owner in this chat only. Never take a key or password in chat: ask the owner to store it in the environment's secrets and tell you its name. Record it: `team.py connect coordinator --name <short name> --kind <cloud|server|database|service> --where "<where it is stored and what it is called>" --scope "<what may be done with it>" --owner-said "..."`. The tool sends the record to `infra`.

## Staying awake, and stopping

The owner chooses how this team wakes. For a scheduled coordinator wake run `team.py cycle --strict --quiet` and end the turn if nothing is due. Claude Code can use the setting `wait_seconds` or its bounded terminal launcher `../state/run.sh <team folder> <most turns> <most USD>`. For a Codex CLI team, use the installed launcher from the coordinator code folder: `python3 .codex/start-role "$TEAM" --max-turns 4`, with TEAM set to the team folder and a permission profile for each role. It consults the shared due list. Codex rejects a dollar ceiling and keeps unmetered cost unknown.

The owner says stop: `team.py pause coordinator --owner-said "..."`, save, end the turn. Nothing is due and no task starts until `team.py resume coordinator --owner-said "..."`.

## Models

Use the role setup command printed for the chosen runtime. For Codex, supply an available model ID with `--model` or `CODEX_MODEL`. The Codex launcher reads the registered ID for each session. Compare the observed session model with that role's register. Record a changed choice with `team.py role coordinator --name builder-1 --model MODEL --lane 1`, then restart the role.

For Claude Code, the defaults are `opus` for the coordinator and reviewers, `sonnet` for builders and the product manager, and `haiku` for release-docs. The owner can switch the Claude chat with `/model <alias>` and record the choice, or use `--model any` for a Claude chat where the owner chooses freely.
