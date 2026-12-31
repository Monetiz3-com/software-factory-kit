# Life of a task

A task is a card. It is first Created. Then it passes eight steps, one at a time. Each move needs proof: a record of the role that owns it.

```mermaid
flowchart LR
  A[Created] --> B[1 Assign] --> C[2 Confirm pickup] --> D[3 Report] --> E[4 Settle] --> F[5 Independently verify]
  F -- PASS --> G[6 Close] --> H[7 Refresh dashboard] --> I[8 Select next work]
  F -- NOT PASS --> D
```

| Step | What happens | Who |
|---|---|---|
| Created (before the steps) | The card is written. To leave this place it needs a goal, a checked acceptance list, a reviewer and what it uses | Coordinator, product manager |
| 1 Assign | The card gets a builder | Coordinator or tool |
| 2 Confirm pickup | The builder says that it starts | Builder |
| 3 Report | The builder builds and reports the commit, with what it attacked, what it did not, and the faults its tests caught | Builder |
| 4 Settle | Numbered questions of the report get a decision. Without a question the card goes on at once | Product manager |
| 5 Independently verify | Each acceptance point is run on that commit. The verdict is PASS or NOT PASS | Reviewer |
| 6 Close | The verified work is merged and the merge is recorded | Merger or coordinator |
| 7 Refresh dashboard | Each required document is recorded, then checked by a role that did not write it | Document owners, reviewer |
| 8 Select next work | The task is Done. The tasks that waited for it can start | Tool or coordinator |

## What a card holds

| Field | Meaning |
|---|---|
| Goal | One sentence that is true only for this task |
| Needs | Tasks that must be Done before this one starts. With the setting `work.needs_from`, their PASS or their report is enough |
| Passes after | Tasks that must be Done before this one closes; it may start earlier |
| Stands on | The exact commits this task was built on, when the tasks below it are not merged yet. The tool writes it |
| Holds | Files this task changes. No other task in work may change them, unless the coordinator recorded a shared file |
| Shared files | A file that two tasks may change, and which of them is merged first |
| Adds | Files to which it only adds lines |
| Requirements | What part of the product description it covers |
| Lane | Which builder takes it |
| Depth | `light`, `standard` or `deep`: how much proof is asked |

## Ways back

- **NOT PASS:** back to the builder. Each defect has a number and needs an answer.
- **A start that no longer holds:** back to Created, before it is shared.
- **The check of the merge fails:** back to the builder.
- **A new commit after the PASS:** back to the reviewer.
- **The task it was built on is sent back:** it waits. When it holds the refused work, it goes back to its builder.
- **Not needed any more:** cancelled by a recorded decision, any time before the merge.

Every other change of step is refused. Only your word goes around it. The coordinator records your words, and the dashboard shows the move.

## See it yourself

```bash
python3 ../state/team.py history 02
python3 ../state/team.py moves
python3 ../state/team.py plan --next
```

[Build flow](../BUILD-FLOW.md) says what proves each step.

The first prints everything that happened on a task. The second prints the table of moves. The third says what starts next and why each waiting task waits.
