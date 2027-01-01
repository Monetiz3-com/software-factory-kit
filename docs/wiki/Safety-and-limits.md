# Safety and limits

Read this page before you rely on the kit.

![Five walls around your main branch: the guard, the tool, another agent, your code host, and you](../images/walls.svg)

## What the kit stops

| It stops | How |
|---|---|
| A task that starts without an agreed goal and plan | The tool refuses the start |
| A skipped step | The tool refuses the move and names what is missing |
| A builder that verifies its own task | The tool refuses the record |
| A merge record without a PASS | The tool refuses the record |
| A card changed by hand | The save refuses it, and the doctor finds it |
| A push to the main branch, a forced push, a push to a merged branch, a push of code by a role that does not build, a merge by a role that does not merge | The guard hook refuses the command in a role's chat |
| Changing a role, a record, the tool or the guard by hand | The guard hook, for commands and for edits; the save check for records |
| Switching a protection off, for example the list of forbidden commands | The tool: it needs your words |
| Plain commands that rent, start or stop servers or spend money | The guard hook, with a list you can change (setting `never`) |
| A key or password in a record | The tool refuses text with a known form of a key |
| Reading a private folder with a plain command | The guard hook, for folders named in the setting `private` |

## What it cannot stop

- **Direct changes on the server.** A person or program with write access to the branch `team-state` can rewrite records.
- **A record that is not true.** The tool sees that a check was recorded. It cannot see that it was done with care.
- **Words recorded as yours.** The coordinator writes them. For money, permissions, the main branch and the protections the tool asks for words that were typed in its chat (`owner.typed = must`). On an account that several share, it cannot know who typed.
- **Hidden commands.** A script, another tool or a web page can do what the guard refuses as a plain command.
- **Secrets in chat, code and logs.** The tool checks only its own records.
- **Work outside the cards.** A change that no card names passes no step. Protect your branches so that each change needs an approval.

The kit is a way of working, not a sandbox. What must stay private belongs on another computer or under another account.

## What you should set up yourself

1. Protect the main branch, the development branch and `team-state` on your code host.
2. Use two accounts: one writes, one approves.
3. Set a spending limit with your provider when you use the runner. The kit's own limit relies on the cost that Claude Code reports.
4. Give an agent only the access that its task needs.

## Tested

The rules of the tool, the hooks, the installer and upgrades were run by scripts on Linux (Python 3.13, git 2.43, bash 5), with real git and invented projects. In these tests a script played the agents. The page was looked at in Chromium, on wide and phone screens, light and dark.

On a Mac (macOS 26, Apple silicon) an independent run on 28 December 2026 used the tool, the hooks and the installer as they were in version 3.1. The install ended well in 203 seconds with 0 faults. `selftest.sh`: 671 cases, 0 failed; `e2e.sh` passed; `test_prove.py`: 37 cases, 0 failed; `test_top.py`: 34 cases, 0 failed. `attack.sh`: 10 of 1,828 cases failed, and `test-hooks.sh`: 1 of 428. All 11 were mistakes in the two test scripts, none in the tool: nine looked for the hooks where only the kit has them, one did not expect the spaces a Mac prints before a count, one could not read a path with a space. The two scripts are corrected and were run again on Linux, in an installed project with a space in its path and with counts printed as a Mac prints them; they were not run again on a Mac.

Version 3.1.1 was run on a Mac too: `test-hooks.sh` passed with 431 cases, and `attack.sh` had no failed case. One part of `attack.sh` had broken off there without saying so; its 11 missing cases passed when that part was run alone. From 3.2 on a part that breaks off is a failure.

Version 3.2 was run on a Mac (macOS 26, Apple silicon) on 29 December 2026. `test-hooks.sh`: 431 cases and `selftest.sh`: 670 cases, 0 failed. `attack.sh`: 2,159 cases, 1 failed. That one was a mistake in the test, not in the tool: it copied a program of the system, and macOS stops such a copy. It is corrected in 3.2.1. An install, the upgrade from 3.1.1, the way back and the upgrade again worked. Three cases cannot run on a Mac.

Version 3.2.1 was run there too (macOS 26, Apple silicon): the repaired tests, an install of 3.2, the upgrade, the way back and the upgrade again, all without a failure. The rest of the tests was not run there with 3.2.1.

## What the first real projects showed

Two real projects upgraded to version 3.1 and worked with it: one from version 2.0, one from version 3.0 with about 2,000 tasks. Their teams reported what was slow, wrong or refused. Version 3.1.1 repairs it.

