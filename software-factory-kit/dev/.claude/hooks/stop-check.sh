#!/usr/bin/env bash
# Runs when a turn is about to end. It blocks the end when: records are not saved; a command was refused when a save made
# the records again (team.py unsaved); an agent other than the
# coordinator ends with a question to the owner in its chat (questions go to the coordinator as records), holds a
# task at its own step and wrote no hand-over for it, or has a record it did not read or another line that is due; or the
# coordinator still owes an action. The state is brought up to date first, so a record that came during the turn counts. It holds a turn once for one reason: when the same reason comes again and no
# record of another role arrived since, it prints the reason and lets the turn end. It never holds more often in a row
# than the setting hold_limit says (3 when it is not set); after the last hold it lets the turn end and writes one record that tells the
# coordinator so. Every end of a turn is recorded and shared (end_turn), whatever let it end, so the next save of any role knows that
# this chat sleeps and wakes it when it owes something. What the save of this hook wakes is given to this chat, in one more hold. It holds the coordinator only for what the coordinator can do itself now: what waits for another
# chat, for a person or for the owner is printed by team.py due and is no reason for a hold.
# While the owner has paused the team or put this role to rest it prints that one line and lets the turn end.
# With the setting wait_seconds, a turn that may end waits that long for something to become due (see the end).
set -u   # an unset variable stops the script; it never becomes an empty name
BEGAN="$(date +%s)"
INPUT=$(cat)
HOOKS="$(cd "$(dirname "$0")" && pwd)"; . "$HOOKS/lib.sh"
[ -n "$ROLE" ] && [ -d "$STATE" ] || exit 0
COUNT_FILE="$STATE/.stop-count"   # the number of holds in a row, and a mark of the last reason
TURNS="$(cat "$STATE/.turn-count" 2>/dev/null)"; case "$TURNS" in ''|*[!0-9]*) TURNS=0 ;; esac
echo "$((TURNS + 1))" > "$STATE/.turn-count"   # a turn came to its end: team.py cycle counts a repeated cycle only across turns
python3 "$STATE/team.py" turn-text "$ROLE" --ended 2>/dev/null   # what this turn was shown at its start counts as read only now
COUNT=0; LAST=""; SEEN=""; SAME=""; [ ! -f "$COUNT_FILE" ] || read -r COUNT LAST SEEN < "$COUNT_FILE" || true
case "$COUNT" in ''|*[!0-9]*) COUNT=0 ;; esac
block() { local MARK NEW; MARK="$(printf '%s' "$1" | cksum | tr -d ' ')"; NEW="$(news)"
  if [ "$MARK" = "$LAST" ] && [ "$NEW" = "$SEEN" ]; then SAME=1; echo "Not held again for the same reason: $1" >&2; return 0; fi
  echo "$((COUNT + 1)) $MARK $NEW" > "$COUNT_FILE"; printf '%s' "$1" | head -1 | shorter 300 > "$STATE/.stop-reason"; echo "$1" >&2; exit 2; }
