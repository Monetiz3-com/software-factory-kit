#!/usr/bin/env bash
# Shared by every hook, which names its own folder in HOOKS. Sets STATE (the team state folder) and ROLE (this chat's role, empty outside the team).
# A hook does nothing in a chat that has no role: other people in the same repository are not disturbed.
cd "${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}" 2>/dev/null || exit 0
# The state folder is ../state beside the repository, or the folder named in TEAM_STATE_DIR.
STATE="${TEAM_STATE_DIR:-../state}"
# ../state must be this repository's own worktree. A neighbour's state folder is never read or written.
if [ -z "${TEAM_STATE_DIR:-}" ] && [ -d "$STATE" ] && [ "$(cd "$STATE" 2>/dev/null && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P)" != "$(cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P)" ]; then
  case "$0" in *session-start.sh) echo "Team state: the folder $(cd "$STATE" && pwd) belongs to another repository, so it is not used. Move this repository into a parent folder of its own, or name another state folder in TEAM_STATE_DIR. Then start again." ;; esac
  exit 0
fi
ROLE=""
[ ! -r "$STATE/.role" ] || ROLE="$(< "$STATE/.role")"   # the stored role wins: TEAM_ROLE names a role only where none is stored
if [ -n "$ROLE" ] && [ -n "${TEAM_ROLE:-}" ] && [ "$TEAM_ROLE" != "$ROLE" ]; then
  case "$0" in *session-start.sh) echo "Team state: this folder holds the role $ROLE, and TEAM_ROLE says $TEAM_ROLE. The stored role counts; team.py and sync.sh refuse the other one. A second role works in a folder of its own." ;; esac
  export TEAM_ROLE="$ROLE"   # the hooks call the tool as the role they act for
fi
ROLE="${ROLE:-${TEAM_ROLE:-}}"
. "$HOOKS/limits.sh"   # the time limits, written from the one table
clock() { date +%s; }
# limited <seconds> <command...>: run a command with a time limit, on Linux and macOS. When the time is over everything the command
# started ends with it, and the exit code is 124.
limited() {
  local secs="$1"; shift
  if command -v timeout >/dev/null 2>&1; then timeout "$secs" "$@"
  else perl -e '$t = shift; $p = fork; unless ($p) { setpgrp(0, 0); exec @ARGV or exit 127 }
    $end = sub { kill "TERM", -$p; select(undef, undef, undef, 0.5); kill "KILL", -$p; waitpid($p, 0); exit 124 };
    $SIG{ALRM} = $SIG{TERM} = $SIG{INT} = $SIG{HUP} = $end; alarm $t; waitpid($p, 0); exit($? & 127 ? 128 + ($? & 127) : $? >> 8)' "$secs" "$@"; fi
}
# paused: while this role does nothing (the owner has paused the team or put this role to rest, or the usage limit is almost
# reached), print the one line that says so and return 0. A hook then does nothing else.
paused() {
  [ -n "$(setting paused)" ] || [ -n "$(setting usage_probe)" ] || return 1
  local LINE; LINE="$(python3 "$STATE/team.py" due "$ROLE" 2>/dev/null | head -1)"
  case "$LINE" in "PAUSED by the owner"*|"RESTS "*) echo "$LINE"; return 0 ;; esac; return 1
}
# setting <name>: one value of the team's settings, with its default, asked from the one table of settings; empty when the tool cannot answer.
setting() { python3 "$STATE/team.py" setting --get "$1" 2>/dev/null; }
# shorter <most>: each line in at most so many signs, with every command in it whole. Where the tool cannot do it, the line stays as it is.
shorter() { python3 "$STATE/team_short.py" "$1" 2>/dev/null || cat; }
# ask_due <role>: what is due, in DUE, with the answer of the tool as its code: 0 nothing, 3 something. Any other code means that nobody can tell: that is held, and said.
ask_due() { DUE="$(python3 "$STATE/team.py" due "$1" 2>&1)"; local RC=$?
  case "$RC" in 0|3) return "$RC" ;; esac
  DUE="DUE nobody can tell what is due: team.py due $1 failed (exit code $RC): $(printf '%s\n' "$DUE" | tail -1 | shorter 200). Read that, repair it or tell the coordinator"; return 3; }
# news: a mark that changes when a record of another role arrives (every command of a role adds a line to its journal).
news() {
  local F N=0
  for F in "$STATE"/journal/*.jsonl; do
    if [ -f "$F" ] && [ "$F" != "$STATE/journal/$ROLE.jsonl" ]; then N=$((N + $(wc -c < "$F"))); fi
  done; echo "$N"
}
# pull_state: bring the state up to date, also while records of this role are not saved yet. Git takes the shared copy in
# only when it touches none of them and nothing here waits to be shared; else it changes nothing and one line says so.
pull_state() {
  local F   # files the tool rebuilds: restore those git tracks (the two board files are tracked only in a copy from before 3.1)
  for F in BOARD.md board.json DASHBOARD.html; do
    git -C "$STATE" ls-files --error-unmatch -- "$F" >/dev/null 2>&1 && git -C "$STATE" checkout -q -- "$F" 2>/dev/null
  done
  if ! limited "$LIMIT_FETCH" git -C "$STATE" fetch -q origin '+refs/heads/team-state:refs/remotes/origin/team-state' >/dev/null 2>&1; then
    echo "Team state: could not be updated (the shared copy cannot be reached). You are reading the last saved copy."; return 1
  fi
  git -C "$STATE" merge-base --is-ancestor origin/team-state HEAD 2>/dev/null && return 0   # nothing new came in
  git -C "$STATE" merge -q --ff-only origin/team-state >/dev/null 2>&1 && return 0
  echo "Team state: STALE, records of others came in that this copy does not show yet, because your own are not shared. Save first: $STATE/sync.sh $ROLE \"<task and step>\""
  return 1
}
