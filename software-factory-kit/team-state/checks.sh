#!/usr/bin/env bash
# Run the project's independent checks at the same time, each with a time limit.
# Usage: checks.sh quick|full [config.json] [--for merge] [--here]   --here: on this computer, also when the setting checks.where sends it to a CI machine
#        checks.sh run [--light] [--limit <seconds>] [config.json] -- <command>  any heavy command: it takes a place in the same
#                                                            queue. --light: a short command, in the places of the quick checks.
#                                                            --limit: its time limit, when it needs longer than the checks may
#                                                            --kind database|long: which kind it is, for checks.where_database and
#                                                            checks.where_long: there the workflow of that kind runs in its place
#        checks.sh join [config.json]                        the short commands of checks.join (generated files, types), for work that
#                                                            was joined; full --for merge runs them first and stops when one fails
#        checks.sh queue                                     who has a place on this computer, who waits, and since when
# It is called from any folder of a working copy, with the path that leads to it there: ../state/checks.sh in the code folder,
# ../../state/checks.sh in a copy that team.py copy made. The settings are those of the state folder this script lies in, and
# the commands run in the top folder of the copy it is called from (with a config.json named: in the current folder).
# COMMIT names the commit that was tested; the facts of the RUN line carry it, and team.py checked takes no result for another one.
# The file holds {"checks": {"quick": {"name": "command"}, "full": {...}, "time_limit_seconds": <seconds>}}
# Exit 0: all passed. 1: a check failed or timed out. 2: wrong use or bad file, or the full check is not for this role to run. 4: nothing configured, so not run.
# 5: NOT A RESULT: a check timed out while the computer was overloaded, or the disk was full; run it again, it says nothing
# about the task. Also 5: too little free disk (disk_floor_gb), nothing was started. 124: a command of run ended at its time
# limit with everything it had started: no result either. Else run ends with the exit code of its command.
# Every run takes a place on the computer (gate.sh), so that several chats on it do not make each other's checks time out: a
# full one of checks.parallel places (default 1), a quick one of checks.light (default: processors / 6, at least 1). The runs
# wait in the order they came, each class in a line of its own; a run --kind database takes one of checks.database_parallel places
# (default 1), and a command that ended within checks.short_seconds (default 120) the last time does not wait behind long ones; the merger's run (--for merge) goes to the head. KIT_WORKERS tells each command how many
# workers it may start (checks.workers; default: two thirds of the processors, divided by the places). The RUN line holds the
# facts of the run for the record: team.py checked ... --run <facts> (load, processors, wait, host, disk, commit, slow commands, re-runs).
set -u   # an unset variable stops the script; it never becomes an empty name
case "$0" in */*) HERE="${0%/*}" ;; *) HERE=. ;; esac; HERE="$(cd "$HERE" && pwd -P)"   # the state folder: this script lies in it
. "$HERE/gate.sh" || { echo "checks.sh needs gate.sh beside it" >&2; exit 2; }   # the queue of this computer
MODE="${1:-}"; CONFIG="$HERE/config.json"; OWN=1; FOR=""; CLASS=heavy; MAX=""; KIND=""; HEREONLY=""; HEAVY=()
usage() { echo "Usage: checks.sh quick|full|join [config.json] [--for merge] [--here]   or   checks.sh run [--light] [--kind database|long] [--here] [--limit <seconds>] [config.json] -- <command>   or   checks.sh queue" >&2; exit 2; }
if [ "$MODE" = queue ] && [ $# -le 2 ]; then   # a view: --lines gives it as the tool reads it
  [ "${2:-}" != --lines ] || { gate_state; exit 0; }
  [ $# -eq 1 ] || usage
  gate_state | awk -F'|' '{ print ($1 == "place" ? "PLACE " : "WAITS ") $2 ": " $3 ", " $4 ", for " $5 " s" } END { if (!NR) print "QUEUE empty: no check and no heavy run on this computer" }'; exit 0
fi
case "$MODE" in quick|full|join|run) shift ;; *) usage ;; esac
while [ $# -gt 0 ]; do
  case "$1" in
    --light) [ "$MODE" = run ] || usage; CLASS=light; shift ;;
    --limit) [ "$MODE" = run ] && [ $# -ge 2 ] || usage; MAX="$2"; shift 2; case "$MAX" in ''|*[!0-9]*|0*) usage ;; esac ;;
    --here) HEREONLY=1; shift ;;
    --kind) [ "$MODE" = run ] && [ $# -ge 2 ] || usage; case "$2" in database|long) KIND="$2" ;; *) usage ;; esac; shift 2 ;;
    --for) [ $# -ge 2 ] || usage; FOR="$2"; shift 2 ;;
    --) shift; while [ $# -gt 0 ]; do HEAVY[${#HEAVY[@]}]="$1"; shift; done ;;
    *) CONFIG="$1"; OWN=""; shift ;;
  esac
done
case "$FOR" in ""|merge) ;; *) usage ;; esac
[ "$MODE" != run ] || [ "${#HEAVY[@]}" -gt 0 ] || usage
copy_git() { ( unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE; git -c core.fsmonitor=false -c core.untrackedCache=false -c core.quotePath=false "$@" 2>/dev/null ) }   # asked about this copy, whatever a caller has set
TOP="$(copy_git rev-parse --show-toplevel)"
if [ "$MODE" != run ] && [ -n "$TOP" ]; then
  [ "$(cd "$TOP" && pwd -P)" != "$HERE" ] || { echo "checks.sh was called from the state folder, which holds no code: go to the code folder or to a copy (team.py copy) and call it from there, by the path $HERE/checks.sh" >&2; exit 2; }
  [ -z "$OWN" ] || cd "$TOP" || exit 2
fi
changed() {   # the files here that are in no commit, and those that git was told not to compare or that a filter hides: the question that a copy is asked before it goes (team_only.py)
  [ -n "$TOP" ] || return 0
  copy_git status --porcelain --untracked-files=all --ignore-submodules=none | cut -c4-
  python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
from pathlib import Path; from team_only import CannotTell, hidden
try: names = [n for part in hidden(Path(sys.argv[2])) for n in part]
except CannotTell as why: names = [str(why)]
sys.stdout.buffer.write("".join(n + "\n" for n in names).encode("utf-8", "surrogateescape"))' "$HERE" "$TOP" 2>/dev/null || [ ! -r "$HERE/team_only.py" ] || echo "(git could not be asked which files it does not compare)"
}
left_over() {   # what an earlier run left in this copy: git ignores it, and no tool makes it anew (team_only.left_over); one line, or nothing
  [ -z "$TOP" ] || [ ! -r "$HERE/team_only.py" ] || python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
from pathlib import Path; from team_only import CannotTell, left_over
try: names = left_over(Path(sys.argv[2]))
except CannotTell as why: names = ["not known, " + str(why)]
print("LEFT OVER: " + ", ".join(names[:8]) + (" and %d more" % (len(names) - 8) if names[8:] else "") if names else "", end="")' "$HERE" "$TOP" 2>/dev/null
}
not_run() { echo "not_run: no $MODE checks are configured"; exit 4; }
[ -e "$CONFIG" ] || [ "$MODE" = run ] || not_run
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
TMP="$(made)" || { echo "No temporary folder could be made in ${TMPDIR:-/tmp}. Nothing was run." >&2; exit 2; }
cleanup() {
  for f in "$TMP"/*.pid; do   # a check still running, for example after Ctrl-C
    [ -s "$f" ] && kill -KILL -- "-$(cat "$f")" 2>/dev/null
  done
  clean "$TMP"
  gate_leave
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

# The limit first, then name and command in turn, each ended by a NUL byte.
python3 -I -c '
import json, sys
try:
    import os
    sys.path.insert(0, sys.argv[3]); sys.dont_write_bytecode = True
    from team_settings import CHECK_SECONDS
    whole = json.load(open(sys.argv[1], encoding="utf-8")) if os.path.exists(sys.argv[1]) else {}
    checks = whole.get("checks", {})
    group = dict(checks.get(sys.argv[2], {}))
    if sys.argv[2] == "join":   # every test file that the join adds or changes runs first, beside the rules that hold for the whole repository
        from team_tests import touched_command
        line, others = touched_command(whole, ".")
        group.update({"the changed tests": line} if line else {})
        if others and not line:
            print("NO TEST in the files of the tests that this join touches (" + ", ".join(others[:8]) + "): the full check runs the tests that use them", file=sys.stderr)
    if sys.argv[2] in ("quick", "join"):   # the short tests that look at the whole repository, and those that the changed files are tied to
        from team_tests import tied
        group.update({"guard " + n: c for n, c in (checks.get("guards") or {}).items()})
        group.update({"tied to " + n: c for n, c in tied(whole, ".").items()} if sys.argv[2] == "quick" else {})
    limit, places = checks.get("time_limit_seconds", CHECK_SECONDS), checks.get("parallel", 0)
    light, floor = checks.get("light", 0), whole.get("disk_floor_gb", 10)
    assert type(places) is int and places >= 0, "parallel must be a whole number above 0"
    assert type(light) is int and light >= 0, "light must be a whole number above 0"
    assert type(floor) is int and floor >= 0, "disk_floor_gb must be a whole number"
    workers, slow, flaky = checks.get("workers", 0), checks.get("slow_fraction", 0.6), checks.get("flaky", [])
    assert type(workers) is int and workers >= 0, "workers must be a whole number"
    assert isinstance(slow, (int, float)) and 0 < slow <= 1, "slow_fraction is a number above 0, at most 1"
    assert isinstance(flaky, list) and all(isinstance(n, str) for n in flaky), "flaky is a list of check names"
    probe, clean = str(checks.get("timings_probe") or ""), "yes" if checks.get("clean_first") is True else "no"
    assert type(limit) is int and limit > 0, "time_limit_seconds must be a whole number above 0"
    assert all(isinstance(c, str) and c.strip() and "\0" not in c + n for n, c in group.items()), \
        "every check needs a command"
except Exception as why:
    sys.exit("cannot read %s: %s" % (sys.argv[1], why))
short = [checks.get("database_parallel", 0), checks.get("short_parallel", 0), checks.get("short_seconds", 120)]
assert all(type(v) is int and v >= 0 for v in short), "database_parallel, short_parallel and short_seconds are whole numbers"
out = [str(v) for v in short] + [str(limit), str(places), str(light), str(workers), str(floor), str(slow), probe, "|".join(" ".join(n.split()) for n in flaky), clean] + [part for name, command in group.items() for part in (" ".join(name.split()), command)]
sys.stdout.buffer.write("".join(p + "\0" for p in out).encode())
' "$CONFIG" "$MODE" "$HERE" > "$TMP/list" || exit 2

N=0; NAMES=(); COMMANDS=()
{
  IFS= read -r -d '' GATE_DATA; IFS= read -r -d '' GATE_SHORT; IFS= read -r -d '' GATE_SHORT_MOST
  IFS= read -r -d '' LIMIT; IFS= read -r -d '' PLACES; IFS= read -r -d '' GATE_LIGHT; IFS= read -r -d '' WORKERS; IFS= read -r -d '' GATE_FLOOR_GB
  IFS= read -r -d '' SLOW; IFS= read -r -d '' PROBE; IFS= read -r -d '' FLAKY; IFS= read -r -d '' CLEAN
  while IFS= read -r -d '' name && IFS= read -r -d '' command; do
    NAMES[$N]="$name"; COMMANDS[$N]="$command"; N=$((N+1))
  done
} < "$TMP/list"
[ "$N" -gt 0 ] || [ "$MODE" = run ] || not_run

load_now() {   # the 1-minute load of this computer; empty where it cannot be read. KIT_CHECKS_LOAD stands in for it in a test.
  if [ -n "${KIT_CHECKS_LOAD:-}" ]; then echo "$KIT_CHECKS_LOAD"
  elif [ -r /proc/loadavg ]; then local one rest; read -r one rest < /proc/loadavg; echo "$one"
  else sysctl -n vm.loadavg 2>/dev/null | tr -d '{}' | awk '{print $1}'; fi
}
GATE_PLACES="$PLACES"; GATE_WORKERS="$WORKERS"; GATE_FIRST="$FOR"; GATE_WHAT="$MODE"
case "$MODE" in quick|join) CLASS=light ;; esac
ROLE="$(gate_role)"   # the tool knows whose the full check is; inside a run that somebody started for a named reason nobody asks
if [ "$MODE" = full ] && [ -n "$ROLE" ] && [ -z "${KIT_GATE_HELD:-}" ] && [ -r "$GATE_HOME/team.py" ]; then python3 "$GATE_HOME/team.py" checked "$ROLE" --may full >&2 || exit 2; fi
# there <kind> <why>: this check on the CI machine, when the setting sends it there (team_ci.py). It takes no place of this computer. It returns only when the run goes on here.
there() {
  local WAY RC HEAD; WAY="$(python3 "$HERE/team_ci.py" where "$1" 2>/dev/null)" || WAY=local
  [ "${WAY:-local}" != local ] || return 0
  HEAD="$(copy_git rev-parse -q --verify HEAD)"; [ -n "$HEAD" ] || { echo "NOT STARTED: this folder is no working copy of git, and the CI machine gets a commit" >&2; exit 2; }
  [ -z "$(changed)" ] || { echo "NOT STARTED: the CI machine gets the commit ${HEAD:0:12}, and files here are in no commit: $(changed | head -3 | tr '\n' ' '). Commit what belongs to it, or run it here: --here" >&2; exit 2; }
  python3 "$HERE/team_ci.py" run "$1" "$HEAD" "$ROLE" "$FOR"; RC=$?
  [ "$RC" -eq 9 ] || exit "$RC"
  [ "$WAY" = ci-then-local ] || { echo "NOT A RESULT: checks.where = $WAY, so nothing runs on this computer in its place (ci-then-local does that, and --here for one run)."; exit 5; }
  echo "ON THIS COMPUTER: the CI machine did not take the run, so it runs here."
}
[ "$HEREONLY" = 1 ] || [ -n "${KIT_GATE_HELD:-}" ] || [ -z "$OWN" ] || case "$MODE:$KIND" in
  full:) if [ "$FOR" = merge ]; then "$BASH" "$HERE/checks.sh" join; RC=$?; case "$RC" in 0|4) ;; *) echo "JOIN FAILED: the full check was not started."; exit "$RC" ;; esac; fi; there full ;;
  run:?*) there "$KIND" ;;
esac
[ "$KIND" != database ] || CLASS=data
[ "$MODE" != run ] || { WAS="$CLASS"; CLASS="$(gate_kind "$(gate_took "${HEAVY[*]}")" "$CLASS")"
  case "$WAS:$CLASS" in light:heavy) echo "HEAVY: this command took $(gate_took "${HEAVY[*]}") s here the last time, so it takes the place of a heavy run (checks.short_seconds)" ;; heavy:short) echo "SHORT: this command took $(gate_took "${HEAVY[*]}") s here the last time, so it does not wait behind the long ones" ;; esac; }
gate_again() {   # <seconds waited>: read the places anew: this file when it changed, every 20 s also what the others shared
  local P L D S W; [ $(($1 % 20)) -eq 0 ] || [ "$CONFIG" -nt "$TMP/list" ] || return 0
  touch "$TMP/list"; read -r P L D S W <<< "$(python3 -B "$HERE/team_slots.py" numbers "$CONFIG" ${OWN:+own} 2>/dev/null)"
  case "${W:-x}$P$L$D$S" in *[!0-9]*) return 0 ;; esac
  GATE_PLACES="$P"; GATE_LIGHT="$L"; GATE_DATA="$D"; GATE_SHORT="$S"; GATE_WORKERS="$W"
}
ASKED="$(date +%s)"; gate_enter "$CLASS" || exit $?
if [ -n "$ROLE" ] && [ "$GATE_WAITED" -ge "${KIT_ORDER_AFTER:-20}" ] && [ -r "$GATE_HOME/team_fresh.py" ]; then   # it waited: an order may have come that makes this run idle work
  ORDERS="$(python3 "$GATE_HOME/team.py" fetch "$ROLE" --orders "$ASKED" 2>/dev/null)"
  if [ $? -eq 3 ]; then printf '%s\n' "$ORDERS"; echo "NOT STARTED: this came in for $ROLE while the run waited for its place. Read it (team.py inbox $ROLE), acknowledge it, then start the run that is still wanted."; exit 5; fi
fi
TESTED=""; CHANGED=""; [ "$MODE" != run ] || [ -z "$TOP" ] || { TESTED="$(copy_git rev-parse -q --verify HEAD)"; CHANGED="$(changed)"; }
facts_of() {   # <exit code> [time]: the RUN line of a command of run, with the same facts as a check, for its record
  local NOW COUNT="" LOAD WORD; [ -n "$TESTED" ] || return 0; [ -z "${KIT_GATE_HELD:-}" ] || [ "$GATE_PLACE" != "" ] || return 0
  NOW="$(changed)"; [ "$(copy_git rev-parse -q --verify HEAD)" = "$TESTED" ] || NOW="the commit itself"; [ -n "$CHANGED" ] || CHANGED="$NOW"
  [ -z "$CHANGED" ] || COUNT="$(printf '%s\n' "$CHANGED" | wc -l | tr -d ' ')"
  LOAD="$(load_now)"; WORD="$(printf '%s' "${HEAVY[*]}" | tr -c 'A-Za-z0-9 ./_:=-' '_' | cut -c1-80)"
  echo "RUN load ${LOAD:-not read} on $GATE_PROCS processors of $GATE_HOST, waited ${GATE_WAITED}s. The facts of this run for a record: team.py checked <role> <task> --commit $TESTED --result $([ "$1" = 0 ] && echo pass || echo "fail|void") --command \"...\" --minutes $(((SECONDS - BEGAN + 59) / 60)) --run \"load=${LOAD:-0}|$(gate_facts)|commit=$TESTED${COUNT:+|changed=$COUNT}$([ "$1" = 0 ] || echo "|${2:-failed}=$WORD")\""
}
if [ "$MODE" != run ]; then   # read when the place is there: this is what the commands see
  TESTED="$(copy_git rev-parse -q --verify HEAD)"; CHANGED="$(changed)"
  echo "COMMIT ${TESTED:-not read: this folder is no working copy of git}${TESTED:+ in $PWD}${CHANGED:+, with files that are in no commit}"
  LEFT=""; [ "$MODE" != full ] || LEFT="$(left_over)"
  if [ -n "$LEFT" ]; then
    echo "$LEFT. Git ignores this and no folder of the setting build_folders holds it, so a check here may see what another computer does not have. Nothing was deleted."
    [ "$CLEAN" != yes ] || { echo "NOT STARTED: the setting checks.clean_first asks for a clean copy. Take away what an earlier run left, or name its folder in build_folders, or run the check in a new copy (team.py copy)."; exit 5; }
  fi
fi
if [ "$MODE" = full ] && [ "$FOR" = merge ]; then   # work that was joined without a conflict can still leave a generated file behind the code: the short commands say so first
  SHORT="$("$BASH" "$HERE/checks.sh" join "$CONFIG" 2>&1)"; RC=$?
  [ "$RC" -ne 4 ] || printf '%s\n' "$SHORT" | sed -n 's/^NO TEST/JOIN &/p'
  if [ "$RC" -ne 4 ]; then printf '%s\n' "$SHORT" | sed 's/^/JOIN /'; [ "$RC" -eq 0 ] || { echo "JOIN FAILED: the full check was not started. Record this run as it ended (--command full, with the facts above)."; exit "$RC"; }; fi
fi
no_disk() { echo "NOT A RESULT: the disk was full ($1), and a command that fails on a full disk says nothing about the task. Make room, then run it again; team.py checked refuses to record it as a failure (record it as what it is: --result void)."; }
USE_TIMEOUT=""; KILL_AFTER=""
if command -v timeout >/dev/null 2>&1; then
  USE_TIMEOUT=1
  timeout -k 1 5 true >/dev/null 2>&1 && KILL_AFTER="-k 2"
fi

limited() {   # limited <seconds> <command and its words>: the caller starts it with set -m on, so it leads a process group of its own
  local most="$1"; shift
  if [ -n "$USE_TIMEOUT" ]; then exec timeout $KILL_AFTER "$most" "$@"; else exec perl -e 'alarm shift; exec @ARGV or exit 127' "$most" "$@"; fi
}
at_limit() { case "$1" in 124|137|142) [ "$2" -ge $(($3 - 1)) ] ;; *) return 1 ;; esac; }   # <exit code> <seconds> <limit>: 124 and 137 come from timeout, 142 is the alarm signal. SECONDS counts whole seconds, hence -1

if [ "$MODE" = run ]; then   # any heavy command, in its place; its own exit code is the answer
  LIMIT="${MAX:-$LIMIT}"; BEGAN=$SECONDS; exec 3<&0; [ ! -t 0 ] || exec 3</dev/null   # a run in the background never waits for a word from the keyboard
  set -m; ( limited "$LIMIT" "${HEAVY[@]}" ) <&3 3<&- & PID=$!; set +m
  exec 3<&-; echo "$PID" > "$TMP/run.pid"; wait "$PID" 2>/dev/null; RC=$?
  if at_limit "$RC" $((SECONDS - BEGAN)) "$LIMIT"; then
    kill -KILL -- "-$PID" 2>/dev/null; : > "$TMP/run.pid"
    gate_took "${HEAVY[*]}" "$LIMIT"
    echo "TIME LIMIT: it was ended after $LIMIT s, with everything it had started, and its place is free. NOT A RESULT of the work. When it needs longer, name its limit: checks.sh run --limit <seconds> -- ${HEAVY[*]}"
    facts_of 124 late; exit 124
  fi
  : > "$TMP/run.pid"
  if [ "$RC" -ne 0 ] && ! gate_room 2>/dev/null; then no_disk "the free space at its end was under the floor"; exit 5; fi
  [ "$RC" -ne 0 ] || gate_took "${HEAVY[*]}" $((SECONDS - BEGAN))   # only a run that came to its end says how long it takes
  echo "RUN ended with exit code $RC after waiting ${GATE_WAITED}s for a place: ${HEAVY[*]}"
  facts_of "$RC"; exit $RC
fi

one() {   # run check number $1; write its verdict and seconds
  local i="$1" start=$SECONDS status pid took verdict=ok
  set -m    # the check gets its own process group, so everything it started can be stopped
  ( limited "$LIMIT" "$BASH" -c "${COMMANDS[$i]}" ) </dev/null >"$TMP/$i.out" 2>&1 &
  pid=$!
  echo "$pid" > "$TMP/$i.pid"
  wait "$pid" 2>/dev/null; status=$?
  took=$((SECONDS - start))
  if [ "$status" -ne 0 ]; then
    verdict=FAILED
    ! at_limit "$status" "$took" "$LIMIT" || verdict="TIMED OUT"
  fi
  [ "$verdict" = "TIMED OUT" ] && kill -KILL -- "-$pid" 2>/dev/null
  : > "$TMP/$i.pid"   # finished: nothing left for cleanup to stop
  echo "$verdict" > "$TMP/$i.verdict"; echo "$took" > "$TMP/$i.took"
}

i=0
least_mb() { { gate_free_mb; df -Pk "$TMP" 2>/dev/null | awk 'NR == 2 { print int($4 / 1024) }'; } | grep '^[0-9]' | sort -n | head -1; }
# The free disk is looked at once a second while the checks run: it can be gone for a moment and be back when they have ended.
: > "$TMP/watch"; ( while [ -e "$TMP/watch" ] && kill -0 $$ 2>/dev/null; do FREE="$(least_mb)"; [ "${FREE:-64}" -ge 64 ] || : > "$TMP/low"; sleep 1; done ) >/dev/null 2>&1 3>&- &
PIDS=""; while [ "$i" -lt "$N" ]; do one "$i" 2>/dev/null & PIDS="$PIDS $!"; i=$((i+1)); done
wait $PIDS; rm -f "$TMP/watch"

RERUNS=""; i=0   # a check named in checks.flaky that timed out runs once more, alone; the record keeps both runs
while [ "$i" -lt "$N" ]; do
  case "|$FLAKY|" in *"|${NAMES[$i]}|"*)
    if [ "$(cat "$TMP/$i.verdict" 2>/dev/null)" = "TIMED OUT" ]; then
      ( one "$i" ) 2>/dev/null
      second="$(cat "$TMP/$i.verdict" 2>/dev/null || echo FAILED)"
      echo "RERUN ${NAMES[$i]}: timed out with the others, run again alone: $second"
      RERUNS="$RERUNS${RERUNS:+;}${NAMES[$i]}:TIMED OUT:$second"
    fi ;;
  esac
  i=$((i+1))
done

LOAD="$(load_now)"
HIGH=""; [ -n "$LOAD" ] && python3 -I -c 'import sys; sys.exit(0 if float(sys.argv[1]) > float(sys.argv[2]) else 1)' "$LOAD" "$GATE_PROCS" 2>/dev/null && HIGH=1
FULL=""; gate_room 2>/dev/null || FULL="the free space at its end was under the floor"
BAD=0; VOID=0; NODISK=""; RED=""; TIMEDOUT=""; i=0
while [ "$i" -lt "$N" ]; do
  verdict="$(cat "$TMP/$i.verdict" 2>/dev/null || echo FAILED)"
  # a time-out on an overloaded computer says nothing about the task
  if [ "$verdict" = "TIMED OUT" ] && [ -n "$HIGH" ]; then verdict="NOT A RESULT"; echo "$verdict" > "$TMP/$i.verdict"; VOID=1; fi
  # nor does a failure on a full disk
  if [ "$verdict" = FAILED ] || [ "$verdict" = "TIMED OUT" ]; then
    WHY="$FULL"; [ ! -e "$TMP/low" ] || WHY="the free space ran out while it ran"   # measured, and never read from its output: a test of a full disk prints the same words
    [ -z "$WHY" ] || { verdict="NOT A RESULT"; echo "$verdict" > "$TMP/$i.verdict"; NODISK="$WHY"; }
  fi
  echo "$verdict ${NAMES[$i]} $(cat "$TMP/$i.took" 2>/dev/null || echo 0)s"
  case "$verdict" in ok|"NOT A RESULT") ;; "TIMED OUT") BAD=1; TIMEDOUT="$TIMEDOUT${TIMEDOUT:+;}${NAMES[$i]}" ;; *) BAD=1; RED="$RED${RED:+;}${NAMES[$i]}" ;; esac
  i=$((i+1))
done
i=0
while [ "$i" -lt "$N" ]; do
  if [ "$(cat "$TMP/$i.verdict" 2>/dev/null)" != ok ]; then
    echo; echo "--- ${NAMES[$i]}: last 40 lines of output ---"
    tail -n 40 "$TMP/$i.out"
  fi
  i=$((i+1))
done
[ "$BAD" = 0 ] || [ -z "$LEFT" ] || { echo; echo "$LEFT. A check failed, and these files of an earlier run lay beside it: look first whether it fails without them (team.py copy makes a clean one)."; }
SLOWLIST=""; i=0   # a command that took more than checks.slow_fraction of the limit is near its time-out: named before it fails
while [ "$i" -lt "$N" ]; do
  took="$(cat "$TMP/$i.took" 2>/dev/null || echo 0)"
  if python3 -I -c 'import sys; sys.exit(0 if float(sys.argv[1]) > float(sys.argv[2]) * float(sys.argv[3]) else 1)' "$took" "$SLOW" "$LIMIT" 2>/dev/null; then
    echo "SLOW ${NAMES[$i]}: ${took}s of the limit of ${LIMIT}s (more than $SLOW of it)"; SLOWLIST="$SLOWLIST${SLOWLIST:+;}${NAMES[$i]}"
  fi
  i=$((i+1))
done
TIMED=no
if [ -n "$PROBE" ] && [ "$MODE" = full ]; then   # the project's own command prints "<test> <seconds>" lines: each test over the fraction is named
  TIMED=yes
  while read -r test seconds rest; do
    [ -n "${seconds:-}" ] || continue
    if python3 -I -c 'import sys; sys.exit(0 if float(sys.argv[1]) > float(sys.argv[2]) * float(sys.argv[3]) else 1)' "$seconds" "$SLOW" "$LIMIT" 2>/dev/null; then
      echo "SLOW test $test: ${seconds}s of the limit of ${LIMIT}s"; SLOWLIST="$SLOWLIST${SLOWLIST:+;}test $test"
    fi
  done <<PROBED
$("$BASH" -c "$PROBE" 2>/dev/null </dev/null)
PROBED
else [ "$MODE" = full ] && echo "TESTS NOT TIMED: the time of each single test is not read (no checks.timings_probe); only whole commands are compared with the limit"
fi
if [ "$MODE" = join ] && [ -z "$CHANGED" ] && [ -n "$TOP" ]; then   # what a command of the join made anew differs from the commit: the commit holds an old one
  BEHIND="$(changed)"; [ -z "$BEHIND" ] || { BAD=1; echo "BEHIND THE CODE: $(printf '%s\n' "$BEHIND" | head -8 | tr '\n' ' '): these files are generated, and the joined commit holds an old one"; }
fi
case "$MODE" in quick|join)   # the parts of the full check are joined as lists: what only the joining step would see costs no run
  PARTS="$(python3 -c 'import json, sys; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
from team_checks import dry_join
line, good = dry_join(json.load(open(sys.argv[2], encoding="utf-8")), ".")
print(line); sys.exit(0 if good else 1)' "$HERE" "$CONFIG" 2>&1)" || BAD=1
  [ -z "$PARTS" ] || printf '%s\n' "$PARTS" ;;
esac
# What was tested is the commit only when nothing here differed from it, at the start and at the end.
[ -n "$CHANGED" ] || [ -z "$TOP" ] || [ "$MODE" = join ] || CHANGED="$(copy_git diff --name-only HEAD)"
[ "$(copy_git rev-parse -q --verify HEAD)" = "$TESTED" ] || CHANGED="the commit itself: another one was checked out or made while the checks ran"
WHERE=""   # the place of this run and the tests it skipped (team_place.py), for a full check
if [ "$MODE" = full ] && [ -r "$HERE/team_place.py" ]; then
  cat "$TMP"/*.out > "$TMP/every" 2>/dev/null
  WHERE="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
from team_place import facts
print("|" + facts(*sys.argv[2:]))' "$HERE" "$TMP/every" "$CONFIG" 2>/dev/null)" || WHERE=""
fi
COUNT=""; [ -z "$CHANGED" ] || COUNT="$(printf '%s\n' "$CHANGED" | wc -l | tr -d ' ')"
FACTS="load=${LOAD:-0}|$(gate_facts)${TESTED:+|commit=$TESTED}${COUNT:+|changed=$COUNT}|timed=$TIMED${NODISK:+|void=disk}${FOR:+|for=$FOR}${RED:+|failed=$RED}${TIMEDOUT:+|late=$TIMEDOUT}${SLOWLIST:+|slow=$SLOWLIST}${RERUNS:+|reruns=$RERUNS}$WHERE"
echo "RUN load ${LOAD:-not read} on $GATE_PROCS processors of $GATE_HOST, waited ${GATE_WAITED}s. Give the facts of this run to its record: team.py checked <role> <task> --commit ${TESTED:-<id>} --result <pass|fail|void> --command \"...\" --minutes N --run \"$FACTS\""
if [ -n "$COUNT" ]; then
  echo "NO RESULT FOR A COMMIT: what ran is not commit $TESTED, because it differs here in $COUNT: $(printf '%s\n' "$CHANGED" | head -3 | tr '\n' ' ')$([ "$COUNT" -le 3 ] || echo ...). team.py checked takes neither a pass nor a fail from this run. Commit what belongs to it, name in .gitignore what a run makes itself, or make a clean copy (team.py copy <role> <task> --commit <id>), and run it there."
fi
if [ "$VOID" = 1 ]; then
  echo "NOT A RESULT: load $LOAD on $GATE_PROCS processors, run it again. A time-out on an overloaded computer is no failure of the task; team.py checked refuses to record it as one (record it as what it is: --result void)."
fi
[ -z "$NODISK" ] || no_disk "$NODISK"
[ "$BAD" = 1 ] || { [ "$VOID" = 0 ] && [ -z "$NODISK" ]; } || exit 5
exit $BAD
