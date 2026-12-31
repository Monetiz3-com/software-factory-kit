## Proven by a run of 3.5

Every suite was run on the sources of 3.5 on 31 December 2026, on Linux only (4 processors, Python 3.13, git 2.43, bash 5).

| What | Result |
|---|---|
| `selftest.sh` | `670 cases, 0 failed.` |
| `test-hooks.sh` | `431 cases, 0 failed.` |
| `e2e.sh`, all four forms | passed |
| `test_tools.sh`, with `speed.sh` and the tests `test_agents.py`, `test_finish.py`, `test_borrowed.py`, `test_prove.py` and `test_ready.py` | `244 cases, 0 failed.` |
| `test-probes.py`, `test-bound.sh` | `170 cases, 0 failed.`, `13 cases, 0 failed.` |
| `check_arch.py`, `check_safe.py`, `check-skills.sh --kit` | `23 rules, 0 broken.`, `22 scripts, 0 faults.`, `10 skill files, 0 faults.` |
| `attack.sh` | `2236 cases, 0 failed.` |
| `test-install.sh`, with the upgrades from 2.0, 3.0, 3.1, 3.1.1, 3.2, 3.2.1, 3.3 and the internal 3.4, and back | `316 cases, 0 failed.` |

**The architecture was attacked, not described.** `test_agents.py` has 104 cases. Each one plays an agent that ignores its instructions and tries to break one of the twelve parts of the definition. A part or a kind of role that no case attacks fails the test.

**The strict rules lock no team up.** 30 generated projects ran from an empty folder to their last task with every rule of a new installation on. Their agents know one command, `team.py due`, and do what it prints.

**Not run with 3.5:** a Mac, Windows, a team of real chats, a real code host with two accounts, a real project, a log of a real Codex chat.