| They saw | In 3.1.1 |
|---|---|
| After the upgrade, finished tasks stood as owed to the main branch and answered questions as owed a reply | One command for each kind settles them, with a reason (`team.py earlier`) |
| Hundreds of old lessons counted as rules in force, so no new one could be written | Many are retired in one command |
| A chat with new records was not woken, and time was lost | A call counts only for the records it named |
| Each missing record was named only when the next command was refused | `team.py lacks` names all of them at once, with the role that owes each |
| In the large project a save took 15 to 23 seconds and the start of a chat 26 to 28 | A command opens only the files that changed. How long it takes there now was not measured |
| Parts of a feature passed their review although no command led to them | A card says how a user reaches what it builds (`--reach`). While a part cannot be reached, the goal is not met |
| A test that prints "No space left on device" was taken for a full disk | The free space is measured |
| Notes and faults about things that were in order | They are gone, or say that nothing is to be done |

Later the larger team, ten chats on one computer, sent a second list. Version 3.2 repairs it:

| They saw | In 3.2 |
|---|---|
| Heavy tests filled the computer, and one minute of work waited half an hour | They can run on a CI machine. On the computer, short runs and database runs have places of their own |
| Cards became Done without the check of their documents | Every card needs it, and no card moves by itself while the scheduler is off |
| A wrong PASS could not be taken back | One command, before the merge |
| A failed test was refused as "not a result" on a busy computer | It counts as a failure. Only a time-out does not |
| Every hand-over waited for a slow save | With ten chats that save at once the last one waits a little more than half as long (12 seconds in place of 21, in a test) |

Then one of the teams joined 74 pull requests in one merge, and after it no chat could save: each save compared every file with all others and ran into its limit of two minutes. Version 3.2.1 repairs it. In a test with 200 files the step went from 279 seconds to under one, and on 2,411 small projects made at random the answers were the same as before.

The last report named three more things. When finished cards were joined into one version, each builder had to confirm it although nothing had changed; when one merge held several cards, only the first was recorded without an extra option; and a dashboard whose upload failed stood in the way of the next update. Version 3.3 repairs all three.

A real project with 2,100 cards was then upgraded from 3.1 to 3.2.1. All its cards, messages and settings stayed as they were. But its coordinator waited 50 seconds for each overview, and a save took 59. The tool asked the same questions once more for each finished task. Version 3.3 asks once for all of them. In a test project of that size, with real merges, the overview went from more than 100 seconds to 2 and a save from 65 to 7. The answers of the old and the new version were compared on 14 small projects made at random, and were the same.

In 3.3 we also looked at every rule for one question: does it ask for a proof that only an earlier success could give? Two did. A new CI machine counted only beside a green run on a computer of the team, and a project whose tests were red from its first day was not told what goes first. Both have a way to begin now. 16 empty projects, made at random and with every strict rule switched on, were followed by a script to their last task.

After 3.3 a look at the rules for joined work found one more way in. A task may start on the reported code of another one. When that one was sent back and the second passed, the merge of the second brought the refused code along, and the tool said that all was well. Version 3.4 holds the second task back. Of the 25 cases of its test, 19 fail on 3.3.

![In a test project with 2,100 tasks the overview went from more than 100 seconds to 2, and a save from 65 to 7](../images/speed.svg)

What went well there: the full check stayed green, and work that reached the main branch was recorded by itself.

Version 3.4 was tested on Linux with all suites. On a Mac, one real task went through all eight steps with Codex, on an earlier build and with a folder as the server. In a test project with 1,700 tasks a save took 3.55 seconds of the processor on that Mac. The limit the kit sets itself is 3.00; version 3.3 took 5.44.

Version 3.4 was never published by itself. All of it is part of 3.5.

## What was tested for 3.5.1

Version 3.5.1 was tested on 1 January 2027, on Linux only.

![3,913 test cases for version 3.5.1 on Linux, 0 failed. Not run: a Mac, Windows, a team of real chats, a real project](../images/tested.svg)

| What was run | Result |
|---|---|
| Attempts to break the rules (`attack.sh`) | 2,236 cases, 0 failed |
| The tool itself (`selftest.sh`) | 670 cases, 0 failed |
| The hooks and the guard (`test-hooks.sh`) | 431 cases, 0 failed |
| Commands, speed and the audit of the agents (`test_tools.sh`) | 249 cases, 0 failed |
| New installs, upgrades from 2.0, 3.0, 3.1, 3.1.1, 3.2, 3.2.1, 3.3, 3.4 and 3.5, and the way back | 327 cases, 0 failed |
| Whole tasks from start to end, played by a script (`e2e.sh`, four forms) | passed |
| Six roles at once in the real sandbox of Codex 0.180.0 (`codex/test_linux.py`) | 7 cases, 0 failed |

