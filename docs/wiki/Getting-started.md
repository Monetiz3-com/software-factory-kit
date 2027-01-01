# Getting started

This page takes you from a project folder to a team that works. A person with some practice in a terminal does the install. After that, the owner needs only a chat and a browser.

![Five steps: install, save and upload, meet the coordinator, open the team, watch and decide](../images/start.svg)

## You need

- `git`, `bash` and `python3`, on Linux or a Mac. What ran on a Mac is on [Safety and limits](Safety-and-limits.md). To join passed work, git 2.38 or later.
- Claude Code, or Codex. This page shows Claude Code. For Codex, add `--runtime codex` to the install and go on with the [Codex setup](../../codex/README.md).
- A git repository with a first commit and a file that describes the project. If you have a task list, better still.
- With a code host: two accounts. One writes code, one approves it. The second may come later: you can plan without it, but not build.

Give the project a parent folder of its own. The kit puts the folders `state` and `team` beside your project folder.

## 1. Install

Put the installer file beside your project folder. Then, inside the project folder:

```bash
KIT=../software-factory-kit-3.5.1.sh
bash "$KIT" . dev
```

`dev` is the name of your development branch. The kit makes it when it does not exist.

The kit first checks that your computer can run it, in about a minute. If a check fails, it stops and changes nothing. Then it asks:

| Question | Example |
|---|---|
| Project name | Corner Shop |
| The goal in one sentence | Orders can be taken and listed |
| Done when (who sees what) | The shop owner lists an order taken a minute ago |
| File with the project details | docs/PRD.md |
| The task list, if you have one | plan.csv |
| Finished work goes to main after every task, or at release? | release |
| Account that writes the code | dev-login |
| Second account, which approves | review-login |

Press Enter to leave one open. The coordinator asks for it later.

At the end you see `Next steps`, the steps you do now, and `Checked with team.py doctor` with the number of faults. What is still blank is in `../state/.install.txt`.

## 2. Save and upload

If your repository has no server, make a folder the server first:

```bash
git clone -q --bare . ../shared.git && git remote add origin "$(cd .. && pwd)/shared.git"
```

Then:

```bash
git add -A && git commit -m "Software Factory Kit"
git push -u --atomic origin dev team-state
```

On a code host, protect the main branch, `dev` and `team-state` against overwriting and deleting. For the main branch and `dev`, ask for one approval by the second account.

After the whole setup the folders look like this. Each role has its own copy of the code and of the records:

```mermaid
flowchart TB
  P[parent folder] --> Y[your-project<br/>your repository]
  P --> S[state<br/>the records]
  P --> T[team]
  T --> C[coordinator<br/>code and state]
  T --> B[builder-1<br/>code and state]
  T --> R[reviewer-1<br/>code and state]
  T --> M[and so on]
```

## 3. Start the coordinator

```bash
bash "$KIT" --role coordinator
```

Open `../team/coordinator/code` in Claude Code. Accept the trust question; without it, Claude Code asks for permission at each command of the kit. Type:

```text
You are coordinator. Read CLAUDE.md and begin.
```

Stay there until it has printed `PREFLIGHT DONE`. Until then Claude Code may ask you for permissions.

The coordinator asks what is missing, says the goal back to you, and waits for your yes.

## 4. Start the others

```bash
bash "$KIT" --role product-manager
bash "$KIT" --role builder-1
bash "$KIT" --role reviewer-1
bash "$KIT" --role release-docs
```

Open one chat in each folder, with the first message that the command prints. With a code host, sign the reviewer's chat in with the second account.

The product manager writes the plan. The coordinator shows it to you. After your yes the first task starts.

## 5. Name your test commands

Tell the coordinator how your project is tested. It records the command, for example:

```bash
python3 ../state/team.py setting coordinator --key checks.full.tests --value "pytest -q"
```

## 6. Decide how chats wake up

No chat wakes by itself. Choose one:

- You type a short line in a chat that has something to do. The dashboard and the coordinator say which.
- Each chat waits at the end of its turn for new work:

  ```bash
  python3 ../state/team.py setting coordinator --key wait_seconds --value 600
  ```

- A runner in a terminal starts the turns, up to a number of turns and a sum of money:

  ```bash
  ../state/run.sh ../team 40 20
  ```

The last two were tested by scripts, not with real chats.

## 7. Watch

Open `../team/coordinator/state/DASHBOARD.html` in a browser. See [Dashboard](Dashboard.md).

---

← [Why it is different](Why-it-is-different.md) · [Documentation](Home.md) · [Owner's decisions](Owner's-decisions.md) →
