#!/usr/bin/env bash
# Runs before every turn. It prints the agent's task, next action and open messages from the saved state.
set -u   # an unset variable stops the script; it never becomes an empty name
HOOKS="$(cd "$(dirname "$0")" && pwd)"; . "$HOOKS/lib.sh"
[ -n "$ROLE" ] && [ -d "$STATE" ] || exit 0
SAID=""; [ -t 0 ] || SAID="$(limited 2 cat 2>/dev/null)"   # what this turn begins with
[ -z "$SAID" ] || printf '%s' "$SAID" | python3 "$STATE/team.py" heard "$ROLE" 2>/dev/null   # a mark of what a person typed, on this computer only: an answer of the owner can then name its author
PULLED="$(pull_state)"
python3 "$STATE/team.py" turn "$ROLE" --start 2>/dev/null   # a turn begins: nobody wakes this chat while it lasts
if [ -f "$STATE/.stop-count" ]; then read -r N REST < "$STATE/.stop-count"; echo "0 $REST" > "$STATE/.stop-count"; fi   # the holds are counted within one turn
if paused; then exit 0; fi   # the owner's pause: one line, nothing else
[ -z "$PULLED" ] || echo "$PULLED"
# A wake line names the save it speaks of: a record that was announced and is not here is said, and never taken as nothing new.
printf '%s\n' "$SAID" | grep -oE 'new record from [a-z0-9-]+ [0-9a-f]{12}' | sort -u | while read -r _ _ _ WHO SAVE; do
  git -C "$STATE" merge-base --is-ancestor "$SAVE" HEAD 2>/dev/null || echo "MISSING the save $SAVE that $WHO announced is not in the state here. Look again (../state/sync.sh $ROLE \"look again\"); if it stays missing, $WHO saves again: do not act as if nothing came."
done
# The coordinator's text holds what its loop owes. The tool prints the whole text, or one line when this chat has it already.
export KIT_TURN_TEXT=1   # the tool marks what only grew older, and turn-text takes the marks out again
TEXT="$(python3 "$STATE/team.py" brief "$ROLE" 2>/dev/null | shorter 400
  [ "$ROLE" != "coordinator" ] || python3 "$STATE/team.py" cycle 2>/dev/null | grep -e "^GOAL" -e "^OWED" -e "^WATCH" -e "^WAITS" -e "^  " -e "^HOLDS" -e "^ROWS" -e "^DRY" -e "^OWNER" -e "^NOTE" -e "^IN HAND" -e "^PLAN " -e "^STALLED" -e "^STANDS STILL" -e "^FULL CHECK" | shorter 300 | head -25)"
[ -n "$TEXT" ] || exit 0
printf '%s\n' "$TEXT" | python3 "$STATE/team.py" turn-text "$ROLE" 2>/dev/null || printf '%s\n' "$TEXT" | tr -d '\016\017'
exit 0
