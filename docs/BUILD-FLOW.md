# Build flow

**In short.** This page follows a piece of work from your idea to the main branch. It says who acts, what is handed over and what proves each step. Then it says what happens when something goes wrong or when you are needed.

A task is first Created. Then it passes eight steps.

`python3 ../state/team.py moves` prints the same table from the tool.

## From idea to plan

```mermaid
sequenceDiagram
  participant O as You
  participant C as Coordinator
  participant P as Product manager
  participant R as Reviewer
  O->>C: Goal, description, task list if you have one
  C->>O: What is missing or unclear, one question at a time
  C->>O: The goal in its own words
  O->>C: Yes
  C->>P: Make the plan
  P->>C: Vision, requirements, components, tasks, acceptance lists
  C->>C: Checks each list, or asks the reviewer to
  P->>P: Calls the checked lists final
  R->>R: Reads the final lists
  C->>O: The plan in a few lines
  O->>C: Yes
  Note over C,R: Only now can a task start.<br/>On a code host it also needs two accounts
```

On a code host the plan can be made before the reviewer has an account. Building waits until two different accounts are recorded.

The team can write down forecasts, costs, risks and open questions while it plans (`team.py note <role> --kind ...`). You see them on the dashboard. When the plan changes after your yes, the dashboard says so.

## The eight steps

![A task passes eight steps. Each one leaves a proof. A NOT PASS sends it back to the builder](images/task-journey.svg)

| Step | Who acts | What is handed over | What proves it |
|---|---|---|---|
| Created (before the steps) | Coordinator and product manager | The card: goal, requirement, component, reviewer, what it uses, acceptance list | The card is written |
| 1 Assign | Coordinator or tool | The card, with an `assign` | The card is complete: its list was checked, called final and read by the reviewer. Every task it needs is Done, or has come as far as `work.needs_from` asks |
| 2 Confirm pickup | Builder | A short plan, on the commit that the card names | The builder's own record that it started |
| 3 Report | Builder | The commit, the pull request if there is one, what it attacked and what it did not | The hand-over of the builder, with the proofs its depth asks |
| 4 Settle | Product manager | A decision for each numbered question. Without a question the tool passes this step | The recorded decisions |
| 5 Independently verify | Reviewer | PASS, or NOT PASS with numbered defects | Each acceptance point recorded on one commit, a clean architecture check, the reviewer's own proofs, and a recorded run of the project's checks where it names them |
| 6 Close | Merger, or the coordinator when there is no merger | The merge | The merge record of the verified work. With a code host: the recorded approval by the second account |
| 7 Refresh dashboard | Owners of the documents, then the reviewer | Each document: updated, or no change with a reason | Every document recorded, merged, and checked by a role that did not write it |
| 8 Select next work | Tool or coordinator | The next ready task | The task is Done |

```mermaid
flowchart TB
  CR[Created] --> A[1 Assign] --> PU[2 Confirm pickup] --> RE[3 Report] --> SE[4 Settle] --> V[5 Independently verify]
  V -- PASS --> CL[6 Close] --> DA[7 Refresh dashboard] --> N[8 Select next work]
  V -- NOT PASS --> RE
  RE -- fix of every defect --> V
  CL -- new commit after the PASS --> V
  CL -- check of the merge fails --> RE
```

A task that is not needed any more can be cancelled at any step before the merge, by a recorded decision. A start can be taken back before it is shared, when the team's records no longer allow it.

Every other change of step is refused, for every role. The one way around is your word. The coordinator records it with `--owner-said`, and the dashboard counts it.

## What shows that the work was tried

How much is asked depends on the depth of the card: `light`, `standard` or `deep`. A card that names none is `standard`.

**A test must catch a fault.** A passing test proves little if it would also pass on broken code. So the tool breaks the code on purpose, in a copy, and runs the test twice: without the fault and with it (`team.py prove`). The test must pass without it and fail with it. A standard task needs one caught fault of the builder and one of the reviewer. A deep task needs three of each, and the reviewer's are not the builder's. The builder does not choose its own faults. A light task needs none. Where the project names no check command, the builder types a count instead, and the tool did not run it.

**Questions for risky kinds of work.** The product manager names the traits of a standard or deep card, for example a limit, a deletion or a password. Each trait brings questions, such as "what happens one over the limit?". Builder and reviewer answer them.

**Deep tasks** also get a written list of the ways they can fail, before the code. Another role reads it. After three verdicts NOT PASS, a task of any depth gets such a list anew, with the one cause of its defects. You can name the parts of your project that make a task deep (setting `risk`).

## From a PASS to the development branch

Work that passed can be joined and checked before the development branch moves. The merger does this, or the coordinator when there is no merger.