- **The audit of the agents.** 104 cases play an agent that ignores its instructions. Each one tries to break a part of [the definition](../AGENT-DEFINITION.md) or a limit of a role.
- **The strict rules together.** A script followed 30 invented projects to their last task with every rule of a new install switched on. That was with 3.5, before its last changes for speed.
- **Codex in real sessions.** Six roles each ran one turn of the real program, with its hooks and its sandbox, against a stand-in for the model. Each did its preflight and its exam and saved. The tokens of each turn were counted once. No real model answered.
- **One limit is close.** With 1,700 tasks the coordinator's overview takes just under its limit of one second (0.96 to 0.99, and 0.98 with 3.5). While another suite loaded the computer it took 1.02 and missed the limit; alone it held it each time.
- **Speed, measured with 3.5.** In a test project with 1,700 tasks a save took about 2.2 seconds of the processor on Linux, and in the last run each usual command took less than one second. In an earlier run, right after the computer had restarted, one took 1.01.

In all of this a script played the agents. What no test has shown yet stands below.

## Not tested

- **Daily work with versions 3.2 to 3.5.1 in a real project.** One real project was upgraded to 3.2.1. The repairs were tested on invented data.
- **Versions 3.3, 3.5 and 3.5.1 on a Mac.** The new permission profile of Codex closes more there than the old one did, and was not tried. Nothing of them was run there. The full suites of 3.4 were not run there either.
- **3.5 and 3.5.1 with real chats.** No team of Claude Code or Codex chats has worked with it. So it is not known how well real agents say how sure they are, how useful the investigator's causes are, or how often the exam finds a change for the worse.
- **Whether the forecast is right.** `team.py deadline` was tested with invented projects. Its probability was not compared with the end of a real one.
- **Refused work of a cancelled task.** A task that started with 3.4 on the reported code of another one goes back to its builder when the other is cancelled. The tool does not see it when the card started before 3.4 or with `--passes-after`. Look at such a task yourself.
- **Claude Code and Codex in one team.** Both can be installed together. Both at work in one project was not run.
- **Codex with a code host.** The one real task used a folder as the server.
- **Long tests on a real CI machine.** One short check ran on one, from the start to the record. Red, cancelled and lost runs, limits of time and money were run with a stand-in for the code host.
- **Windows.** Nothing was run there.
- **A new project from start to end with real chats.** Two teams of real chats worked with 3.1 in projects that existed before. So whether agents follow the written rules, where no tool checks them, is known only in part.
- **Permission questions and private folders in a real chat.** It was not seen that Claude Code calls the guard for its read and search tools.
- **Speed of a team.** That joined checks, the limit on started tasks, smaller batches or journeys make a team faster was not measured.
- **Several days without a person**, and more than two lanes of builders.
- **The runner and the waiting at the end of a turn** with real chats and real costs. No product's own usage limit was read.
- **Full checks of several roles at once** with real test suites.
- **A real code host with two accounts**, reading an approval from it, a protected branch and its squash or rebase buttons, and real issues.
- **The upgrade of a real project to 3.2 or later.** Upgrades from 2.0, 3.0, 3.1, 3.1.1, 3.2, 3.2.1, 3.3 and 3.4 were run with invented projects. Real ones went from 2.0 and from 3.0 to 3.1, and one from 3.1 to 3.2.1. The upgrade from 1.1 was not run on this build. The upgrade from 1.0 has no test of its own.
- **Taking back an upgrade** from 1.1. It was run from 2.0, 3.0, 3.1, 3.1.1, 3.2, 3.2.1, 3.3 and 3.4.
- **Whether the hooks also act on helpers** that a chat starts.
- **Cloud sessions with several repositories.** The hooks may not run there.
- **The dashboard** in other browsers, and in print.
- **Publishing the dashboard to a real web server.**

## Known limits

- Two projects cannot share one `state` folder. Give each project its own parent folder.
- The kit counts tokens from the logs that Claude Code and Codex keep on the computer. A chat that keeps no log there is not counted. The cost is these tokens times the prices you named, never a bill. For a CI machine it adds up the minutes and the price you named.
- It cannot invite a reviewer, make a sign-in narrower or install a program. It finds what is missing and tells you what to do.
- Your own CI machine must not serve a public repository: a pull request of a stranger could run its code there.
- Several chats use more tokens than one.
- Commands and saves get slower in a very large project. Since version 3.1.1 a computer keeps what it has read. On an invented project with 2,000 tasks and 9,000 messages (Linux) a usual command opens about 20 record files instead of 20,000, and a save about 2,000 instead of 46,000. A save took about 2 seconds there. On a Mac, or with the real projects, it was not measured yet.
- A proof says that one test saw one fault on one commit. It does not say that the test is good.
- When a file is renamed and rewritten at once, the tool may ask whether a finished task is still there although it is. Answer the question once.
- A journey run is a record of the merge role. The tool does not see the run itself.

---

← [FAQ](FAQ.md) · [Documentation](Home.md)
