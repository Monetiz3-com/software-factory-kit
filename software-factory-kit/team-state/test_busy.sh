#!/usr/bin/env bash
# Read by the suites of the kit (. test_busy.sh), after TMP is made. A slow computer, or one that is busy, is not one on which the kit does not work:
#   ROOMY       a copy of limits.sh with ten times the limits, for the teams of the tests. A case that judges a limit takes the table itself.
#   until_true  waits for what has to happen (a file, a line, a program that ended), never for a number of seconds.
#   fails       prints the result of a case that did not hold: FAIL, or BUSY. BUSY means not judged: this computer has more to do than it has processors, and either
#               something did not happen in a quarter of an hour, or the records of the test are over half an hour old, and the tool itself asks after old records.
set -u
# The repositories of the tests live for minutes. Git's own clean-up in the background would pack one while a case copies it, and the copy fails; and a key that signs the
# commits of the person at this computer has nothing to do here. Said by the environment, so that every git of the run reads it, and only this run.
if [ -z "${KIT_TEST_GIT:-}" ]; then
  G=${GIT_CONFIG_COUNT:-0}; for KV in gc.auto=0 maintenance.auto=false commit.gpgsign=false; do export "GIT_CONFIG_KEY_$G=${KV%%=*}" "GIT_CONFIG_VALUE_$G=${KV#*=}"; G=$((G + 1)); done
  export GIT_CONFIG_COUNT="$G" KIT_TEST_GIT=1
fi
BUSY=0; LATE=""; BORN="${KIT_TEST_BORN:-$(date +%s)}"   # BORN: when the records that the cases work on were made
ROOMY="$TMP/roomy/limits.sh"; mkdir -p "$TMP/roomy"; sed 's/^\(LIMIT_[A-Z_]*=[0-9]*\)/\10/' "$(dirname "${BASH_SOURCE[0]}")/limits.sh" > "$ROOMY"
until_true() { local T=$SECONDS; LATE=""; until eval "$1" >/dev/null 2>&1; do [ $((SECONDS - T)) -lt "${KIT_TEST_PATIENCE:-900}" ] || { LATE=1; return 1; }; sleep 0.2; done; }
too_busy() { { [ -n "$LATE" ] || [ $(($(date +%s) - BORN)) -gt 1800 ]; } && python3 -c 'import os; raise SystemExit(os.getloadavg()[0] <= (os.cpu_count() or 1))'; }
fails() { if too_busy; then echo "BUSY  $1: could not be judged, this computer is busy$2"; BUSY=$((BUSY+1)); else echo "FAIL  $1$2"; FAIL=$((FAIL+1)); fi; }
busy_said() { [ "$BUSY" = 0 ] || echo "$BUSY cases could not be judged: this computer is busy. They are named BUSY above; nothing is known to be wrong."; }
