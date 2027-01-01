# Set up Software Factory Kit 3.5.1

A new owner can open a local coding session in the project, attach the project brief and give the assistant the kit repository URL. Ask it to rehearse installation in a disposable folder, report prerequisites, and show the exact project and coordinator folders. Use the coordinator chat for product decisions. The product manager prepares the plan, builders implement, reviewers verify, and the owner authorizes release. The coordinator and shared scheduler manage tasks. Infra is a separate role when the project needs it.

## Install and start a coordinator

Use a local Git working copy with Python 3 and Bash. Open Terminal or a coding session with local command execution. Check the tools there with `git --version`, `python3 --version`, `bash --version` and, for Codex, `codex --version`. On macOS, finish the command-line-tools prompt if Git requests it. Browser-only chat cannot install into a local working copy.

Set PROJECT and TEAM to absolute paths and MODEL to an available model in your Codex account. From the distribution root run the following. Review the staged project changes before committing.

```bash
codex/setup "$PROJECT" dev
git -C "$PROJECT" add -A
git -C "$PROJECT" diff --cached --stat
git -C "$PROJECT" commit -m "Install software factory roles"
git -C "$PROJECT" push -u --atomic origin dev team-state
codex/setup --role coordinator --model "$MODEL" --team "$TEAM" "$PROJECT"
codex --cd "$TEAM/coordinator/code"
```

Trust this checkout and review the five project hooks in `/hooks`. Exit that session. With a reviewed role-specific permission profile configured, start the coordinator:

```bash
export FACTORY_PERMISSION_PROFILE=factory-coordinator
python3 "$TEAM/coordinator/code/.codex/start-role" "$TEAM/coordinator"
```

Repeat role setup with the registered role name, including numbered builders and reviewers. Each role works in its own code folder and linked state worktree. Use the shared setup without a runtime flag for Claude, or use `bash software-factory-kit/setup.sh --runtime both "$PROJECT" dev` to install both adapters. Existing projects use the same installer for upgrades. Follow the printed rollback command while the state history is eligible for undo.

### Keeping project instructions during an upgrade

Keep project-specific role guidance in `.claude/skills/ROLE/PROJECT.md`. Both hosts see the combined instructions. The installer keeps unrelated skills and the project’s own AGENTS.md. If an existing SKILL.md uses a kit role name with different instructions, setup preserves it and puts the proposed version beside it as `SKILL.md.kit-3.5.1`. A role missing required instructions fails the final skill check. Read both files, preserve the project guidance in PROJECT.md, and merge it under the proposed skill’s Project additions heading. From the project root run `bash .claude/hooks/check-skills.sh` and repeat setup. In the collision rehearsal the skill check found the missing task loop and passed all nine skills after reconciliation.

## Permissions and unattended operation

The named Codex permission profile belongs to the operator. For a local bare origin, print a role-specific profile with `python3 codex/permissions.py "$TEAM/coordinator"`. Review its paths and add its tables to your Codex configuration. It opens whole folders and closes single files in them, because the Linux sandbox cannot open a file that does not exist yet. Closed are: the settings and hooks of Git and of the kit, the branch of finished work (`merge.main`), the folders of the other roles, the sign-in of Codex and the logs of its chats. Name further private folders with `--private`. Print the profiles again after an upgrade of the kit, after a change of who merges, and after maintenance in the origin (`git gc`). Set the top-level `default_permissions` to a configured profile when defining permission tables. Select `FACTORY_PERMISSION_PROFILE=factory-coordinator` for this role. For a mixed-role team run, set `FACTORY_PERMISSION_PROFILE='factory-{role}'` so each launch selects its own profile. A save needs writes to the sibling state, designated Git worktree metadata, objects, refs, logs, locks and save queue. A local bare origin needs its objects and destination refs writable too. Hosted saves additionally need access to the configured Git host with a project-scoped credential. In each role run its printed preflight and verify a real save. `python3 codex/test_linux.py` tries all of this with six roles in the real sandbox; it needs no account. New instruction files of the kit are closed to the sandbox too: after an upgrade run `git pull` in each code folder yourself. The launcher itself runs outside the sandbox and uses the state tool in the folder of the role. Codex hooks receive shell and patch calls. Native reads, other connectors and child processes also depend on sandbox and operator configuration. Project trust and hook trust are separate. Inspect changed hook code before restarting a role.

