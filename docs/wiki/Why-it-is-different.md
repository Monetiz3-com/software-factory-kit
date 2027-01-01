# Why it is different

**In short.** An AI agent can write software quickly. The hard part is knowing whether the work is right, keeping it on course for weeks, and not becoming the messenger between ten chats. Software Factory Kit is about that part.

## From one assistant to a team

One chat that plans, builds and judges its own work has nobody to disagree with it. The kit gives each chat one job. The builder wants to finish; the reviewer is asked to break it. The product manager writes down what "finished" means before the work starts, and another role checks that text. This is how good teams of people work. The kit makes it hold for agents.

![You talk to the coordinator. It gives work to the other agents. All of them write to one shared record](../images/team.svg)

## Six ideas

![The model thinks. Code remembers and decides. A person approves](../images/rule.svg)

### 1. Proof in place of promises

An agent can say "all tests pass" and be wrong. So a task moves only with a record: which version of the code, which tests ran, on which machine, what they showed. The tool compares the record with git. When it does not fit, the step is refused and the agent reads what is missing.

### 2. Tests that are tested

```mermaid
flowchart TB
  A[Copy the code] --> B[Plant a fault] --> C[Run the test again] --> D{Does the test fail?}
  D -- yes --> E([It counts as proof])
  D -- no --> F([It proves nothing:<br/>a better test is needed])
```

A test that always passes is worth nothing. For a normal task the tool copies the code, breaks it on purpose and runs the test again. If the test does not notice, it does not count. The faults that the builder plants are named by another agent.

### 3. Memory that outlives the chat

A chat has an end. A project does not. Plans, messages, verdicts, decisions and lessons are small files on a branch of your repository. When a chat stops, a new one asks for its role, reads what was open and continues. You do not have to explain the project again.

### 4. Work that finds its own way

Nobody carries messages. The report goes to the reviewer. A defect goes back to the builder with a number, and the next review checks that number. When a task is done, the tasks that waited for it start. Work that was refused does not slip in with a task that was built on it. The coordinator deals with what is not routine.

### 5. Rules that hold

A line in a prompt can be forgotten in a long chat. The important rules are not only in the prompt. They are in a tool that refuses a skipped step, and in guards that run before a command does: no push to your main branch, no forced push, none of the usual commands that rent machines.

### 6. A team that learns

A mistake becomes a lesson with a scope. Where a machine can check it, it becomes a check. The number of rules is limited, so that the instructions do not grow until nobody reads them.

## What an agent can do

Each agent is a Claude Code or Codex chat with its own folder and its own copy of the code. It can:

- read a whole code base and find its way in it;
- write code, tests and documents;
- run programs, see the result and correct itself;
- search for the cause of a fault, and prove the repair;
- work side by side with others, because the plan says which files each task holds;
- ask a colleague, or you, when it does not know;
- take over from a chat that stopped.

What it cannot do is decide alone what matters to you. That border is part of the design.

## What this means for a business

| You worry that | The kit answers with |
|---|---|
| AI writes code that nobody has checked | An independent review of every task, with a record |
| You cannot tell how far the work is | One page: done, in work, waiting, and what waits for you |
| Knowledge sits in one chat or one head | Records in your own repository |
| Something reaches your customers without your yes | By default the main branch moves only with your word |
| Costs run away | Limits for turns, for the money of an unattended run and for the test machine, and a stop word |
| You are locked in | It runs with Claude Code or Codex. Open source: text files and one tool. It needs no server of its own, and the records are in your repository |

## What it does not promise

The kit does not make a weak idea good, and several agents use more tokens than one. That a team is faster than one chat was not measured. It is made for work that should be right and that lasts longer than one chat. For a small script, one chat is enough. What was tested and what was not is on [Safety and limits](Safety-and-limits.md).

---

← [Documentation](Home.md) · [Getting started](Getting-started.md) →
