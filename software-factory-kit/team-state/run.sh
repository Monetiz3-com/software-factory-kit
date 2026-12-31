#!/usr/bin/env bash
# Runs the team without a person. Off unless you start it. For each role folder it updates the state and asks
# `team.py due <role>`; when something is due it starts one headless turn of that role (`claude -p`) with the due
# lines. Where nothing moves it asks `team.py still` why: a rest or a usage limit that ends at a known time is waited for
# here, with the records read again every few seconds; then the work goes on by itself. Else it ends and says who starts it again, and how.
# Usage: run.sh <team folder> <most turns> <most USD>          Example: ../state/run.sh ~/team 40 20
#   <team folder> holds one folder for each role: <role>/code (the repository) and <role>/state (its state folder,
#   with the role stored by session-start.sh). CLAUDE_CMD names the agent command when it is not "claude".
#   RUN_PAUSE is the wait in seconds after a round in which nothing moved (30).
# The cost of a turn is read from the command's JSON answer (total_cost_usd); an answer without a usable cost stops the run.
set -u
TEAM="$(cd "${1:?Usage: run.sh <team folder> <most turns> <most USD>}" && pwd)" || exit 2
MOST="${2:?Give the most turns to start, for example 40}"; USD="${3:?Give the most USD to spend, for example 20}"
HERE="$(cd "$(dirname "$0")" && pwd)"; AGENT="${CLAUDE_CMD:-claude}"; TURNS=0; SPENT=0; IDLE=0
command -v "$AGENT" >/dev/null || { echo "The command $AGENT was not found. Install it, or name the agent command in CLAUDE_CMD."; exit 2; }
calc() { python3 -c 'import sys; from decimal import Decimal; a, b = map(Decimal, sys.argv[2:4]); print(a + b if sys.argv[1] == "add" else a - b if a > b else "none")' "$@"; }
shared() { local S; for S in "$TEAM"/*/state; do git -C "$S" ls-remote -q origin team-state 2>/dev/null | cut -c1-40; return; done; }
number() { case "$1" in ""|*[!0-9]*) echo 0 ;; *) echo "$1" ;; esac; }
TOLD=""; AGAIN="Start it again, in a terminal: $(printf '%q ' "$0" "$TEAM" "$MOST" "$USD")"; SAID=""
ends() { echo "Stopped: $1 $TURNS turns were started, $SPENT USD spent. $AGAIN"; exit 0; }
shorter() { python3 "$HERE/team_short.py" "$1" 2>/dev/null || cat; }   # each line in at most so many signs, every command in it whole
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
OWN=""; trap '[ -z "$OWN" ] || clean "$OWN"' EXIT
# own <state folder>: this runner's own copy of the shared records, made once. What holds the team is read there alone: in the folder of a role lies also
# what its chat wrote and has not saved yet, and a team that goes on for one role and rests for the others does not move.
own() { local URL; [ -z "$OWN" ] || return 0
  URL="$(git -C "$1" remote get-url origin 2>/dev/null)" && OWN="$(made)" && git -C "$1" clone -q -b team-state --single-branch "$URL" "$OWN/state" >/dev/null 2>&1 && [ -f "$OWN/state/team.py" ] && return 0
  [ -z "$OWN" ] || clean "$OWN"; OWN=""; return 1; }
# look <state folder>: read the shared records again and ask what holds the team: KIND (a word of team_still.py), UNTIL (the time at which that ends by
# itself, or 0) and SAID. Where nobody answers, that is said, and what was known before is kept.
look() { local FOUND AT="$1"
  if own "$1"; then AT="$OWN/state"; else [ -n "$UNTIL" ] || echo "The shared records could not be copied; the folder $1 is read as it is."; fi
  git -C "$AT" pull -q --rebase origin team-state >/dev/null 2>&1 || [ -n "$UNTIL" ] || echo "The state in $AT could not be updated; its last saved copy is read."
  if FOUND="$(python3 "$AT/team.py" still 2>&1)"; then KIND="$(printf '%s\n' "$FOUND" | sed -n '1s/|.*//p')"; UNTIL="$(number "$(printf '%s\n' "$FOUND" | sed -n '1s/.*|//p')")"; SAID="$(printf '%s\n' "$FOUND" | sed -n '2p')"
  else UNTIL="${UNTIL:-0}"; KIND=""; SAID="nobody can tell why: team.py still failed in $AT: $(printf '%s\n' "$FOUND" | tail -1 | shorter 200)"; fi; }
