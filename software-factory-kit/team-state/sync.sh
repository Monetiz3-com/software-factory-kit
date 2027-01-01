#!/usr/bin/env bash
# Check, save and share this agent's records. The board (BOARD.md, board.json) is built on this computer and never saved;
# the page DASHBOARD.html is built once after the records are shared, and shared after them when it changed.
# Usage: ./sync.sh <role> "<task and step>"     Example: ./sync.sh builder-1 "Task 03 step 3"
#        ./sync.sh <role> --remake               a record was changed by hand or cannot be read: take the shared copy and make
#                                                every record of yours that is not shared yet again, by its own command
# Many roles save at once: the save fetches, joins, checks the joined state and shares, until it is shared or its time (LIMIT_SAVE)
# is over. When a record of yours and one of another agent do not agree, your commands since the last save are run again
# on the state of the others (team.py replay): one that is refused there is named and stays in the log (team.py unsaved).
set -eu
cd "$(dirname "$0")"
# On macOS a parallel index refresh spends more CPU on the many small state records.
# Keep any explicit Git setting and limit this default to this save and its children.
if [[ ${OSTYPE:-} == darwin* ]] && ! git config --get core.preloadIndex >/dev/null; then
  export GIT_CONFIG_PARAMETERS="${GIT_CONFIG_PARAMETERS:+$GIT_CONFIG_PARAMETERS }'core.preloadIndex'='false'"
fi
. ./limits.sh && . ./gate.sh || { echo "sync.sh needs gate.sh and limits.sh beside it"; exit 1; }   # the queue of this computer: the roles on it save one after the other
REMOTE='+refs/heads/team-state:refs/remotes/origin/team-state'; SHARED=refs/remotes/origin/team-state

