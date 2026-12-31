#!/usr/bin/env bash
# The one gate for work that must share this computer. Sourced by checks.sh, sync.sh and the install test, never run by itself.
#   gate_enter <class> [need in MB]   waits for a place. 0: the run may start. 5: too little free disk, nothing starts. 2: refused.
#   gate_leave                        gives the place and the line in the queue back; the caller's exit trap calls it.
#   gate_facts                        the facts of the run for its record: processors=..|waited=..|host=..|disk=..
#   gate_state                        who has a place or waits for one: <place|wait>|<class>|<role>|<what>|<seconds> on a line each
#   gate_room [MB]                    0 when so much disk is free above the floor; else it prints DISK ... and returns 5.
# Five classes, each with its own places and its own line of waiting runs:
#   heavy   a full check, a heavy command, the install test. GATE_PLACES at once (default 1); GATE_WORKERS workers for one
#           run (default two thirds of the processors, divided by the places)
#   light   a quick check. GATE_LIGHT at once (default: processors / 6, at least 1); its workers share what heavy leaves over
#   data    a run against a database (checks.sh run --kind database). GATE_DATA at once (default 1), beside the heavy ones
#   short   a heavy command that ended within GATE_SHORT_MOST seconds the last time it ran here. GATE_SHORT at once (default: as light)
#   save    one save at a time. The ticket stays in order until admission or the configured deadline.
#           On timeout gate_enter returns 3 with the caller’s records still local.
# The caller sets, before it enters: the three numbers above (0: the default), GATE_FIRST (the word of a run that goes to the head
# of the queue, else empty), GATE_WHAT (one word for what the run does: full, quick, run), GATE_DISK (a folder on the disk the run fills; default the folder it runs in) and GATE_FLOOR_GB (the
# free disk that is never used up, default 10; the smaller of it and a twentieth of the disk counts; 0 turns it off).
# One folder holds the queue for every project of this user on this computer; each run counts all places that are taken
# against the limits of its own project. The runs wait in the order they came. A run is known by its process id and the time
# it started, because process ids are used again: the place or line of a run that has ended is free. It exports KIT_WORKERS,
# and KIT_GATE_HELD=<class>:<run>: a run inside the run that holds a place takes no second one. In a test KIT_GATE_DIR stands
# in for the folder, KIT_GATE_FREE_MB for the free disk and KIT_GATE_PROCS for the number of processors.
set -u   # an unset variable stops the script that reads this; it never becomes an empty name
GATE_PLACE=""; GATE_TICKET=""; GATE_WAITED=0; GATE_DIR="${KIT_GATE_DIR:-/tmp/kit-gate-$UID}"
# One queue for the whole computer, so its place does not follow TMPDIR, which differs between programs; only where /tmp takes no file is it there.
[ -n "${KIT_GATE_DIR:-}" ] || { mkdir -p "$GATE_DIR" 2>/dev/null && [ -w "$GATE_DIR" ]; } || GATE_DIR="${TMPDIR:-/tmp}/kit-gate-$UID"
GATE_HOME="${BASH_SOURCE[0]%/*}"; [ "$GATE_HOME" != "${BASH_SOURCE[0]}" ] || GATE_HOME=.   # the state folder this gate stands in: its .role names the role of the run

GATE_PROCS="${KIT_GATE_PROCS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null)}"   # where getconf is missing python3 counts them: a guess of 1 would call every time-out on a busy computer "not a result"
case "$GATE_PROCS" in ''|*[!0-9]*) GATE_PROCS="$(python3 -c 'import os; print(os.cpu_count() or 1)' 2>/dev/null)" ;; esac; case "$GATE_PROCS" in ''|*[!0-9]*|0) GATE_PROCS=1 ;; esac
GATE_HOST="$(hostname 2>/dev/null || uname -n 2>/dev/null)"; GATE_HOST="$(printf '%s' "$GATE_HOST" | tr -c 'A-Za-z0-9.-' '-' | cut -c1-60)"; [ -n "$GATE_HOST" ] || GATE_HOST=unknown

