# Template for a new role

Every agent of the team is made the same way, so the coordinator always knows its state and a new chat can take it over. To add a role (for example `security`, `data`, `design`):

Every agent has the same twelve parts (`team.py definition <role>`). With the setting `agents.definition` on `must`, one that lacks a part starts no work.

1. Copy `skills/infra/SKILL.md` to `skills/<role>/SKILL.md` and rewrite it. Keep these parts, in this order:
   - The front matter: `name` (the folder's name) and `description` (what the role does and when to use it).
   - One paragraph: what the role owns, and what it never does.
   - The card of the agent: seven lines, `- **When:**`, `- **Do:**`, `- **Never:**`, `- **Done when:**`, `- **Records:**`, `- **If stuck:**` and `- **Checked by:**`. The last one begins with the role that checks it, and that is never the role itself.
   - The line "Load `task-loop`." The eight steps, the hand-over and the rules against loops are there, not here.
   - When the role acts, what it produces, and its rules.
   - `## Records you write`
   - `## The same for every role` (copy the list unchanged, with the role's name)
   - `## Project additions`
2. Keep the file under 150 lines. Long reference text goes in a second file beside it.
3. Run `.claude/hooks/check-skills.sh`. It fails when a part is missing and when a placeholder is not filled. Your own lines may name the code host and the tracker your project uses.
4. The owner runs the installer of the kit with `--role <role>`, which makes the folder and records the model, and starts a chat there with "You are <role>. Read <RULES> and begin."; the coordinator sends the first `assign`.
5. A role that holds a task card hands it over with `team.py finish`. A role that works without a card reports with an `info` message. Say in the file which of the two the role does.

A role never gets its own way to talk to the owner or to another agent. Questions, blockers and approvals go to the coordinator as records.
