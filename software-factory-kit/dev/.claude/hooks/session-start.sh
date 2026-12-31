#!/usr/bin/env bash
# Runs when a session starts, resumes or is compacted. It fetches the team state and prints a short brief.
# Silent in a chat without a role. A new team chat runs it once by hand with its role: session-start.sh <role>
# One folder holds one role. To give this folder another role on purpose: session-start.sh <role> --replace
# Run by the product it reads the model of the chat from the hook's input and records it for the role; once a day it
# runs the preflight (team.py doctor) and prints the faults it finds.
set -u   # an unset variable stops the script; it never becomes an empty name
HOOKS="$(cd "$(dirname "$0")" && pwd)"; . "$HOOKS/lib.sh"
BY_HAND="${1:-}"; [ -n "${1:-}" ] && ROLE="$1"
[ -n "$ROLE" ] || exit 0
SEEN=""   # the model the product names; nothing is read when a person or an agent runs this with a role
if [ -z "$BY_HAND" ] && [ ! -t 0 ]; then SEEN="$(python3 -c '
import json, os, select
buf = b""
try:
    while select.select([0], [], [], 0.2 if buf else 1)[0]:
        chunk = os.read(0, 65536)
        if not chunk:
            break
        buf += chunk
    m = json.loads(buf.decode("utf-8", "replace") or "{}").get("model") or ""
    print((m.get("id") or m.get("display_name") or "") if isinstance(m, dict) else m)
except Exception:
    pass' 2>/dev/null | head -1 | tr -cd 'A-Za-z0-9._:\[\] -' | cut -c1-80)"; fi
if [ ! -d "$STATE" ]; then
  FETCHED=yes; limited "$LIMIT_FIRST" git fetch -q origin '+refs/heads/team-state:refs/remotes/origin/team-state' 2>/dev/null || FETCHED=no
  git worktree remove "$STATE" 2>/dev/null   # its folder is gone, so git forgets this one; the other copies whose folder is away just now keep their commits
  if git show-ref -q --verify refs/heads/team-state; then   # the local branch may hold records that were never shared: keep them
    git worktree add -q "$STATE" team-state 2>/dev/null || { echo "Team state: $STATE could not be created."; exit 0; }
  elif [ "$FETCHED" = no ]; then
    echo "Team state: the branch team-state could not be fetched. Check the network, then run this again."; exit 0
  else
    git worktree add -q -b team-state "$STATE" origin/team-state 2>/dev/null || { echo "Team state: $STATE could not be created."; exit 0; }
  fi
fi
if [ -z "${TEAM_ROLE:-}" ]; then
  STORED="$(cat "$STATE/.role" 2>/dev/null)"
  if [ -n "$STORED" ] && [ "$STORED" != "$ROLE" ] && [ "${2:-}" != "--replace" ]; then
    echo "REFUSED This folder already holds the role $STORED, so it was not changed to $ROLE."
    echo "A second role on this computer needs its own copy of the repository in its own parent folder,"
    echo "or start its chat with TEAM_ROLE=$ROLE and TEAM_STATE_DIR=<its own clone of the branch team-state>."
    echo "To give this folder the role $ROLE on purpose: .claude/hooks/session-start.sh $ROLE --replace"
    exit 1
  fi
  echo "$ROLE" > "$STATE/.role"
  SEAL="$(git -C "$STATE" rev-parse --absolute-git-dir 2>/dev/null)" && [ -n "$BY_HAND" ] && echo "$ROLE" > "$SEAL/kit-role"   # a role changed by hand later is seen by the tool
fi
PULLED="$(pull_state)"
if paused; then exit 0; fi   # the owner's pause: one line, nothing else
[ -z "$PULLED" ] || echo "$PULLED"
if [ -n "$SEEN" ] && python3 "$STATE/team.py" model "$ROLE" --seen "$SEEN" 2>/dev/null | grep -q '^Model of'; then   # new, or changed: one record
  ( cd "$STATE" && limited "$LIMIT_HOOK_SAVE" ./sync.sh "$ROLE" "model of this chat" 2>/dev/null > "$STATE/.start-save" ) || echo "Team state: the model of this chat ($SEEN) is recorded but not shared yet. Save: $STATE/sync.sh $ROLE \"model\""
fi
if [ -f "$STATE/.start-save" ]; then grep '^WAKE ' "$STATE/.start-save" | grep -v '^WAKE none' | sed 's/$/   (this start saved: send the one wake-up line)/'; rm -f "$STATE/.start-save"; fi
rm -f "$STATE/.brief-mark" "$STATE/.brief-shown"   # a new or shortened chat has nothing in its memory: its next turn shows the whole brief
python3 "$STATE/team.py" brief "$ROLE" 2>/dev/null | shorter 400
DAY_FILE="$(git -C "$STATE" rev-parse --git-dir 2>/dev/null)/kit-doctor-day"; DAY="$(date +%Y-%m-%d)"   # the preflight, once a day
case "$DAY_FILE" in /*) ;; *) DAY_FILE="$STATE/$DAY_FILE" ;; esac
TEAM_DAY="$( { . "$STATE/gate.sh"; } >/dev/null 2>&1; printf %s "${GATE_DIR:-}")/doctor-$DAY-$(git -C "$STATE" config --get remote.origin.url 2>/dev/null | cksum | tr -c '0-9\n' '-')"   # one look a day for the whole team on this computer: the chat that comes first makes it
if [ "$(cat "$DAY_FILE" 2>/dev/null)" != "$DAY" ] && [ -d "${TEAM_DAY%/*}" ] && ! mkdir "$TEAM_DAY" 2>/dev/null && [ -d "$TEAM_DAY" ]; then echo "$DAY" > "$DAY_FILE" 2>/dev/null; fi
if [ "$(cat "$DAY_FILE" 2>/dev/null)" != "$DAY" ]; then
  FOUND="$(limited "$LIMIT_DOCTOR" python3 "$STATE/team.py" doctor "$ROLE" --code "$PWD" 2>/dev/null)"; RC=$?
  printf '%s\n' "$FOUND" | grep '^FAULT' | shorter 300 | head -8
  case "$RC" in 0|3) echo "$DAY" > "$DAY_FILE" 2>/dev/null ;; *) rmdir "$TEAM_DAY" 2>/dev/null; echo "The daily look of the doctor did not come to its end, so the next start looks again: python3 $STATE/team.py doctor $ROLE" ;; esac
fi
HERE="$(cat "$(dirname "$0")/../kit-version" 2>/dev/null || echo unknown)"
if [ -f "$STATE/VERSION" ] && [ "$(cat "$STATE/VERSION")" != "$HERE" ]; then
  echo "KIT VERSIONS DIFFER: the state tool is $(cat "$STATE/VERSION"), the skills and hooks here are $HERE. Pull the development branch; if they still differ, send the coordinator a blocker. A chat whose product refuses every change under .claude cannot pull them: a person runs git pull in this folder ($PWD) in a terminal, and the chat is started again."
fi
exit 0