# unlocked <words of git>...: a step of git that writes in this folder. While another program of git is at work here (an editor, a second save) git refuses it: it is
# asked again for LIMIT_LOCK seconds. A program that was stopped leaves its mark for good, and then only a person can say that none is at work.
unlocked() {
  local OUT T=$SECONDS
  until OUT="$(LC_ALL=C git "$@" 2>&1)"; do
    case "$OUT" in *".lock': File exists"*) ;; *) [ -z "$OUT" ] || printf '%s\n' "$OUT" >&2; return 1 ;; esac
    [ $((SECONDS - T)) -lt "$LIMIT_LOCK" ] || stay "another program of git is at work in this folder, or one that was stopped left the file $(printf '%s\n' "$OUT" | sed -n "s/.*'\(.*\.lock\)': File exists.*/\1/p" | head -1)." "When no program of git runs here, remove that file. Then run this again."
    sleep 1
  done
}
commit_all() { unlocked add -A; git diff --cached --quiet || unlocked commit -q -m "$1" 2>/dev/null || git diff --cached --quiet || unlocked commit -q -m "$1"; }   # another save of this folder may have made the commit a moment ago
keep_set() { [ "$(git config --get "$1" || true)" = "$2" ] || git config "$1" "$2"; }   # written only when it differs: a closed place of work lets nobody write the settings of git
save_log() { if [ -f .unsaved ]; then wc -l < .unsaved | tr -d ' '; else echo 0; fi; }   # how many commands are not shared yet
stay() { echo "NOT SHARED: $1 Your records are saved on this computer only. ${2:-Run this again.}"; exit 1; }
cannot_reach() {   # the server is asked once more, only to say what is wrong
  if git ls-remote -q --exit-code origin team-state >/dev/null 2>&1; then stay "the shared copy could not be read just now."
  elif git ls-remote -q origin >/dev/null 2>&1; then stay "the server has no branch team-state yet." "The owner uploads the branch once: git push -u origin team-state"
  else stay "the shared copy cannot be reached." "Run this again when the network is back."; fi
}
# between: is this folder between two states? A save that was stopped while git joined it with the shared copy leaves git's own folder for that work: HEAD can stand on the
# shared copy then, and only the branch of this folder holds the records. A run again that was stopped leaves the file $HALF, which names the commit that holds them.
between() { [ -s "$HALF" ] || [ -d "$(git rev-parse --git-path rebase-merge)" ] || [ -d "$(git rev-parse --git-path rebase-apply)" ]; }
# replay <why>: keep everything this copy holds in one commit, take the shared copy, run the commands of the log again. Stopped at any place, the next save begins it anew.
replay() {
  local KEPT BRANCH F
  echo "$1"
  if [ -n "$REPLAYED" ]; then stay "the records were made again once in this save, and another agent changed the same record once more."; fi
  REPLAYED=1
  commit_all "$ROLE: $MSG"   # files that git did not track yet go into the kept commit too
  KEPT="$(git status --porcelain)" && [ -z "$KEPT" ] || stay "not every file of this folder could be kept (git status names them), so nothing was taken back."
  KEPT="refs/kit/kept/$(date -u +%Y%m%dT%H%M%SZ)-$$"; git update-ref "$KEPT" HEAD
  BRANCH="$(git symbolic-ref -q --short HEAD || echo team-state)"
  if [ -s "$HALF" ]; then KEPT="$(cat "$HALF")"   # begun by an earlier save: what that one kept is the whole
  elif between && ! git symbolic-ref -q HEAD >/dev/null && git rev-parse -q --verify "refs/heads/$BRANCH" >/dev/null; then KEPT="$KEPT-own"; git update-ref "$KEPT" "refs/heads/$BRANCH"; fi
  printf '%s\n' "$KEPT" > "$HALF.new" && mv "$HALF.new" "$HALF"   # from here on it is begun
  git rebase --quit >/dev/null 2>&1 || true
  for F in rebase-merge rebase-apply; do F="$(git rev-parse --git-path "$F")"; [ ! -d "$F" ] || mv "$F" "$F-left-$(date -u +%Y%m%dT%H%M%SZ)-$$"; done   # git cannot read it any more: it is put aside, nothing is removed
  F="$(git diff --name-only --diff-filter=d "$SHARED...$KEPT" -- '*.py' '*.sh' VERSION CHECKSUMS .gitignore .gitattributes)"   # an upgrade of the tool that is not shared yet stays
  unlocked checkout -q --no-track -B "$BRANCH" "$SHARED"   # git refuses this by itself when a file would be lost
  printf '%s\n' "$F" | while IFS= read -r F; do [ -z "$F" ] || unlocked checkout -q "$KEPT" -- "$F"; done
  echo "Your records of before are kept as $KEPT."
  python3 team.py replay "$ROLE" --kept "$KEPT"
  rm -f "$HALF"
  python3 team.py check "$ROLE" || stay "the records made again are refused (named above)."
}
# after_join: with the records of the others here, the tool makes the moves that are possible now and says whom to wake. Its
# records are a commit of their own: when the push loses, it is taken back and made again on the state of that moment.
after_join() {
  local OUT GOOD=1
  BEFORE="$(git rev-parse HEAD)"; SAID=""
  OUT="$(python3 team.py after-join "$ROLE" ${KIT_TURN_ENDS:-} 2>&1)" || { fault after-join "$OUT"; GOOD=""; }
  WOKEN="$WOKEN$(printf '%s\n' "$OUT" | grep '^WAKE ' || true)
"
  commit_all "$ROLE: $MSG (after the join)"
  SAID="$(printf '%s\n' "$OUT" | grep -v '^WAKE ' || true)"
  if [ -n "$GOOD" ] && { [ -z "$SAID" ] || python3 team.py check "$ROLE" --joined; }; then return 0; fi
  [ -z "$GOOD" ] || echo "FAULT the moves of the tool after the join are refused (named above): they are taken back."
  SAID=""; WOKEN=""; git reset -q --keep "$BEFORE" || true
}
# not_taken: the push failed. It comes back when another save was first; when the server itself refuses, the save ends at once with the
# server's own words, because no second try changes its answer.
not_taken() {
  local WAS; WAS="$(git rev-parse "$SHARED")"
  git fetch -q origin "$REMOTE" 2>/dev/null || cannot_reach
  [ "$(git rev-parse "$SHARED")" = "$WAS" ] || return 0
  case "$PUSHED" in
    *"cannot lock ref"*|*"failed to update ref"*|*"fetch first"*|*"non-fast-forward"*) return 0 ;;   # two pushes met on the server
    *rejected*|*denied*|*403*|*401*) FAILS=3 ;;
    *) FAILS=$((FAILS + 1)) ;;   # the line broke, or a fault nobody knows: twice more
  esac
  [ "$FAILS" -ge 3 ] || return 0
  stay "the server does not take this save. It says:
$(printf '%s\n' "$PUSHED" | grep -vE '^ *$|^To |^hint:' | sed 's/^/  /' | head -8)
" "No other agent was first, so a second try changes nothing: tell the owner the server's words. When the server allows it, run this again."
}
# on_server <commit>: the proof that ends a save. A push that ended well is the word of one program; the shared copy is read again, and it holds the commit or it does not.
on_server() {
  git fetch -q origin "$REMOTE" 2>/dev/null || {
    printf '%s\n' "$WOKEN" | grep . > "$OWED" || true   # whom this save wakes is said by the next one, which proves it
    echo "NOT PROVED: the server took this save, and gave no answer when it was asked whether it holds it. Run this again: it asks once more, and names whom to wake."; exit 1; }
  git merge-base --is-ancestor "$1" "$SHARED"
}
# reading <command of team.py>...: a step of the save that only reads. When it fails the save goes on, and the fault is shown.
reading() { local OUT; if OUT="$(python3 team.py "$@" 2>&1)"; then [ -z "$OUT" ] || printf '%s\n' "$OUT"; else fault "$1" "$OUT"; fi; }
fault() { printf 'FAULT %s failed in this save, and the save goes on without it: %s. Tell the coordinator: team.py doctor and this line show where.\n' "$1" "$(printf '%s\n' "$2" | tail -1)"; }
# page_back: the page as the records hold it. A page that is changed and not shared stops the next git pull of this folder, and it is built again anyway.
page_back() { git reset -q -- DASHBOARD.html; ! git ls-files --error-unmatch DASHBOARD.html >/dev/null 2>&1 || git checkout -q -- DASHBOARD.html; }
share_page() {   # a generated page never delays a record: it is built once, after them, and when its push loses the next save brings it
  if [ -n "$(gate_first save)" ]; then gate_pass; python3 team.py unsaved "$ROLE" --saved "$LINES" >/dev/null || true; return 0; fi   # another save waits for this place, and the last one of the row builds the page for all
  python3 team.py unsaved "$ROLE" --saved "$LINES" --board >/dev/null || return 0   # in one start: the log is cut, then the page is built
  git diff --quiet -- DASHBOARD.html 2>/dev/null && git ls-files --error-unmatch DASHBOARD.html >/dev/null 2>&1 && return 0
  [ -f DASHBOARD.html ] || return 0
  local AT; AT="$(git rev-parse HEAD)"
  if ! { git add DASHBOARD.html && git commit -q -m "Dashboard" -- DASHBOARD.html; }; then page_back; return 0; fi
  git push -q origin HEAD:team-state 2>/dev/null || { git reset -q --soft "$AT"; page_back; }
}

