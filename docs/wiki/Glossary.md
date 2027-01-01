# Glossary

| Word | Meaning |
|---|---|
| Acceptance list | Numbered points that say when a task is finished. A reviewer can run each one |
| Agent | A Claude Code or Codex chat with a role |
| Assign | The message that gives a card or a duty to a role |
| Base commit | The version of the code a builder starts from, named on the card when the task before it is not merged yet |
| Blocker | A message: I cannot go on without this |
| Branch | A line of work in git. The kit uses the main branch, the development branch, one for each task, and `team-state` |
| Brief | A few lines a chat gets at the start of each turn |
| Candidate | One commit that joins the passed work, to be checked before the development branch moves |
| Card | The record of one task |
| Cause | Why a fault comes, not where it shows. Found with a test that fails |
| Chain | Tasks that must follow each other |
| Code host | A service that keeps your repository, for example GitHub |
| Commit | A saved version of the code, named by letters and digits |
| Component | A part of the product with its own folder or files |
| Coordinator | The role that leads the team and talks to you |
| Deadline | The time you name for a release. The tool says how probable it is and what holds it back |
| Definition of an agent | The twelve parts every agent has. See [What an agent is](../AGENT-DEFINITION.md) |
| Depth | How much proof a task needs: light, standard or deep |
| Done | The task is verified, merged, and its documents are checked |
| Evidence | A record that proves a step |
| Exam | A few questions with known answers. An agent takes it when its model, its skill or its rules change |
| Expectation | What an agent writes down before the work: what will come out, and how it is seen |
| Follow-up | A smaller finding that becomes a card of its own |
| Guard | The hook that refuses forbidden commands |
| Hand-over | The record that ends a step and gives the card to the next role |
| Hook | A small program that Claude Code or Codex runs at a fixed moment |
| How sure | One of four words in a hand-over: certain, likely, unsure, unknown. The tool compares it with what turned out |
| Impact | The tasks that rest on a changed requirement. Only these wait |
| In hand | What another agent or you have to do beside the tasks, as the coordinator sees it |
| Interface | The names and types that other tasks build on. A task can start on it before the code behind it is ready |
| Investigator | The optional role that finds causes and answers questions about the code. It repairs nothing |
| Journey | A way of a user through the product that must be walked again when its files change |
| Known answer | An answer about the code, kept with its files. It says when it is old |
| Lane | The tasks of one builder |
| Main branch | The version that counts, often the one that is live |
| Merge | To join finished work into another branch |
| Never list | Commands no role may run |
| Owner | You: the person who decides |
| Part | A piece of a long task, given to a free agent |
| Permission | A recorded yes of the owner for one action, one purpose and a time |
| Planning note | A forecast, cost, risk or question written down before a task exists |
| Preflight | The commands a new chat runs once, so that permissions are asked for while you are there |
| Proof | A run in which a test passes, and fails once the code is broken on purpose |
| Proof by risk | A planted fault for each point where much can go wrong, such as money or sign-in |
| Proposal | Several questions to you that one word can settle |
| Protection | A rule that is switched off only with your words |
| Pull request | A proposal on a code host to join a change |
| Receipt | The record of what became of one point of a text from outside |
| Record | A small file with fixed fields. The memory of the team |
| Release | A goal with the tasks it needs. The tool finds them and says what is missing |
| Requirement | One numbered thing the product must do |
| Role | What a chat is responsible for |
| Runner | An optional program that starts turns without a person |
| Runtime | The program that runs the chats: Claude Code or Codex |
| Runway | The tasks that start soon, and what their acceptance lists still lack |
| Save | To check the records and share them with the others |
| Scheduler | The part of the tool that makes routine moves |
| Shared file | One file that two tasks may change, in a recorded order |
| Skill | A text file that tells a role how to work |
| State folder | The folder `state` with the records |
| Step | One of the eight steps a task passes after it is Created |
| Takeover | A new chat continues the role of an old one |
| Trait | A kind of risk on a card, which brings questions |
| Verdict | PASS or NOT PASS, given by the reviewer |

---

← [Commands](Commands.md) · [Documentation](Home.md) · [Troubleshooting](Troubleshooting.md) →