end_turn() {   # end_turn [--nothing-due]: the one way a turn ends, whatever still waits. Its save says so to every role; a role that save wakes gets its line from this chat, in one more hold
  local OUT SAID
  SAID="$(python3 "$STATE/team.py" turn "$ROLE" --end --holds "$([ "$COUNT" -lt "$HOLDS" ] && echo 0 || echo "$COUNT")" --reason "$(cat "$STATE/.stop-reason" 2>/dev/null)" 2>/dev/null)"
  case "$SAID" in "This turn ended already."*) [ -n "$(unsaved)" ] || return 0 ;; esac
  OUT="$(KIT_TURN_ENDS="--ended ${1:-}" limited "$LIMIT_HOOK_SAVE" "$STATE/sync.sh" "$ROLE" "the turn ended" 2>/dev/null | grep '^WAKE ' | grep -v '^WAKE none')"   # shared when it can be; when not, the next save takes it and says whom it wakes
  [ -n "$OUT" ] || return 0
  if printf '%s\n' "$OUT" | grep -qx "WAKE $ROLE"; then
    python3 "$STATE/team.py" turn "$ROLE" --start; echo "$((COUNT + 1)) in $(news)" > "$COUNT_FILE"
    echo "While this turn ended, something came in for you: read team.py due $ROLE and act on each line, save, then end the turn." >&2
  fi
  OUT="$(printf '%s\n' "$OUT" | grep -vx "WAKE $ROLE")"
  [ -z "$OUT" ] || printf '%s\n' "The save of this hook wakes a role: send the one wake-up line, as after a save of your own, and end the turn. Nothing else is asked." "$OUT" >&2
  exit 2
}
not_saved() {   # records of this folder that are not committed; a line of git where it cannot tell, for a failure is never "nothing there"
  local OUT; OUT="$(git -C "$STATE" status --porcelain 2>&1)" || { echo "git cannot tell: $(printf '%s\n' "$OUT" | tail -1)"; return; }
  printf '%s\n' "$OUT" | grep . | grep -v -e 'BOARD.md' -e 'board.json' -e 'DASHBOARD.html' -e '.turn-count' | head -1
}
not_sent() {   # the same for what is committed and not pushed; a folder that knows no shared copy has nothing to send
  local OUT; git -C "$STATE" rev-parse -q --verify refs/remotes/origin/team-state >/dev/null 2>&1 || return 0
  OUT="$(git -C "$STATE" log --oneline refs/remotes/origin/team-state..HEAD 2>&1)" || { echo "git cannot tell: $(printf '%s\n' "$OUT" | tail -1)"; return; }
  printf '%s\n' "$OUT" | head -1
}
unsaved() { not_saved; not_sent; }
HOLDS="$(setting hold_limit)"; case "$HOLDS" in ''|*[!0-9]*) HOLDS=3 ;; esac   # the tool cannot answer: the default of the table
if paused; then end_turn >/dev/null 2>&1; exit 0; fi   # nothing is owed; the record that this chat sleeps lets the first save after the pause wake it
if [ "$COUNT" -ge "$HOLDS" ]; then   # held as often as the setting allows: the turn ends, and one record says so to the coordinator
  end_turn
  rm -f "$COUNT_FILE" "$STATE/.stop-reason"; exit 0
fi
LEFT="$(not_saved)"; case "$LEFT" in "git cannot tell"*) block "Nobody can say whether the records in $STATE are saved. $LEFT. Run git -C $STATE status, repair what it says or tell the coordinator, then end the turn." ;; esac
if [ -n "$LEFT" ]; then
  block "Team state has records that are not saved. Run $STATE/sync.sh $ROLE \"<task and step>\" before ending the turn."
fi
if [ -n "$(not_sent)" ]; then
  block "Team state is saved on this computer but not shared. Run $STATE/sync.sh $ROLE \"<task and step>\" again. If the shared copy cannot be reached, say so in one line and stop."
fi
LEFT="$(python3 "$STATE/team.py" unsaved "$ROLE" 2>/dev/null | grep '^NOT SAVED ')"
if [ -n "$LEFT" ]; then
  block "A command of yours was refused when your records were made again on the state of the others. Repeat it in a form that is allowed now, or drop it with the reason, then save and end the turn:
$(printf '%s\n' "$LEFT" | shorter 400 | head -5)"
fi
if [ "$ROLE" != "coordinator" ]; then
  ASKS=$(printf '%s' "$INPUT" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin); text = data.get("last_assistant_message") or ""
    if not text:
        for line in reversed(open(data["transcript_path"]).read().splitlines()[-200:]):
            entry = json.loads(line)
            if entry.get("type") == "assistant":
                text = " ".join(p.get("text", "") for p in entry["message"]["content"] if p.get("type") == "text")
                if text.strip():
                    break
    import re
    plain = re.sub(r"```.*?```|`[^`\n]*`|\"[^\"\n]*\"|https?://\S+", " ", text, flags=re.S)   # code, quoted words and links may hold a question mark
    end = plain.strip()[-400:]
    print("yes" if re.search(r"\?(?=[\s\"\x27*_)\]]|$)", end) else "no")
except Exception:
    print("no")' 2>/dev/null)
  if [ "$ASKS" = "yes" ]; then
    block "Your reply ends with a question in this chat. Agents do not ask the owner: send it to the coordinator as a record (team.py send $ROLE --to coordinator --type question|blocker --task NN --subject \"...\" --need \"...\"), save, send the wake-up line, and end with a statement of what you did."
  fi
  pull_state >/dev/null
  ask_due "$ROLE"
  # No hand-over by chat text: a card that this role holds at its own step ends with a record (team.py finish, or a
  # question or blocker that makes the role wait), never with a reply in the chat. team.py due knows both.
  HELD=$(printf '%s\n' "$DUE" | grep '^DUE task ')
  if [ -n "$HELD" ]; then
    block "You hold a task at your step and this turn wrote no hand-over for it. One of these ends the turn, then save:
- the step is not done: go on with it, and hand it over with team.py finish $ROLE --task NN ...
- you wait for something: python3 $STATE/team.py status $ROLE --task NN --doing waiting --blocked \"<what you wait for>\" --next \"<what you do then>\"  (nothing is due from you until it is answered; the coordinator reads it)
- you wait for a program of your own: python3 $STATE/team.py run-bg $ROLE --minutes <number> -- <command>
- you were told to rest: the coordinator records it (team.py pause coordinator --roles $ROLE --reason \"<why>\", or team.py card coordinator NN --blocked \"<why>\" for one task). Until then use the line for waiting
$(echo "$HELD" | shorter 300 | head -5)"
  fi
  # No sleep beside a record: who wakes this role again looks at what it has read, so what waits is read before the turn ends.
  REST=$(printf '%s\n' "$DUE" | grep '^DUE ' | grep -v '^DUE task ')
  if [ -n "$REST" ]; then
    block "Something waits for you that came in or is still open. Act on each line; a message that asks for nothing is only read and acknowledged (team.py ack $ROLE <id>, or all of before a day at once: team.py ack $ROLE --before <YYYY-MM-DD>). Then save and end the turn:
$(echo "$REST" | shorter 300 | head -10)"
  fi
else
  pull_state >/dev/null
  if ! ask_due coordinator; then
    block "The coordinator's turn is not finished. Act on each line, save, then end the turn:
$(echo "$DUE" | shorter 300 | head -20)"
  fi
fi
end_turn $([ -n "$SAME" ] || echo --nothing-due)
if [ -n "$SAME" ]; then echo "0 $LAST $SEEN" > "$COUNT_FILE"   # a reason that was let through stays marked: it does not hold the next turn either
else rm -f "$COUNT_FILE" "$STATE/.stop-reason"; fi
# The setting wait_seconds (off when it is not set): the turn may end, so wait here, without a model, and ask every 30
# seconds what is due. When something is, the next turn starts with those lines. At most two such starts while no
# record of another role arrived; after that only a new record starts a turn.
WAIT="$(setting wait_seconds)"; case "$WAIT" in ''|*[!0-9]*) WAIT=0 ;; esac
[ "$WAIT" -gt 0 ] || exit 0
[ -z "$SAME" ] || echo "2 $(news)" > "$STATE/.wait-count"   # what this turn was held for already starts no other one: only a new record does
STEP="${TEAM_WAIT_STEP:-30}"; case "$STEP" in ''|0|*[!0-9]*) STEP=30 ;; esac
WAIT_FILE="$STATE/.wait-count"; LOOK=$((STEP + LIMIT_FETCH + LIMIT_PROBE + LIMIT_LOCAL)); END=$(($(clock) + WAIT))   # one sleep and one look, at the longest
[ "$END" -le $((BEGAN + HOOK_STOP - LOOK)) ] || END=$((BEGAN + HOOK_STOP - LOOK))   # the clock is read, not the sleeps counted: a look at a slow server takes its time too
while :; do
  pull_state >/dev/null 2>&1
  if paused; then exit 0; fi
  if ! ask_due "$ROLE"; then
    STARTS=0; SEEN=""; [ ! -f "$WAIT_FILE" ] || read -r STARTS SEEN < "$WAIT_FILE" || true
    case "$STARTS" in ''|*[!0-9]*) STARTS=0 ;; esac
    NEW="$(news)"; [ "$NEW" = "$SEEN" ] || STARTS=0
    if [ "$STARTS" -lt 2 ]; then
      echo "$((STARTS + 1)) $NEW" > "$WAIT_FILE"; python3 "$STATE/team.py" turn "$ROLE" --start
      echo "Due now for $ROLE (found while waiting; nobody typed this). Act on each line, save, then end the turn:
$(echo "$DUE" | shorter 300 | head -20)" >&2
      exit 2
    fi
  fi
  [ "$(clock)" -lt "$END" ] || exit 0
  sleep "$STEP"
done