1. `team.py candidate merger` joins every passed task on one commit. The development branch does not move yet. The command names each task it leaves out, and why. This needs git 2.38 or later.
2. The quick commands for joined work run first (`checks.join`): for example a type check, or a generator whose files must be current. Test files that the joined work changes can run next (`checks.changed_tests`). Then the full check runs on that commit and its result is recorded.
3. For deep tasks, `team.py candidate merger --prove` plants their caught faults again on the joined commit.
4. `team.py candidate merger --move` moves the development branch to exactly the checked commit and records each merge.

You choose where the full check is made (`checks.full_at`). `review`, the usual value, asks for it at each review. `train` lets a PASS stand on the quick check, and makes the full one once for all passed work together. A deep task still gets its own full run.

You can name **journeys** (`checks.journeys`): ways of a user through the product, the files that can break each, and a command that walks it. When joined work changes such a file, a passed run of that command must be recorded before the branch moves. The tool sees the record, not the run.

## A task that is built on another one

With `work.needs_from` on `pass` or `review`, a task can start before the one it needs is Done. It is still merged after it.

| The task below | What happens to the task above |
|---|---|
| Is sent back, or loses its PASS | Its builder gets a message at once. It is not merged |
| Is repaired in a new version | The builder joins the new version and checks its own work again |
| Passes with a version that does not contain the refused one | It goes back to its builder, who takes the refused part out |
| Has its PASS | Both can be merged together, the one below first |

Two tasks that must change the same file can do so in a fixed order (`team.py card coordinator 07 --share-after 06 src/gift.py "adds the price"`). Task 07 is merged after 06 and is checked on the merged work.

## Keeping work moving

- The acceptance lists of the next tasks are asked for early (`lists.ahead`, 2 tasks). `team.py runway` shows who owes what.
- What is started is finished first. No new task starts while too many are started and not Done (`work.open_max`; without it, two for each builder). The coordinator can start one over the limit only with a recorded decision that names it (`--decision`).
- When the team recorded work for several hours and no task closed (`work.still_hours`, 3), the tool says so, with the tasks nearest to Done.

## When something goes wrong

### The reviewer finds a defect

The verdict is NOT PASS, and every defect has a number and a class. The card goes back to its builder. When the builder reports the repair, the report lists the files changed since the verdict. The builder answers each number with a commit or with a reason to decline. The list of defects is then closed: a later review may add only a defect that loses data, breaks safety or hurts a running user. Anything else becomes a card of its own. After two failed reviews the tool asks the coordinator to record a decision on how to go on.

### Only a test is missing

The reviewer may write it on the builder's branch and give PASS on the new commit (`finish --own-test`). The tool checks in git that only tests were added; `checks.test_paths` says where your tests are. The task closes after the builder has read them.

### The check of the merge fails

The merger records the failed run for that one task. The card goes back to its builder with the last lines of the run. The old PASS does not count any more: the reviewer has to verify the new commit.

### Something is pushed after the PASS

The guard refuses a push to that branch in a role's chat. If a new commit is reported all the same, the card goes back to the reviewer.

### A chat stops

```mermaid
flowchart TB
  A[Chat stops] --> B[Its status gets old]
  B --> W[After 15 quiet minutes with new work waiting:<br/>it is due to be woken]
  B --> C[After 6 hours with a task:<br/>stalled, the coordinator has to act]
  C --> D[You start a new chat<br/>in the same folder]
  D --> E[team.py takeover prints the task,<br/>messages, notes and lessons]
  E --> F[The new chat goes on<br/>at the step on the card]
```

You do not have to wait six hours. You can replace a chat at any time. What the old chat did not commit is still in its folder, but no record tells the new chat about it.

### An agent has a question

It sends a record to the coordinator and ends its turn. The coordinator answers, asks the product manager, or asks you.

## When you are needed

| Moment | What you do |
|---|---|
| The goal | Say yes, or correct it |
| The plan | Say yes, or change it |
| A question | Answer it in the coordinator's chat. It holds only what it has to hold |
| A step only a person can do | Do it, then say so |
| A permission that Claude Code or Codex asks for | Press it in that chat |
| An outside service | Give access through the coordinator. Name the place of a key, never the key |
| The main branch | Approve what goes there |

All of this stands on one list. It is at the top of the dashboard as **Waiting for you**.

## The way to the main branch

A finished task is on the development branch. The setting `main_after` says when work goes further:

- `release`: when you ask for it. This is also what happens as long as nothing is set.
- `task`: after every finished task. You agree to this once, at the start.

With a code host, the merger opens the change and merges it after your approval. Without one, you bring it to the main branch by hand with the commands that the tool prints. Its next save reads the main branch from git and records which finished tasks it now holds. The dashboard shows three numbers: done, merged into the development branch, on the main branch.

---

[README](../README.md) · [Documentation](wiki/Home.md) · [Usage](USAGE.md) · [What an agent is](AGENT-DEFINITION.md) · [Architecture](ARCHITECTURE.md) · [Product description](PRD.md)