# rests: waits until what holds the team ends: at its time, or before it when the records say so (the owner resumed, the limit starts anew). They are
# read again in short steps. Fails where nothing is to be waited for: KIND and SAID say what there is.
rests() { local AT UNTIL="" STEP="${RUN_PAUSE:-30}"; [ "$STEP" -ge 1 ] && [ "$STEP" -le 10 ] || STEP=$((STEP < 1 ? 1 : 10)); KIND=""
  for AT in "$TEAM"/coordinator/state "$TEAM"/*/state; do [ -f "$AT/team.py" ] && break; done
  look "$AT"
  if [ "$KIND" = "own job" ]; then   # its end is seen in the folder of the role, which the next round asks
    [ "$SAID" = "$TOLD" ] || echo "Nothing moves now: $SAID."; TOLD="$SAID"; sleep "$STEP"; IDLE=1; return 0; fi
  [ "$UNTIL" -gt "$(date +%s)" ] || return 1
  echo "Nothing moves now: $SAID. The runner waits for that time, or until it is ended before, and goes on by itself."
  while [ "$(date +%s)" -le "$UNTIL" ]; do sleep "$STEP"; look "$AT"; done; IDLE=0; }
while :; do
  BEFORE="$(shared)"
  for CODE in "$TEAM"/*/code; do
    [ ! -f "$(dirname "$CODE")/.codex-role" ] || continue
    S="$(dirname "$CODE")/state"; ROLE="$(cat "$S/.role" 2>/dev/null)"; [ -n "$ROLE" ] || continue
    git -C "$S" pull -q --rebase origin team-state >/dev/null 2>&1 || echo "$ROLE: the state could not be updated; its last saved copy is read."
    DUE="$(python3 "$S/team.py" due "$ROLE" 2>/dev/null)"; RC=$?
    case "$RC" in 0|3) ;; *) echo "$ROLE: nobody can tell what is due: team.py due $ROLE failed (exit code $RC) in $S: $(python3 "$S/team.py" due "$ROLE" 2>&1 | tail -1 | shorter 200)"; continue ;; esac
    case "$DUE" in "PAUSED by the owner"*) rests && continue 2
      case "$KIND" in "waits for the owner"|"") ends "$SAID. When that is done:" ;; esac   # else the shared records know of no pause: this folder is behind them, and the next round reads it again
      echo "$ROLE: its folder still shows a pause that is over. It is read again in the next round."; continue ;; esac
    [ "$RC" -eq 3 ] || continue
    if ! ON="$(printf '%s\n' "$DUE" | python3 "$S/team.py" again "$ROLE" 2>&1)"; then   # the same duties again and nothing moved: it waits, and after the third time the coordinator is told
      printf '%s\n' "$ON" | shorter 300
      case "$ON" in HELD*) "$S/sync.sh" "$ROLE" >/dev/null 2>&1 || echo "$ROLE: that it is held could not be shared; it is tried again in the next round." ;; esac
      continue; fi
    LEFT="$(calc left "$USD" "$SPENT")"
    [ "$LEFT" != none ] || { ends "the most allowed is $USD USD."; }
    [ "$TURNS" -lt "$MOST" ] || { ends "$MOST turns are the most allowed."; }
    TURNS=$((TURNS + 1)); echo "turn $TURNS: $ROLE"
    date -u "+%Y-%m-%d %H:%M UTC" > "$S/.runner"   # kept in this folder only: team.py doctor reads it as "a runner wakes this role"
    OUT="$(cd "$CODE" && "$AGENT" -p "You are $ROLE. Nobody typed this: the runner found these lines due for you. Act on each line by the team rules, save, and end the turn.
$DUE" --output-format json --max-budget-usd "$LEFT" 2>&1)" || echo "$ROLE: the turn ended with an error: $(printf '%s' "$OUT" | tail -1 | shorter 200)"
    if ! COST="$(printf '%s' "$OUT" | python3 -c 'import json, math, sys
try:
    value = json.loads(sys.stdin.read().strip().splitlines()[-1])["total_cost_usd"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError
    print(value)
except (ValueError, KeyError, TypeError, IndexError, OverflowError):
    sys.exit(1)')"; then
      echo "Stopped: cost of turn $TURNS ($ROLE) is unknown. Earlier metered turns total $SPENT USD. Reconcile usage before restarting." >&2
      exit 3
    fi
    SPENT="$(calc add "$SPENT" "$COST")"
  done
  if [ "$(shared)" = "$BEFORE" ]; then IDLE=$((IDLE + 1)); [ "$IDLE" -ge 2 ] || sleep "${RUN_PAUSE:-30}"; else IDLE=0; fi
  [ "$IDLE" -lt 2 ] || rests || ends "nothing moved in two rounds: $SAID. When that is done:"
done
