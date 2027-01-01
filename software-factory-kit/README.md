# Software Factory Kit 3.5.1

**A software team made of AI agents. You say what you want. They plan it, build it, check each other's work and show you proof. You decide what ships.**

A way to run a software project with several Claude Code or Codex chats that work as one team: a coordinator, a product manager, builders, reviewers, a release and documents role, and when needed an infrastructure role, a quality (QA) role and a merge role. The team writes down every step in your project's storage. If a chat stops, a new chat reads those notes and carries on. This works for ten tasks and for ten thousand.

## Install

Put the installer beside your repository, not inside it: a file inside would be saved with your code. Then, from the root of your git repository:

```bash
bash ../software-factory-kit-3.5.1.sh . dev
```

The same command upgrades an older version. For Codex, put `--runtime codex` in front of the folder, or `--runtime both` for both programs. The Codex setup guide is part of `GUIDE.md`.

Setup asks for the project name; the goal; how you will know it is finished (for example: "the shop owner can list an order taken a minute ago"); the file that describes the project; the task list if you have one; and the two accounts: one that writes the code and one that approves merges. No task can start until these are recorded and its builder has read them.

If the installer cannot ask you questions (it runs unattended), write the answers in front of the command:

```bash
KIT_NAME="Shop" KIT_GOAL="Orders can be taken and listed" KIT_DONE="The shop owner lists an order taken a minute ago" \
KIT_DETAILS=docs/PRD.md KIT_PLAN=plan.csv KIT_BUILDER=dev-login KIT_REVIEWER=review-login \
bash ../software-factory-kit-3.5.1.sh . dev
```

The task list is a CSV file, a markdown table, JSON or YAML, or a folder with one file for each task.

Each chat works in a folder of its own. After you uploaded the two branches, this makes the folder of one role and prints the first message for its chat:

```bash
bash ../software-factory-kit-3.5.1.sh --role builder-1
```

Open each role folder once in the product and accept the trust question; otherwise the product ignores the kit's allow list and asks at every command. `python3 ../state/team.py doctor` says what an install still lacks.

The lifecycle protects against a role that skips or reorders a step with the kit's tools, by mistake or to save time, and against a card changed by hand. It cannot protect against someone with direct write access to the shared branch who rewrites the records of other roles and goes around the hooks.

## What happens next

- When you open a chat for the first time, stay with it until it has printed `PREFLIGHT DONE`. It runs the commands it will need, so the product asks for its permissions while you are there.
- After that you talk only to the coordinator chat. When a chat still needs something that only you can press, the coordinator names it first in its list `WAITS FOR A PERSON`.
- The coordinator asks what is unclear, tells you the goal in its own words, and waits for your yes.
- Then it shows you the plan and waits for your yes again. Only then does building start.
- A second account approves every change. Sign the reviewer chat in to your code host with that second account.
- Work reaches your main branch only with your approval: each time, or once at the start for every finished task.
- The merge role merges. If you start no merge chat, the coordinator merges.
- A task is Created, then passes eight steps in a fixed order, from Assign to Select next work. No agent can skip one; the only way around is your own word, which the coordinator records and the dashboard shows.
- In a new install the tool itself makes the routine moves (it sends a report to the reviewer, opens the merge after a pass, starts the next task of each lane), so no lane waits for the coordinator. After an upgrade from a version before 3.1 this is off until the coordinator turns it on: `python3 ../state/team.py setting coordinator --key schedule --value auto`.
- To see how the project stands, open the file `../team/coordinator/state/DASHBOARD.html` (seen from your repository; another team folder has it in the same place). The coordinator's chat builds it anew at each save. It shows the health, the goal, the key numbers, what waits for you, challenges and open questions, every task and how tasks are connected, the architecture and its flows, every agent, decisions, lessons and documents owed.

## What is in the kit

| Path | What it is |
|---|---|
| `setup.sh` | Install or upgrade, in one script |
| `GUIDE.md` | The full guide: how the team works, every file, every command, what is proven. Setup keeps a copy in `kit-guide` in the state folder |
| `UPGRADE.md` | Notes for a project that already has the kit |
| `ARCHITECTURE.md` | The plan every change of the kit is held against: ten core parts and the module that owns each, how a task moves, the seven states of an agent, the table of message types, the owner's standing rules and where each is enforced. `python3 team-state/check_arch.py` reads the code against it |
| `dev/` | Files for your development branch: `CLAUDE.md`, ten skills, hooks, settings, two checker agents |
| `team-state/` | The state tool for the branch `team-state`, with its tests |

## Remove the kit

Close the chats first, and look that no chat has unsaved work:

```bash
for d in ../team/*/code; do git -C "$d" status --short --branch; done
```

The records of the team go with these lines, from the root of your repository. The first keeps them under a name, in case you want them later:

```bash
git tag team-state-archive team-state
git worktree remove --force ../state
git branch -D team-state
git push origin --delete team-state
```

When your code host protects `team-state`, take that rule away first. Then take the kit's files out of the development branch. If you saved them in a commit of their own, with the text setup names, one line does it:

```bash
git revert --no-edit "$(git log --format=%h --grep='^Software Factory Kit$' --grep='^Agent team kit$' -1)"
```

If you upgraded the kit or changed these files since, delete them by hand: the kit's folders under `.claude/`, its lines in `.claude/settings.json` and its rules in `CLAUDE.md`. At last delete the folder `../team`.

## Tests you can run

```bash
(cd ../state && ./selftest.sh && ./attack.sh && ./test_tools.sh && ./e2e.sh)
```

```bash
.claude/hooks/test-hooks.sh
```
