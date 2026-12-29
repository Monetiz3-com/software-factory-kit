# Roles

Each chat has one role, and each role has one folder. The tool refuses a record that is written in the name of another role.

| Role | Name of the chat | Does | Never does | Suggested model |
|---|---|---|---|---|
| Coordinator | `coordinator` | Agrees goal and plan with you, assigns, decides the next step, reports to you | Build, review | `opus` |
| Product manager | `product-manager` | Requirements, components, tasks, acceptance lists; settles questions | Write product code, merge | `sonnet` |
| Builder | `builder-1`, `builder-2` | Builds one main task at a time, with tests and documentation of the code | Review or merge its own work | `sonnet` |
| Reviewer | `reviewer-1` | Runs the work in a clean copy, tries to break it, gives PASS or NOT PASS; may add a missing test | Repair the work | `opus` |
| Release and docs | `release-docs` | Keeps readme, guide, changelog and task list true | Change what the code does, merge | `haiku` |
| Merger, optional | `merger` | Merges verified and approved work and records it | Write code, approve | `sonnet` |
| Quality, optional | `qa` | Tests the whole product across tasks | Fix code, approve a merge | `sonnet` |
| Infrastructure, optional | `infra` | Owns what the software runs on | Create or delete a paid resource without your recorded yes | `sonnet` |

The model names are short names of Claude Code. The coordinator records the model of each role, and the dashboard shows it.

## You, the owner

You are not a chat, but you have a part. You talk to the coordinator only. You agree the goal and the plan, answer questions, give access to outside services and approve what goes to the main branch. See [Owner's decisions](Owner's-decisions.md).

## Which team to start with

Start with the five roles that are not optional. Add:

- `builder-2`, when `python3 ../state/team.py plan --chain` shows more free tasks than builders;
- `merger`, when merging takes the coordinator's time;
- `qa`, when there is something a user can use from start to end;
- `infra`, when the software runs on servers or cloud services.

A larger team costs more. When every task waits for the one before it, one builder and one reviewer are enough.

## Helpers

A chat may start a helper for one small piece of work. The helper is no role: it writes no record, and the role that started it answers for the work. The tool prints the text for its instructions. Whether the hooks also act on a helper was not tested.

## Own rules

Rules that only your project has go in `CLAUDE.md` under "Project additions". Rules for one role go in `.claude/skills/<role>/PROJECT.md`. An upgrade keeps both.