main() {
  local AGAIN="" DEADLINE BOTH LINES STORED MINE SAVED BEFORE ORIGIN GATE_ROW="" HELD="" WOKEN="" SAID="" LOST="" OWED HALF
  ROLE="${1:?Give your role first, for example builder-1}"
  MSG="${2:?Give a short message: which task, which step}"
  REPLAYED=""; FAILS=0
  STORED="$(cat .role 2>/dev/null || true)"   # the stored role wins: TEAM_ROLE cannot name another one
  if [ -n "$STORED" ] && [ -n "${TEAM_ROLE:-}" ] && [ "$TEAM_ROLE" != "$STORED" ]; then echo "REFUSED This folder holds the role $STORED, and TEAM_ROLE says $TEAM_ROLE. One folder is one role: TEAM_ROLE cannot change it."; exit 1; fi
  MINE="${STORED:-${TEAM_ROLE:-}}"
  if [ -n "$MINE" ] && [ "$MINE" != "$ROLE" ]; then echo "REFUSED This chat is $MINE. It cannot save as $ROLE"; exit 1; fi
  SAVED="$(git rev-parse --git-path team-saved)"   # the last commit this script made: without a server, the check compares with it
  trap gate_leave EXIT; trap 'exit 130' INT TERM HUP
  OWED="$(git rev-parse --git-path kit-wakes)"; HALF="$(git rev-parse --git-path kit-run-again)"
  gate_folder "$(git rev-parse --git-path kit-saving)"   # before the first look at the records: two saves of one folder go one after the other from here on
  keep_set merge.ours.driver true     # the page is built again, so a conflict in it is never kept
  unlocked rm -q --cached --ignore-unmatch BOARD.md board.json 2>/dev/null || true   # a copy from before 3.1 still tracks them
  keep_set merge.teamdocs.driver "python3 team_merge.py %O %A %B %P"   # two roles write one record file at once: the entries of both are kept
  if [ "$MSG" = --remake ]; then
    MSG="records made again"; git fetch -q origin "$REMOTE" 2>/dev/null || cannot_reach
    replay "The shared copy is taken, and your commands that are not shared yet run again on it."
  elif between; then
    replay "An earlier save of this folder was stopped half way: the shared copy is taken, and your commands that are not shared yet run again on it."; REPLAYED=""
  fi
  ! grep -qs '"state": "pending"' .unsaved || python3 team.py replay "$ROLE"   # a replay that was stopped half way goes on
  reading landed "$ROLE" --from-git   # the merge role: which tasks the main branch holds by now; a failure never stops a save
  python3 team.py check "$ROLE" || { echo "Nothing was saved. Fix what is named above and run again. A record that was changed by hand or cannot be read is made right with: ../state/sync.sh $ROLE --remake (the shared copy is taken, and every record of yours that is not shared yet is made again by its own command)"; exit 1; }
  LINES="$(save_log)"; commit_all "$ROLE: $MSG"
  git rev-parse -q --verify HEAD > "$SAVED" 2>/dev/null || true
  git remote get-url origin >/dev/null 2>&1 || { python3 team.py unsaved "$ROLE" --saved "$LINES"; stay "the shared copy cannot be reached: this folder has no server (git remote origin)." "Without one, the save on this computer is the whole save."; }
  # What is looked at up to here is this folder alone; from here on the saves of this computer go one after the other. Is the shared copy a folder of this computer, then every save
  # of it goes through this row, and none goes on without its place: the one that does makes others lose, and who loses joins and checks again while the row grows.
  GATE_ROW="$LIMIT_ROW"
  GATE_WHAT=save; gate_enter save || stay "it waited $LIMIT_ROW seconds, and $(gate_row)" "Run this again; it takes a new place in the row."
  DEADLINE=$((SECONDS + LIMIT_SAVE))
  while :; do
    rm -f .merge-clash
    [ -z "$AGAIN" ] || { LINES="$(save_log)"; commit_all "$ROLE: $MSG"; }; AGAIN=1   # a command that ran meanwhile comes along
    git fetch -q origin "$REMOTE" 2>/dev/null || cannot_reach
    if ! git merge-base --is-ancestor "$SHARED" HEAD; then   # records of others came in: the joined state is checked before it is shared
      if ! git rebase -q "$SHARED" >/dev/null 2>&1; then
        BOTH="$(git diff --name-only --diff-filter=U 2>/dev/null | tr '\n' ' ')"
        git rebase --abort >/dev/null 2>&1 || true
        if [ -n "$BOTH" ] || between; then
          if [ -z "$BOTH" ]; then replay "Git could neither join your records with the shared copy nor go back."
          elif [ -s .merge-clash ]; then replay "You and another agent wrote the same entry at the same time, and the two do not agree:
$(sed 's/^/  /' .merge-clash)"
          else replay "Another agent changed the same record at the same time: $BOTH"; fi
          continue
        fi
        [ "$SECONDS" -lt "$DEADLINE" ] || stay "the shared records could not be joined with yours."
        sleep 1; continue
      fi
      python3 team.py check "$ROLE" --joined || { replay "Joined with the records of the other agents, your records are not a legal state (named above)."; continue; }
      LINES="$(save_log)"; commit_all "$ROLE: $MSG (joined)"
    fi
    after_join
    HELD="$(git rev-parse HEAD)"
    if PUSHED="$(LC_ALL=C git push -q origin HEAD:team-state 2>&1)"; then
      if on_server "$HELD"; then break; fi
      [ "$SECONDS" -lt "$DEADLINE" ] || stay "the server took this save, and the shared copy does not hold it."
      echo "The server took this save, and the shared copy does not hold it; trying again."; sleep 1; continue   # the next round joins it with what is there
    fi
    if [ "$(save_log)" = "$LINES" ] && git reset -q --keep "$BEFORE"; then WOKEN=""; fi   # a command that ran meanwhile keeps its record: then the join decides
    not_taken
    [ "$SECONDS" -lt "$DEADLINE" ] || stay "other agents saved first for $LIMIT_SAVE seconds."
    [ -n "$LOST" ] || echo "Another agent saved first; trying again."; LOST=$((${LOST:-0} + 1))
    [ "$LOST" -gt 2 ] || sleep $((RANDOM % 4))   # another agent was first: wait a little, not the same time as the others. Who lost three times waits no more, so that new saves do not pass it for ever
  done
  git rev-parse -q --verify HEAD > "$SAVED" 2>/dev/null || true
  share_page
  gate_leave
  WOKEN="$( { printf '%s\n' "$WOKEN"; cat "$OWED" 2>/dev/null; } | grep . | sort -u || true)"; rm -f "$OWED"   # one line for each role to wake
  printf '%s\n' ${SAID:+"$SAID"} "SHARED ${HELD:0:12}: read back from the server. A wake line names it: new record from $ROLE ${HELD:0:12}" "State saved." "${WOKEN:-WAKE none}" 2>/dev/null || true   # in one piece: a reader that stops after the line it wants breaks nothing
  ! grep -qs '"publish"' config.json || python3 team.py publish "$ROLE" 2>&1 || true   # PUBLISHED <url> when the page changed and the owner named a command; a failure never stops a save
  exit 0
}
main "$@"