```bash
python3 "$TEAM/coordinator/code/.codex/start-role" "$TEAM/coordinator" --doctor
python3 "$TEAM/coordinator/code/.codex/start-role" "$TEAM" --max-turns 4
```

The batch launcher consults the shared due list and stops when no role starts or the turn limit is reached. A text given with `--turn` is never the owner's typed word: a yes to money, a permission or the main branch is typed in the coordinator's chat. The launcher prints the registered model and reasoning effort of each turn and hands both to Codex. After the turn it counts the tokens from the logs of Codex, which the tools of the role may not open; the next save records them. A dollar ceiling is rejected. Record attributable cost as unknown when the provider supplies no meter. Keep project costs, subscriptions, shared CI allowances and hosting estimates separate.

For a hosted project, create or select the project repository, select **Only select repositories** in the credential form, and verify the selected repository before granting access. Keep credentials outside the project and chat. Run `python3 ../state/team.py preflight coordinator --host-check` in the coordinator code folder. Repeat with the registered name in each role. An account's organization rights, the credential used by Git, other accessible credentials and host bypass rules can differ. Check reviewer invitation acceptance and seat impact before assigning hosted work. Planning can start before the reviewer account exists. Work for a builder and every task start wait for two different accounts. Verify effective protections for main and development (review, force-push and deletion) and team-state (force-push and deletion, with normal state saves allowed). Record disabled rules or unavailable host inspection as unresolved. Owner decisions about human direct commits and host controls belong in the project records.

Open the role's sibling `state/DASHBOARD.html` after a shared save. File copies sent to another computer represent the save that produced them. Project planning notes, decisions, actual role state and card history are kept in shared records.

### Owner planning and decisions

From the product manager's code folder, record the forecast, its assumptions and the revision under review. Replace the example values with the project's own evidence.

```sh
python3 ../state/team.py note product-manager --kind first-use --text "Two weeks, assuming the review starts this week"
python3 ../state/team.py note product-manager --kind full-release --text "Five weeks, subject to the integration check"
python3 ../state/team.py note product-manager --kind design-review --text "Prototype ready for review" --ref artifact=prototype.html
```

From the coordinator's code folder, ask the owner which work depends on a decision. The following question allows planning to continue under its recorded default.

```sh
python3 ../state/team.py owner coordinator --ask "Choose delivery order?" --recommend "Small first" --default "Continue planning" --holds none
```

If the owner delegates the choice, record the printed question ID with `--answer`, their words with `--text` and the registered role with `--delegate-to`. Send the assignment to that role and save. The dashboard shows the answer, delegate, forecasts and artifact references. Rebuild the local page with `python3 ../state/team.py board`.

From the coordinator's code folder, use these two shared commands before handing the project to the planner. The first lists missing planning evidence and each role's next action. The second prints the installed kit version and the expected policy for the project's actual branch names.

```sh
python3 ../state/team.py project coordinator --readiness
python3 ../state/team.py preflight coordinator --policy
```

For a design or architecture choice that needs owner approval, ask a scoped permission on its task. Name the exact artifact and revision with `--for`. Put the returned question ID on the card with `team.py card coordinator TASK --person-step "permission: QUESTION_ID"`. Record the owner's answer with `team.py owner coordinator --answer QUESTION_ID --text "owner's words" --given yes` or `--given no`. Make affected implementation cards depend on the reviewed task. Unrelated work can continue. A new revision needs its own permission and question ID.