gate_run() {   # <process id>: the run as <process id>.<the time it started>; the time is empty where the computer does not tell it.
  # A run that has ended and that its parent has not asked after yet still has a process id: it is named "ended", or its place would stay taken
  local line="" f=()
  if [ -r "/proc/$1/stat" ]; then
    read -r line < "/proc/$1/stat" 2>/dev/null || true
    read -r -a f <<< "${line##*) }"; case "${f[0]:-}" in Z|X) echo "$1.ended" ;; *) echo "$1.${f[19]:-}" ;; esac
  else read -r -a f <<< "$(LC_ALL=C ps -o stat= -o lstart= -p "$1" 2>/dev/null)"; line="${f[*]:1}"
    case "${f[0]:-}" in Z*) echo "$1.ended" ;; *) echo "$1.${line//[!0-9A-Za-z]/}" ;; esac; fi
}
GATE_SELF="$(gate_run $$)"
gate_alive() {   # <run>: 0 when that very run still lives; another program that got its process id later is not that run
  local pid="${1%%.*}" now
  case "$pid" in ''|*[!0-9]*) return 1 ;; esac
  kill -0 "$pid" 2>/dev/null || return 1
  now="$(gate_run "$pid")"; [ "$now" != "$pid.ended" ] || return 1
  [ "${1#*.}" = "$1" ] || [ -z "${1#*.}" ] || [ -z "${now#*.}" ] || [ "$now" = "$1" ]
}
gate_free_mb() {   # the free disk under GATE_DISK, in MB; empty where it cannot be read
  if [ -n "${KIT_GATE_FREE_MB:-}" ]; then echo "$KIT_GATE_FREE_MB"
  else df -Pk "${GATE_DISK:-.}" 2>/dev/null | awk 'NR == 2 { print int($4 / 1024) }'; fi
}
gate_floor_mb() {   # the smaller of GATE_FLOOR_GB and a twentieth of the disk, in MB
  local part; part="$(df -Pk "${GATE_DISK:-.}" 2>/dev/null | awk 'NR == 2 { print int($2 / 1024 / 20) }')"
  case "$part" in ''|*[!0-9]*) part=$((${GATE_FLOOR_GB:-10} * 1024)) ;; esac
  if [ "$part" -lt $((${GATE_FLOOR_GB:-10} * 1024)) ]; then echo "$part"; else echo $((${GATE_FLOOR_GB:-10} * 1024)); fi
}
gate_room() {
  local need="${1:-0}" free floor
  [ "${GATE_FLOOR_GB:-10}" -gt 0 ] || return 0
  free="$(gate_free_mb)"; case "$free" in ''|*[!0-9]*) return 0 ;; esac   # a disk that cannot be read holds nothing back
  floor="$(gate_floor_mb)"
  [ "$free" -lt $((floor + need)) ] || return 0
  echo "DISK $((free / 1024)) GB free, the floor is $((floor / 1024))$([ "$need" -eq 0 ] || echo " and this run needs $need MB"): nothing starts." >&2; return 5
}
gate_first() {   # <class>: the line at the head of its queue whose run is alive: the runs that go first (0), then in the order of arrival
  local f
  for f in "$GATE_DIR"/wait-"$1"-[01]-*; do
    [ -e "$f" ] || continue
    if gate_alive "${f##*-}"; then echo "$f"; return; fi
    rm -f "$f"   # its run has ended without taking a place
  done
}
gate_taken() {   # <class>: how many places living runs hold, of every project; the place of a run that has ended is freed
  local f n=0
  for f in "$GATE_DIR"/place-"$1"-*; do
    [ -L "$f" ] || continue
    if gate_alive "$(readlink "$f")"; then n=$((n+1)); else rm -f "$f"; fi
  done; echo "$n"
}
gate_role() {   # the role of the folder this run belongs to; empty when no role started it
  local role=""; [ ! -r "$GATE_HOME/.role" ] || read -r role < "$GATE_HOME/.role" || true
  printf '%s' "${role:-${TEAM_ROLE:-}}" | tr -cd 'A-Za-z0-9 ._-' | cut -c1-40
}
gate_note() {   # who runs, what, and since when: beside the place or the line of this run, under the same name
  local role; role="$(gate_role)"
  printf '%s|%s|%s\n' "${role:-no role}" "${GATE_WHAT:-run}" "$(date +%s)" 2>/dev/null > "$GATE_DIR/who-$GATE_SELF" || true
}
gate_state() {   # one line for each living run; the note of a run that has ended is taken away
  local f run kind class role what since now; now="$(date +%s)"
  for f in "$GATE_DIR"/who-*; do [ ! -e "$f" ] || gate_alive "${f##*/who-}" || rm -f "$f"; done
  for f in "$GATE_DIR"/place-heavy-* "$GATE_DIR"/place-data-* "$GATE_DIR"/place-light-* "$GATE_DIR"/place-short-* "$GATE_DIR"/wait-heavy-* "$GATE_DIR"/wait-data-* "$GATE_DIR"/wait-light-* "$GATE_DIR"/wait-short-*; do
    if [ -L "$f" ]; then kind=place; run="$(readlink "$f")"; elif [ -e "$f" ]; then kind=wait; run="${f##*-}"; else continue; fi
    gate_alive "$run" || { rm -f "$f"; continue; }
    class="${f##*/"$kind"-}"; class="${class%%-*}"; role="no role"; what=run; since="$now"
    [ ! -r "$GATE_DIR/who-$run" ] || IFS='|' read -r role what since < "$GATE_DIR/who-$run" || true
    case "$since" in ''|*[!0-9]*) since="$now" ;; esac
    echo "$kind|$class|$role|$what|$((now - since))"
  done
}
gate_numbers() {   # <class>: sets places, and KIT_WORKERS: the processors are shared by every run on this computer
  local heavy="${GATE_PLACES:-0}" light="${GATE_LIGHT:-0}" each="${GATE_WORKERS:-0}" data="${GATE_DATA:-0}" short="${GATE_SHORT:-0}"
  [ "$heavy" -gt 0 ] || heavy=1
  [ "$light" -gt 0 ] || { light=$((GATE_PROCS / 6)); [ "$light" -ge 1 ] || light=1; }
  [ "$each" -gt 0 ] || { each=$((GATE_PROCS * 2 / 3 / heavy)); [ "$each" -ge 1 ] || each=1; }
  case "$1" in
    heavy) places="$heavy"; KIT_WORKERS="$each" ;;
    data) [ "$data" -gt 0 ] || data=1; places="$data"; KIT_WORKERS="$each" ;;
    short) [ "$short" -gt 0 ] || short="$light"; places="$short"; KIT_WORKERS=1 ;;
    light) places="$light"; KIT_WORKERS=$(((GATE_PROCS - heavy * each) / light)); [ "$KIT_WORKERS" -ge 1 ] || KIT_WORKERS=1 ;;
    *) places=1; return ;;
  esac
  export KIT_WORKERS
}
gate_kind() {   # <seconds or empty> <class asked for>: the class by what the same command used the last time it ran here, whatever name it was given
  local took="$1" most="${GATE_SHORT_MOST:-120}"
  case "$took" in ''|*[!0-9]*) echo "$2"; return ;; esac
  case "$2" in
    heavy) if [ "$took" -le "$most" ]; then echo short; else echo heavy; fi ;;
    light) if [ "$took" -gt "$most" ]; then echo heavy; else echo light; fi ;;
    *) echo "$2" ;;
  esac
}
gate_took() {   # <the command> [seconds]: what it took the last time on this computer; with seconds it is written down
  local at; at="$GATE_DIR/took-$(printf '%s' "$1" | cksum | tr -c '0-9\n' '-')"
  if [ $# -gt 1 ]; then printf '%s\n' "$2" 2>/dev/null > "$at" || true; else head -n 1 "$at" 2>/dev/null; fi
}
gate_name() {   # <class>: what the lines for a person call it, and the setting that holds its number
  case "$1" in light) what="quick check(s) or light run(s)"; key=checks.light ;; data) what="database run(s)"; key=checks.database_parallel ;;
    short) what="short run(s)"; key=checks.short_parallel ;; *) what="full check(s) or heavy run(s)"; key=checks.parallel ;; esac
}
gate_enter() {
  local class="$1" need="${2:-0}" places=1 first=1 began=$SECONDS said=5 k what key held="${KIT_GATE_HELD:-}"
  mkdir -p "$GATE_DIR" 2>/dev/null
  if [ "$class" != save ]; then
    if [ -n "$held" ] && gate_alive "${held#*:}"; then   # this run is part of the run that holds a place
      case "$class:${held%%:*}" in heavy:light|data:light|heavy:short|data:short) k=1 ;; *) k="" ;; esac
      if [ -n "$k" ]; then
        echo "REFUSED A heavy run inside a light one could wait for ever. Start the outer command as a heavy one: ../state/checks.sh run -- <command>" >&2; return 2; fi
      gate_room "$need" || return 5
      echo "waited 0s for a place (it runs inside the ${held%%:*} run that holds one)"; return 0
    fi
    gate_room "$need" || return 5
  fi
  gate_numbers "$class"
  gate_name "$class"
  [ "$class" = save ] || [ -z "${GATE_FIRST:-}" ] || first=0
  if ! { [ -d "$GATE_DIR" ] && [ -w "$GATE_DIR" ] && command -v ln >/dev/null 2>&1 && command -v readlink >/dev/null 2>&1; }; then   # no queue can be kept here: say so and run, never wait for ever
    [ "$class" = save ] || echo "NO PLACE: the folder $GATE_DIR cannot be used for the queue, so this run did not wait for the others on this computer" >&2
    [ "$class" != save ] || return 3
    GATE_PLACE="none"
  else   # a line in the queue: first or not, arrival, run. The glob lists them in that order
    GATE_TICKET="$GATE_DIR/wait-$class-$first-$(python3 -I -c 'import time; print("%017d" % (time.time() * 1000000))' 2>/dev/null || date +%s)-$GATE_SELF"
    : > "$GATE_TICKET" 2>/dev/null || GATE_TICKET=""
    [ "$class" != save ] || [ -n "$GATE_TICKET" ] || return 3
    [ "$class" = save ] && [ -z "${GATE_ROW:-}" ] || gate_note
  fi
  while [ -z "$GATE_PLACE" ]; do
    if [ "$class" != save ] && [ "$SECONDS" -gt "$began" ] && command -v gate_again >/dev/null 2>&1; then gate_again $((SECONDS - began)); gate_numbers "$class"; fi   # the numbers as they are now, not as they were when this run came
    if { [ -z "$GATE_TICKET" ] || [ "$(gate_first "$class")" = "$GATE_TICKET" ]; } && [ "$(gate_taken "$class")" -lt "$places" ]; then
      k=1   # a link is made by one run only, and its target names the run; two runs that both think they are first cannot both get the last place
      while [ "$k" -le "$places" ] && ! ln -s "$GATE_SELF" "$GATE_DIR/place-$class-$k" 2>/dev/null; do k=$((k+1)); done
      [ "$k" -gt "$places" ] || { GATE_PLACE="$GATE_DIR/place-$class-$k"; break; }
    fi
    if [ "$class" = save ]; then
      [ $((SECONDS - began)) -lt "${GATE_ROW:-${LIMIT_ROW:-900}}" ] || { rm -f "$GATE_TICKET"; GATE_TICKET=""; return 3; }
      [ $((SECONDS - began)) -lt "$said" ] || { said=$((SECONDS - began + 30)); echo "waiting: $(gate_row) Waited $((SECONDS - began))s" >&2; }
    elif [ $(( (SECONDS - began) % 60 )) -eq 0 ]; then
      echo "waiting: $places $what on this computer already ($key = $places), or a run that came before this one waits;$(gate_state | awk -F'|' -v c="$class" '$1 == "place" && $2 == c { printf " %s has it (%s, for %s s);", $3, $4, $5 }') waited $((SECONDS - began))s" >&2; fi
    [ -n "$GATE_PLACE" ] || if [ "$class" = save ] && { [ -z "$GATE_TICKET" ] || [ "$(gate_first save)" = "$GATE_TICKET" ]; }; then sleep 0.2; else sleep 1; fi   # a save is short, so the next one of the row looks often; the looks of all the others would only slow down the one that has the place
  done
  case "$GATE_TICKET" in "$GATE_DIR"/wait-*-"$GATE_SELF") rm -f "$GATE_TICKET" ;; esac; GATE_TICKET=""
  GATE_WAITED=$((SECONDS - began))
  [ "$class" != save ] || { [ -z "${GATE_ROW:-}" ] || [ "$GATE_PLACE" = none ] || gate_note; return 0; }
  [ "$GATE_PLACE" = none ] || gate_note   # from here on it has the place
  export KIT_GATE_HELD="$class:$GATE_SELF"
  echo "waited ${GATE_WAITED}s for a place (at most $places $what at once on this computer${GATE_FIRST:+; this run is for the $GATE_FIRST and went to the head of the queue})"
}
gate_row() {   # who saves now and for how long, and how many wait: for the line that a waiting save prints
  local run role="" what="" since="" f n=0; run="$(readlink "$GATE_DIR/place-save-1" 2>/dev/null)" || run=""
  [ -z "$run" ] || [ ! -r "$GATE_DIR/who-$run" ] || IFS='|' read -r role what since < "$GATE_DIR/who-$run" || true
  for f in "$GATE_DIR"/wait-save-*; do [ ! -e "$f" ] || n=$((n+1)); done
  case "$since" in ''|*[!0-9]*) since="" ;; *) since=", for $(($(date +%s) - since))s" ;; esac
  echo "saves go one after the other here; ${role:-another one} saves now$since, and $n wait."
}
gate_folder() {   # <a name in the folder's own git folder>: one save of a folder at a time, before the place on the computer. A lock whose program has ended is free
  local at="$1" was; GATE_FOLDER=""
  while ! ln -s "$GATE_SELF" "$at" 2>/dev/null; do
    was="$(readlink "$at" 2>/dev/null)" || { [ ! -e "$at" ] && [ -w "${at%/*}" ] || return 0; sleep 0.2; continue; }   # no lock can be kept here: the save goes on, as it did before there was one
    [ "$was" != "$GATE_SELF" ] || break
    if gate_alive "$was"; then sleep 0.2; else rm -f "$at"; fi
  done
  GATE_FOLDER="$at"
}
gate_pass() { local at="${GATE_FOLDER:-}"; GATE_FOLDER=""; gate_leave; GATE_FOLDER="$at"; }   # the place on the computer goes to the next one, and the lock of this folder stays: what is left to do is in this folder alone
gate_leave() {
  [ -z "${GATE_FOLDER:-}" ] || [ "$(readlink "$GATE_FOLDER" 2>/dev/null)" != "$GATE_SELF" ] || rm -f "$GATE_FOLDER"; GATE_FOLDER=""
  case "$GATE_PLACE" in "${GATE_DIR:-/none}"/place-*) [ "$(readlink "$GATE_PLACE" 2>/dev/null)" = "$GATE_SELF" ] && rm -f "$GATE_PLACE" ;; esac   # only our own place: a link that names this run
  case "$GATE_TICKET" in "${GATE_DIR:-/none}"/wait-*-"$GATE_SELF") rm -f "$GATE_TICKET" ;; esac   # only our own line in the queue
  rm -f "${GATE_DIR:-/none}/who-$GATE_SELF"
  GATE_PLACE=""; GATE_TICKET=""
}
gate_facts() { local free; free="$(gate_free_mb)"; echo "processors=$GATE_PROCS|waited=$GATE_WAITED|host=$GATE_HOST${free:+|disk=$((free / 1024))}"; }
