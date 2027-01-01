## Proven by a run of 3.5.1

Every suite was run on the sources of 3.5.1 on 1 January 2027, on Linux only (4 processors, Python 3.13, git 2.43, bash 5).

| What | Result |
|---|---|
| `selftest.sh` | `670 cases, 0 failed.` |
| `test-hooks.sh` | `431 cases, 0 failed.` |
| `e2e.sh`, all four forms | passed |
| `test_tools.sh`, with `speed.sh`, `test_mainword.py` and the three tests of the Codex adapter | `249 cases, 0 failed.` |
| `test-probes.py`, `test-bound.sh` | `170 cases, 0 failed.`, `13 cases, 0 failed.` |
| `check_arch.py`, `check_safe.py`, `check-skills.sh --kit` | `23 rules, 0 broken.`, `22 scripts, 0 faults.`, `10 skill files, 0 faults.` |
| `attack.sh` | `2236 cases, 0 failed.` |
| `test-install.sh`, with the upgrades from 2.0 to 3.5, and back | `327 cases, 0 failed.` |
| `codex/test_linux.py`, from the finished installer, in the real sandbox of Codex 0.180.0 | `7 cases, 0 failed` |

**One limit is close.** In the run beside `attack.sh` one of the 249 cases failed: `brief coordinator` took 1.02 seconds with 1,700 tasks, and the limit is 1. Alone, `speed.sh` passed three times (0.99, 0.97 and 0.96; 3.5 needs 0.98), and the whole suite was run again alone.

**The repairs fail without them.** The same trial with the profile of 3.5 failed for all six roles. The case of the expectation failed twice in 20 runs around a change of the minute, and not once in 20 after the repair. The old and the new answers of the speed repair were compared on about 900 invented merged tasks: they are the same.

**Not run with 3.5.1:** a Mac, Windows, a team of real chats with a real model, a real code host with two accounts, a real project.

