# About Software Factory Kit

Software Factory Kit is an open source project under the Apache License 2.0. It turns Claude Code or Codex chats into a software team that plans, builds, checks and documents, with a person who decides.

![The model thinks. Code remembers and decides. A person approves](images/rule.svg)

## Why it exists

AI agents write code quickly. The hard questions come after that. Is it right? Who checked it? What is finished, and what is only claimed? What happens when the chat ends? The kit gives each agent one job and a colleague who checks it, and keeps the proof in your own repository.

## What we hold to

| Principle | What it means here |
|---|---|
| Proof before words | A task moves when a record shows that it may, not when an agent says so |
| Nobody judges their own work | The agent that builds is never the one that approves |
| Rules are code | What matters is refused by a tool, not only asked for in a prompt |
| The owner decides | Goal, plan, money and the main branch wait for a person |
| Your project stays yours | The records are text files on a branch of your repository. The kit needs no server of its own |
| We say what we did not test | Each version names what was run, where, and what was not |

## Where the project stands

The current version is on the [release page](https://github.com/Monetiz3-com/software-factory-kit/releases/latest). Version 3.5.1 was tested by scripts on Linux. It has not been used yet by a team of real chats in a real project. Two real projects worked with version 3.1, and the versions since repair what they reported. The details are on [Safety and limits](wiki/Safety-and-limits.md).

| Version | Date | In one line |
|---|---|---|
| 3.5.1 | 1 January 2027 | Repairs: the answer about the main branch, speed after a very large merge, Codex on Linux |
| 3.5 | 1 January 2027 | One definition of an agent, a finish by a given time, the investigator, and Codex |
| 3.3 | 30 December 2026 | Large projects are quick again, and there is less to confirm |
| 3.2.1 | 30 December 2026 | Saves after a very large merge |
| 3.2 | 29 December 2026 | Heavy tests on a CI machine |
| 3.1.1 | 29 December 2026 | First public version |

Everything in detail: [Changelog](../CHANGELOG.md).

## How the project is run

- It is developed in the open, in this repository of the GitHub organisation [Monetiz3-com](https://github.com/Monetiz3-com).
- Every change comes as a pull request. A changed rule needs a test that fails without the change.
- The documents change with the code. A check looks at every link between them.
- Only the newest version gets corrections.

## Take part

The most useful thing now is a report from real use: a Mac, a real project, a team of real chats. [Contributing](../CONTRIBUTING.md) says what helps, and [Support](../SUPPORT.md) where to write.

## Independent

This is an independent project. It is not made, supported or endorsed by Anthropic or OpenAI. Claude and Claude Code are names of Anthropic. Codex is a name of OpenAI.

---

[README](../README.md) · [Documentation](wiki/Home.md) · [Why it is different](wiki/Why-it-is-different.md)
