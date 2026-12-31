# Messages between agents

Agents do not chat with each other. An agent writes a record. The receiver finds it in its brief at the next turn.

## Two rules

1. A role writes to the coordinator, or receives from it. Another address is refused.
2. For routine moves the tool sends the message itself. For example, a report goes to the reviewer at once and the coordinator gets a copy. When a task is sent back, the builder of a task that was built on it hears so at once.

## The types

| Type | Who sends it | Must carry | What the receiver does |
|---|---|---|---|
| `assign` | Coordinator, or the tool | A subject; for a card its task | Reads it, starts |
| `handover` | The role that holds the step | Result and commit or text | Does the next step |
| `question` | Any role | What it needs | Answers |
| `blocker` | Any role | What it needs, what it tried | Clears the way or decides |
| `escalation` | Any role | What it needs, what it tried | Decides or asks the owner |
| `answer` | The one who was asked | The message it replies to | Goes on |
| `decision` | Coordinator | The decision | Follows it |
| `info` | Any role | A subject | Reads it |

A question, a blocker and an escalation stay open until there is a reply.

## Example

The builder cannot go on:

```bash
python3 ../state/team.py send builder-2 --to coordinator --type blocker --task 04 --subject "how is the message sent" --need "the address of the message service" --tried "searched the documents and the settings"
../state/sync.sh builder-2 "04 blocked"
```

The coordinator reads and answers:

```bash
python3 ../state/team.py inbox coordinator
python3 ../state/team.py send coordinator --to builder-2 --type answer --reply-to <message id> --subject "the owner is asked now"
```

## Waking a chat

A record does not wake a chat. A chat that is in the middle of a turn is not named, because it reads new records at the end. After 15 minutes without a sign of life it is named again. After a save the tool prints `WAKE <role>` for a role that has something to do, or `WAKE none`. How the chat is then woken is your choice: see [Getting started](Getting-started.md), step 6.

## Finding things again

```bash
python3 ../state/team.py search "order number" --task 02
```

Every role can read every record.
