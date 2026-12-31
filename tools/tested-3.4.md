## Proven by a run of 3.4

Every suite was run on the sources of 3.4 on 31 December 2026, on Linux only (4 processors, Python 3.13, git 2.43, bash 5).

| What | Result |
|---|---|
| `selftest.sh` | `670 cases, 0 failed.` |
| `test-hooks.sh` | `431 cases, 0 failed.` |
| `e2e.sh`, all four forms | passed |
| `test_tools.sh`, with `speed.sh`, `test_waits.py`, `test_ready.py`, `test_saves.py`, `test_dependencies.py`, `test_role_access.py` | `216 cases, 0 failed.` |
| `test-probes.py`, `test-bound.sh` | `170 cases, 0 failed.`, `13 cases, 0 failed.` |
| `check_arch.py`, `check_safe.py`, `check-skills.sh --kit` | `22 rules, 0 broken.`, `22 scripts, 0 faults.`, `9 skill files, 0 faults.` |
| `attack.sh` | `2235 cases, 0 failed.` |
| `test-install.sh`, with the upgrades from 2.0, 3.0, 3.1, 3.1.1, 3.2, 3.2.1 and 3.3, and back | `305 cases, 0 failed.` |
| Codex adapter, cost and dispatch tests | passed |

**Work built on other work.** `attack.sh` part 54 (25 cases) follows a task that was built on another one which is then sent back, repaired or approved; 19 of the 25 fail on 3.3.

**Planning before the second account.** Seven cases of `test_waits.py`: the product manager plans without a reviewer account, a builder gets nothing, one account in both places holds the start, and two accounts release it.

**What has to be ready, the tokens and the sign-ins.** `test_ready.py` has 62 cases, with a stand-in for GitHub and with logs in the form that Claude Code and Codex write. The logs of one real Claude Code chat, 34 MB, were counted in half a second. The form of the Codex logs comes from published descriptions; no log of a real Codex chat was read.

**No rule asks for what cannot be given yet.** Four generated projects ran from an empty folder to their last task with every strict rule on at once, the readiness list too.

**zsh.** One installation, five role folders and the first saves were made in zsh 5.9 on Linux, in a folder with spaces in its name.

**One real task with Codex** went through all eight steps on a Mac, on an earlier build of 3.4 and with a folder as the server. The reviewer refused the first version and passed the repaired one.

**On that Mac one speed limit is missed.** In the test project with 1,700 cards a save took 3.55 seconds of the processor; the limit is 3.00. Version 3.3 took 5.44 there. On Linux the limit is kept.

**Not run with 3.4:** a team of real Claude Code chats, a real code host with two accounts, a real project, Windows. The suites as a whole were not run on a Mac.

