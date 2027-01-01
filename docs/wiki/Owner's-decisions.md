# Owner's decisions

You talk to one chat: the coordinator. Say things in your own words. The coordinator records them with your words, and every role reads the record.

![What always waits for you, what goes by a default unless you object, and what the team settles itself](../images/decide.svg)

## What only you decide

| Decision | When | How you say it |
|---|---|---|
| The goal | At the start, and when it changes | "Yes, that is the goal" or your correction |
| The plan | Before the first task | "Yes, build it in this order" |
| What goes to the main branch | Each time, or once for every finished task | "Put the order page live" |
| Money, real data, public release | When it comes up | Your answer to the question |
| Access to an outside service | When a task needs it | The name of the service and where the key is stored. Never the key itself |
| Limit, stop, go on | At any time | "Only tasks 3 and 4", "Stop", "Go on" |
| Leaving the fixed path | Rarely | Your words, which the dashboard then shows |

## Questions to you

```mermaid
flowchart LR
  Q[An agent has a question] --> E{Did you decide<br/>it earlier?}
  E -- yes --> A([Closed with your<br/>earlier decision])
  E -- no --> M{Money, permissions<br/>or the main branch?}
  M -- yes --> Y([Waits for your word])
  M -- no --> D[Stands on your list with<br/>a recommendation]
  D -- you answer --> O([Recorded as your word])
  D -- "the named day passes" --> F([Recorded as the default])
```

Each question comes with a recommendation and a default. It also says what waits for it:

- nothing: work goes on with the default;
- its task;
- the roles that wait;
- all work.

The largest obstacle comes first. If a question that holds nothing is older than a day, the coordinator may close it with the default. That is then recorded as the default, not as your word.

You can also leave a question to a role: "You decide." The coordinator records your words and the role that decides (`--delegate-to`), and the dashboard shows it.

## Your own words

Each answer is recorded with its author: `typed by the owner`, when your words stand in a message that you typed to the coordinator, else `reported by <role>`. In a new project a yes to money, to a permission or to the main branch counts only when you typed it there. The team waits until then. Another role that needs your yes names the answered question.

The message itself is not kept, only a mark of each word on that computer. When several people or agents share one account, only a sign-in of its own or a signature proves who it was.

## When the plan changes after your yes

The dashboard compares the plan with the one you agreed to. When tasks or acceptance lists changed, it says so. Ask the coordinator what changed, and agree again or correct it.

## Permissions

When the team needs your yes for one action, such as renting a test server, the question names the action, what it is for and when it ends. You answer yes or no, and you can take a yes back later. Work that stands on it names it. The tool does not see what a command really did.

## Rest and usage limits

You can stop the whole team, or let some roles rest, also until a set time: "Builders rest until Monday 8:00 UTC".

If there is a command that prints how much of your usage limit is used, the coordinator can name it (`usage_probe`). From 80 percent nothing new starts and finished work is landed. From 95 percent every role saves and rests. No real product limit was read in a test.

## A task over the limit

The team finishes started tasks before it starts new ones. If you want one started anyway, say so: the coordinator records your decision and starts it with it.

## The list "Waiting for you"

It stands near the top of the dashboard. It names what to do, in which chat, and how many tasks wait behind it. Besides questions you find there: a chat to start, a permission to press, a chat that runs on another model than planned.

## What you do not have to do

You do not pass messages between chats, and you do not explain the project to a new chat. If an agent asks you something in its own chat, send it back: questions go to the coordinator. The only exception is a permission that Claude Code or Codex itself asks for.

## Good to know

The tool cannot know who typed a sentence. A record of your word is as reliable as the coordinator that wrote it. For the main branch, use the protection of your code host as well. Without a code host you type the merge into the main branch yourself; the tool prints it.

---

← [Getting started](Getting-started.md) · [Documentation](Home.md) · [Dashboard](Dashboard.md) →
