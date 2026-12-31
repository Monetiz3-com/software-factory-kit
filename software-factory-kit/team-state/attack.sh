#!/usr/bin/env bash
# Attack test of the lifecycle and the scheduler. Each block repeats one way a reviewer found to skip a step, to move a
# card without its evidence, or to hide a hand change, and checks that it is refused or reported now.
# It works in a temporary folder and touches nothing else.
# Usage: ./attack.sh [folder of team.py]      It prints one line per case and ends with the number that failed.
set -u
unset TEAM_ROLE TEAM_STATE_DIR CLAUDE_PROJECT_DIR KIT_GATE_HELD   # the tests never use the role or the state folder of the chat that runs them
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; SRC="$(cd "${1:-$(dirname "$0")}" && pwd)"; FAIL=0; N=0
TMP="${ATTACK_TMP:-}"; [ -d "$TMP" ] && [ -n "${ATTACK_PART:-}" ] || TMP="$(made)" && [ -d "$TMP" ] || { echo "No temporary folder could be made. Nothing was run." >&2; exit 2; }
PATH="$(python3 "$(dirname "$SELF")/test_outside.py" "$TMP" $$):$PATH" && export PATH || exit 2   # no test reaches a real service
cd "$TMP" || exit 2   # a command whose own folder is missing runs here, never in the folder this was started from
export KIT_GATE_DIR="$TMP/.gate${ATTACK_PART:-}" KIT_GATE_FREE_MB=999999   # the queue of this run: it waits for no other program and no disk of this computer
[ -n "${KEEP:-}${ATTACK_PART:-}" ] || trap 'clean "$TMP"' EXIT; [ -n "${KEEP:-}" ] && echo "kept $TMP"
# where the hooks and skills are: beside the tool in the kit, in the project's own folder once it is installed (the state folder is a worktree of it)
RULES="$SRC/../dev/.claude"; [ -d "$RULES/hooks" ] || RULES="$(git -C "$SRC" worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p')/.claude"
[ -d "$RULES/hooks" ] || { echo "The hooks and skills of the kit are not beside $SRC and not in the project it belongs to. Nothing was run." >&2; exit 2; }
. "$(dirname "$SELF")/test_busy.sh" || exit 2   # ROOMY, until_true, fails
ROLES="coordinator product-manager builder-1 builder-2 reviewer-1 reviewer-2 merger release-docs"
ok()      { N=$((N+1)); local name="$1"; shift; if OUT=$("$@" 2>&1) && ! printf '%s' "$OUT" | grep -q "REFUSED\|Traceback"; then echo "ok    $name"; else fails "$name" ": $OUT"; fi; }
refused() { N=$((N+1)); local name="$1"; shift; OUT=$("$@" 2>&1); if printf '%s' "$OUT" | grep -q REFUSED && ! printf '%s' "$OUT" | grep -q Traceback; then echo "ok    $name (refused)"; else fails "$name" " was not refused: $OUT"; fi; }
has()     { local name="$1" want="$2"; shift 2; N=$((N+1)); OUT=$("$@" 2>&1); if printf '%s' "$OUT" | grep -q -- "$want"; then echo "ok    $name"; else fails "$name" ": wanted '$want' in: $OUT"; fi; }
lacks()   { local name="$1" want="$2"; shift 2; N=$((N+1)); OUT=$("$@" 2>&1); if printf '%s' "$OUT" | grep -q -- "$want"; then fails "$name" ": '$want' is in: $OUT"; else echo "ok    $name"; fi; }

# --- a throwaway team: a bare remote and one clone for each role, which holds its role; three cards in two lanes ---
C=""                                                # the team the helpers below work in
t()    { local r="$1"; shift; ( cd "$C/$r" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py "$@" 2>&1 ); }
tq()   { t "$@" >/dev/null 2>&1; }
s()    { ( cd "$C/$1" && ./sync.sh "$1" x 2>&1 ); }
sq()   { s "$1" >/dev/null 2>&1; }
raw()  { ( cd "$C/$1" && git add -A && git commit -qm raw && git push -q origin HEAD:team-state ) >/dev/null 2>&1; }   # shares a prepared state as it is: a save would also start what is ready
pull() { ( cd "$C/$1" && git pull -q --rebase origin team-state 2>/dev/null ); }
card() { pull coordinator; python3 -c "import json,sys;c=json.load(open(sys.argv[1]));print('CARD',c['task']+':',c['status'],'|',c['step'],'|',c['held_by'],'| owner_moves:',len(c.get('owner_moves',[])))" "$C/coordinator/tasks/$1.json"; }
edit() { ( cd "$C/$1" && python3 -c "
import json, sys
c = json.load(open(sys.argv[1])); c.update(json.loads(sys.argv[2])); json.dump(c, open(sys.argv[1], 'w'), indent=2)" "tasks/$2.json" "$3" ); }
undo() { ( cd "$C/$1" && git reset -q --hard origin/team-state && git clean -fdq && rm -f ./.unsaved ); }
mk() { # mk <folder> : the team as a setup makes it, with the scheduler on
  C="$TMP/$1"; mkdir -p "$C"; git init -q --bare "$C/remote.git"; git init -q -b team-state "$C/seed"
  cp "$SRC"/team*.py "$SRC"/import_*.py "$SRC"/sync.sh "$SRC"/gate.sh "$ROOMY" "$SRC"/checks.sh "$SRC"/.gitattributes "$SRC"/.gitignore "$C/seed/" 2>/dev/null
  ( cd "$C/seed" && git add -A && git -c user.email=t@t -c user.name=t commit -qm seed && git push -q "$C/remote.git" team-state ) 2>/dev/null
  local R; for R in $ROLES; do git clone -q -b team-state "$C/remote.git" "$C/$R" 2>/dev/null; git -C "$C/$R" config user.email t@t; git -C "$C/$R" config user.name "$R"; echo "$R" > "$C/$R/.role"; done
  tq coordinator setting coordinator --key host --value local; tq coordinator status coordinator --doing planning --next "the owner approves the plan"
  for R in builder-1 builder-2 reviewer-1 reviewer-2 merger release-docs product-manager; do tq coordinator role coordinator --name "$R" --model sonnet; done
  tq coordinator role coordinator --name builder-1 --model sonnet --lane 1; tq coordinator role coordinator --name builder-2 --model sonnet --lane 2
  local T NEED LANE; for T in 01:1: 02:2:01 03:1:02; do NEED="${T##*:}"; LANE="${T#*:}"; LANE="${LANE%%:*}"; T="${T%%:*}"
    tq coordinator card coordinator "$T" --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --lane "$LANE" --holds "src/t$T" --uses none
    [ -z "$NEED" ] || tq coordinator card coordinator "$T" --needs "$NEED"
    tq coordinator criterion coordinator "$T" --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so"
    done
  sq coordinator; for T in 01 02 03; do tq product-manager list-check product-manager "$T" --result pass --evidence "the checker agent read every point"; done; sq product-manager   # a list is checked by a role that did not write it
  for T in 01 02 03; do tq coordinator list-final coordinator "$T" --traits 'none: the tool is tested'; done
  sq coordinator; for T in 01 02 03; do tq reviewer-1 list-read reviewer-1 "$T"; done; sq reviewer-1   # each list is checked, final and read by its reviewer before the scheduler starts
  for R in builder-1 builder-2; do tq "$R" status "$R" --doing ready --next "wait for a task"; sq "$R"; done   # each builder's chat started: a role that never started is no free builder
  tq coordinator setting coordinator --key schedule --value auto; sq coordinator; }
old() { # old <task> : its card has lain with the coordinator since a long time
  ( cd "$C/coordinator" && git pull -q --rebase origin team-state && python3 -c "
import json, sys
c = json.load(open(sys.argv[1])); c['updated'] = '2026-01-01 00:00 UTC'; json.dump(c, open(sys.argv[1], 'w'), indent=2)" "tasks/$1.json" && git add -A && git commit -qm aged && git push -q origin team-state ) 2>/dev/null; }
lok() { # lok <task> [reviewer] : the list of a new card is checked with a pass, called final and read by its reviewer
  sq coordinator; tq product-manager list-check product-manager "$1" --result pass --evidence "the checker agent read every point"; sq product-manager   # the check is by a role that did not write the list:
  tq coordinator list-check coordinator "$1" --result pass --evidence "the checker agent read every point"; tq coordinator list-final coordinator "$1" --traits 'none: the tool is tested'; sq coordinator   # one of the two is the writer and is refused
  tq "${2:-reviewer-1}" list-read "${2:-reviewer-1}" "$1"; sq "${2:-reviewer-1}"; }
team() { # team <new> <from> : a copy of a team at the state it has now
  [ ! -e "$TMP/$1" ] || { echo "FAIL  the suite uses the name $1 for two teams"; exit 1; }
  cp -R "$TMP/$2/" "$TMP/$1"; C="$TMP/$1"; LATE=""; local R; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done; }
# the legitimate steps of a task
do_report() { tq "$2" status "$2" --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq "$2" card "$2" "$1" --step "3 Report"
  tq "$2" finish "$2" --task "$1" --result done --subject "the report is posted" --well built --ref commit="${3:-c0ffee1}" --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"; sq "$2"; }
do_pass()   { tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes yes --evidence e --commit "${2:-c0ffee1}"
  tq reviewer-1 finish reviewer-1 --task "$1" --result PASS --subject "every point passes" --well ran --ref commit="${2:-c0ffee1}" --body V; sq reviewer-1; }
do_land()   { tq merger landed merger "$1" --branch dev --commit "a0000$1" --head "${2:-c0ffee1}"; sq merger; }
do_docs()   { local F; for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do tq release-docs doc release-docs "$1" --file "$F" --state no-change --reason none; done; sq release-docs
  for F in docs/PRD.md docs/ARCHITECTURE.md; do tq product-manager doc product-manager "$1" --file "$F" --state no-change --reason none; done; sq product-manager; }
do_done()   { tq reviewer-1 finish reviewer-1 --task "$1" --result done --subject "the documents are checked" --well checked --ref doc=README.md --body D; sq reviewer-1; }
forge() { # forge <role> <task> [by] : set the card to Done by hand and write every move into the role's own journal
  ( cd "$C/$1" && python3 - "$1" "$2" "${3:-}" <<'EOF'
import datetime, json, sys
role, task, by = sys.argv[1:4]
now = datetime.datetime.now(datetime.timezone.utc)
c = json.load(open(f"tasks/{task}.json")); c["status"] = "Done"; c["step"] = "8 Select next work"; json.dump(c, open(f"tasks/{task}.json", "w"), indent=2)
S = ["Created", "2 Confirm pickup", "3 Report", "4 Settle", "5 Independently verify", "6 Close", "7 Refresh dashboard", "8 Select next work"]
with open(f"journal/{role}.jsonl", "a") as f:
    for n, (a, b) in enumerate(zip(S, S[1:])):
        line = {"time": now.strftime("%Y-%m-%d %H:%M UTC"), "at": now.strftime("%Y-%m-%d %H:%M:%S UTC"), "role": role, "event": "card", "task": task, "step": b, "held_by": "coordinator",
                "status": "Done" if b[0] == "8" else "In progress", "stage": b, "was": a, "move": "x", "n": 100 + n}
        if by:
            line["by"] = by
        f.write(json.dumps(line) + "\n")
EOF
  ); }

designed() { # designed <task> : the ways to fail of a deep card, written by builder-1 and read by reviewer-1
  printf 'the file is %s x the program ends there -> the old one stays whole\n' written renamed read > "$TMP/way$1"
  tq builder-1 design builder-1 "$1" --file "$TMP/way$1"; sq builder-1; tq reviewer-1 design-read reviewer-1 "$1" --result pass --text "each moment of the file is there"; sq reviewer-1; }

# code30: a team (g30) with real commits, a server of the code and the real checks.sh; g30r and g30t are copies of it, with the full check at each review and once for all passed work.
code30() {
mk g30; K30="$TMP/g30code"; git init -q --bare "$TMP/g30code.git"; git init -q -b dev "$K30"; g30() { git -C "$K30" -c user.email=t@t -c user.name=t "$@"; }
git -C "$K30" config user.email t@t; git -C "$K30" config user.name t; printf 'a\nb\nc\n' > "$K30/shared"; g30 add -A; g30 commit -qm base; g30 remote add origin "$TMP/g30code.git"; g30 push -q origin dev 2>/dev/null
for T in 04 05; do tq coordinator card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --lane 1 --holds "src/t$T" --uses none
  tq coordinator criterion coordinator $T --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so"; done
for T in 02 03; do tq coordinator card coordinator $T --needs none --replace-needs --lane 1; done; sq coordinator; lok 04; lok 05; COUNT30="$TMP/g30count"; : > "$COUNT30"
for X in work.open_max:9 schedule_build:9 schedule_review:9 depth.standard.faults:no depth.deep.faults:no checks.quick.unit:true "checks.full.all:echo run >> $COUNT30; ! grep -q BROKEN *"; do tq coordinator setting coordinator --key "${X%%:*}" --value "${X#*:}"; done; sq coordinator; sq coordinator
team g30r g30; team g30t g30; tq coordinator setting coordinator --key checks.full_at --value train; sq coordinator
facts30() { printf '%s\n' "$1" | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p' | sed 's/^load=[^|]*/load=0.10/'; }   # a failure at a high load is no result, and this computer runs other parts beside this one
run30() { ( cd "$1" && TMPDIR="$TMP" bash "$SRC/checks.sh" full "$C/coordinator/config.json" ${2:-} 2>&1 ); }   # the real script, in this folder
pass30() { # pass30 <task> [the reviewer's full run: yes] : build, report, verdict. The change is there already as the branch t<task>
  local V; V="$(g30 rev-parse "t$1")"; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"
  tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
  tq builder-1 finish builder-1 --task "$1" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1
  tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes yes --evidence e --commit "$V"
  if [ -n "${2:-}" ]; then g30 checkout -q "$V"; tq reviewer-1 checked reviewer-1 "$1" --commit "$V" --result pass --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30")")"; fi
  t reviewer-1 finish reviewer-1 --task "$1" --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V; sq reviewer-1; }
work30() { g30 checkout -q -B "t$1" origin/dev; printf '%s' "$3" > "$K30/$2"; g30 add -A; g30 commit -qm "Task $1"; g30 push -q -f origin "t$1" 2>/dev/null; }
cand30() { ( cd "$K30" && t merger candidate merger --root "$K30" "$@" ); }
dev30() { git -C "$TMP/g30code.git" rev-parse dev; }; sha30() { sed -n 's/^CANDIDATE //p' "$TMP/g30cand"; }
at30() { printf '%s\n' "$(cat "$C/coordinator/tasks/$1.json" 2>/dev/null)" | sed -n 's/^  "step": "\(.\).*/\1/p'; }
green30() { # green30 <tasks> <pass|fail> : the run on the candidate, as its lines say
  g30 checkout -q "$(sha30)"; t merger checked merger "$1" --commit "$(sha30)" --result "$2" --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30" "--for merge")")"; sq merger; }
}
# The cases stand in parts that need nothing of each other but the three teams below. The run makes those teams, then starts itself once for each
# part, as many at a time as this computer has processors, prints what each printed in the order of the file and adds the numbers up.
# PARTS="<numbers>" runs only those, for whoever works on one of them.
part() { [ "${ATTACK_PART:-}" = "$1" ]; }
whole() { WHOLE=1; }; WHOLE=""   # the last word of every part: a fault of the shell inside a part skips the rest of it and goes on after it, and then the numbers do not count
parts() {
  local P LAST MOST OUTS SAID AT=$SECONDS FROM="$TMP"; LAST="$(sed -n 's/^if part \([0-9]*\); then$/\1/p' "$SELF" | tail -1)"; MOST="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"; OUTS="$TMP/.parts"; mkdir "$OUTS"
  [ "$MOST" -ge 1 ] 2>/dev/null || MOST=2
  for P in ${PARTS:-$(printf '%s\n' 39 12 2 $(seq 1 "$LAST") | awk '!seen[$0]++')}; do   # the three longest first
    while [ "$(jobs -rp | wc -l)" -ge "$MOST" ]; do sleep 1; done
    [ $((SECONDS - AT)) -lt 900 ] || { AT=$SECONDS; BORN="$(date +%s)"; FROM="$TMP/from$P"; bases "$FROM"; }   # the tool asks after old records, so the teams of a part are never old
    ( D="$TMP/part$P"; mkdir "$D"; for T in base reported passed; do ln -s "$FROM/$T" "$D/$T"; done   # each part has a folder of its own, which goes with it
      KIT_TEST_BORN="$BORN" ATTACK_PART="$P" ATTACK_TMP="$D" bash "$SELF" "$SRC" > "$OUTS/$P" 2>&1; echo "part $P ended" >> "$OUTS/$P"; [ -n "${KEEP:-}" ] || clean "$D" ) &
  done; wait
  for P in ${PARTS:-$(seq 1 "$LAST")}; do
    SAID="$(sed -n 's/^\([0-9]* [0-9]* [0-9]*\) counted$/\1/p' "$OUTS/$P")"; grep -v -e "^[0-9]* [0-9]* [0-9]* counted$" -e "^part $P ended$" "$OUTS/$P"
    if [ -n "$SAID" ]; then set -- $SAID "$(grep -c -e "^ok    " -e "^FAIL  " -e "^BUSY  " "$OUTS/$P")" "$(grep -c "^FAIL  " "$OUTS/$P")"   # what was printed counts too: a case in a subshell adds to a number that is gone with it
      [ "$4" -le "$1" ] || N=$((N+$4-$1)); [ "$5" -le "$2" ] || FAIL=$((FAIL+$5-$2)); N=$((N+$1)); FAIL=$((FAIL+$2)); BUSY=$((BUSY+$3)); else echo "FAIL  part $P of the suite did not come to its end: cases of it were not run (what it said stands above)"; FAIL=$((FAIL+1)); fi
  done; }

# bases <folder>: the three teams that the parts start from
bases() { local TMP="$1"; mkdir -p "$TMP"
  mk base                                             # 01 is with builder-1 at Confirm pickup; 02 and 03 wait
  team reported base; do_report 01 builder-1          # 01 is with reviewer-1 at Verify
  team passed reported; do_pass 01; }                 # 01 is with the merger at Close
[ -n "${ATTACK_PART:-}" ] || { bases "$TMP"; parts; }

if part 1; then
ok "the suite: every part says that it came to its end" [ "$(grep -c '^if part [0-9]*; then$' "$SELF")" = "$(grep -c '^whole; fi$' "$SELF")" ]
has "the suite: the tests' repositories are not packed in the background" "^0 false" bash -c "echo \$(git config gc.auto) \$(git config maintenance.auto)"
echo "--- 1. a card edited by hand, with forged journal lines, is not saved and is reported"
team f01 base; pull release-docs; forge release-docs 03 scheduler
has "1: a role that holds no card forges a card to Done with journal lines of the scheduler: the save refuses it" "REFUSED tasks/03.json" s release-docs
lacks "1: ... nothing was saved" "State saved" s release-docs
has "1: ... doctor reports the card" "FAULT lifecycle broken: task 03" t release-docs doctor release-docs
lacks "1: ... and does not say that the lifecycle holds" "the lifecycle holds" t release-docs doctor release-docs
undo release-docs; pull builder-1; forge builder-1 01
has "1: the builder forges the card it holds to Done with its own journal lines: the save refuses it" "REFUSED tasks/01.json" s builder-1
has "1: ... doctor names the evidence that is missing" "FAULT lifecycle broken: task 01 is at '8 Select next work' without the evidence of a step before it" t builder-1 doctor builder-1
undo builder-1; team f01c reported; pull coordinator; edit coordinator 01 '{"status": "Done", "step": "8 Select next work"}'
( cd "$C/coordinator" && python3 -c "
import json
print(json.dumps({'time': '2026-01-01 00:00 UTC', 'role': 'coordinator', 'event': 'card', 'task': '01', 'step': '8 Select next work', 'held_by': 'coordinator', 'status': 'Done',
                  'stage': '8 Select next work', 'was': '5 Independently verify', 'move': \"owner's word\", 'owner_said': 'forged', 'n': 99}))" >> journal/coordinator.jsonl )
has "1: the coordinator sets a card to Done by hand and writes one journal line with an owner's word: the check refuses it" "REFUSED tasks/01.json" t coordinator check coordinator
has "1: ... doctor reports it" "FAULT lifecycle broken: task 01" t coordinator doctor coordinator
has "1: ... and the words are counted on the dashboard, because the count is read from the journal" '<div class="num">1</div><div class="lab">Moves made on the owner' bash -c "cd '$C/coordinator' && python3 team.py board >/dev/null 2>&1; cat DASHBOARD.html"

echo "--- 2. status and step are one place: no Done without a merge record through two copies of the state"
team f02 reported
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1; sq reviewer-1
refused "2: Closed at step 5 is refused by the command" t coordinator card coordinator 01 --status Closed --step "5 Independently verify"
lacks "2: ... and no documents duty is sent" "Documents assign written" t coordinator card coordinator 01 --status Closed --step "5 Independently verify"
tq reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V; sq reviewer-1
sq coordinator
has "2: after both saves the card is at Close with the merger, not Closed" "CARD 01: In review | 6 Close | merger" card 01
refused "2: Done without the merge record is refused" t coordinator card coordinator 01 --status Done
has "2: the join of two copies takes status and step from one side: a status from one and a step from the other is a clash" "CLASH" bash -c "cd '$C/coordinator' && python3 -c \"
import team_merge
base = {'task': '01', 'status': 'In review', 'step': '5 Independently verify', 'held_by': 'reviewer-1'}
team_merge.card(base, {**base, 'step': '6 Close', 'held_by': 'merger'}, {**base, 'status': 'Closed'})
print('CLASH' if team_merge.FIELD else 'JOINED')\""
# after the pull the joined card is checked again: a PASS of reviewer-1 joined with a card that names reviewer-2
team f02b reported
( cd "$C/reviewer-1" && git pull -q --rebase origin team-state && python3 team.py verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1 >/dev/null \
  && python3 team.py finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V >/dev/null )
tq coordinator card coordinator 01 --reviewer reviewer-2; sq coordinator
OUT2="$(s reviewer-1)"
has "2: a save whose records are legal alone and not legal once joined with the records of others says why" "REFUSED tasks/01.json" echo "$OUT2"
has "2: ... the verdict of the reviewer that was replaced is refused by the state of the others, and named" "REPLAYED 0, REFUSED 2" echo "$OUT2"
has "2: ... and it is not shared: the card stays with the reviewer the coordinator named" "reviewer-2" bash -c "cd '$C/coordinator' && git fetch -q origin +refs/heads/team-state:refs/remotes/origin/team-state && git show origin/team-state:tasks/01.json && ! git grep -q 'every point passes' origin/team-state -- messages"

echo "--- 3. the coordinator's own records are no report of the builder and no verdict of the reviewer"
team f03 base; tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator
team f03x f03; C="$TMP/f03"
refused "3: 'In review' on a card that is Created is refused" t coordinator card coordinator 02 --status "In review" --held-by builder-1
refused "3: the coordinator cannot make the pickup of a builder: with the builder as holder" t coordinator card coordinator 01 --step "3 Report"
refused "3: ... nor with itself as holder" t coordinator card coordinator 01 --step "3 Report" --held-by coordinator
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"; sq builder-1
tq coordinator send coordinator --to builder-1 --type handover --task 01 --result done --subject "report by the hub" --body x
refused "3: a hand-over of the coordinator is no report of the builder" t coordinator card coordinator 01 --step "4 Settle"
refused "3: --result on a message that is no hand-over is refused" t coordinator send coordinator --to reviewer-1 --type info --task 01 --result PASS --subject "pass by the hub"
tq coordinator card coordinator 01 --step "4 Settle"; tq coordinator card coordinator 01 --step "5 Independently verify"; tq coordinator card coordinator 01 --step "6 Close"
lacks "3: the coordinator alone does not get the card to Close" "| 6 Close |" card 01
team f03b reported; tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator
refused "3: a PASS sent by the builder as an info message is refused" t builder-1 send builder-1 --to coordinator --type info --task 01 --result PASS --subject "it passes I say"
refused "3: a PASS sent by the reviewer as an info message, with no point verified, is refused" t reviewer-1 send reviewer-1 --to coordinator --type info --task 01 --result PASS --subject "it passes I say"
refused "3: ... and the reviewer cannot move the card to Close without its verdict" t reviewer-1 card reviewer-1 01 --step "6 Close"
refused "3: ... nor can the coordinator" t coordinator card coordinator 01 --step "6 Close" --held-by merger

echo "--- 4. a move on the owner's word cannot be erased"
team f04 reported
has "4: the coordinator records a move on the owner's word" "Recorded as a move on the owner's word" t coordinator card coordinator 01 --step "6 Close" --held-by merger --owner-said "go on, I saw it myself"
sq coordinator; edit coordinator 01 '{"owner_moves": []}'
lacks "4: the list taken off the card by hand is not saved" "State saved" s coordinator
has "4: ... doctor reports the card" "FAULT lifecycle broken: task 01: the moves on the owner's word on the card differ" t coordinator doctor coordinator
has "4: ... and history still prints the move, from the journal" "MOVED ON THE OWNER'S WORD: from '5 Independently verify' to '6 Close'" t coordinator history 01

echo "--- 5. a card of an earlier version has a baseline after the upgrade: a hand change is found"
OLD="$TMP/older"; mkdir -p "$OLD"; cp "$SRC"/team*.py "$ROOMY" "$OLD/"; ( cd "$OLD" && git init -q -b team-state . && mkdir -p tasks journal && python3 -c "
import json
for task, status, step in (('01', 'In review', '6 Close'), ('02', 'In progress', '2 Confirm pickup'), ('05', 'In review', '5 Independently verify')):
    json.dump({'task': task, 'title': 'T' + task, 'status': status, 'step': step, 'held_by': 'coordinator', 'next': '', 'blocked': 'none', 'goal': 'g', 'needs': [],
               'holds': [], 'requirements': [], 'uses': [], 'reviewer': 'reviewer-1', 'updated': '2026-01-01 00:00 UTC'}, open(f'tasks/{task}.json', 'w'), indent=2)
    open('journal/coordinator.jsonl', 'a').write(json.dumps({'time': '2026-01-01 00:00 UTC', 'role': 'coordinator', 'event': 'card', 'task': task, 'step': step,
                                                              'held_by': 'builder-1', 'status': status}) + '\n')
" && git add -A && git -c user.email=t@t -c user.name=t commit -qm old )
ot() { ( cd "$OLD" && python3 team.py "$@" 2>&1 ); }
has "5: before the upgrade the cards are older history, and doctor says how to record where they are" "older history: 3 cards" ot doctor
ok "5: the upgrade writes one baseline line for each card" ot baseline coordinator
has "5: ... three of them" "Baseline written for 3 cards" bash -c "cd '$OLD' && git checkout -q -- . && python3 team.py baseline coordinator"
has "5: ... and the lifecycle holds" "the lifecycle holds" ot doctor
( cd "$OLD" && git add -A && git -c user.email=t@t -c user.name=t commit -qm baseline )
C="$TMP"; mkdir -p "$TMP/x"; ( cd "$OLD" && for T in 02:Done:"8 Select next work" 05:Closed:"7 Refresh dashboard" 01:"In review":"6 Close"; do S="${T#*:}"; python3 -c "
import json, sys
c = json.load(open(sys.argv[1])); c['status'], c['step'] = sys.argv[2], sys.argv[3]; json.dump(c, open(sys.argv[1], 'w'), indent=2)" "tasks/${T%%:*}.json" "${S%%:*}" "${S#*:}"; done )
has "5: a hand change of such a card is a fault in doctor" "FAULT lifecycle broken: task 02 is at '8 Select next work', and its last recorded move ended at '2 Confirm pickup'" ot doctor
has "5: ... for every changed card" "FAULT lifecycle broken: task 05 is at '7 Refresh dashboard'" ot doctor
has "5: ... and the save check refuses it" "REFUSED tasks/02.json" ot check coordinator
has "5: a baseline cannot place a card: a line that names another stage than the shared card is refused at the save" "a baseline records where a card already is" bash -c "cd '$OLD' && git checkout -q -- . && python3 -c \"
import json
print(json.dumps({'time': '2026-01-02 00:00 UTC', 'role': 'coordinator', 'event': 'card', 'task': '02', 'step': '8 Select next work', 'held_by': 'coordinator', 'status': 'Done',
                  'stage': '8 Select next work', 'baseline': True, 'n': 50}))\" >> journal/coordinator.jsonl && python3 team.py check coordinator"

echo "--- 6. the owner's word: only the coordinator, only with words"
team f06 base
refused "6: a builder cannot record the owner's word" t builder-1 card builder-1 01 --step "3 Report" --owner-said "go on"
refused "6: the coordinator cannot record a blank as the owner's word" t coordinator card coordinator 01 --step "4 Settle" --owner-said " "
refused "6: ... nor a tab" t coordinator card coordinator 01 --step "4 Settle" --owner-said "	"
refused "6: ... nor an empty text" t coordinator card coordinator 01 --step "4 Settle" --owner-said ""
has "6: the card did not move" "CARD 01: In progress | 2 Confirm pickup | builder-1 | owner_moves: 0" card 01

echo "--- 7. a hand change back to a stage passed in the same minute is found"
team f07 reported; pull coordinator
for BACK in '{"step": "3 Report", "status": "In progress"}' '{"step": "4 Settle", "status": "In progress"}' '{"status": "Specified"}' '{"status": "Closed"}'; do
  edit coordinator 01 "$BACK"
  has "7: the card set by hand to $BACK: doctor reports it" "FAULT lifecycle broken: task 01" t coordinator doctor coordinator
  has "7: ... and the save check refuses it" "REFUSED tasks/01.json" t coordinator check coordinator
  undo coordinator; done
edit coordinator 01 '{"step": "3 Report", "status": "In progress"}'
has "7: the fault names the stage the card is at and the stage its last move ended at" "task 01 is at '3 Report', and its last recorded move ended at '5 Independently verify'" t coordinator doctor coordinator
undo coordinator

echo "--- 8. a new card is always Created"
team f08 base
tq coordinator criterion coordinator 76 --id A1 --text "the result of seventy-six is printed for a known input" --check "run the command" --expect "the output says so"
refused "8: a new card cannot be written at Close" t coordinator card coordinator 76 --title "New at close" --status "In review" --step "6 Close" --held-by merger --goal "the seventy-six goal holds" --uses none --holds src/t76 --reviewer reviewer-2 --lane 2
ok "8: ... no card was written" test ! -e "$C/coordinator/tasks/76.json"
refused "8: a card that does not exist cannot be written with a step" t coordinator card coordinator 999 --step "3 Report"
ok "8: ... no card was written" test ! -e "$C/coordinator/tasks/999.json"
ok "8: a new card with no status is Created" t coordinator card coordinator 76 --title "New" --goal "the seventy-six goal holds" --uses none --holds src/t76 --reviewer reviewer-2 --lane 2
has "8: ... and says so" "CARD 76: Specified | 1 Assign | coordinator" bash -c "cd '$C/coordinator' && python3 -c \"import json;c=json.load(open('tasks/76.json'));print('CARD 76:',c['status'],'|',c['step'],'|',c['held_by'])\""

echo "--- 9. the evidence of a later step is refused before its stage"
team f09 base
refused "9: a point is not verified before the report" t reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence saw --commit c0ffee1
refused "9: the builder cannot give a PASS on its own card" t builder-1 finish builder-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1
refused "9: a document is not recorded before the task is Closed" t release-docs doc release-docs 01 --file README.md --state no-change --reason none
team f09b reported; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence saw --commit c0ffee1; sq reviewer-1
refused "9: a merge is not recorded before the PASS, also when every point passes" t merger landed merger 01 --branch dev --commit a000001 --head c0ffee1
refused "9: ... also not by the coordinator" t coordinator landed coordinator 01 --branch dev --commit a000001 --head c0ffee1

echo "--- 10. the stored role wins over TEAM_ROLE"
team f10 reported
has "10: a builder that names itself the reviewer in TEAM_ROLE is refused" "REFUSED This folder holds the role builder-2" bash -c "cd '$C/builder-2' && TEAM_ROLE=reviewer-1 python3 team.py verify reviewer-1 01 --id A1 --passes yes --evidence self --commit c0ffee1 2>&1"
has "10: ... also by the save" "REFUSED This folder holds the role builder-2" bash -c "cd '$C/builder-2' && TEAM_ROLE=reviewer-1 ./sync.sh reviewer-1 x 2>&1"
has "10: ... and no point passes" "\"passes\": false" cat "$C/builder-2/acceptance/01.json"
ok "10: TEAM_ROLE that names the stored role is accepted" bash -c "cd '$C/builder-2' && TEAM_ROLE=builder-2 python3 team.py status builder-2 --doing ready --next wait 2>&1"

echo "--- 11. two runs of the scheduler in two copies: the later start is taken back"
team f11 base
for T in 20 21; do tq coordinator card coordinator $T --title "T$T" --goal "goal number $T is reached today" --reviewer reviewer-1 --lane 2 --holds src/t$T --uses none --depth light   # light: the start needs no check of the list, so the two copies can race for it
  tq coordinator criterion coordinator $T --id A1 --text "the command prints result $T for a known input" --check "run the command" --expect "the output says so"; done; raw coordinator
pull builder-1
has "11: the coordinator's copy starts task 21 for builder-2" "SCHEDULED task 21 for builder-2" t coordinator setting coordinator --key schedule_order.2 --value "21,20"; sq coordinator
has "11: the copy of builder-1, which has not seen that, starts task 20 for builder-2" "SCHEDULED task 20 for builder-2" bash -c "cd '$C/builder-1' && python3 team.py status builder-1 --task 01 --step '2 Confirm pickup' --doing plan --next build >/dev/null && python3 team.py card builder-1 01 --step '3 Report' >/dev/null && python3 team.py finish builder-1 --task 01 --result done --subject 'the report is posted' --well built --ref commit=c0ffee1 --body R --attacked 'many callers at once' --not-attacked 'a stream that breaks' --faults 'planted=1 caught=1 chosen-by=reviewer-1'"
has "11: the save of builder-1 joins both and takes the later start back" "WITHDRAWN the start of task 2[01] for builder-2" s builder-1
has "11: ... and that save is shared" "State saved" bash -c "cd '$C/builder-1' && git status --porcelain | grep -q . && echo 'not saved' || { git fetch -q origin && [ \"\$(git rev-parse HEAD)\" = \"\$(git rev-parse origin/team-state)\" ] && echo 'State saved'; }"
has "11: ... builder-2 has one card in build" "^1$" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state && python3 -c \"
import json, glob
print(sum(1 for p in glob.glob('tasks/*.json') for c in [json.load(open(p))] if c.get('builder') == 'builder-2' and c['status'] == 'In progress'))\""
has "11: ... a record tells the coordinator" "Start of task 2[01] for builder-2 withdrawn: builder-2 has 1 in build" t coordinator inbox coordinator
has "11: ... and the lifecycle holds" "the lifecycle holds" t coordinator doctor coordinator
team f11b base   # the same, with the clock the other way round: the copy that joins second made its start FIRST
for T in 20 21; do tq coordinator card coordinator $T --title "T$T" --goal "goal number $T is reached today" --reviewer reviewer-1 --lane 2 --holds src/t$T --uses none --depth light   # light: the start needs no check of the list, so the two copies can race for it
  tq coordinator criterion coordinator $T --id A1 --text "the command prints result $T for a known input" --check "run the command" --expect "the output says so"; done; raw coordinator
pull builder-1; do_report_only() { ( cd "$C/builder-1" && python3 team.py status builder-1 --task 01 --step '2 Confirm pickup' --doing plan --next build && python3 team.py card builder-1 01 --step '3 Report' && python3 team.py finish builder-1 --task 01 --result done --subject 'the report is posted' --well built --ref commit=c0ffee1 --body R --attacked 'many callers at once' --not-attacked 'a stream that breaks' --faults 'planted=1 caught=1 chosen-by=reviewer-1' ) 2>&1; }
has "11: (clock reversed) the copy of builder-1 starts task 20 first and does not share it" "SCHEDULED task 20 for builder-2" do_report_only
sleep 2
has "11: ... the coordinator's copy starts task 21 later and shares it" "SCHEDULED task 21 for builder-2" t coordinator setting coordinator --key schedule_order.2 --value "21,20"; sq coordinator
has "11: ... the save of builder-1 takes back its own start, not the one already shared" "WITHDRAWN the start of task 20 for builder-2" s builder-1
has "11: ... and that save is shared" "State saved" bash -c "cd '$C/builder-1' && git status --porcelain | grep -q . && echo 'not saved' || { git fetch -q origin && [ \"\$(git rev-parse HEAD)\" = \"\$(git rev-parse origin/team-state)\" ] && echo 'State saved'; }"
has "11: ... a record tells the coordinator" "Start of task 2[01] for builder-2 withdrawn: builder-2 has 1 in build" t coordinator inbox coordinator
has "11: ... and the lifecycle holds" "the lifecycle holds" t coordinator doctor coordinator
C="$TMP/f11"
tq coordinator card coordinator 20 --status "In progress" --held-by builder-2; tq coordinator card coordinator 21 --status "In progress" --held-by builder-2
has "11: a builder over its limit is shown by plan --next" "OVER THE LIMIT builder-2: 2 cards in build" t coordinator plan --next
has "11: ... and by doctor" "FAULT builder-2 has 2 cards in build" t coordinator doctor coordinator

echo "--- 12. a reviewer cannot use the owner's word, so its verdict can always be saved"
team f12 reported
refused "12: the reviewer cannot record the owner's word" t reviewer-1 card reviewer-1 01 --step "6 Close" --owner-said x
do_pass 01
has "12: its verdict is saved" "CARD 01: In review | 6 Close | merger" card 01

echo "--- 13. a builder cannot skip the defects of a NOT PASS with a PASS message of its own"
team f13 reported
tq reviewer-1 verify reviewer-1 01 --id A1 --passes no --evidence "no output"  --commit c0ffee1
tq reviewer-1 finish reviewer-1 --task 01 --result "NOT PASS" --subject "two defects found" --well ran --ref commit=c0ffee1 --defect "acceptance: defect 1 of the list" --defect "acceptance: defect 2 of the list" --body "1 x 2 y"; sq reviewer-1
refused "13: the builder's PASS message is refused" t builder-1 send builder-1 --to coordinator --type info --task 01 --result PASS --subject "it passes I say"
has "13: the fix still has to answer every defect" "defects \[1, 2\] have no answer" t builder-1 finish builder-1 --task 01 --result done --subject "the fix is posted" --well fixed --ref commit=c0ffee2 --body F
ok "13: with its answers the fix goes to the reviewer as the named return" t builder-1 finish builder-1 --task 01 --result done --subject "the fix is posted" --well fixed --ref commit=c0ffee2 --body F --fixed "1=c0ffee2,2=declined: documented"
has "13: ... and history shows the fix, not a second first report" "5 Independently verify > 3 Report > 5 Independently verify" t builder-1 history 01

echo "--- 14. a task id is letters, digits, dot and dash: nothing is written outside tasks/"
team f14 base; pull coordinator
for ID in ../zz ../../../escaped "" a/b ../config .hidden "a b" "$(printf 'x%.0s' 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33)" "a_b"; do
  refused "14: card '$ID' is refused" t coordinator card coordinator "$ID" --title "outside the tasks folder"; done
refused "14: criterion ../../../esc2 is refused" t coordinator criterion coordinator ../../../esc2 --id A1 --text "x y z"
lacks "14: history ../config ends without a traceback" "Traceback" t coordinator history ../config
refused "14: ... and is refused" t coordinator history ../config
refused "14: verify, landed, doc and send with such an id are refused" bash -c "cd '$C/coordinator' && python3 team.py verify coordinator ../zz --id A1 --passes yes --evidence e --commit c0ffee1 2>&1; python3 team.py send coordinator --to builder-1 --type info --task ../zz --subject 'a b c' 2>&1 | grep -q REFUSED || echo MISSING"
ok "14: nothing was written outside tasks/" bash -c "! ls '$C'/escaped.json '$C'/esc2.json '$C'/coordinator/zz.json '$C'/coordinator/tasks/.json '$C'/coordinator/tasks/a '$C'/coordinator/tasks/.hidden.json 2>/dev/null | grep -q . && [ -z \"\$(cd '$C/coordinator' && git status --porcelain | grep -v 'status/\|journal/')\" ]"
ok "14: an id of letters, digits, dot and dash is taken" t coordinator card coordinator "R2.1-a" --title "a good id"

echo "--- 15. a commit is named by its hexadecimal id, and a merged head is compared as an id"
team f15 passed
refused "15: a merged commit that only starts like the verdict's commit is refused" t merger landed merger 01 --branch dev --commit c0ffee1ZZZ
refused "15: a commit name that is no id is refused" t merger landed merger 01 --branch dev --commit m01 --head c0ffee1
refused "15: another head than the verdict's commit is refused" t merger landed merger 01 --branch dev --commit a000001 --head 1234567
refused "15: an empty commit is refused for a result" t reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit ""
REPO="$TMP/repo15"; git init -q -b dev "$REPO"; ( cd "$REPO" && echo x > a && git add -A && git -c user.email=t@t -c user.name=t commit -qm one )
refused "15: with a code folder at hand, a head the folder does not hold is refused unless it is the verdict's commit exactly" t merger landed merger 01 --branch dev --commit a000001 --head c0ffee12 --root "$REPO"
has "15: without a code folder the record says that the head was compared by name only" "compared with the verdict's commit by name only" t merger landed merger 01 --branch dev --commit a000001 --head c0ffee1
has "15: ... the record keeps that" "\"checked\": \"names only\"" cat "$C/merger/landed/01--dev.json"

echo "--- 16. a status that does not fit the step is refused"
team f16 reported; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1; sq reviewer-1
tq coordinator card coordinator 30 --title "T30" --goal "goal number thirty is reached" --reviewer reviewer-1 --lane 3 --holds src/t30 --uses none
tq coordinator criterion coordinator 30 --id A1 --text "the command prints result thirty for a known input" --check "run the command" --expect "the output says so"
refused "16: Closed at step 5, with every point verified and no verdict" t coordinator card coordinator 01 --status Closed --step "5 Independently verify"
refused "16: Done at step 5" t coordinator card coordinator 01 --status Done --step "5 Independently verify"
refused "16: In review on a Created card" t coordinator card coordinator 30 --status "In review"
has "16: the cards did not move" "CARD 30: Specified | 1 Assign | coordinator" bash -c "cd '$C/coordinator' && python3 -c \"import json;c=json.load(open('tasks/30.json'));print('CARD 30:',c['status'],'|',c['step'],'|',c['held_by'])\""

echo "--- 17 and 20. the commit of the verdict is the commit of the report, with or without a pull request"
team f17 passed
has "17: a later report of another commit, with no pull request named, sends the card back to Verify" "Task 01 is back at '5 Independently verify' with reviewer-1" t builder-1 send builder-1 --to coordinator --type info --task 01 --subject "one more commit" --ref commit=abcdef1
sq builder-1
has "17: ... the card is with the reviewer" "CARD 01: In review | 5 Independently verify | reviewer-1" card 01
refused "17: ... and the merge of the old commit is refused" t merger landed merger 01 --branch dev --commit a000001 --head c0ffee1
team f20 reported
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit deadbee
has "20: a PASS on another commit than the builder reported is refused" "REFUSED PASS is for the commit the builder reported. builder-1 reported c0ffee1" t reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=deadbee --body V

echo "--- 18. a circle of needs is a fault, is shown with its reason, and no incomplete card is listed as ready"
team f18 base; pull coordinator
( cd "$C/coordinator" && for T in 11:12 12:11; do python3 -c "
import json, sys
json.dump({'task': sys.argv[1], 'title': 'T', 'status': 'Specified', 'step': '1 Assign', 'held_by': 'coordinator', 'next': '', 'blocked': 'none', 'goal': 'g', 'needs': [sys.argv[2]],
           'holds': [], 'requirements': [], 'uses': [], 'reviewer': 'reviewer-1', 'lane': '1', 'updated': '2026-01-01 00:00 UTC'}, open('tasks/' + sys.argv[1] + '.json', 'w'), indent=2)" "${T%%:*}" "${T#*:}"; done )
tq coordinator card coordinator 15 --title T15 --goal "goal fifteen is reached" --lane 1 --uses none
has "18: plan --next lists a card of the circle with the reason" "WAITS task 11 (circle): it is in a circle of needs" t coordinator plan --next
has "18: ... and the other one" "WAITS task 12 (circle)" t coordinator plan --next
has "18: doctor has a fault for the circle" "FAULT 2 cards never start because of a circle of needs (11, 12)" t coordinator doctor coordinator
refused "18: a card cannot be made to need itself" t coordinator card coordinator 15 --needs 15
has "18: plan --next says that card 15 is incomplete" "WAITS task 15 (incomplete)" t coordinator plan --next
lacks "18: ... and cycle does not list it as ready" "Ready: \[[^]]*'15'" t coordinator cycle

echo "--- 19. a card that is Created and incomplete is shown as such"
has "19: the dashboard names what is missing" "Created, incomplete: missing an acceptance list, a reviewer" bash -c "cd '$C/coordinator' && python3 team.py board >/dev/null 2>&1; cat DASHBOARD.html"

echo "--- 21. without a server the check compares with the last commit the tool made"
NR="$TMP/nr"; mkdir -p "$NR"; cp "$SRC"/team*.py "$SRC"/sync.sh "$SRC"/gate.sh "$ROOMY" "$SRC"/checks.sh "$SRC"/.gitattributes "$SRC"/.gitignore "$NR/" 2>/dev/null
( cd "$NR" && git init -q -b team-state . && git config user.email t@t && git config user.name t && python3 team.py status coordinator --doing plan --next assign >/dev/null \
  && python3 team.py card coordinator 01 --title One --goal "the first command works" --reviewer reviewer-1 --uses none >/dev/null && ./sync.sh coordinator first >/dev/null 2>&1
  python3 -c "
import json
c = json.load(open('tasks/01.json')); c['status'], c['step'] = 'Done', '8 Select next work'; json.dump(c, open('tasks/01.json', 'w'), indent=2)"
  git add -A && git commit -qm "by hand" )
has "21: a hand change that was committed by hand is still refused by the check" "REFUSED tasks/01.json" bash -c "cd '$NR' && python3 team.py check coordinator"

echo "--- 22. settings and names are checked"
team f22 base
refused "22: schedule = banana" t coordinator setting coordinator --key schedule --value banana
refused "22: schedule_build = -5" t coordinator setting coordinator --key schedule_build --value -5
refused "22: schedule_build = 0" t coordinator setting coordinator --key schedule_build --value 0
refused "22: schedule_review = x" t coordinator setting coordinator --key schedule_review --value x
refused "22: a card that needs itself" t coordinator card coordinator 02 --needs 02
refused "22: a holder that is no role of the team" t coordinator card coordinator 01 --held-by nobody-9
refused "22: a reviewer that is no role of the team" t coordinator card coordinator 02 --reviewer nobody-9
refused "22: a receiver that is no role of the team" t coordinator send coordinator --to nobody --type info --subject "hello to you"
refused "22: an assign for a task that has no card" t coordinator send coordinator --to builder-1 --type assign --task 999 --subject "Task 999 is yours"
refused "22: a pause with a blank as the owner's word" t coordinator pause coordinator --owner-said " "
refused "22: the history of a task that does not exist" t coordinator history 999
ok "22: the good values are taken" bash -c "cd '$C/coordinator' && python3 team.py setting coordinator --key schedule_build --value 2 && python3 team.py setting coordinator --key schedule --value coordinator && python3 team.py setting coordinator --key schedule --value auto"

echo "--- 23. while the team is paused the tool makes no routine move, and no record is lost"
team f23 reported
tq coordinator pause coordinator --owner-said "stop for today"; sq coordinator
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1
ok "23: the verdict of the reviewer is taken while paused" t reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V
has "23: ... and saved" "State saved" s reviewer-1
has "23: ... but the tool did not give the card to the merger: it waits with the coordinator" "CARD 01: In review | 6 Close | coordinator" card 01
has "23: plan --next says that starts and routine moves are held" "PAUSED by the owner: no card starts and the tool makes no routine move" t coordinator plan --next
has "23: resume names the cards that waited" "These cards waited with the coordinator while the team was paused.*task 01 at '6 Close'" t coordinator resume coordinator --owner-said "go on"
printf 'ID,Title,Goal\n01,Changed title,changed goal of the first task\n02,Second changed,the second goal changed too\n' > "$TMP/p1.csv"
has "23: import_plan --update does not change a card that has left Created" "SKIPPED task 01 .*: its card has left Created" bash -c "cd '$C/coordinator' && python3 import_plan.py coordinator '$TMP/p1.csv' --update"
has "23: ... its title is as before" "\"title\": \"Task 01\"" cat "$C/coordinator/tasks/01.json"
has "23: ... a card that is Created is updated, and its journal line names its holder and stage" "\"held_by\": \"coordinator\".*\"stage\": \"Created\"" bash -c "cd '$C/coordinator' && grep '\"task\": \"02\"' journal/coordinator.jsonl | tail -1"

echo "--- what else the review asked for: a start the scheduler cannot make, a dry run, a folder that cannot be written"
team o1 base; do_report 01 builder-1; do_pass 01; do_land 01; do_docs 01
tq coordinator card coordinator 02 --reviewer builder-2; sq coordinator; tq builder-2 list-read builder-2 02; sq builder-2   # the new reviewer has read the list: only the rule of the plan holds the start
has "O: a start that a rule of the plan refuses is named, with the rule" "NOT SCHEDULED task 02: The reviewer of a task is never its builder" t reviewer-1 finish reviewer-1 --task 01 --result done --subject "the documents are checked" --well checked --ref doc=README.md --body D
sq reviewer-1
has "O: ... the chain is Done all the same" "CARD 01: Done | 8 Select next work" card 01
has "O: ... and the coordinator's cycle owes the run of the scheduler" "OWED schedule" t coordinator cycle
team o2 reported; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1
has "O: a dry run of a hand-over with the scheduler on says what it would write" "DRY RUN: nothing was written. It would write: .*tasks/01.json (changed)" t reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V --dry-run
has "O: ... and names the hop the scheduler would make" "Task 01 went to merger with its assign" t reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V --dry-run
has "O: ... and wrote nothing: the card is still with the reviewer" "| 5 Independently verify | reviewer-1" bash -c "cd '$C/reviewer-1' && python3 -c \"import json;c=json.load(open('tasks/01.json'));print('|',c['step'],'|',c['held_by'])\""
RO="$TMP/ro"; mkdir -p "$RO"; cp "$SRC"/team*.py "$ROOMY" "$RO/"; ( cd "$RO" && git init -q . && python3 team.py status coordinator --doing plan --next assign >/dev/null && rm -rf ./tasks && echo "not a folder" > tasks && rm -rf reflections && echo x > reflections )
rt() { ( cd "$RO" && python3 team.py "$@" 2>&1 ); }
has "O: a folder that cannot be written gives one clear line" "REFUSED tasks/07.json cannot be written" rt card coordinator 07 --title Seven
lacks "O: ... and no traceback" "Traceback" rt card coordinator 07 --title Seven
lacks "O: ... the same for a line file" "Traceback" bash -c "cd '$RO' && rm -rf ./journal && echo x > journal && python3 team.py status coordinator --doing plan --next assign 2>&1"

echo "--- a record names the role that writes it: no role writes a record that claims another author"
team fa reported; pull builder-2
( cd "$C/builder-2" && python3 -c "
import json
print(json.dumps({'time': '2026-01-01 00:00 UTC', 'role': 'reviewer-1', 'event': 'status', 'task': '01', 'step': '5 Independently verify'}))" >> journal/builder-2.jsonl )
has "A: a journal line that names another role than its file is refused at the save" "REFUSED journal/builder-2.jsonl: a line of this journal names the role reviewer-1" s builder-2
undo builder-2
( cd "$C/builder-2" && python3 -c "
import json
m = {'id': '20260101T000000Z-reviewer-1-aaaa', 'time': '2026-01-01 00:00 UTC', 'from': 'reviewer-1', 'to': 'coordinator', 'type': 'handover', 'task': '01', 'step': '', 'result': 'PASS',
     'subject': 'every point passes', 'body': 'V', 'refs': {'commit': 'c0ffee1'}, 'reply_to': '', 'need': '', 'tried': '', 'needs_reply': False, 'seq': 9}
json.dump(m, open('messages/' + m['id'] + '.json', 'w'), indent=2)
m['from'] = 'builder-2'; json.dump(m, open('messages/20260101T000001Z-reviewer-1-bbbb.json', 'w'), indent=2)" )
has "A: a verdict written by hand in the name of the reviewer is refused at the save" "REFUSED messages/20260101T000000Z-reviewer-1-aaaa.json: written as reviewer-1, saved as builder-2" s builder-2
has "A: ... and so is a record whose file name claims another author than the record" "REFUSED messages/20260101T000001Z-reviewer-1-bbbb.json: the name of the file and the record in it do not agree" s builder-2
undo builder-2; pull merger
( cd "$C/merger" && mkdir -p landed && python3 -c "
import json
json.dump({'task': '01', 'branch': 'dev', 'pr': None, 'commit': 'a000001', 'owner_said': '', 'by': 'coordinator', 'time': '2026-01-01 00:00 UTC'}, open('landed/01--dev.json', 'w'), indent=2)" )
has "A: a merge record that names another author than the role that saves it is refused" "REFUSED landed/01--dev.json: the merge record names coordinator as its author and is saved by merger" s merger
undo merger; pull coordinator
( cd "$C/coordinator" && printf '%s\n' '{"id": "D-hand", "time": "2026-01-01 00:00 UTC", "by": "owner", "role": "builder-2", "decision": "the builder decides", "reason": "written by hand"}' >> decisions.jsonl )
has "C16: a decision line that names another role as its writer is refused at the coordinator's save: each line names the role that wrote it" "REFUSED decisions.jsonl: a new line names another role than coordinator as its writer" s coordinator
undo coordinator

echo "--- what held before still holds"
team held base
refused "held: the coordinator cannot skip a step" t coordinator card coordinator 01 --step "4 Settle"
refused "held: Done from Created" t coordinator card coordinator 02 --status Done
refused "held: a role that does not hold the card cannot change it" t builder-2 card builder-2 01 --next x
refused "held: a reviewer that is not the card's reviewer cannot verify" t reviewer-2 verify reviewer-2 01 --id A1 --passes yes --evidence e --commit c0ffee1
do_report 01 builder-1; do_pass 01; do_land 01; do_docs 01; do_done 01
has "held: the whole chain from the pickup to Done works with no turn of the coordinator" "CARD 01: Done | 8 Select next work" card 01
has "held: ... and the next card of the chain was started by the tool" "CARD 02: In progress | 2 Confirm pickup | builder-2" card 02
has "held: ... the history prints every stage in order" "STEPS: Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify > 6 Close > 7 Refresh dashboard > 8 Select next work. Now: 8 Select next work" t coordinator history 01
has "held: ... and the lifecycle holds for every card" "ok    the lifecycle holds" t coordinator doctor coordinator
lacks "held: ... with no fault of the lifecycle" "lifecycle broken" t coordinator doctor coordinator

ok "held: every file of the tool is one the coordinator may save, so the save after an upgrade is not refused" bash -c "cd '$SRC' && PYTHONDONTWRITEBYTECODE=1 python3 -c \"
import os, team_core
bad = [f for f in os.listdir('.') if os.path.isfile(f) and (f.endswith(('.py', '.sh')) or f in ('README.md', '.gitattributes', '.gitignore')) and f not in team_core.HUB_FILES]
print(bad); raise SystemExit(1 if bad else 0)\""

echo "--- arch. the rules of the architecture that the code itself shows: one check, and each rule fails when it is broken"
has "arch: the sources keep every rule: no circle of imports, one writer for each kind of record, one table of settings, no kind read from a name" "rules, 0 broken" python3 "$SRC/check_arch.py" "$SRC"
mut() { # mut <name> <file> <text to append> <the rule that must break>
  local D="$TMP/mut-$1"; mkdir -p "$D"; cp "$SRC"/team*.py "$ROOMY" "$SRC"/import_*.py "$SRC"/check_arch.py "$D/"; printf '%b' "$3" >> "$D/$2"
  has "arch: $1 is found" "BROKEN $4" python3 "$D/check_arch.py" "$D"; }
mut "the table of moves importing the scheduler inside a function" team_life.py '\n\ndef _late():\n    from team_sched import run\n    return run\n' "no module imports another in a circle"
has "arch: ... and it is named as an import above the table" "BROKEN the table of moves imports nothing above it" python3 "$TMP/mut-the table of moves importing the scheduler inside a function/check_arch.py" "$TMP/mut-the table of moves importing the scheduler inside a function"
mut "a second module that writes a card" team_flow.py '\n\ndef _write(card):\n    dump(f"tasks/{card[\x27task\x27]}.json", card)\n' "each kind of record is written by one module: tasks"
mut "a module that opens config.json itself" team_gate.py '\n\nOWN = ROOT / "config.json"\n' "only the settings module opens config.json: team_gate.py"
mut "a kind of role read from the start of a name" team_plan.py '\n\ndef _kind(role):\n    return role.startswith("builder")\n' "the kind of a role is asked from the table of roles"
mut "an error that is swallowed" team_view.py '\n\ndef _quiet():\n    try:\n        return 1\n    except Exception:\n        pass\n' "no error is swallowed"
mut "a view that imports a function that writes a record (the page of the computers recording a check)" team_dash.py '\n\ndef _record(a):\n    from team_checks import cmd_checked\n    return cmd_checked(a)\n' "a view module imports no function that writes .the kept cases are named in the list VIEW_WRITES.: team_dash:[0-9]* imports cmd_checked of team_checks"
mut "a view that reads the board back as a source" team_view.py '\n\ndef _board():\n    return load(ROOT / "board.json")\n' "no module reads a generated page back as a source: team_view.py"
mut "a module of 400 lines" team_view.py "$(python3 -c 'print("\\n" + "# line\\n" * 400)')" "every module is under 400 lines"
mut "an event that is announced and that nobody hears" team_gate.py '\n\ndef _tell():\n    emit("merged-twice", 1)\n' "every event a module announces is heard"
mut "a second writer that uses write_text" team_view.py '\n\ndef _page():\n    (ROOT / "DASHBOARD.html").write_text("x")\n' "each kind of record is written by one module: DASHBOARD.html"
mut "a write whose place cannot be read from the code" team_view.py '\n\ndef _any(path):\n    path.write_text("x")\n' "each kind of record is written by one module: team_view writes a file whose place cannot be read"
mut "an except that returns an empty answer and says nothing" team_view.py '\n\ndef _empty():\n    try:\n        return load(ROOT / "x.json")\n    except ValueError:\n        return ""\n' "no error is swallowed"
D="$TMP/mut-known"; mkdir -p "$D"; cp "$SRC"/team*.py "$ROOMY" "$SRC"/import_*.py "$SRC"/check_arch.py "$D/"; sed -i.bak 's/^KNOWN = tuple(SETTINGS)/KNOWN = tuple(SETTINGS)[:-1]/' "$D/team_doctor.py"
has "arch: a setting the doctor does not know is found" "BROKEN the settings the doctor knows are the keys of the one table of settings" python3 "$D/check_arch.py" "$D"

echo "--- arch. one writer, one table, one state: what the commands do"
A="$TMP/arch"; mkdir -p "$A"; cp "$SRC"/team*.py "$ROOMY" "$A/"; ( cd "$A" && git init -q )
at() { ( cd "$A" && python3 team.py "$@" 2>&1 ); }
at setting coordinator --key host --value local >/dev/null; at status coordinator --doing plan --next assign >/dev/null
at role coordinator --name builder-1 --model sonnet --lane 1 >/dev/null; at role coordinator --name builder-docs --model sonnet --lane 1 >/dev/null; at role coordinator --name reviewer-1 --model sonnet >/dev/null
at card coordinator 01 --title One --goal "the first command works" --reviewer reviewer-1 --lane 1 --uses none >/dev/null
at criterion coordinator 01 --id A1 --text "the first command prints its one line when it is run" --check "run the command" --expect "the output says so" >/dev/null
at list-check product-manager 01 --result pass --evidence "the checker agent read every point" >/dev/null; at list-final coordinator 01 --traits 'none: the tool is tested' >/dev/null; at list-read reviewer-1 01 >/dev/null
has "states: a role that is configured and never wrote a record is not started" "^not started: no chat of this role has recorded anything" at agent-state --name builder-1
has "... it is no free builder: the plan says that it has not started, and how to start it" "builder-1 has not started: its chat has recorded no status yet" at plan --next
at status builder-1 --doing ready --next "wait for a task" >/dev/null; at status builder-docs --doing ready --next "write the guide" >/dev/null
has "kinds: a role that is only named like a builder is not a builder of the lane" "^LANE 1 (builder-1):" at plan --next
has "states: with a status and no task it is ready" "^ready: it holds no task in work" at agent-state --name builder-1
has "... and the brief of the role says the same state" "^State: ready: it holds no task in work" at brief builder-1
( cd "$A" && python3 - <<'PY'
import json
c = json.load(open("tasks/01.json")); c.update(status="In progress", step="2 Confirm pickup", held_by="builder-1", builder="builder-1"); json.dump(c, open("tasks/01.json", "w"))
PY
)
has "states: the card names it as holder: working, with task and step" "^working: task 01, step 2 Confirm pickup" at agent-state --name builder-1
at status builder-1 --task 01 --step "2 Confirm pickup" --doing build --next report --blocked "the test account is missing" >/dev/null
has "states: a recorded blocker: waiting, with the reason" "^waiting: blocked: the test account is missing" at agent-state --name builder-1
has "... the cycle of the coordinator prints that state for the agent" "AGENT builder-1: waiting, task 01" at cycle
at status builder-1 --task 01 --step "2 Confirm pickup" --doing build --next report --blocked none >/dev/null
( cd "$A" && python3 -c "
import json
s = json.load(open('status/builder-1.json')); s['turns_on_step'] = 14; json.dump(s, open('status/builder-1.json', 'w'))" )
has "states: more turns on one step than the limit: stalled" "^stalled: 14 turns on one step" at agent-state --name builder-1
( cd "$A" && python3 -c "
import json
s = json.load(open('status/builder-1.json')); s['turns_on_step'] = 1; s['updated'] = '2020-01-01 00:00 UTC'; json.dump(s, open('status/builder-1.json', 'w'))" )
at takeover builder-1 >/dev/null
has "states: a takeover after its last status: replaced, read from the takeover line of the journal" "^replaced: a new chat took the role over on " at agent-state --name builder-1
at status builder-1 --task 01 --step "2 Confirm pickup" --doing "read the records of the chat before" --next build >/dev/null
has "... the first status of the new chat ends that state" "^working: task 01" at agent-state --name builder-1
cp "$A/journal/builder-1.jsonl" "$TMP/journal-builder-1.kept"; printf '{"event": "takeover", "time": "2026-01-01 10:00 UTC", "role": \n' >> "$A/journal/builder-1.jsonl"
refused "states: a takeover line that is not valid JSON is refused with the file named, never read as not replaced" at agent-state --name builder-1
has "... and the refusal says how the journal is restored" "journal/builder-1.jsonl is not valid JSON.*sync.sh .* --remake" at agent-state --name builder-1
has "... the dashboard of the team does not hide it either" "REFUSED\|not valid JSON" at due builder-1
cp "$TMP/journal-builder-1.kept" "$A/journal/builder-1.jsonl"
has "... with the journal restored the state is read again" "^working: task 01" at agent-state --name builder-1
at pause coordinator --owner-said "stop for today" >/dev/null
has "states: the owner's pause: every role is paused" "^paused: the owner has paused the team" at agent-state --name builder-1
at resume coordinator --owner-said "go on" >/dev/null
has "states: the seven states are one list in one module, and no other module works a state out" "ok" bash -c "cd '$A' && python3 -c \"
import team_agent, re, pathlib
assert team_agent.STATES == ('not started', 'ready', 'working', 'waiting', 'paused', 'stalled', 'replaced'), team_agent.STATES
other = [p.name for p in pathlib.Path('.').glob('team*.py') if p.name != 'team_agent.py' and re.search(r'def agent_state|turns_on_step.. *> *TURN_LIMIT', p.read_text())]
assert other == ['team_loop.py'] or not other, other   # team_loop prints the WATCH line of the turn count; the state itself is asked from team_agent
print('ok')\""
echo "--- arch. the protocol: who may send which type, from one table"
refused "protocol: a builder sends an assign" at send builder-1 --to coordinator --type assign --task 01 --subject "do this next"
has "... and is told who assigns" "Only the coordinator assigns work" at send builder-1 --to coordinator --type assign --task 01 --subject "do this next"
refused "protocol: a reviewer sends a decision" at send reviewer-1 --to coordinator --type decision --task 01 --subject "we take the second way"
has "protocol: an answer that replies to nothing is refused, with the option to add" "add --reply-to" at send builder-1 --to coordinator --type answer --task 01 --subject "yes"
has "protocol: a question without what is needed is refused from the same table" "add --need" at send builder-1 --to coordinator --type question --task 01 --subject "which way"
has "protocol: a role does not message another role" "Send to the coordinator" at send builder-1 --to reviewer-1 --type info --task 01 --subject "look at this"
ok "protocol: the coordinator sends an assign and a decision" bash -c "cd '$A' && python3 team.py send coordinator --to builder-1 --type decision --task 01 --subject 'the second way' && python3 team.py send coordinator --to builder-1 --type info --task 01 --subject 'a note on the way'"
has "protocol: the table holds every type, and the command offers exactly these" "ok" bash -c "cd '$A' && python3 -c \"
import team_core
assert list(team_core.PROTOCOL) == team_core.TYPES and set(team_core.TYPES) == {'handover', 'question', 'answer', 'blocker', 'escalation', 'decision', 'assign', 'info'}
assert [t for t, row in team_core.PROTOCOL.items() if row[2]] == ['question', 'blocker', 'escalation']
assert team_core.send_fault('builder-1', 'coordinator', 'decision') and not team_core.send_fault('coordinator', 'builder-1', 'decision')
assert team_core.send_fault('builder-1', 'reviewer-1', 'assign') and not team_core.send_fault('builder-1', 'reviewer-1', 'assign', direct=True)
print('ok')\""
has "protocol: a verdict is counted by one rule: a PASS in a message of another role or type is none, in the evidence and on the dashboard" "ok" bash -c "cd '$A' && python3 -c \"
import team_core, team_evid, team_facts
team_core.post('builder-1', 'coordinator', 'info', '01', 'looks fine', result='PASS')
team_core.post('reviewer-1', 'coordinator', 'handover', '01', 'every point passes', result='PASS')
ms = list(team_core.records('message'))
assert len(team_evid.verdicts('01', ms)) == 1 and len(team_facts.verdicts_by_task(ms)['01']) == 1, (team_evid.verdicts('01', ms), team_facts.verdicts_by_task(ms))
print('ok')\""
echo "--- arch. the scheduler writes a card only through the check, and settings come from one table"
has "scheduler: a move that is not in the table is refused, and the card stays as it was" "ok" bash -c "cd '$A' && python3 -c \"
import json, team_route
from team_core import Refused
card = json.load(open('tasks/01.json')); before = open('tasks/01.json').read()
try:
    team_route.write('builder-1', card, {**card, 'status': 'Done', 'step': '8 Select next work', 'held_by': 'coordinator'})
    print('written')
except Refused as why:
    assert open('tasks/01.json').read() == before
    print('ok')\""
has "scheduler: a change of holder at the same stage passes the same check and writes its journal line as the scheduler" "ok" bash -c "cd '$A' && python3 -c \"
import json, team_route
card = json.load(open('tasks/01.json'))
team_route.write('reviewer-1', card, {**card, 'next': 'a routine hop'})
last = [json.loads(l) for l in open('journal/reviewer-1.jsonl')][-1]
assert last['event'] == 'card' and last.get('by') == 'scheduler' and last['task'] == '01', last
print('ok')\""
has "settings: a setting this version does not read is refused by the command" "is not a setting this version reads" at setting coordinator --key holdlimit --value 2
for KV in hold_limit:2 wait_limit_minutes:45 rules_max:9 depth_default:light depth.light.faults:0; do at setting coordinator --key "${KV%%:*}" --value "${KV#*:}" >/dev/null; done
lacks "settings: doctor knows every setting of the table: none of them is called unknown" "UNKNOWN SETTING" at doctor coordinator
( cd "$A" && python3 -c "
import json
c = json.load(open('config.json')); c['holdlimit'] = 2; json.dump(c, open('config.json', 'w'))" )
has "... and a key written by hand that the table does not hold is" "UNKNOWN SETTING holdlimit" at doctor coordinator
has "settings: any role reads one value, with the default of the table when it is not set" "^3\$" bash -c "cd '$A' && python3 team.py setting coordinator --key hold_limit --value 3 >/dev/null && python3 team.py setting --get hold_limit"
has "settings: the never list has a default in the table" "terraform" at setting --get never
echo builder-1 > "$A/.role"
has "identity: one function says which role a folder holds, the stored name first, and doctor asks it" "ok" bash -c "cd '$A' && TEAM_ROLE=qa python3 -c \"
import team_roles, pathlib
assert team_roles.stored_role() == ('builder-1', 'qa'), team_roles.stored_role()
assert 'TEAM_ROLE' not in pathlib.Path('team_doctor.py').read_text() and 'stored_role()' in pathlib.Path('team_doctor.py').read_text()
print('ok')\""
refused "identity: a command still refuses the other name" bash -c "cd '$A' && TEAM_ROLE=qa python3 team.py status builder-2 --doing x --next y"
rm -f "$A/.role"

whole; fi

if part 2; then
echo "--- speed 68 (A1). a task that passes after another: it may start before it and is not closed before it, by any role"
team pa base
refused "68: a builder cannot loosen a need of a card" t builder-1 card builder-1 02 --needs "" --replace-needs --passes-after 01
refused "68: a task cannot pass after itself" t product-manager card product-manager 02 --passes-after 02
refused "68: a task cannot both need and pass after the same task" t product-manager card product-manager 02 --passes-after 01
ok "68: the product manager loosens the need of a Created card to a passes-after" t product-manager card product-manager 02 --needs "" --replace-needs --passes-after 01
has "68: the scheduler starts the task before the other is Done" "SCHEDULED task 02 for builder-2" s product-manager
sq coordinator; do_report 02 builder-2; do_pass 02
has "68: the merge is recorded and the task stays at Close: the tool says what it waits for" "closes when task 01 is Done" t merger landed merger 02 --branch dev --commit a000002 --head c0ffee1
sq merger
has "68: ... the card is at Close" "CARD 02: In review | 6 Close" card 02
for R in coordinator merger reviewer-1 builder-2 release-docs product-manager; do
  refused "68: $R cannot close it while the other task is not Done" t "$R" card "$R" 02 --status Closed --step "7 Refresh dashboard"; done
has "68: ... the refusal of the coordinator names the rule and the task" "passes after task 01 (--passes-after), which is not Done yet" t coordinator card coordinator 02 --status Closed --step "7 Refresh dashboard"
pull merger; edit merger 02 '{"status": "Closed", "step": "7 Refresh dashboard", "held_by": "coordinator"}'
has "68: a card closed by hand is refused at the save" "REFUSED tasks/02.json" s merger
undo merger
tq reviewer-1 schedule reviewer-1; sq reviewer-1
has "68: a run of the scheduler by another role does not close it" "CARD 02: In review | 6 Close" card 02
refused "68: the owner's word in the mouth of another role is no way around" t merger card merger 02 --status Closed --step "7 Refresh dashboard" --owner-said "close it now, I accept the risk"
team pa2 pa
ok "68: the coordinator with the owner's words is the only way around" t coordinator card coordinator 02 --status Closed --step "7 Refresh dashboard" --held-by coordinator --owner-said "close it now, I accept the risk"
sq coordinator
has "68: ... and the card shows that move as the owner's" "CARD 02: Closed | 7 Refresh dashboard | coordinator | owner_moves: 1" card 02
C="$TMP/pa"; do_report 01 builder-1; do_pass 01; do_land 01; do_docs 01; do_done 01; sq coordinator
has "68: when the other task is Done the tool closes the waiting task itself" "CARD 02: Closed | 7 Refresh dashboard" card 02
C="$TMP/base"
has "68: the shape of the plan names the longest chain and what blocks most" "The longest chain of needs is 3 tasks" t coordinator plan --chain
has "68: ... and the doctor says that the plan is a chain, with the command that loosens a need" "NOTE  the plan is a chain.*--need-drop" t coordinator doctor coordinator

echo "--- speed 69 (A2). a report says what its builder attacked: refused without it, and only the owner's word passes the step"
team a2 base
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
REP=(finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R)
has "69: a report without what was attacked is refused" "REFUSED.*--attacked" t builder-1 "${REP[@]}" --faults "planted=1 caught=1 chosen-by=reviewer-1"
has "69: ... and one that does not say what was not attacked" "REFUSED.*--not-attacked" t builder-1 "${REP[@]}" --attacked "many callers at once" --faults "planted=1 caught=1 chosen-by=reviewer-1"
has "69: ... and one without planted faults" "REFUSED.*--faults" t builder-1 "${REP[@]}" --attacked "many callers at once" --not-attacked "a stream that breaks"
sq builder-1
for R in coordinator reviewer-1 merger product-manager; do
  refused "69: $R cannot pass the task to its review without the report" t "$R" card "$R" 01 --status "In review" --step "5 Independently verify" --held-by reviewer-1; done
ok "69: the coordinator with the owner's words is the only way around" t coordinator card coordinator 01 --status "In review" --step "5 Independently verify" --held-by reviewer-1 --owner-said "review it without a report, I saw it run"
undo coordinator
ok "69: the report with all three is handed over" t builder-1 "${REP[@]}" --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"
sq builder-1
has "69: ... and the card goes to its reviewer" "CARD 01: In review | 5 Independently verify | reviewer-1" card 01

echo "--- speed 71 (A4) and 84 (E2). a run of the full check is a record: nobody runs it twice on one tree, and an overloaded run is no result"
team a4 reported
CHK=(--commit c0ffee1 --command "make check" --minutes 12)
refused "71: a run is recorded by the role that made it, not in the name of another" t builder-1 checked reviewer-1 01 "${CHK[@]}" --result pass
refused "71: a run without its commit, command and minutes is no record" t builder-1 checked builder-1 01 --result pass
refused "71: a run on a task that has no card is refused" t builder-1 checked builder-1 77 "${CHK[@]}" --result pass
has "84: a failed run made at a load above the processors is not recorded as a fail" "REFUSED NOT A RESULT: this run was made at load 40 on 8 processors" t builder-1 checked builder-1 01 "${CHK[@]}" --result fail --load 40 --processors 8
ok "84: the same failure under a normal load is recorded" t builder-1 checked builder-1 01 --commit c0ffee0 --command "make check" --minutes 12 --result fail --load 3 --processors 8
ok "71: a pass is recorded, with the load and the wait of the run" t builder-1 checked builder-1 01 "${CHK[@]}" --result pass --load 4.5 --processors 8 --waited 12
sq builder-1
has "71: before a run every role sees that this tree already passed" "A pass is recorded for c0ffee1: on the same tree do not run the full check again" t reviewer-1 checked --show 01
has "84: ... and the load of the computer at that run" "pass by builder-1, 12 minutes.*load 4.5 on 8 processors, waited 12 s for a place" t reviewer-1 checked --show 01
has "71: a second run of the same check on the same tree, by another role, is refused: one run for each tree (D15)" "REFUSED Task 01 has a pass of this check on this tree already (builder-1). .*A pass is recorded for c0ffee1: on the same tree do not run the full check again" t reviewer-1 checked reviewer-1 01 "${CHK[@]}" --result pass
tq coordinator board
has "84: the dashboard shows the computer of the recorded runs: load, processors, longest wait (D24: from the records)" "<td>not named<td class=\"n\">4.5<td class=\"n\">8<td class=\"n\">12 s<td class=\"n\">0<td>builder-1, " cat "$C/coordinator/DASHBOARD.html"

echo "--- speed 72 (D1). a card that waited with the coordinator longer than the limit is moved by any role's run; what needs a decision stays"
team d1 base
tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator
tq product-manager card product-manager 02 --needs "" --replace-needs; sq product-manager
tq coordinator card coordinator 02 --status "In progress" --held-by builder-2; sq coordinator   # a second task in work: its builder's hand-over is "any role's run"
do_report 01 builder-1
has "72: with the coordinator scheduling, the report waits with the coordinator" "CARD 01: In progress | 4 Settle | coordinator" card 01
tq builder-2 status builder-2 --task 02 --step "2 Confirm pickup" --doing plan --next build; tq builder-2 card builder-2 02 --step "3 Report"
REP2=(finish builder-2 --task 02 --result done --subject "the report is posted" --well built --ref commit=c0ffee2 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")
team d1in d1
sq builder-2
lacks "72: inside the limit the hand-over of another role moves nothing of the coordinator's" "LATE HOP" t builder-2 "${REP2[@]}"
sq builder-2
has "72: ... the first report still waits with the coordinator" "CARD 01: In progress | 4 Settle | coordinator" card 01
C="$TMP/d1"; sq builder-2; old 01
has "72: the cycle prints how long the oldest record has waited, and that it is over the limit" "WAITS FOR THE COORDINATOR: .*over the limit of 30 minutes" t coordinator cycle
lacks "72: past the limit no other role moves it: with the scheduler off the tool moves no card by itself" "LATE HOP" t builder-2 "${REP2[@]}"
has "72: ... it stays where it waits, and its coordinator owes it" "CARD 01: In progress | 4 Settle | coordinator" card 01
team d1b base
tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator
tq product-manager card product-manager 02 --needs "" --replace-needs; sq product-manager
tq coordinator card coordinator 02 --status "In progress" --held-by builder-2; sq coordinator
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"; sq builder-1
tq coordinator card coordinator 01 --held-by coordinator --reason "the interface is not decided" --next "a question on the interface is open"; sq coordinator
old 01
tq builder-2 status builder-2 --task 02 --step "2 Confirm pickup" --doing plan --next build; tq builder-2 card builder-2 02 --step "3 Report"; sq builder-2
lacks "72: a card without its report is no routine move: it stays with the coordinator" "LATE HOP" t builder-2 "${REP2[@]}"
has "72: ... and is still with the coordinator" "CARD 01: In progress | 3 Report | coordinator" card 01

echo "--- speed 73 (D2). a defect has a class; after the first review the list is closed for all but the hard classes"
team d2 reported
tq reviewer-1 verify reviewer-1 01 --id A1 --passes no --evidence "the output is another" --commit c0ffee1
NP=(finish reviewer-1 --task 01 --result "NOT PASS" --well ran --ref commit=c0ffee1 --body V)
refused "73: a defect without a class is refused" t reviewer-1 "${NP[@]}" --subject "one defect found" --defect "the output is another"
has "73: a class the table does not know is refused, and the classes are named" "REFUSED.*acceptance.*data.*safety.*users.*input" t reviewer-1 "${NP[@]}" --subject "one defect found" --defect "style: the names are long"
has "73: a finding of no class becomes a card of its own and does not return the task" "tasks/01-f1.json (new)" t reviewer-1 --dry-run "${NP[@]}" --subject "one defect found" --defect "acceptance: the output is another" --followup "the names are long"
ok "73: the verdict with one defect of a class is handed over" t reviewer-1 "${NP[@]}" --subject "one defect found" --defect "acceptance: the output is another" --followup "the names are long"
sq reviewer-1
has "73: ... the follow-up is a Created card" "CARD 01-f1: Specified" card 01-f1
tq builder-1 finish builder-1 --task 01 --result done --subject "the defect is fixed" --well built --ref commit=c0ffee2 --body R --fixed "1=c0ffee2" --attacked "many callers at once" --not-attacked "a stream that breaks"; sq builder-1
tq reviewer-1 verify reviewer-1 01 --id A1 --passes no --evidence "still another" --commit c0ffee2
NP2=(finish reviewer-1 --task 01 --result "NOT PASS" --well ran --ref commit=c0ffee2 --body V --subject "two defects now")
has "73: in round 2 a new defect of the class acceptance is refused: the list is closed" "the list is closed" t reviewer-1 "${NP2[@]}" --defect "acceptance: the output is another" --defect "acceptance: a second thing"
ok "73: ... a new defect of the class data is taken" t reviewer-1 "${NP2[@]}" --defect "acceptance: the output is another" --defect "data: the file is emptied"

echo "--- speed 74 (D3). the depth of a card says which duties hold; the tool checks the ones that leave a record"
team d3 base
refused "74: a builder cannot set the depth of a card" t builder-1 card builder-1 03 --depth light
refused "74: the product manager cannot change the depth of a started card" t product-manager card product-manager 01 --depth light
ok "74: the product manager sets the depth of a Created card" t product-manager card product-manager 03 --depth deep
refused "74: the review holds at every depth: a setting cannot switch it off" t coordinator setting coordinator --key depth.light.review --value no
refused "74: a duty the table does not name is refused" t coordinator setting coordinator --key depth.light.haste --value yes
ok "74: the coordinator sets the depth of a started card" t coordinator card coordinator 01 --depth light
sq coordinator
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
refused "74: light: a report without one attack line is still refused" t builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R
ok "74: light: one attack line is enough, without planted faults" t builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "an empty input"
sq builder-1
team d3d base; tq coordinator card coordinator 01 --depth deep; sq coordinator
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
DEEP=(finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks")
designed 01
has "74: deep: one planted fault is not enough" "REFUSED.*three" t builder-1 "${DEEP[@]}" --faults "planted=1 caught=1 chosen-by=reviewer-1"
ok "74: deep: three planted faults are" t builder-1 "${DEEP[@]}" --faults "planted=3 caught=3 chosen-by=reviewer-1"
sq builder-1; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1
has "74: deep: a verdict that does not name the reviewer's own attacks is refused" "REFUSED Task 01 has depth deep: the verdict names the reviewer's own attacks" t reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V
ok "74: ... with them it is handed over" t reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V --attacked "a caller that hangs"

echo "--- speed 75 (D4). the acceptance list freezes at the assign: after it only a numbered amendment of the product manager changes it"
team d4 base
AM=(--id A1 --text "command 01 prints the expected output of the week")
refused "75: a point of more than 600 characters is refused" t product-manager criterion product-manager 03 --id A2 --text "$(printf 'word %.0s' $(seq 1 130))" --check "run the command" --expect "the output says so"
for R in coordinator builder-1 reviewer-1; do
  refused "75: $R cannot change a point of a started task" t "$R" criterion "$R" 01 "${AM[@]}" --amend --reason "the list was wrong here"; done
refused "75: the product manager cannot change it without calling it an amendment" t product-manager criterion product-manager 01 "${AM[@]}"
refused "75: ... nor without a reason" t product-manager criterion product-manager 01 "${AM[@]}" --amend
has "75: the amendment with its reason is written and numbered" "Amendment 1 of task 01 written: point A1" t product-manager criterion product-manager 01 "${AM[@]}" --amend --reason "the list was wrong here"
has "75: a new point after the start is a follow-up card, not a longer list" "REFUSED A new point after the start is a follow-up card" t product-manager criterion product-manager 01 --id A2 --text "the command also prints a total line" --check "run the command" --expect "the output says so" --amend --reason "the list was wrong here"
ok "75: ... unless it is about lost data, safety or harm to a running user" t product-manager criterion product-manager 01 --id A2 --text "the command never empties the file" --check "run the command" --expect "the output says so" --amend --reason "the list was wrong here" --hard data
sq product-manager; pull builder-1
( cd "$C/builder-1" && python3 -c "
import json
r = json.load(open('acceptance/01.json')); r['criteria'][0]['text'] = 'command 01 prints anything at all'; json.dump(r, open('acceptance/01.json', 'w'), indent=2)" )
has "75: a list changed by hand after the start is refused at the save" "REFUSED acceptance/01.json" s builder-1
undo builder-1
tq coordinator board
has "75: both amendments are counted on the dashboard" '<div class="num">2</div><div class="lab">Amendments after start' cat "$C/coordinator/DASHBOARD.html"

echo "--- speed 76 (D5). a lesson becomes a rule only with a scope and a check; rules have a limit, and one can be refused or retired"
team d5 base
L=(lesson coordinator --task 01 --check tests/test_total.sh)
for R in builder-1 reviewer-1 product-manager; do
  refused "76: $R cannot record a rule, refuse a proposal or retire a rule" t "$R" "${L[@]}" --text "A total is checked with three known baskets" --scope kind:code; done
refused "76: a rule without a scope is refused" t coordinator "${L[@]}" --text "A total is checked with three known baskets"
refused "76: a rule for every task without its cost is refused" t coordinator "${L[@]}" --text "A total is checked with three known baskets" --scope all
refused "76: a scope the tool does not know is refused" t coordinator "${L[@]}" --text "A total is checked with three known baskets" --scope depth:shallow
has "76: a rule with its scope is written" "Rule L1 written for kind:code" t coordinator "${L[@]}" --text "A total is checked with three known baskets" --scope kind:code
has "76: a proposal that says a rule again is refused, and the rule is named" "This only says again what rule L1 says" t coordinator "${L[@]}" --text "A total is checked with three known baskets today" --scope kind:code
refused "76: a proposal is refused only with a reason" t coordinator lesson coordinator --refuse --text "Every task is read twice by everybody"
has "76: a refused proposal is recorded and is no rule" "recorded as refused: it is no rule" t coordinator lesson coordinator --refuse --text "Every task is read twice by everybody" --reason "it costs every task an hour"
tq coordinator setting coordinator --key rules_max --value 2
ok "76: a second rule, with the cost of a rule for every task" t coordinator "${L[@]}" --text "A stream that breaks is tried before the report" --scope all --cost "5 minutes"
has "76: at the limit a new rule needs one retired first" "2 rules are in force and the limit is 2" t coordinator "${L[@]}" --text "The merge waits for a green pipeline" --scope component:core
refused "76: a rule is retired only with a reason" t coordinator lesson coordinator --retire L1
refused "76: a rule that does not exist cannot be retired" t coordinator lesson coordinator --retire L7 --reason "it is no longer needed"
has "76: a rule is retired with its reason" "Rule L1 is retired" t coordinator lesson coordinator --retire L1 --reason "the test now does this"
ok "76: ... and then the new rule is taken" t coordinator "${L[@]}" --text "The merge waits for a green pipeline" --scope component:core
sq coordinator
has "76: the builder sees the rule for every task among the duties of its card" "rule L2: A stream that breaks is tried before the report" t builder-1 show builder-1
lacks "76: ... and not the retired one" "rule L1: A total is checked" t builder-1 show builder-1

echo "--- speed 78 (D9). a task is Done only after a role that did not write its documents checked them"
team d9 passed; do_land 01; do_docs 01
for R in release-docs product-manager; do
  has "78: $R wrote documents of the task, so it cannot be the role that checks them" "REFUSED" t "$R" docs-check "$R" 01 --evidence "every claim is in the verdict"; done
for R in builder-1 merger coordinator; do
  has "78: $R is not the reviewer of the card, so its check does not count" "REFUSED" t "$R" docs-check "$R" 01 --evidence "every claim is in the verdict"; done
for R in coordinator release-docs merger builder-1 reviewer-1; do
  refused "78: $R cannot make the card Done before the check" t "$R" card "$R" 01 --status Done --step "8 Select next work" --held-by coordinator --next none; done
team d9b d9
ok "78: the coordinator with the owner's words is the only way around" t coordinator card coordinator 01 --status Done --step "8 Select next work" --held-by coordinator --next none --owner-said "call it done, I read the documents myself"
C="$TMP/d9"
refused "78: a check without its evidence is refused" t reviewer-1 docs-check reviewer-1 01
ok "78: the reviewer's check with its evidence is recorded" t reviewer-1 docs-check reviewer-1 01 --evidence "every claim of the four documents is in the verdict"
sq reviewer-1; tq coordinator schedule coordinator; sq coordinator
has "78: ... and then the card is Done" "CARD 01: Done | 8 Select next work" card 01

echo "--- speed 80 (D11). a card holds folders: a new file inside one needs no change of the card, and two cards in work cannot hold the same place"
team d11 base
ok "80: a second card that holds a file inside the folder of a card in work is written" t coordinator card coordinator 04 --title "Task 04" --goal "command 04 works" --reviewer reviewer-1 --lane 2 --holds "src/t01/new_file.py" --uses none
tq coordinator criterion coordinator 04 --id A1 --text "command 04 prints the expected output of the day" --check "run the command" --expect "the output says so"; lok 04
has "80: ... and it does not start while the folder is held by a card in work" "task 04 (files): task 01 is in work and holds the same files" t coordinator plan --next
has "80: the builder's card names the folder it holds, not single files" '"src/t01"' t builder-1 show builder-1

echo "--- speed 75 (E3). a list is final only after its check passed, any change of the text clears the pass, and the reviewer reads it before the assign"
team e3 base
tq coordinator card coordinator 05 --title "Task 05" --goal "command 05 works" --reviewer reviewer-2 --lane 2 --holds src/t05 --uses none
tq coordinator criterion coordinator 05 --id A1 --text "command 05 prints something useful" --check "run the command" --expect "the output says so"; sq coordinator
START=(card coordinator 05 --status "In progress" --held-by builder-2)
has "E3: a list that nobody checked is not assigned, and the plan says what is missing" "task 05.*a check of its acceptance list as it reads now" t coordinator plan --next
has "E3: ... the start by hand is refused with the same words" "REFUSED.*the card lacks a check of its acceptance list as it reads now" t coordinator "${START[@]}"
for R in builder-2 merger; do
  refused "E3: $R cannot record the check of a list or call it final" t "$R" list-check "$R" 05 --result pass --evidence "it reads well to me"; done
refused "C22: a reviewer may check a list and may not call it final" t reviewer-2 list-final reviewer-2 05 --traits 'none: the tool is tested'
refused "C22: the role that wrote the last change of a list does not check it" t coordinator list-check coordinator 05 --result pass --evidence "it reads well to me"
has "C22: ... and the refusal names a role that may" "coordinator wrote the last change of the acceptance list of task 05, and a list is checked by a role that did not write it: team.py list-check reviewer-2 05" t coordinator list-check coordinator 05 --result pass --evidence "it reads well to me"
refused "E3: a check says what was checked" t product-manager list-check product-manager 05 --result pass
has "E3: a failed check is recorded" "recorded: fail" t product-manager list-check product-manager 05 --result fail --evidence "point A1 names no output that can be compared"
sq product-manager
has "E3: after a failed check the list cannot be called final: the refusal names the check and its date" "REFUSED The acceptance list of task 05 is not final: its last check failed on 20.* UTC (product-manager: point A1 names no output" t product-manager list-final product-manager 05 --traits 'none: the tool is tested'
has "E3: ... and the task is not assigned" "a check of its acceptance list that passed (the last check of the present text: fail on 20.* UTC, by product-manager" t coordinator "${START[@]}"
team e3o e3
for R in product-manager reviewer-2 builder-2; do
  refused "E3: the owner's word in the mouth of $R is no way around" t "$R" card "$R" 05 --status "In progress" --held-by builder-2 --owner-said "start it, I have read the list"; done
ok "E3: the coordinator with the owner's words is the only way around" t coordinator "${START[@]}" --owner-said "start it, I have read the list"
C="$TMP/e3"
ok "E3: the product manager corrects the text" t product-manager criterion product-manager 05 --id A1 --text "command 05 prints the line: ok five" --check "run the command" --expect "the output says so"
has "E3: the corrected text is not final until its own check: the pass or fail of another text does not count" "REFUSED The acceptance list of task 05 is not final: the text as it reads now has no check" t product-manager list-final product-manager 05 --traits 'none: the tool is tested'
sq product-manager
has "E3: ... and the assign names the earlier check" "the last check, fail on 20.* UTC, by product-manager.*, was of an earlier text" t coordinator "${START[@]}"
sq product-manager
refused "C22: the product manager, who wrote the correction, does not check it" t product-manager list-check product-manager 05 --result pass --evidence "the checker agent compared the point with the goal"
ok "E3: the check of the corrected text passes" t coordinator list-check coordinator 05 --result pass --evidence "the checker agent compared the point with the goal"
sq coordinator
ok "E3: ... and now the list is called final" t product-manager list-final product-manager 05 --traits 'none: the tool is tested'
sq product-manager
has "E3: a final list is still not assigned before its reviewer has read it" "the reading of its acceptance list by its reviewer (team.py list-read reviewer-2 05)" t coordinator "${START[@]}"
for R in reviewer-1 builder-2 coordinator product-manager; do
  refused "E3: the reading of $R, who is not the card's reviewer, does not count" t "$R" list-read "$R" 05; done
ok "E3: an edit after the pass" t product-manager criterion product-manager 05 --id A1 --text "command 05 prints the line: ok five, and nothing else" --check "run the command" --expect "the output says so"
has "E3: ... clears the pass: the list is not final again" "REFUSED The acceptance list of task 05 is not final: the text as it reads now has no check" t product-manager list-final product-manager 05 --traits 'none: the tool is tested'
sq product-manager; tq coordinator list-check coordinator 05 --result pass --evidence "the checker agent compared the point with the goal"; sq coordinator; tq product-manager list-final product-manager 05 --traits 'none: the tool is tested'; sq product-manager
pull builder-2
( cd "$C/builder-2" && python3 -c "
import glob, json
r = json.load(open(glob.glob('listchecks/05--product-manager--final-*.json')[0])); r.update(kind='read', by='reviewer-2')
json.dump(r, open('listchecks/05--reviewer-2--read-' + r['hash'] + '.json', 'w'), indent=2)" )
has "E3: a reading written by hand in the reviewer's name is refused at the save" "REFUSED listchecks/05--reviewer-2--read-" s builder-2
undo builder-2
has "E3: the reviewer's reading is the last evidence: the scheduler starts the task in the reviewer's own command" "SCHEDULED task 05 for builder-2" t reviewer-2 list-read reviewer-2 05
sq reviewer-2
has "E3: ... the card has started, with the mark that its list was checked, final and read" "ok" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state && python3 -c \"
import json
c = json.load(open('tasks/05.json')); assert c['status'] == 'In progress' and c['rules'] == 5 and c['frozen'], c
print('ok')\""
has "E3: ... and the lifecycle holds" "the lifecycle holds" t coordinator doctor coordinator
refused "E3: after the start a check is no way to change the list: that is an amendment" t product-manager list-check product-manager 05 --result fail --evidence "one more thought on it"
pull coordinator; rm -f "$C"/coordinator/listchecks/05--reviewer-2--read-*.json
has "E3: a started card whose reading is taken away is reported" "FAULT lifecycle broken: task 05.*the reading of its acceptance list by its reviewer" t coordinator doctor coordinator
undo coordinator
tq coordinator card coordinator 06 --title "Task 06" --goal "command 06 works" --reviewer reviewer-2 --lane 1 --holds src/t06 --uses none --depth light
tq coordinator criterion coordinator 06 --id A1 --text "command 06 prints the line: ok six" --check "run the command" --expect "the output says so"; sq coordinator
lacks "E3: a card of depth light needs no check of its list" "acceptance list" t coordinator card coordinator 06 --status "In progress" --held-by builder-2 --dry-run
tq coordinator card coordinator 07 --title "Task 07" --goal "command 07 works" --reviewer reviewer-2 --lane 1 --holds src/t07 --uses none
( cd "$C/coordinator" && mkdir -p acceptance && python3 -c "
import json
json.dump({'task': '07', 'criteria': [{'id': 'A1', 'text': 'command 07 prints the line: ok seven', 'passes': False, 'evidence': '', 'checked_by': '', 'commit': ''}], 'revision': 1}, open('acceptance/07.json', 'w'), indent=2)" )
has "E3: a list written by an earlier version does not start a card before somebody checked it" "REFUSED Task 07 cannot start: NOT STARTED: the list lacks check, final, reading" t coordinator card coordinator 07 --status "In progress" --held-by builder-2 --dry-run

echo "--- speed 77 (D6, E5). a builder with nothing to build prepares the next task of its lane: a note, no start and no hold"
team e5 base
tq coordinator card coordinator 08 --title "Task 08" --goal "command 08 works" --reviewer reviewer-1 --lane 2 --holds src/t08 --uses none --needs 01
tq coordinator criterion coordinator 08 --id A1 --text "command 08 prints the line: ok eight" --check "run the command" --expect "the output says so"; lok 08
has "77: the plan names the task a free builder may prepare, and the command for its note" "PREPARE builder-2: it has no task now, and task 02 of its lane waits for another task.*--type info --task 02 .*--ref for=prepare" t coordinator plan --next
lacks "77: ... a builder that has a task in build is not told to prepare another" "PREPARE builder-1" t coordinator plan --next
ok "77: the builder records what it prepared on the Created task" t builder-2 send builder-2 --to coordinator --type info --task 02 --subject "read the interface of 01: two calls are needed, a dry run is in notes" --ref for=prepare
sq builder-2
has "77: ... the card stays Created and with the coordinator: the note is no start and no hold" "CARD 02: Specified | 1 Assign | coordinator" card 02
has "77: ... and the builder is still a free builder" "Free builders: .*builder-2" t coordinator next
do_report 01 builder-1; do_pass 01; do_land 01; do_docs 01; do_done 01; sq coordinator
has "77: when the task starts, its assign carries the preparation" "ok" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state; python3 -c \"
import glob, json
found = [m for m in map(json.load, map(open, glob.glob('messages/*.json'))) if m['type'] == 'assign' and m['task'] == '02' and m['refs'].get('for') == 'build']
assert found and 'Prepared before the start:' in found[0]['body'] and 'builder-2: read the interface of 01' in found[0]['body'], found
print('ok')\""
has "77: ... and the brief of the builder that holds it shows the preparation" "PREPARED before the start (20.* UTC, builder-2): read the interface of 01" t builder-2 brief builder-2
has "77: a free task says how long it has waited for a builder" "FREE task 08 has waited [0-9]* minutes for a builder\|LANE 2 (builder-2): next is task 08\|WAITS task 08" t coordinator plan --next

echo "--- speed 81 (D12, E6). a program a role started in the background is stopped before its hand-over"
team e6 base
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
tq builder-1 run-bg builder-1 -- sleep 3000
REP=(finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")
has "81: the hand-over is refused while the program runs, and names it" "REFUSED Task 01 is not handed over while a program you started with run-bg still runs: program [0-9]*, [0-9]* minutes: sleep 3000" t builder-1 "${REP[@]}"
has "81: ... the role sees its running programs" "RUNNING program [0-9]* of builder-1, [0-9]* minutes: sleep 3000" t builder-1 programs builder-1
has "81: ... and stops them, and only its own" "STOPPED program [0-9]* of builder-1: sleep 3000" t builder-1 programs builder-1 --stop-mine
ok "81: after the stop the hand-over passes" t builder-1 "${REP[@]}"

team e6c base; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; t builder-1 run-bg builder-1 -- sleep 3000 >/dev/null
has "81: while a program runs in the background its role can save: the mark is no record" "^State saved" s builder-1
tq builder-1 programs builder-1 --stop-mine; tq builder-1 copy builder-1 01 --commit HEAD
ok "81: ... git sees no mark of this computer in any state folder of these tests" bash -c "for D in '$TMP'/*/*/.role; do git -C \"\${D%/.role}\" status --porcelain -uall 2>/dev/null; done | grep '^?? [.]' && exit 1 || true"
team e6b base; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
bg81() { t builder-1 run-bg builder-1 -- "$@" | sed -n 's/^Started in the background as program \([0-9]*\);.*/\1/p'; }
P81="$(bg81 sleep 3000)"; kill -KILL "$P81"; until_true "! kill -0 $P81"
has "81: a program that was killed from outside is no running program" "^0 programs of builder-1 run" t builder-1 programs builder-1
P81="$(bg81 bash -c 'trap "" TERM; : > "$0"; while :; do sleep 1; done' "$TMP/deaf81")"; until_true '[ -e "$TMP/deaf81" ]'; t builder-1 programs builder-1 --stop-mine > "$TMP/81.out"
ok "81: a program that does not listen to the word to stop is stopped all the same, or said to run on" bash -c "! kill -0 '$P81' 2>/dev/null || case \"\$(ps -o stat= -p '$P81')\" in Z*) true ;; *) grep -q 'NOT STOPPED' '$TMP/81.out' ;; esac"; kill -KILL "-$P81" 2>/dev/null
P81="$(bg81 sleep 3000)"; python3 - "$C/builder-1" "$P81" <<'PY'
import json, sys
import glob
p = next(f for f in glob.glob(f"{sys.argv[1]}/.programs/*.json") if json.load(open(f))["pid"] == int(sys.argv[2])); d = json.load(open(p)); d["born"] = "another time"; json.dump(d, open(p, "w"))
PY
has "81: a number that another program got later is not taken for the one the role started" "^0 programs of builder-1 stopped" t builder-1 programs builder-1 --stop-mine
ok "81: ... and that other program runs on" bash -c "case \"\$(ps -o stat= -p '$P81')\" in ''|Z*) false ;; esac"; kill -KILL "$P81" 2>/dev/null

echo "--- R12. five roles save at the same moment: every record arrives, and none of them sees a fault"
team five base; for R in $ROLES; do pull "$R"; done
for N5 in 1 2 3; do for R in builder-1 builder-2 reviewer-1 merger release-docs; do
  ( cd "$C/$R" && { python3 team.py status "$R" --doing "round $N5 of $R" --next z; python3 team.py send "$R" --to coordinator --type info --subject "word $N5 of $R"; } >/dev/null 2>&1; ./sync.sh "$R" "round $N5" > "$TMP/five.$R.$N5" 2>&1 ) & done; wait; done
ok "R12: five roles save at once, three times: each save says that it is saved" bash -c "[ \"\$(grep -l '^State saved' '$TMP'/five.* | wc -l)\" -eq 15 ]"
ok "R12: ... no fault, no refusal, no trace of an error" bash -c "! grep -h '^FAULT\|REFUSED\|Traceback\|NOT SHARED' '$TMP'/five.*"
pull coordinator; ok "R12: ... all fifteen words arrive, and the state is legal" bash -c "cd '$C/coordinator' && [ \"\$(grep -l '\"word [123] of ' messages/*.json | wc -l)\" -eq 15 ] && python3 team.py check coordinator"

echo "--- R1: a card is called ready, and a duty is owed, only when the table of moves would accept the move"
mkdir -p "$TMP/r1" && cp "$SRC"/team*.py "$ROOMY" "$TMP/r1/" && ( cd "$TMP/r1" && git init -q -b team-state . && python3 team.py status coordinator --doing x --next y && python3 team.py status builder-1 --doing x --next y
  python3 team.py role coordinator --name builder-1 --model m --lane 1; python3 team.py component coordinator --name core --purpose "the core" --paths "src/core"; mkdir -p tasks acceptance; python3 -c "
import json
for task, comps in (('21', ['nope']), ('22', ['core'])):
    json.dump({'task': task, 'title': 'T', 'status': 'Specified', 'step': '1 Assign', 'held_by': 'coordinator', 'next': '', 'blocked': 'none', 'goal': 'the command of task %s prints its own line' % task, 'needs': [], 'holds': [], 'requirements': [], 'uses': [],
               'components': comps, 'reviewer': 'reviewer-1', 'lane': '1', 'depth': 'light', 'updated': '2026-01-01 00:00 UTC'}, open('tasks/%s.json' % task, 'w'), indent=2)
    json.dump({'task': task, 'criteria': [{'id': 'A1', 'text': 'the command prints the expected output of the day, every day', 'check': 'run it', 'expect': 'ok'}]}, open('acceptance/%s.json' % task, 'w'), indent=2)" ) >/dev/null 2>&1
r1() { ( cd "$TMP/r1" && python3 team.py "$@" 2>&1 ); }
has "R1: the start of a card whose component is not recorded is refused" "REFUSED Task 21 cannot start: it is not tied to the whole: component nope is not recorded" r1 card coordinator 21 --status "In progress" --held-by builder-1
has "R1: ... so that card is not called ready, and the one beside it is" "Ready: \['22'\]" r1 cycle
lacks "R1: ... no assign is owed for it" "OWED assign: ready tasks \[[^]]*'21'" r1 cycle
has "R1: ... the plan says why it waits, in the words of the refusal" "WAITS task 21 (plan): it is not tied to the whole: component nope is not recorded" r1 plan --next
has "R1: the architecture check holds the rule: no view decides a duty or a readiness by its own test" "^ok    no view decides a duty or a readiness by its own test of a status or a step" python3 "$SRC/check_arch.py"
mkdir -p "$TMP/r1bad" && cp "$SRC"/team*.py "$ROOMY" "$SRC"/check_arch.py "$TMP/r1bad/" && python3 - "$TMP/r1bad/team_plan.py" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read(); old = '    index, memo = card_index(cards), memo_of(cards)\n'
assert s.count(old) == 1
open(p, "w").write(s.replace(old, old + '    cards = [c for c in cards if c["status"] == "Specified"]\n'))
PY
has "R1: ... and it fails when a view tests a status word itself" "BROKEN.*no view decides a duty.*ready compares a card's status with a constant" bash -c "cd '$TMP/r1bad' && python3 check_arch.py | tr '\n' ' '"

echo "--- C22, C20, D14: the life of an acceptance list, and ready follows it"
mkdir -p "$TMP/c22" && cp "$SRC"/team*.py "$ROOMY" "$TMP/c22/" && ( cd "$TMP/c22" && git init -q -b team-state . && T="python3 team.py"; $T status coordinator --doing x --next y; $T role coordinator --name builder-1 --model m --lane 1
  $T status builder-1 --doing x --next y; for N in 07 08 09; do $T card coordinator $N --title "Task $N" --goal "command $N prints its own line" --reviewer reviewer-1 --lane 1 --uses none; done
  $T criterion product-manager 07 --id A1 --text "command seven prints the line: ok seven"; $T list-check coordinator 07 --result pass --evidence "read every point of it" ) >/dev/null 2>&1
c22() { ( cd "$TMP/c22" && python3 team.py "$@" 2>&1 ); }
has "C22: a list of titles only cannot be called final: the refusal names the first point without a check, and the command" "REFUSED The acceptance list of task 07 is not final: point A1 does not say what to run or look at (--check) nor what that shows when the point holds (--expect): team.py criterion product-manager 07 --id A1" c22 list-final product-manager 07 --traits 'none: the tool is tested'
lacks "C20: a card whose list is titles only is not called ready" "Ready: \[[^]]*'07'" c22 cycle
lacks "C20: ... and no assign is owed for it" "OWED assign: ready tasks \[[^]]*'07'" c22 cycle
has "C20: ... the plan says that it waits for its list, and for what" "WAITS task 07 (list): .*the card lacks .*a list whose every point can be checked: point A1" c22 plan --next
c22 criterion product-manager 07 --id A2 --text "a person reads the printed line aloud" --level person >/dev/null
c22 criterion product-manager 07 --id A1 --text "command seven prints the line: ok seven" --check "run seven" --expect "ok seven" >/dev/null
refused "C22: the role that wrote the list does not check it" c22 list-check product-manager 07 --result pass --evidence "read every point of it"
c22 list-check coordinator 07 --result pass --evidence "read every point of it" >/dev/null
has "C22: with a check and an expected result on every point that is no step of a person, the list is final" "The acceptance list of task 07 is final" c22 list-final product-manager 07 --traits 'none: the tool is tested'
c22 list-read reviewer-1 07 >/dev/null
has "C20: a card with a final list that its reviewer has read is ready" "Ready: \[[^]]*'07'" c22 cycle
has "C22: one change of a point of a final list makes it a draft again, and the command says so" "The list of task 07 was final and its text changed, so it is a draft again and the task is not ready. Check it: team.py list-check coordinator 07" c22 criterion product-manager 07 --id A1 --text "command seven prints the line: ok seven, once" --check "run seven" --expect "ok seven"
lacks "C22: ... the card leaves the ready cards" "Ready: \[[^]]*'07'" c22 cycle
has "C22: ... and a start on the draft is refused with the reason" "REFUSED.*the card lacks a check of its acceptance list as it reads now" c22 card coordinator 07 --status "In progress" --held-by builder-1
has "C22: a list written by an earlier version keeps the rules it was written under: titles only, it can still be called final" "is final" bash -c "cd '$TMP/c22' && python3 team.py criterion product-manager 09 --id A1 --text 'command nine prints the line: ok nine' >/dev/null && python3 -c \"
import json; r = json.load(open('acceptance/09.json')); r['rules'] = 3; json.dump(r, open('acceptance/09.json', 'w'), indent=2)\" && python3 team.py list-check coordinator 09 --result pass --evidence 'read every point of it' >/dev/null && python3 team.py list-final product-manager 09 --traits 'none: the tool is tested'"

echo "--- C19: a plan problem that was sent to the product manager for its task is quiet; C14: the word none is the empty list"
has "C19: a card next in line without a list is owed to the plan, and the hint names the task" "OWED plan: task 08 is next in line but has no acceptance list. Send it to the product manager: team.py send coordinator --to product-manager --type assign --task 08 " c22 cycle
c22 send coordinator --to product-manager --type assign --task 08 --subject "Write the acceptance list of task 08" --ref for=plan >/dev/null
lacks "C19: after the assign that names the task, the line for that task is gone" "OWED plan: task 08" c22 cycle
c22 card coordinator 08 --needs none --replace-needs >/dev/null
has "C14: --needs none leaves no need on the card" "^\[\]$" bash -c "cd '$TMP/c22' && python3 -c \"import json; print(json.load(open('tasks/08.json'))['needs'])\""
( cd "$TMP/c22" && python3 -c "
import json; c = json.load(open('tasks/09.json')); c['needs'] = ['none']; json.dump(c, open('tasks/09.json', 'w'), indent=2)" )
lacks "C14: a card of an earlier version that holds the word none as a need does not wait for a task none" "needs task none" c22 plan --next
has "C14: ... doctor names such a card once, with the command that clears it" "NOTE  1 cards hold the word none as a need (09): it is read as no need" c22 doctor coordinator

echo "--- C22, D25: a report names the list it was built to, and a verdict stands only on that list"
team c22r reported
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1; sq reviewer-1
has "D25: the builder's report carries the revision and the hash of the list as it read at the report" "^REPORT 1 [0-9a-f]*$" bash -c "cd '$C/reviewer-1' && python3 -c \"
import glob, json
for p in sorted(glob.glob('messages/*.json')):
    m = json.load(open(p))
    if m.get('type') == 'handover' and m.get('from') == 'builder-1' and m.get('result') == 'done': print('REPORT', m.get('list_revision'), m.get('list_hash'))\""
forge() { ( cd "$C/reviewer-1" && python3 -c "
import glob, json, sys
for p in sorted(glob.glob('messages/*.json')):
    m = json.load(open(p))
    if m.get('type') == 'handover' and m.get('from') == 'builder-1' and m.get('result') == 'done':
        m.pop('list_hash') if sys.argv[1] == 'none' else m.update(list_hash=sys.argv[1]); json.dump(m, open(p, 'w'), indent=2)" "$1" ); }
VPASS=(finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V)
team c22n c22r; forge none
has "D25: a verdict on a report that names no list is refused" "REFUSED The report .* of task 01 does not name the acceptance list it was built to" t reviewer-1 "${VPASS[@]}"
team c22h c22r; forge 0123456789abcdef
has "D25: a verdict on a list that is not the one the report names, with no amendment between them, is refused" "REFUSED The acceptance list of task 01 is not the one that report .* was built to (revision 1), and no amendment" t reviewer-1 "${VPASS[@]}"
C="$TMP/c22r"
ok "D25: on the list the report names, the verdict stands" t reviewer-1 "${VPASS[@]}"

echo "--- C15a: Done waits for the merge of the documents"
team c15a passed; do_land 01
for F in docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do tq release-docs doc release-docs 01 --file "$F" --state no-change --reason none; done
tq release-docs doc release-docs 01 --file README.md --state updated --commit d0c5001; sq release-docs
for F in docs/PRD.md docs/ARCHITECTURE.md; do tq product-manager doc product-manager 01 --file "$F" --state no-change --reason none; done; sq product-manager
lacks "C15a: every document is recorded and one was updated at a commit that is not merged: Done is not due from the coordinator" "DUE done\|OWED done" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py due coordinator; python3 team.py cycle"
lacks "C15a: ... their merge is not due before they are checked" "DUE the documents of task 01 are not merged" t merger due merger
ok "C15a: ... the reviewer checks them first" t reviewer-1 docs-check reviewer-1 01 --evidence "every sentence is backed by the verdict"; sq reviewer-1
has "C15a: ... the merge of the documents is due from the role that merges, with the command" "DUE the documents of task 01 are not merged: commit d0c5001 is in no merge record. The merge is recorded: team.py landed merger 01 --branch .* --commit <merge commit> --for documents" t merger due merger
has "C15a: ... and Done by hand is refused, naming the record that is missing" "REFUSED.*the documents of task 01 are not merged.*team.py landed merger 01 .* --for documents" t coordinator card coordinator 01 --status Done --step "8 Select next work" --held-by coordinator --next none
refused "C15a: a builder cannot record the merge of the documents" t builder-1 landed builder-1 01 --branch dev --commit d0c5002 --for documents
has "C15a: the merger records the merge of the documents" "The documents of task 01 are recorded as merged into dev at d0c5002" t merger landed merger 01 --branch dev --commit d0c5002 --for documents
sq merger
has "C15a: ... the record names what it covers, and the code's merge record is still there" "^code documents \['d0c5001'\]$" bash -c "cd '$C/merger' && python3 -c \"
import json; a, b = json.load(open('landed/01--dev.json')), json.load(open('landed/01--dev--documents.json')); print(a.get('for', 'code'), b['for'], b['covers'])\""
has "C15a: ... and the card is Done" "CARD 01: Done" card 01
team c15d passed; do_land 01
for F in docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do tq release-docs doc release-docs 01 --file "$F" --state no-change --reason none; done
tq release-docs doc release-docs 01 --file README.md --state updated --commit d0c5001; sq release-docs
for F in docs/PRD.md docs/ARCHITECTURE.md; do tq product-manager doc product-manager 01 --file "$F" --state no-change --reason none; done; sq product-manager
tq merger landed merger 01 --branch dev --commit d0c5002 --for documents; tq release-docs doc release-docs 01 --file README.md --state updated --commit d0c5007
sq merger; sq release-docs; tq merger landed merger 01 --branch dev --commit d0c5008 --for documents
has "C15a: documents recorded at two commits: the second merge keeps what the first one covered" "d0c5001.*d0c5007" bash -c "cd '$C/merger' && python3 -c \"import json; print(json.load(open('landed/01--dev--documents.json'))['covers'])\""
C="$TMP/c15a"
refused "C15a: with nothing left to merge, a second merge of the documents is refused" t merger landed merger 01 --branch dev --commit d0c5003 --for documents
team c15s passed; tq merger landed merger 01 --branch dev --commit a000001 --head c0ffee1; sq merger
for F in docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do tq release-docs doc release-docs 01 --file "$F" --state no-change --reason none; done
tq release-docs doc release-docs 01 --file README.md --state updated --commit c0ffee1; sq release-docs
for F in docs/PRD.md docs/ARCHITECTURE.md; do tq product-manager doc product-manager 01 --file "$F" --state no-change --reason none; done; sq product-manager
ok "C15a: documents that went with the code (the commit of the code's merge record): no second record is needed, the check is accepted" t reviewer-1 docs-check reviewer-1 01 --evidence "every sentence is backed by the verdict"

echo "--- C18, D20: the save says whom it wakes, and a save without a message for a role wakes nobody"
team wk base
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build
has "C18: a turn that only records a status saves with WAKE none" "^WAKE none$" s builder-1
tq builder-1 card builder-1 01 --step "3 Report"
tq builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"
s builder-1 > "$TMP/wk.out" 2>&1
has "C18: a turn with one hand-over that the tool goes on with does not wake the coordinator: its record is a copy" "^0$" grep -c "^WAKE coordinator$" "$TMP/wk.out"
has "C18: ... and, with the scheduler on, one line for the reviewer that got the routed assign" "^1$" grep -c "^WAKE reviewer-1$" "$TMP/wk.out"
has "C18: ... the lines come after the word that the state is saved, and there is no other" "^State saved. WAKE reviewer-1 $" bash -c "grep -A9 '^State saved' '$TMP/wk.out' | tr '\n' ' '"
has "C18: the next save of the same role, with no new message, wakes nobody" "^WAKE none$" s builder-1
lacks "C18: ... and no role is woken by its own message to itself" "^WAKE builder-1$" bash -c "cd '$C/builder-1' && python3 team.py status builder-1 --doing 'nothing new' --next wait >/dev/null; ./sync.sh builder-1 x"

echo "--- Z15: a rule retired in one copy of the coordinator and a rule written in another both survive"
git init -q --bare "$TMP/z15.git"; git init -q -b team-state "$TMP/z15a"; cp "$SRC"/team*.py "$SRC"/sync.sh "$SRC"/gate.sh "$ROOMY" "$SRC"/checks.sh "$SRC"/.gitattributes "$SRC"/.gitignore "$TMP/z15a/"
z15() { local D="$TMP/z15$1"; shift; ( cd "$D" && "$@" 2>&1 ); }
NEWRULE=(python3 team.py lesson coordinator --scope kind:code --check "the test names it")
( cd "$TMP/z15a" && git config user.email t@t && git config user.name t && git remote add origin "$TMP/z15.git" && echo coordinator > .role && python3 team.py status coordinator --doing x --next y
  "${NEWRULE[@]}" --text "A total is checked with three known baskets" && git add -A && git commit -qm s && git push -q origin team-state
  git clone -q -b team-state "$TMP/z15.git" "$TMP/z15b" && cd "$TMP/z15b" && git config user.email t@t && git config user.name t && echo coordinator > .role ) >/dev/null 2>&1
has "Z15: a rule is retired by a line that is added: the file only grows" "^2$" bash -c "cd '$TMP/z15b' && python3 team.py lesson coordinator --retire L1 --reason 'no longer needed' >/dev/null && wc -l < lessons.jsonl | tr -d ' '"
has "Z15: ... so the save of a retired rule is not refused" "State saved" z15 b ./sync.sh coordinator "rule L1 retired"
ok "Z15: meanwhile the other copy, which has not seen the retire, writes a new rule" z15 a "${NEWRULE[@]}" --text "The merge waits for a green pipeline"
has "Z15: ... and its save joins both" "State saved" z15 a ./sync.sh coordinator "a new rule"
has "Z15: after the race the first rule is retired and the second is in force, in both copies" "^L1 retired, L2 in force / L1 retired, L2 in force$" bash -c "cd '$TMP/z15b' && ./sync.sh coordinator again >/dev/null 2>&1; for D in '$TMP/z15a' '$TMP/z15b'; do ( cd \$D && python3 -c \"
import team_core
print(', '.join('L%d %s' % (i + 1, 'retired' if r.get('retired') else 'in force') for i, r in enumerate(team_core.records('lesson'))))\" ); done | paste -sd/ - | sed 's|/| / |'"
has "Z15: ... a rule keeps its number: the retired one cannot be retired again, and the list names the one in force" "REFUSED L1 is no rule in force. The rules: L2" z15 a python3 team.py lesson coordinator --retire L1 --reason "it is retired twice"
has "Z15: ... the brief no longer gives the retired rule and gives the new one" "^0 1$" bash -c "cd '$TMP/z15a' && B=\"\$(python3 team.py brief builder-1 2>&1)\"; echo \"\$(echo \"\$B\" | grep -c 'three known baskets') \$(echo \"\$B\" | grep -c 'waits for a green pipeline')\""

echo "--- safety: a script removes only a temporary folder that this run made"
# check_safe.py --try calls a script's cleanup function with a stand-in for rm, so nothing is removed here whatever it does.
for F in "$SRC"/attack.sh "$SRC"/selftest.sh "$SRC"/e2e.sh "$SRC"/speed.sh; do B="$(basename "$F")"
  OUT="$(env -u TMPDIR python3 "$SRC/check_safe.py" --try "$F" /tmp / "" "$HOME" /tmp/tmp.abc/../.. /tmp/tmp.abc/. /home/user/work . /tmp/)"
  has "safety, $B: the cleanup refuses /tmp, /, an empty name, the home folder, a folder above a temporary one and a plain folder" "^9 0$" echo "$(echo "$OUT" | grep -c '^refusing to remove') $(echo "$OUT" | grep -c REMOVED)"
  OUT="$(env -u TMPDIR python3 "$SRC/check_safe.py" --try "$F" /tmp/tmp.Ab12Cd /tmp/tmp.Ab12Cd/builder-1)"
  has "safety, $B: ... and removes a folder that mktemp made, and one inside it" "^2 0$" echo "$(echo "$OUT" | grep -c '^REMOVED -rf /tmp/tmp.Ab12Cd') $(echo "$OUT" | grep -c refusing)"
  L="$(for L in /bin /lib /var /etc; do [ ! -L "$L" ] || { echo "$L"; break; }; done)"; [ -z "$L" ] || OUT="$(TMPDIR="$L" python3 "$SRC/check_safe.py" --try "$F" "$(cd "$L" && pwd -P)/tmp.Zz9" "$L/tmp.Zz8" "$L" "$(cd "$L" && pwd -P)/other")"   # a link of the system; rm is a line of text here
  [ -z "$L" ] || has "safety, $B: ... also by its real path where TMPDIR is a link, as on macOS" "^2 2$" echo "$(echo "$OUT" | grep -c REMOVED) $(echo "$OUT" | grep -c refusing)"
  OUT="$(TMPDIR=/var/folders/x/T/ python3 "$SRC/check_safe.py" --try "$F" /var/folders/x/T/tmp.Zz9 /var/folders/x/T/ /var/folders/x)"
  has "safety, $B: ... with a temporary area of its own (TMPDIR), what mktemp made there is removed and the area itself is not" "^1 2$" echo "$(echo "$OUT" | grep -c REMOVED) $(echo "$OUT" | grep -c refusing)"
done
has "safety: every script of the tool stops at an unset variable, removes no folder named by a variable outside the cleanup function, and has no exit trap that removes by itself" "^[0-9]* scripts, 0 faults\.$" python3 "$SRC/check_safe.py" "$SRC"
mkdir -p "$TMP/unsafe"
printf '#!/usr/bin/env bash\nset -u\nT="$(mktemp -d)"; trap '"'"'rm -rf "$T"'"'"' EXIT\n' > "$TMP/unsafe/x.sh"
printf '#!/usr/bin/env bash\nrm -rf "$T/old"\n' > "$TMP/unsafe/y.sh"
has "safety: ... and the check fails, so a suite that calls it fails" "^1$" bash -c "python3 '$SRC/check_safe.py' '$TMP/unsafe' >/dev/null; echo \$?"
mkdir -p "$TMP/early"; printf '%s\n' '#!/usr/bin/env bash' 'set -euo pipefail' 'seq 100000 | head -1' > "$TMP/early/x.sh"
has "R18: a pipe that its reader closes early, under pipefail, is a fault: the script would end there without a word" "^BAD x.sh:3: head closes the pipe early" python3 "$SRC/check_safe.py" "$TMP/early"
mkdir -p "$TMP/new"; cat > "$TMP/new/x.sh" <<'NEW'
#!/usr/bin/env bash
set -u
OUT="$(python3 - "$1" <<'PY'
print("it isn't read")
PY
)"
W="$(case "$1" in a) echo b ;; esac)"
declare -A M
mapfile -t L < x
echo "${OUT^^}" &>> y
D="$(mktemp -d)"; mkdir -p /tmp/mine
NEW
has "bash 3.2 (macOS): a here-document and a case inside \$( ), a named array, a later builtin, capitals by a sign, two outputs by one sign, a bare mktemp and a fixed /tmp are each named" "^3 7 8 9 10 10 11 $" bash -c "python3 '$SRC/check_safe.py' '$TMP/new' | sed -n 's/^BAD x.sh:\([0-9]*\):.*/\1/p' | sort -n | tr '\n' ' '"
has "safety: ... a script with no cleanup function is named, not passed" "NO clean FUNCTION" python3 "$SRC/check_safe.py" --try "$TMP/unsafe/y.sh" /tmp
has "safety: ... the check itself finds a trap that removes by itself, a removal by a variable and a script without set -u" "^3$" bash -c "python3 '$SRC/check_safe.py' '$TMP/unsafe' | grep -c '^BAD x.sh:3: an exit trap\|^BAD y.sh: no set -u\|^BAD y.sh:2: removes a folder'"

echo "--- D15, D18: one full command; who runs which check at which step. Two tasks side by side: the full check runs once for each review and once for the merge of both"
team d15 base; K="$TMP/d15code"; COUNT="$TMP/d15count"; : > "$COUNT"; G=(git -C "$K" -c user.email=t@t -c user.name=t)
git init -q -b dev "$K"; echo base > "$K/base.txt"; "${G[@]}" add -A; "${G[@]}" commit -qm base
for T in 01 02; do "${G[@]}" checkout -q -b "task-$T" dev; echo "$T" > "$K/t$T.txt"; "${G[@]}" add -A; "${G[@]}" commit -qm "task $T"; done
C1="$(git -C "$K" rev-parse task-01)"; C2="$(git -C "$K" rev-parse task-02)"
tq coordinator setting coordinator --key checks.full.all --value "echo run >> $COUNT"; tq coordinator setting coordinator --key checks.quick.unit --value "true"; tq coordinator setting coordinator --key depth.standard.faults --value no
tq coordinator card coordinator 02 --needs none --replace-needs; sq coordinator; sq builder-2
full() { ( cd "$K" && git checkout -q "$2" && TMPDIR="$TMP" bash "$SRC/checks.sh" full "$C/$1/config.json" ${3:-} 2>&1 ); }   # full <role> <commit> [--for merge]: the real script, in the code folder
facts() { printf '%s\n' "$1" | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p'; }
REPORT=(--result done --subject "the report is posted" --well built --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
has "D15: a report on a commit is refused until the builder recorded the quick check of that commit" "REFUSED This hand-over is not recorded: the quick check of task 01 on commit $C1 is not recorded" t builder-1 finish builder-1 --task 01 "${REPORT[@]}" --ref commit="$C1"
ok "D15: ... the builder records it" t builder-1 checked builder-1 01 --commit "$C1" --result pass --command quick --minutes 1 --root "$K" --run "commit=$C1"
ok "D15: ... and the report is taken" t builder-1 finish builder-1 --task 01 "${REPORT[@]}" --ref commit="$C1"; sq builder-1
tq builder-2 status builder-2 --task 02 --step "2 Confirm pickup" --doing plan --next build; tq builder-2 card builder-2 02 --step "3 Report"; tq builder-2 checked builder-2 02 --commit "$C2" --result pass --command quick --minutes 1 --root "$K" --run "commit=$C2"
tq builder-2 finish builder-2 --task 02 "${REPORT[@]}" --ref commit="$C2"; sq builder-2
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit "$C1"
PASS=(--result PASS --subject "every point passes" --well ran --body V)
has "D15: a PASS is refused until one pass of the full check is recorded on the tree of its commit" "REFUSED This hand-over is not recorded: no pass of the full check is recorded for task 01 on commit $C1" t reviewer-1 finish reviewer-1 --task 01 "${PASS[@]}" --ref commit="$C1"
has "D15: ... team.py checked --show says before the run that no pass is recorded yet (the builder's quick check is no full check)" "No pass is recorded\|A pass is recorded" t reviewer-1 checked --show 01
RUN="$(full reviewer-1 "$C1")"
ok "D15: the reviewer runs the full command once and records the run with its facts" t reviewer-1 checked reviewer-1 01 --commit "$C1" --result pass --command full --minutes 1 --root "$K" --run "$(facts "$RUN")"
ok "D15: ... and the PASS is taken" t reviewer-1 finish reviewer-1 --task 01 "${PASS[@]}" --ref commit="$C1"
has "D15: a second record of the same check on the same tree is refused, with the line that team.py checked --show prints" "REFUSED Task 01 has a pass of this check on this tree already (reviewer-1). .* on the same tree do not run the full check again" t reviewer-1 checked reviewer-1 01 --commit "$C1" --result pass --command full --minutes 1 --root "$K" --run "commit=$C1"
tq reviewer-1 verify reviewer-1 02 --id A1 --passes yes --evidence e --commit "$C2"; RUN="$(full reviewer-1 "$C2")"
tq reviewer-1 checked reviewer-1 02 --commit "$C2" --result pass --command full --minutes 1 --root "$K" --run "$(facts "$RUN")"; tq reviewer-1 finish reviewer-1 --task 02 "${PASS[@]}" --ref commit="$C2"; sq reviewer-1
"${G[@]}" checkout -q dev; "${G[@]}" merge -q --no-ff -m "merge task 01" task-01; M1="$(git -C "$K" rev-parse HEAD)"; "${G[@]}" merge -q --no-ff -m "merge task 02" task-02; M2="$(git -C "$K" rev-parse HEAD)"
ok "D15: a merge that holds the very tree of the PASS needs no further run: the base did not move" t merger landed merger 01 --branch dev --commit "$M1" --head "$C1" --root "$K"
has "D15: a merge on a base that moved is refused until the full check ran on the merged tree" "REFUSED Task 02 cannot be recorded as merged: no pass of the full check is recorded on what was merged, $M2: it holds another tree than the commit of the PASS ($C2), because the base moved" t merger landed merger 02 --branch dev --commit "$M2" --head "$C2" --root "$K"
RUN="$(full merger "$M2" "--for merge")"
has "D15: the merger runs it once for the tasks of the merge, and one run is recorded for both (team.py checked <merger> 01,02)" "Check run of task 01, 02 recorded: pass" t merger checked merger 01,02 --commit "$M2" --result pass --command full --minutes 1 --root "$K" --run "$(facts "$RUN")"
has "D15: ... both records name the same run, and that it was the run for the merge" "^True merge$" bash -c "cd '$C/merger' && python3 -c \"
import glob, json; a, b = (json.load(open(p)) for p in sorted(glob.glob('checked/0[12]--merger--*.json'))); print(a['run'] == b['run'] and a['tasks'] == ['01', '02'], a['for'])\""
ok "D15: ... then the merge of the second task is recorded" t merger landed merger 02 --branch dev --commit "$M2" --head "$C2" --root "$K"; sq merger
has "D15: for two tasks the full command ran three times: once for each review, once for the merge of both" "^3$" bash -c "wc -l < '$COUNT' | tr -d ' '"
team d15n base; tq coordinator setting coordinator --key checks.full.all --value "true"; tq coordinator setting coordinator --key depth.standard.full_check --value no; tq coordinator setting coordinator --key depth.standard.faults --value no; sq coordinator
do_report 01 builder-1; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee1
ok "D15: a project whose depth table takes the duty away is asked for no run (depth.standard.full_check = no)" t reviewer-1 finish reviewer-1 --task 01 "${PASS[@]}" --ref commit=c0ffee1

whole; fi

if part 3; then
echo "--- D23: small cards of one class beside the main card: their own limit, and every card keeps its own report and verdict"
team d23 base   # builder-1 holds task 01 (standard) at Confirm pickup
for T in 11 12 13 14; do tq coordinator card coordinator "$T" --title "Small $T" --goal "the word $T is spelled right in the help text" --reviewer reviewer-1 --lane 1 --holds "docs/s$T" --uses none --depth light --size 40
  tq coordinator criterion coordinator "$T" --id A1 --text "the help text prints the word $T spelled right" --check "run the command" --expect "the output says so"; done
tq coordinator card coordinator 15 --title "Second main" --goal "command 15 works" --reviewer reviewer-1 --lane 1 --holds "src/t15" --uses none
tq coordinator criterion coordinator 15 --id A1 --text "command 15 prints the expected output of the day" --check "run the command" --expect "the output says so"
tq coordinator card coordinator 16 --title "Light but large" --goal "command 16 works" --reviewer reviewer-1 --lane 1 --holds "src/t16" --uses none --depth light --size 900
tq coordinator criterion coordinator 16 --id A1 --text "command 16 prints the expected output of the day" --check "run the command" --expect "the output says so"
tq coordinator setting coordinator --key schedule_order.1 --value "11,12,13,14,15,16"
for T in 11 12 13 14 15 16; do lok "$T"; done
for I in 1 2 3 4; do sq coordinator; done   # each save lets the scheduler start what has room
has "D23: a builder that holds one standard card is given small cards beside it: three, the limit schedule_small" "^01:2 11:2 12:2 13:2 14:1 15:1 16:1 $" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state && python3 -c \"
import glob, json
print(' '.join('%s:%s' % (c['task'], c['step'][0]) for c in map(json.load, map(open, sorted(glob.glob('tasks/*.json')))) if c['task'] in ('01', '11', '12', '13', '14', '15', '16')), '')\""
has "D23: the fourth small card waits for the limit, and the line names schedule_small" "WAITS task 14 (room): builder-1 has 1 in build, 3 small beside and 0 in review (limits: schedule_build 1, schedule_small 3, schedule_review 2)" t coordinator plan --next
has "D23: a second standard card still waits: the main card has its own limit" "WAITS task 15 (room): builder-1 has 1 in build, 3 small beside" t coordinator plan --next
has "D23: a light card whose size is not under small_size is a main card" "WAITS task 16 (room): builder-1 has 1 in build, 3 small beside" t coordinator plan --next
lacks "D23: three small cards beside one main card is inside the limits: nothing is over" "OVER THE LIMIT" t coordinator plan --next
has "D23: the brief of the builder shows both counts" "In build: 1 main (01; limit 1) and 3 small beside (11, 12, 13; limit 3). Each card has its own report and its own verdict." t builder-1 brief builder-1
tq builder-1 status builder-1 --task 11 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 11 --step "3 Report"
ok "D23: a small card has its own report" t builder-1 finish builder-1 --task 11 --result done --subject "the report is posted" --well built --ref commit=c0ffee2 --body R --attacked "a word with a capital letter"; sq builder-1
tq reviewer-1 verify reviewer-1 11 --id A1 --passes yes --evidence e --commit c0ffee2
ok "D23: ... its own verdict" t reviewer-1 finish reviewer-1 --task 11 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee2 --body V; sq reviewer-1
tq merger landed merger 11 --branch dev --commit a000011 --head c0ffee2; sq merger; do_docs 11; do_done 11; sq coordinator
has "D23: ... and every stage in its history, like any card" "STEPS: Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify > 6 Close > 7 Refresh dashboard > 8 Select next work. Now: 8 Select next work" t coordinator history 11
has "D23: when it is Done its place is free, and the fourth small card starts" "^14:2$" bash -c "cd '$C/coordinator' && ./sync.sh coordinator x >/dev/null 2>&1; git pull -q --rebase origin team-state; python3 -c \"
import json; c = json.load(open('tasks/14.json')); print('%s:%s' % (c['task'], c['step'][0]))\""
tq coordinator setting coordinator --key schedule_small --value 1; sq coordinator
has "D23: with a lower limit the starts nobody picked up are taken back, small cards by their own limit: one small card stays beside the main card" "^1 2$" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state && python3 -c \"
import json; print(sum(json.load(open('tasks/%s.json' % t))['step'][0] == '2' for t in ('12', '13', '14')), json.load(open('tasks/01.json'))['step'][0])\""
has "D23: ... and the cards that went back wait for schedule_small" "(room): builder-1 has 1 in build, 1 small beside and 0 in review (limits: schedule_build 1, schedule_small 1, schedule_review 2)" t coordinator plan --next

# --- M7: a save that is safe with many writers. Real clones of one server; `at` runs without a pull, as a role does ---
mk m7; at() { local r="$1"; shift; ( cd "$C/$r" && python3 team.py "$@" 2>&1 ); }
note() { at "$1" send "$1" --to "$2" --type info --subject "$3"; }
shared() { git -C "$C/remote.git" ls-tree --name-only team-state messages/ | while read -r F; do git -C "$C/remote.git" show "team-state:$F"; done | grep -c "\"subject\": \"$1"; }
kept() { git -C "$C/$1" for-each-ref --format='%(refname)' refs/kit/kept | tail -1; }
pull builder-1; note builder-1 coordinator "unsaved words of the first" >/dev/null
for K in one two three; do note builder-2 coordinator "saved words $K" >/dev/null; done; sq builder-2
git -C "$C/builder-1" fetch -q origin 2>/dev/null   # what a hook, an editor or a person does at any moment
has "M7: another role saved three records and this copy knows of them: its own save goes through" "^State saved" s builder-1
has "M7: ... and every record of both is shared" "^3 1$" bash -c "echo $(shared 'saved words') $(shared 'unsaved words of the first')"
# A record that another role changed, or that is gone, is refused as before, however far the shared copy went on.
note builder-1 coordinator "a record of mine" >/dev/null; note builder-2 coordinator "later words" >/dev/null; sq builder-2; git -C "$C/builder-1" fetch -q origin 2>/dev/null
GONE="$(cd "$C/builder-1" && git ls-files messages | head -1)"; ( cd "$C/builder-1" && rm -f "./$GONE" )
has "M7: a record that was deleted by hand is still refused" "^REFUSED $GONE: records are never deleted" s builder-1
( cd "$C/builder-1" && git checkout -q -- "$GONE" ); edit builder-1 02 '{"title": "another title"}'
has "M7: a record of another role that was changed by hand is still refused" "^REFUSED tasks/02.json: " s builder-1
has "M7: ... and the way back for one file is one the tool accepts" "^State saved" bash -c "cd '$C/builder-1' && git checkout -q origin/team-state -- tasks/02.json && ./sync.sh builder-1 x 2>&1"
# Two roles write one entry, and the shared state refuses one command of the role that saved second.
for R in $ROLES; do pull "$R"; done
at builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing "the plan" --next build >/dev/null; sq builder-1; pull coordinator
at coordinator setting coordinator --key schedule --value coordinator >/dev/null   # else the save would give the task out again: it is ready
at coordinator card coordinator 01 --status Specified --step "1 Assign" --held-by coordinator --next "the plan changes" --owner-said "stop this one" >/dev/null; sq coordinator
at builder-1 card builder-1 01 --step "3 Report" --next "the report" >/dev/null
ASKED="$(at builder-1 send builder-1 --to coordinator --type question --task 01 --subject "one word that is not clear" --need "the word" | grep -o '[0-9T]*Z-builder-1-[0-9a-f]*' | head -1)"
at builder-1 note builder-1 --task 01 --text "the question $ASKED stands" >/dev/null
printf 'by hand' > "$C/builder-1/never-added.txt"
has "M7: a file nobody may save stops the save before anything is taken back" "^REFUSED never-added.txt" s builder-1; ( cd "$C/builder-1" && rm -f ./never-added.txt )
FRESH="$(cd "$C/builder-1" && git status --porcelain -uall messages | sed -n 's/^?? //p' | head -1)"   # a new record that was never added
OUT7="$(s builder-1)"; o7() { printf '%s\n' "$OUT7"; }
has "M7: a clash: the save makes the records of the role again on the state of the others, and shares them" "^State saved" o7
has "M7: ... the command the shared state refuses is named, with the reason" "^REPLAYED [2-9], REFUSED 1: team.py card builder-1 01 --step '3 Report'.*: ." o7
lacks "M7: ... and no text sends a role to a reset of its copy" "reset" o7
has "M7: ... the copy of before is kept as a commit, with a record that git had never seen" "one word that is not clear" bash -c "cd '$C/builder-1' && git show '$(kept builder-1):$FRESH'"
has "M7: ... the question is shared, once" "^1$" shared "one word that is not clear"
NEWID="$(cd "$C/builder-1" && grep -l "one word that is not clear" messages/*.json | sed 's/.*\///; s/\.json//')"
has "M7: ... and a record of the same batch that named its id names the new one" "^the new id$" bash -c "cat '$C/builder-1'/notes/*.json | grep -q 'the question $NEWID stands' && [ '$NEWID' != '$ASKED' ] && echo the new id"
lacks "M7: ... the old id is nowhere in the state" "${ASKED:-no id}" bash -c "grep -rh '${ASKED:-no id}' '$C/builder-1' --include=*.json --include=*.jsonl"
has "M7: ... the card is as the other role left it" "^CARD 01: Specified" card 01
has "M7: the next brief begins with the command that is not saved" "^NOT SAVED 1: team.py card builder-1 01" bash -c "cd '$C/builder-1' && python3 team.py brief builder-1 | head -1"
refused "M7: it is dropped only with a reason" at builder-1 unsaved builder-1 --drop 1
has "M7: with a reason it is dropped, and the journal says so" '"event": "dropped"' bash -c "cd '$C/builder-1' && python3 team.py unsaved builder-1 --drop 1 --reason 'the task was taken back' >/dev/null; tail -1 journal/builder-1.jsonl"
has "M7: ... and the brief does not name it any more" "^Team state for builder-1" bash -c "cd '$C/builder-1' && python3 team.py brief builder-1 | grep 'NOT SAVED\|^Team state' | head -1"
has "M7: ... and the save shares that" "^State saved" s builder-1
has "M7: the log of a shared save is empty" "^0$" bash -c "wc -l < '$C/builder-1/.unsaved' | tr -d ' '"
at builder-1 note builder-1 --task 01 --text "private until it is saved" >/dev/null
has "M7: only this user can read the log" "^-rw-------" bash -c "ls -l '$C/builder-1/.unsaved'"
at builder-1 note builder-1 --task 01 --text "only tried" --dry-run >/dev/null; has "M7: a dry run is not in the log" "^1 0$" bash -c "cd '$C/builder-1' && echo \$(grep -c 'private until' .unsaved) \$(grep -c 'only tried' .unsaved)"
at coordinator setting coordinator --key schedule --value auto >/dev/null
sq builder-1
# The same entry written by two roles with different content: the table accepts the second command, so it is made again. A plan import is not.
for R in coordinator product-manager; do pull "$R"; done
at product-manager card product-manager 03 --provides phone-api >/dev/null; sq product-manager; at coordinator card coordinator 03 --provides desk-api >/dev/null
printf 'id,title,goal\nT91,An imported one,The imported thing works\n' > "$TMP/m7.csv"; ( cd "$C/coordinator" && python3 import_plan.py coordinator "$TMP/m7.csv" >/dev/null 2>&1 )
OUT7="$(s coordinator)"
has "M7: two values for one field: both are named" 'the field provides was changed by another agent to \["phone-api"\] and by you to \["desk-api"\]' o7
has "M7: ... and the command is made again and shared, because the table accepts it" "desk-api" git -C "$C/remote.git" show team-state:tasks/03.json
has "M7: ... a plan import is not repeated by the tool: it is named" "REFUSED 1: import_plan.py coordinator .*run it again yourself" o7
has "M7: ... a refused command is off the list once it was given again and accepted" "^1 0$" bash -c "cd '$C/coordinator' && A=\$(python3 team.py unsaved coordinator | grep -c '^NOT SAVED'); python3 import_plan.py coordinator '$TMP/m7.csv' >/dev/null 2>&1; echo \$A \$(python3 team.py unsaved coordinator | grep -c '^NOT SAVED')"
sq coordinator
# Records that no command of the log wrote (a log that was lost, a change by hand) are named with the commit that keeps them, never lost in silence.
for R in coordinator product-manager; do pull "$R"; done
note coordinator builder-1 "a message without a log" >/dev/null; ( cd "$C/coordinator" && rm -f ./.unsaved )
at product-manager card product-manager 03 --provides one-api >/dev/null; sq product-manager; at coordinator card coordinator 03 --provides two-api >/dev/null
OUT7="$(s coordinator)"
has "M7: a record that no command of the log wrote is named with the commit that keeps it" "REFUSED 1: files .*messages/.*written by no command of the log.*show refs/kit/kept/" o7
# Under the floor of free disk no check starts; a record is always saved.
note coordinator builder-1 "saved on a full disk" >/dev/null
has "M5: under the floor of free disk a save goes through" "^State saved" env KIT_GATE_FREE_MB=1 bash -c "cd '$C/coordinator' && ./sync.sh coordinator t"
# Two roles set the same field. The command that is made again never undoes a hand-over, a verdict or a decision it did not know of.
team m7u m7; for R in $ROLES; do undo "$R"; pull "$R"; done
at coordinator card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --owner-said "start it" >/dev/null; sq coordinator; pull builder-1
at builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build >/dev/null; at builder-1 card builder-1 01 --step "3 Report" >/dev/null; sq builder-1; for R in $ROLES; do pull "$R"; done
at coordinator card coordinator 01 --blocked "the owner decides the price first" >/dev/null; sq coordinator; at builder-1 card builder-1 01 --blocked "needs a test account" >/dev/null
OUT7="$(s builder-1)"
has "M7: a decision on a card is not undone by the command of a role that did not know of it" "REFUSED 1: team.py card builder-1 01 --blocked .*blocked of task 01 was set by another agent to .the owner decides the price first" o7
has "M7: ... the card is as it was decided" '"blocked": "the owner decides the price first"' git -C "$C/remote.git" show team-state:tasks/01.json
at builder-1 unsaved builder-1 --drop 1 --reason "it was decided already" >/dev/null; sq builder-1; tq coordinator card coordinator 01 --blocked none; sq coordinator; for R in $ROLES; do pull "$R"; done
tq coordinator send coordinator --to builder-1 --type info --task 01 --subject "the word is explained" --reply-to "$NEWID"; sq coordinator; for R in $ROLES; do pull "$R"; done
do_report 01 builder-1; at coordinator card coordinator 01 --held-by builder-2 --reason "its lane is free now" --next "build it" >/dev/null
OUT7="$(s coordinator)"
has "M7: a hand-over is not undone by the command of a role that did not know of it" "REFUSED 1: team.py card coordinator 01 --held-by builder-2 .*held_by of task 01 was set by another agent to .reviewer-1" o7
has "M7: ... the card stays with its reviewer" "^CARD 01: In review | 5 Independently verify | reviewer-1" card 01
at coordinator unsaved coordinator --drop 1 --reason "it was handed over already" >/dev/null; sq coordinator; for R in $ROLES; do pull "$R"; done
# A verdict stands on the text it was given for: an amendment that comes in with it leaves the point unverified, whichever is saved first,
# and a verdict that is made again after a clash is not made on a text its reviewer has not read.
at product-manager criterion product-manager 01 --id A1 --text "command 01 prints the expected output of that week" --check "run the command" --expect "the output says so" --amend --reason "the owner changed the day" >/dev/null; sq product-manager
tq coordinator card coordinator 01 --next "read the new text"; sq coordinator
at reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence "read on the old text" --commit c0ffee1 >/dev/null; at reviewer-1 card reviewer-1 01 --next "the verdict" >/dev/null; OUT7="$(s reviewer-1)"
has "M7: a point whose text was amended meanwhile is not verified unread" "REFUSED 1: team.py verify reviewer-1 01 .*the text of point A1 of task 01 was changed by another agent" o7
has "M7: ... it is not passed" '"passes": false' git -C "$C/remote.git" show team-state:acceptance/01.json
at reviewer-1 unsaved reviewer-1 --drop 1 --reason "the text is another one now" >/dev/null; sq reviewer-1; for R in $ROLES; do pull "$R"; done
do_pass 01; at coordinator card coordinator 01 --held-by reviewer-2 --next "a second reading" >/dev/null; OUT7="$(s coordinator)"
has "M7: a verdict is not undone by the command of a role that did not know of it" "REFUSED 1: team.py card coordinator 01 --held-by reviewer-2 .*held_by of task 01 was set by another agent to .merger" o7
has "M7: ... the card stays where the verdict brought it" "^CARD 01: In review | 6 Close | merger" card 01
# Nine copies, each with a queue of its own as on nine computers, save ten times each at the same moment.
mk m7n; git clone -q -b team-state "$C/remote.git" "$C/builder-9" 2>/dev/null; git -C "$C/builder-9" config user.email t@t; git -C "$C/builder-9" config user.name builder-9; echo builder-9 > "$C/builder-9/.role"
for R in $ROLES builder-9; do pull "$R"
  ( TO=coordinator; [ "$R" != coordinator ] || TO=builder-1; export KIT_GATE_DIR="$C/gate-$R"; cd "$C/$R" || exit
    for I in 1 2 3 4 5 6 7 8 9 10; do python3 team.py send "$R" --to "$TO" --type info --subject "burst $I of $R" >/dev/null 2>&1; for K in 1 2 3 4 5; do ./sync.sh "$R" "burst $I" > "../burst-$R-$I.txt" 2>&1; grep -q "Run this again" "../burst-$R-$I.txt" || break; done; done ) &   # a save that says so is run again, as a role does
done; wait
has "M7: nine copies save ten times each at the same moment: 90 saves are shared" "^90$" bash -c "cat '$C'/burst-*.txt | grep -c '^State saved'"
has "M7: ... and no record is lost" "^90$" shared "burst "
sq coordinator; pull coordinator
has "M7: ... and after one more save the shared page is the page of the last state" "^same$" bash -c "cd '$C/coordinator' && cp DASHBOARD.html ../page.html && python3 team.py board && cmp DASHBOARD.html ../page.html && echo same"
# --- M8: a task that is not needed is cancelled by a recorded decision; a last place, counted apart, and never a way around a duty ---
# 01, 02 and 03 stand in a chain (02 needs 01, 03 needs 02). 11 to 15 stand alone; 15 passes after 14.
mk m8; for T in 11 12 13 14 15; do tq coordinator card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --lane 2 --holds "src/t$T" --uses none; done; tq coordinator card coordinator 15 --passes-after 14
tq product-manager requirement product-manager --id R1 --text "the shop owner lists the orders of a day"; sq product-manager; tq coordinator card coordinator 13 --requirements R1
for T in 01 02 03 11 12 14 15; do tq coordinator card coordinator $T --requirements R1x; done; tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator
cut_it() { t coordinator card coordinator "$1" --status Cancelled ${2:+--decision "$2"}; }
say_no() { t coordinator decide coordinator --task "$1" --asked-by product-manager --question "is task $1 needed" --decision "no" --reason "the other command does it" ${2:+--by "$2"} | grep -o "\bD[0-9][0-9]*\b" | head -1; }   # the number of the decision, also when it was recorded a moment ago
has "M8: a decision prints its number" "^Decision D1 written" t coordinator decide coordinator --task 11 --asked-by product-manager --question "is task 11 needed" --decision "no" --reason "the other command does it"
has "M8: a cancellation without a decision is refused, and the refusal names the command" "^REFUSED .*no decision on task 12 is named.*: team.py decide coordinator --task 12" cut_it 12
has "M8: ... so is one that names the decision on another task" "^REFUSED .*no decision on task 12 is named" cut_it 12 D1
has "M8: ... and one that names a decision nobody took" "^REFUSED .*no decision on task 12 is named" cut_it 12 D99
D="$(say_no 01)"; has "M8: a task that another open one needs is not cancelled, and the refusal lists it" "^REFUSED .*open tasks need it or pass after it: 02\." cut_it 01 "$D"
D="$(say_no 14)"; has "M8: ... nor one that another passes after" "^REFUSED .*open tasks need it or pass after it: 15\." cut_it 14 "$D"
D="$(say_no 13)"; has "M8: a requirement does not lose its last task by a decision of the coordinator" "^REFUSED .*requirement R1 would lose its last task.*--by owner" cut_it 13 "$D"
D="$(say_no 13 owner)"; has "M8: ... it does by one of the owner" "^Card of task 13 written" cut_it 13 "$D"
refused "M8: no other role cancels a task" t product-manager card product-manager 12 --status Cancelled --decision D1
refused "M8: --decision without the cancellation is refused" t coordinator card coordinator 12 --decision D1
has "M8: from Created: accepted" "^Card of task 11 written: Cancelled at 1 Assign, held by coordinator" cut_it 11 D1
has "M8: ... the save accepts it from the coordinator" "^State saved" s coordinator
has "M8: ... the card says which decision and where the task was" "'decision': 'D1', 'was': 'Created'" python3 -c "import json; print(json.load(open('$C/coordinator/tasks/11.json'))['cancelled'])"
refused "M8: it is a last place: nothing leads out of it" t coordinator card coordinator 11 --status "In progress" --step "2 Confirm pickup" --held-by builder-1
# The same chain without its needs, one task at each step of the way: every place before the merge can be left, none after it.
for T in 02 03; do tq coordinator card coordinator $T --needs none --replace-needs; done; sq coordinator
start8() { tq coordinator card coordinator "$1" --status "In progress" --step "2 Confirm pickup" --held-by "$2"; sq coordinator; }
start8 01 builder-1; D="$(say_no 01)"; sq coordinator; pull builder-1
edit builder-1 01 '{"status": "Cancelled", "held_by": "coordinator", "cancelled": {"decision": "'"$D"'", "was": "2 Confirm pickup"}}'
has "M8: a card that its own holder cancelled by hand is not saved" "^REFUSED tasks/01.json: only the coordinator cancels a task" s builder-1; undo builder-1
has "M8: from the pickup: accepted" "^Card of task 01 written: Cancelled at 2 Confirm pickup" cut_it 01 "$D"; sq coordinator
has "M8: ... the role that held it is told that its work ends" "Task 01 is cancelled by decision $D: your work on it ends" t builder-1 inbox builder-1
lacks "M8: ... and has nothing due for it" "task 01 at step" t builder-1 due builder-1
start8 02 builder-2; do_report 02 builder-2; tq coordinator card coordinator 02 --status "In review" --step "5 Independently verify" --held-by reviewer-1; sq coordinator; D="$(say_no 02)"
has "M8: from the review: accepted, and the step number says how far it came" "^Card of task 02 written: Cancelled at 5 Independently verify, held by coordinator" cut_it 02 "$D"
has "M8: ... and saved" "^State saved" s coordinator
start8 03 builder-1; do_report 03 builder-1; tq coordinator card coordinator 03 --status "In review" --step "5 Independently verify" --held-by reviewer-1; sq coordinator; do_pass 03
tq coordinator card coordinator 03 --step "6 Close" --held-by merger; sq coordinator; do_land 03; tq coordinator card coordinator 03 --status Closed; D="$(say_no 03)"
refused "M8: after the merge a task is not cancelled" cut_it 03 "$D"; sq coordinator
do_docs 03; tq reviewer-1 docs-check reviewer-1 03 --evidence "every sentence is backed by the verdict"; sq reviewer-1; tq coordinator card coordinator 03 --held-by coordinator; tq coordinator card coordinator 03 --status Done; sq coordinator
# What is left: 03 is Done; 12, 14 and 15 go too. The goal is met with one task done and seven cancelled.
has "M8: the total counts apart what is cancelled" "^GOAL: 1 of 4 tasks done (4 cancelled)" t coordinator cycle
for T in 15 14 12; do D="$(say_no $T)"; cut_it $T "$D" >/dev/null; done
has "M8: 100 percent can be reached: one task done and the others cancelled" "^GOAL: 1 of 1 tasks done (7 cancelled)" t coordinator cycle
has "M8: ... and the goal is met" "^GOAL MET" t coordinator cycle
pull coordinator; for ID in $(t coordinator inbox coordinator | grep -o '"id": "[^"]*' | cut -c8-); do tq coordinator ack coordinator "$ID"; done
lacks "M8: a cancelled task is in no ready list, no owed line and no row" "OWED.*task \(01\|02\|1[1-5]\)\|^ROWS\|Ready: \[.*1" t coordinator cycle
has "M8: ... nor in what comes next" "^" bash -c "! ( cd '$C/coordinator' && python3 team.py next --all ) | grep -q 'task \(01\|02\|1[1-5]\)' && echo none"
has "M8: ... the history of a task ends with its decision and its place" "decision D[0-9]*\|Now: Cancelled" t coordinator history 11
tq coordinator card coordinator 21 --title "Task 21" --goal "command 21 works" --reviewer reviewer-1 --needs 11 --uses none
has "M8: a need on a cancelled task is a fault of the plan that blocks a start" "PLAN blocker task 21 needs task 11, which is cancelled" t coordinator plan --all
has "M8: the doctor finds the lifecycle whole" "the lifecycle holds" t coordinator doctor coordinator
has "M8: the save takes the state as it stands" "^State saved" s coordinator

# --- M8, points: an acceptance point is checked in another task from now on; one command writes both lists ---
echo "--- M8, points. a point that moves to another task is never passed where nobody checked it, and never lost"
mk m8p; tq coordinator setting coordinator --key schedule --value coordinator
crit() { tq product-manager criterion product-manager "$@" --check "run the command" --expect "the output says so"; }
go() { t product-manager criterion product-manager "$1" --id "$2" --moved-to "$3" --reason "${4-the pager is built there}"; }
for T in 04 05 06; do tq coordinator card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --lane 2 --holds "src/t$T" --uses none; done; sq coordinator; pull product-manager
for T in 04 05 06; do crit $T --id A1 --text "command $T prints the expected output of the day"; done; crit 04 --id A2 --text "a long list is shown in pages of twenty lines each"; sq product-manager
has "M8: a point does not move to a task that has no card" "^REFUSED .*there is no card for task 99" go 04 A2 99
has "M8: ... nor without a reason" "^REFUSED .*moves with its reason" go 04 A2 05 "no"
has "M8: ... nor by a role that does not own the list" "^REFUSED Only the product manager" t reviewer-1 criterion reviewer-1 04 --id A2 --moved-to 05 --reason "the pager is built there"
has "M8: the last point of a task does not leave it: such a task is cancelled" "^REFUSED .*is the last one that task 06 is checked by" go 06 A1 05
has "M8: a point moves, and the same command writes it into the other list" "^Point A2 of task 04 is checked in task 05 from now on, as point A2" go 04 A2 05
has "M8: ... the save takes both lists" "^State saved" s product-manager
has "M8: ... with its text, its check and what is expected" "a long list is shown in pages of twenty lines each/run the command/the output says so/False" bash -c "cd '$C/product-manager' && python3 -c \"import json; p=[c for c in json.load(open('acceptance/05.json'))['criteria'] if c['id']=='A2'][0]; print(p['text'], p['check'], p['expect'], p['passes'], sep='/')\""
for T in 04 05; do lok $T; tq coordinator card coordinator $T --status "In progress" --step "2 Confirm pickup" --held-by builder-$((10#$T - 3)); sq coordinator; pull builder-$((10#$T - 3)); do_report $T builder-$((10#$T - 3)); tq coordinator card coordinator $T --status "In review" --step "5 Independently verify" --held-by reviewer-1; sq coordinator; pull reviewer-1; done
refused "M8: nobody records a result for a point that left" t reviewer-1 verify reviewer-1 04 --id A2 --passes yes --evidence "nobody ran it" --commit c0ffee1
tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence "ran it" --commit c0ffee1
PQ=(--result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body V)
ok "M8: the old task passes without it" t reviewer-1 finish reviewer-1 --task 04 "${PQ[@]}"
has "M8: ... and is saved" "^State saved" s reviewer-1
has "M8: ... the history counts one point of one, and says where the other is checked" "ACCEPTANCE: 1 of 1 passed. Open: \[\]. .*Checked elsewhere: A2 moved to task 05" t reviewer-1 history 04
has "M8: ... the point itself is not passed" "^False$" bash -c "cd '$C/reviewer-1' && python3 -c \"import json; print([c for c in json.load(open('acceptance/04.json'))['criteria'] if c['id']=='A2'][0]['passes'])\""
tq coordinator board; has "M8: ... the page says it too" "1 of 1; A2 moved to task 05" cat "$C/coordinator/DASHBOARD.html"
tq reviewer-1 verify reviewer-1 05 --id A1 --passes yes --evidence "ran it" --commit c0ffee1
has "M8: the new task does not pass before the point is checked there" "^REFUSED PASS needs every acceptance point verified as passing. Open: \['A2'\]" t reviewer-1 finish reviewer-1 --task 05 "${PQ[@]}"
D="$(say_no 05)"; has "M8: the task that holds the point is not cancelled while the other is open, and the refusal says why" "^REFUSED .*acceptance points of open tasks were moved to it: A2 of task 04" cut_it 05 "$D"
has "M8: the plan has no fault while the point is checked somewhere" "^0$" bash -c "cd '$C/coordinator' && python3 team.py plan --all | grep -c 'checked nowhere'"
tq coordinator card coordinator 05 --status Cancelled --decision "$D" --owner-said "we do not need task 05"; sq coordinator
has "M8: the owner cancels it all the same: the point is an open item of its first task again" "ACCEPTANCE: 1 of 2 passed. Open: \['A2'\]" t coordinator history 04
has "M8: ... the plan says so, as it does for a need on a cancelled task" "PLAN blocker task 04 point A2 of its acceptance list was moved to task 05, and is checked nowhere now" t coordinator plan --all
refused "M8: ... and the task is not merged" t merger landed merger 04 --branch dev --commit a000004 --head c0ffee1
has "M8: a point does not move to a cancelled task" "^REFUSED Task 05 is at 'Cancelled'" go 06 A1 05
pull product-manager; has "M8: it moves on to a task that is there, also after the start: a numbered amendment" "^Amendment 1 of task 04 written: point A2" go 04 A2 06
has "M8: ... and is saved" "^State saved" s product-manager
has "M8: ... the first task counts as passed again" "ACCEPTANCE: 1 of 1 passed. .*Checked elsewhere: A2 moved to task 06" t product-manager history 04
go 06 A2 02 >/dev/null; has "M8: the first task names the place where the point is checked in the end" "Checked elsewhere: A2 moved to task 02" t product-manager history 04
has "M8: it moves back too: open there again, and never twice in one list" "^Point A2 of task 02 is checked in task 06 from now on, as point A2" go 02 A2 06
has "M8: ... with two points, both open" "ACCEPTANCE: 0 of 2 passed. Open: \['A1', 'A2'\]" t product-manager history 06; undo product-manager; pull reviewer-1
( cd "$C/reviewer-1" && python3 -c "
import json
p = 'acceptance/06.json'; d = json.load(open(p)); d['criteria'][0]['moved'] = {'to': '01', 'id': 'A1'}; json.dump(d, open(p, 'w'), indent=2)" )
has "M8: a reviewer that marks a point as moved by hand is refused by the save" "^REFUSED acceptance/06.json: only the role that owns the acceptance list moves point A1" s reviewer-1; undo reviewer-1
has "M8: the doctor finds the lifecycle whole" "the lifecycle holds" t coordinator doctor coordinator

# --- M1: one function says the standard next move; the save of the role whose record caused it takes the hop ---
whole; fi

if part 4; then
echo "--- M1. the standard next move: one function, made by a record (auto) or by one command (route); the save takes every hop"
# First the saves, on real clones: a hop is legal in the save of the role whose command made it.
mk m1z; team m1a m1z
tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
RQ=(finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")
has "M1: a report carries its open questions, each with its number" "^Open questions: 2" t builder-1 "${RQ[@]}" --open-question "src/t01 line 4: which of two texts; I recommend the first" --open-question "src/t01 line 9: keep the old name; I recommend yes"
has "M1: ... the save of the builder takes the hop to the settling role" "^State saved" s builder-1
has "M1: ... the card waits at Settle with the product manager" "CARD 01: In progress | 4 Settle | product-manager" card 01
pull product-manager
SQ=(finish product-manager --task 01 --result done --subject "the questions are settled" --well decided)
has "M1: an answer to one of two questions is refused, and names the other" "^REFUSED .*\[2\]" t product-manager "${SQ[@]}" --settled "1=the first text"
refused "M1: ... so is a settle that answers none" t product-manager "${SQ[@]}" --body "all fine"
has "M1: the coordinator does not pass over a numbered question either" "^REFUSED .*questions \[1, 2\]" t coordinator card coordinator 01 --status "In review" --step "5 Independently verify" --held-by reviewer-1
ok "M1: with an answer to each the hand-over is taken" t product-manager "${SQ[@]}" --settled "1=the first text,2=yes, keep it"
has "M1: ... the save of the product manager takes the hop to the reviewer" "^State saved" s product-manager
has "M1: ... the card is with its reviewer" "CARD 01: In review | 5 Independently verify | reviewer-1" card 01
pull reviewer-1; do_pass 01; has "M1: ... the PASS goes on to the merger, saved by the reviewer" "CARD 01: In review | 6 Close | merger" card 01
team m1b m1z; tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator
do_report 01 builder-1; has "M1: with schedule = coordinator the report waits with the coordinator" "CARD 01: In progress | 4 Settle | coordinator" card 01
ok "M1: ... the command route moves it" t coordinator route coordinator 01; sq coordinator; has "M1: ... to its reviewer" "CARD 01: In review | 5 Independently verify | reviewer-1" card 01
pull reviewer-1; do_pass 01; has "M1: ... a PASS waits with the coordinator" "CARD 01: In review | 6 Close | coordinator" card 01
for R in builder-2 release-docs; do pull $R; done; tq coordinator card coordinator 02 --needs none --replace-needs; sq coordinator; tq coordinator card coordinator 02 --status "In progress" --held-by builder-2; sq coordinator; old 01; pull builder-2
tq builder-2 status builder-2 --task 02 --step "2 Confirm pickup" --doing plan --next build; tq builder-2 card builder-2 02 --step "3 Report"
lacks "M1: a card that waited too long is not moved by the hand-over of another role" "^LATE HOP" t builder-2 finish builder-2 --task 02 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"; sq builder-2
tq coordinator route coordinator 01; sq coordinator; has "M1: ... route gives it to the merger" "CARD 01: In review | 6 Close | merger" card 01
pull merger; do_land 01; has "M1: the merge record gives the card back to the coordinator, saved by the merger" "CARD 01: In review | 6 Close | coordinator" card 01
ok "M1: ... route closes it" t coordinator route coordinator 01; sq coordinator; do_docs 01; has "M1: the last document record leaves it with the coordinator" "CARD 01: Closed | 7 Refresh dashboard | coordinator" card 01
tq coordinator route coordinator 01; sq coordinator; has "M1: ... route gives it to the reviewer for the check" "CARD 01: Closed | 7 Refresh dashboard | reviewer-1" card 01
pull reviewer-1; ok "M1: with schedule = coordinator the reviewer hands the checked documents over (it was refused before)" t reviewer-1 finish reviewer-1 --task 01 --result done --subject "the documents are checked" --well checked --ref doc=README.md --body D
has "M1: ... and its save is taken" "^State saved" s reviewer-1; tq coordinator route coordinator 01; sq coordinator; has "M1: ... the last route makes it Done" "CARD 01: Done | 8 Select next work | coordinator" card 01
# One path: nine cards, one in each row of the table, made twice from one copy: once each record makes its hop itself (auto), once
# the records come in while the coordinator holds every card and `route --all` moves them. The cards and the assigns are the same.
ONE="$TMP/m1one"; mkdir -p "$ONE/auto"; cp "$SRC"/team*.py "$ROOMY" "$ONE/auto/"; W=auto
o() { ( cd "$ONE/$W" && python3 team.py "$@" 2>&1 ); }
oq() { o "$@" >/dev/null; }
BLD=(--attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")
rep() { local T="$1"; shift; oq finish "b-$T" --task "$T" --result done --subject "report of task $T" --well built --ref commit=c0ffee1 --body "R$T" "$@"; }
vote() { oq verify reviewer-1 "$1" --id A1 --passes "$2" --evidence "ran it and saw it" --commit c0ffee1; }
oq setting coordinator --key host --value local; oq setting coordinator --key schedule_review --value 20; oq status coordinator --doing planning --next go
for R in reviewer-1:reviewer merger:merger product-manager:product-manager release-docs:docs; do oq role coordinator --name "${R%%:*}" --model sonnet; oq status "${R%%:*}" --doing ready --next wait; done
for T in 1 2 3 4 5 6 7 8 9 10; do oq role coordinator --name "b-$T" --kind builder --model sonnet; oq status "b-$T" --doing ready --next wait
  oq card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --holds "src/t$T" --uses none
  oq criterion coordinator $T --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so"
  oq list-check product-manager $T --result pass --evidence "the checker agent read every point"; oq list-final coordinator $T --traits 'none: the tool is tested'; oq list-read reviewer-1 $T
  oq card coordinator $T --status "In progress" --step "2 Confirm pickup" --held-by "b-$T"; oq status "b-$T" --task $T --step "2 Confirm pickup" --doing plan --next build; oq card "b-$T" $T --step "3 Report"; done
oq setting coordinator --key schedule --value auto
rep 3 "${BLD[@]}" --open-question "which text is right; I recommend the first"
for T in 4 5 6 7 8 9 10; do rep $T "${BLD[@]}"; done
vote 5 no; oq finish reviewer-1 --task 5 --result "NOT PASS" --subject "one defect in task 5" --well ran --ref commit=c0ffee1 --body V5 --defect "acceptance: the output is another"
for T in 7 9 10; do vote $T yes; oq finish reviewer-1 --task $T --result PASS --subject "task $T passes" --well ran --ref commit=c0ffee1 --body "V$T"; done
last_records() {   # the record that makes the move of each row possible
  rep 1 "${BLD[@]}"
  rep 2 "${BLD[@]}" --open-question "keep the old name; I recommend yes"
  oq finish product-manager --task 3 --result done --subject "the question of task 3 is settled" --well decided --settled "1=the first"
  vote 4 no; oq finish reviewer-1 --task 4 --result "NOT PASS" --subject "one defect in task 4" --well ran --ref commit=c0ffee1 --body V4 --defect "acceptance: the output is another"
  oq finish b-5 --task 5 --result done --subject "the defect of task 5 is fixed" --well fixed --ref commit=c0ffee2 --body F5 --fixed "1=c0ffee2"
  vote 6 yes; oq finish reviewer-1 --task 6 --result PASS --subject "task 6 passes" --well ran --ref commit=c0ffee1 --body V6
  oq landed merger 7 --branch dev --commit a000007 --head c0ffee1
  oq checked merger 10 --commit c0ffee1 --result fail --command full --minutes 7 --run "load=2|processors=8" --body "a test of the pages failed"
  vote 8 yes; oq finish reviewer-1 --task 8 --result PASS --subject "task 8 passes" --well ran --ref commit=c0ffee1 --body V8; }
same_as() { python3 - "$ONE/auto" "$ONE/hand" "$1" <<'PY'
import glob, json, sys
def read(root):
    cards = {c["task"]: {k: v for k, v in c.items() if k != "updated"} for c in (json.load(open(p)) for p in glob.glob(root + "/tasks/*.json"))}
    said = {m["id"]: m for m in (json.load(open(p)) for p in glob.glob(root + "/messages/*.json"))}
    assigns = sorted([m["to"], m["task"], m["subject"], m["body"], sorted((k, v) if k != "cites" else (k, said[v]["subject"]) for k, v in m["refs"].items())] for m in said.values() if m["type"] == "assign")
    return cards, assigns
a, b = read(sys.argv[1]), read(sys.argv[2])
if sys.argv[3] == "cards":
    print("same" if a[0] == b[0] and len(a[0]) == 10 else [(t, k, a[0][t].get(k), b[0][t].get(k)) for t in a[0] for k in a[0][t] if a[0][t].get(k) != b[0][t].get(k)])
else:
    print(f"same {len(a[1])}" if a[1] == b[1] and len(a[1]) > 9 else [x for x in a[1] if x not in b[1]] + ["|"] + [x for x in b[1] if x not in a[1]])
PY
}
cp -R "$ONE/auto" "$ONE/hand"
oq owner coordinator --ask "which of two texts is right" --task 8 --recommend "the first" --default "work waits"; last_records
W=hand; oq setting coordinator --key schedule --value coordinator; oq owner coordinator --ask "which of two texts is right" --task 8 --recommend "the first" --default "work waits"
oq landed merger 7 --branch dev --commit a000007 --head c0ffee1   # a merge is recorded while nothing holds the task
oq pause coordinator --owner-said "nothing moves for an hour"; last_records   # under the pause no record makes a move, a verdict and a fix included
has "M1: nine cards, one in each row of the table, all with the coordinator" "^9$" bash -c "cd '$ONE/hand' && python3 -c \"
import glob, json
print(sum(json.load(open(p))['held_by'] == 'coordinator' for p in glob.glob('tasks/*.json')))\""
oq resume coordinator --owner-said "go on"
has "M1: what is owed is one line for all of them" "^DUE route: 8 cards take the standard move: team.py route coordinator --all" o due coordinator
OUT="$(o route coordinator --all --dry-run)"; ok "M1: route takes --dry-run and writes nothing" bash -c "case \"\$1\" in *'nothing was written'*) ;; *) exit 1;; esac; cd '$ONE/hand' && python3 team.py due coordinator | grep -q '^DUE route: 8 cards'" _ "$OUT"
OUT="$(o route coordinator --all)"
has "M1: route --all moves the eight that need no decision" "^ROUTED 8" echo "$OUT"
has "M1: ... and names the one it leaves, with why and the command" "^LEFT 8: .*team.py owner coordinator --answer" echo "$OUT"
has "M1: ... one LEFT and no other" "^1$" bash -c 'printf "%s\n" "$1" | grep -c "^LEFT"' _ "$OUT"
has "M1: a second run moves nothing" "^ROUTED 0" o route coordinator --all
has "M1: ONE PATH: every card is the same, field for field, as the one its record moved by itself" "^same$" same_as cards
has "M1: ONE PATH: ... and so is every assign: receiver, task, subject, text and refs" "^same" same_as assigns
refused "M1: only the coordinator routes" o route builder-1 --all
refused "M1: a card that another role holds is not routed" o route coordinator 1
# The same record twice.
count() { ls "$ONE/hand/$1" 2>/dev/null | wc -l | tr -d ' '; }
SM=(send coordinator --to b-9 --type info --task 9 --subject "the interface of task 9 is fixed" --body "see the note")
oq "${SM[@]}"; B="$(count messages)"
has "M1: the same message twice is refused, with the id of the first" "^REFUSED .*20[0-9TZ]*-coordinator-" o "${SM[@]}"; has "M1: ... and not written" "^$B$" count messages
ok "M1: another text is another message" o send coordinator --to b-9 --type info --task 9 --subject "the interface of task 9 is fixed" --body "see the second note"
DM=(decide coordinator --task 9 --asked-by b-9 --question "which text" --decision "the first" --reason "it is shorter")
oq "${DM[@]}"; has "M1: the same decision twice is refused, with the number of the first" "^REFUSED .*D1" o "${DM[@]}"
has "M1: ... and not written" "^1$" bash -c "wc -l < '$ONE/hand/decisions.jsonl' | tr -d ' '"
ok "M1: ... the owner who decides the same is another record" o "${DM[@]}" --by owner
F9=(finish merger --task 9 --result done --subject "the merge of task 9 waits" --well w --body "the server is away"); oq "${F9[@]}"; B="$(count reflections)"
has "M1: the same hand-over twice is refused" "^REFUSED .*20[0-9TZ]*-merger-" o "${F9[@]}"; has "M1: ... and leaves one reflection" "^$B$" count reflections

# --- M10: a merge check that fails for one task takes its card back to its builder ---
echo "--- M10. a failed merge check: a batch is split, a single fail goes back to the builder, a void run is nothing"
mk m10; tq coordinator card coordinator 02 --needs none --replace-needs; sq coordinator; do_report 01 builder-1; pull reviewer-1; do_pass 01; pull merger
CF=(--commit c0ffee1 --command full --minutes 7 --run "load=2.5|processors=8|waited=0|host=box-1")
has "M10: the card is with the merger after the PASS" "CARD 01: In review | 6 Close | merger" card 01
tq merger checked merger 01 --result void "${CF[@]}"; has "M10: a run that was no result returns nothing" "^6 Close$" bash -c "cd '$C/merger' && python3 -c \"import json; print(json.load(open('tasks/01.json'))['step'])\""
has "M10: a batch that fails returns no card, and says to split it at once" "^This run does not say which task failed.*Split it now: check each of 01, 02 alone" t merger checked merger 01,02 --result fail "${CF[@]}" --body "one test of 400 failed"
sq merger; pull coordinator; has "M10: ... nor does the coordinator return it by hand on that run" "^REFUSED .*(merge fail).*covered 01, 02. Split it" t coordinator card coordinator 01 --status "In progress" --step "3 Report" --held-by builder-1
has "M10: ... the card stays" "^6 Close$" bash -c "cd '$C/merger' && python3 -c \"import json; print(json.load(open('tasks/01.json'))['step'])\""
has "M10: a fail of this task alone gives the card to its builder, with the assign" "^Task 01 went to builder-1 with its assign" t merger checked merger 01 --result fail "${CF[@]}" --body "$(printf 'test pages: expected 20 lines\ngot 40 lines')"
has "M10: ... and the save of the merger takes it" "^State saved" s merger; has "M10: ... at Report again" "CARD 01: In progress | 3 Report | builder-1" card 01
pull builder-1; has "M10: ... the assign says command, minutes and load" "for=merge-fix.*full, 7 minutes, load 2.5 on 8 processors of box-1\|full, 7 minutes, load 2.5 on 8 processors of box-1" t builder-1 inbox builder-1
has "M10: ... and carries the last lines of the run" "got 40 lines" bash -c "cd '$C/builder-1' && cat messages/*.json"
refused "M10: the old report does not stand for the repair" t coordinator card coordinator 01 --step "4 Settle" --held-by coordinator
refused "M10: ... and nothing is merged on the old PASS" t merger landed merger 01 --branch dev --commit a000001 --head c0ffee1
tq builder-1 finish builder-1 --task 01 --result done --subject "the merge check is repaired" --well repaired --ref commit=c0ffee2 --body R; sq builder-1
has "M10: the repair goes the ordinary way, to the reviewer" "CARD 01: In review | 5 Independently verify | reviewer-1" card 01
refused "M10: the old PASS does not let it pass again" t coordinator card coordinator 01 --step "6 Close" --held-by merger
pull reviewer-1; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit c0ffee2
refused "M10: ... nor when the points pass on the new commit and no new verdict is given" t reviewer-1 card reviewer-1 01 --step "6 Close" --held-by merger
do_pass 01 c0ffee2; has "M10: a new PASS does" "CARD 01: In review | 6 Close | merger" card 01
pull builder-1; tq builder-1 send builder-1 --to coordinator --type info --task 01 --subject "one more commit is pushed" --ref commit=c0ffee3; sq builder-1; has "M10: a late push takes the card back to its reviewer" "CARD 01: In review | 5 Independently verify | reviewer-1" card 01
refused "M10: ... and there too the old PASS counts no more" t coordinator card coordinator 01 --step "6 Close" --held-by merger
pull reviewer-1; do_pass 01 c0ffee3; tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator; pull merger
tq merger checked merger 01 --result fail "${CF[@]}" --body "a test failed"; has "M10: with schedule = coordinator the return is made too: it needs no decision" "^State saved" s merger; has "M10: ... at once" "CARD 01: In progress | 3 Report | builder-1" card 01
has "M10: the table prints the return" "^RETURN 6 Close -> 3 Report (merge fail)" t merger moves
has "M10: the doctor finds the lifecycle whole" "the lifecycle holds" t coordinator doctor coordinator

# --- M2: a card says that it is begun and by whom; begun work changes hands only with a reason, work nobody began is spread ---
whole; fi

if part 5; then
echo "--- M2. begun work is safe with its holder; what nobody began moves by itself to a role that has none"
mk m2; pull builder-1; pull builder-2
begun_by() { pull coordinator; python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get('begun'))" "$C/coordinator/tasks/$1.json"; }
has "M2: a card that was just given is not begun" "^{}$" begun_by 01
refused "M2: a role that does not hold the card does not start it" t builder-2 start builder-2 01
has "M2: ... and the refusal names the holder" "^REFUSED Task 01 is held by builder-1" t builder-2 start builder-2 01
tq coordinator card coordinator 01 --held-by builder-2; has "M2: a card nobody began moves freely" "| builder-2 " bash -c "cd '$C/coordinator' && python3 -c \"import json; print('|', json.load(open('tasks/01.json'))['held_by'], '')\""; undo coordinator
has "M2: start is the pickup of a builder" "^Task 01 is begun by builder-1, at '3 Report'" t builder-1 start builder-1 01
has "M2: ... its save is taken" "^State saved" s builder-1; has "M2: ... the card says by whom" "'by': 'builder-1'" begun_by 01
tq coordinator card coordinator 02 --needs none --replace-needs --status "In progress" --step "1 Assign" --held-by builder-2; sq coordinator; pull builder-2; has "M2: a card that is still at Assign is not started" "^REFUSED Task 02 is still at" t builder-2 start builder-2 02
has "M2: a second start changes nothing and is no fault" "^Task 01 was begun by builder-1 already" t builder-1 start builder-1 01
has "M2: a begun card given to another builder is refused, and the refusal says what is missing" "^REFUSED Task 01 is begun by builder-1.*--reason" t coordinator card coordinator 01 --held-by builder-2
refused "M2: ... a reason of one word is none" t coordinator card coordinator 01 --held-by builder-2 --reason busy
ok "M2: ... with a reason it moves" t coordinator card coordinator 01 --held-by builder-2 --reason "the first chat ran out of time"
has "M2: ... and is not begun by the next one" "^{}$" bash -c "cd '$C/coordinator' && python3 -c \"import json; print(json.load(open('tasks/01.json'))['begun'])\""
has "M2: ... the reason stands in the journal" '"reason": "the first chat ran out of time"' bash -c "cd '$C/coordinator' && tail -n 5 journal/coordinator.jsonl"
has "M2: ... both have a record" "^2$" bash -c "cd '$C/coordinator' && grep -l 'went from builder-1 to builder-2' messages/*.json | wc -l | tr -d ' '"; undo coordinator
( cd "$C/builder-2" && python3 -c "
import json
c = json.load(open('tasks/01.json')); c['held_by'] = 'builder-2'; json.dump(c, open('tasks/01.json', 'w'), indent=2)" )
refused "M2: a holder that was changed by hand is not saved" s builder-2; undo builder-2
# two clones: one starts, one moves
mk m2r; tq coordinator card coordinator 02 --needs none --replace-needs; sq coordinator; pull builder-1
tq builder-1 start builder-1 01; tq coordinator card coordinator 01 --held-by builder-2; sq builder-1
OUT="$(s coordinator)"; has "M2: one started, one moved: the later save names the command that lost" "REFUSED 1: team.py card coordinator 01 --held-by builder-2" echo "$OUT"
has "M2: ... exactly one holder, and it is the one that began" "CARD 01: In progress | 3 Report | builder-1" bash -c "cd '$TMP/look' 2>/dev/null || git clone -q -b team-state '$C/remote.git' '$TMP/look'; cd '$TMP/look' && git pull -q; python3 -c \"import json; c=json.load(open('tasks/01.json')); print('CARD', c['task']+':', c['status'], '|', c['step'], '|', c['held_by'])\""
mk m2s; tq coordinator card coordinator 02 --needs none --replace-needs; sq coordinator; pull builder-1
tq builder-1 start builder-1 01; tq coordinator card coordinator 01 --held-by builder-2; sq coordinator
OUT="$(s builder-1)"; has "M2: the other way round the start loses, by name" "REFUSED 1: team.py start builder-1 01: Task 01 is held by builder-2" echo "$OUT"
has "M2: ... exactly one holder again" "CARD 01: In progress | 2 Confirm pickup | builder-2" card 01; has "M2: ... that has not begun" "^{}$" begun_by 01
# work that nobody began is spread: one folder, one reviewer with three reviews, one with none
EV="$TMP/m2even"; mkdir -p "$EV"; cp "$SRC"/team*.py "$ROOMY" "$EV/"
v() { ( cd "$EV" && python3 team.py "$@" 2>&1 ); }
vq() { v "$@" >/dev/null; }
vq setting coordinator --key host --value local; vq setting coordinator --key schedule --value coordinator; vq setting coordinator --key schedule_review --value 20; vq status coordinator --doing planning --next go
for R in reviewer-1:reviewer product-manager:product-manager; do vq role coordinator --name "${R%%:*}" --model sonnet; vq status "${R%%:*}" --doing ready --next wait; done
vq role coordinator --name reviewer-2 --kind reviewer --model sonnet
for T in 1 2 3 4; do vq role coordinator --name "b-$T" --kind builder --model sonnet; vq status "b-$T" --doing ready --next wait
  vq card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --holds "src/t$T" --uses none
  vq criterion coordinator $T --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so"
  vq list-check product-manager $T --result pass --evidence "the checker agent read every point"; vq list-final coordinator $T --traits 'none: the tool is tested'; vq list-read reviewer-1 $T
  vq card coordinator $T --status "In progress" --step "2 Confirm pickup" --held-by "b-$T"; vq start "b-$T" $T
  vq finish "b-$T" --task $T --result done --subject "report of task $T" --well built --ref commit=c0ffee1 --body "R$T" --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"; done
vq route coordinator --all; vq start reviewer-1 1
who() { ( cd "$EV" && python3 -c "
import glob, json
c = [json.load(open(p)) for p in sorted(glob.glob('tasks/*.json'))]
print(' '.join(x['held_by'][-1] if x['held_by'].startswith('reviewer') and x['held_by'] == x['reviewer'] else x['held_by'] for x in c))" ); }
has "M2: four reviews with one reviewer, one of them begun" "^1 1 1 1$" who
vq route coordinator --even; has "M2: a role whose chat never wrote a record gets nothing" "^1 1 1 1$" who
vq status reviewer-2 --doing ready --next wait --blocked "the chat waits for an access"; vq route coordinator --even; has "M2: ... nor does one that is blocked" "^1 1 1 1$" who
vq status reviewer-2 --doing ready --next wait --blocked none
has "M2: with schedule = coordinator nothing moves by itself" "^1 1 1 1$" bash -c "cd '$EV' && python3 team.py status b-1 --doing ready --next wait >/dev/null; python3 -c \"import glob, json; print(*[json.load(open(p))['held_by'][-1] for p in sorted(glob.glob('tasks/*.json'))])\""
cp -R "$EV" "$EV.auto"
has "M2: route --even does it once: the last one in the order of work goes, the begun one stays" "^EVENED 1" v route coordinator --even
has "M2: ... two unbegun and one" "^1 1 1 2$" who
has "M2: ... with the assign for the new reviewer" '"for": "review"' bash -c "cd '$EV' && cat \$(grep -l '\"to\": \"reviewer-2\"' messages/*.json)"
has "M2: ... and a record for the one that held it" "Nothing to do on task 4: it went to reviewer-2" v inbox reviewer-1
has "M2: ... a second time nothing moves" "^EVENED 0" v route coordinator --even
has "M2: the doctor finds the lifecycle whole: a reviewer read the list before the start" "the lifecycle holds" v doctor coordinator
EV="$EV.auto"; vq setting coordinator --key schedule --value auto
has "M2: with schedule = auto the tool does it by itself, and the begun review stays" "^1 1 1 2$" who
vq start reviewer-1 2; vq start reviewer-1 3; vq start reviewer-2 4; vq schedule coordinator; has "M2: a begun review never moves by itself" "^1 1 1 2$" who
# the same on real clones: the save of the role whose command moved the card takes it
mk m2c; tq coordinator role coordinator --name reviewer-2 --kind reviewer --model sonnet; tq coordinator card coordinator 02 --needs none --replace-needs; tq coordinator card coordinator 02 --status "In progress" --step "2 Confirm pickup" --held-by builder-2; sq coordinator
pull reviewer-2; tq reviewer-2 status reviewer-2 --doing ready --next wait; sq reviewer-2
pull builder-1; do_report 01 builder-1; pull builder-2; do_report 02 builder-2
has "M2: the report of the second builder leaves one review with each reviewer" "CARD 02: In review | 5 Independently verify | reviewer-2\|CARD 01: In review | 5 Independently verify | reviewer-2" bash -c "for T in 01 02; do cd '$C/coordinator' && git pull -q --rebase origin team-state; python3 -c \"import json, sys; c=json.load(open('tasks/'+sys.argv[1]+'.json')); print('CARD', c['task']+':', c['status'], '|', c['step'], '|', c['held_by'])\" \$T; done"
has "M2: ... and the doctor of the coordinator finds nothing broken" "the lifecycle holds" t coordinator doctor coordinator

echo "--- M9. a receiver is woken for each record that asks for something, and for the same ones again only when it had its turn, or when the wake is old"
mk m9; ask() { tq "$1" send "$1" --to coordinator --type question --task 01 --subject "$2" --need "an answer"; s "$1" > "$TMP/m9.out" 2>&1; }; woke() { grep "^WAKE" "$TMP/m9.out" | tr '\n' ' '; }
rest9() { local F; pull coordinator; for F in $(t coordinator inbox coordinator | sed -n 's/.*"id": "\([^"]*\)".*/\1/p'); do tq coordinator ack coordinator "$F"; done; sq coordinator; }   # a turn of the coordinator: it read what came, and its save is its end
rest9; ask builder-1 "the first of three"; has "M9: the first question wakes the coordinator" "^WAKE coordinator $" woke
s builder-1 > "$TMP/m9.out" 2>&1; has "M9: a save that brings nothing new, the first still unread, wakes nobody" "^WAKE none $" woke
ask builder-1 "the second of three"; has "M9: a second question wakes it again: a printed line does not say that anybody read it" "^WAKE coordinator $" woke
pull builder-2; ask builder-2 "one of another role"; has "M9: ... and so does one of another role" "WAKE coordinator" woke
rest9; pull builder-1; ask builder-1 "after its turn"; has "M9: once it had its turn the next record wakes it again" "^WAKE coordinator $" woke
s builder-1 > "$TMP/m9.out" 2>&1; has "M9: ... and nothing new does not" "^WAKE none $" woke
( cd "$C/builder-1" && python3 - <<'PY'
import json
p = "wakes/builder-1.json"; w = json.load(open(p)); w["coordinator"]["at"] = "2026-01-01 00:00 UTC"; json.dump(w, open(p, "w"))
PY
) 2>/dev/null; s builder-1 > "$TMP/m9.out" 2>&1; has "M9: a wake that started no turn in its time silences nobody: it is sent again" "^WAKE coordinator $" woke
has "R12: who is woken is one pure function of what each role owes, of its turns and of the wakes: a turn that is open is let be, one without a sign of life for an hour is not" "^\['a', 'd', 'f'\]$" bash -c "cd '$C/builder-1' && python3 -c \"
from team_awake import sleepers; from team_core import now
old = '2026-01-01 00:00 UTC'
print(sleepers({'a': ['x'], 'b': [], 'c': ['x'], 'd': ['x'], 'e': ['x'], 'f': ['x']},
               {'a': {'ended': 3}, 'c': {'ended': 1, 'open': True, 'at': now()}, 'd': {'ended': 1, 'open': True, 'at': old}, 'e': {'ended': 2}, 'f': {'ended': 2}},
               {'z': {'e': {'turn': 2, 'at': now()}, 'a': {'turn': 2, 'at': now()}}, 'y': {'f': {'turn': 2, 'at': old}}}))\""
echo "--- R12. what two roles wrote at the same time meets in the next save: it wakes, and it starts what is ready"
team r12 base; do_report 01 builder-1; do_pass 01; do_land 01
for R in $ROLES; do pull "$R"; for F in $(ls "$C/$R/messages"); do tq "$R" ack "$R" "${F%.json}"; done; sq "$R"; done; for R in $ROLES; do pull "$R"; done
( cd "$C/release-docs" && for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do python3 team.py doc release-docs 01 --file "$F" --state no-change --reason none; done
  cd "$C/product-manager" && for F in docs/PRD.md docs/ARCHITECTURE.md; do python3 team.py doc product-manager 01 --file "$F" --state no-change --reason none; done ) >/dev/null 2>&1
s product-manager > "$TMP/r12.out"; has "R12: two roles recorded each a half of the documents: the save that joins them wakes the reviewer, who owes the check now" "^WAKE reviewer-1$" bash -c "cat '$TMP/r12.out'; cd '$C/release-docs' && ./sync.sh release-docs x"
team r12b base; do_report 01 builder-1; do_pass 01; do_land 01; do_docs 01
tq coordinator card coordinator 04 --title "Task 04" --goal "command 04 works" --reviewer reviewer-2 --lane 2 --holds src/t04 --uses none
tq coordinator criterion coordinator 04 --id A1 --text "command 04 prints the expected output of the day" --check "run the command" --expect "the output says so"; lok 04 reviewer-2; tq coordinator schedule coordinator; sq coordinator
tq builder-2 start builder-2 04; tq builder-2 read builder-2; sq builder-2; for R in $ROLES; do pull "$R"; done
( cd "$C/builder-2" && python3 team.py finish builder-2 --task 04 --result done --subject "the report is posted" --well built --ref commit=c0ffee4 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"
  cd "$C/reviewer-1" && python3 team.py docs-check reviewer-1 01 --evidence "read them all" ) >/dev/null 2>&1
sq reviewer-1; s builder-2 > "$TMP/r12.out" 2>&1; has "R12: one save ends a task, another one frees a builder: the save that joins them starts the task that waited for both" "CARD 02: In progress" card 02
mkdir -p "$TMP/r12bin"; printf '#!/bin/sh\ncase " $* " in *" after-join "*) echo "KeyError: planted" >&2; exit 1;; esac\nexec %s "$@"\n' "$(command -v python3)" > "$TMP/r12bin/python3"; chmod +x "$TMP/r12bin/python3"
tq merger status merger --doing "a fault is planted" --next z; PATH="$TMP/r12bin:$PATH" s merger > "$TMP/r12.out" 2>&1; has "R12: a step of the save that breaks is shown as a fault" "^FAULT after-join failed in this save, and the save goes on without it: .*planted" cat "$TMP/r12.out"
has "R12: ... and the records are shared all the same" "^State saved" cat "$TMP/r12.out"

whole; fi

if part 6; then
echo "--- M6. a working copy has an owner and an end: the hand-over takes away what holds nothing of its own, and names the rest"
mk m6; pull builder-1; W6="$TMP/m6w"; mkdir -p "$W6"; cp -R "$C/builder-1" "$W6/state"; git init -q --bare "$TMP/m6.git"
( git init -q -b dev "$W6/code" && cd "$W6/code" && git config user.email t@t && git config user.name t && mkdir .claude src && echo x > .claude/x && echo a > src/a.py && printf '*.log\nnode_modules/\n' > .gitignore
  git add -A && git commit -qm base && git remote add origin "$TMP/m6.git" && git push -q origin dev ) >/dev/null 2>&1
w6() { ( cd "$W6/code" && python3 ../state/team.py "$@" 2>&1 ); }; c6() { w6 copy builder-1 01 "$@" | sed -n 's/^COPY //p'; }; gone6() { [ -n "$1" ] && [ ! -e "$1" ] && [ ! -e "$W6/state/.copies/${1##*/}.json" ]; }
kept6() { [ -d "$1" ] && [ -f "$W6/state/.copies/${1##*/}.json" ]; }; in6() { ( cd "$1" && shift && "$@" ) >/dev/null 2>&1; }
( cd "$W6/state" && python3 team.py setting coordinator --key merge.dev --value dev; python3 team.py start builder-1 01 ) >/dev/null 2>&1
P1="$(c6 --branch claude/one --for build)"; P2="$(c6 --branch claude/two)"; P3="$(c6 --commit dev)"; P4="$(c6)"; P5="$(c6)"; P6="$(c6 --for helper)"
ok "M6: a copy is a clean checkout in the role's own folder, with a mark that is never saved" bash -c "[ '$P1' = '$W6/copies/01-1' ] && [ -f '$P1/src/a.py' ] && [ \"\$(git -C '$P1' rev-parse --abbrev-ref HEAD)\" = claude/one ] && [ -f '$W6/state/.copies/01-1.json' ] && ! git -C '$W6/state' status --porcelain -uall | grep -q copies"
in6 "$P1" bash -c 'echo b > src/b.py && git add -A && git commit -qm one && git push -q origin claude/one'; ONE="$(git -C "$P1" rev-parse HEAD 2>/dev/null)"
in6 "$P2" bash -c 'echo c > src/c.py && git add -A && git commit -qm two'                      # a commit on a branch that was not pushed
in6 "$P3" bash -c 'echo changed >> src/a.py'                                                     # a change that is not committed
in6 "$P4" bash -c 'mkdir -p out && echo "the fault, seen once" > out/run.log'                    # a file that git ignores
in6 "$P5" bash -c 'mkdir -p node_modules/x src/node_modules && echo y > node_modules/x/y.js'     # a folder that a tool fills again
in6 "$P6" bash -c 'echo d > src/d.py && git add -A && git commit -qm "on no branch"'
mkdir -p "$W6/copies/01-9" && echo mine > "$W6/copies/01-9/notes"; mkdir -p "$TMP/tmp-outside" && echo keep > "$TMP/tmp-outside/f"; git -C "$W6/code" worktree add -q --detach "$W6/elsewhere" dev 2>/dev/null
[ -d "$W6/state/.copies" ] && printf '{"role": "builder-1", "task": "01", "path": "%s", "purpose": "check", "commit": "x", "made": "2026-01-01 00:00 UTC"}\n' "$W6/elsewhere" > "$W6/state/.copies/01-8.json"
has "M6: the list names each copy with its task and purpose" "COPY $P6: [0-9]* MB, task 01, for helper, commit" w6 copies builder-1
w6 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit="${ONE:-c0ffee1}" --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" > "$TMP/m6.out"
ok "M6: the hand-over takes away a copy whose commits are pushed, and its mark" gone6 "$P1"
ok "M6: ... the commit and its branch are still there" git -C "$W6/code" merge-base --is-ancestor "${ONE:-none}" claude/one
ok "M6: ... and a copy that holds only a folder of dependencies more" gone6 "$P5"
ok "M6: a copy with a commit that was not pushed is kept, and the reason is named" bash -c "[ -d '$P2' ] && grep -q '^COPY KEPT $P2: its last commit is not pushed to the server' '$TMP/m6.out'"
ok "M6: a copy with a change that is not committed is kept and named, with its number" bash -c "[ -d '$P3' ] && grep -q '^COPY KEPT $P3: 1 file not committed (src/a.py)' '$TMP/m6.out'"
ok "M6: a log that git ignores keeps the copy" bash -c "[ -f '$P4/out/run.log' ] && grep -q '^COPY KEPT $P4: 1 file that git ignores and that lies in no folder of the setting build_folders (out/run.log)' '$TMP/m6.out'"
ok "M6: a commit on no branch keeps the copy" kept6 "$P6"
ok "M6: a mark that names a folder outside the role's copies is refused, and the folder is untouched" bash -c "[ -f '$W6/elsewhere/src/a.py' ] && grep -q '^COPY KEPT $W6/elsewhere: its mark names a path outside' '$TMP/m6.out'"
ok "M6: a folder beside them without a mark is untouched" [ -f "$W6/copies/01-9/notes" ]
has "M6: one line counts them" "^Copies: 2 removed ([0-9]* MB), 5 kept" cat "$TMP/m6.out"
has "M6: ... and the hand-over stands" "Task 01 went to\|Message .* written for coordinator" cat "$TMP/m6.out"
has "M6: the doctor names a copy that was made without the tool, and what may take it away" "NOTE  $W6/elsewhere is a worktree without a mark\|working copies are marked in" w6 doctor builder-1
in6 "$P2" git push -q origin claude/two; in6 "$P4" bash -c 'mv out/run.log "$0"' "$TMP/run.log"
has "M6: what may go later is taken away by one command, when nothing of its own is left in it" "^Copies: 2 removed" w6 copies builder-1 --remove-ended
ok "M6: ... it took the right ones" bash -c "[ ! -e '$P2' ] && [ ! -e '$P4' ] && [ -d '$P3' ] && [ -d '$P6' ]"
due6() { ( cd "$W6/code" && KIT_GATE_FREE_MB="$1" python3 ../state/team.py due builder-1 2>&1 ); }
has "M6: what is left is owed only when the disk is short" "DUE copies of tasks that left you: 3" due6 200
lacks "M6: ... and not when there is room" "copies of tasks" due6 99999999
git clone -q -b dev "$TMP/m6.git" "$TMP/m6o" 2>/dev/null; git -C "$TMP/m6o" -c user.email=t@t -c user.name=t commit -q --allow-empty -m later; git -C "$TMP/m6o" push -q origin dev 2>/dev/null
P8="$(c6 --commit dev --for check)"; ok "M6: a branch named by --commit is the branch as the server has it, not the old one of this folder" bash -c "[ -n '$P8' ] && [ \"\$(git -C '$P8' rev-parse HEAD)\" = \"\$(git -C '$TMP/m6o' rev-parse HEAD)\" ]"; w6 copies builder-1 --remove-ended >/dev/null
has "M6: --dry-run makes no copy" "DRY RUN: team.py copy acts on this computer" w6 copy builder-1 01 --dry-run
git -C "$W6/code" remote remove origin; w6 card builder-1 01 >/dev/null; P7="$(c6 --branch claude/three --commit dev)"; in6 "$P7" bash -c 'echo e > src/e.py && git add -A && git commit -qm three'
has "M6: without a server a branch is enough" "^Copies: 1 removed" w6 copies builder-1 --remove-ended

echo "--- R7. nothing is deleted that is only there: each way to lose work keeps the copy and is named, and a refusal removes nothing"
only7() { # only7 <name> <reason> <what is done in the copy>: the copy is kept with that reason, by the hand-over's own function, and its files are all there
  local P SUM OUT; P="$(c6 --commit "$DEV7" --for helper)"; [ -n "$P" ] || { ok "R7: $1" false; return; }
  in6 "$P" bash -c "$3"; SUM="$(cd "$P" && find . -type f | sort | cksum)"; OUT="$(w6 copies builder-1 --remove 01)"
  ok "R7: $1" bash -c "[ -d '$P' ] && [ \"\$(cd '$P' && find . -type f | sort | cksum)\" = '$SUM' ] && grep -q '^COPY KEPT $P: .*$2' <<< \"\$0\"" "$OUT"
  [ -z "${4:-}" ] || in6 "$P" bash -c "$4"; git -C "$W6/code" worktree remove --force "$P" 2>/dev/null; rm -f "$W6/state/.copies/${P##*/}.json"; }
git -C "$W6/code" remote add origin "$TMP/m6.git"; git -C "$W6/code" fetch -q origin; DEV7="$(git -C "$W6/code" rev-parse origin/dev)"
for F in "$W6"/state/.copies/*.json; do rm -f "$F"; done   # the copies of the block before are done with
( cd "$W6/state" && python3 team.py card builder-1 01 ) >/dev/null 2>&1
git -C "$W6/code" config status.showUntrackedFiles no
only7 "a new file is seen when git is set not to list it" "1 file not committed (src/new.py)" 'echo x > src/new.py'
git -C "$W6/code" config --unset status.showUntrackedFiles
only7 "a changed file marked skip-worktree keeps the copy" "1 file that git was told not to compare" 'git update-index --skip-worktree src/a.py; echo more >> src/a.py'
only7 "a changed file marked assume-unchanged keeps the copy" "1 file that git was told not to compare" 'git update-index --assume-unchanged src/a.py; echo more >> src/a.py'
git -C "$W6/code" config filter.short.clean "sed /^out:/d"; git -C "$W6/code" config filter.short.smudge cat
only7 "what a filter of the project leaves out of the commit keeps the copy" "1 file that a filter of the project stores in another form (src/a.py)" 'mkdir -p "$(git rev-parse --git-common-dir)/info"; echo "*.py filter=short" > "$(git rev-parse --git-common-dir)/info/attributes"; echo "out: seen once" >> src/a.py; git add -A'
rm -f "$W6/code/.git/info/attributes"
only7 "a commit made on no branch is seen after the copy went to another commit" "1 commit made in it is on no branch" 'echo d > src/d.py; git add -A; git commit -qm d; git checkout -q origin/dev'
only7 "... also when it was thrown away with a reset" "1 commit made in it is on no branch" 'echo d > src/d.py; git add -A; git commit -qm d; git reset -q --hard origin/dev'
only7 "a merge or rebase that is not finished keeps the copy" "is not finished in it" 'git checkout -qb claude/r7; echo 1 > src/a.py; git commit -qam one; git checkout -q --detach origin/dev; echo 2 > src/a.py; git commit -qam two; git merge claude/r7; git checkout -q --ours src/a.py; git add -A' 'git branch -D claude/r7'
printf '#!/bin/sh\necho A=1 > .env.log\n' > "$W6/code/.git/hooks/post-checkout"; chmod +x "$W6/code/.git/hooks/post-checkout"
only7 "a file that git ignores keeps the copy, also one that was there from the start" "1 file that git ignores and that lies in no folder of the setting build_folders (.env.log)" 'echo B=2 >> .env.log'
rm -f "$W6/code/.git/hooks/post-checkout"
only7 "... and the line prints the command that names its folder, for a tool that makes it again each time" "team.py setting coordinator --key build_folders --value .*, .out.]" 'mkdir -p out; echo x > out/run.log'
P="$(c6 --commit "$DEV7" --for helper)"; mkdir -p "$P/out"; echo x > "$P/out/run.log"; cp "$W6/state/config.json" "$TMP/r7.cfg"; w6 copies builder-1 --remove 01 | grep -o "team.py setting coordinator .*" | sed 's/^/python3 /' > "$TMP/r7.cmd"
( cd "$W6/state" && R7="$(cat .role 2>/dev/null)"; echo coordinator > .role; bash "$TMP/r7.cmd"; echo "$R7" > .role ) > "$TMP/r7.out" 2>&1; has "R7: ... that command, run as printed, lets such a copy go" "^Copies: 1 removed" w6 copies builder-1 --remove 01; cp "$TMP/r7.cfg" "$W6/state/config.json"
has "R7: where programs of other users cannot be asked, the tool knows and says so" "other users of this computer could not be asked" python3 -c "import sys, os; sys.path.insert(0, '$W6/state'); import team_only; os.getuid() or os.setuid(65534); print(team_only.not_asked())"
( P="$(c6 --commit "$DEV7")"; cd "$P" && echo "$P" > "$TMP/r7.p" && exec sleep 600 ) & X7=$!; until_true '[ -s "$TMP/r7.p" ]'; P="$(cat "$TMP/r7.p")"
has "R7: a program that works in the copy keeps it" "^COPY KEPT $P: a program runs in it (process $X7)" w6 copies builder-1 --remove 01; kill "$X7" 2>/dev/null; wait "$X7" 2>/dev/null
( exec 8< "$P/src/a.py"; : > "$TMP/r7.open"; exec sleep 600 ) & X7=$!; until_true '[ -e "$TMP/r7.open" ]'
has "R7: ... also one that works elsewhere and holds a file of it open" "^COPY KEPT $P: a program runs in it (process $X7)" w6 copies builder-1 --remove 01; kill "$X7" 2>/dev/null; wait "$X7" 2>/dev/null
mkdir -p "$TMP/shared7" "$P/node_modules/ro" "$P/node_modules/m"; echo "of others" > "$TMP/shared7/k"; ln -s "$TMP/shared7" "$P/node_modules/link"
if mount --bind "$TMP/shared7" "$P/node_modules/m" 2>/dev/null; then
  has "R7: a folder mounted in the copy keeps it" "^COPY KEPT $P: another folder is mounted in it ($P/node_modules/m)" w6 copies builder-1 --remove 01
  ok "R7: ... and nothing is removed, neither there nor in the copy" bash -c "[ -f '$TMP/shared7/k' ] && [ -f '$P/src/a.py' ]"; umount "$P/node_modules/m"
else echo "      not run: a mounted folder (only the administrator of a computer may mount)"; fi
in6 "$P" bash -c 'git checkout -qb claude/amended; echo d > src/d.py; git add -A; git commit -qm first; git rev-parse HEAD > ../../r7.first; echo e >> src/d.py; git commit -qa --amend -m second; git push -q origin claude/amended; echo x > node_modules/ro/x; chmod 500 node_modules/ro'
has "R7: a copy whose own commits are pushed goes, also with an amended one and a folder that is read-only" "^Copies: 1 removed" w6 copies builder-1 --remove 01
ok "R7: ... what a link in it points to is untouched" [ -f "$TMP/shared7/k" ]
ok "R7: ... and the commit before the amend keeps a name, so git never drops it" bash -c "[ ! -e '$P' ] && F=\$(cat '$W6/r7.first') && git -C '$W6/code' for-each-ref --format='%(objectname)' refs/kit/replaced | grep -q \"\$F\" && ! git -C '$W6/code' worktree list | grep -q '$P'"

echo "--- R14. what is not proven to be elsewhere stays, and a clean-up that was stopped is finished by the next one"
git -C "$W6/code" push -q origin HEAD:refs/heads/dev 2>/dev/null; DEV7="$(git -C "$W6/code" rev-parse origin/dev)"
only7 "a repository inside the copy keeps it, also when the copy committed it as a link" "it holds a repository inside it (probe)" 'git checkout -qb claude/r14; git init -q probe; cd probe; git config user.email t@t; git config user.name t; echo "a day of work" > work; git add -A; git commit -qm inner; cd ..; git add -A 2>/dev/null; git commit -qm outer; git push -q origin claude/r14'
only7 "a file with the name of a build folder is no build folder" "1 file that git ignores and that lies in no folder of the setting build_folders (local.log/target)" 'mkdir local.log; echo "the measured evidence" > local.log/target'
printf 'import os, sys\nopen(os.path.join(os.fsencode(sys.argv[1]), b"m\\xfcller.txt"), "w").close()\n' > "$TMP/r14name.py"; P="$(c6 --commit "$DEV7" --for helper)"; if python3 "$TMP/r14name.py" "$P" 2>/dev/null; then
( export PYTHONIOENCODING=utf-8:strict; w6 copies builder-1 --remove 01 > "$TMP/r14.out" 2>&1; echo "exit $?" >> "$TMP/r14.out" )
ok "R14: a file whose name is not UTF-8 is counted and printed, and the command ends as it should" bash -c "grep -aq '^COPY KEPT $P: 1 file not committed' '$TMP/r14.out' && grep -aq '^exit 0' '$TMP/r14.out' && ! grep -aq Traceback '$TMP/r14.out'"
else echo "      not run: a file whose name is not UTF-8 (the file system of this computer takes none)"; fi
git -C "$W6/code" worktree remove --force "$P" 2>/dev/null; rm -f "$W6/state/.copies/${P##*/}.json"
P="$(c6 --commit "$DEV7" --for helper)"; mv "$P" "$TMP/r14gone"; w6 copies builder-1 --remove 01 >/dev/null; Q="$(c6 --commit "$DEV7" --for helper)"
ok "R14: a copy that was deleted by hand does not stop the next one for this task" [ -n "$Q" -a -f "$Q/src/a.py" ]
mkdir -p "$Q/node_modules"; ( cd "$Q/node_modules" && for I in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do mkdir "d$I"; ( cd "d$I" && seq 1 1000 | xargs touch ); done )
( cd "$W6/code" && exec python3 ../state/team.py copies builder-1 --remove 01 >/dev/null 2>&1 ) & X14=$!
while kill -0 "$X14" 2>/dev/null && [ "$(ls "$Q/node_modules" 2>/dev/null | wc -l)" -eq 30 ]; do sleep 0.02; done; kill -9 "$X14" 2>/dev/null; wait "$X14" 2>/dev/null
if [ -d "$Q" ]; then ok "R14: (the clean-up was killed half-way: a part of the copy is left)" true
  has "R14: a clean-up that was killed half-way is finished by the next one" "^Copies: 1 removed" w6 copies builder-1 --remove 01
  ok "R14: ... nothing of the copy stays, and git knows it no more" bash -c "[ ! -e '$Q' ] && [ ! -e '$W6/state/.copies/${Q##*/}.json' ] && ! git -C '$W6/code' worktree list | grep -q '$Q'"
else echo "      not run: the clean-up was over before it could be stopped"; fi


whole; fi

if part 7; then
echo "--- M13. what the main branch holds is read from git: a merge that somebody made by hand gets its record, and nothing else moves"
mk m13; tq coordinator card coordinator 02 --needs none --replace-needs --lane 1; tq coordinator card coordinator 03 --needs none --replace-needs; sq coordinator
G13="$TMP/m13g"; git init -q -b dev "$G13"; g13() { git -C "$G13" -c user.email=t@t -c user.name=t "$@"; }
g13 commit -q --allow-empty -m base; g13 branch main; g13 remote add origin "$C/remote.git"
for T in 01 02 03; do g13 commit -q --allow-empty -m "task $T"; eval "H$T=\"\$(g13 rev-parse HEAD)\""; done; g13 push -q origin dev main 2>/dev/null
land13() { pull merger; tq merger landed merger "$1" --branch dev --commit "$2" --head c0ffee1; sq merger; }
rec13() { ls "$C/coordinator/landed" 2>/dev/null | grep -c -- '--main.json$'; }; cards13() { pull coordinator; ( cd "$C/coordinator" && cat tasks/*.json | git hash-object --stdin ); }
do_report 01 builder-1; do_pass 01; land13 01 "$H01"; do_docs 01; tq reviewer-1 docs-check reviewer-1 01 --evidence "every sentence is backed"; sq reviewer-1
pull coordinator; for T in 02 03; do H="H$T"; ( cd "$C/coordinator" && python3 - "$T" "${!H}" <<'PY'
import json, sys
r = json.load(open("landed/01--dev.json")); r.update(task=sys.argv[1], commit=sys.argv[2], by="coordinator"); json.dump(r, open(f"landed/{sys.argv[1]}--dev.json", "w"))
PY
); done
( cd "$C/coordinator" && git add -A && git commit -qm fixture ) >/dev/null
sq coordinator; ok "M13: while the main branch holds none of them, a save writes nothing" [ "$(rec13)" = 0 ]
g13 push -q origin "$H02:refs/heads/main" 2>/dev/null; B13="$(cards13)"
has "M13: main was moved by hand to hold two of three: the save of the coordinator, in whose chat the owner is, reads it" "^READ FROM GIT the branch main holds 2 more tasks at ${H02:0:12}: 01, 02" s coordinator
ok "M13: ... two records, the third task waits" bash -c "[ '$(rec13)' = 2 ] && [ ! -e '$C/coordinator/landed/03--main.json' ]"
has "M13: ... each says where it comes from, the commit and the tip, and claims no word of the owner" "^read from git ${H01} ${H02} '' coordinator$" bash -c "cd '$C/coordinator' && python3 -c \"import json; r = json.load(open('landed/01--main.json')); print(r['checked'], r['commit'], r['tip'], repr(r['owner_said']), r['by'])\""
ok "M13: ... no card is moved by it" [ "$(cards13)" = "$B13" ]
pull coordinator; ( cd "$C/coordinator" && python3 team.py board ) >/dev/null 2>&1
has "M13: ... the page counts two and says that they were read from git" "On main: 2. 2 of them read from git, last at 20" cat "$C/coordinator/DASHBOARD.html"
has "M13: the coordinator's brief says that main moved without a recorded word of the owner" "^THE BRANCH main MOVED: it holds tasks 01, 02 since .* no word of the owner is recorded" t coordinator brief coordinator
has "R11: ... a status it writes before or after does not count as read: the order of its commands does not matter" "^THE BRANCH main MOVED: .*team.py landed coordinator --seen ${H02:0:12}" bash -c "cd '$C/coordinator' && python3 team.py status coordinator --doing planning --next go >/dev/null; python3 -c \"import json; r = json.load(open('status/coordinator.json')); r['updated'] = '2999-01-01 00:00 UTC'; json.dump(r, open('status/coordinator.json', 'w'))\"; python3 team.py brief coordinator"
refused "R11: ... a tip that no record names cannot be read" bash -c "cd '$C/coordinator' && python3 team.py landed coordinator --seen 0123456789ab"
lacks "M13: ... once: after it said that it has read that tip it is quiet" "THE BRANCH main MOVED" bash -c "cd '$C/coordinator' && python3 team.py landed coordinator --seen ${H02:0:12} >/dev/null; python3 team.py brief coordinator"; undo coordinator
N13="$(git -C "$C/coordinator" rev-parse HEAD)"; lacks "M13: a second save reads the same and writes nothing" "READ FROM GIT" s coordinator
ok "M13: ... no new record" bash -c "[ '$(rec13)' = 2 ] && [ -z \"\$(git -C '$C/coordinator' diff --name-only '$N13' HEAD -- landed journal)\" ]"
g13 push -q origin "$H03:refs/heads/main" 2>/dev/null; for R in builder-1 merger; do lacks "M13: the owner moves main here, so one role alone reads it: the save of $R does not" "READ FROM GIT" s $R; done
refused "M13: a merge record typed by hand still names its task, branch and commit" t coordinator landed coordinator
refused "M13: ... and a merge into main still needs the owner's words" t coordinator landed coordinator 03 --branch main --commit "$H03" --head c0ffee1

echo "--- M13b. a squash and a rebase deliver too: git or the record shows it, and where neither can tell the page says so"
D13="$TMP/m13d"; git init -q -b main "$D13"; git init -q --bare "$TMP/m13r.git"; d13() { git -C "$D13" -c user.email=t@t -c user.name=t "$@"; }; pc13() { echo "$2" >> "$D13/$1"; d13 add -A; d13 commit -qm "$3"; }
( d13 remote add origin "$TMP/m13r.git"; pc13 a one base; pc13 b one base; pc13 c one base; d13 checkout -qb dev; pc13 a two "task 01"; d13 checkout -qb t2; pc13 b two "task 02, first half"; pc13 b three "task 02, second half"; d13 checkout -q dev; d13 merge -q --no-ff -m "task 02 (#11)" t2; pc13 c two "task 03 (#12)" ) >/dev/null 2>&1
X1="$(d13 rev-parse dev~2)"; X2="$(d13 rev-parse dev~1)"; X3="$(d13 rev-parse dev)"; d13 push -q origin dev main 2>/dev/null; cp -R "$C/coordinator" "$TMP/m13s"
( cd "$TMP/m13s" && git remote set-url origin "$TMP/m13r.git" && rm -f landed/*--main*.json && python3 - "$X1" "$X2" "$X3" <<'PY'
import json, sys
for t, c, pr in zip(("01", "02", "03"), sys.argv[1:], ("10", "11", "12")):
    p = f"landed/{t}--dev.json"; r = json.load(open(p)); r.update(task=t, commit=c, pr=pr); json.dump(r, open(p, "w"))
PY
)
way13() { W13="$TMP/m13-$1"; cp -R "$TMP/m13s" "$W13"; d13 checkout -q -B way "$X1~1" >/dev/null 2>&1; }   # a fresh state folder, and a main branch that holds no task yet
see13() { d13 push -qf origin way:main 2>/dev/null; ( cd "$W13" && python3 team.py landed coordinator --from-git 2>&1 ); }
on13() { ( cd "$W13" && for F in landed/*--main.json; do [ -e "$F" ] && python3 -c "import json, sys; r = json.load(open(sys.argv[1])); print(r['task'], r.get('shown_by'), end='; ')" "$F"; done ); }; page13() { ( cd "$W13" && python3 team.py board >/dev/null 2>&1; cat DASHBOARD.html ); }
way13 merge; d13 merge -q --no-ff -m release "$X2" >/dev/null; see13 >/dev/null; has "M13b: a merge delivers the tasks whose commit it holds" "^01 its commit; 02 its commit; $" on13
way13 host; d13 merge -q --no-ff -m release "$X2" >/dev/null; d13 push -qf origin way:main 2>/dev/null; lacks "M13b: with a code host the save of the coordinator reads nothing where a merger merges" "READ FROM GIT" bash -c "cd '$W13' && python3 -c \"import json; c = json.load(open('config.json')); c['host'] = 'github'; json.dump(c, open('config.json', 'w'))\" && python3 team.py landed coordinator --from-git"
has "M13b: ... the save of the merger does" "READ FROM GIT the branch main holds 2 more" bash -c "cd '$W13' && rm -f .role && python3 team.py landed merger --from-git"
way13 squash; ( d13 merge --squash dev; d13 commit -qm "Release 1 (#40)" ) >/dev/null 2>&1; see13 >/dev/null; has "M13b: a squash of the development branch gives its very files: every task in it is delivered" "^01 the same files; 02 the same files; 03 the same files; $" on13
way13 rebase; ( pc13 z fix "a repair on main alone"; d13 cherry-pick "$X1" t2~1 t2 ) >/dev/null 2>&1; see13 >/dev/null; has "M13b: a rebase onto a main branch with commits of its own is seen by the same changes, also for a task of two commits" "^01 the same changes; 02 the same changes; $" on13
lacks "M13b: ... the third task is not in it, and git can tell: it just waits" "NOT KNOWN\|not known" page13
way13 number; ( pc13 c "two, as it was settled" "task 03 (#12)" ) >/dev/null 2>&1; see13 >/dev/null; has "M13b: a commit that names the request of the task delivers it" "^03 its request number; $" on13
way13 other; ( pc13 z fix "a repair on main alone" ) >/dev/null 2>&1; lacks "M13b: a repair of another file on main leaves no doubt about any task" "NOT KNOWN" see13
way13 doubt; ( d13 merge --squash dev; echo more >> "$D13/a"; d13 add -A; d13 commit -qm "Release 1" ) >/dev/null 2>&1
has "M13b: a squash with a change of its own: the tool says that it cannot tell, and the command that records it" "^DELIVERY NOT KNOWN 01, 02, 03: .*team.py landed coordinator NN --branch main --commit" see13
has "M13b: ... the page shows these tasks as not known, never as not there" "<td>not known" page13
lacks "M13b: ... it does not count them as waiting for main" "[1-9] tasks* waits* for it" page13
lacks "M13b: ... and a second look says nothing new" "NOT KNOWN" see13
ok "M13b: the command it names records the delivery" bash -c "cd '$W13' && python3 team.py landed coordinator 01 --branch main --commit $(d13 rev-parse way) --head c0ffee1 --owner-said 'the owner merged the release'"
has "M13b: ... then the page says two" "delivery of 2 tasks is not known" page13

echo "--- R11. the delivery is computed from the main branch as it is now: a direct merge counts, a revert or a reset takes it out again"
way13 direct; python3 - "$W13/landed/02--dev.json" "$(d13 rev-parse t2)" <<'PY'
import json, sys
r = json.load(open(sys.argv[1])); r["head"] = sys.argv[2]; json.dump(r, open(sys.argv[1], "w"))
PY
d13 merge -q --no-ff -m "the owner merges the branch of 02" t2 >/dev/null 2>&1; see13 >/dev/null; has "R11: the branch of a task merged into main by itself delivers it, by the commit of its verdict" "02 the commit of its verdict; $" on13
on11() { page13 | grep -o "On main: [0-9]*" | head -1; }
way13 back; d13 merge -q --no-ff -m release "$X2" >/dev/null; see13 >/dev/null; d13 revert -m 1 --no-edit "$X2" >/dev/null 2>&1
has "R11: a merge that main reverted is not there any more, and the save says which revert" "^READ FROM GIT the branch main holds 1 tasks less at .*: 02 (taken back by $(d13 rev-parse --short=12 way))" see13
has "R11: ... the page counts it out" "^On main: 1$" on11
d13 revert --no-edit way >/dev/null 2>&1; see13 >/dev/null; has "R11: ... a revert of the revert brings it back" "^On main: 2$" on11
( d13 revert -m 1 --no-edit "$(d13 rev-list --merges --first-parent way | tail -1)" ) >/dev/null 2>&1; see13 >/dev/null; lacks "R11: ... a revert of the whole release takes every task of it out" "On main: [1-9]" page13
way13 words; d13 merge -q --no-ff -m release "$X2" >/dev/null; see13 >/dev/null; ( d13 revert -m 1 --no-commit "$X2"; d13 commit -qm "the second text is gone again" ) >/dev/null 2>&1
has "7: ... in whatever words main took it back: the files say it" "holds 1 tasks less at .*: 02 (taken back by $(d13 rev-parse --short=12 way))" see13
way13 squashback; ( pc13 c "two, as it was settled" "task 03 (#12)" ) >/dev/null 2>&1; see13 >/dev/null; A11="$(on13)"; d13 revert --no-edit way >/dev/null 2>&1; see13 >/dev/null
ok "R11: a squash that was reverted is out too, and it is no doubt" bash -c "[ '$A11' = '03 its request number; ' ] && [ -n \"\$0\" ] && ! grep -q 'On main: [1-9]\|not known' <<< \"\$0\"" "$(page13 | grep "waits* for it")"
way13 pick; ( pc13 z fix "a repair on main alone"; d13 cherry-pick "$X1" t2~1 t2 ) >/dev/null 2>&1; see13 >/dev/null; d13 revert --no-edit way >/dev/null 2>&1; see13 > "$TMP/r11.txt"
has "R11: one of the two commits of a rebased task is reverted: whether it is delivered is not known" "holds 1 tasks less .*02 (git cannot tell any more)" cat "$TMP/r11.txt"
way13 reset; d13 merge -q --no-ff -m release "$X2" >/dev/null; see13 >/dev/null; d13 checkout -q -B way "$X1~1" >/dev/null 2>&1; has "R11: a main branch that was set back holds none of them" "holds 2 tasks less at .*01 (the branch does not hold it any more); 02 (the branch" see13
has "R11: ... the coordinator reads that too" "^THE BRANCH main MOVED: it holds no more task 01 (the branch does not hold it any more), task 02" bash -c "cd '$W13' && python3 team.py brief coordinator"
lacks "R11: ... and a second look says nothing new" "READ FROM GIT" see13

echo "--- R13. git is read by bytes, one commit of several is no proof, and a reader that fails stops no save"
way13 subject; ( d13 merge --squash dev; d13 commit -qm "$(printf 'Release 1\xe2\x80\xa8second \x0bline')" ) >/dev/null 2>&1; see13 > "$TMP/r13.txt"
ok "R13: a subject that holds a line separator is one subject" bash -c "! grep -q Traceback '$TMP/r13.txt'"; has "R13: ... and the delivery is read" "^01 the same files; 02 the same files; 03 the same files; $" on13
way13 half; ( d13 checkout -qB halves "$X1"; pc13 p one "task 02, first half"; pc13 q one "task 02, second half" ) >/dev/null 2>&1; H13="$(d13 rev-parse halves)"; d13 checkout -q way 2>/dev/null; python3 - "$W13/landed" "$H13" "$X3" <<'PY'
import json, sys
p = sys.argv[1] + "/02--dev.json"; r = json.load(open(p)); r.update(commit=sys.argv[2], head=sys.argv[2], pr=""); json.dump(r, open(p, "w"))
PY
d13 push -qf origin "$H13:refs/heads/dev" 2>/dev/null; ( pc13 z fix "a repair on main alone"; d13 cherry-pick halves ) >/dev/null 2>&1; see13 > "$TMP/r13.txt"
lacks "R13: a task that came to dev without a merge commit: its last commit alone on main is no proof that the whole task is there" "02 the same changes" on13
has "R13: ... it is said to be not known, with the reason" "^DELIVERY NOT KNOWN 02: .*does not say whether the task was more than this commit" cat "$TMP/r13.txt"
way13 dev; d13 merge -q --no-ff -m release "$X2" >/dev/null; d13 push -q origin :refs/heads/dev 2>/dev/null; see13 > "$TMP/r13.txt"; ok "R13: a branch that is not there is said, never a traceback" bash -c "! grep -q Traceback '$TMP/r13.txt'"
d13 push -q origin "$X3:refs/heads/dev" 2>/dev/null; way13 save; ( cd "$W13" && echo coordinator > .role && python3 team.py status coordinator --doing x --next y ) >/dev/null 2>&1
mkdir -p "$TMP/r13bin"; printf '#!/bin/sh\ncase " $* " in *" --from-git "*) echo "ValueError: planted" >&2; exit 1;; esac\nexec %s "$@"\n' "$(command -v python3)" > "$TMP/r13bin/python3"; chmod +x "$TMP/r13bin/python3"
has "R13: a reading step that breaks is shown as a fault with its reason" "^FAULT landed failed in this save, and the save goes on without it: .*planted" bash -c "cd '$W13' && PATH='$TMP/r13bin:'\"\$PATH\" ./sync.sh coordinator x 2>&1"


echo "--- M12. one line of descent for each shared document: a second batch stands on the first until that one is merged"
mk m12; tq coordinator card coordinator 02 --needs none --replace-needs --lane 1; sq coordinator; W12="$TMP/m12w"; mkdir -p "$W12"
do_report 01 builder-1; do_pass 01; do_land 01; do_report 02 builder-1; do_pass 02; do_land 02; pull release-docs
cp -R "$C/release-docs" "$W12/state"; git init -q -b dev "$W12/code"; g12() { git -C "$W12/code" -c user.email=t@t -c user.name=t "$@"; }
( mkdir "$W12/code/.claude" "$W12/code/docs"; echo x > "$W12/code/.claude/x"; echo "A guide." > "$W12/code/README.md"; echo "A guide." > "$W12/code/docs/GUIDE.md"; echo "- a" > "$W12/code/CHANGELOG.md"
  g12 add -A; g12 commit -qm base; g12 checkout -qb batch1; echo "One." >> "$W12/code/README.md"; g12 commit -qam one; g12 checkout -q dev; g12 checkout -qb beside; echo "Two." >> "$W12/code/README.md"; g12 commit -qam two
  g12 checkout -q batch1; g12 checkout -qb after; echo "Two." >> "$W12/code/README.md"; g12 commit -qam two; g12 checkout -q dev; g12 checkout -qb old; echo "Four." >> "$W12/code/README.md"; g12 commit -qam four; g12 checkout -q dev ) >/dev/null 2>&1
w12() { ( cd "$W12/code" && python3 ../state/team.py "$@" 2>&1 ); }; c12() { g12 rev-parse "$1"; }; upd12() { w12 doc release-docs "$1" --file "$2" --state updated --commit "$3"; }
base12() { python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['files'][sys.argv[2]].get('base'))" "$W12/state/docs/$1.json" "$2"; }
( cd "$W12/state" && python3 team.py setting coordinator --key merge.dev --value dev ) >/dev/null 2>&1; echo release-docs > "$W12/state/.role"
python3 - "$W12/state/config.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c.setdefault("merge", {})["dev"] = "dev"; json.dump(c, open(sys.argv[1], "w"))
PY
has "M12: before the work, the document owner reads what its branch is cut from" "documents of task 01: .*; cut from dev" w12 due release-docs
ok "M12: the first batch is recorded" upd12 01 README.md "$(c12 batch1)"
has "M12: ... and the next one is to be cut from it, said before the work" "documents of task 02: .*README.md: cut from $(c12 batch1) (batch of task 01, not merged yet)" w12 due release-docs
has "M12: a second batch cut beside the first is refused, and the commit to start from is named" "^REFUSED.*README.md.*does not hold $(c12 batch1).*Cut the branch from $(c12 batch1)" upd12 02 README.md "$(c12 beside)"
ok "M12: another document has no open line: accepted" upd12 02 docs/GUIDE.md "$(c12 beside)"
ok "M12: cut from the first batch: accepted" upd12 02 README.md "$(c12 after)"
has "M12: ... the record holds what it stands on" "^$(c12 batch1)$" base12 02 README.md
ok "M12: a task records its own document again, also from another line" upd12 02 README.md "$(c12 after)"
python3 - "$W12/state" "$(c12 after)" <<'PY'
import json, sys
for t in ("01", "02"):
    d = json.load(open(f"{sys.argv[1]}/docs/{t}.json"))
    json.dump({"task": t, "branch": "dev", "commit": sys.argv[2], "for": "documents", "covers": [f["commit"] for f in d["files"].values() if f["commit"]], "by": "merger", "time": "2026-01-01T00:00Z"}, open(f"{sys.argv[1]}/landed/{t}--dev--documents.json", "w"))
PY
( g12 merge -q --no-ff -m "the batches" after; g12 checkout -qb later; echo "Three." >> "$W12/code/README.md"; g12 commit -qam three; g12 checkout -q dev ) >/dev/null 2>&1
has "M12: after the merge of the batches the development branch is the base again" "documents of task 02: .*; cut from dev" w12 due release-docs
ok "M12: ... and a commit cut from it is accepted" upd12 02 README.md "$(c12 later)"
has "R10: ... one cut before the merge is not: it lacks a batch that the branch holds" "^REFUSED README.md was updated for task 01 .* which dev holds by now" upd12 02 README.md "$(c12 old)"
python3 - "$W12/state" "$(c12 batch1)" "$(c12 after)" <<'PY'
import json, os, sys
d = json.load(open(f"{sys.argv[1]}/docs/02.json")); d["files"]["README.md"].update(commit=sys.argv[3], time="2026-01-01 00:00 UTC", at=""); json.dump(d, open(f"{sys.argv[1]}/docs/02.json", "w"))
os.remove(f"{sys.argv[1]}/landed/01--dev--documents.json")   # the merge is recorded for the second batch only, which holds the first
PY
cat > "$TMP/new12.py" <<'PY'
import team_docs as d
line = d.batches()["README.md"]
print([(b["task"], bool(b["merged"])) for b in d.newest(line, "03", d.repository(None))], "|", d.based_on({"README.md": line}, ["README.md"], "03"))
PY
cp "$TMP/new12.py" "$W12/state/new12.py"
has "R10: the base is the newest batch by descent in git, not by the order of the records: the open first one is held by the merged second" "| cut from dev$" bash -c "cd '$W12/code' && python3 ../state/new12.py"; rm -f "$W12/state/new12.py"
mv "$W12/code/.git" "$W12/code/.gone"; ok "M12: with no repository at hand it is accepted" upd12 01 README.md c0ffee9
has "M12: ... and marked" "^not checked$" base12 01 README.md; mv "$W12/code/.gone" "$W12/code/.git"

echo "--- R10. the one line of a document is checked where two saves meet"
C="$TMP/m12"; git init -q --bare "$TMP/r10.git"; tq coordinator setting coordinator --key merge.dev --value dev; sq coordinator
for R in release-docs coordinator; do pull "$R"; mkdir -p "$TMP/r10$R"; cp -R "$C/$R" "$TMP/r10$R/state"; done
( git init -q -b dev "$TMP/r10s" && cd "$TMP/r10s" && git config user.email t@t && git config user.name t && mkdir .claude && echo x > .claude/x && echo "A guide." > README.md && git add -A && git commit -qm base && git push -q "$TMP/r10.git" dev ) >/dev/null 2>&1
for R in release-docs coordinator; do git clone -q -b dev "$TMP/r10.git" "$TMP/r10$R/code" 2>/dev/null; ( cd "$TMP/r10$R/code" && git config user.email t@t && git config user.name t && git checkout -qb "docs-$R" && echo "$R" >> README.md && git commit -qam "$R" && git push -q origin "docs-$R" ) >/dev/null 2>&1; done
r10() { local R="$1"; shift; ( cd "$TMP/r10$R/code" && git fetch -q origin; "$@" 2>&1 ); }; at10() { git -C "$TMP/r10$1/code" rev-parse HEAD; }
ok "R10: two roles record one document for two tasks, each in its own folder" r10 release-docs python3 ../state/team.py doc release-docs 01 --file README.md --state updated --commit "$(at10 release-docs)"
ok "R10: ... each command alone is right" r10 coordinator python3 ../state/team.py doc coordinator 02 --file README.md --state updated --commit "$(at10 coordinator)"
has "R10: ... the first save is shared" "^State saved" bash -c "cd '$TMP/r10release-docs/state' && ./sync.sh release-docs t"
has "R10: ... the second one is refused where the lines meet, with the commit to start from" "REFUSED 1: .*two open lines of one document. Cut the branch from $(at10 release-docs)" bash -c "cd '$TMP/r10coordinator/state' && ./sync.sh coordinator t"
has "R10: ... and nothing of it is shared" "^None$" bash -c "cd '$TMP/r10release-docs/state' && git pull -q --rebase origin team-state; python3 -c \"import json, os; print(json.load(open('docs/02.json'))['files'].get('README.md') if os.path.exists('docs/02.json') else None)\""
( cd "$TMP/r10coordinator/code" && git rebase -q "$(at10 release-docs)" || { printf 'A guide.\nboth\n' > README.md; git add README.md; GIT_EDITOR=true git rebase --continue; } ) >/dev/null 2>&1
ok "R10: ... cut from the first it is accepted" r10 coordinator python3 ../state/team.py doc coordinator 02 --file README.md --state updated --commit "$(at10 coordinator)"
has "R10: ... and saved" "^State saved" bash -c "cd '$TMP/r10coordinator/state' && python3 team.py unsaved coordinator --drop 1 --reason 'cut again' >/dev/null 2>&1; ./sync.sh coordinator t"

# --- M16: the limit on open questions counts what holds work; the rest goes on under its default ---
whole; fi

if part 8; then
echo "--- M16. a question to the owner stops what it holds and nothing else; the limit counts the questions that hold work"
mk m16; tq coordinator setting coordinator --key schedule --value coordinator; tq coordinator card coordinator 02 --needs none --replace-needs; sq coordinator
q16() { t coordinator owner coordinator --ask "$1" --recommend yes --default "the first text is used" "${@:2}"; }; id16() { grep -l "$1" "$C"/coordinator/owner/Q*.json | grep -v answer | head -1 | sed 's|.*/||; s|\.json$||'; }
try16() { t coordinator card coordinator 02 --status "In progress" --held-by builder-2 --dry-run; }
for I in one two three four five; do q16 "which colour for page $I" >/dev/null; done
lacks "M16: five questions with a default that hold nothing stop no start" "REFUSED" try16
has "M16: ... and all five stay on the list of what waits for a person" "which colour for page five" t coordinator brief coordinator
has "M16: a question about a task holds it when nothing else is said, and the command says so" "^It holds task 03" q16 "which text for task three" --task 03
has "M16: with a word it holds nothing" "^It holds nothing" q16 "which font for task two" --task 02 --holds none
lacks "M16: ... so the task it is about starts" "REFUSED" try16
lacks "M16: ... and the task does not count as waiting for the owner" "WAITS task 02.*owner" t coordinator next --all
for I in six seven; do q16 "which rule for part $I" --task 03 >/dev/null; done
has "M16: from two below the limit the brief shows the wall" "^OWNER QUESTIONS 3 of 5 that hold work" t coordinator brief coordinator
q16 "which rule for part eight" --task 02 >/dev/null; q16 "which rule for part nine" --task 03 >/dev/null
has "M16: the fifth that holds work stops the next start, and names the question that frees the most" "REFUSED.*5 questions wait for the owner and hold work (limit 5).*$(id16 'part eight')" try16
tq coordinator owner coordinator --answer "$(id16 'part eight')" --text "the first"; lacks "M16: one answer opens the start again" "REFUSED" try16
has "M16: a question may hold all work, and says so" "^It holds all work" q16 "may the work go on at all" --holds all
has "M16: ... then no card starts, whatever the count" "REFUSED.*holds all work" try16
has "M16: ... and the list of ready cards gives the same reason" "WAITS task 02.*holds all work" t coordinator next --all
tq coordinator owner coordinator --answer "$(id16 'go on at all')" --text "yes"
Q16="$(id16 'page one')"; refused "M16: a question of today is not closed by its default" t coordinator owner coordinator --default-stands "$Q16"
( cd "$C/coordinator" && for I in one "part six"; do python3 -c "import json, sys; p = 'owner/' + sys.argv[1] + '.json'; d = json.load(open(p)); d['time'] = '2026-01-01 00:00 UTC'; json.dump(d, open(p, 'w'), indent=2)" "$(id16 "$([ "$I" = one ] && echo 'page one' || echo "$I")")"; done )
has "M16: after a day a question that holds nothing is listed as under its default" "page one.*under its default since 2026-01-01" t coordinator brief coordinator
refused "M16: one that holds a task is not closed by its default" t coordinator owner coordinator --default-stands "$(id16 'part six')"
ok "M16: the coordinator closes the other as: the default stands" t coordinator owner coordinator --default-stands "$Q16"
has "M16: ... and that is never written as the owner's words" "$Q16 .*answer: checked: default stands" t coordinator owner coordinator
tq coordinator owner coordinator --answer "$(id16 'part seven')" --text "the second"; q16 "which word for task two" --task 02 >/dev/null; python3 - "$C/coordinator" "$(id16 'which word')" <<'PY'
import json, sys
p = f"{sys.argv[1]}/owner/{sys.argv[2]}.json"; d = json.load(open(p)); d.pop("holds", None); json.dump(d, open(p, "w"), indent=2)
PY
lacks "R16: a question of version 3.0, whose record does not say what it holds, holds nothing: its default applies" "REFUSED" try16
tq coordinator setting coordinator --key owner_items_max --value 99; q16 "blue or green" --holds none --waiting builder-1 >/dev/null
lacks "R16: a question that holds nothing makes nobody wait, whoever is named with it" "waits for the owner\|waiting" bash -c "cd '$C/coordinator' && python3 -c \"from team_owner import waiting; print('builder-1 waiting' if 'builder-1' in waiting()[1] else 'at work')\""
for I in 1 2 3; do python3 - "$C/coordinator" "$I" <<'PY'
import json, sys
i = f"Q20260101T00000{sys.argv[2]}Z-coordinator-000{sys.argv[2]}"
json.dump({"id": i, "time": "2026-01-01 00:00 UTC", "role": "coordinator", "question": f"Old question {sys.argv[2]}?", "options": "", "recommend": "blue", "default": "blue", "task": "02", "waiting": []}, open(f"{sys.argv[1]}/owner/{i}.json", "w"))
PY
done; tq coordinator baseline coordinator > /dev/null; lacks "R16: after the upgrade the questions of version 3.0 hold nothing, as they did there" "REFUSED.*Old question\|REFUSED.*000[123]" try16
ok "R16: ... each says so in its own record, and a second upgrade lists none of them" bash -c "cd '$C/coordinator' && [ \"\$(grep -l '\"holds\": \"none\"' owner/Q20260101*.json | wc -l)\" -eq 3 ] && ! python3 team.py baseline coordinator | grep -q 'Old question'"


# --- M15: two kinds of hold. A file a card only adds lines to does not keep another card that only adds to it waiting ---
echo "--- M15. two kinds of hold: cards that only add lines to one file run side by side, and the promise is checked in git"
mk m15; W15="$TMP/m15w"; mkdir -p "$W15"; cp -R "$C/coordinator" "$W15/state"; rm -f "$W15/state/.role"; git init -q -b dev "$W15/code"; g15() { git -C "$W15/code" -c user.email=t@t -c user.name=t "$@"; }; c15() { g15 rev-parse "$1"; }
( mkdir -p "$W15/code/.claude" "$W15/code/src"; echo x > "$W15/code/.claude/x"; printf 'one\ntwo\n' > "$W15/code/src/index.py"; g15 add -A; g15 commit -qm base; g15 checkout -qb adds; echo three >> "$W15/code/src/index.py"; g15 commit -qam three
  g15 checkout -q dev; g15 checkout -qb changes; printf 'one\nTWO\nthree\n' > "$W15/code/src/index.py"; g15 commit -qam change; g15 checkout -q dev ) >/dev/null 2>&1
w15() { ( cd "$W15/code" && python3 ../state/team.py "$@" 2>&1 ); }; wq15() { w15 "$@" >/dev/null 2>&1; }; q15() { w15 card coordinator "$@"; }
wq15 setting coordinator --key merge.dev --value dev; wq15 setting coordinator --key schedule --value coordinator; wq15 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; wq15 card builder-1 01 --step "3 Report"
start15() { w15 card coordinator 02 --status "In progress" --held-by builder-2 --dry-run; }
wq15 card coordinator 01 --adds src/index.py; wq15 card coordinator 02 --needs none --replace-needs --holds src/t02 --adds src/index.py
lacks "M15: a card starts while another one only adds to the same file, as it does itself" "REFUSED" start15
refused "M15: a path stands in one of the two lists, never in both" q15 02 --holds src/index.py
wq15 card coordinator 02 --holds src/index.py --adds none; has "M15: a card that holds the file waits for one that adds to it" "REFUSED.*task 01 is in work and holds the same files" start15
wq15 card coordinator 02 --holds src/t02 --adds src/index.py; wq15 card coordinator 01 --holds src/index.py --adds none; has "M15: ... and one that adds waits for one that holds it" "REFUSED.*task 01 is in work and holds the same files" start15
wq15 card coordinator 01 --holds src/t01 --adds src/index.py
has "M15: a card that only adds touches the component of the file" "^\['web'\]$" bash -c "cd '$W15/state' && python3 -c \"from team_arch import card_components as c; print(c({'adds': ['src/index.py']}, {'web': {'paths': ['src/*']}}))\""
fin15() { local CO="$1"; shift; w15 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit="$CO" --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" "$@"; }
has "M15: a report whose commit changes a line of a file it only adds to is refused, with the file and the way out" "^REFUSED.*src/index.py.*--holds" fin15 "$(c15 changes)" --dry-run
lacks "M15: ... one that added lines only is taken" "REFUSED" fin15 "$(c15 adds)" --dry-run
printf 'one\ntwo' > "$W15/code/src/nonl.py"; ( g15 add -A; g15 commit -qm nonl; g15 checkout -qb ends; printf '\nthree\n' >> "$W15/code/src/nonl.py"; g15 commit -qam three; g15 checkout -q dev; g15 checkout -qb cuts; printf 'one\nthree\n' > "$W15/code/src/nonl.py"; g15 commit -qam cut; g15 checkout -q dev ) >/dev/null 2>&1
wq15 card coordinator 01 --adds src/nonl.py; lacks "R15: a line added after a last line that has no end is an added line" "REFUSED" fin15 "$(c15 ends)" --dry-run
has "R15: ... a line that goes is still seen there" "^REFUSED.*src/nonl.py" fin15 "$(c15 cuts)" --dry-run; wq15 card coordinator 01 --adds src/index.py
mv "$W15/code/.git" "$W15/code/.gone"; lacks "M15: without a repository at hand the report is taken" "REFUSED" fin15 "$(c15 changes 2>/dev/null || git --git-dir="$W15/code/.gone" rev-parse changes)"
has "M15: ... it says that the promise was not checked" '"adds": "not checked"' bash -c "cat '$W15'/state/messages/*-builder-1-*.json"
wq15 route coordinator 01; wq15 route coordinator 01; has "M15: ... and the reviewer reads that the check is its own" "only adds lines to src/index.py" bash -c "cat '$W15/state/tasks/01.json'"
mv "$W15/code/.gone" "$W15/code/.git"; V15="$(c15 changes)"; wq15 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit "$V15"
has "M15: a PASS on a commit that changes such a line is refused too" "^REFUSED.*src/index.py" w15 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit="$V15" --body V
has "R15: a path is kept in one form, whatever form it was given in" "\"src/x.py\"" bash -c "cd '$W15/state' && python3 team.py card coordinator 02 --holds ./src//x.py >/dev/null 2>&1; cat tasks/02.json"
refused "R15: ... so the same file in the other list is seen" q15 02 --adds src/../src/x.py
refused "R15: a path that leaves the project" q15 02 --holds ../other/x.py
has "R15: two forms of one path in the records of two cards are one file" "^True$" bash -c "cd '$W15/state' && python3 -c \"from team_check import overlap; print(bool(overlap({'holds': ['./src/x.py'], 'task': '1'}, {'holds': ['src/x.py'], 'task': '2'})))\""


# the row a file forces is said before the work starts, and so is what the start of a card holds up
for T in 11 12 13 14; do wq15 card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --holds "src/all.py,src/t$T" --uses none --lane 1; done; wq15 card coordinator 15 --title "Task 15" --goal "command 15 works" --reviewer reviewer-1 --holds src/t15 --uses none --needs 14
has "M15: the plan names a file that ties many cards into one row" "^FORCED ROW src/all.py: 4 open cards hold it, one after another" w15 plan
( cd "$W15/code"; i=0; while [ $i -lt 401 ]; do echo "x = $i"; i=$((i+1)); done > src/all.py; git add -A; git -c user.email=t@t -c user.name=t commit -qm long ) >/dev/null 2>&1
has "M15: ... and says when the file is over the size limit already" "^FORCED ROW src/all.py: 4 .*over the size limit" w15 plan
for T in 11 14; do wq15 criterion coordinator $T --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so"; wq15 list-check product-manager $T --result pass --evidence "the checker agent read every point"; wq15 list-final coordinator $T --traits 'none: the tool is tested'; wq15 list-read reviewer-1 $T; done
has "M15: the start of a small card names the larger one it holds up by a file" "^HOLDS UP task 14 (1 behind): same file" w15 card coordinator 11 --status "In progress" --held-by builder-1 --dry-run
has "M15: ... the list of ready cards says it before" "^READY task 11.*HOLDS UP task 14 (1 behind): same file" w15 next --all
has "M15: ... and the coordinator's brief" "HOLDS UP task 14 (1 behind): same file" w15 brief coordinator
wq15 card coordinator 11 --status "In progress" --held-by builder-1
has "M15: afterwards the larger one is listed as ready, with its files held" "^HOLDS BACK 1: task 14 waits for .*files.*task 11" w15 brief coordinator
has "M15: ... with a reason of its own in the plan" "task 14 (files): task 11 is in work and holds the same files" w15 plan --next
printf 'task,adds\n12,src/index.py\n' > "$W15/a.csv"; ok "M15: many cards take the field from a file" w15 cards coordinator --from "$W15/a.csv"
printf 'task,title,goal,adds to\n31,T31,"command 31 works","src/index.py"\n' > "$W15/p.csv"; has "M15: ... and so does an imported plan" "src/index.py" bash -c "cd '$W15/state' && python3 import_plan.py coordinator ../p.csv >/dev/null 2>&1; python3 -c \"import json; print(json.load(open('tasks/31.json')).get('adds'))\""
wq15 card coordinator 12 --adds src/t11; has "M15: a card in work whose hold comes to clash with another one says so" "^WARNING task 11 .*task 01" bash -c "cd '$W15/code' && python3 ../state/team.py card coordinator 11 --holds src/index.py,src/t11 2>&1"

# --- M18: how deep the plan is, and why each need is there ---
echo "--- M18. how deep the plan is, and why each need is there: three numbers, a reason for a need, and where to look first"
W18="$TMP/m18"; mkdir -p "$W18"; cp "$SRC"/team*.py "$ROOMY" "$SRC"/import_*.py "$W18/"; w18() { ( cd "$W18" && python3 team.py "$@" 2>&1 ); }; wq18() { w18 "$@" >/dev/null 2>&1; }
wq18 setting coordinator --key host --value local; wq18 role coordinator --name builder-1 --model sonnet --lane 1; wq18 status builder-1 --doing ready --next wait; wq18 status coordinator --doing planning --next wait
k18() { local T="$1" NEED="$2"; shift 2; wq18 card coordinator "$T" --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --lane 1 --uses none --needs "$NEED" --holds "src/t$T" "$@"; }
k18 P1 none; for I in 2 3 4 5 6 7 8; do k18 P$I P$((I-1)); done; k18 Q1 none; k18 Q2 P1,Q1 --holds src/tP1; k18 Q3 Q2
has "M18: the plan says three numbers: the longest chain, what can start, what lies within five steps" "^PLAN ORDER: longest chain 8, 2 can start (no open need), 9 within five steps" w18 plan
has "M18: ... the cycle says the same" "^PLAN ORDER: longest chain 8, 2 can start (no open need), 9 within five steps" w18 cycle
wq18 board; ( cd "$W18" && python3 -c "import team_board, team_dash" ); has "M18: ... and so does the page" "longest chain 8, 2 can start (no open need), 9 within five steps" bash -c "cd '$W18' && cat DASHBOARD.html"
has "M18: the needs to look at first are those that alone keep a card waiting, the most tasks behind it first" "^  task P2 needs task P1; task P3 needs task P2; task P4 needs task P3" w18 plan
has "M18: ... and one that frees nothing alone comes last" "^  task Q2 needs task Q1$" bash -c "cd '$W18' && python3 team.py plan --all | grep '^  task .* needs task' | tail -1"
has "M18: ... and the plan says what they could free at most, as a bound" "At most 10 cards could start if none of them were real: a bound, not a result" w18 plan
ok "M18: a need carries its reason" w18 card product-manager P2 --needs-why "P1=the table format P1 writes"
lacks "M18: ... then it is no longer on the list" "task P2 needs task P1" w18 plan --all
refused "M18: a reason for a need the card does not have" w18 card product-manager P2 --needs-why "P7=the table format"
refused "M18: a reason without a text" w18 card product-manager P3 --needs-why "P2"
wq18 card product-manager P2 --needs Q1 --replace-needs; wq18 card product-manager P2 --needs P1 --replace-needs; has "M18: a need that was taken off takes its reason with it" "task P2 needs task P1" w18 plan --all
wq18 role coordinator --name builder-2 --model sonnet --lane 1; wq18 status builder-2 --doing ready --next wait
( cd "$W18" && python3 -c "import json
for t in ('P1', 'Q1'): p = f'tasks/{t}.json'; d = json.load(open(p)); d.update(status='In progress', step='3 Report', held_by='builder-1', builder='builder-1'); json.dump(d, open(p, 'w'))" )
has "M18: where builders have room and nothing can start, the line says that more builders change nothing" "^PLAN ORDER: .* 0 can start .*more builders change nothing" w18 plan
printf 'id,title,goal\nL-P1,L part 1,"the first part of L works"\nL-P2,L part 2,"the second part of L works"\n' > "$W18/parts.csv"
has "M18: the import makes no need between the parts of one card that the plan does not name" "^\[\]$" bash -c "cd '$W18' && python3 import_plan.py coordinator parts.csv >/dev/null 2>&1; python3 -c \"import json; print(json.load(open('tasks/L-P2.json'))['needs'])\""

# --- M19: an assign carries the rules in force, and the tool knows who runs the full check ---
echo "--- M19. an assign carries the rules in force, the tool knows who runs the full check, and the use of the queue is a number"
mk m19; lesson19() { tq coordinator lesson coordinator --check "none: a person looks at it" "$@"; }
lesson19 --text "a builder leaves the release notes alone and reports what belongs there" --scope role:builder
lesson19 --text "each output names the unit of every number it prints" --scope depth:standard
lesson19 --text "documents tasks run the link checker before the report" --scope kind:documents
lesson19 --text "the reviewer reads the plan of the task before its code" --scope role:reviewer
sq coordinator; ids19() { ( cd "$C/$1" && python3 -c "
import glob, json, sys
m = [r for r in (json.load(open(p)) for p in sorted(glob.glob('messages/*.json'))) if r['type'] == 'assign' and r['to'] == sys.argv[1] and r['task'] == sys.argv[2]]; print(m[-1].get('rules'))" "$1" "${2:-01}" ); }
tq coordinator card coordinator 04 --title "Task 04" --goal "command 04 works" --reviewer reviewer-1 --lane 2 --holds src/t04 --uses none
tq coordinator criterion coordinator 04 --id A1 --text "command 04 prints the expected output of the day" --check "run the command" --expect "the output says so"; lok 04; sq coordinator; pull builder-2
has "M19: the assign of the scheduler carries the ids of the rules for this role and this task, and no others" "^\['L1', 'L2'\]$" ids19 builder-2 04
has "M19: the brief of the receiver prints their text from the rule records" "^RULES of task 04: L1: a builder leaves the release notes alone.*L2: each output names the unit" t builder-2 brief builder-2
do_report 01 builder-1; pull reviewer-1; has "M19: ... the assign of the review carries those of the reviewer" "^\['L2', 'L4'\]$" ids19 reviewer-1
tq coordinator send coordinator --to builder-1 --type assign --task 01 --subject "look at the second point once more"; sq coordinator; pull builder-1
has "M19: ... and so does an assign that the coordinator writes by hand" "^\['L1', 'L2'\]$" ids19 builder-1
tq coordinator lesson coordinator --retire L2 --reason "the output check does it now"; sq coordinator; pull reviewer-1
has "M19: a rule that was retired later is shown as retired" "^RULES of task 01: .*L2 (retired)" t reviewer-1 brief reviewer-1
refused "M19: a rule for a kind of role that does not exist" t coordinator lesson coordinator --text "nobody at all reads this long rule here" --scope role:pilot --check "none: a person looks at it"
tq coordinator lesson coordinator --text "the guide names each example with its input" --scope role:documents --check "none: a person looks at it"; sq coordinator; do_pass 01; do_land 01
has "R17: a role that holds no card reads the rules for its part of the task too" "^RULES of task 01: .*the guide names each example" t release-docs brief release-docs
Q19="$TMP/q19"; mkdir -p "$Q19"; tq coordinator setting coordinator --key depth.standard.faults --value no; tq coordinator setting coordinator --key checks.full.all --value "touch $Q19/ran"; tq coordinator setting coordinator --key checks.quick.unit --value true; sq coordinator
for R in builder-1 reviewer-1 merger; do pull "$R"; cp "$SRC/checks.sh" "$C/$R/"; done
c19() { ( cd "$Q19" && rm -f ran && bash "$C/$1/checks.sh" "${@:2}" 2>&1 ); }; F19() { c19 "$1" full "$C/$1/config.json"; }
has "M19: a builder that starts the full check is refused, with who runs it and the way out" "^REFUSED.*not for builder-1.*reviewer.*checks.sh quick.*checks.sh run -- " F19 builder-1
ok "M19: ... nothing ran" [ ! -e "$Q19/ran" ]
ok "M19: the reviewer and the merge role run it" bash -c "cd '$Q19' && bash '$C/reviewer-1/checks.sh' full '$C/reviewer-1/config.json' && bash '$C/merger/checks.sh' full '$C/merger/config.json'"
ok "M19: with a named reason the builder runs it as a heavy run" c19 builder-1 run "$C/builder-1/config.json" -- bash "$C/builder-1/checks.sh" full "$C/builder-1/config.json"
tq coordinator setting coordinator --key checks.full_by --value '["builder", "reviewer"]'; sq coordinator; pull builder-1
ok "M19: who runs it is a setting (checks.full_by)" F19 builder-1; undo coordinator
( cd "$C/coordinator" && mkdir -p checked && python3 - <<'PY'
import json, time
for n, (end, minutes, command, run) in enumerate(((5, 30, "full", "a"), (5, 30, "full", "a"), (40, 40, "full", "b"), (1, 9, "quick", "c"), (300, 60, "full", "d"))):
    json.dump({"task": "01", "commit": "c0ffee1", "tree": "", "result": "pass", "command": command, "minutes": minutes, "by": "merger", "time": "2026-01-01 00:00 UTC", "at": time.time() - end * 60, "run": run, "host": "one"}, open(f"checked/01--merger--c0ffee{n}.json", "w"))
PY
)
has "M19: the cycle says how much of the last hour the queue was in use: a run for two tasks counts once, a quick one not" "^QUEUE used 50 of the last 60 minutes.*more work in progress brings nothing" t coordinator cycle
has "M19: ... and so does the page" "QUEUE used 50 of the last 60 minutes" bash -c "cd '$C/coordinator' && python3 team.py board >/dev/null 2>&1; cat DASHBOARD.html"

whole; fi

if part 9; then
echo "--- R19. a card has a reviewer who can review it, a card that cannot move on is named, and a printed command is taken as printed"
team r19 base
refused "R19: after the start the builder of a task does not become its reviewer" t coordinator card coordinator 01 --reviewer builder-1
refused "R19: ... nor does its reviewer become its builder" t coordinator card coordinator 01 --held-by reviewer-1 --reason "the builder is not there today"
edit coordinator 01 '{"reviewer": "builder-1"}'; has "R19: ... nor by hand: the save refuses it" "^REFUSED tasks/01.json: the reviewer of a task is never its builder" s coordinator; undo coordinator
tq coordinator card coordinator 02 --needs none --replace-needs --reviewer builder-2; refused "R19: ... nor at the start" t coordinator card coordinator 02 --status "In progress" --held-by builder-2; undo coordinator
do_report 01 builder-1; pull reviewer-1; pull coordinator; refused "R19: ... nor while it is in review" t coordinator card coordinator 01 --reviewer builder-1
edit coordinator 01 '{"reviewer": "builder-1"}'; raw coordinator   # as an earlier version let it through
has "R19: a card in review whose reviewer built it is named by the cycle, with the way on" "OWED route: task 01 .*its reviewer builder-1 is its builder too.*team.py card coordinator 01 --reviewer" t coordinator cycle
ok "R19: ... another reviewer is named" t coordinator card coordinator 01 --reviewer reviewer-1; edit coordinator 01 '{"held_by": "reviewer-1"}'; raw coordinator
lacks "R19: ... and then it is not named any more" "OWED route: task 01" t coordinator cycle
# With a code host: what the tool prints is what it takes, for a merge into either branch.
tq coordinator project coordinator --host github --builders dev-a --reviewers rev-b; sq coordinator; pull reviewer-1; do_pass 01
tq reviewer-1 approval reviewer-1 01 --pr 7 --author dev-a --approver rev-b --commit c0ffee1; sq reviewer-1; pull merger
filled() { printf '%s\n' "$1" | grep -o "team.py landed merger .*" | sed -n 1p | sed -e 's/--pr N/--pr 7/' -e 's/<development branch>/dev/' -e "s/<merge commit>/$2/" -e 's/<the commit of the PASS>/c0ffee1/' -e "s/<the owner's words>/ship it/" -e 's/ NN / 01 /' -e 's/ for each.*//' -e 's/: every point passes.*//' -e 's/ \[chain.*//'; }
CMD19="$(filled "$(t merger due merger)" a000001)"
has "R19: the merge that is due prints its record as a whole command, and that is accepted" "^Task 01 recorded as merged into dev at a000001 (request 7)" bash -c "cd '$C/merger' && python3 $CMD19"; sq merger
pull coordinator; edit coordinator 01 '{"status": "Done", "step": "8 Select next work"}'; CMD19="$(filled "$(t coordinator brief coordinator | grep "^Delivery: ")" a000002)"; ( cd "$C/coordinator" && git checkout -q -- tasks/01.json )   # only finished work is owed there
has "R19: ... so is the one the brief prints for the main branch" "^Task 01 recorded as merged into main at a000002 (request 7)" bash -c "cd '$C/merger' && python3 $CMD19"; sq merger
has "R19: one place prints the command that records a merge" "^team_settings.py$" bash -c "cd '$SRC' && grep -l 'landed [^\"]*--branch' team_*.py"
do_docs 01; pull coordinator; ( cd "$C/coordinator" && python3 -c "
import json
d = json.load(open('docs/01.json')); d['files']['README.md']['by'] = 'reviewer-1'; json.dump(d, open('docs/01.json', 'w'), indent=2)" ); raw coordinator
has "R19: a card whose reviewer wrote one of its documents waits for a check nobody can make: the cycle names it" "OWED route: task 01 .*its reviewer reviewer-1 wrote a document of it.*--reviewer" t coordinator cycle
tq coordinator card coordinator 01 --reviewer reviewer-2; sq coordinator; pull reviewer-2; tq reviewer-2 read reviewer-2; tq reviewer-2 docs-check reviewer-2 01 --evidence "every sentence is backed by the verdict"; sq reviewer-2; tq coordinator route coordinator 01; sq coordinator
has "R19: ... with another reviewer it is Done" "CARD 01: Done" card 01

# R20: nothing starts against the owner's word, a need or a limit, by whatever way a start is made, also from a folder that has not seen the word yet.
team g20 base
tq coordinator role coordinator --name builder-2 --model sonnet --lane 9
for T in 04 05; do tq coordinator card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --lane 2 --holds "src/t$T" --uses none
  tq coordinator criterion coordinator $T --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so"; done
lok 04; tq coordinator role coordinator --name builder-2 --model sonnet --lane 2; raw coordinator; pull coordinator
hold20() { # hold20 <word> : the coordinator records it
  case "$1" in pause) tq coordinator pause coordinator --owner-said "stop for today" ;; limit) tq coordinator only coordinator --tasks 01 --owner-said "only 01" ;;
    question-all) tq coordinator owner coordinator --ask "Which way do we build the export, as a file or as a page?" --holds all --recommend file --options "file,page" --default file ;;
    question) tq coordinator owner coordinator --ask "Which way do we build the export, as a file or as a page?" --task 04 --recommend file --options "file,page" --default file ;;
    blocked) tq coordinator card coordinator 04 --blocked "the owner thinks" ;; person) tq coordinator card coordinator 04 --person-step "buy the licence" ;;
    need) tq coordinator card coordinator 04 --needs 05 ;; list) tq coordinator criterion coordinator 04 --id A2 --text "command 04 prints nothing on the second day" --check "run it" --expect "no line" ;;
    reviewer) edit coordinator 04 '{"reviewer": ""}' ;; esac; }
state20() { card 04; pull builder-2; ( cd "$C/builder-2" && python3 team.py due builder-2 | grep "Task 04 is yours" ); }
no20() { has "$1: the card is Created" "CARD 04: Specified" card 04; lacks "$1: no assign for it is due" "Task 04 is yours" state20; }
for W in pause limit question-all question blocked person need list reviewer; do
  team "g20h$W" g20; pull builder-1; hold20 $W; raw coordinator
  ( cd "$C/builder-1" && python3 team.py status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; python3 team.py card builder-1 01 --step "3 Report"
    python3 team.py finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" ) > "$C/fin" 2>&1
  has "R20: $W, a hand-over in a folder that has not seen it: the tool starts task 04 there" "SCHEDULED task 04" cat "$C/fin"
  s builder-1 > "$C/save" 2>&1; has "R20: ... the save takes the start back and says why" "WITHDRAWN the start of task 04 for builder-2: ." cat "$C/save"; no20 "R20: ..."
  has "R20: ... the hand-over itself is shared" "CARD 01: In review" card 01
  team "g20c$W" g20; ( cd "$C/product-manager" && git pull -q --rebase origin team-state ) 2>/dev/null; cp -R "$C/coordinator" "$C/old"; hold20 $W; raw coordinator   # the coordinator's own command in a copy one save behind
  ( cd "$C/old" && python3 team.py card coordinator 04 --status "In progress" --held-by builder-2 --step "2 Confirm pickup"; ./sync.sh coordinator x ) > "$C/save" 2>&1
  no20 "R20: $W, the coordinator's own command in a folder that has not seen it"
done
for W in pause limit question-all question blocked; do   # given out before the word came, and not begun
  team "g20s$W" g20; tq coordinator schedule coordinator; sq coordinator; hold20 $W; raw coordinator; pull builder-2
  has "R20: $W, after the assign was shared: \`start\` is refused" "REFUSED" t builder-2 start builder-2 04
  ( cd "$C/builder-2" && python3 team.py status builder-2 --task 04 --step "2 Confirm pickup" --doing plan --next build ) >/dev/null 2>&1
  has "R20: ... so is the next step of the card" "REFUSED" t builder-2 card builder-2 04 --step "3 Report"
done
# Two folders start the same task: one start, one assign.
team g20two g20; pull builder-1; tq coordinator schedule coordinator; sq coordinator
( cd "$C/builder-1" && python3 team.py status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; python3 team.py card builder-1 01 --step "3 Report"
  python3 team.py finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"; ./sync.sh builder-1 x ) > "$C/save" 2>&1
pull builder-2; has "R20: two folders started the same task: its builder has one assign" "^1$" bash -c "cd '$C/builder-2' && python3 team.py due builder-2 | grep -c 'Task 04 is yours'"
has "R20: ... and the hand-over of the second folder is shared" "CARD 01: In review" card 01
# One function knows why a task may not start.
has "R20: one place holds the words of a hold: no second function says why a task waits" "^team_owner.py$" bash -c "cd '$SRC' && grep -l 'the owner limited the work to tasks\|on it waits for the owner.s answer' team*.py"

whole; fi

if part 10; then
# R21: in every state of a task somebody owes the next step, unless it is Done, held by a word or waits for a named task; and what a person has to do wakes the coordinator, who tells the person.
who21() { # who21 <task> : every role that owes something on this task now, on the state as it is shared
  local R L; for R in $ROLES; do pull "$R"; L="$(cd "$C/$R" && python3 team.py due "$R" | grep "^DUE .*\(task\|lists\|tasks\) .*$1" | head -1)"; [ -z "$L" ] || echo "OWES $R: $L"; done; }
owes21() { has "R21: $1: $2 owes it" "^OWES $2: " who21 04; }
team g21 base; for R in $ROLES; do tq "$R" read "$R"; tq "$R" status "$R" --doing ready --next wait; sq "$R"; done
tq coordinator card coordinator 04 --title "Task 04" --goal "command 04 works" --lane 2 --holds "src/t04" --uses none; sq coordinator; owes21 "a card without a reviewer" coordinator
tq coordinator card coordinator 04 --reviewer reviewer-1; tq coordinator setting coordinator --key schedule_order.2 --value "04"; s coordinator > "$C/out" 2>&1
has "R21: a card without a list wakes who writes it" "^WAKE product-manager" cat "$C/out"; owes21 "a card without a list" product-manager
L21() { tq product-manager criterion product-manager 04 --id "$1" --text "command 04 prints the expected output of the day${2:-}" --check "run the command" --expect "the output says so"; s product-manager > "$C/out" 2>&1; }
L21 A1; owes21 "a list to check" coordinator; has "R21: ... and is woken" "^WAKE coordinator" cat "$C/out"
tq coordinator list-check coordinator 04 --result fail --evidence "the point does not say which day"; s coordinator > "$C/out" 2>&1; owes21 "a list whose check failed" product-manager; has "R21: ... and is woken" "^WAKE product-manager" cat "$C/out"
L21 A1 " of today"; owes21 "a corrected list" coordinator
tq coordinator list-check coordinator 04 --result pass --evidence "the checker agent read every point"; sq coordinator; owes21 "a checked list" product-manager
tq product-manager list-final product-manager 04 --traits 'none: the tool is tested'; s product-manager > "$C/out" 2>&1; owes21 "a final list" reviewer-1; has "R21: ... and is woken" "^WAKE reviewer-1" cat "$C/out"
tq reviewer-1 list-read reviewer-1 04; sq reviewer-1; owes21 "a started card" builder-2
tq builder-2 start builder-2 04; tq builder-2 status builder-2 --task 04 --step "2 Confirm pickup" --doing plan --next build; sq builder-2; owes21 "a card in work" builder-2
tq builder-2 card builder-2 04 --step "3 Report"; sq builder-2; owes21 "a card at its report" builder-2
do_report 04 builder-2; owes21 "a report" reviewer-1
pull reviewer-1; tq reviewer-1 verify reviewer-1 04 --id A1 --passes no --evidence "it prints nothing" --commit c0ffee1; tq reviewer-1 finish reviewer-1 --task 04 --result "NOT PASS" --subject "A1 prints nothing" --well ran --defect "data: the line of the day is lost" --ref commit=c0ffee1 --body V; sq reviewer-1; owes21 "a NOT PASS" builder-2
tq builder-2 finish builder-2 --task 04 --result done --subject "the defect is repaired" --well built --ref commit=c0ffee2 --body R --fixed "1=c0ffee2" --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"; sq builder-2; owes21 "the report of the fix" reviewer-1
do_pass 04 c0ffee2; owes21 "a PASS" merger
do_land 04 c0ffee2; owes21 "a merged task" release-docs; owes21 "... and its product documents" product-manager
do_docs 04; owes21 "documents that are recorded" reviewer-1
tq coordinator card coordinator 05 --title "Task 05" --goal "command 05 works" --lane 9 --holds "src/t05" --uses none --reviewer reviewer-1 --needs 04 --person-step "buy the licence of the day"
tq coordinator criterion coordinator 05 --id A1 --text "command 05 prints the expected output of the day" --check "run the command" --expect "the output says so"; lok 05; tq coordinator status coordinator --doing "the plan is ready" --next wait; sq coordinator
pull reviewer-1; tq reviewer-1 docs-check reviewer-1 04 --evidence "every sentence is backed by the verdict"; s reviewer-1 > "$C/out" 2>&1; has "R21: ... and then it is Done" "CARD 04: Done" card 04; lacks "R21: a task that is Done is owed by nobody" "^OWES [a-z0-9-]*: DUE \(task\|documents of task\|list of task\) 04" who21 04
has "R21: a step only a person can do comes up while the coordinator sleeps: it is woken, to tell the person" "^WAKE coordinator" cat "$C/out"
has "R21: ... the line is on the list of what waits for a person" "do the step of task 05 that only a person can do" t coordinator due coordinator
tq coordinator status coordinator --doing "told the owner" --next wait; sq coordinator; tq merger status merger --doing looked --next wait; lacks "R21: ... told once, it does not wake the coordinator again" "^WAKE coordinator" s merger
# The owner's word on the plan is the last thing missing.
team g21p base; pull coordinator; echo "The product prints one line for each day." > "$C/prd.md"
tq coordinator project coordinator --name Demo --goal "a goal of the demo" --done-when "the lines are seen" --details "$C/prd.md" --host local --understanding "goal; in; out; users; risks" --agreed "yes go"; tq coordinator setting coordinator --key schedule_build --value 2
raw coordinator; for R in $ROLES; do tq "$R" read "$R"; tq "$R" status "$R" --doing ready --next wait; sq "$R"; done; tq coordinator ack coordinator all; sq coordinator
tq coordinator card coordinator 04 --title "Task 04" --goal "command 04 works" --reviewer reviewer-1 --lane 2 --holds "src/t04" --uses none; tq coordinator criterion coordinator 04 --id A1 --text "command 04 prints the expected output of the day" --check "run the command" --expect "the output says so"
sq coordinator; tq product-manager list-check product-manager 04 --result pass --evidence "the checker agent read every point"; sq product-manager; tq coordinator list-final coordinator 04 --traits 'none: the tool is tested'; sq coordinator; tq reviewer-1 list-read reviewer-1 04; sq reviewer-1
has "R21: the plan is not agreed and could not be: the coordinator owes what is missing, by name" "^DUE plan: .*has not agreed the plan, which cannot be shown yet: .*the vision" t coordinator due coordinator
lacks "R21: ... and no line asks a person for a word the tool would refuse" "plan-agreed" t coordinator due coordinator
tq product-manager vision product-manager --text "A clerk sees the line of the day without asking anybody"; tq product-manager requirement product-manager --id R1 --text "The product prints the line of the day"; for T in 01 02 03 04; do tq product-manager card product-manager $T --requirements R1; done
sq product-manager; for T in 01 02 03 04; do tq coordinator card coordinator $T --requirements R1; done; s coordinator > "$C/out" 2>&1; tq coordinator criterion coordinator 04 --id A2 --text "command 04 prints nothing on the second day" --check "run the command" --expect "no line"; sq coordinator
tq product-manager list-check product-manager 04 --result pass --evidence "the checker agent read every point"; sq product-manager; tq coordinator list-final coordinator 04 --traits 'none: the tool is tested'; sq coordinator; tq reviewer-1 list-read reviewer-1 04; s reviewer-1 > "$C/out" 2>&1; pull coordinator
has "R21: ... the last reading makes it possible, and the coordinator is woken" "^WAKE coordinator" cat "$C/out"
has "R21: ... now it could: the line prints the command" "agree the plan: .*project coordinator --plan-agreed" t coordinator due coordinator
has "R21: ... and the command is accepted" "Project" t coordinator project coordinator --plan-agreed "yes"

whole; fi

if part 11; then
# R22: a command writes all of its records or none, whatever stops it: killed after any write, a disk that is full, a refusal half way.
cat > "$TMP/dieat.py" <<'PY'
# dieat.py <kill|full> <k> <words of team.py>: the k-th change of a record in the state folder kills the tool, or meets a full disk
import builtins, os, runpy, sys
how, k, here, seen = sys.argv[1], int(sys.argv[2]), os.getcwd(), [0]
sys.argv = ["team.py"] + sys.argv[3:]; sys.path.insert(0, here)
def meets(path):
    rel = os.path.relpath(str(path), here)
    if rel.startswith(".") or rel in ("BOARD.md", "board.json", "DASHBOARD.html"): return False
    seen[0] += 1
    return seen[0] == k
def stop(path, half):
    if how == "full": half(); raise OSError(28, "No space left on device", str(path))
    os._exit(9)
import pathlib
w, r, o, x = pathlib.Path.write_text, os.replace, os.write, pathlib.Path.open
names = {}
def write_text(self, text, *a, **kw):
    if meets(self): w(self, text[:len(text) // 2], *a, **kw); stop(self, lambda: None)
    return w(self, text, *a, **kw)
def replace(one, two, *a, **kw):
    if meets(two): stop(two, lambda: None)
    return r(one, two, *a, **kw)
def write(fd, data):
    path = os.readlink(f"/proc/self/fd/{fd}") if os.path.exists("/proc/self/fd") else ""
    if path.endswith(".jsonl") and meets(path): stop(path, lambda: o(fd, data[:len(data) // 2]))
    return o(fd, data)
pathlib.Path.write_text, os.replace, os.write = write_text, replace, write
runpy.run_path("team.py", run_name="__main__")
PY
team g22 base; tq builder-1 start builder-1 01; sq builder-1; pull builder-1
F22=(finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")
t builder-1 card builder-1 01 --step "3 Report" >/dev/null; sq builder-1; B22="$C/builder-1"
state22() { ( cd "$1" && git status --porcelain | grep -v "DASHBOARD\|BOARD\|board.json"; git diff -- . ':!DASHBOARD.html' | sha256sum ); }
CLEAN22="$(state22 "$B22")"; K=1; BAD=""; LOST=""; RUNS=0
while [ $K -le 12 ]; do for H in kill full; do
  clean "$C/x"; cp -R "$B22" "$C/x"; OUT22="$(cd "$C/x" && python3 "$TMP/dieat.py" $H $K "${F22[@]}" 2>&1)"; RC=$?
  if [ $RC -eq 0 ]; then continue; fi; RUNS=$((RUNS+1))
  ( cd "$C/x" && python3 team.py due builder-1 ) >/dev/null 2>&1; [ "$(state22 "$C/x")" = "$CLEAN22" ] || BAD="$BAD $H-$K"
  ( cd "$C/x" && python3 team.py "${F22[@]}" ) > "$C/again" 2>&1 && ! grep -q "REFUSED\|recorded already" "$C/again" || LOST="$LOST $H-$K"; done; K=$((K+1)); done
has "R22: the hand-over was stopped at each of its writes, killed and with a full disk" "^\([6-9]\|1[0-9]\|2[0-9]\)$" echo "$RUNS"
has "R22: ... the next command finds the state as it was before, with no record of half a move" "^none$" echo "${BAD:-none}"
has "R22: ... and the same command again does the whole" "^none$" echo "${LOST:-none}"
clean "$C/x"; cp -R "$B22" "$C/x"; ( cd "$C/x" && python3 "$TMP/dieat.py" kill 3 "${F22[@]}" ) >/dev/null 2>&1
has "R22: a command that was killed is named, with what to do" "NOT SAVED 1: team.py finish builder-1 .*cut off half way.*Repeat it" bash -c "cd '$C/x' && python3 team.py unsaved builder-1"
ok "R22: ... repeated, the line is gone" bash -c "cd '$C/x' && $(printf '%q ' python3 team.py "${F22[@]}") >/dev/null && ! python3 team.py unsaved builder-1 | grep 'NOT SAVED'"
has "R22: ... and the save shares it" "^State saved" bash -c "cd '$C/x' && ./sync.sh builder-1 x"
team g22b base; ( cd "$C/builder-1" && python3 -c "
import sys; sys.path.insert(0, '.'); sys.dont_write_bytecode = True
import team_core as t
t.UNDO.on = True if hasattr(t, 'UNDO') else None
t.append('journal/builder-1.jsonl', {'role': 'builder-1', 'event': 'mine'}); t.dump('status/builder-1.json', {'role': 'builder-1', 'x': 1})
open('journal/builder-1.jsonl', 'a').write('{\"role\": \"builder-1\", \"event\": \"other\"}\n'); t.UNDO.back()" ) >/dev/null 2>&1
has "R22: what another command wrote meanwhile stays when one is taken back" "^other only$" bash -c "cd '$C/builder-1' && { grep -q '\"other\"' journal/builder-1.jsonl && ! grep -q '\"mine\"' journal/builder-1.jsonl && ! grep -q '\"x\"' status/builder-1.json && echo 'other only'; }"

# R23: the save. Two of one folder go one after the other, the server's refusal is shown in its own words and at once, and a printed repair gives nothing up.
team g23 base; tq builder-1 start builder-1 01
for I in 1 2 3; do ( cd "$C/builder-1" && ./sync.sh builder-1 "s$I" > "$C/s$I" 2>&1; echo "rc $?" >> "$C/s$I" ) & done; wait
has "R23: three saves at once in one folder: each ends well" "^3$" bash -c "grep -l '^State saved' '$C/s1' '$C/s2' '$C/s3' | wc -l | tr -d ' '"
lacks "R23: ... and none says that there was nothing to commit" "nothing to commit\|fatal\|rc [1-9]" cat "$C/s1" "$C/s2" "$C/s3"
team g23s base; printf '#!/bin/sh\necho asked >> "%s/pushes"\necho "this branch is protected: you may not push here" >&2\nexit 1\n' "$C" > "$C/remote.git/hooks/pre-receive"; chmod +x "$C/remote.git/hooks/pre-receive"
tq builder-1 start builder-1 01; s builder-1 > "$C/save" 2>&1
has "R23: a server that refuses the save is heard: its own words are shown" "this branch is protected: you may not push here" cat "$C/save"
has "R23: ... it is no race with another agent, and the save does not try again and again" "^[123]$" bash -c "wc -l < '$C/pushes' | tr -d ' '"
lacks "R23: ... and says nothing of another agent that was first" "saved first" cat "$C/save"
rm "$C/remote.git/hooks/pre-receive"; has "R23: ... once the server allows it, the same save shares everything" "^State saved" s builder-1; has "R23: ... the pickup is there" '"event": "ack"\|"01"' bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state && grep -h '\"event\"' journal/builder-1.jsonl | tail -3"
team g23r base; tq builder-1 start builder-1 01; tq builder-1 note builder-1 --task 01 --text "a note that is not shared yet"
printf '{"task": "01", "title"' > "$C/builder-1/tasks/01.json"   # a record that is cut off, as an older version or an editor leaves it
s builder-1 > "$C/save" 2>&1; has "R23: a record that cannot be read: the save names one command that makes it right" "sync.sh builder-1 --remake" cat "$C/save"
lacks "R23: ... and none that throws a record away" "git .*checkout\|reset --hard" cat "$C/save"
has "R23: ... the command as it is printed ends well" "^State saved" bash -c "cd '$C/builder-1' && ./sync.sh builder-1 --remake"
has "R23: ... and what was not shared before is shared now: the pickup and the note" "^1 1$" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state && echo \$(grep -rl 'a note that is not shared yet' notes messages journal 2>/dev/null | wc -l | awk '{print (\$1 > 0)}') \$(ls status/builder-1.json 2>/dev/null | wc -l)"
lacks "R23: no text of the tool or its hooks prints a command that gives up records" "reset --hard\|checkout origin/team-state" bash -c "cd '$SRC' && grep -h 'print\|echo\|Refused\|printf' team*.py sync.sh setup.sh '$RULES'/hooks/lib.sh '$RULES'/hooks/stop-check.sh '$RULES'/hooks/turn-start.sh '$RULES'/hooks/session-start.sh 2>/dev/null"

# R24: a hand-over that is only the word of the pickup says so, and the same command again is the report.
F24=(finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")
team g24 base; pull builder-1; t builder-1 "${F24[@]}" > "$C/one" 2>&1
has "R24: a report with no pickup before it says that it counts as the pickup only, and that the report is still owed" "counts as that and as nothing more: the report is still owed" cat "$C/one"
lacks "R24: ... the same command again is not swallowed as said already" "recorded already" t builder-1 "${F24[@]}"
sq builder-1; has "R24: ... and the task is with its reviewer" "| reviewer-1 |" card 01
# R24: two roles that answer each other with an info come to rest.
team g24i base; for R in builder-1 reviewer-1; do pull $R; t $R after-join $R --ended >/dev/null 2>&1; done
sq coordinator   # the coordinator had its turn for all that waited before
tq coordinator send coordinator --to reviewer-2 --type info --subject "I look at the plan"; has "R24: the first info wakes its receiver" "^WAKE reviewer-2" s coordinator
read24() { pull "$1"; local M; for M in $(t "$1" inbox "$1" | grep -o '^{"id": "[^"]*' | cut -d'"' -f4); do tq "$1" ack "$1" "$M"; done; }
read24 reviewer-2; tq reviewer-2 send reviewer-2 --to coordinator --type info --subject "Seen, thank you"; has "R24: ... the first answer is news as well" "^WAKE coordinator" s reviewer-2
read24 coordinator; t coordinator send coordinator --to reviewer-2 --type info --subject "You are welcome" > "$C/two" 2>&1
has "R24: an info in answer to an answer tells its sender that it starts no turn, and what to send instead" "starts no turn of reviewer-2.*send a question" cat "$C/two"
lacks "R24: ... and it wakes nobody" "^WAKE reviewer-2" s coordinator
has "R24: ... it is still there for the next turn" "You are welcome" bash -c "cd '$C/reviewer-2' && git pull -q --rebase origin team-state && python3 team.py inbox reviewer-2"
pull coordinator; tq coordinator send coordinator --to reviewer-2 --type question --need "a yes or a no" --subject "Are you free?"; has "R24: a question after it wakes as ever" "^WAKE reviewer-2" s coordinator
refused "R24: the coordinator cannot add a role with a name that no folder can carry" t coordinator role coordinator --name "build er" --model sonnet
ok "R24: ... a role of small letters, digits and a dash is added" t coordinator role coordinator --name checker-2 --model sonnet

# R25: run-bg knows everything one start brought up, not its first program alone.
team g25 base; pull builder-1; tq builder-1 start builder-1 01; left25() { ps -eo pgid,stat | awk -v k="$1" '$1 == k && $2 !~ /Z/' | wc -l | tr -d ' '; }
bg25() { t builder-1 run-bg builder-1 -- "$@" | grep -o 'program [0-9]*' | cut -d' ' -f2; }
P25="$(bg25 bash -c 'sleep 600 & exit 0')"; until_true "! kill -0 $P25"; has "R25: a script that starts the program and returns: what it started is still counted" "^1 programs of builder-1 run" t builder-1 programs builder-1
refused "R25: ... and the task is not handed over while it runs" t builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R
tq builder-1 programs builder-1 --stop-mine; has "R25: ... --stop-mine ends it" "^0$" left25 "$P25"; [ -z "$P25" ] || kill -KILL -- "-$P25" 2>/dev/null
P25="$(bg25 bash -c '(trap "" TERM; : > "$0"; exec sleep 600) & exec sleep 600' "$TMP/deaf25")"; until_true '[ -e "$TMP/deaf25" ]'; tq builder-1 programs builder-1 --stop-mine
has "R25: a child that does not listen to the word to stop is ended too, or STOPPED is not said" "^0$" left25 "$P25"; [ -z "$P25" ] || kill -KILL -- "-$P25" 2>/dev/null
tq builder-1 run-bg builder-1 -- sh -c 'sleep 1; echo first'; tq builder-1 run-bg builder-1 -- sh -c 'echo second'; until_true 'grep -qx first "$C/builder-1/.programs/"*.log && grep -qx second "$C/builder-1/.programs/"*.log'
has "R25: two programs of one second have a log each" "^first second$" bash -c "cd '$C/builder-1/.programs' && for W in first second; do grep -lx \$W *.log | while read -r F; do [ \"\$(cat \$F)\" = \$W ] && echo \$W; done; done | xargs"

# R26: whoever writes the card, the builder of a task is never the one who judges it.
team g26 base; tq builder-1 start builder-1 01; sq builder-1; pull coordinator
refused "R26: a begun task is not handed to its own reviewer as the builder while that role stays the reviewer" t coordinator card coordinator 01 --held-by reviewer-1 --reason "builder-1 has no time left"
ok "R26: ... with another reviewer in the same command it is" t coordinator card coordinator 01 --held-by reviewer-1 --reviewer reviewer-2 --reason "builder-1 has no time left"
team g26b base; do_report 01 builder-1; pull coordinator; refused "R26: the holder of a review is not its builder" t coordinator card coordinator 01 --held-by builder-1 --step "5 Independently verify" --reason "the reviewer is away"

whole; fi

if part 12; then
# R27: every command that is printed is accepted as it is printed, in the state in which it is printed: a full run of two tasks and one release.
mk g27; tq coordinator card coordinator 02 --needs none --replace-needs --lane 2; tq coordinator card coordinator 03 --needs none --replace-needs; sq coordinator
G27="$TMP/g27g"; git init -q -b dev "$G27"; g27() { git -C "$G27" -c user.email=t@t -c user.name=t "$@"; }; echo a > "$G27/base"; g27 add -A; g27 commit -qm base; g27 branch main; g27 remote add origin "$C/remote.git"
for T in 01 02; do g27 checkout -q -b "t$T" main; echo "$T" > "$G27/f$T"; g27 add -A; g27 commit -qm "Task $T, first half"; echo more >> "$G27/f$T"; g27 commit -qam "Task $T, second half"; eval "V$T=\"\$(g27 rev-parse HEAD)\""
  g27 checkout -q dev; g27 merge -q --no-ff -m "Merge task $T" "t$T"; eval "M$T=\"\$(g27 rev-parse HEAD)\""; done; g27 push -q origin dev main 2>/dev/null
cat > "$TMP/said.py" <<'PY'
# said.py <folder> <role> <commit for the merge> <printed text>: run each printed command of this role on a copy of its folder, and print those that are refused
import re, shutil, subprocess, sys, tempfile
folder, role, commit, text = sys.argv[1:5]
text = text.replace('\\"', '"')   # a message is printed as one line of JSON
TOKEN, seen, bad = re.compile(r'\s*("[^"]*"|<[^>]*>|--?[\w-]+|[^\s"<>]+)'), set(), []
OPTION_WITHOUT = ("--ready", "--next", "--chain", "--from-git", "--stop-mine", "--all")
for m in re.finditer(r"team\.py (?=[a-z])", text):
    words, at, value = [], m.end(), False
    while True:
        t = TOKEN.match(text, at)
        if not t or "\n" in t.group(0):
            break
        raw = t.group(1); word = raw.rstrip(",;:.)`") if raw[0] not in '"<' else raw
        plain = raw[0] not in '<-' and not value and len(words) and not (word == role or re.fullmatch(r"\d\d|NN", word) or word in ("coordinator",))
        if plain:
            break
        words.append(word); at = t.end(); value = word.startswith("--") and word not in OPTION_WITHOUT
        if word != raw:
            break
    line = " ".join(words)
    if not words or line in seen or role not in words or words[0] in ("wait", "takeover", "preflight", "pause", "run-bg"):
        continue
    seen.add(line)
    code = ["--root", sys.argv[5] + "/g27g"] if words[0] == "candidate" else []   # it is run in the code folder; here the tool stands in a copy beside none
    fill = [commit if "commit" in w and w[0] == "<" else "01" if w == "NN" else "what was compared, in words" if w[0] in '"<' and (w[0] == "<" or w in ('"..."',) or w[1] == "<") else w.strip('"') for w in words]
    work = tempfile.mkdtemp(dir=sys.argv[5]); shutil.copytree(folder, work + "/x", symlinks=True)
    said = subprocess.run([sys.executable, "team.py"] + fill + code, cwd=work + "/x", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if "REFUSED" in said.stdout or said.returncode not in (0,):
        bad.append(f"{line} -> {said.stdout.strip()[:260]}")
print(f"{len(seen)} commands, {len(bad)} refused. " + " | ".join(bad))
PY
SAID27=0; BAD27=""
said27() { # said27 <role> <commit> : what its due, its brief and its open messages print now, each command run as it stands
  pull "$1"; local X; X="$(python3 "$TMP/said.py" "$C/$1" "$1" "$2" "$( cd "$C/$1" && python3 team.py due "$1" 2>&1; python3 team.py brief "$1" 2>&1; python3 team.py inbox "$1" 2>&1 )" "$TMP" 2>&1)"
  SAID27=$((SAID27 + $(echo "$X" | sed -n 's/^\([0-9]*\) commands.*/\1/p') )); case "$X" in *" 0 refused."*) ;; *) BAD27="$BAD27
$1: $X" ;; esac; }
for T in 01:builder-1 02:builder-2; do B="${T#*:}"; T="${T%:*}"; V="V$T"; M="M$T"; [ "$(python3 -c "import json;print(json.load(open('$C/coordinator/tasks/$T.json'))['held_by'])")" = "$B" ] || said27 coordinator "${!M}"
  said27 "$B" "${!V}"; do_report "$T" "$B" "${!V}"; said27 reviewer-1 "${!V}"; do_pass "$T" "${!V}"; said27 merger "${!M}"
  tq merger landed merger "$T" --branch dev --commit "${!M}" --head "${!V}"; sq merger; said27 release-docs "${!M}"; said27 product-manager "${!M}"; do_docs "$T"; said27 reviewer-1 "${!M}"
  tq reviewer-1 docs-check reviewer-1 "$T" --evidence "every sentence is backed"; sq reviewer-1; said27 coordinator "${!M}"; done
pull coordinator; for T in 01 02; do edit coordinator "$T" '{"status": "Done", "step": "8 Select next work"}'; done   # only finished work is owed there
BRIEF27="$(t coordinator brief coordinator | grep "^Delivery: ")"; ( cd "$C/coordinator" && git checkout -q -- tasks )
has "R27: the brief prints the command of a release, which the owner types without a code host" "2 tasks wait for it. The owner does it by hand and types in the code folder: git fetch origin && git push origin .*:refs/heads/main (the next save of the coordinator records it)" echo "$BRIEF27"
g27 checkout -q main; g27 merge -q --no-ff -m "Release 1" dev; R27="$(g27 rev-parse HEAD)"; g27 push -q origin main 2>/dev/null; pull coordinator
has "R27: each printed command of a full run is accepted as printed" "^none$" echo "${BAD27:-none}"; ok "R27: ... and there were some ($SAID27)" [ "$SAID27" -ge 12 ]
for T in 01 02; do ok "R27: ... it is accepted for task $T of a release of two tasks with one merge commit" t merger landed merger "$T" --branch main --commit "$R27" --owner-said "yes, release it"; done
ok "R27: ... with the head of the verdict as well" t merger landed merger 01 --branch main --commit "$R27" --head "$V01" --owner-said "yes, release it"
refused "R27: a commit that does not hold the task is refused" t merger landed merger 01 --branch main --commit "$(g27 rev-parse "$M01~1")" --owner-said "yes, release it"

# R28: a command the tool accepts, the save accepts too: every command that the rules, the skills and the plan print, as its role, at several stages.
cat > "$TMP/skills28.py" <<'PY'
# skills28.py <folder> <role> <place for copies> <text>...: run each written command as this role on a copy; one that is accepted and leaves records the save refuses is named
import re, shlex, shutil, subprocess, sys, tempfile
folder, role, place, texts = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
run = lambda cwd, *words: subprocess.run([sys.executable, "team.py", *words], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
seen, taken, bad = set(), 0, []
VALUES = (("role", role), ("commit", "c0ffee1"), ("sha", "c0ffee1"), ("task", "03"), ("file, contract", "the file it needs"), ("coordinator or reviewer", role), ("the list below", "status,search"))
for text in texts:
    for line in re.findall(r"team\.py ([a-z][^`\n]*)", open(text).read()):
        for old, new in (("<role>", role), ("NN", "02"), ("...", "a text in words")):
            line = line.replace(old, new)
        line = re.sub(r"<([^>]*)>", lambda m: next((v for k, v in VALUES if k in m.group(1)), "a text"), line)
        try:
            words = shlex.split(line)
        except ValueError:
            continue
        if role not in words[1:2] or line in seen or words[0] in ("wait", "takeover", "preflight", "run-bg", "helper"):
            continue
        seen.add(line); work = tempfile.mkdtemp(dir=place) + "/x"; shutil.copytree(folder, work, symlinks=True)
        if run(work, *words).returncode == 0:
            taken += 1; said = run(work, "check", role)
            if said.returncode:
                bad.append(f"team.py {line} -> {said.stdout.strip()[:260]}")
        shutil.rmtree(work)
print(f"{taken} accepted, {len(bad)} refused by the save. " + " | ".join(bad))
PY
B28=""; N28=0; S28="$RULES/skills"; EXTRA28="$TMP/extra28"
cat > "$EXTRA28" <<'CMD'
team.py card product-manager 02 --needs-why "01=it uses the reader of task 01"
team.py card product-manager 02 --needs none --replace-needs --after 01
team.py card product-manager 02 --needs none --replace-needs
team.py card product-manager 02 --provides "a reader" --passes-after 01
team.py card product-manager 02 --uses none --depth light
team.py card product-manager 02 --lane 2
CMD
at28() { local R X Y; for R in $ROLES; do pull "$R"; X="$(python3 "$TMP/skills28.py" "$C/$R" "$R" "$TMP" "$EXTRA28" "$S28"/*/SKILL.md "$S28/../../CLAUDE.md" 2>&1)"
  Y="$(echo "$X" | sed -n 's/^\([0-9]*\) accepted.*/\1/p')"; N28=$((N28 + ${Y:-0})); case "$X" in *" 0 refused by the save."*) ;; *) B28="$B28
$1, $R: $X" ;; esac; done; }
team g28 base; at28 created-and-pickup; do_report 01 builder-1; at28 in-review; do_pass 01; at28 to-land; do_land 01; at28 documents
has "R28: what the tool accepts from the skills, the rules and the plan, the save accepts too, for every role at four stages" "^none$" echo "${B28:-none}"; ok "R28: ... and there were some ($N28)" [ "$N28" -ge 60 ]
for F in needs-why:"01=it uses the reader of task 01" after:01; do team "g28${F%%:*}" base; pull product-manager
  t product-manager card product-manager 02 $( [ "${F%%:*}" != after ] || echo "--needs none --replace-needs" ) "--${F%%:*}" "${F#*:}" > "$C/said" 2>&1; ok "R28: ... --${F%%:*} by the product manager is written and saved" bash -c "cd '$C/product-manager' && ./sync.sh product-manager x"; done

# R29: "no change" is said of a document that exists; the page says what the doctor says.
team g29 base; git init -q -b dev "$TMP/g29code"; ( cd "$TMP/g29code"; git config user.email t@t; git config user.name t; echo r > README.md; git add .; git commit -qm a; git push -q "$C/remote.git" dev )
pull coordinator; git -C "$C/coordinator" fetch -q origin; ( cd "$TMP/g29code" && python3 "$C/coordinator/team.py" doctor --code "$TMP/g29code" ) > "$C/doc" 2>&1; ( cd "$TMP/g29code" && python3 "$C/coordinator/team.py" board ) >/dev/null 2>&1
has "R29: the doctor names the required documents that do not exist yet" "do not exist on the development branch yet: .*CHANGELOG.md" cat "$C/doc"
has "R29: ... and so does the page" "Not written yet, on the development branch" cat "$C/coordinator/DASHBOARD.html"
has "R29: the page does not say on track while work is out and nothing wakes a role: it says what the doctor says" "Not woken" cat "$C/coordinator/DASHBOARD.html"
has "R29: ... as the doctor does" "nothing wakes a role when work arrives" cat "$C/doc"
lacks "R29: the page is in words: no 'a assign'" " a assign\| a acknowledg" cat "$C/coordinator/DASHBOARD.html"
do_report 01 builder-1; do_pass 01; do_land 01; pull release-docs; git -C "$C/release-docs" fetch -q origin
refused "R29: no change to a document that does not exist is refused" bash -c "cd '$TMP/g29code' && python3 '$C/release-docs/team.py' doc release-docs 01 --file CHANGELOG.md --state no-change --reason 'nothing to say'"
ok "R29: ... of one that exists it is taken" bash -c "cd '$TMP/g29code' && python3 '$C/release-docs/team.py' doc release-docs 01 --file README.md --state no-change --reason 'nothing to say'"

whole; fi

if part 13; then
# R30: one full run for all passed work, on the very commit that the development branch then moves to. Real commits, a server of the code, the real checks.sh.
code30
team g30a g30t; for T in 01 02 03 04 05; do work30 "$T" "f$T" "text of $T"; done; BASE30="$(dev30)"
has "R30: train: a PASS is taken on the quick check of its commit" "PASS\|written\|route\|merger" pass30 01
has "R30: ... the task waits for its merge" "^6$" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state && sed -n 's/^  \"step\": \"\(.\).*/\1/p' tasks/01.json"
tq coordinator card coordinator 02 --depth deep; sq coordinator; tq builder-1 start builder-1 02; sq builder-1; designed 02; g30v="$(pass30 02)"
has "R30: ... a deep card keeps its own full run at the review" "no pass of the full check is recorded for task 02" echo "$g30v"
g30 checkout -q t02; tq reviewer-1 checked reviewer-1 02 --commit "$(g30 rev-parse t02)" --result pass --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30")")"
tq reviewer-1 finish reviewer-1 --task 02 --result PASS --subject "every point passes" --well ran --ref commit="$(g30 rev-parse t02)" --attacked "a caller that hangs" --body V; sq reviewer-1
: > "$COUNT30"; for T in 03 04 05; do pass30 $T >/dev/null; done
refused "R30: a merge by hand is not recorded without a full run of what was merged" t merger landed merger 01 --branch dev --commit "$(g30 rev-parse t01)" --head "$(g30 rev-parse t01)" --root "$K30"
cand30 > "$TMP/g30cand" 2>&1; CAND30="$(sha30)"
has "R30: the merge role joins all passed work on one commit, in the order of the PASS" "with task 01,02,03,04,05, one merge commit for each" cat "$TMP/g30cand"
has "R30: ... the development branch has not moved" "^$BASE30$" dev30
has "R30: ... the same work gives the same commit again" "^CANDIDATE $CAND30$" cand30
refused "R30: ... it does not move without a green run on that commit" cand30 --move
green30 01,02,03,04,05 pass >/dev/null
has "R30: a green run: the development branch stands at exactly that commit" "^dev is now at ${CAND30:0:12}, the commit that was checked" cand30 --move
sq merger; has "R30: ... the server too" "^$CAND30$" dev30; pull coordinator
has "R30: ... every task has its merge record, and the cards go on" "^7 7 7 7 7 5$" echo "$(for T in 01 02 03 04 05; do at30 $T; done | tr '\n' ' ')$(ls "$C"/coordinator/landed/0?--dev.json | wc -l | tr -d ' ')"
has "R30: ... five tasks, one full run" "^1$" bash -c "wc -l < '$COUNT30' | tr -d ' '"
g30 push -q -f origin "$BASE30:refs/heads/dev" 2>/dev/null   # a new round: the code as it was, every other case on a copy of the team

team g30b g30t; for T in 01 02 03; do [ "$T" != 02 ] || work30 02 f02 "BROKEN"; pass30 $T >/dev/null; done; cand30 > "$TMP/g30cand" 2>&1; green30 01,02,03 fail >/dev/null
has "R30: a red candidate: the development branch has not moved" "^$BASE30$" dev30; refused "R30: ... and does not move" cand30 --move
N30=0; for I in 1 2 3; do cand30 > "$TMP/g30cand" 2>&1; H30="$(sed -n 's/.* with task \([0-9]*\), one merge.*/\1/p' "$TMP/g30cand")"; N30="$N30 $H30"
  [ -z "${KIT_TRACE:-}" ] || cat "$TMP/g30cand"
  if [ "$H30" = 02 ]; then green30 02 fail >/dev/null; else green30 "$H30" pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; fi; done; pull coordinator
has "R30: ... after it the tasks go one at a time; the two that are good land and only the one at fault goes back to its builder" "^7 3 7 $" echo "$(for T in 01 02 03; do at30 $T; done | tr '\n' ' ')"
g30 push -q -f origin "$BASE30:refs/heads/dev" 2>/dev/null

team g30m g30t; work30 01 f01 "text of 01"; pass30 01 >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null
g30 checkout -q -B other origin/dev; echo more > "$K30/other"; g30 add -A; g30 commit -qm other; g30 push -q origin other:dev 2>/dev/null
has "R30: the branch moved while the run went: nothing is put on it, and a new candidate is asked for" "^REFUSED dev was not moved: the branch moved to .* was made from .*Next: team.py candidate merger" cand30 --move
g30 push -q -f origin "$BASE30:refs/heads/dev" 2>/dev/null

team g30c g30t; for T in 01 02 03; do work30 "$T" "$([ $T = 03 ] && echo f03 || echo shared)" "$(printf 'a\n%s\nc\n' "$T")"; pass30 $T >/dev/null; done; cand30 > "$TMP/g30cand" 2>&1
has "R30: a conflict: that task is left out" "LEFT OUT task 02: it conflicts with task 01, which goes first" cat "$TMP/g30cand"
has "R30: ... the others are joined" "with task 01,03, one merge" cat "$TMP/g30cand"; green30 01,03 pass >/dev/null; cp -R "$C" "$TMP/g30k"
has "R30: ... they land, and the one with the conflict goes back to its builder with the files named" "Task 02 went to builder-1\|Task 02 conflicts" cand30 --move; sq merger; pull coordinator
has "R30: ... the cards say so" "^7 3 7 $" echo "$(for T in 01 02 03; do at30 $T; done | tr '\n' ' ')"
C="$TMP/g30k"; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done   # the same moment, and the computer went down after the push and before the records
has "R30: cut off between the move and the records: the same command writes them" "^dev stood at .*the commit that was checked" cand30 --move; sq merger; pull coordinator
has "R30: ... and every task is recorded" "^7 3 7 $" echo "$(for T in 01 02 03; do at30 $T; done | tr '\n' ' ')"
g30 push -q -f origin "$BASE30:refs/heads/dev" 2>/dev/null

team g30p g30r; work30 01 f01 "text of 01"; work30 02 f02 "text of 02"; work30 03 f03 "text of 03"; pass30 01 yes >/dev/null; : > "$COUNT30"
lacks "R30: one waiting full run of 20 minutes: no proposal" "FULL CHECK" t coordinator cycle
pass30 02 >/dev/null; pass30 03 >/dev/null
has "R30: over the limit the cycle names the other place of the check, with the numbers and the command" "FULL CHECK: 3 full runs wait (task .*), about 60 minutes .*--key checks.full_at --value train" t coordinator cycle
has "R30: ... and changes nothing by itself" "^\[\]$" echo "[$(t coordinator setting --get checks.full_at)]"
tq coordinator setting coordinator --key checks.full_at --value review; lacks "R30: ... after a decision it says it no more" "FULL CHECK" t coordinator cycle
for T in 02 03; do V="$(g30 rev-parse t$T)"; g30 checkout -q "$V"; tq reviewer-1 checked reviewer-1 $T --commit "$V" --result pass --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30")")"
  tq reviewer-1 finish reviewer-1 --task $T --result PASS --subject "every point passes" --well ran --ref commit="$V" --body V; done; sq reviewer-1
cand30 > "$TMP/g30cand" 2>&1; green30 01,02,03 pass > /dev/null; cand30 --move >/dev/null 2>&1
has "R30: review: a run for each PASS and one for the joined commit" "^3$" bash -c "wc -l < '$COUNT30' | tr -d ' '"; has "R30: ... and the branch moves only to that checked commit" "^$(sha30)$" dev30
J30="$TMP/g30j"; mkdir -p "$J30"; git init -q -b dev "$J30"; ( cd "$J30"; git config user.email t@t; git config user.name t; echo old > made.txt; git add -A; git commit -qm a )
printf '{"checks": {"join": {"made": "echo new > made.txt"}, "full": {"all": "echo ran >> %s/ran"}}}' "$TMP" > "$TMP/g30.json"
join30() { ( cd "$J30" && TMPDIR="$TMP" bash "$SRC/checks.sh" full "$TMP/g30.json" --for merge 2>&1 ); }
has "R30: checks.join: a generated file that the joined commit left behind the code is named before the long run starts" "BEHIND THE CODE: made.txt" join30; ok "R30: ... and the long run did not start" [ ! -e "$TMP/ran" ]
( cd "$J30"; echo new > made.txt; git commit -qam b ); ok "R30: ... with the file as it should be the full run goes on" join30; ok "R30: ... it ran" [ -s "$TMP/ran" ]

whole; fi

if part 14; then
# R31: what is started is finished first; a project that stands still says so once; a reviewer may write the tests that are missing.
mk g31; tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator   # the scheduler gave task 01 to builder-1 already
for T in 04 05 06; do tq coordinator card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --lane 1 --holds "src/t$T" --uses none
  tq coordinator criterion coordinator $T --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so"; done
for T in 02 03; do tq coordinator card coordinator $T --needs none --replace-needs --lane 1; done; sq coordinator; for T in 04 05 06; do lok $T; done
for X in schedule_build:9 schedule_review:9; do tq coordinator setting coordinator --key "${X%%:*}" --value "${X#*:}"; done; sq coordinator
start31() { t coordinator card coordinator "$1" --status "In progress" --step "2 Confirm pickup" --held-by builder-1 "${@:2}"; }
team g31a g31; start31 02 >/dev/null; sq coordinator
pull builder-1; do_report 02 builder-1; pull coordinator; tq coordinator card coordinator 04 --needs 01; sq coordinator   # 02 is at the review; 01 at its pickup, with a task behind it
tq coordinator route coordinator --all; sq coordinator; pull reviewer-1; tq reviewer-1 verify reviewer-1 02 --id A1 --passes no --evidence "no output" --commit c0ffee1
tq reviewer-1 finish reviewer-1 --task 02 --result "NOT PASS" --subject "one defect found" --well ran --ref commit=c0ffee1 --defect "acceptance: no output" --body V; sq reviewer-1; tq coordinator route coordinator --all; sq coordinator; pull builder-1
has "R31: of two started tasks the one with fewer steps left comes first, though the other holds a task back" "^task 02 task 01" bash -c "cd '$C/builder-1' && python3 team.py due builder-1 | grep -o '^DUE task 0[0-9]' | sed 's/^DUE //' | tr '\n' ' '"
tq coordinator setting coordinator --key work.open_max --value 2; sq coordinator
has "R31: over the limit the plan says why no new task starts" "WAITS task 05: 2 tasks are started and not Done, and the limit is 2 (work.open_max): finish these first: 01, 02" t coordinator next
lacks "R31: ... and nothing says that a task is free for a builder or asks for one more lane" "FREE task\|add a lane" t coordinator plan --next
lacks "R31: ... and none is owed or offered" "^OWED assign" t coordinator cycle
refused "R31: ... nor started by hand without a word of why" start31 05
tq coordinator decide coordinator --task 05 --asked-by coordinator --question "start 05 over the limit?" --decision "yes" --reason "a customer waits for it"
D31="D$(grep -c . "$C/coordinator/decisions.jsonl")"; refused "R31: ... a decision on another task does not start it" start31 06 --decision "$D31"
ok "R31: ... the recorded decision on this task starts it" start31 05 --decision "$D31"; sq coordinator; pull coordinator
has "R31: ... the card is started" "CARD 05: In progress | 2 Confirm pickup | builder-1" card 05
team g31b g31; start31 02 >/dev/null; sq coordinator; tq coordinator setting coordinator --key work.open_max --value 2
tq coordinator card coordinator 01 --blocked "the certificate of the partner comes on 14 May"; ok "R31: a task that waits for a date takes no place" start31 05
team g31c g31; for T in 02 03 05; do start31 $T >/dev/null; done; sq coordinator; tq coordinator setting coordinator --key work.open_max --value 2; tq coordinator setting coordinator --key schedule --value auto; sq coordinator
lacks "R31: a project with more started tasks than the limit: the save takes no start back" "WITHDRAWN" s coordinator
has "R31: ... all four go on" "^4$" bash -c "grep -l '\"status\": \"In progress\"' '$C'/coordinator/tasks/*.json | wc -l | tr -d ' '"
lacks "R31: ... and the tool starts no other" "SCHEDULED" t coordinator schedule coordinator
team g31d g31; start31 02 >/dev/null; sq coordinator
line31() { ( cd "$C/coordinator" && python3 - "$1" "$2" "$3" <<'PYEOF'
import datetime, json, sys   # <hours of the work> <minutes between two records> <hours after now it begins>
hours, step, late = map(float, sys.argv[1:])
start = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=late)
with open("journal/coordinator.jsonl", "a") as f:
    for i in range(1, int(hours * 60 / step) + 1):
        at = start + datetime.timedelta(minutes=i * step)
        f.write(json.dumps({"time": at.strftime("%Y-%m-%d %H:%M UTC"), "at": at.strftime("%Y-%m-%d %H:%M:%S UTC"), "role": "coordinator", "event": "note", "task": "02", "id": "x%d" % i}) + "\n")
PYEOF
) }
AT31="$(sed -n 's/.*"at": "\([^"]*\)".*/\1/p' "$C/coordinator/journal/coordinator.jsonl" | tail -1)"; ok "R31: the lines of this case have the form of the journal ($AT31)" bash -c "case '$AT31' in ????-??-??\ ??:??:??\ UTC) exit 0;; *) exit 1;; esac"
line31 2 10 0; lacks "R31: two hours of work without a closed task: nothing is said" "STANDS STILL" t coordinator cycle
line31 8 240 2; lacks "R31: ... nor after a pause of eight hours" "STANDS STILL" t coordinator cycle
line31 2 10 10; t coordinator cycle > "$TMP/g31y" 2>&1
has "R31: over three hours of recorded work the coordinator is told" "STANDS STILL: 4 hours of recorded work and no task closed; 2 started" cat "$TMP/g31y"
has "R31: ... with the nearest tasks and the step each lacks" "^  task 01 at 2 Confirm pickup, with builder-1: " cat "$TMP/g31y"
lacks "R31: ... once" "STANDS STILL" t coordinator cycle
tq coordinator board coordinator; tq coordinator board; has "R31: ... the page says it too" "The project stands still" cat "$C/coordinator/DASHBOARD.html"

# A reviewer writes the tests that are missing, in real commits.
team g31t g31; K31="$TMP/g31code"; git init -q -b dev "$K31"; g31() { git -C "$K31" -c user.email=t@t -c user.name=t "$@"; }
mkdir -p "$K31/src" "$K31/tests" "$K31/.claude"; echo base > "$K31/src/a"; printf 'one\ntwo\n' > "$K31/tests/check_a.sh"; echo hard > "$K31/tests/check_hard.sh"; g31 add -A; g31 commit -qm base; g31 checkout -q -b t02; echo code > "$K31/src/b"; g31 add -A; g31 commit -qm code; B31="$(g31 rev-parse HEAD)"
for S31 in 'rm check_hard.sh' ': > check_a.sh' 'printf "one\nexit 0\n" > check_a.sh'; do ( cd "$K31/tests" && eval "$S31" ); echo t > "$K31/tests/check_b.sh"; g31 add -A; g31 commit -qm sly; L31="${L31:-} $(g31 rev-parse HEAD)"; g31 reset -q --hard "$B31"; done
echo t > "$K31/tests/check_b.sh"; echo three >> "$K31/tests/check_a.sh"; g31 add -A; g31 commit -qm tests; T31="$(g31 rev-parse HEAD)"; echo more >> "$K31/src/b"; g31 commit -qam sly; X31="$(g31 rev-parse HEAD)"
tq coordinator setting coordinator --key schedule --value auto; start31 02 >/dev/null; sq coordinator; pull builder-1; do_report 02 builder-1 "$B31"; pull reviewer-1; tq reviewer-1 start reviewer-1 02
pass31() { ( cd "$K31" && TEAM_CODE="$K31" python3 "$C/reviewer-1/team.py" finish reviewer-1 --task 02 --result PASS --subject "every point passes" --well ran --ref commit="$1" --body V "${@:2}" 2>&1 ); }
tq reviewer-1 verify reviewer-1 02 --id A1 --passes yes --evidence e --commit "$X31"
has "R31: a PASS with a line of product code by the reviewer is refused, and the file is named" "REFUSED.*src/b changes too, which is no test of the project" pass31 "$X31" --own-test "check_b=the empty line"
set -- $L31; for P31 in "$1:removed:check_hard.sh (it as a whole)" "$2:emptied:check_a.sh (" "$3:changed in a line:check_a.sh (1 of its lines)"; do tq reviewer-1 verify reviewer-1 02 --id A1 --passes yes --evidence e --commit "${P31%%:*}"; W31="${P31#*:}"
  has "R34: a reviewer only adds: a PASS with a test of the builder ${W31%%:*} is refused, and the test is named" "REFUSED.*tests of the builder are changed or removed: tests/${W31#*:}" pass31 "${P31%%:*}" --own-test "check_b=the empty line"; done
tq reviewer-1 verify reviewer-1 02 --id A1 --passes yes --evidence e --commit "$T31"
has "R31: a PASS on tests of its own that names none is refused as before" "PASS is for the commit the builder reported" pass31 "$T31"
has "R31: a test without the rule it fails without is refused" "the rule it was seen to fail without" pass31 "$T31" --own-test "check_b"
has "R31: a PASS with the reviewer's own tests is taken" "Message .* written for coordinator" pass31 "$T31" --own-test "check_b=the empty line"; sq reviewer-1
has "R31: ... the verdict carries them" '"check_b": "the empty line"' bash -c "cat '$C'/reviewer-1/messages/*.json"
pull builder-1; has "R31: ... the builder owes one reading of them" "^DUE message .* assign from reviewer-1: Read the 1 tests the reviewer wrote for task 02" t builder-1 due builder-1
pull merger; do_land 02 "$T31"; pull coordinator; has "R31: ... until then the merged task does not close" "CARD 02: In review | 6 Close" card 02
has "R31: ... not by hand either" "REFUSED.*has not read the tests the reviewer wrote" t coordinator card coordinator 02 --status Closed
pull builder-1; M31="$(t builder-1 due builder-1 | sed -n 's/^DUE message \([^ ]*\) assign from reviewer-1: Read the 1 tests.*/\1/p')"; cp -R "$C" "$TMP/g31q"
ok "R31: ... the builder reads them" t builder-1 ack builder-1 "$M31"; sq builder-1; pull coordinator; has "R31: ... and the task closes" "CARD 02: Closed | 7 Refresh dashboard" card 02

whole; fi

if part 15; then
# R32: one gate for "may this task move now". The tasks stand at every place from which a command could move them, with a checked candidate; each word that holds a task is said, and then every such command is run.
TMP="$TMP/p15"; mkdir "$TMP"; code30; BASE32="$(dev30)"; team g32 g30t; for K in owner_items_max:99 schedule_order.2:06; do tq coordinator setting coordinator --key "${K%%:*}" --value "${K#*:}"; done; sq coordinator
work30 05 f05 "text of 05"; pass30 05 >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 05 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; do_docs 05
work30 02 f02 "text of 02"; pass30 02 yes >/dev/null; work30 01 f01 "text of 01"; work30 04 f04 "text of 04"
V32="$(g30 rev-parse t04)"; tq builder-1 start builder-1 04; tq builder-1 checked builder-1 04 --commit "$V32" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V32"
tq builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit="$V32" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1
tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence e --commit "$V32"; sq reviewer-1; pass30 01 >/dev/null
tq coordinator setting coordinator --key schedule --value coordinator; tq coordinator card coordinator 06 --title "Task 06" --goal "command 06 works" --reviewer reviewer-1 --lane 2 --holds "src/t06" --uses none
tq coordinator criterion coordinator 06 --id A1 --text "command 06 prints the expected output of the day" --check "run the command" --expect "the output says so"; lok 06
cand30 02,01 > "$TMP/g30cand" 2>&1; cp "$TMP/g30cand" "$TMP/list32"; green30 02,01 pass >/dev/null 2>&1; GREEN32="$(ls "$C/merger/checked" | grep -c "merger--$(sha30 | cut -c1-12)")"; DEV32="$(dev30)"; sq merger
at32() { pull coordinator; local T; for T in "$@"; do printf '%s:%s:%s ' "$T" "$(at30 $T)" "$(sed -n 's/^  "held_by": "\(..\).*/\1/p' "$C/coordinator/tasks/$T.json")"; done; }
has "R32: the places: two at the merge with a checked candidate, one at the pickup, one at its review, one at its documents, one that is ready" "^01:6:me 02:6:me 03:2:bu 04:5:re 05:7:re 06:1:co $" at32 01 02 03 04 05 06
has "R32: tasks named with a comma between them, as the usage prints it, make the candidate" "with task 0[12],0[12], one merge commit for each" cat "$TMP/list32"
has "R32: ... the run on the candidate is on record" "^2$" echo "$GREEN32"

# Every command of the tool stands in one of the two lists: MOVERS are those whose record or run can move a task or its code. A new command that is in neither fails here, and a mover is tried below.
MOVERS32="impact expect exam part interface release deadline heard retract ack candidate card cards checked decide doc docs-check finish landed list-check list-final list-read only owner ready resume route schedule setting start"
OTHERS32="again cause input known proven trouble definition interface-read ci fetch pace design design-read prove after-join agent-state approval arch baseline board brief check clear code component connect copies copy criterion cycle doctor due earlier flow helper history inbox lacks lesson metrics model moves next note pause plain plan preflight programs project publish qa read reflect replay requirement role role-kind run-bg runway search send settings show status still takeover turn turn-text unsaved usage verify vision"
has "R32: every command is known as one that can move a task or as one that cannot" "^same$" bash -c "cd '$SRC' && python3 -c \"
import team
known = set('$MOVERS32 $OTHERS32'.split()); have = set(next(a for a in team.parser()._actions if a.choices and 'card' in a.choices).choices)
print('same' if known == have else sorted(known ^ have))\""
held32() { # held32 <word> : the team with this word of the owner, or this mark on every task; then everything that could move one
  local R T W="$1"; C="$TMP/g32-$W"; cp -R "$TMP/g32" "$C"; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done
  case "$W" in pause) tq coordinator pause coordinator --owner-said "stop all work for now" ;;
    limit) tq coordinator card coordinator 07 --title "Task 07"; tq coordinator only coordinator --tasks 07 --owner-said "only task 07 for now" ;;
    question) for T in 01 02 03 04 05 06; do tq coordinator owner coordinator --ask "Shall task $T go in at all?" --task $T --recommend wait --default "it waits"; done ;;
    blocked) for T in 01 02 03 04 05 06; do tq coordinator card coordinator $T --blocked "the partner must sign first"; done ;;
    person) for T in 01 02 03 04 05 06; do tq coordinator card coordinator $T --person-step "a person signs the contract"; done ;; esac; sq coordinator
  { t coordinator setting coordinator --key schedule --value auto; t coordinator schedule coordinator; t coordinator card coordinator 06 --status "In progress" --step "2 Confirm pickup" --held-by builder-2; t builder-1 start builder-1 03
    t coordinator card coordinator 03 --step "3 Report"; t reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit="$V32" --attacked "a caller that hangs" --body V; sq reviewer-1
    t reviewer-1 docs-check reviewer-1 05 --evidence "read against the verdict of the task"; sq reviewer-1; t coordinator route coordinator --all; t coordinator route coordinator --even
    t coordinator card coordinator 04 --status "In review" --step "6 Close" --held-by merger; sq coordinator; cand30 --move; cand30; cand30 01; cand30 --move
    t merger landed merger 01 --branch dev --commit "$(g30 rev-parse t01)" --head "$(g30 rev-parse t01)" --root "$K30"; t merger landed merger 05 --branch dev --commit "$DEV32" --for documents
    t coordinator ready coordinator --topic data --field "place=development=invented"; t coordinator ready coordinator --topic data --owner-said "invented is right"
    tq builder-1 note builder-1 --task 03 --text "a word"; sq merger; sq builder-1; sq builder-2; sq reviewer-1; sq coordinator; } > "$TMP/g32said" 2>&1
  has "R32: $W: no command moved a task: a report is taken and goes no further, the ready one does not start" "^01:6:me 02:6:me 03:2:bu 04:[56]:.. 05:7:.. 06:1:co $" at32 01 02 03 04 05 06
  has "R32: $W: ... nor its code, and no merge is recorded" "^$DEV32 1$" echo "$(dev30) $(ls "$C"/coordinator/landed | wc -l | tr -d ' ')"
  has "R32: $W: ... no assign went out for any of them" "^0$" echo "$(ls "$C/coordinator/messages" | sort > "$TMP/g32b"; ls "$TMP/g32/coordinator/messages" | sort | comm -13 - "$TMP/g32b" | while read -r M; do grep -l '"type": "assign"' "$C/coordinator/messages/$M"; done | wc -l | tr -d ' ')"
  lacks "R32: $W: ... and no program error" "Traceback\|^FAULT" cat "$TMP/g32said"; }
for W32 in limit question blocked person pause; do held32 $W32; done
tq coordinator resume coordinator --owner-said "go on with the work"; sq coordinator; sq merger; tq coordinator route coordinator --all; cand30 --move >/dev/null 2>&1; sq merger; cand30 > "$TMP/g30cand" 2>&1; green30 04 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; sq builder-1; sq coordinator
has "R32: the word is taken back: all of it goes on" "^01:7:.. 02:7:.. 03:2:bu 04:7:.. 05:8:.. 06:2:bu $" at32 01 02 03 04 05 06
# A task that the owner's word holds takes no place of the limit on started tasks.
team g32o ../base; tq coordinator card coordinator 02 --needs none --replace-needs; tq coordinator card coordinator 03 --needs none --replace-needs; tq coordinator setting coordinator --key work.open_max --value 1; tq coordinator setting coordinator --key schedule_build --value 5; sq coordinator
has "R32: over the limit of started tasks the second one waits" "CARD 03: Specified" card 03
tq coordinator only coordinator --tasks 03 --owner-said "only task 03 now, leave the rest"; sq coordinator; has "R32: ... the owner names that one alone: what the owner has just stopped counts no more, and it starts" "CARD 03: In progress" card 03
# A merge stands on the runs that are on record, not on where the setting puts the full check at the moment.
g30 push -q -f origin "$BASE32:refs/heads/dev" 2>/dev/null; team g32f g30t; work30 01 f1 "BROKEN"; pass30 01 >/dev/null; tq coordinator setting coordinator --key checks.full_at --value review; sq coordinator
cand30 > "$TMP/g30cand" 2>&1; has "R32: the full check moves to the review while a PASS on the quick one waits: a run is owed" "checks.sh full --for merge" cat "$TMP/g30cand"
has "R32: ... and nothing is merged without it" "REFUSED dev was not moved: the candidate .* waits for its full run" cand30 --move
team g32h g30r; work30 02 f2 "good"; pass30 02 yes >/dev/null; tq coordinator setting coordinator --key checks.full_at --value train; sq coordinator; cand30 > "$TMP/g30cand" 2>&1
has "R32: ... the other way round the run of the review stands, and none is owed again" "No run is owed" cat "$TMP/g30cand"; has "R32: ... and the task is merged" "^dev is now at" cand30 --move

whole; fi

if part 16; then
# R33: nothing stands still silently. A branch that the base has overtaken goes back to its builder, as one with a conflict does.
TMP="$TMP/p16"; mkdir "$TMP"; code30; team g33 g30t; tq coordinator setting coordinator --key owner_items_max --value 99; tq product-manager component product-manager --name core --paths "src" --purpose "the core of the product"; sq product-manager
for T in 01 02 03; do g30 checkout -q -B t$T origin/dev; mkdir -p "$K30/src"; printf 'text %s' "$T" > "$K30/src/t$T"; g30 add -A; g30 commit -qm "Task $T"; g30 push -q -f origin t$T 2>/dev/null
  pass30 $T >/dev/null; tq reviewer-1 arch reviewer-1 --root "$K30" --task $T --commit "$(g30 rev-parse t$T)"; tq reviewer-1 finish reviewer-1 --task $T --result PASS --subject "every point passes" --well ran --ref commit="$(g30 rev-parse t$T)" --attacked "a caller that hangs" --body V; sq reviewer-1; done
cand30 > "$TMP/g30cand" 2>&1; has "R33: one component at a time: the first task of it is in the candidate, the others are left out" "LEFT OUT task 02: it changes the same component as task 01" cat "$TMP/g30cand"
green30 01 pass >/dev/null; has "R33: the first one lands, and what it has overtaken goes back to its builder at once" "Task 02 goes back to its builder: .*task 01 changed the component core" cand30 --move; sq merger
has "R33: ... both cards are with the builder, who owes the step" "task 02 at step 3 Report.*task 03 at step 3 Report" bash -c "cd '$C/builder-1' && git pull -q --rebase origin team-state; python3 team.py due builder-1 | tr '\n' ' '"
has "R33: ... the assign names what to do" "Bring the branch of task 02 up to the present dev" bash -c "cd '$C/builder-1' && grep -h 'merge check of task 02' -r messages; grep -rh 'Bring the branch of task 02' checked messages"
g30 checkout -q t02; g30 merge -q -m up origin/dev; g30 push -q origin t02; V33="$(g30 rev-parse t02)"; tq builder-1 checked builder-1 02 --commit "$V33" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V33"
tq builder-1 finish builder-1 --task 02 --result done --subject "the branch is up to date" --well built --ref commit="$V33" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1
( cd "$K30" && tq reviewer-1 arch reviewer-1 --root "$K30" --task 02 --commit "$V33" ); tq reviewer-1 verify reviewer-1 02 --id A1 --passes yes --evidence e --commit "$V33"; tq reviewer-1 finish reviewer-1 --task 02 --result PASS --subject "every point passes" --well ran --ref commit="$V33" --attacked "a caller that hangs" --body V; sq reviewer-1
cand30 > "$TMP/g30cand" 2>&1; green30 02 pass >/dev/null; has "R33: ... brought up to date and verified again it lands" "Task 02 recorded as merged" cand30 --move
# A lane that no builder has: the import, doctor and the coordinator's duties say it, with a command that works as printed.
team g33l ../base; tq coordinator card coordinator 02 --needs none --replace-needs --lane other; tq coordinator card coordinator 03 --needs none --replace-needs --lane "a b"; sq coordinator
has "R33: a ready task in a lane without a builder is a duty of the coordinator" "DUE lane: task .*02.*: no builder has the lane other, so no task of it ever starts" t coordinator due coordinator
has "R33: ... a save of another role wakes the coordinator for it" "WAKE coordinator" bash -c "cd '$C/builder-2' && ./sync.sh builder-2 again >/dev/null 2>&1; grep -rl coordinator wakes >/dev/null && echo 'WAKE coordinator'"
has "R33: ... and doctor names each lane" "NOTE.*no builder has the lane a b (task 03): none of its tasks ever starts" t coordinator doctor
t coordinator due coordinator | sed -n 's/.*lane other, so no task of it ever starts\. team\.py \([^;]*\).*/\1/p' > "$TMP/cmd33"
has "R33: ... the printed command works as it stands" "kind builder, model" bash -c "cd '$C/coordinator' && eval \"python3 team.py \$(cat '$TMP/cmd33')\""; sq coordinator
has "R33: ... then the task starts" "CARD 02: In progress" card 02
printf 'id,title,goal,lane\n71,Page,A page is shown,far\n' > "$TMP/p33.csv"
has "R33: the import names a lane that no builder has" "WARNING no builder has the lane far (task 71)" bash -c "cd '$C/coordinator' && python3 import_plan.py coordinator '$TMP/p33.csv'"
# What the owner limited the work to is done, and other tasks are left: the coordinator asks.
team g33o ../passed; for T in 02 03; do tq coordinator card coordinator $T --needs none --replace-needs; done; tq coordinator only coordinator --tasks 01 --owner-said "only task 01"; sq coordinator; do_land 01; do_docs 01; do_done 01; sq coordinator
for M in $(cd "$C/coordinator" && python3 team.py inbox coordinator | sed -n 's/.*"id": "\([^"]*\).*/\1/p'); do tq coordinator ack coordinator "$M"; done; sq coordinator
has "R33: the limit's work is done and other tasks are left: the coordinator owes the question to the owner" "DUE limit: what the owner limited the work to (task 01) is done, and [0-9]* other tasks wait for the owner.s word.*team.py owner coordinator --task" t coordinator due coordinator
t coordinator due coordinator | sed -n 's/.*Ask: team\.py \(.*\)$/\1/p' > "$TMP/cmd33"; has "R33: ... with a command that works as it stands" "^Question Q.* recorded" bash -c "cd '$C/coordinator' && eval \"python3 team.py \$(cat '$TMP/cmd33')\""
lacks "R33: ... asked once, it is on the list of the person and owed no more" "DUE" t coordinator due coordinator
# A line that asks for a start is made by the function that judges the start: it can be done as it stands, and the state moves.
team g33r ../reported; tq coordinator setting coordinator --key schedule_review --value 1; tq coordinator card coordinator 03 --needs none --replace-needs --person-step "a person signs"; Q33="$(t coordinator owner coordinator --ask "Is it signed" --task 03 --recommend "sign it" --default "it waits" | sed -n 's/^Question \(Q[^ ]*\) .*/\1/p')"
tq coordinator owner coordinator --answer "$Q33" --text "yes"; tq coordinator only coordinator --tasks 03 --owner-said "only task 03 now"; sq coordinator
for R in coordinator builder-1 reviewer-1; do pull $R; for M in $(cd "$C/$R" && python3 team.py inbox $R | sed -n 's/.*"id": "\([^"]*\).*/\1/p'); do tq $R ack $R "$M"; done; sq $R; done
has "R33: a task in review that the owner's limit holds takes no place of its builder: the one task that is left can be given" "DUE .*task 03 .*: team.py card coordinator 03 .*--held-by builder-1" t coordinator due coordinator
t coordinator due coordinator | sed -n 's/^DUE .*: team\.py \(card coordinator 03 .*\)$/\1/p' > "$TMP/cmd33"; ok "R33: ... with the command as it is printed" bash -c "cd '$C/coordinator' && eval \"python3 team.py \$(cat '$TMP/cmd33')\""; has "R33: ... and it is begun" "CARD 03: In progress" card 03
team g33p ../base; tq coordinator card coordinator 02 --needs none --replace-needs; tq coordinator setting coordinator --key schedule --value coordinator; echo "A tool that prints." > "$TMP/about33"
tq coordinator project coordinator --name "A tool" --goal "every command prints" --done-when "a user sees it" --details "$TMP/about33" --host local; tq coordinator project coordinator --understanding "goal: print; scope: all; out: none; open risks: none" --agreed "yes"; tq coordinator project coordinator --plan-agreed "yes"; sq coordinator; tq product-manager vision product-manager --text "A user sees what every command prints without asking"; tq product-manager requirement product-manager --id R1 --text "Every command prints its line"; sq product-manager
for T in 01 02 03; do tq coordinator card coordinator $T --requirements R1; done; tq coordinator project coordinator --plan-agreed "yes"; sq coordinator
t coordinator due coordinator > "$TMP/due33"; sed -n 's/^DUE assign: task 02 .*In this order: team\.py \(send .*\); then start.*/\1/p' "$TMP/due33" > "$TMP/cmd33"
has "R33: a builder that has not read the project: the line asks for the assign that sends it there, not for a start that is refused" "DUE assign: task 02 is ready for builder-2: builder-2 has not read" cat "$TMP/due33"
ok "R33: ... with a command that works as it stands" bash -c "cd '$C/coordinator' && eval \"python3 team.py \$(cat '$TMP/cmd33')\""; sq coordinator; tq builder-2 read builder-2; sq builder-2
for M in $(cd "$C/builder-2" && python3 team.py inbox builder-2 | sed -n 's/.*"id": "\([^"]*\).*/\1/p'); do tq builder-2 ack builder-2 "$M"; done; sq builder-2
t coordinator due coordinator | sed -n 's/^DUE assign: task 02 .*: team\.py \(card .*\)$/\1/p' > "$TMP/cmd33"; ok "R33: ... then the start is asked for, and it is accepted" bash -c "cd '$C/coordinator' && [ -s '$TMP/cmd33' ] && eval \"python3 team.py \$(cat '$TMP/cmd33')\""
whole; fi

if part 16; then
# A damaged list of the commands that are not shared yet: one plain line, and the save and --remake go on.
team g34 ../base; S34="$C/builder-1"; tq builder-1 note builder-1 --task 01 --text "the first note"; tq builder-1 note builder-1 --task 01 --text "the second note"
python3 - "$S34/.unsaved" <<'PYEOF'
import sys
text = open(sys.argv[1], "rb").read(); open(sys.argv[1], "wb").write(text[:-15])
PYEOF
t builder-1 due builder-1 > "$TMP/due34" 2>&1; has "R34: a damaged .unsaved: one plain line, and no traceback" "^NOTE the list of the commands that are not shared yet .* was damaged" cat "$TMP/due34"; lacks "R34: ... no traceback" "Traceback" cat "$TMP/due34"
( cd "$S34" && ./sync.sh builder-1 --remake ) > "$TMP/remake34" 2>&1; has "R34: ... --remake works, and names the record whose command could not be read" "REFUSED 1: files notes/" cat "$TMP/remake34"
has "R34: ... what could be read is made again" "the first note" bash -c "cat '$S34'/notes/*"
whole; fi

if part 17; then
# N4: some roles rest while the others go on, and a rest ends by itself at its time.
TMP="$TMP/p17"; mkdir "$TMP"; team n4 ../base; soon() { python3 -c "import datetime,sys; print((datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(minutes=int(sys.argv[1]))).strftime('%Y-%m-%d %H:%M'))" "$1"; }
past_n4() { ( cd "$C/coordinator" && git pull -q --rebase origin team-state; python3 - <<'PYEOF'
import json
c = json.load(open("config.json"))
for rest in [c["paused"]] + list((c["paused"].get("roles") or {}).values()):
    if rest.get("until"):
        rest["until"] = "2026-01-01 00:00 UTC"
json.dump(c, open("config.json", "w"), indent=2)
PYEOF
  ); raw coordinator; }
tq coordinator card coordinator 02 --needs none --replace-needs; tq coordinator card coordinator 03 --needs none --replace-needs --lane 2; sq coordinator
has "N4: before the rest the builder owes its task" "DUE task 01" t builder-1 due builder-1
refused "N4: a rest of a role that the team does not have" t coordinator pause coordinator --roles builder-9 --owner-said "stop it"
refused "N4: ... with markup for a name" t coordinator pause coordinator --roles '<img src=x>' --owner-said "stop it"
refused "N4: ... with no name" t coordinator pause coordinator --roles " , " --owner-said "stop it"
refused "N4: ... of the coordinator alone" t coordinator pause coordinator --roles coordinator --owner-said "stop it"
refused "N4: ... until a time that has passed" t coordinator pause coordinator --roles builder-1 --until "2026-01-01 00:00" --owner-said "stop it"
refused "N4: ... until something that is no time" t coordinator pause coordinator --roles builder-1 --until 'tomorrow; $(id)' --owner-said "stop it"
refused "N4: a builder puts another role to rest" t builder-2 pause builder-2 --roles builder-1 --owner-said "stop it"
Q36="$(t coordinator owner coordinator --ask "May builder-1 rest" --recommend yes --default "it works on" --holds none | sed -n 's/^Question \(Q[^ ]*\) .*/\1/p')"
refused "N4: a question without an answer is no word of the owner" t coordinator pause coordinator --roles builder-1 --owner-said "$Q36"
tq coordinator owner coordinator --answer "$Q36" --text "yes, until the night is over"
has "N4: a role rests by the owner's answer to a recorded question" "^RESTS builder-1, by the owner's word (.*): \"yes, until the night is over (question $Q36)\", until 20.*" t coordinator pause coordinator --roles builder-1 --until "$(soon 90)" --owner-said "$Q36"; sq coordinator
has "N4: ... it owes nothing, and due says who rests until when" "^RESTS builder-1.*Nothing is due from builder-1" t builder-1 due builder-1; lacks "N4: ... no line DUE" "^DUE" t builder-1 due builder-1
has "N4: ... its brief says so first" "^RESTS builder-1" bash -c "cd '$C/builder-1' && python3 team.py brief builder-1 | head -1"
has "N4: ... and its state is a rest, not a standstill" "^paused: it rests until 20.*" t coordinator agent-state --name builder-1
has "N4: ... the cycle and the brief of the coordinator name it" "^RESTS builder-1" t coordinator cycle; has "N4: ... (brief)" "^RESTS builder-1" t coordinator brief coordinator; has "N4: ... (doctor)" "NOTE  RESTS builder-1" t coordinator doctor
lacks "N4: ... it is no free builder" "Free builders:.*builder-1" t coordinator plan; has "N4: ... the other builder goes on" "DUE task 02" t builder-2 due builder-2
has "N4: ... no save wakes it" "^none$" bash -c "cd '$C/builder-2' && ./sync.sh builder-2 again 2>&1 | grep 'WAKE builder-1' || echo none"
edit coordinator 01 '{"updated": "2026-01-01 00:00 UTC"}'; ( cd "$C/coordinator" && python3 -c "
import json; p='status/builder-1.json'; c=json.load(open(p)); c['updated']='2026-01-01 00:00 UTC'; c['task']='01'; json.dump(c, open(p,'w'), indent=2)" ); raw coordinator
lacks "N4: ... a task that lies with it for days is no duty of the coordinator" "DUE recover\|DUE follow-up\|DUE standing" t coordinator due coordinator
has "N4: ... and its state stays a rest" "^paused" t coordinator agent-state --name builder-1; tq coordinator card coordinator 04 --title "Task 04" --goal "command 04 works" --reviewer reviewer-1 --lane 1 --holds "src/t04" --uses none; tq coordinator criterion coordinator 04 --id A1 --text "command 04 prints the expected output of the day" --check "run the command" --expect "the output says so"; lok 04; tq coordinator setting coordinator --key schedule_build --value 3; sq coordinator
has "N4: ... no card starts for it" "CARD 04: Specified" card 04; has "N4: ... and the plan says why" "WAITS task 04 (rest): the owner put builder-1 to rest" t coordinator plan --next
past_n4; has "N4: at its time the rest ends by itself, and the next cycle says so" "^REST OVER: builder-1 rested until 2026-01-01" t coordinator cycle; lacks "N4: ... once" "REST OVER" t coordinator cycle
has "N4: ... it owes its task again" "^DUE task 01" t builder-1 due builder-1; sq coordinator; has "N4: ... and the next save starts what is ready for it" "CARD 04: In progress" card 04
tq coordinator pause coordinator --roles builder-1,builder-2 --owner-said "both rest"; sq coordinator; refused "N4: resume of a role that does not rest" t coordinator resume coordinator --roles reviewer-1 --owner-said "go on"
has "N4: resume without a name does not end the rest of single roles by accident" "REFUSED The team is not paused.*These roles rest: builder-1, builder-2" t coordinator resume coordinator --owner-said "go on"
tq coordinator resume coordinator --roles builder-2 --owner-said "builder-2 goes on"; sq coordinator; has "N4: one of two goes on" "^DUE task 02" t builder-2 due builder-2; has "N4: ... the other one rests until the owner says go on" "^RESTS builder-1.*until the owner says go on" t builder-1 due builder-1
tq coordinator pause coordinator --until "$(soon 60)" --owner-said "all rest for an hour"; sq coordinator; has "N4: the whole team rests until a time" "^PAUSED by the owner.*It ends by itself at 20" t reviewer-1 due reviewer-1
tq coordinator resume coordinator --owner-said "go on"; sq coordinator; has "N4: ... the end of the pause of the team leaves the rest of the role as it was" "^RESTS builder-1" t builder-1 due builder-1
tq coordinator pause coordinator --until "$(soon 60)" --owner-said "all rest for an hour"; sq coordinator; past_n4; has "N4: ... and the pause of the whole team ends by itself too" "REST OVER: the whole team rested until" t coordinator cycle; has "N4: ... (due)" "^DUE" t builder-2 due builder-2
# The usage limit: what the project's command prints is a number and a time, and nothing else is believed or shown.
team n4u ../base; for T in 02 03; do tq coordinator card coordinator $T --needs none --replace-needs; done; tq coordinator card coordinator 03 --lane 2; tq coordinator setting coordinator --key schedule_build --value 1; sq coordinator
has "N4: without a command that prints it: the usage limit is not watched" "NOTE  usage limit: not watched" t coordinator doctor; has "N4: ... (page)" "Usage limit: not watched" bash -c "cd '$C/coordinator' && python3 team.py board >/dev/null 2>&1; cat DASHBOARD.html"
forget_use() { local F; for F in "${C:?}"/*/.usage; do [ ! -f "$F" ] || : > "$F"; done; }   # the next question asks the command again
say_use() { forget_use; printf '%s' "$1" > "$TMP/use"; }
say_use "40%"; tq coordinator setting coordinator --key usage_probe --value "cat '$TMP/use'"; sq coordinator; for R in builder-1 builder-2; do pull $R; done
has "N4: with it doctor says how much is used" "ok    usage limit: 40% used$" t coordinator doctor; lacks "N4: ... and nothing changes" "sage limit" t builder-1 brief builder-1
say_use "83 $(soon 120)"; do_report 02 builder-2; has "N4: from 80 on the brief says: nothing new, land what is finished" "Usage limit: 83% used, it starts anew at 20.*nothing new starts. Land what is finished" t builder-1 brief builder-1
sq builder-2; has "N4: ... no card starts" "CARD 03: Specified" card 03; has "N4: ... and the plan says why" "03 (usage)" t coordinator plan --next; has "N4: ... what is started goes on" "DUE task 01" t builder-1 due builder-1
lacks "N4: ... and nobody owes the start" "DUE assign\|DUE schedule\|DUE standing" t coordinator due coordinator
say_use "96"; has "N4: from 95 on every role saves and rests" "^RESTS builder-1: usage limit: 96% used. Save your records and end the turn" t builder-1 brief builder-1; has "N4: ... nothing is due" "^RESTS builder-1" t builder-1 due builder-1; lacks "N4: ... no DUE" "^DUE" t builder-1 due builder-1
tq coordinator setting coordinator --key usage_save_at --value 100; sq coordinator; has "N4: ... the owner's number counts" "^DUE task 01" t builder-1 due builder-1; tq coordinator setting coordinator --key usage_save_at --value 95; sq coordinator
for BAD in '<script>alert(1)</script>' '83 <b>now</b>' '-5' '96; rm x' 'none' '' '83 2026-99-99 10:00' '1000' '96
97' "\$(id)"; do say_use "$BAD"; has "N4: an answer that is no number and time is not believed: '$(printf '%s' "$BAD" | tr '\n' ' ')'" "usage limit: not known" t coordinator doctor; lacks "N4: ... and is not shown" "script>\|<b>\|rm x\|99-99" t coordinator doctor; done
has "N4: ... and nothing stops because of it" "^DUE task 01" t builder-1 due builder-1
tq coordinator setting coordinator --key usage_probe --value "echo 96; exit 3"; has "N4: a command that fails is no answer" "usage limit: not known" t coordinator doctor
tq coordinator setting coordinator --key usage_probe --value "yes 96"; has "N4: ... one that never stops printing neither" "usage limit: not known" t coordinator doctor
tq coordinator setting coordinator --key usage_probe --value "sleep 6100.7 & sleep 6100.7"; ( cd "$C/coordinator" && sed -i.bak "s/^LIMIT_PROBE=.*/LIMIT_PROBE=2/" limits.sh && rm -f limits.sh.bak ); has "N4: ... one that hangs neither" "usage limit: not known" t coordinator doctor
has "N4: ... it is stopped in time, with what it started" "^stopped$" bash -c "! ps -eo args= | grep -qx 'sleep 6100[.]7' && echo stopped"
whole; fi

if part 18; then
# M20 and M21: the tool plants the faults and runs the test; the traits of a card bring the questions that are answered.
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p18"; mkdir "$TMP"; code30; team p20 g30t; for D in standard deep; do tq coordinator setting coordinator --key depth.$D.faults --value yes; done; sq coordinator
mine() { python3 -c "import glob, json, sys; r = [json.load(open(p)) for p in glob.glob(sys.argv[1] + '/messages/*.json')]; r = [m for m in r if m['type'] == 'handover' and m['task'] == sys.argv[2]]; print(json.dumps(max(r, key=lambda m: m['seq'])))" "$C/$1" "$2"; }
SEE=(sh -c 'grep "$@" || { echo "FAIL: the word is there"; exit 1; }; echo "PASS: the word is there"' see)   # a test that names itself when it is red
work_on() { chosen "$1"; work30 "$1" "src-$1" "good $1"; V="$(g30 rev-parse "t$1")"; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"
  tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"; }
bad() { g30 checkout -q "$V"; printf '%s' "$2" > "$K30/src-$1"; g30 diff > "$TMP/$3"; g30 checkout -q -- .; }   # bad <task> <what the file holds then> <name of the patch>
pv() { local R="$1" T="$2"; shift 2; t "$R" prove "$R" "$T" --root "$K30" --commit "$V" --point A1 "$@"; }
chosen() { local T; for T in "$@"; do pull reviewer-1; tq reviewer-1 list-read reviewer-1 "$T" --fault "the word that it writes is another one"; done; sq reviewer-1; pull builder-1; }   # the faults that the builder plants, named by its reviewer
rep() { local T="$1"; shift; t builder-1 finish builder-1 --task "$T" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" "$@"; }
say_pass() { local T="$1"; shift; t reviewer-1 finish reviewer-1 --task "$T" --result PASS --subject "every point passes" --well ran --ref commit="$V" --body V "$@"; }
work_on 01; bad 01 "wrong" p1; bad 01 "good 01, and more" p2; bad 01 "worse" p3
has "B: where the check commands show no test tool the doctor says so before the first proof, with the setting" "^NOTE .*which test tool the check commands start is not seen.*--key checks.fails_probe" t builder-1 doctor --code "$K30"
has "B: ... its green run is refused, with what to do" "^REFUSED NOT A PROOF: .*names none of the tests that passed.*PASS <name>.*--key checks.passes_probe" pv builder-1 01 --fault "$TMP/p1" --chosen-by reviewer-1 -- grep -q good src-01
has "M20: a report without a proof is not recorded, and the refusal prints the command" "it stands on 1 fault that builder-1 planted on commit $V and a test caught, and 0 are recorded.*team.py prove builder-1 01 --point <A1> --fault <patch file> --chosen-by <the role that named it> -- " rep 01 --faults "planted=9 caught=9 chosen-by=reviewer-1"
refused "M20: the builder does not choose its own faults" pv builder-1 01 --fault "$TMP/p1" -- "${SEE[@]}" -q good src-01
has "M20: a dry run says what would run, and runs nothing" "DRY RUN: a copy of commit $V.*p1: src-01.*: .*grep.* -q good src-01. Nothing was run" pv builder-1 01 --fault "$TMP/p1" --chosen-by reviewer-1 --dry-run -- "${SEE[@]}" -q good src-01
has "M20: a test that is red without the fault proves nothing" "NOT A PROOF: the run without the fault is not green" pv builder-1 01 --fault "$TMP/p1" --chosen-by reviewer-1 -- "${SEE[@]}" -q nothing src-01
has "M20: ... and doctor names what may be missing in the copy" "NOTE .*makes a fresh copy ready to run.*--key checks.prepare" t builder-1 doctor --code "$K30"
has "M20: a fault the test does not see survives" "^SURVIVED p2 for point A1 of task 01" pv builder-1 01 --fault "$TMP/p2" --chosen-by reviewer-1 -- "${SEE[@]}" -q good src-01
has "M20: ... a report beside a surviving fault says why it may stay" "1 planted faults were not caught on commit" rep 01
has "M20: a fault that is caught is recorded with the exit codes" "^CAUGHT p1 for point A1 of task 01 on commit" pv builder-1 01 --fault "$TMP/p1" --chosen-by reviewer-1 -- "${SEE[@]}" --quiet good src-01
has "M20: ... what stands behind -- is the test's own, options too" '"--quiet"' bash -c "cat '$C/builder-1'/proofs/*.json"
has "M20: ... the later catch of the same patch ends the survivor" "^CAUGHT p2" pv builder-1 01 --fault "$TMP/p2" --chosen-by reviewer-1 -- "${SEE[@]}" -qx "good 01" src-01
lacks "M20: ... with the first proof doctor says no more of it" "checks.prepare" t builder-1 doctor --code "$K30"; lacks "B: ... once a proof showed its names the doctor is content" "nobody can read" t builder-1 doctor --code "$K30"; ok "M20: ... then the report is recorded" rep 01; has "M20: ... with the count of the records, not a typed one" '"faults": {"planted": 2, "caught": 2, "chosen_by": "reviewer-1", "proofs"' mine builder-1 01
sq builder-1; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit "$V"
has "M20: a PASS stands on a fault of the reviewer's own" "it stands on 1 fault that reviewer-1 planted" say_pass 01
has "M20: ... the reviewer is told that a fault of the builder's is no proof of its own" "^REPEATED: builder-1 planted the same fault" pv reviewer-1 01 --fault "$TMP/p1" -- "${SEE[@]}" -q good src-01
has "M20: ... and it does not count" "1 more were planted by the builder before" say_pass 01
tq reviewer-1 prove reviewer-1 01 --root "$K30" --point A1 --fault "$TMP/p3" -- "${SEE[@]}" -q good src-01; ok "M20: ... with one of its own the PASS stands" say_pass 01; sq reviewer-1
has "M20: a proof is never changed" "a proof is written by team.py prove for the role that ran it" bash -c "cd '$C/reviewer-1' && F=\$(ls proofs/*reviewer-1* | tail -1) && sed -i.b 's/caught/survived/' \$F && rm \$F.b && python3 team.py check reviewer-1; git checkout -q -- proofs"
has "M20: ... nor written for another role" "a proof is written by team.py prove for the role that ran it" bash -c "cd '$C/reviewer-1' && cp \$(ls proofs/*builder-1* | tail -1) proofs/20300101T000000Z-builder-1-aaaa.json && python3 team.py check reviewer-1; rm proofs/20300101T000000Z-builder-1-aaaa.json"
has "M20: ... nor saved with what looks like a key" "looks like it holds a key" bash -c "cd '$C/reviewer-1' && python3 - <<'PY'
import glob, json
r = json.load(open(sorted(glob.glob('proofs/*-reviewer-1-*.json'))[-1])); r['id'] = '20300101T000000Z-reviewer-1-bbbb'; r['patch'] = 'pass' + 'word=abc12345'; json.dump(r, open('proofs/' + r['id'] + '.json', 'w'))
PY
python3 team.py check reviewer-1; rm proofs/20300101T000000Z-reviewer-1-bbbb.json"
# A save that loses takes the proof over: the test does not run a second time.
tq coordinator card coordinator 02 --lane 1; sq coordinator; tq coordinator card coordinator 02 --depth deep; sq coordinator; work_on 02; bad 02 "one" q1; bad 02 "two" q2; bad 02 "three" q3; : > "$TMP/runs"
pv builder-1 02 --fault "$TMP/q1" --chosen-by reviewer-1 -- sh -c "echo x >> '$TMP/runs'; grep -q good src-02 || { echo FAIL: good; exit 1; }; echo PASS: good" >/dev/null; tq coordinator note coordinator --task 02 --text "a word meanwhile"; sq coordinator; R20="$(wc -l < "$TMP/runs" | tr -d ' ')"; ( cd "$C/builder-1" && ./sync.sh builder-1 x > "$C/out" 2>&1 )
has "M20: a save that lost against another one keeps the proof and runs no test again" "^1 $R20\$" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state; echo \$(grep -l '\"task\": \"02\"' proofs/* | wc -l) \$(wc -l < '$TMP/runs')"
designed 02
has "M20: a deep card asks for three" "it stands on 3 faults that builder-1 planted.*and 1 are recorded" rep 02
has "M20: ... several faults of one call share one run without a fault" "^3\$" bash -c ": > '$TMP/runs'; $(declare -f t pv); C='$C' K30='$K30' V='$V'; pv builder-1 02 --fault '$TMP/q2' --fault '$TMP/q3' --chosen-by reviewer-1 -- sh -c \"echo x >> '$TMP/runs'; grep -q good src-02 || { echo FAIL: good; exit 1; }; echo PASS: good\" >/dev/null; echo \$(wc -l < '$TMP/runs')"
ok "M20: ... and then it is recorded" rep 02; sq builder-1
# Where no check command is named the typed number stays, and the record says so. A card that started before keeps its rule.
team p20n ../reported; has "M20: a project without a check command: the number is typed, and the record says that nobody checked it" '"proof": "not checked"' mine builder-1 01
team p20o g30t; tq coordinator setting coordinator --key depth.standard.faults --value yes; sq coordinator; work_on 01; edit builder-1 01 '{"rules": 3}'
has "M20: a card that started before is asked for the typed number" "add --faults .*planted=<n>" rep 01; ok "M20: ... and that is enough for it" rep 01 --faults "planted=1 caught=1 chosen-by=reviewer-1"
# M21: traits and their questions.
team p21 ../base; tq coordinator card coordinator 04 --title "Send the invoice" --goal "each customer gets its invoice exactly once" --reviewer reviewer-1 --lane 1 --holds src/t04 --uses none; tq coordinator criterion coordinator 04 --id A1 --text "the invoice of the day is sent" --check "run the command" --expect "one mail"
sq coordinator; tq product-manager list-check product-manager 04 --result pass --evidence "the checker agent read every point"; sq product-manager; pull coordinator
has "M21: a list is called final with the traits of the card: the refusal prints the whole table" "Which of these traits does task 04 have.*" t coordinator list-final coordinator 04
has "M21: ... with the hint and what in the card says it" "once: .*<- hint: the title says \"send\" and \"invoice\"" t coordinator list-final coordinator 04; has "M21: ... and every other trait beside it" "^  two_users: used or run by more than one user$" t coordinator list-final coordinator 04
refused "M21: none without a why is no answer" t coordinator list-final coordinator 04 --traits none; refused "M21: a trait that is not in the table is refused" t coordinator list-final coordinator 04 --traits "once,magic"
has "M21: the questions are kept with the list" "^PROBE once-3: The same request comes in twice" t coordinator list-final coordinator 04 --traits "once"; sq coordinator
has "M21: the reviewer adds a trait the list did not name" "^PROBE limit-1: " t reviewer-1 list-read reviewer-1 04 --traits-add limit; s reviewer-1 > "$C/out" 2>&1; has "M21: ... its save takes that" "State saved" cat "$C/out"
has "M21: a question of the project that comes later is no question of this card" "^6$" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state; python3 -c \"import team_probes; team_probes.add_row('once', 'Two computers send it at the same moment: how many arrive?')\"; python3 -c \"import json; print(len(json.load(open('acceptance/04.json'))['probes']))\""
tq coordinator card coordinator 04 --status "In progress" --step "2 Confirm pickup" --held-by builder-1; sq coordinator; tq builder-1 start builder-1 04; tq builder-1 card builder-1 04 --step "3 Report"
r21() { t builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit=c0ffee4 --body R --faults "planted=1 caught=1 chosen-by=reviewer-1" "$@"; }
has "M21: the builder reads the questions with its card" "probe once-1: The other side takes the request" t builder-1 show builder-1
has "M21: a report without the answers names each question" "6 of 6 probes of this task have no answer: once-1: .*limit-3: " r21 --attacked "many callers" --not-attacked none
A21=(); for P in once-1 once-2 once-3 limit-1 limit-2; do A21+=(--probe "$P=not here: nothing is sent twice by it"); done
has "M21: ... one that is missing too" "1 of 6 probes of this task have no answer: limit-3" r21 "${A21[@]}" --attacked "many callers"
refused "M21: an answer to a question nobody asked is refused" r21 "${A21[@]}" --probe "limit-3=not here: it has no number" --probe "magic-1=tried it all again"
has "M21: when nothing was tried the report still says what was attacked" "says what the builder attacked" r21 "${A21[@]}" --probe "limit-3=not here: it has no number"
ok "M21: with one that was tried the answers are the attack lines" r21 "${A21[@]}" --probe "limit-3=zero and minus one were refused with a message"
has "M21: ... and the record keeps them" '"attacked": "limit-3: zero and minus one' mine builder-1 04; sq builder-1; tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence e --commit c0ffee4
v21() { t reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee4 --body V "$@"; }
has "M21: a PASS answers them again, by the reviewer itself" "6 of 6 probes of this task have no answer" v21
ok "M21: ... and may answer one more of the table that the work showed to belong here" v21 "${A21[@]}" --probe "limit-3=zero was refused" --probe "waits-1=the other side hung, and it ended after a minute"
tq coordinator card coordinator 05 --title "Delete old files" --goal "old files are deleted" --reviewer reviewer-1 --lane 2 --holds src/t05 --uses none --depth light --needs 04; tq coordinator criterion coordinator 05 --id A1 --text "the old files are deleted" --check "run it" --expect "gone"; sq coordinator
tq product-manager list-check product-manager 05 --result pass --evidence "the checker agent read every point"; sq product-manager; has "M21: a light card is asked for none: a note says what its words may mean" "^NOTE its words may mean the traits deletes" t coordinator list-final coordinator 05
unset KIT_CHECKS_LOAD
whole; fi

if part 19; then
# M22: the ways to fail are written before the code of a risky task and read by a second role; a task that keeps coming back gets a new design with one cause.
TMP="$TMP/p19"; mkdir "$TMP"; code30; team p22 g30t; for D in standard deep; do tq coordinator setting coordinator --key depth.$D.faults --value no; done; tq coordinator setting coordinator --key depth.deep.second_reader --value no; sq coordinator
printf '%s\n' "the file is written x the program ends in the middle -> the old file stays whole" "the lock is taken x a second program takes it too -> the second one waits and says so" "the list is read x the file is gone -> an empty list, and a warning" > "$TMP/d1"
sed 's/the list is read/the list is sent/' "$TMP/d1" > "$TMP/d2"; sed 's/the list is read/the list is kept/' "$TMP/d1" > "$TMP/d3"; echo "it can fail in many ways" > "$TMP/d0"
begin() { tq coordinator list-final coordinator "$1" --traits 'none: the tool is tested'; tq coordinator route coordinator --all; sq coordinator; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"; sq builder-1; }
built() { work30 "$1" "src-$1" "good $1 $2"; V="$(g30 rev-parse "t$1")"; tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"; }
rep() { local T="$1"; shift; t builder-1 finish builder-1 --task "$T" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" "$@"; }
back() { sq builder-1; tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes no --evidence "it prints nothing" --commit "$V"; tq reviewer-1 finish reviewer-1 --task "$1" --result "NOT PASS" --subject "one defect is left" --well ran --ref commit="$V" --defect "data: the second line is lost" --body V; sq reviewer-1; tq coordinator route coordinator --all; sq coordinator; pull builder-1; }
has "M22: what the project calls a risk is one list for each word" "A risk is set as risk.<money|data|machine|access|tenant|erase|migration|truth> with a list" t coordinator setting coordinator --key risk.gold --value '["src-06"]'
ok "M22: ... and is set with a command" t coordinator setting coordinator --key risk.data --value '["src-06"]'; tq coordinator card coordinator 06 --title "Task 06" --goal "command 06 works" --reviewer reviewer-1 --lane 1 --holds src-06 --uses none --depth light
tq coordinator criterion coordinator 06 --id A1 --text "command 06 prints the expected output of the day" --check "run the command" --expect "the output says so"; sq coordinator; lok 06
begin 06; has "M22: a card that touches it is deep, though typed light" '"risk": "data: src-06"' cat "$C/builder-1/tasks/06.json"
has "M22: ... and the builder is told before the code" "^DUE design: task 06 is deep (it touches data: src-06): before the code its ways to fail are written down" t builder-1 due builder-1
has "M22: a mark a hand takes away is refused" "The marks 'rules', 'frozen' and 'risk'\|marks 'rules', 'frozen' and 'risk'" bash -c "cd '$C/builder-1' && sed -i.b 's/\"risk\": \"data: src-06\"/\"risk\": \"\"/' tasks/06.json && rm tasks/06.json.b && python3 team.py check builder-1; git checkout -q -- tasks"
built 06 one; has "M22: a report without a design is not recorded, and the refusal prints the command" "team.py design builder-1 06 --file" rep 06
has "M22: a sentence is no design" "A design has 3 rows or more of the form.*this one has 0 rows" t builder-1 design builder-1 06 --file "$TMP/d0"; refused "M22: another role does not write it" t reviewer-1 design reviewer-1 06 --file "$TMP/d1"
has "M22: a design names its reader" "Design 1 of task 06 written, 3 rows. reviewer-1 reads it" t builder-1 design builder-1 06 --file "$TMP/d1"; sq builder-1
has "M22: the builder does not read its own design" "read by another role than the builder" t builder-1 design-read builder-1 06 --result pass --text "I looked at every row"
has "M22: ... a design nobody read holds the report" "read design 1 of task 06, which builder-1 waits for" rep 06
has "M22: the reader is asked with a message" "assign from builder-1: Read design 1 of task 06" t reviewer-1 due reviewer-1
refused "M22: a reading says what was looked for" t reviewer-1 design-read reviewer-1 06 --result pass --text fine
ok "M22: gaps go back to the builder" t reviewer-1 design-read reviewer-1 06 --result gaps --text "what if the disk is full"; sq reviewer-1
has "M22: ... who writes it anew" "^DUE design: design 1 of task 06 has gaps (reviewer-1: what if the disk is full)" t builder-1 due builder-1
refused "M22: the same words are no new design" t builder-1 design builder-1 06 --file "$TMP/d1"
tq builder-1 design builder-1 06 --file "$TMP/d2"; sq builder-1; tq reviewer-1 design-read reviewer-1 06 --result pass --text "a full disk is there now"; sq reviewer-1
ok "M22: with a design that was read the report is recorded" rep 06; sq builder-1
has "M22: a design is never changed" "a design and its reading are written once" bash -c "cd '$C/builder-1' && sed -i.b 's/list is sent/list is lost/' designs/06--2.json && rm designs/06--2.json.b && python3 team.py check builder-1; git checkout -q -- designs"
# A card of any depth that comes back again and again.
tq coordinator card coordinator 06 --status Paused; tq coordinator setting coordinator --key wip_limit --value 3; sq coordinator; begin 01; built 01 one; ok "M22: a standard card is asked for no design" rep 01; back 01; built 01 two; ok "M22: ... nor after one verdict NOT PASS" rep 01 --fixed "1=$V"; back 01; built 01 three
ok "M22: ... nor after two" rep 01 --fixed "1=$V"; back 01; lacks "M22: the coordinator owes no second thing for it" "approach" t coordinator due coordinator
has "M22: after the third the builder owes a new design with the one cause" "^DUE design: task 01 did not pass 3 times.*--cause" t builder-1 due builder-1; built 01 four
has "M22: ... and the report needs it" "did not pass 3 times.*team.py design builder-1 01 --file" rep 01 --fixed "1=$V"
has "M22: ... with the cause" "names the one rule all open defects break" t builder-1 design builder-1 01 --file "$TMP/d3"; tq builder-1 design builder-1 01 --file "$TMP/d3" --cause "a line is counted before it is read"; sq builder-1
tq reviewer-1 design-read reviewer-1 01 --result pass --text "one place counts the lines now"; sq reviewer-1; ok "M22: ... and with it the report is recorded" rep 01 --fixed "1=$V"
whole; fi

if part 20; then
# M23: where a test ran, what ran nowhere, the places of a joined commit, and the faults of a deep task planted again on it.
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p20"; mkdir "$TMP"; code30; team p23 g30t; mainline() { (cd "$C/coordinator" && git pull -q --rebase origin team-state; python3 team.py cycle 2>&1); }
g30 checkout -q -B dev origin/dev; mkdir -p "$K30/net"; echo "a test" > "$K30/net/test_net.py"; echo "a product" > "$K30/net/net.py"; echo switched-on > "$K30/switch"; g30 add -A; g30 commit -qm "a test of the network"; g30 push -q origin dev 2>/dev/null
tq coordinator setting coordinator --key checks.full.skip --value 'printf "%b" "$SKIPS30"'; tq coordinator setting coordinator --key checks.place --value 'echo "$PLACE30"'; sq coordinator; export SKIPS30="" PLACE30="desk; one|two"
has "M23: a run names the system, the kind of processor, the rights and the project's own words, and nothing that ends its line" "|place=$(uname -s) $(uname -m), [a-z ]*, desk_ one_two" run30 "$K30"
lacks "M23: ... without the project's command nothing is said about skipped tests" "|skipped=" run30 "$K30"
tq coordinator setting coordinator --key checks.skips_probe --value 'grep ^SKIP "$1" | cut -d" " -f2-'; tq coordinator setting coordinator --key main_after --value task; sq coordinator; export SKIPS30='SKIP net/test_net.py::online\nSKIP net/test_net.py::$(boom)\n' PLACE30=desk
has "M23: ... with it the run names them, without what a shell would run" "|skipped=net/test_net.py::_(boom);net/test_net.py::online" run30 "$K30"
SKIPS30='SKIP net/test_net.py::online\n'; work30 01 src-01 "good 01"; has "M23: the verdict names a test that ran nowhere" "RAN NOWHERE on this work: net/test_net.py::online" pass30 01 yes
has "M23: ... and its record keeps it" '"ran_nowhere": \[' bash -c "cat '$C/reviewer-1'/messages/*reviewer-1*.json"
has "M23: checked --show names the place and the number" "on Linux.*desk; skipped 1\|on Darwin.*desk; skipped 1" t coordinator checked --show 01
cand30 > "$TMP/g30cand" 2>&1
ok "M23: into the development branch it goes" cand30 --move; sq merger; do_docs 01; do_done 01 >/dev/null 2>&1; sq coordinator
has "M23: ... the merge record keeps what ran nowhere" '"ran_nowhere": \[' cat "$C/merger/landed/01--dev.json"
has "M23: the way to the main branch names the test and no merge" "OWED main: task 01 does not go to the main branch yet: these tests ran nowhere: net/test_net.py::online" mainline
lacks "M23: ... so nobody is told to merge" "bring the finished work to the branch main, .* 1 task (01)" mainline
RUN23="$(sed -n 's/.*"run_on": "\(.*\)".*/\1/p' "$C/coordinator/landed/01--dev.json" | head -1)"; g30 checkout -q "$RUN23"; SKIPS30="" PLACE30=lab; tq reviewer-1 checked reviewer-1 01 --commit "$RUN23" --result pass --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30")")"; sq reviewer-1
has "M23: once it ran in another place the way is open" "bring the finished work to the branch main, .* 1 task (01)" mainline
SKIPS30='SKIP net/test_net.py::online\n' PLACE30=desk; work30 02 src-02 "good 02"; pass30 02 yes >/dev/null
work30 03 net/net.py "another product"; has "M23: ... a change beside the test makes the run too old" "RAN NOWHERE on this work: net/test_net.py::online" pass30 03 yes
cand30 02 > "$TMP/g30cand" 2>&1; has "M23: a later task whose change is not beside the test: it did run, on that place" "SKIPPED here, and it ran on .*lab.*net/test_net.py::online" cat "$TMP/g30cand"; green30 02 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; cand30 03 > "$TMP/g30cand" 2>&1; green30 03 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger
for T in 02 03; do do_docs $T; do_done $T >/dev/null 2>&1; done; sq coordinator
has "M23: ... and stops the way of that task alone" "task 03 does not go to the main branch yet" mainline; lacks "M23: ... not of the other" "task 02 does not go" mainline
tq coordinator decide coordinator --task 03 --asked-by coordinator --question "may it go without that run?" --decision yes --reason "the line is down this week" --effect without-run=net/test_net.py::online --answer yes; sq coordinator
lacks "M23: a decision that names the test lets it through" "task 03 does not go to the main branch" mainline
# The places a joined commit is checked on.
tq coordinator setting coordinator --key checks.places --value '["desk","lab"]'; sq coordinator; tq coordinator card coordinator 04 --depth deep; sq coordinator
for D in deep; do tq coordinator setting coordinator --key depth.$D.design --value no; done; sq coordinator
work30 04 src-04 "good 04"; pass30 04 yes >/dev/null; cand30 > "$TMP/g30cand" 2>&1; has "M23: a candidate names its places, the one with the fewest runs first" "PLACES: before the main branch it is checked on lab. The first is the rarest" cat "$TMP/g30cand"
pull merger; export PLACE30=lab; has "M23: the merge role owes the run where its own computer is such a place" "^DUE place: the joined commit .* was not checked on lab, and this computer is one" t merger due merger
PLACE30=desk; lacks "M23: ... elsewhere it owes nothing it cannot do" "DUE place" t merger due merger; has "M23: ... and the cycle says what is left" "PLACES: the joined commit .* was not checked on lab" mainline
cand30 --move >/dev/null 2>&1; sq merger; do_docs 04; do_done 04 >/dev/null 2>&1; sq coordinator; has "M23: a place without a run holds the main branch" "task 04 does not go to the main branch yet: .*it was not checked on lab" mainline
# candidate --prove: joined with another task the test sees nothing any more.
team p23b g30t; tq coordinator setting coordinator --key depth.deep.faults --value yes; for D in design full_check; do tq coordinator setting coordinator --key depth.deep.$D --value no; done; sq coordinator; for T in 04 05; do tq coordinator card coordinator $T --depth deep; done; sq coordinator
g30 checkout -q -B t04 origin/dev; printf 'on\n' > "$K30/part"; printf '%s\n' '[ ! -f off ] || { echo "nothing to test"; exit 0; }' 'grep -q on part || { echo "FAIL: the part is on"; exit 1; }' 'echo "PASS: the part is on"' > "$K30/check.sh"; g30 add -A; g30 commit -qm "Task 04"; g30 push -q -f origin t04 2>/dev/null; V="$(g30 rev-parse t04)"
faults() { for K in 1 2 3; do g30 checkout -q "$V"; printf 'x %s %s\n' "$1" "$K" > "$K30/part"; g30 diff > "$TMP/f$1$K"; g30 checkout -q -- .; done; }; faults a; faults b
prove3() { t "$1" prove "$1" 04 --root "$K30" --commit "$V" --point A1 --fault "$TMP/f$2""1" --fault "$TMP/f$2""2" --fault "$TMP/f$2""3" --chosen-by reviewer-1 -- sh check.sh; }
pull reviewer-1; tq reviewer-1 list-read reviewer-1 04 --fault "the part is switched off"; sq reviewer-1; pull builder-1; tq builder-1 start builder-1 04; tq builder-1 status builder-1 --task 04 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 04 --step "3 Report"; tq builder-1 checked builder-1 04 --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
prove3 builder-1 a >/dev/null; tq builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked none; sq builder-1; prove3 reviewer-1 b >/dev/null
tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence e --commit "$V"; ok "M23: a deep task with its proofs passes" t reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V; sq reviewer-1
has "M23: the candidate says that its faults can be planted again" "planted again on it: team.py candidate merger --prove" cand30
has "M23: ... alone every fault is still caught" "^Every fault is caught on the candidate" cand30 --prove
g30 checkout -q -B dev origin/dev; echo x > "$K30/off"; g30 add -A; g30 commit -qm "a switch"; g30 push -q origin dev 2>/dev/null; cand30 >/dev/null 2>&1
has "M23: joined with a change that switches its test off nothing sees the faults, and the task is named" "^NOT RUN .* of task 04" cand30 --prove; sq merger; pull coordinator
has "M23: ... and it goes back to its builder" "^3\$" at30 04
unset KIT_CHECKS_LOAD SKIPS30 PLACE30
whole; fi

if part 21; then
# M25: a lesson becomes a part of the tool, and a sentence that is missed again is owed as one.
TMP="$TMP/p21"; mkdir "$TMP"; team p25 ../base; L25=(lesson coordinator --task 01 --text "a retry sends the same order a second time to the partner")
has "M25: a lesson without a form is asked for one, the strongest first" "The strongest form first: --as probe --trait" t coordinator "${L25[@]}" --scope all --cost 1
has "M25: a probe is a question of a trait, with an id of its own" "is a probe now: once-own1" t coordinator lesson coordinator --as probe --trait once --task 01 --text "Two computers send it at the same moment: how many arrive?"
has "M25: ... the table has it" "once-own1" t coordinator settings; lacks "M25: ... and no role gets it as a sentence" "Two computers send it" t builder-1 brief builder-1
refused "M25: a gate that does not exist is refused" t coordinator "${L25[@]}" --as gate --thing magic; refused "M25: a setting that does not exist is refused" t coordinator "${L25[@]}" --as setting --thing magic.key
has "M25: a duty of the depth table is a gate" "is a gate now: design" t coordinator "${L25[@]}" --as gate --thing design
refused "M25: a class that is not in the list is refused" t coordinator "${L25[@]}" --as text --why-text "it is about words" --scope kind:code --class magic
refused "M25: a sentence without the why is refused" t coordinator "${L25[@]}" --as text --scope kind:code --class once
has "M25: a sentence is taken with its why" "Rule L3 written for kind:code" t coordinator "${L25[@]}" --as text --why-text "no machine sees the partner" --scope kind:code --class once; sq coordinator
lacks "M25: nothing is owed for it" "OWED upgrade" t coordinator cycle; sleep "$(( 61 - 10#$(date +%S) ))"
has "M25: a report does not fail on a class that does not exist" "NOTE magic is no class of a lesson.*kept as not sorted" t builder-1 reflect builder-1 --task 01 --step "3 Report" --well w --wrong x --weakest y --lesson "it was sent twice" --lesson-class magic; sq builder-1
lacks "M25: ... and what is not sorted counts for no rule" "OWED upgrade" t coordinator cycle
tq builder-1 reflect builder-1 --task 01 --step "3 Report" --well w --wrong x --weakest y --lesson "it was sent twice" --lesson-class once; sq builder-1
has "M25: a sentence whose class is proposed again is owed as a part of the tool" "OWED upgrade: rule L3 was missed 1 time since it is written (task 01).*--instead-of L3" t coordinator cycle
has "M25: ... the page names it" "missed again as a sentence: L3" bash -c "cd '$C/coordinator' && python3 team.py board >/dev/null; cat DASHBOARD.html"
has "M25: ... and the probe that takes its place ends it" "is a probe now: once-own2" t coordinator lesson coordinator --as probe --trait once --task 01 --text "The answer of the partner is lost: what does the next try do?" --instead-of L3; lacks "M25: ... nothing is owed any more" "OWED upgrade" t coordinator cycle
refused "M25: a rule that is no longer in force has no successor" t coordinator lesson coordinator --as probe --trait once --task 01 --text "Who counts the orders that arrived, and when?" --instead-of L3
tq coordinator setting coordinator --key probes.words.once --value '["("]'; has "M25: doctor names what cannot be read in the questions of the project" "FAULT the questions of the traits (setting probes): " bash -c "cd '$C/coordinator' && python3 - <<'PY'
import json
c = json.load(open('config.json')); c.setdefault('probes', {})['rows'] = 7; json.dump(c, open('config.json', 'w'))
PY
python3 team.py doctor coordinator"
whole; fi

if part 22; then
# M24: a permission has a border. M26: an urgent card goes first, and to who begins it.
TMP="$TMP/p22"; mkdir "$TMP"; team p24 ../base; ask24() { t coordinator owner coordinator --ask "$1" --recommend yes --default "it is not done" "${@:2}" | sed -n 's/^Question \(Q[^ ]*\) recorded.*/\1/p'; }
send24() { t builder-1 send builder-1 --to coordinator --type info --task "$1" --subject "$2" --body "what was done" --permit "$3" "${@:4}"; }
refused "M24: a permission names what exactly it is for" t coordinator owner coordinator --ask "May we restart it?" --recommend yes --default "it is not done" --task 01 --permit "restart the server"
refused "M24: an end that is over is refused" t coordinator owner coordinator --ask "May we restart it?" --recommend yes --default "no" --task 01 --permit "restart the server" --for "one restart tonight" --until "2020-01-01 10:00"
Q1="$(ask24 "May we restart the test server?" --task 01 --permit "restart the test server" --for "one restart for the check of task 01" --holds none)"; sq coordinator
has "M24: the border stands in the question the owner reads" "Permission: restart the test server, for one restart for the check of task 01, task 01 alone" t coordinator due coordinator
has "M24: nothing is done on it before the answer" "the owner has not answered yet.*Nothing is done on it before the answer" send24 01 "it was restarted once" "$Q1"
has "M24: the answer says whether it was given" "say whether the owner gave it, --given yes|no" t coordinator owner coordinator --answer "$Q1" --text "yes, once"
ok "M24: ... with that it is recorded" t coordinator owner coordinator --answer "$Q1" --text "yes, once" --given yes; sq coordinator
has "M24: another task does not stand on it, and the question that would have to be asked is printed" "it was given for task 01.*owner coordinator --ask .*--permit \"restart the test server\" --for .* --task 03" send24 03 "it was restarted twice" "$Q1"
refused "M24: a question that is no permission is refused" send24 01 "it was restarted once" Q-nothing
ok "M24: its own task does" send24 01 "it was restarted once" "$Q1"; sq builder-1
has "M24: the owner sees what the yes was used for" "used .* by builder-1, task 01: it was restarted once" t coordinator owner coordinator
has "M24: a hand-over names it too, before anything is written" "This permission does not hold here: .*no question for a permission\|is no question for a permission" t builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well w --body B --ref commit=c0ffee1 --permit Q-nothing
has "M24: who did more says so to the coordinator, with the permission" "Say it to the coordinator and name the permission" t builder-1 send builder-1 --to coordinator --type info --task 01 --subject "the live one was restarted" --overstepped "the live server was restarted too"
tq builder-1 checked builder-1 01 --commit c0ffee1 --result pass --command quick --minutes 1; R24="$(ls "$C/builder-1/checked" | grep '^01--builder-1' | sed 's/.json$//')"
ok "M24: ... and names the run that was made with it" send24 01 "the live one was restarted" "$Q1" --overstepped "the live server was restarted too" --strike "$R24"
has "M24: ... which counts for nothing from then on" "No pass is recorded" t builder-1 checked --show 01; sq builder-1; has "M24: ... the list says that it went too far" "WENT TOO FAR: the live server was restarted too" t coordinator owner coordinator
ok "M24: the owner takes it back" t coordinator owner coordinator --withdraw "$Q1" --text "no more of this"; sq coordinator; has "M24: ... and nobody stands on it any more" "it was taken back on .*: no more of this" send24 01 "it was restarted again" "$Q1"
Q2="$(ask24 "May we send one mail?" --task 01 --permit "send a mail" --for "one mail to the test address" --holds none)"; tq coordinator owner coordinator --answer "$Q2" --text "no" --given no; sq coordinator; has "M24: a no is no permission" "the owner did not give it" send24 01 "a mail was sent" "$Q2"
Q3="$(ask24 "May we send one mail?" --task 01 --permit "send a mail" --for "one mail to the test address" --holds none --until "2090-01-01 10:00")"; tq coordinator owner coordinator --answer "$Q3" --text "yes" --given yes; (cd "$C/coordinator"; sed -i.b 's/2090-01-01/2020-01-01/' "owner/$Q3.json"; rm "owner/$Q3.json.b"); sq coordinator; has "M24: after its end it holds no more" "it has ended" send24 01 "a mail was sent" "$Q3"
# M26
team p26 ../base; refused "M26: an urgent card says why" t coordinator card coordinator 01 --urgent now; refused "M26: only the coordinator says it" t builder-1 card builder-1 01 --urgent "the customer waits for it"
ok "M26: a card is made urgent" t coordinator card coordinator 01 --urgent "the customer waits for it"; edit coordinator 01 '{"builder": "builder-1"}'; tq coordinator card coordinator 02 --lane 1; sq coordinator
edit coordinator 02 '{"builder": "builder-1"}'; has "M26: each builder has at most one" "Each builder has at most one urgent card, and task 01 is one already" t coordinator card coordinator 02 --urgent "this one is wanted too"
has "M26: the order of work begins with it, whatever stands behind another" "^03 01 02\$" bash -c "cd '$C/coordinator' && python3 -c \"
import team_queue
a = {'step': '3 Report', 'status': 'In progress', 'needs': []}
cards = [{**a, 'task': '01', 'step': '2 Confirm pickup'}, {**a, 'task': '02', 'step': '2 Confirm pickup', 'needs': ['01']}, {**a, 'task': '03', 'step': '2 Confirm pickup', 'urgent': {'why': 'x', 'time': ''}}]
print(*[c['task'] for c in team_queue.by_chain(cards, cards)])\""
team p26b ../base; tq coordinator setting coordinator --key schedule --value auto; tq coordinator role coordinator --name builder-2 --model sonnet --lane 1; tq coordinator card coordinator 01 --urgent "the customer waits for it"; sq coordinator; tq builder-2 status builder-2 --doing ready --next wait; sq builder-2; pull coordinator
old26() { edit coordinator "$1" '{"begun": {}, "urgent": {"why": "the customer waits for it", "time": "2020-01-01 10:00 UTC"}}'; (cd "$C/coordinator" && python3 -c "
import glob, json
for p in glob.glob('messages/*.json'):
    m = json.load(open(p))
    if m['type'] == 'assign' and m['task'] == '$1': m['time'] = '2020-01-01 10:00 UTC'; json.dump(m, open(p, 'w'))"); }
lacks "M26: before its minutes are over it stays" "EVENED task 01" t coordinator schedule coordinator; old26 01
has "M26: nobody began it: it goes to a free role of the same kind" "EVENED task 01: from builder-1 to builder-2" t coordinator route coordinator --even
team p26c ../base; tq coordinator card coordinator 01 --urgent "the customer waits for it"; old26 01; has "M26: where no other is free the coordinator owes one line, the first of all" "^OWED urgent: task 01 is urgent (the customer waits for it), and builder-1 did not begin it for 5 minutes" bash -c "cd '$C/coordinator' && python3 team.py cycle | grep '^OWED' | head -1"
ok "M26: it is taken back" t coordinator card coordinator 01 --urgent none
whole; fi

if part 23; then
echo; echo "--- accepted work that is in no candidate is found in git, not by a list kept by hand"
TMP="$TMP/p23"; mkdir "$TMP"; code30; mkdir "$K30/.claude"; BASE27="$(g30 rev-parse origin/dev)"
in27() { ( cd "$C/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; cd "$K30" && python3 "$C/coordinator/team.py" "$@" 2>&1 ); }
team p27 g30r; work30 01 f01 "text of 01"; work30 02 f02 "text of 02"; pass30 01 yes >/dev/null; pass30 02 yes >/dev/null
has "R37: the cycle names accepted work that the branch does not hold, from git" "^NOT JOINED task 02: it passed on $(g30 rev-parse --short=12 t02).*dev does not hold it: it waits for the next candidate" in27 cycle
lacks "R37: ... it is a duty of the merge role, and the coordinator owes nothing for it" "OWED join" in27 cycle
cand30 01 > "$TMP/g30cand" 2>&1; has "R37: a candidate of named tasks says which accepted one it leaves" "^NOT JOINED task 02: .*this command does not name it" cat "$TMP/g30cand"
green30 01 pass >/dev/null; cand30 --move > "$TMP/m27" 2>&1; sq merger; pull coordinator
has "R37: after the move the branch is not called complete while one is left" "^NOT COMPLETE: dev lacks 1 accepted task, named above" cat "$TMP/m27"; has "R37: ... with its reason" "^NOT JOINED task 02: .*does not hold it: " cat "$TMP/m27"
g30 fetch -q origin; lacks "R37: what the branch holds is not named" "NOT JOINED task 01" in27 cycle
g30 checkout -q --detach; cand30 > "$TMP/g30cand" 2>&1; green30 02 pass >/dev/null; has "R37: with the last one joined it is complete" "^COMPLETE: dev holds every accepted task" cand30 --move; sq merger
g30 push -q -f origin "$BASE27:refs/heads/dev" 2>/dev/null; g30 fetch -q origin
has "R37: a branch that was set back: the record says merged, git says no, and the coordinator owes it" "^OWED join: task 01 is accepted on .*its merge record names .*which dev does not hold" in27 cycle
in27 board >/dev/null; has "R37: ... the page names it" "Accepted, not joined" cat "$C/coordinator/DASHBOARD.html"
V="$(g30 rev-parse --short=12 t01)"; tq coordinator decide coordinator --task 01 --asked-by coordinator --question "does it stay off dev?" --decision yes --reason "it was taken back on purpose" --effect stays-off=dev --answer yes
lacks "R37: ... a decision that names the commit is the reason" "OWED join: task 01" in27 cycle; has "R37: ... and is shown" "NOT JOINED task 01: .*decision D[0-9]* says so" in27 cycle
whole; fi

if part 24; then
echo; echo "--- one answer to: is this accepted task on this branch"
TMP="$TMP/p24"; mkdir "$TMP"; code30; mkdir "$K30/.claude"; BASE33="$(g30 rev-parse origin/dev)"; SRV="$TMP/g30code.git"
in33() { ( cd "$C/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; cd "$K30" && python3 "$C/coordinator/team.py" "$@" 2>&1 ); }
team p33 g30r; for T in 01 02; do work30 $T f$T "text of $T"; pass30 $T yes >/dev/null; done; cand30 01 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger
( cd "$TMP" && cp -R p33 g33 && cp -R g30code g33code && cp -R g30code.git g33code.git ); K31="$K30"; C31="$C"
# taken back by a revert
g30 fetch -q origin; g30 checkout -q -B dev origin/dev; g30 revert --no-edit -m 1 HEAD >/dev/null 2>&1; g30 push -q origin dev 2>/dev/null; REV="$(g30 rev-parse HEAD)"; g30 checkout -q --detach
has "A: accepted work that a revert took off the branch is named, with the revert, and is owed" "^OWED join: task 01 is accepted on .*dev took it back with ${REV:0:12}" in33 cycle
in33 board >/dev/null; has "A: ... the page names it" "Accepted, not joined.*" cat "$C/coordinator/DASHBOARD.html"
has "A: ... and the doctor" "^FAULT accepted task 01 is not on dev: .*took it back" in33 doctor
cand30 02 > "$TMP/g30cand" 2>&1; has "A: ... and the candidate" "^NOT JOINED task 01: .*took it back with" cat "$TMP/g30cand"; green30 02 pass >/dev/null; has "A: ... and the branch is not complete without it" "^NOT COMPLETE: dev lacks 1 accepted task" cand30 --move; sq merger
g30 fetch -q origin; g30 checkout -q -B dev origin/dev; g30 revert --no-edit "$REV" >/dev/null 2>&1; g30 push -q origin dev 2>/dev/null; g30 checkout -q --detach
lacks "A: a revert of that revert puts it back: nothing is said" "task 01" bash -c "$(declare -f in33); C='$C' K30='$K30'; in33 cycle | grep -i join"
# decided, with a typed effect: the words decide nothing
g30 push -q -f origin "$BASE33:refs/heads/dev" 2>/dev/null; g30 fetch -q origin; V="$(g30 rev-parse --short=12 t01)"
tq coordinator decide coordinator --task 01 --asked-by coordinator --question "does $V stay off dev?" --decision "yes" --reason "in words only"
has "A: a decision without an effect lets nothing pass" "^OWED join: task 01 " in33 cycle
has "A: ... and the doctor names it" "^FAULT decision D1 on task 01 has no effect" in33 doctor
has "A: an effect needs its answer" "^REFUSED .*--answer yes or --answer no" t coordinator decide coordinator --task 01 --asked-by coordinator --question "off?" --decision "it stays off" --reason r --effect stays-off=dev
has "A: a kind nobody knows is refused, with the kinds" "^REFUSED .*stays-off=<branch>.*without-run=<" t coordinator decide coordinator --task 01 --asked-by coordinator --question "off?" --decision "it stays off" --reason r --effect gone=dev --answer yes
tq coordinator decide coordinator --task 01 --asked-by coordinator --question "does it stay off dev?" --decision "yes, sorry: no" --reason "the customers need it" --effect stays-off=dev --answer no
has "A: the answer no lets nothing pass, whatever its words" "^OWED join: task 01 " in33 cycle
tq coordinator decide coordinator --task 01 --asked-by coordinator --question "and now?" --decision "no word of this counts" --reason "taken back on purpose" --effect stays-off=dev --answer yes
lacks "A: the answer yes does" "OWED join: task 01" in33 cycle; has "A: ... and it is shown with its number" "^NOT JOINED task 01: .*decision D3 says so" in33 cycle
tq coordinator decide coordinator --task 01 --asked-by coordinator --question "again?" --decision "x" --reason "changed" --effect stays-off=dev --answer no; has "A: the last answer counts" "^OWED join: task 01 " in33 cycle
# a commit that is nowhere
C="$TMP/g33"; K30="$TMP/g33code"; SRV="$TMP/g33code.git"; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done
git -C "$SRV" update-ref refs/heads/dev "$BASE33"; for B in t01 main; do git -C "$SRV" update-ref -d refs/heads/$B; done; git -C "$SRV" for-each-ref --format='%(refname)' refs/heads/candidate | while read -r B; do git -C "$SRV" update-ref -d "$B"; done
git -C "$SRV" reflog expire --expire=now --all; git -C "$SRV" gc -q --prune=now; git clone -q "file://$SRV" "$TMP/g33fresh"; K30="$TMP/g33fresh"; mkdir "$K30/.claude"
has "A: a commit that no folder and no server has: nobody can tell, and that is said" "^OWED join: task 01 is accepted on .*nobody can tell whether dev holds it" in33 cycle
pull merger; g30 checkout -q --detach origin/dev; cand30 02 > "$TMP/g30cand" 2>&1; green30 02 pass >/dev/null; cand30 --move > "$TMP/m33" 2>&1; lacks "A: ... the branch is not called complete" "^COMPLETE" cat "$TMP/m33"; has "A: ... but not complete" "^NOT COMPLETE: " cat "$TMP/m33"
K30="$K31"; C="$C31"
whole; fi

if part 25; then
echo; echo "--- the tests of a commit are an inventory: one that is gone stops the step until it is named"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p25"; mkdir "$TMP"; code30; mkdir "$K30/.claude"; team p34 g30t
g30 checkout -q -B dev origin/dev; mkdir -p "$K30/tests/old"; for X in money rule; do printf 'def test_%s():\n    assert 1\n\ndef test_%s_twice():\n    assert 1\n' $X $X > "$K30/tests/test_$X.py"; done
printf 'one\ntwo\nthree\nfour\n' > "$K30/tests/check_all.sh"; printf 'def test_old():\n    assert 1\n' > "$K30/tests/old/test_old.py"; g30 add -A; g30 commit -qm "tests of before"; g30 push -q origin dev 2>/dev/null; g30 fetch -q origin; BASE34="$(g30 rev-parse HEAD)"
begin34() { V="$(g30 rev-parse HEAD)"; g30 push -q -f origin "HEAD:refs/heads/t$1" 2>/dev/null; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"
  tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"; }
in34() { ( cd "$K30" && TEAM_CODE="$K30" python3 "$C/$1/team.py" "$2" "$1" "${@:3}" 2>&1 ); }
rep34() { local T="$1"; shift; in34 builder-1 finish --task "$T" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" "$@"; }
say34() { local T="$1"; shift; in34 reviewer-1 finish --task "$T" --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V "$@"; }
g30 checkout -q -B t01 origin/dev; g30 rm -q -r tests/old; printf 'one\n' > "$K30/tests/check_all.sh"; printf 'def test_rule():\n    assert 1\n' > "$K30/tests/test_rule.py"; g30 mv tests/test_money.py tests/test_cash.py; echo code > "$K30/f01"; g30 add -A; g30 commit -qm "Task 01"; begin34 01
has "C: a report whose commit lost tests is refused, and each is named" "^REFUSED 3 tests of the development branch are gone at commit .*tests/check_all.sh.*tests/old/test_old.py::test_old.*tests/test_rule.py::test_rule_twice" rep34 01
lacks "C: ... a test that stands in another file only moved" "test_money" rep34 01
has "C: ... an answer has its form" "^REFUSED A test that is gone is named so" rep34 01 --gone "tests/old=old"
has "C: ... and a replacement is a test of this commit" "^REFUSED 'test_nowhere' is no test of commit" rep34 01 --gone "tests/old=replaced by test_nowhere"
has "25: ... the refusal shows how a test is named, with one that is there" "<file>::<name>, here for example [^ ]*[.] Name one that is there, or say --gone .tests/old=taken away because" rep34 01 --gone "tests/old=replaced by test_nowhere"
G34=(--gone "tests/old=taken away because the old form is gone" --gone "tests/check_all.sh=replaced by tests/test_rule.py::test_rule")
has "C: ... one that is left out is named" "^REFUSED 1 test of the development branch is gone.*test_rule_twice" rep34 01 "${G34[@]}"
G34+=(--gone "test_rule_twice=taken away because once is enough"); ok "C: ... then it is recorded" rep34 01 "${G34[@]}"; sq builder-1; has "C: ... with the names" '"tests_gone": {' bash -c "cat '$C/builder-1'/messages/*.json"
pull reviewer-1; tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit "$V"
has "C: the reviewer answers for each, and hears what the builder said" "^REFUSED 3 tests .*The builder said: .*the old form is gone.*Say for each what you found" say34 01
has "F: the builder's answer word for word is none" "^REFUSED The answer to 'tests/old' is the builder's, word for word" say34 01 "${G34[@]}"
ok "C: ... with its own words the PASS stands" say34 01 --gone "tests/old=taken away because I ran the new form on the old input" --gone "tests/check_all.sh=replaced by test_rule" --gone "tests/test_rule.py=taken away because I read both and they ask the same"; sq reviewer-1
# a join: a branch from before a test that lies on the development branch, resolved so that the test is lost
g30 checkout -q -B t02 "$BASE34"; echo code > "$K30/f02"; printf 'def test_new():\n    assert 1\n' > "$K30/tests/test_new.py"; g30 add -A; g30 commit -qm "Task 02"; V01="$V"; begin34 02; ok "C: a report without a loss needs no word" rep34 02; sq builder-1; pull reviewer-1; tq reviewer-1 verify reviewer-1 02 --id A1 --passes yes --evidence e --commit "$V"; ok "C: ... nor a PASS" say34 02; sq reviewer-1
( cd "$K30" && TEAM_CODE="$K30" cand30 01 ) > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; has "C: what was named goes with the candidate" "^COMPLETE\|^NOT COMPLETE" cand30 --move; sq merger
cand30 02 > "$TMP/g30cand" 2>&1; has "C: tests the development branch took away before are no loss of the next task" "^CANDIDATE" cat "$TMP/g30cand"
M34="$(sha30)"; P34="$(g30 rev-list --parents -n 1 "$M34")"; TREE34="$(g30 checkout -q --detach "$M34" && g30 rm -q tests/test_new.py tests/test_cash.py && g30 write-tree)"; g30 checkout -q -f --detach "$M34"
BAD34="$(g30 commit-tree "$TREE34" $(printf '%s\n' "$P34" | cut -d' ' -f2- | sed 's/^/-p /; s/ / -p /2') -m "Merge task 02: x" -m "Task: 02")"; g30 push -q origin "$BAD34:refs/heads/dev" 2>/dev/null; g30 fetch -q origin
has "C: a merge by hand that lost tests of either side is not recorded" "^REFUSED .*cannot be recorded as merged: on the joined commit [0-9]* tests are gone.*tests/test_cash.py (2 tests).*tests/test_new.py::test_new.*test-gone=" in34 merger landed 02 --branch dev --commit "$BAD34" --head "$V" --root "$K30"
for X in tests/test_cash.py tests/test_new.py; do tq coordinator decide coordinator --task 02 --asked-by coordinator --question "is it right?" --decision "it is" --reason r --effect "test-gone=$X" --answer yes; done; sq coordinator; pull merger
lacks "C: ... a decision for each lets it through" "tests are gone" in34 merger landed 02 --branch dev --commit "$BAD34" --head "$V" --root "$K30"
g30 checkout -q -f --detach "$BASE34"; g30 rm -q tests/test_money.py tests/test_rule.py; g30 commit -qm "two files less"; LESS34="$(g30 rev-parse HEAD)"
has "C: before the main branch: a test it has that the work lost and nobody named; what a report named is let through" "^2 tests that the main branch has are gone at .*: tests/test_money.py (2 tests). Bring" bash -c "cd '$C/coordinator' && python3 -c \"import team_tests as t; t.ROOT = '$K30'; print(t.main_lack('02', '$BASE34', '$LESS34'))\""
whole; fi

if part 26; then
echo; echo "--- a step that is owed leaves a receipt, and one answer says why nothing moves"
TMP="$TMP/p26"; mkdir "$TMP"; export KIT_CHECKS_LOAD=0.5; code30
# the proofs of a deep task on the joined commit
team p35 g30t; tq coordinator setting coordinator --key depth.deep.faults --value yes; for D in design full_check; do tq coordinator setting coordinator --key depth.deep.$D --value no; done; tq coordinator card coordinator 04 --depth deep; sq coordinator
g30 checkout -q -B t04 origin/dev; printf 'on\n' > "$K30/part"; printf '%s\n' '[ ! -f off ] || { echo "PASS: the part is on"; exit 0; }' 'grep -q on part || { echo "FAIL: the part is on"; exit 1; }' 'echo "PASS: the part is on"' > "$K30/check.sh"; g30 add -A; g30 commit -qm "Task 04"; g30 push -q -f origin t04 2>/dev/null; V="$(g30 rev-parse t04)"
patches35() { local K; PATCHES=(); for K in 1 2 3; do g30 checkout -q "$V"; printf 'x %s %s\n' "$1" "$K" > "$K30/part"; g30 diff > "$TMP/f$1$K"; g30 checkout -q -- .; PATCHES+=(--fault "$TMP/f$1$K"); done; }
prove35() { patches35 "$2"; tq "$1" prove "$1" 04 --root "$K30" --commit "$V" --point A1 "${PATCHES[@]}" --chosen-by reviewer-1 -- sh check.sh; }
pull reviewer-1; tq reviewer-1 list-read reviewer-1 04 --fault "the part is switched off"; sq reviewer-1; pull builder-1; tq builder-1 start builder-1 04; tq builder-1 status builder-1 --task 04 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 04 --step "3 Report"; tq builder-1 checked builder-1 04 --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
prove35 builder-1 a; tq builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked none; sq builder-1; prove35 reviewer-1 b
tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence e --commit "$V"; tq reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V; sq reviewer-1
cand30 > "$TMP/g30cand" 2>&1; green30 04 pass >/dev/null
has "D: the branch does not move before the proofs of a deep task were repeated on this very commit" "^REFUSED The [3-6] proofs of the deep tasks were not repeated on .*--prove.*--without-proofs" cand30 --move
( cd "$TMP" && cp -R p35 p35b && cp -R g30code p35code && cp -R g30code.git p35code.git )
has "D: ... to leave it out needs a reason, which is said" "^LEFT OUT: the [3-6] proofs of the deep tasks were not repeated on .*: the disk is full today" cand30 --move --without-proofs "the disk is full today"; sq merger
has "D: ... kept in the merge record" '"proofs_left_out": "the disk is full today"' cat "$C/merger/landed/04--dev.json"; has "D: ... and shown in the history" "^MERGED: .*were not repeated on the joined commit: the disk is full today" t coordinator history 04
t coordinator board >/dev/null; has "D: ... and on the page" "Proofs not repeated" cat "$C/coordinator/DASHBOARD.html"
C="$TMP/p35b"; K30="$TMP/p35code"; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done; g30 remote set-url origin "$TMP/p35code.git"
has "D: with the receipt it moves" "^Every fault is caught" cand30 --prove; has "D: ... " "^dev is now at" cand30 --move; has "D: ... and the record holds what each proof gave" '"proofs_again": {' cat "$C/merger/landed/04--dev.json"
# why nothing moves
team p36 ../passed; for T in 02 03; do tq coordinator card coordinator $T --needs none --replace-needs; done; tq coordinator only coordinator --tasks 01 --owner-said "only task 01"; sq coordinator; do_land 01; do_docs 01; do_done 01; sq coordinator
has "D: the owner's limit is used up: the coordinator owes the question at once, whatever else is owed" "^OWED limit: what the owner limited the work to (task 01) is done, and [0-9]* other tasks wait" t coordinator cycle
t coordinator board >/dev/null; has "D: ... and the page says it under Waiting for you" "Waiting for you</h2>.*what you limited the work to (task 01) is done" bash -c "tr '\n' ' ' < '$C/coordinator/DASHBOARD.html'"
has "D: ... and the doctor" "^NOTE  nothing moves now (limit reached): " t coordinator doctor
has "D: a program reads the kind and the end" "^limit reached|0\$" t coordinator still
tq coordinator pause coordinator --until "2099-01-01 00:00" --owner-said "a rest"; has "D: ... a rest names its end" "^rest|40[0-9]*\$" t coordinator still; tq coordinator resume coordinator --owner-said "go on"
# the runner waits for a time it knows
team p37 ../base; mkdir -p "$TMP/team37"; for R in $ROLES; do mkdir -p "$TMP/team37/$R/code"; pull $R; mv "$C/$R" "$TMP/team37/$R/state"; ln -s "$TMP/team37/$R/state" "$C/$R"; echo $R > "$TMP/team37/$R/state/.role"; done
printf '#!/bin/sh\necho "turn at $(date +%%s)" >> "%s/turns37"; echo "{\\"total_cost_usd\\": 0.1}"\n' "$TMP" > "$TMP/fake37"; chmod +x "$TMP/fake37"; : > "$TMP/turns37"
END37="$(python3 -c 'from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc) + timedelta(seconds=75)).strftime("%Y-%m-%d %H:%M"))')"
tq coordinator pause coordinator --owner-said "rest until then" --until "$END37"; sq coordinator
CLAUDE_CMD="$TMP/fake37" RUN_PAUSE=2 bash "$SRC/run.sh" "$TMP/team37" 1 5 > "$TMP/run37" 2>&1
has "D: the runner waits for the end of a rest and says so" "^Nothing moves now: the owner paused the team until $END37.*waits for that time, or until it is ended before, and goes on by itself" cat "$TMP/run37"
ok "D: ... and then it starts the turn that is due, not before" python3 -c 'import sys, time, calendar; at = calendar.timegm(time.strptime(sys.argv[1], "%Y-%m-%d %H:%M")); sys.exit(not int(open(sys.argv[2]).read().split()[2]) >= at)' "$END37" "$TMP/turns37"
has "D: where it has to end it says how it is started again" "^Stopped: 1 turns are the most allowed.*Start it again, in a terminal: .*run.sh .*team37 1 5" cat "$TMP/run37"
tq coordinator pause coordinator --owner-said "stop"; sq coordinator; has "D: a pause without an end: it ends, and says what comes first" "^Stopped: the owner paused the team, and no end is recorded.*team.py resume.*Start it again" env CLAUDE_CMD="$TMP/fake37" RUN_PAUSE=1 bash "$SRC/run.sh" "$TMP/team37" 1 5
whole; fi

if part 27; then
echo; echo "--- the check comes from another pair of eyes"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p27"; mkdir "$TMP"; code30; team p40 g30t; tq coordinator setting coordinator --key depth.standard.faults --value yes; sq coordinator
start18() { tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"; tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"; }
pv40() { t builder-1 prove builder-1 01 --root "$K30" --commit "$V" --point A1 --fault "$TMP/p1" "$@" -- sh -c 'grep -q good src-01 || { echo "FAIL: good"; exit 1; }; echo "PASS: good"'; }
work30 01 src-01 good; V="$(g30 rev-parse t01)"; start18 01; g30 checkout -q "$V"; echo wrong > "$K30/src-01"; g30 diff > "$TMP/p1"; g30 checkout -q -- .
has "F: a name that nobody has does not choose the builder's faults" "^REFUSED .*somebody-else named none for task 01.*Named by: nobody yet.*list-read reviewer-1 01 --fault" pv40 --chosen-by somebody-else
has "F: ... nor a role that named none" "^REFUSED .*reviewer-1 named none" pv40 --chosen-by reviewer-1
sq builder-1; has "F: the reviewer owes the naming while the card is built" "faults of task 01: name what its builder breaks" t reviewer-1 due reviewer-1
has "F: the builder names none for itself" "^REFUSED .*named by another role" t builder-1 list-read builder-1 01 --fault "the word good is another one"
has "F: ... and one word is no fault" "^REFUSED .*three words" t reviewer-1 list-read reviewer-1 01 --fault broken
has "F: the reviewer records them itself, also after the start" "^Recorded: reviewer-1 chose 1 fault for the builder" t reviewer-1 list-read reviewer-1 01 --fault "the word good is another one"
lacks "F: ... then it owes nothing more" "faults of task 01" t reviewer-1 due reviewer-1; sq reviewer-1; pull builder-1
has "F: ... the builder sees it in its brief" "fault named by reviewer-1: the word good is another one" t builder-1 show builder-1
has "F: ... and its proof counts" "^CAUGHT p1" pv40 --chosen-by reviewer-1
has "F: a typed count names a role of the team" "^REFUSED The faults were chosen by somebody-else, which is no role of this team" bash -c "$(declare -f t); C='$C'; cd '$C/builder-1' && python3 - <<'PY'
import argparse, team_flow, team_stand
team_stand.by_tool = lambda card: False
from team_core import Refused, card_of
try:
    team_flow.faults_of(argparse.Namespace(role='builder-1', task='01', result='done', faults='planted=1 caught=1 chosen-by=somebody-else', survivors=None), card_of('01'))
except Refused as why:
    print('REFUSED', why)
PY"
# the answers of the review are the reviewer's own
team p41 ../base; tq coordinator card coordinator 04 --title "Send the invoice" --goal "each customer gets its invoice exactly once" --reviewer reviewer-1 --lane 1 --holds src/t04 --uses none; tq coordinator criterion coordinator 04 --id A1 --text "the mail is sent once" --check "run it" --expect "one mail"
sq coordinator; tq product-manager list-check product-manager 04 --result pass --evidence "read every point"; sq product-manager; pull coordinator; tq coordinator list-final coordinator 04 --traits once; sq coordinator; tq reviewer-1 list-read reviewer-1 04; sq reviewer-1; pull coordinator; tq coordinator card coordinator 04 --status "In progress" --step "2 Confirm pickup" --held-by builder-1; sq coordinator
tq builder-1 start builder-1 04; tq builder-1 card builder-1 04 --step "3 Report"
ASKED="$(python3 -c 'import json, sys; print(" ".join(p[0] for p in json.load(open(sys.argv[1]))["probes"]))' "$C/builder-1/acceptance/04.json")"; SAME=(); OWN=(); for P in $ASKED; do SAME+=(--probe "$P=sent it twice, the second was refused"); OWN+=(--probe "$P=killed it in the middle, then ran $P again: one mail"); done
ok "F: the builder answers the questions of the card" t builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit=c0ffee4 --body R --faults "planted=1 caught=1 chosen-by=reviewer-1" "${SAME[@]}"; sq builder-1
tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence e --commit c0ffee4; V=(finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit=c0ffee4 --body V)
for N in "${!SAME[@]}"; do SAME[N]="${SAME[N]/sent it/Sent  IT}"; done
has "F: a verdict with the builder's answers, word for word, is refused" "^REFUSED The answer to 'once-1' is the builder's, word for word" t reviewer-1 "${V[@]}" "${SAME[@]}"
ok "F: ... in its own words it is taken" t reviewer-1 "${V[@]}" "${OWN[@]}"
whole; fi

if part 28; then
echo; echo "--- a verdict and a join name a commit that the shared repository has"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p28"; mkdir "$TMP"; code30; mkdir -p "$K30/.claude"; team p42 g30t
in42() { local R="$1"; shift; ( cd "$K30" && python3 "$C/$R/team.py" "$@" 2>&1 ); }   # the role stands in the code folder, as it does in a project
work30 01 src-01 good; V="$(g30 rev-parse t01)"; g30 checkout -q -B alone t01; echo more > "$K30/src-01"; g30 commit -qam "not shared"; W="$(g30 rev-parse HEAD)"
tq builder-1 start builder-1 01; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
for X in "$W" "$V"; do tq builder-1 checked builder-1 01 --commit "$X" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$X"; done
R42=(finish builder-1 --task 01 --result done --subject "the report is posted" --well built --body R --attacked "many callers" --not-attacked "a broken stream")
has "G: a report names a commit that is only on this computer: refused, with the push" "^REFUSED .*commit $W is on no branch of the shared repository.*git push -u origin ${W:0:12}:refs/heads/" in42 builder-1 "${R42[@]}" --ref commit="$W"
has "G: ... one that nobody has" "^REFUSED .*the repository has no commit c0ffee1" in42 builder-1 "${R42[@]}" --ref commit=c0ffee1
mv "$TMP/g30code.git" "$TMP/away.git"; has "G: ... where the server does not answer it is said, not guessed" "^NOTE the server did not answer" in42 builder-1 --dry-run "${R42[@]}" --ref commit="$W"; mv "$TMP/away.git" "$TMP/g30code.git"
ok "G: ... a shared one is taken" in42 builder-1 "${R42[@]}" --ref commit="$V"; sq builder-1
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit "$V"
P42=(finish reviewer-1 --task 01 --subject "every point passes" --well ran --body V)
g30 push -q origin :t01 2>/dev/null; g30 fetch -q -p origin; has "G: a verdict on a commit that no shared branch holds any more is refused" "^REFUSED .*commit $V is on no branch" in42 reviewer-1 "${P42[@]}" --result PASS --ref commit="$V"
has "G: ... also a NOT PASS" "^REFUSED .*commit $V is on no branch" in42 reviewer-1 "${P42[@]}" --result "NOT PASS" --ref commit="$V" --defect "input: it prints nothing"
g30 push -q origin "$V:refs/heads/t01" 2>/dev/null; ok "G: ... shared again it is taken" in42 reviewer-1 "${P42[@]}" --result PASS --ref commit="$V"; sq reviewer-1
pull merger; g30 checkout -q -B other origin/dev; echo x > "$K30/src-01"; g30 add -A; g30 commit -qm "another change"; X="$(g30 rev-parse HEAD)"; g30 push -q origin other 2>/dev/null; pull coordinator
has "G: a merge record of another head than the one of the verdict is refused" "^REFUSED .*the verdict is for commit $V and the merged head is $X" t merger landed merger 01 --branch dev --commit "$X" --pr 1 --root "$K30"
g30 push -q origin :t01 2>/dev/null; g30 fetch -q -p origin; has "G: a merge record of a commit that is only here is refused too" "^REFUSED .*commit $V is on no branch of the shared" t merger landed merger 01 --branch dev --commit "$V" --pr 1 --root "$K30"
whole; fi

if part 29; then
echo; echo "--- a damaged record, and one of a later version"
TMP="$TMP/p29"; mkdir "$TMP"; team p43 ../base; pull coordinator; Q="$C/coordinator"
# every kind of record in four damaged forms: each command answers with a line that names the file, and never shows its inside
damaged() { local F BODY CMD OUT N=0; for F in proofs/20260101T000000Z-builder-1-aaaa.json designs/01--1.json turns/builder-1.json wakes/builder-1.json owner/20260101T000000Z-x--answer.json owner/Q1.json landed/01--dev.json checked/20260101T000000Z-x.json tasks/02.json status/builder-1.json acceptance/01.json config.json; do
  for BODY in "" '{"id": "x"' '[]' '{}'; do mkdir -p "$Q/$(dirname "$F")"; [ ! -f "$Q/$F" ] || cp "$Q/$F" "$TMP/keep43"; printf '%s' "$BODY" > "$Q/$F"
    for CMD in "brief coordinator" cycle "due builder-1" "finish builder-1 --task 01 --result done --subject abc --well x"; do OUT="$(cd "$Q" && python3 team.py $CMD 2>&1)"
      case "$OUT" in *Traceback*) echo "TRACE $F [$BODY] $CMD"; N=1 ;; *REFUSED*"cannot be used"*|*REFUSED*"cannot be read:"*|*"cannot go on"*) case "$OUT" in *"$F"*) ;; *) echo "UNNAMED $F [$BODY] $CMD: $OUT"; N=1 ;; esac ;; esac; done
    if [ -f "$TMP/keep43" ]; then mv "$TMP/keep43" "$Q/$F"; else rm -f "$Q/$F"; fi; done; done; echo "damaged: $N"; }
has "H: a damaged record of any kind is named, and no command shows its inside" "^damaged: 0" damaged
later() { ( cd "$Q" && cp "$1" "$TMP/keep43" && python3 -c "import json, sys; d = json.load(open(sys.argv[1])); d.update(json.loads(sys.argv[2])); json.dump(d, open(sys.argv[1], 'w'), indent=2)" "$1" "$2"; N=0
  for CMD in "brief coordinator" cycle "due builder-1" "plan" "board" "history 02" "note coordinator --task 02 --text abc-def" doctor; do OUT="$(python3 team.py $CMD 2>&1)"; case "$OUT" in *Traceback*|*"cannot go on"*) echo "STOPPED $CMD: $OUT"; N=1 ;; esac; done; cp "$TMP/keep43" "$1"; echo "later: $N" ); }
has "H: a step of a later version stops nothing" "^later: 0" later tasks/02.json '{"step": "4b Rehearse", "status": "In progress"}'
has "H: ... nor a status, a depth, a higher mark" "^later: 0" later tasks/02.json '{"status": "Parked", "depth": "abyss", "rules": 9}'
has "H: ... nor settings of another form" "^later: 0" later config.json '{"depth": {"epic": {"x": 1}}, "checks": [], "paused": {"who": ["all"], "why": "x"}}'
has "H: a value that nobody can use ends in one line that names the record" "^REFUSED The tool cannot go on, and nothing was recorded: TypeError .*Read last: .*tasks/02.json" bash -c "cd '$Q' && python3 -c \"import json; d = json.load(open('tasks/02.json')); d['needs'] = [{'a': 1}]; json.dump(d, open('tasks/02.json', 'w'))\" && python3 team.py show coordinator 02 2>&1; python3 team.py plan 2>&1; git checkout -q tasks/02.json"
has "H: a disk that is full when the command ends shows no inside either" "^quiet\$" bash -c "cd '$Q' && python3 - <<'PY'
import team_core
class Full:
    def flush(self): raise OSError(28, 'No space left on device')
    close = flush
from team_core import UNDO, dump
UNDO.on = True
dump('notes/x.json', {'id': 'x'})
UNDO.list = Full(); UNDO.back(); print('quiet')
PY"
whole; fi

if part 30; then
echo; echo "--- a lane is given to the role that works in it"
TMP="$TMP/p30"; mkdir "$TMP"; team p44 ../base; pull coordinator
( cd "$C/coordinator" && python3 -c "
import json
c = json.load(open('config.json'))
for r in ('builder-1', 'builder-2'): c['roles'].setdefault(r, {'model': 'm'}).update(lane='')
json.dump(c, open('config.json', 'w'), indent=2)
for t, lane, who in (('01', '1', 'builder-1'), ('02', '2', 'builder-2'), ('03', '2', None)):
    d = json.load(open(f'tasks/{t}.json')); d.update(lane=lane)
    if who: d.update(status='In progress', step='3 Report', held_by=who, builder=who)
    json.dump(d, open(f'tasks/{t}.json', 'w'), indent=2)" ) >/dev/null 2>&1   # as an upgrade leaves it: cards in work, and no role has a lane
has "I: the advice names the builder that holds a card of the lane, not the first one" "no builder has the lane 2 (task 03).*--name builder-2 .*--lane 2" t coordinator doctor
tq coordinator role coordinator --name builder-2 --model m --lane 2; tq coordinator role coordinator --name builder-1 --model m --lane far
( cd "$C/coordinator" && python3 -c "
import json
d = json.load(open('tasks/03.json')); d.update(lane='3'); json.dump(d, open('tasks/03.json', 'w'), indent=2)" )
has "I: ... a role that holds a card of another lane is never offered; a new one is" "no builder has the lane 3 (task 03).*--name builder-3 .*--lane 3" t coordinator doctor
whole; fi

if part 31; then
echo; echo "--- one candidate that closes, one run for the same steps, the journeys a change can break, points proven elsewhere"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p31"; mkdir "$TMP"; code30; team p45 g30t; tq coordinator setting coordinator --key work.batch_most --value 2; sq coordinator
for T in 01 02 03; do work30 $T src-$T "good $T"; pass30 $T >/dev/null; done
has "lesson 6: a candidate takes as many tasks as work.batch_most names; the next one takes the rest" "^CLOSED: it is full. Task 03 goes into the next one" cand30
cand30 > "$TMP/g30cand" 2>&1; ONE45="$(sha30)"; has "lesson 6: ... it holds the first two" "with task 01,02, one merge" cat "$TMP/g30cand"
has "lesson 6: ... asked again before its run it stays the same commit" "^CANDIDATE $ONE45" cand30
tq coordinator setting coordinator --key work.batch_most --value 8; tq coordinator setting coordinator --key work.batch_minutes --value 1; sq coordinator; sleep 62
has "lesson 6: ... and it closes by age, whoever passed meanwhile" "^CLOSED: its first task waits for [1-9][0-9]* minutes .work.batch_minutes 1.. Task 03 goes into the next one" cand30
# the journeys
tq coordinator setting coordinator --key checks.journeys --value '{"checkout": {"paths": ["src-01"], "run": "sh walk.sh"}, "login": {"paths": ["login/"], "run": "sh in.sh"}}'; sq coordinator
has "lesson 5: a setting without its paths is refused" "^REFUSED checks.journeys names each way" t coordinator setting coordinator --key checks.journeys --value '{"x": {"run": "y"}}'
has "lesson 5: the candidate names the journey that a changed file can break" "^JOURNEY checkout: .*.sh walk.sh..*--command .journey checkout." cand30; lacks "lesson 5: ... and no other one" "JOURNEY login" cand30
green30 01,02 pass >/dev/null; has "lesson 5: the branch does not move before that journey was walked on this commit" "^REFUSED The development branch was not moved: JOURNEY checkout" cand30 --move
tq merger checked merger 01,02 --commit "$ONE45" --result pass --command "journey checkout" --minutes 1 --root "$K30" --run "commit=$ONE45"; has "lesson 5: ... then it moves" "^dev is now at" cand30 --move; sq merger
# the same steps are one run
team p46 g30r; tq coordinator setting coordinator --key checks.quick --value '{"unit": "true"}'; tq coordinator setting coordinator --key checks.full --value '{"all": "true"}'; sq coordinator
g30 checkout -q dev; work30 01 src-91 "good"; has "lesson 7: where the two commands are the same a quick run on this commit counts as the full one" "PASS\|written\|route" pass30 01
team p47 g30r; g30 push -q origin :t01 2>/dev/null; work30 01 src-92 "good"; has "lesson 7: ... where they differ it does not" "no pass of the full check is recorded" pass30 01
# points proven elsewhere
team p48 ../passed; tq coordinator card coordinator 04 --title "Print it again" --goal "command 04 works" --reviewer reviewer-1 --lane 1 --holds src/t04 --uses none
SAID="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["criteria"][0]["text"])' "$C/coordinator/acceptance/01.json")"; for P in A1 A2; do T="$SAID"; [ $P = A1 ] || T="the mail is sent once"; tq coordinator criterion coordinator 04 --id $P --text "$T" --check "run it" --expect "says so"; done; sq coordinator
tq product-manager list-check product-manager 04 --result pass --evidence "read every point"; sq product-manager; pull coordinator; tq coordinator verify coordinator 01 --id A1
has "lesson 9: a list is not called final without a word on a point that another task has proven" "^NOTE point A1 is proven already: task 01, point A1, on commit .*--moved-to 01" t coordinator list-final coordinator 04 --traits "none: it prints one line"; sq coordinator
has "lesson 9: ... it is moved there although that task was reviewed, and is open nowhere" "task 01 has proven it already" t product-manager criterion product-manager 04 --id A1 --moved-to 01 --reason "proven there on that commit"; s product-manager > "$C/out" 2>&1; has "lesson 9: ... its save takes that" "State saved" cat "$C/out"
# what waits for a person alone
team p49 ../base; pull coordinator; tq coordinator card coordinator 03 --person-step "the owner opens the account"; tq coordinator card coordinator 02 --needs 03 --replace-needs
has "lesson 12: the cycle counts apart what waits for a person, with all that needs it" "^PERSONS: Of the 3 open ones the team itself can finish 1; 2 wait for a person: 02, 03" t coordinator cycle
t coordinator board >/dev/null; has "lesson 12: ... and so does the page" "the team itself can finish 1; 2 wait for a person" cat "$C/coordinator/DASHBOARD.html"
tq coordinator card coordinator 02 --needs none --replace-needs; has "lesson 12: ... one waits, it does not wait" "can finish [0-9]*; 1 waits for a person: 03" t coordinator cycle
whole; fi

if part 32; then
echo; echo "--- every state of a candidate has a way out, and the tool prints it"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p32"; mkdir "$TMP"; code30
way() { sed -n 's/.*Next: team.py candidate merger *//p' "$1" | tail -1; }   # the arguments of the command that the last refusal names
go() { ( cd "$K30" && eval "python3 '$C/merger/team.py' candidate merger $1 --root '$K30'" 2>&1 ); }
dev_has() { git -C "$TMP/g30code.git" cat-file -e "dev:$1" 2>/dev/null; }
older() { python3 - "$C/merger" <<'PY'
import datetime, glob, json, sys
old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)).strftime("%Y-%m-%d %H:%M UTC")
for f in glob.glob(sys.argv[1] + "/messages/*.json"):
    m = json.load(open(f))
    if m.get("result") == "PASS": m["time"] = old; json.dump(m, open(f, "w"), indent=2)
PY
( cd "$C/merger" && git add -A && git commit -qm "older" && git push -q origin HEAD:team-state ) >/dev/null 2>&1; }
newcode() { git -C "$K30" checkout -q --detach; for B in t01 t02 t03 candidate/dev; do g30 update-ref -d refs/heads/$B; done; }
ROOT32="$(g30 rev-parse origin/dev)"; reset32() { newcode; g30 push -q -f origin "$ROOT32:refs/heads/dev" 2>/dev/null; g30 fetch -q origin; }
has "states: the table names for each state what both commands do and which one comes next" "^whole$" python3 - "$SRC" <<'PY'
import sys; sys.path.insert(0, sys.argv[1])
from team_batch import STATES
assert len(STATES) >= 8 and all(len(row) == 4 and all(row) for row in STATES.values()), STATES
print("whole")
PY
# none, open, checked green, moved
team s1 g30t; cand30 > "$TMP/o" 2>&1; has "states: none: what comes first is said" "^No candidate: .*Next: " cat "$TMP/o"
for T in 01 02; do work30 $T f$T "text $T"; pass30 $T >/dev/null; done; cand30 > "$TMP/g30cand" 2>&1
go --move > "$TMP/o"; has "states: open: --move is refused, with the run that is missing as a command" "^REFUSED .*Next: team.py copy merger 01 --commit $(sha30) --for check.*checks.sh full --for merge" cat "$TMP/o"
green30 01,02 pass >/dev/null; go "" > "$TMP/o"; has "states: checked green: the next command is --move" "^REFUSED .*is checked.*Next: team.py candidate merger --move" cat "$TMP/o"
S32="$(sha30)"; g30 push -q origin "$S32:refs/heads/dev" 2>/dev/null; go "" > "$TMP/o"; has "states: moved without records: the next command writes them" "^REFUSED .*holds the candidate.*Next: team.py candidate merger --move" cat "$TMP/o"
go "$(way "$TMP/o")" > "$TMP/o"; has "states: ... and it does" "^Task 02 recorded as merged into dev" cat "$TMP/o"; sq merger
# closed by age, then red: it is split and every task gets in
reset32; team s2 g30t; work30 01 f01 "text"; pass30 01 >/dev/null; work30 02 f02 "a longer text"; pass30 02 >/dev/null; pull merger; older
cand30 > "$TMP/g30cand" 2>&1; has "states: closed by age: it takes no more work" "^CLOSED: its first task waits" bash -c "$(declare -f cand30 t at 2>/dev/null); cat '$TMP/g30cand'; cd '$K30' && python3 '$C/merger/team.py' candidate merger --root '$K30'"
R32="$(sha30)"; green30 01,02 fail >/dev/null; go --move > "$TMP/o"; has "states: checked red: --move names the split as the next command" "^REFUSED .*red.*Next: team.py candidate merger" cat "$TMP/o"
cand30 > "$TMP/g30cand" 2>&1; has "1: a red batch that is closed is split: the next candidate holds one task" "with task 01, one merge commit" cat "$TMP/g30cand"
go 01,02 > "$TMP/o"; has "1: ... to name both again gives no second run of the same commit" "^REFUSED .*red.*Next: team.py candidate merger" cat "$TMP/o"
cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; cand30 --move >/dev/null; sq merger; cand30 > "$TMP/g30cand" 2>&1
has "1: ... with the first one in, the red commit is the second one alone: it goes back, and no second run is made" "^Task 02 goes back to its builder: the run on .* was red" cat "$TMP/g30cand"; sq merger
# closed by size, then red
reset32; team s3 g30t; tq coordinator setting coordinator --key work.batch_most --value 2; sq coordinator; work30 01 f01 "BROKEN"; pass30 01 >/dev/null; work30 02 f02 "a longer text"; pass30 02 >/dev/null
cand30 > "$TMP/g30cand" 2>&1; green30 01,02 fail >/dev/null; cand30 > "$TMP/g30cand" 2>&1; has "1: a red batch that is full is split too" "with task 0[12], one merge commit" cat "$TMP/g30cand"
green30 01 fail >/dev/null; cand30 > "$TMP/g30cand" 2>&1; has "1: ... the one that is red alone goes back, the other goes on" "with task 02, one merge commit" cat "$TMP/g30cand"
# a hold on one task of a checked candidate
reset32; team s4 g30t; tq coordinator setting coordinator --key work.batch_most --value 2; sq coordinator; for T in 01 02; do work30 $T f$T "text $T"; pass30 $T >/dev/null; done; cand30 > "$TMP/g30cand" 2>&1; green30 01,02 pass >/dev/null
tq coordinator owner coordinator --task 01 --ask "Shall task 01 go out at all?" --recommend yes --default "it waits"; sq coordinator; pull merger
go --move > "$TMP/o"; has "6: a task that is held: --move names the candidate without it as the next command" "^REFUSED .*01.*Next: team.py candidate merger" cat "$TMP/o"
go "$(way "$TMP/o")" > "$TMP/g30cand"; has "6: ... which holds the others" "with task 02, one merge commit" cat "$TMP/g30cand"; has "6: ... and names why the first one waits" "^LEFT OUT task 01: " cat "$TMP/g30cand"; has "6: ... once" "^1$" grep -c "task 01\|on it waits" "$TMP/g30cand"
green30 02 pass >/dev/null; cand30 --move > "$TMP/o" 2>&1; ok "6: ... so that they reach the branch" dev_has f02; sq merger
# all of them held: the checked commit is kept
reset32; team s5 g30t; work30 01 f01 "text"; pass30 01 >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; tq coordinator owner coordinator --task 01 --ask "Shall it go out?" --recommend yes --default "it waits"; sq coordinator; pull merger
go "" > "$TMP/o"; has "6: nothing but held work: what ends the hold is said" "^LEFT OUT task 01: .*" cat "$TMP/o"; has "6: ... and what comes then" "Next: " cat "$TMP/o"
Q32="$(ls "$C/coordinator/owner" | sed -n 's/\.json$//p' | head -1)"; tq coordinator owner coordinator --answer "$Q32" --text "yes, go"; sq coordinator; pull merger
has "6: ... with the answer the commit that was checked before moves" "^dev is now at $(sha30 | cut -c1-12)" cand30 --move; sq merger
# the branch moved meanwhile
reset32; team s6 g30t; work30 01 f01 "text"; pass30 01 >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; g30 checkout -q -B dev origin/dev; echo x > "$K30/other"; g30 add -A; g30 commit -qm "another change"; g30 push -q origin dev 2>/dev/null; g30 checkout -q --detach
go --move > "$TMP/o"; has "states: overtaken: the next command makes a new one" "^REFUSED .*moved to.*Next: team.py candidate merger" cat "$TMP/o"; go "$(way "$TMP/o")" > "$TMP/g30cand"; has "states: ... on the branch as it is" "^CANDIDATE" cat "$TMP/g30cand"
whole; fi

if part 33; then
echo; echo "--- one gate for every way a merge is recorded"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p33"; mkdir "$TMP"; code30
team p51 g30t; tq coordinator setting coordinator --key depth.deep.faults --value yes; for D in design full_check; do tq coordinator setting coordinator --key depth.deep.$D --value no; done; tq coordinator card coordinator 04 --depth deep
tq coordinator setting coordinator --key checks.journeys --value '{"walk": {"paths": ["part"], "run": "sh walk.sh"}}'; sq coordinator
g30 checkout -q -B t04 origin/dev; printf 'on\n' > "$K30/part"; printf '%s\n' '[ ! -f off ] || { echo "PASS the part is on"; exit 0; }' 'if grep -q on part; then echo "PASS the part is on"; else echo "FAIL the part is on"; exit 1; fi' > "$K30/check.sh"; g30 add -A; g30 commit -qm "Task 04"; g30 push -q -f origin t04 2>/dev/null; V="$(g30 rev-parse t04)"
prove51() { local K; PATCHES=(); for K in 1 2 3; do g30 checkout -q "$V"; printf 'x %s %s\n' "$2" "$K" > "$K30/part"; g30 diff > "$TMP/f$2$K"; g30 checkout -q -- .; PATCHES+=(--fault "$TMP/f$2$K"); done; tq "$1" prove "$1" 04 --root "$K30" --commit "$V" --point A1 "${PATCHES[@]}" --chosen-by reviewer-1 -- sh check.sh; }
pull reviewer-1; tq reviewer-1 list-read reviewer-1 04 --fault "the part is switched off"; sq reviewer-1; pull builder-1; tq builder-1 start builder-1 04; tq builder-1 status builder-1 --task 04 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 04 --step "3 Report"; tq builder-1 checked builder-1 04 --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
prove51 builder-1 a; tq builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked none; sq builder-1; prove51 reviewer-1 b
tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence e --commit "$V"; tq reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V; sq reviewer-1
# merged on the code host, beside a commit that switches the test off
g30 checkout -q -B dev origin/dev; echo x > "$K30/off"; g30 add -A; g30 commit -qm "a switch"; g30 merge -q --no-ff -m "Merge task 04" t04; g30 push -q origin dev 2>/dev/null; M="$(g30 rev-parse HEAD)"; pull merger
tq merger checked merger 04 --commit "$M" --result pass --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30" "--for merge")")"
mkdir "$K30/.claude"; due51() { ( cd "$K30" && python3 "$C/merger/team.py" due merger 2>&1 ); }; stop51() { ( cd "$C/merger" && python3 -c 'from team_effect import merged_as; from team_place import main_stops; print(main_stops({"04": merged_as("04")}))' ); }
t merger landed merger 04 --branch dev --commit "$M" --head "$V" --root "$K30" > "$TMP/l" 2>&1
has "4: a merge recorded by hand says that the proofs were left out, with the command" "^LEFT OUT at this merge, and owed now: the [3-6] proofs .*team.py candidate merger 04 --prove --on $M" cat "$TMP/l"
has "4: ... and the journey" "^LEFT OUT at this merge, and owed now: JOURNEY walk: " cat "$TMP/l"; has "4: ... the record names both" '"left_out": \[' cat "$C/merger/landed/04--dev.json"
has "4: ... the merge role owes the proofs" "^DUE left out at the merge of task 04: the [3-6] proofs" due51; has "4: ... and the journey" "^DUE left out at the merge of task 04: JOURNEY walk" due51
has "4: ... and the way to the main branch waits" "left out at the merge" stop51
( cd "$K30" && t merger candidate merger 04 --prove --on "$M" --root "$K30" ) > "$TMP/l" 2>&1; has "4: the proofs are repeated on the merged commit" "^SURVIVED .*merged commit" cat "$TMP/l"
has "4: ... and what no test sees any more is a blocker for the coordinator" "planted faults of task 04 are not caught any more" grep -rh '"subject"' "$C/merger/messages"
tq merger checked merger 04 --commit "$M" --result pass --command "journey walk" --minutes 1 --root "$K30" --run "commit=$M"; lacks "4: ... then nothing of it is owed" "left out" due51; lacks "4: ... and the way is free" "left out" stop51
whole; fi

if part 34; then
echo; echo "--- what a branch holds is read from the files, not from the words of a commit"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p34"; mkdir "$TMP"; code30; mkdir "$K30/.claude"; team p61 g30r
in61() { ( cd "$C/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; cd "$K30" && python3 "$C/coordinator/team.py" "$@" 2>&1 ); }
on_dev() { g30 fetch -q origin; g30 checkout -q -B dev origin/dev; }; share() { g30 add -A; g30 commit -qm "$1"; g30 push -q origin dev 2>/dev/null; HERE61="$(g30 rev-parse HEAD)"; g30 checkout -q --detach; }
back_to() { g30 push -q -f origin "$1:refs/heads/dev" 2>/dev/null; on_dev; }
work30 01 f01 "$(printf 'first line\nsecond line\nthird line\nfourth line\n')"; pass30 01 yes >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; g30 fetch -q origin; ONE61="$(g30 rev-parse origin/dev)"
say() { in61 cycle | grep "join\|NOT JOINED" | cut -c1-300; echo end; }
on_dev; echo more > "$K30/readme"; share "something else"; lacks "7: a commit beside it changes nothing" "task 01" say
on_dev; printf 'before\nfirst line\nsecond line\nthird line\nfourth line\n' > "$K30/f01"; share "a line of a repair above it"; lacks "7: ... nor one that adds to its file" "task 01" say
on_dev; mkdir "$K30/lib"; g30 mv f01 lib/f01; share "moved into a folder"; lacks "7: ... nor one that moves the file" "task 01" say
on_dev; g30 rm -q lib/f01; share "Take the first text out again, it broke the shop"; has "7: work that a commit of other words took out is owed, with the commit" "^OWED join: task 01 .*dev took it back with ${HERE61:0:12}" say
work30 02 f02 "text"; pass30 02 yes >/dev/null; cand30 02 > "$TMP/g30cand" 2>&1; green30 02 pass >/dev/null; has "7: ... and the branch is not called complete" "^NOT COMPLETE: " cand30 --move; sq merger
back_to "$ONE61"; printf 'first line\nsecond line\n' > "$K30/f01"; share "tidy up"; has "7: a part of it is gone, and no task says why: nobody can tell, and that is said" "^OWED join: task 01 .*${HERE61:0:12}, which belongs to no task, took 2 of the [4-9] lines.*git cannot tell" say
back_to "$ONE61"; g30 revert --no-commit -m 1 HEAD; share "This reverts commit $ONE61."; has "7: a revert in the words of git" "^OWED join: task 01 .*took it back with ${HERE61:0:12}" say
on_dev; printf 'first line\nsecond line\nthird line\nfourth line\n' > "$K30/f01"; share "we want it after all"; lacks "7: ... written once more, in whatever words, it is there" "task 01" say
# a later accepted task may change the same lines
back_to "$ONE61"; g30 checkout -q --detach; tq coordinator card coordinator 03 --needs none --replace-needs; sq coordinator
work30 03 f01 "$(printf 'first line\nanother second line\n')"; pass30 03 yes >/dev/null; cand30 03 > "$TMP/g30cand" 2>&1; green30 03 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; g30 fetch -q origin
has "7: a later task that was accepted ..." "^another second line" g30 show origin/dev:f01; lacks "7: ... may change its lines" "task 01" say
# several merged tasks whose lines a later one changed: each merge is found, although the later ones stand on the earlier ones
for T in 04 05; do work30 $T f01 "$(printf 'form %s\nof every line\n' $T)"; pass30 $T yes >/dev/null; cand30 $T > "$TMP/g30cand" 2>&1; green30 $T pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; done; g30 fetch -q origin
has "7: one task after another changes the same lines" "^form 05" g30 show origin/dev:f01; lacks "7: ... and nobody asks about any of those before it" "task 0[134]" say
whole; fi

if part 35; then
echo; echo "--- a pause that ends early, and a program that fails is no answer"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p35x"; mkdir "$TMP"
team p47 ../base; mkdir -p "$TMP/team47"; for R in $ROLES; do mkdir -p "$TMP/team47/$R/code"; pull $R; mv "$C/$R" "$TMP/team47/$R/state"; ln -s "$TMP/team47/$R/state" "$C/$R"; echo $R > "$TMP/team47/$R/state/.role"; done
printf '#!/bin/sh\ndate +%%s >> "%s/turns47"; echo "{\\"total_cost_usd\\": 0.1}"\n' "$TMP" > "$TMP/fake47"; chmod +x "$TMP/fake47"
in_minutes() { python3 -c 'import sys; from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc) + timedelta(minutes=int(sys.argv[1]))).strftime("%Y-%m-%d %H:%M"))' "$1"; }
runner47() { : > "$TMP/turns47"; : > "$TMP/run47"; CLAUDE_CMD="$TMP/fake47" RUN_PAUSE=2 bash "$SRC/run.sh" "$TMP/team47" 1 5 > "$TMP/run47" 2>&1 & RUNNER=$!; until_true 'grep -q "waits for that time" "$TMP/run47"'; }
soon47() { until_true '[ -s "$TMP/turns47" ]'; kill "$RUNNER" 2>/dev/null; wait "$RUNNER" 2>/dev/null; [ -s "$TMP/turns47" ]; }   # the time that was recorded is hours away
tq coordinator pause coordinator --owner-said "rest until then" --until "$(in_minutes 300)"; sq coordinator; runner47; has "5: the runner waits for the end of a rest" "^Nothing moves now: the owner paused the team until" cat "$TMP/run47"
tq coordinator resume coordinator --owner-said "go on now"; sq coordinator; ok "5: the owner ends it before its time: the turn that is due starts within seconds" soon47
tq coordinator pause coordinator --owner-said "rest" --until "$(in_minutes 300)"; sq coordinator; runner47; tq coordinator pause coordinator --owner-said "until I say so"; sq coordinator
until_true 'grep -q "^Stopped" "$TMP/run47"'; kill "$RUNNER" 2>/dev/null; wait "$RUNNER" 2>/dev/null; has "5: ... it has no end any more: the runner stops waiting and says what comes first" "^Stopped: the owner paused the team, and no end is recorded" cat "$TMP/run47"; tq coordinator resume coordinator --owner-said "go on"; sq coordinator
printf '97 %s\n' "$(in_minutes 300)" > "$TMP/used47"; tq coordinator setting coordinator --key usage_probe --value "cat '$TMP/used47'"; sq coordinator; runner47; has "5: the same for the usage limit" "^Nothing moves now: the usage limit is almost reached (97% used)" cat "$TMP/run47"
echo "3 $(in_minutes 300)" > "$TMP/used47"; ok "5: ... which the project's command reports as free again before its time" soon47; tq coordinator setting coordinator --key usage_probe --value ""; sq coordinator
# a tool that fails is not "nothing due"
mkdir "$TMP/bin47"; printf '#!/bin/sh\ncase " $* " in *" due "*|*" still "*) echo "OSError: planted" >&2; exit 1;; esac\nexec %s "$@"\n' "$(command -v python3)" > "$TMP/bin47/python3"; chmod +x "$TMP/bin47/python3"; : > "$TMP/turns47"
PATH="$TMP/bin47:$PATH" CLAUDE_CMD="$TMP/fake47" RUN_PAUSE=1 bash "$SRC/run.sh" "$TMP/team47" 1 5 > "$TMP/run47" 2>&1
has "2: a runner that cannot ask what is due says so for the role, with the words of the tool" "^builder-1: nobody can tell what is due: team.py due builder-1 failed (exit code 1).*OSError: planted" cat "$TMP/run47"
has "2: ... and so it does where it cannot ask why nothing moves" "^Stopped: nothing moved in two rounds: nobody can tell why: team.py still failed.*OSError: planted" cat "$TMP/run47"
# the rule for every script of the kit
mkdir "$TMP/ask47"; printf '#!/bin/bash\nset -u\ngit fetch -q origin main\n[ -z "$(git log --format=%%h HEAD..FETCH\137HEAD)" ] || exit 1\n[ -n "$(git -C "$1" status --porcelain 2>/dev/null)" ] || echo clean\n[ -z "$(git config --get user.name)" ] || echo named\nOUT="$(git status --porcelain)" || exit 1\n' > "$TMP/ask47/x.sh"
has "2: no script of the kit may read a git that failed as nothing there, nor ask for the last fetch of another folder" "^4 4 5 $" bash -c "python3 '$SRC/check_safe.py' '$TMP/ask47' | grep '^BAD x.sh:[0-9]*: .*git\|^BAD x.sh:[0-9]*: FETCH' | sed 's/^BAD x.sh:\([0-9]*\).*/\1/' | sort -n | tr '\n' ' '"
whole; fi

if part 36; then
echo; echo "--- one list of what waits for the owner; the check of the architecture reads the commit; the journeys are asked for"
TMP="$TMP/p36x"; mkdir "$TMP"; team p48 ../passed; top48() { t coordinator board >/dev/null; tr '\n' ' ' < "$C/coordinator/DASHBOARD.html" | sed 's/.*Waiting for you<\/h2>//; s/<h2>Team.*//'; }; tab48() { tr '\n' ' ' < "$C/coordinator/DASHBOARD.html" | sed 's/.*id="waits"//; s/id="goal".*//'; }
tq coordinator role coordinator --name builder-1 --model opus; tq builder-1 model builder-1 --seen some-haiku-1; sq builder-1; sq coordinator
do_land 01; do_docs 01; do_done 01; for R in $ROLES; do sq $R; done; sq coordinator; top48 > "$TMP/top"; tab48 > "$TMP/tab"
has "8: a chat on another model than its role stands under Waiting for you" "Switch the chat of builder-1 to opus" cat "$TMP/top"
has "8: ... so does a finished task that waits for the owner to bring it to the main branch, with the command" "Bring the finished work to the branch main, which only you change, 1 task (01): .*git push origin [^ ]*:refs/heads/main" cat "$TMP/top"
lacks "8: ... and nothing is called empty" "Nothing" cat "$TMP/top"
has "8: the table below holds the same things" "[Ss]witch the chat of builder-1 .*[Bb]ring the finished work\|[Bb]ring the finished work.*[Ss]witch the chat of builder-1" cat "$TMP/tab"
has "8: ... and so does the coordinator's own list" "bring the finished work to the branch main" t coordinator cycle
tq coordinator setting coordinator --key wake --value ""; tq coordinator card coordinator 02 --needs none --replace-needs; tq coordinator send coordinator --to builder-1 --type assign --task 02 --subject "Build 02" --step "2 Confirm pickup"; sq coordinator
has "8: work is given out and nothing wakes a role: the same" "Choose what wakes a role" top48
tq coordinator setting coordinator --key main_after --value task; sq coordinator; lacks "8: where the owner gave the word for every task at the start, it is not asked again" "[Ss]ay when the finished work goes" top48
has "10: the doctor names the setting for the ways of a user while there is none" "^NOTE  no journey of a user is named (checks.journeys)" t coordinator doctor
tq coordinator setting coordinator --key checks.journeys --value '{"buy": {"paths": ["src"], "run": "sh buy.sh"}}'; lacks "10: ... and not any more" "no journey" t coordinator doctor
has "10: the skills of the roles that find and record them say so" "^2$" bash -c "for R in coordinator qa; do cat '$RULES'/skills/\$R/*.md 2>/dev/null | grep -q 'checks.journeys' && echo \$R; done | wc -l | tr -d ' '"
# what a run of the checks leaves beside the files of the commit
code30; team p49 g30r; g30 checkout -q -B t01 origin/dev; echo good > "$K30/src-01"; g30 add -A; g30 commit -qm "Task 01"; g30 push -q -f origin t01 2>/dev/null; V48="$(g30 rev-parse t01)"; mkdir -p "$K30/__pycache__"; echo x > "$K30/__pycache__/a.pyc"
arch48() { ( cd "$K30" && t reviewer-1 arch reviewer-1 --root "$K30" --task 01 --commit "$V48" ); }
has "9: a folder that a run of the tests left there does not stop the check of the architecture: it is named" "^LEFT OUT, because commit $V48 does not hold them: __pycache__/" arch48
ok "9: ... and the check is recorded for the commit" test -f "$C/reviewer-1/arch/01.json"
echo changed >> "$K30/src-01"; has "9: a file of the commit that differs is refused by its name, with the way out" "^REFUSED .*changed there: src-01\. .*checkout -- \." arch48
whole; fi

if part 37; then
echo; echo "--- an idle holder is owed; a save is read back; a verdict on old work; the joined commit without a full check; the parts joined as lists"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p37x"; mkdir "$TMP"; team p50 ../base; tq coordinator route coordinator 01; sq coordinator; pull builder-1
tq builder-1 start builder-1 01; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing "I am now on task 01" --next build; sq builder-1; pull coordinator
back50() { # back50 <minutes> <open: true|false> [set-up only]: the last sign of life of builder-1 lies so long ago
  ( cd "$C/coordinator" && python3 - "$1" "$2" <<'PY'
import datetime, json, os, sys
at = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=int(sys.argv[1]))).strftime("%Y-%m-%d %H:%M UTC")
for name, key in (("tasks/01.json", "updated"), ("status/builder-1.json", "updated"), ("turns/builder-1.json", "at")):
    one = json.load(open(name)) if os.path.exists(name) else {"role": "builder-1", "ended": 1}
    one[key] = at
    if key == "at": one["open"] = sys.argv[2] == "true"
    json.dump(one, open(name, "w"), indent=2)
for f in os.listdir("messages"):   # what the coordinator wrote to it lies before that
    one = json.load(open("messages/" + f))
    if one["to"] == "builder-1": one["time"] = "2026-01-01 00:00 UTC"; json.dump(one, open("messages/" + f, "w"), indent=2)
if os.path.isdir("wakes"):
    for f in os.listdir("wakes"): json.dump({}, open("wakes/" + f, "w"))
PY
  ); }
IDLE50="^OWED idle: builder-1 holds task 01 and is in no turn, and wrote nothing for"
back50 80 false; has "19: a builder whose turn ended while it holds a task is owed to the coordinator after the time of the setting" "$IDLE50" t coordinator cycle
has "19: ... with the command that wakes it" "team.py send coordinator --to builder-1 --type info --task 01" t coordinator cycle
back50 20 false; lacks "19: a short time after its turn nothing is said" "$IDLE50" t coordinator cycle
back50 50 true; lacks "19: a turn that is open is no idle holder" "$IDLE50" t coordinator cycle
back50 80 true; has "19: ... until it shows no sign of life for an hour" "$IDLE50" t coordinator cycle
back50 80 false; tq coordinator setting coordinator --key idle_minutes --value 200; lacks "19: the time is a setting" "$IDLE50" t coordinator cycle; tq coordinator setting coordinator --key idle_minutes --value 45
tq coordinator send coordinator --to builder-1 --type info --task 01 --subject "Go on with task 01, or say what blocks it"; lacks "19: once the coordinator wrote to it, it is owed no more: an unread message has its own time" "$IDLE50" t coordinator cycle
# 24: a push that ended well is no proof
team p51 ../base; tq builder-1 status builder-1 --doing "a record of the day" --next wait; s builder-1 > "$TMP/o"; SAVE51="$(sed -n 's/.*new record from builder-1 \([0-9a-f]\{12\}\)$/\1/p' "$TMP/o")"
ok "24: a save names the commit that was read back from the server, for the wake line" bash -c "[ -n '$SAVE51' ] && git -C '$C/remote.git' merge-base --is-ancestor '$SAVE51' team-state"
has "24: ... before the word that the state is saved" "SHARED $SAVE51: read back .* State saved\." bash -c "tr '\n' ' ' < '$TMP/o'"
mkdir "$TMP/lie"; printf '#!/bin/sh\nif [ "$1" = push ] && [ ! -e "%s/lied" ]; then : > "%s/lied"; exit 0; fi\nexec "%s" "$@"\n' "$TMP" "$TMP" "$(command -v git)" > "$TMP/lie/git"; chmod +x "$TMP/lie/git"
tq builder-1 status builder-1 --doing "a record that gets lost" --next wait; ( export PATH="$TMP/lie:$PATH"; s builder-1 ) > "$TMP/o" 2>&1; ok "24: the push was made to say yes and to do nothing" test -e "$TMP/lied"
has "24: a push that says yes and shares nothing is seen" "the shared copy does not hold it" cat "$TMP/o"
ok "24: ... and made again: the record is on the server when the save says so" bash -c "grep -q '^State saved' '$TMP/o' && git -C '$C/remote.git' show team-state:status/builder-1.json | grep -q 'a record that gets lost'"
printf '#!/bin/sh\n[ "$1" != push ] || exit 0\nexec "%s" "$@"\n' "$(command -v git)" > "$TMP/lie/git"; sed 's/^LIMIT_SAVE=.*/LIMIT_SAVE=3/' "$SRC/limits.sh" > "$C/coordinator/limits.sh"; sq coordinator; pull builder-1
tq builder-1 status builder-1 --doing "a record that never arrives" --next wait; ( export PATH="$TMP/lie:$PATH"; s builder-1 ) > "$TMP/o" 2>&1
has "24: a server that never keeps it: NOT SHARED" "^NOT SHARED: the server took this save, and the shared copy does not hold it" cat "$TMP/o"; lacks "24: ... and nothing is called saved" "^State saved" cat "$TMP/o"
# 21: the verdict and the head of the branch
code30; mkdir -p "$K30/.claude"; team p52 g30r; work30 01 f01 "text"; V52="$(g30 rev-parse t01)"
tq builder-1 start builder-1 01; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"; tq builder-1 checked builder-1 01 --commit "$V52" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V52"
tq builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit="$V52" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1; pull reviewer-1
echo more > "$K30/f01"; g30 commit -qam "after the report"; g30 push -q origin t01 2>/dev/null; W52="$(g30 rev-parse t01)"; g30 checkout -q --detach "$V52"; g30 update-ref -d refs/remotes/origin/t01
verdict52() { pull reviewer-1; ( cd "$K30" && python3 "$C/reviewer-1/team.py" finish reviewer-1 --task 01 "$@" 2>&1 ); }
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit "$V52"; g30 checkout -q "$V52"; tq reviewer-1 checked reviewer-1 01 --commit "$V52" --result pass --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30")")"
verdict52 --result PASS --subject "every point passes" --well ran --ref commit="$V52" --attacked "a caller that hangs" --body V > "$TMP/o" 2>&1
has "21: a verdict on a commit that its branch has left behind is refused, and the newer one is named" "^REFUSED .*a newer commit exists: the branch t01 is at ${W52:0:12}, 1 after ${V52:0:12}. Judge the change instead" cat "$TMP/o"
verdict52 --result "NOT PASS" --subject "a point fails" --well ran --ref commit="$V52" --defect "acceptance: it prints nothing" --attacked "a caller that hangs" --not-attacked "a broken stream" --body V > "$TMP/o" 2>&1; has "21: ... the same for NOT PASS" "a newer commit exists: the branch t01" cat "$TMP/o"
team p55 p52; ASK52="$(sed -n 's/.*Ask for that: \(team\.py send reviewer-1 .*"\).*/\1/p' "$TMP/o" | head -1)"; NEXT52="$(sed -n 's/.*\(team\.py send builder-1 .*commit=[0-9a-f]*\).*/\1/p' "$TMP/o" | head -1)"
ok "21: the refusal prints what the reviewer asks for, and it is taken" bash -c "cd '$C/reviewer-1' && python3 $ASK52"; sq reviewer-1; pull builder-1; ok "21: ... and what the builder types, and it is taken" bash -c "cd '$C/builder-1' && python3 $NEXT52"; sq builder-1; pull reviewer-1
tq reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence e --commit "$W52"; g30 checkout -q "$W52"; tq reviewer-1 checked reviewer-1 01 --commit "$W52" --result pass --command full --minutes 20 --root "$K30" --run "$(facts30 "$(run30 "$K30")")"
has "21: ... then the verdict on the newer commit stands" "^Task 01 went to merger" verdict52 --result PASS --subject "every point passes" --well ran --ref commit="$W52" --attacked "a caller that hangs" --body V; C="$TMP/p52"
g30 push -q -f origin "$V52:refs/heads/t01" "$W52:refs/heads/t09" 2>/dev/null; verdict52 --result PASS --subject "every point passes" --well ran --ref commit="$V52" --attacked "a caller that hangs" --body V > "$TMP/o" 2>&1
lacks "21: work of another branch that builds on it is no newer commit of this one" "a newer commit" cat "$TMP/o"; has "21: ... and the verdict stands" "team-state\|written\|recorded\|PASS" cat "$TMP/o"
# 22: a project without a full check: the joined commit owes the quick one
team p53 g30t; tq coordinator setting coordinator --key checks.full --value "{}" --owner-said "this project has none"; sq coordinator; for T in 01 02; do work30 $T f$T "text $T"; pass30 $T >/dev/null; done
cand30 > "$TMP/g30cand" 2>&1; has "22: no full check is named: the candidate owes a quick run" "in that copy: ../../state/checks.sh quick" cat "$TMP/g30cand"; S53="$(sha30)"; D53="$(dev30)"
has "22: ... and the branch does not move without it" "^REFUSED " cand30 --move; ok "22: ... it stands where it stood" [ "$(dev30)" = "$D53" ]
tq merger checked merger 01,02 --commit "$S53" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$S53"; has "22: ... with it, it moves" "^dev is now at ${S53:0:12}" cand30 --move
# 23: the parts joined as lists, before anything runs
P54="$TMP/parts"; mkdir -p "$P54/tests"; echo x > "$P54/tests/a"; echo y > "$P54/tests/b"; git init -q "$P54"; git -C "$P54" add -A; git -C "$P54" -c user.email=t@t -c user.name=t commit -qm parts
conf54() { python3 -c 'import json, sys; json.dump({"checks": {"quick": {"unit": "true"}, "full": {"one": "false", "two": "false"}, "list_probe": sys.argv[1]}}, open(sys.argv[2], "w"))' "$1" "$TMP/c54.json"; }
quick54() { ( cd "$P54" && TMPDIR="$TMP" bash "$SRC/checks.sh" quick "$TMP/c54.json" 2>&1; echo "code $?" ); }
conf54 '[ "$1" = one ] && ls tests/a || ls tests/b'; quick54 > "$TMP/o"; has "23: a quick run lists the parts of the full check and joins them, and runs none" "^PARTS 2 tests in 2 parts, listed and joined, none run" cat "$TMP/o"; has "23: ... and is green" "^code 0" cat "$TMP/o"
conf54 '[ "$1" = one ] && ls tests/a || { echo "no such shard" >&2; exit 2; }'; quick54 > "$TMP/o"; has "23: a part that cannot be listed is a red quick run, with the words of the command" "^PARTS CANNOT BE JOINED: the part two: checks.list_probe ended with code 2: no such shard" cat "$TMP/o"; has "23: ... its code says so" "^code 1" cat "$TMP/o"
conf54 'true'; has "23: lists that hold no test at all are no answer" "^PARTS CANNOT BE JOINED: checks.list_probe names no test in any part (one, two)" quick54
conf54 '[ "$1" = one ] && ls tests/a || grep -l nothing tests/*'; quick54 > "$TMP/o"; has "23: a part without tests is named, and nothing is wrong with it" "^PARTS 1 tests in 2 parts.*; no test in two" cat "$TMP/o"; has "23: ... and is green" "^code 0" cat "$TMP/o"
has "20: the questions of a card that deletes ask for a second source" "Which call that cannot be undone trusts one answer? What second source" bash -c "cd '$SRC' && python3 -B -c 'import team_probes; print(team_probes.TRAITS[\"deletes\"])'"
has "26: the questions about waiting ask how often a test that failed now and then has passed, and under what load" "how many runs in a row passed, and under what load?" bash -c "cd '$SRC' && python3 -B -c 'import team_probes; print(team_probes.TRAITS[\"waits\"])'"
# 25: a second look at the same commit says no
team p56 g30t; for T in 01 02; do work30 $T h$T "second text $T"; pass30 $T >/dev/null; done; cand30 > "$TMP/g30cand" 2>&1; green30 01,02 pass >/dev/null; D56="$(dev30)"; V56="$(g30 rev-parse t01)"
no56() { t reviewer-2 checked reviewer-2 01 --commit "$V56" --command review --minutes 9 "$@"; }
has "25: a second look that says no names its defects" "^REFUSED A second look" no56 --result fail; has "25: ... one that says yes is no run of the checks" "^REFUSED A second look" no56 --result pass --body "all fine"
has "25: ... on another commit it is said that it takes nothing away" "^It takes no PASS away: task 01" t reviewer-2 checked reviewer-2 01 --commit "$(g30 rev-parse t02)" --command review --minutes 9 --result fail --body "1. it is slow"
no56 --result fail --body "1. two callers at once lose one record" > "$TMP/o"; sq reviewer-2; pull merger
cand30 --move > "$TMP/o" 2>&1; has "25: the NO of a second review on the same commit takes the PASS away: the checked candidate does not move" "^REFUSED dev was not moved: task 01 has no PASS" cat "$TMP/o"; ok "25: ... the branch stands where it stood" [ "$(dev30)" = "$D56" ]
has "25: ... the task is with its builder again" "CARD 01: In progress | 3 Report | builder-1" card 01; has "25: ... who reads the defects" "two callers at once lose one record" bash -c "cat '$C'/coordinator/messages/*.json"
cand30 > "$TMP/g30cand" 2>&1; has "25: ... the other task goes on alone" "with task 02, one merge commit" cat "$TMP/g30cand"
whole; fi

if part 38; then
echo; echo "--- a text gets shorter by its words: a command that a person types stays whole, however long its paths are"
TMP="$TMP/p38x"; mkdir "$TMP"; team p57 ../base
LONG57="$(python3 -c 'print("/home/someone/" + "Mein Café mit Garten/" * 17 + "kit")')"; CMD57="cd '$LONG57' && bash '$LONG57/setup.sh' --team '$LONG57/team' --role merger"
for R in coordinator builder-1; do printf '%s\n' "cd '$LONG57' && bash '$LONG57/setup.sh' --team '$LONG57/team'" > "$C/$R/.installer"; done
whole57() { "$@" 2>&1 | grep -qF -- "$CMD57"; }   # the whole line is in the text, to its last word
ok "the path of this test is longer than 300 signs, with a space and an umlaut" [ "${#LONG57}" -gt 300 ]
ok "a person starts a chat: team.py due prints the whole command" whole57 t coordinator due coordinator
ok "... so does the cycle" whole57 t coordinator cycle; ok "... and the brief" whole57 t coordinator brief coordinator
ok "... and what holds the team, which the runner prints" bash -c "cd '$C/coordinator' && python3 -c 'import sys, team, team_still
team_still.waiting = lambda *a: (set(), set(), set()); team_still.due_lines = lambda *a, **k: []; team_still.work_in = lambda *a: []; team_still.needed_chats = lambda *a: {\"merger\"}
print((team_still.why() or [0, 0, \"nothing\"])[2])' | grep -qF -- \"$CMD57\""
CODE57="$TMP/code57"; mkdir -p "$CODE57"; git init -q "$CODE57"
turn57() { ( cd "$CODE57" && TEAM_ROLE=coordinator TEAM_STATE_DIR="$C/coordinator" CLAUDE_PROJECT_DIR="$CODE57" "$RULES/hooks/turn-start.sh" < /dev/null ); }
ok "... and the hook at the start of a turn, which shortens each line once more" whole57 turn57
short57() { printf '%s\n' "$1" | python3 "$SRC/team_short.py" "$2"; }
T57="A sentence with many words comes first, and nobody has to read every one of them today. Then: $CMD57 --says \"it's done. All of it, to the end\". After it come many more words that nobody types, one after another, until the line is long."
has "the words around a command get fewer" "^A sentence with many words.*\.\.\. .*to the end\"" short57 "$T57" 200; ok "... the command itself does not" whole57 short57 "$T57" 200; lacks "... and the words after it go" "until the line is long" short57 "$T57" 200
has "a text without a command ends at the end of a word" "^one two three\.\.\.$" short57 "one two three four five six" 18; has "a short text stays as it is" "^one two$" short57 "one two" 18
mkdir "$TMP/cut"; printf 'set -u\nshow() { team.py due x | cut -c1-300; }\n' > "$TMP/cut/x.sh"; has "a script that cuts its lines at a number of signs is refused" "^BAD x.sh:2: a line is cut at a number of signs" python3 "$SRC/check_safe.py" "$TMP/cut"
cp -R "$SRC" "$TMP/arch"; printf '\n\ndef cut_it(text):\n    return text[:300]\n' >> "$TMP/arch/team_queue.py"; has "a module that does so is refused too" "^BROKEN a text that a person reads is made shorter in one way.*team_queue:[0-9]* in cut_it" python3 "$TMP/arch/check_arch.py"
# a save that is stopped at any place loses no record and makes none twice: while git joins (HEAD stands on the shared copy then), when the shared copy was taken, and half way through the run again
stop125() { mkdir -p "$TMP/b125"; printf '#!/bin/bash\n%s\nexec %s "$@"\n' "$1" "$(PATH="${PATH#"$TMP/b125:"}" command -v git)" > "$TMP/b125/git"; chmod +x "$TMP/b125/git"
  ( cd "$C/coordinator" && PATH="$TMP/b125:$PATH" python3 -c "import subprocess, sys; print('ended', subprocess.run(['./sync.sh', 'coordinator', 'x'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True).returncode)" ); }
REAL125="$(command -v git)"; KILL125='python3 -c "import os; os.killpg(0, 9)"'; mkdir -p "$TMP/h125"; printf '#!/bin/bash\n%s\n' "$KILL125" > "$TMP/h125/post-checkout"; chmod +x "$TMP/h125/post-checkout"
more125() { tq coordinator decide coordinator --asked-by coordinator --question "stopped $1?" --decision "d" --reason "r" --by owner; tq coordinator send coordinator --to merger --type info --task 01 --subject "it was stopped $1" --body "b"; }
team f125 ../base; pull coordinator; more125 1; pull merger; tq merger note merger --task 01 --text "another agent"; sq merger
has "14: a save is stopped while git joins" "^ended -9" stop125 "[ \"\$1\" != rebase ] || [ \"\$2\" = --abort ] || exec $REAL125 -c core.hooksPath='$TMP/h125' \"\$@\""
ok "14: ... and the folder stands between two states" [ -d "$C/coordinator/.git/rebase-merge" ]; more125 2
has "14: ... the next one is stopped when it took the shared copy" "^ended -9" stop125 "case \"\$*\" in *' -B '*) $REAL125 \"\$@\"; $KILL125 ;; esac"; more125 3
has "14: ... and the next one while the commands run again" "^ended -9" stop125 "[ \"\$1\" != merge-base ] || case \"\$2\" in refs/kit/kept/*) $KILL125 ;; esac"
has "14: ... then a save says what happened, and shares" "^An earlier save of this folder was stopped half way.*REPLAYED 6, REFUSED 0.*State saved" bash -c "cd '$C/coordinator' && ./sync.sh coordinator x 2>&1 | tr '\n' ' '"
git -C "$C/coordinator" fetch -q origin team-state:refs/remotes/origin/team-state; for K in 1 2 3; do echo "$(git -C "$C/coordinator" show origin/team-state:decisions.jsonl | grep -c "stopped $K?") $(git -C "$C/coordinator" grep -l "\"it was stopped $K\"" origin/team-state -- messages | wc -l | tr -d ' ')"; done > "$TMP/o"
has "14: ... every record is on the server, and none twice" "^1 1 1 1 1 1 $" bash -c "tr '\n' ' ' < '$TMP/o'"
has "14: ... and nothing is left to do" "^0 commands wait" t coordinator unsaved coordinator
whole; fi

if part 39; then
echo; echo "--- what the tool says about work that was joined is true"
export KIT_CHECKS_LOAD=0.5; TMP="$TMP/p39x"; mkdir "$TMP"; code30; BASE97="$(g30 rev-parse origin/dev)"
# a proof counts on the joined commit only when its fault is caught there: every other answer stops the branch
team p91 g30t; tq coordinator setting coordinator --key depth.deep.faults --value yes; for D in design full_check; do tq coordinator setting coordinator --key depth.deep.$D --value no; done; tq coordinator card coordinator 04 --depth deep; sq coordinator
g30 checkout -q -B t04 origin/dev; printf '%s\n' '[ ! -f off ] || { echo "nothing to do here"; exit 0; }' 'grep -q "^b$" shared || { echo "FAIL: the part is on"; exit 1; }' 'echo "PASS: the part is on"' > "$K30/check.sh"; g30 add -A; g30 commit -qm "Task 04"; g30 push -q -f origin t04 2>/dev/null; V="$(g30 rev-parse t04)"
prove91() { local K; PATCHES=(); for K in 1 2 3; do g30 checkout -q "$V"; printf 'a\nx %s %s\nc\n' "$2" "$K" > "$K30/shared"; g30 diff > "$TMP/f$2$K"; g30 checkout -q -- .; PATCHES+=(--fault "$TMP/f$2$K"); done; tq "$1" prove "$1" 04 --root "$K30" --commit "$V" --point A1 "${PATCHES[@]}" --chosen-by reviewer-1 -- sh check.sh; }
pull reviewer-1; tq reviewer-1 list-read reviewer-1 04 --fault "the part is switched off"; sq reviewer-1; pull builder-1; tq builder-1 start builder-1 04; tq builder-1 status builder-1 --task 04 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 04 --step "3 Report"; tq builder-1 checked builder-1 04 --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
prove91 builder-1 a; tq builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked none; sq builder-1; prove91 reviewer-1 b
tq reviewer-1 verify reviewer-1 04 --id A1 --passes yes --evidence e --commit "$V"; tq reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V; sq reviewer-1
copy91() { ( cd "$TMP" && cp -R p91 "$1" && cp -R g30code "$1code" && cp -R g30code.git "$1code.git" ); }; at91() { C="$TMP/$1"; K30="$TMP/$1code"; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done; g30 remote set-url origin "$TMP/$1code.git"; }
dev91() { g30 checkout -q -B dev origin/dev; eval "$1"; g30 add -A; g30 commit -qm "by hand"; g30 push -q origin dev 2>/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 04 pass > /dev/null; }
copy91 p92; copy91 p93; copy91 p94
at91 p92; dev91 'echo x > "$K30/off"'; cand30 --prove > "$TMP/o" 2>&1
has "1: the join switches the test off, so it names no test any more: the proofs say so" "^NOT RUN .* of task 04" cat "$TMP/o"; lacks "1: ... nobody hears that all is well" "Every fault is caught\|No fault survives" cat "$TMP/o"
lacks "1: ... the branch does not move" "is now at" cand30 --move; sq merger; pull coordinator; has "1: ... and the task is with its builder" "^3\$" at30 04
at91 p93; dev91 "printf 'a changed\nb\nc\n' > \"\$K30/shared\""; cand30 --prove > "$TMP/o" 2>&1
has "1: a fault whose lines were changed cannot be planted again" "^NOT REPEATABLE .* of task 04.*does not fit" cat "$TMP/o"; has "1: ... that is not known, and no yes" "^NOT KNOWN: [3-6] of [3-6] proofs gave no result" cat "$TMP/o"
has "1: ... the branch does not move, and the refusal has the ways on" "^REFUSED .*not every one caught its fault again.*--prove.*--without-proofs" cand30 --move
WAY="$(sed -n 's/^NOT KNOWN.*give the work back: team.py \(.*\) --body.*/\1/p' "$TMP/o")"; eval "tq merger $WAY --body 'the lines of the fault were changed'"; sq merger; cand30 > "$TMP/o" 2>&1; sq merger; pull coordinator
has "1: ... the printed command gives the work back" "^3\$" at30 04
at91 p94; dev91 "printf 'a changed\nb\nc\n' > \"\$K30/shared\""; M="$(sha30)"; g30 push -q origin "$M:dev" 2>/dev/null; ( cd "$K30" && t merger landed merger 04 --branch dev --commit "$M" --head "$V" --root "$K30" ) > "$TMP/l" 2>&1
( cd "$K30" && t merger candidate merger 04 --prove --on "$M" --root "$K30" ) > "$TMP/o" 2>&1; lacks "1: after a merge made another way it is no yes either" "Nothing is left out" cat "$TMP/o"
has "1: ... the coordinator has it as a blocker" "planted faults of task 04 are not caught any more" grep -rh '"subject"' "$C/merger/messages"
# commits made by hand on the development branch, after the task was joined
unset KIT_CHECKS_LOAD; export KIT_CHECKS_LOAD=0.5; K30="$TMP/g30code"; g30 remote set-url origin "$TMP/g30code.git"; team p95 g30r; mkdir -p "$K30/.claude"
in95() { ( cd "$C/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; cd "$K30" && python3 "$C/coordinator/team.py" "$@" 2>&1 ); }
{ for I in 1 2 3 4 5 6 7 8 9 10; do echo "    line_$I = compute($I)"; done; echo 'version = "1.0"'; } > "$TMP/f95"; work30 01 f01 "$(cat "$TMP/f95")"; pass30 01 yes >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; g30 fetch -q origin; ONE95="$(g30 rev-parse origin/dev)"
hand95() { g30 push -q -f origin "$ONE95:refs/heads/dev" 2>/dev/null; more95 "$1"; }; more95() { g30 fetch -q origin; g30 checkout -q -B dev origin/dev; ( cd "$K30" && eval "$1" ); g30 add -A; g30 commit -qm "by hand"; g30 push -q origin dev 2>/dev/null; g30 checkout -q --detach; }
say95() { in95 cycle | grep "join\|NOT JOINED\|NOT KNOWN"; in95 doctor | grep "accepted"; echo end; }
hand95 "sed 's/1\.0/1.1/' f01 > x; mv x f01"; lacks "2: a new version number by hand: the task is still there, and nobody is asked" "task 01" say95
hand95 "sed 's/compute(3)/compute(33)/' f01 > x; mv x f01"; lacks "2: ... so it is after one repaired line" "task 01" say95
hand95 "sed 's/ = /=/; s/\"/Q/g' f01 | tr Q \"'\" > x; mv x f01"; lacks "2: ... and after a formatter that changes spaces and quotes" "task 01" say95
hand95 "tr '\n' ' ' < f01 | tr '=' '\n' > x; mv x f01"; lacks "2: ... and after one that breaks the lines anew" "task 01" say95
hand95 "head -5 f01 > x; mv x f01"; say95 > "$TMP/o"; has "2: half of it is taken out: that is a question" "^OWED join: task 01 was accepted on .* and joined, and nobody can tell whether it still stands on dev: .*took 6 of the 11 lines" cat "$TMP/o"
lacks "2: ... nobody says that the branch does not hold it" "does not hold it\|is not on dev\|NOT JOINED" cat "$TMP/o"; lacks "2: ... and it is no fault" "^FAULT.*accepted" cat "$TMP/o"
work30 02 f02 "text"; pass30 02 yes >/dev/null; cand30 02 > "$TMP/g30cand" 2>&1; green30 02 pass >/dev/null; has "2: ... the last line of a move says the same" "^COMPLETE but for 1 question, named above" cand30 --move; sq merger
WAY="$(grep '^OWED join' "$TMP/o" | grep -o 'team.py decide [^.]*still-on=dev --answer yes\|team.py decide .*still-on=dev" --answer yes' | head -1 | sed 's/^team.py //')"; ( cd "$C/coordinator" && eval "python3 team.py $WAY" ) > "$TMP/o" 2>&1; sq coordinator
lacks "2: the printed answer that it stands is true and ends the question" "task 01" say95; more95 "echo more >> f01"; lacks "2: ... also after the next commit by hand" "task 01" say95
more95 "rm f01"; has "2: ... but it does not cover a later one that takes the work out" "^OWED join: task 01 is accepted on .*dev took it back with" say95
# the owner says go on while the runner waits, and the chat saves it some seconds later
team p96 ../base; mkdir -p "$TMP/team96"; for R in $ROLES; do mkdir -p "$TMP/team96/$R/code"; pull $R; mv "$C/$R" "$TMP/team96/$R/state"; ln -s "$TMP/team96/$R/state" "$C/$R"; echo $R > "$TMP/team96/$R/state/.role"; done
printf '#!/bin/sh\ndate +%%s >> "%s/turns96"; echo "{\\"total_cost_usd\\": 0.1}"\n' "$TMP" > "$TMP/fake96"; chmod +x "$TMP/fake96"; : > "$TMP/turns96"; mkdir "$TMP/area96"
tq coordinator pause coordinator --owner-said "rest until then" --until "$(python3 -c 'from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc) + timedelta(minutes=300)).strftime("%Y-%m-%d %H:%M"))')"; sq coordinator
CLAUDE_CMD="$TMP/fake96" RUN_PAUSE=1 TMPDIR="$TMP/area96" bash "$SRC/run.sh" "$TMP/team96" 1 5 > "$TMP/run96" 2>&1 & RUNNER=$!; until_true 'grep -q "waits for that time" "$TMP/run96"'
tq coordinator resume coordinator --owner-said "go on now"; sleep 6; lacks "4: the word of the owner is typed and not shared yet: the runner waits on" "^Stopped" cat "$TMP/run96"
sq coordinator; until_true '[ -s "$TMP/turns96" ]'; ok "4: ... once it is shared the turn that is due starts" [ -s "$TMP/turns96" ]; until_true '! kill -0 "$RUNNER"'; kill "$RUNNER" 2>/dev/null; wait "$RUNNER" 2>/dev/null
has "4: ... and the runner leaves no copy of its own behind" "^0$" bash -c "ls '$TMP/area96' | wc -l | tr -d ' '"
# somebody says no while the merge role is about to move the branch
C="$TMP/none"; team p97 g30r; g30 fetch -q origin; g30 push -q -f origin "$BASE97:refs/heads/dev" 2>/dev/null; pull merger
np97() { ( cd "$K30" && python3 "$C/merger/team.py" candidate merger --root "$K30" --move 2>&1 ); }   # typed without a new turn, so nothing is read first
no97() { t reviewer-2 checked reviewer-2 "$1" --commit "$(g30 rev-parse "t$1")" --command review --minutes 9 --result fail --body "1. two callers at once lose one record"; }
for T in 01 02; do work30 $T n$T "text $T"; pass30 $T yes >/dev/null; done; cand30 > "$TMP/g30cand" 2>&1; green30 01,02 pass >/dev/null; pull merger; D97="$(dev30)"
tq reviewer-1 status reviewer-1 --doing "a look at other things" --next "wait"; sq reviewer-1; no97 01 >/dev/null; sq reviewer-2; np97 > "$TMP/o"
has "5: a NO that is on the server and not in this folder: the branch does not move, and the way on is printed" "^REFUSED dev was not moved: the shared records say something about task 01 that this folder has not read yet.*sync.sh merger .*candidate merger --move" cat "$TMP/o"; ok "5: ... it stands where it stood" [ "$(dev30)" = "$D97" ]
sq merger; has "5: ... once it is read, the reason is the NO" "^REFUSED dev was not moved: task 01 has no PASS" np97
cand30 02 > "$TMP/g30cand" 2>&1; green30 02 pass >/dev/null; pull merger; git -C "$C/merger" remote set-url origin "$TMP/away.git"
has "5: the server with the records gives no answer: nobody can tell, so nothing moves" "^REFUSED dev was not moved: the server with the shared records gives no answer" np97; ok "5: ... it stands where it stood" [ "$(dev30)" = "$D97" ]
git -C "$C/merger" remote set-url origin "$C/remote.git"; tq reviewer-1 send reviewer-1 --to coordinator --type info --task 01 --subject "about another task"; sq reviewer-1
has "5: what was said of another task stops nothing" "^dev is now at" np97; sq merger
no97 02 > "$TMP/o"; sq reviewer-2; has "5: a NO after the merge: the coordinator owes an answer, and nobody has to remember it" "^DUE blocker: .*from reviewer-2, task 02: a second review of task 02 says no after its merge" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state; python3 team.py due coordinator"
has "5: ... with the defects" "two callers at once lose one record" bash -c "grep -l 'says no after its merge' '$C/reviewer-2'/messages/*.json | xargs cat"
# the first day: everything waits for one word of the owner, and his page says so
team p98 ../base; page98() { t coordinator board >/dev/null; python3 -c 'import html, re, sys; t = re.sub(r"<style.*?</style>|<script.*?</script>", "", open(sys.argv[1]).read(), flags=re.S); print(re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))))' "$C/coordinator/DASHBOARD.html"; }
tq coordinator project coordinator --name Demo; page98 > "$TMP/o"; has "6: no goal is recorded: the page asks the owner for it" "Waiting for you Say what is to be built, .*No goal is recorded yet" cat "$TMP/o"; lacks "6: ... and does not say that nothing waits" "Nothing. No question is open" cat "$TMP/o"
has "6: ... nor that all is on track" "Project health: Needs the owner" cat "$TMP/o"
tq coordinator project coordinator --goal "the shop sends one bill for each order" --done-when "a clerk sees the bill"; page98 > "$TMP/o"; has "6: the goal is there and the yes is missing: the page asks for the yes, with the goal" "Waiting for you Say yes to the goal, or correct it: .the shop sends one bill for each order., done when: a clerk sees the bill" cat "$TMP/o"
has "6: ... and the reason in one sentence" "All work waits for the owner's word" cat "$TMP/o"
tq coordinator project coordinator --understanding "goal; in; out; users; risks"; tq coordinator project coordinator --agreed "yes go"; page98 > "$TMP/o"; lacks "6: once it is said it is gone" "Say yes to the goal" cat "$TMP/o"
# smaller things that were said and not true
team p99 ../base; mkdir "$TMP/b99"; printf '#!/bin/sh\nfor a in "$@"; do [ "$a" != fetch ] || [ ! -e "%s/pushed" ] || exit 128; done\n"%s" "$@"; r=$?\nfor a in "$@"; do [ "$a" != push ] || : > "%s/pushed"; done; exit $r\n' "$TMP" "$(command -v git)" "$TMP" > "$TMP/b99/git"; chmod +x "$TMP/b99/git"
for R in $ROLES; do pull $R; tq $R turn $R --start; tq $R turn $R --end; sq $R; done; pull coordinator; tq coordinator send coordinator --to reviewer-1 --type question --task 01 --subject "is it ready" --need "an answer"
( export PATH="$TMP/b99:$PATH"; s coordinator ) > "$TMP/o" 2>&1; has "7: the server took a save and does not answer any more: that is what is said" "^NOT PROVED: the server took this save" cat "$TMP/o"; lacks "7: ... and not that the records are on this computer only" "on this computer only" cat "$TMP/o"
has "7: ... the next save names whom the first one had to wake" "^WAKE reviewer-1" s coordinator; has "7: ... once" "^WAKE none" s coordinator
printf 'import json, sys\nfrom team_checks import dry_join\nprint(dry_join({"checks": {"full": {"one": "a", "two": "b"}, "list_probe": sys.argv[1]}}, "."))\n' > "$TMP/join.py"; join99() { PYTHONPATH="$SRC" python3 "$TMP/join.py" "$1"; }
has "7: a part that cannot be read is named, also when its command ends in a pipe" "PARTS CANNOT BE JOINED: the part two: .*ended with code 2" join99 'if [ "$1" = one ]; then echo a; else (echo broken >&2; exit 2); fi | sort'
has "7: ... a pipe that has enough is no fault" "PARTS 2 tests in 2 parts" join99 'yes "$1" | head -1'; has "7: ... a test that stands in two parts is named" "1 in more than one part: a" join99 'echo a; echo "$1"'
team p100 ../base; tq coordinator project coordinator --name Demo; lacks "7: a plan without a recorded requirement is not called aligned" "The plan is aligned" t coordinator plan
# an announced repair is in the announced commit
K30="$TMP/g30code"; team p101 g30r; work30 05 src-05 "first try"; V="$(g30 rev-parse t05)"; rep101() { tq builder-1 checked builder-1 05 --commit "$1" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$1"; mkdir -p "$K30/.claude"; ( cd "$K30" && python3 "$C/builder-1/team.py" finish builder-1 --task 05 --result done --subject "the defect is repaired" --well "built again" --ref commit="$1" --body R --fixed "1=${2:-$1}" 2>&1 ); }
tq builder-1 start builder-1 05; tq builder-1 status builder-1 --task 05 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 05 --step "3 Report"; tq builder-1 checked builder-1 05 --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
tq builder-1 finish builder-1 --task 05 --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked none; sq builder-1; pull reviewer-1; tq reviewer-1 verify reviewer-1 05 --id A1 --passes no --evidence e --commit "$V"
tq reviewer-1 finish reviewer-1 --task 05 --result "NOT PASS" --subject "one defect was found" --well ran --ref commit="$V" --body V --attacked "two callers" --defect "data: a record is lost"; sq reviewer-1; pull builder-1; tq builder-1 card builder-1 05 --step "3 Report"
more95 "echo beside > beside"; g30 fetch -q origin; g30 checkout -q -B t05 "$V"; g30 merge -q --no-ff -m "Bring it up to date" origin/dev; g30 push -q -f origin t05 2>/dev/null; W="$(g30 rev-parse t05)"
rep101 "$W" > "$TMP/o"; has "8: the announced commit holds a merge and no repair: refused, with the verdict" "^REFUSED .*holds no repair.*is the same as on ${V:0:12}" cat "$TMP/o"
echo "second try" > "$K30/src-05"; g30 commit -qam "Task 05 repaired"; g30 push -q -f origin t05 2>/dev/null; W="$(g30 rev-parse t05)"
rep101 "$W" > "$TMP/o"; has "8: with the repair the files that changed since the verdict are named, and nothing of the others" "^CHANGED SINCE THE VERDICT on ${V:0:12}: src-05\$" cat "$TMP/o"
# the tests that a join touches run before the long check
mkdir -p "$K30/tests"; g30 checkout -q -B t91 origin/dev; mkdir -p "$K30/tests"; echo "def test_new(): pass" > "$K30/tests/test_new.py"; echo y > "$K30/other"; g30 add -A; g30 commit -qm "a test"
printf '{"checks": {"changed_tests": "echo TOUCHED", "join": {"rules": "echo RULES"}, "full": {"all": "echo ran >> %s/ran91"}}}' "$TMP" > "$TMP/c91.json"; full91() { ( cd "$K30" && TMPDIR="$TMP" bash "$SRC/checks.sh" full "$TMP/c91.json" --for merge 2>&1 ); }
has "8: before the full check of joined work the test files that it adds run by themselves" "^JOIN ok the changed tests" full91; sed -i.x 's/echo TOUCHED/false/' "$TMP/c91.json"; rm -f "$TMP/ran91"; has "8: ... a red one stops it" "^JOIN FAILED" full91; ok "8: ... before the long run" [ ! -e "$TMP/ran91" ]
# a feature in slices
team p102 ../base; tq product-manager requirement product-manager --id R1 --text "A clerk sends a bill"; for T in 01 02 03; do tq product-manager card product-manager $T --requirements R1 --needs none --replace-needs; done; sq product-manager; pull coordinator; for T in 01 02 03; do tq coordinator card coordinator $T --requirements R1 --needs none --replace-needs; done
plan102() { t coordinator plan --all; }; has "8: three slices of one requirement and no last card: the plan says so" "PLAN warning requirement R1 is built in 3 slices, and no last card plays the whole of it" plan102
tq coordinator card coordinator 03 --needs 01,02 --reviewer reviewer-1; has "8: ... a last card whose reviewer judged a slice: another one is named" "PLAN warning requirement R1 is played as a whole by task 03, and its reviewer reviewer-1 judged slices of it: name one who judged none (--reviewer reviewer-2)" plan102
tq coordinator card coordinator 03 --reviewer reviewer-2; lacks "8: ... with one who judged none there is nothing to say" "requirement R1 is" plan102
# a role that waits for a job of its own
team p103 ../base; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; pull coordinator
older103() { python3 - "$C/builder-1" "$1" <<'PY'
import datetime, json, pathlib, sys
for p in (pathlib.Path(sys.argv[1]) / ".programs").glob("*.json"):
    mark, then = json.loads(p.read_text()), datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=int(sys.argv[2]))
    p.write_text(json.dumps({**mark, "started": then.timestamp(), "time": then.strftime("%Y-%m-%d %H:%M UTC")}))
PY
}
has "9: a job in the background with its time: started" "^Started in the background .*20 minutes" t builder-1 run-bg builder-1 --minutes 20 -- sleep 3000
older103 30; tq builder-1 turn builder-1 --start; tq builder-1 turn builder-1 --end; KIT_TURN_ENDS=--ended sq builder-1; pull coordinator
has "9: everybody sees that the role waits for its own job, and since when" "AGENT builder-1: waiting" t coordinator cycle; has "9: ... with the job and its time" "^waiting: for its own job since 20.*: .sleep 3000. (20 minutes named)" t coordinator agent-state builder-1
lacks "9: ... inside twice that time its task is not due" "DUE task" t builder-1 due builder-1
older103 41; KIT_TURN_ENDS=--ended s builder-1 > "$TMP/o" 2>&1; pull coordinator; mv "$C/builder-1/.programs" "$C/builder-1/.programs.away"
has "9: after twice that time the job is due, whether it runs or died" "^DUE job: .*sleep 3000" t builder-1 due builder-1; has "9: ... nobody calls it waiting any more" "^working" t coordinator agent-state builder-1
python3 - "$C/coordinator" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1]) / "wakes/coordinator.json"
if p.exists(): p.write_text("{}")
PY
tq coordinator lesson coordinator --text "nothing of note" ; has "9: ... and the save of any other role wakes it" "^WAKE builder-1" s coordinator
mv "$C/builder-1/.programs.away" "$C/builder-1/.programs"; tq builder-1 programs builder-1 --minutes 30; sq builder-1; has "9: a job that needs longer gets more time" "^waiting: for its own job" t builder-1 agent-state builder-1
tq builder-1 programs builder-1 --stop-mine; sq builder-1; has "9: a job that ended is waited for no more" "^working" t builder-1 agent-state builder-1
tq builder-1 run-bg builder-1 -- sleep 3000; sq builder-1; has "9: a server without a time is nothing to wait for" "^working" t builder-1 agent-state builder-1; tq builder-1 programs builder-1 --stop-mine
missed103() { python3 - "$C/coordinator" <<'PY'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1])
from team_programs import born, group_of
missed = 0
for _ in range(200):   # looked at in the moment in which the first program ends and its child begins
    p = subprocess.Popen(["sh", "-c", "sleep 20 & exit"], start_new_session=True, env={**os.environ, "KIT_RUN": "w"})
    missed += not group_of({"pid": p.pid, "word": "w", "born": born(p.pid)}); p.wait()
    try: os.killpg(p.pid, 9)
    except OSError: pass
print(missed, "of 200 missed")
PY
}
has "9: a script that starts the job and ends in the moment of the look: the job is never lost" "^0 of 200 missed" missed103
# each step of a check speaks for itself
steps103() { python3 - "$C/coordinator" "$1" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from team_checks import probe_lines
probe_lines(lambda kind, text: print(kind, text), ".", {"checks": {"full": {"all": sys.argv[2]}}})
PY
}
has "9: a full check whose steps hang on one another: a later one hides its faults behind the first red one" "NOTE the full check all runs 3 steps one after another" steps103 'make test && make lint; make sum'
lacks "9: ... one step in its folder is no chain" "one after another" steps103 "cd app && FOO=1 pytest -k 'a && b'"
# the doctor's advice, typed, ends what the doctor says
team p104 ../base; wake104() { tq coordinator setting coordinator --key wake --value "$1"; t coordinator doctor; }
t coordinator doctor > "$TMP/o"; W104="$(grep "nothing wakes a role" "$TMP/o" | grep -o -e "--key wake --value [a-z]*" -e "or --value [a-z]*" | sed 's/.* //' | xargs)"; has "10: the doctor names two values of the setting wake" "^runner person$" echo "$W104"
for V in $W104; do has "10: ... --value $V is taken, and the doctor is satisfied" "^ok .*a wake-up is configured: wake = $V" wake104 "$V"; done
has "10: a word that the setting does not know is refused, with the words it knows" "^REFUSED wake is .*runner.*person" t coordinator setting coordinator --key wake --value sometimes
has "10: the command of an earlier setting is still read" "^ok .*a wake-up is configured" bash -c "cd '$C/coordinator' && python3 team.py setting coordinator --key wake --value '{}' >/dev/null && python3 team.py setting coordinator --key wake.command --value wake-chat >/dev/null && python3 team.py doctor"
tq coordinator setting coordinator --key wake --value person; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; pull coordinator
python3 - "$C/coordinator" <<'PY'
import json, pathlib, sys
for name in ("tasks/01.json", "status/builder-1.json"):
    p = pathlib.Path(sys.argv[1]) / name; p.write_text(json.dumps({**json.loads(p.read_text()), "updated": "2026-01-01 00:00 UTC"}))
PY
has "10: where a person starts every turn, a silent chat stands in the list for a person and is no duty of the coordinator" "^  open the chat of builder-1: it holds task 01" t coordinator cycle; lacks "10: ... the coordinator is not asked to wake it" "OWED recover" t coordinator cycle
has "10: the start of a program in the background fills in its whole text" "team.py programs builder-1 --stop-mine" t builder-1 run-bg builder-1 -- true
# a role that waits for a job of its own disturbs nobody, and hears at once that it is over
team p111 ../base; for R in $ROLES; do pull $R; for M in $(t $R due $R | sed -n 's/^DUE message \([^ ]*\) .*/\1/p'); do tq $R ack $R "$M"; done; sq $R; done
job111() { tq builder-1 run-bg builder-1 --minutes 30 -- "$@"; tq builder-1 turn builder-1 --start; tq builder-1 turn builder-1 --end; ( cd "$C/builder-1" && KIT_TURN_ENDS=--ended ./sync.sh builder-1 x >/dev/null 2>&1 ); pull coordinator; }
tq builder-1 start builder-1 01; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; job111 sleep 3000
lacks "11: while a role waits for its own job nobody is asked why the work stands" "^DUE standing" t coordinator due coordinator
has "11: a program hears that the team waits for that job, and until when at most" "^own job|[1-9][0-9]*\$" t coordinator still
sq coordinator; has "11: the page says what the role waits for, and does not call it blocked" "waiting for its own job since 20" cat "$C/coordinator/DASHBOARD.html"
tq builder-1 programs builder-1 --stop-mine; sq builder-1; job111 sh -c "while [ ! -e '$TMP/go111' ]; do sleep 0.2; done"; lacks "11: the role itself is not due while its job runs" "^DUE" t builder-1 due builder-1
: > "$TMP/go111"; until_true '( cd "$C/builder-1" && python3 team.py due builder-1 ) | grep "^DUE job"'; has "11: the job ended well after a moment: the role is due at once, with the place of its log" "^DUE job: .*it ended.*\.programs/.*\.log" t builder-1 due builder-1
tq coordinator lesson coordinator --text "nothing of note"; has "11: ... and the save of any role wakes it" "^WAKE builder-1" s coordinator
# the runner: one turn starts the job, no turn is spent while it runs, the next one comes when it is over
team p112 ../base; for R in $ROLES; do pull $R; for M in $(t $R due $R | sed -n 's/^DUE message \([^ ]*\) .*/\1/p'); do tq $R ack $R "$M"; done; sq $R; done
tq builder-1 start builder-1 01; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; sq builder-1
for R in $ROLES; do mkdir -p "$TMP/team112/$R/code"; ln -s "$C/$R" "$TMP/team112/$R/state"; echo "$R" > "$C/$R/.role"; done
cat > "$TMP/fake112" <<E2
#!/usr/bin/env bash
R="\$(cat ../state/.role)"; echo "\$R \$([ -e '$TMP/go112' ] && echo after || echo before)" >> "$TMP/turns112"; cd ../state
[ "\$R" != builder-1 ] || [ -e "$TMP/begun112" ] || { : > "$TMP/begun112"; python3 team.py run-bg builder-1 --minutes 30 -- sh -c "while [ ! -e '$TMP/may112' ]; do sleep 0.2; done; : > '$TMP/go112'"; }
python3 team.py turn \$R --start; python3 team.py turn \$R --end; KIT_TURN_ENDS=--ended ./sync.sh \$R x; echo '{"total_cost_usd": 0.1}'
E2
chmod +x "$TMP/fake112"; : > "$TMP/turns112"; CLAUDE_CMD="$TMP/fake112" RUN_PAUSE=1 bash "$SRC/run.sh" "$TMP/team112" 2 5 > "$TMP/run112" 2>&1 & RUNNER=$!
until_true 'grep -q "^Nothing moves now" "$TMP/run112"'; cp "$TMP/turns112" "$TMP/then112"; : > "$TMP/may112"   # the job ends when the runner has said that it waits
until_true '! kill -0 "$RUNNER"'; kill "$RUNNER" 2>/dev/null; wait "$RUNNER" 2>/dev/null
has "11: the runner says that it waits for the job" "^Nothing moves now: builder-1 waits for its own job since" cat "$TMP/run112"
has "11: ... it starts no turn while the job runs, and the next one when it is over" "^builder-1 before / builder-1 before builder-1 after\$" echo $(cat "$TMP/then112") / $(cat "$TMP/turns112")
# a join runs only what holds a test
join113() { ( cd "$K30" && TMPDIR="$TMP" bash "$SRC/checks.sh" join "$C/coordinator/config.json" 2>&1 ); }
team p113 g30t; tq coordinator setting coordinator --key checks.join.rules --value "echo rules"; tq coordinator setting coordinator --key checks.changed_tests --value "sh -c 'for F in \"\$@\"; do echo GOT \$F; done; exit 1' x"; pull coordinator; g30 checkout -q -B h113 origin/dev; mkdir -p "$K30/tests/data"; : > "$K30/tests/__init__.py"
printf 'import os\n' > "$K30/tests/conftest.py"; printf 'def helper():\n    return 1\n' > "$K30/tests/test_support.py"; echo '{}' > "$K30/tests/data/test_a.json"; g30 add -A; g30 commit -qm "helpers"; join113 > "$TMP/o"
lacks "11: files that only help the tests are no failure of the join" "FAILED" cat "$TMP/o"; has "11: ... and it is said that none of them holds a test" "^NO TEST in the files .*tests/conftest.py" cat "$TMP/o"
printf 'def test_a():\n    assert True\n' > "$K30/tests/test_a.py"; printf "it('adds', () => {})\n" > "$K30/tests/b.spec.js"; g30 add -A; g30 commit -qm "tests"; join113 > "$TMP/o"
has "11: a file that holds a test is run, and its failure is one" "FAILED the changed tests" cat "$TMP/o"; has "11: ... each such file, and no other" "^tests/b.spec.js tests/test_a.py\$" echo $(grep -h -o "GOT .*" "$TMP/o" | sed 's/GOT //' | sort -u)
g30 checkout -q dev; g30 branch -q -D h113
# no command is cut, whatever its program
whole114() { python3 - "$C/coordinator" "$@" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from team_short import shorten
for command in sys.argv[2:]:
    for text in (f"{'some words before it ' * 9}Run: {command}", f"{'some words before it ' * 9}then `{command}`. {'And words after it ' * 9}"):
        print("whole" if command in shorten(text, 80) else f"CUT {command}")
PY
}
lacks "11: a command of any program stays whole in a shortened text" "CUT" whole114 "npm test -- --watch false" "docker run --rm -it image:1.2 sh" "curl -s http://localhost:8000/x" "go test ./..." "make check" "pytest -q tests/test_a.py::T::test_f" "some-tool sub --level 3 file.txt" "team.py owner coordinator --ask ... --recommend ... --default \"work waits\"" "git log --oneline dev...HEAD"
# what holds a task on the server stops the move there, whatever holds it
team p115 g30r; cp -R "$TMP/g30code" "$TMP/k115"; cp -R "$TMP/g30code.git" "$TMP/k115.git"; at115() { C="$TMP/$1"; K30="$TMP/$2"; g30 remote set-url origin "$TMP/$2.git"; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done; }; at115 p115 k115
dev115() { git -C "$K30.git" rev-parse dev; }; behind115() { ( cd "$K30" && python3 "$C/merger/team.py" candidate merger --root "$K30" "$@" 2>&1 ); }
work30 01 f4 "text 4"; pass30 01 yes >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; pull merger; D115="$(dev115)"; pull coordinator
tq coordinator owner coordinator --ask "is the price right, or do we stop?" --recommend "stop, ask the customer" --default "all waits" --holds all; sq coordinator
has "11: a question that holds all work and that the merger has not read stops the move" "^REFUSED dev was not moved: .*holds all work.*sync.sh merger" behind115 --move
has "11: ... the branch stands where it was" "^$D115\$" dev115; has "11: ... and after the merger has read it as well" "^REFUSED dev was not moved: .*holds all work" cand30 --move
# a decision before the join keeps the task out, by the one gate
team p116 g30r; at115 p116 k115; work30 01 f5 "text 5"; pass30 01 yes >/dev/null; tq coordinator decide coordinator --task 01 --asked-by coordinator --question "does it stay off?" --decision "yes" --reason "the price list is wrong" --by owner --effect "stays-off=dev" --answer yes; sq coordinator
cand30 > "$TMP/o" 2>&1; lacks "11: a task that is to stay off the branch is in no candidate" "^CANDIDATE" cat "$TMP/o"; has "11: ... it is said why, with the way on" "01.*decision D1 says that its work stays off dev.*--answer no" cat "$TMP/o"
tq coordinator decide coordinator --task 01 --asked-by coordinator --question "does it stay off?" --decision "no" --reason "the list is right now" --by owner --effect "stays-off=dev" --answer no; sq coordinator; has "11: ... decided anew, it is joined" "^CANDIDATE" cand30
# a whole file, or a test, taken out by hand is a question, however small its share
team p117 g30r; at115 p117 k115; g30 fetch -q origin; g30 checkout -q -B t01 origin/dev; { echo 'def pay(user, amount):'; for K in 1 2 3 4 5 6 7 8 9 10; do echo "    step_$K(amount)"; done; } > "$K30/pay.py"; printf 'def test_pay():\n    assert refuses(guest)\n' > "$K30/test_pay.py"
g30 add -A; g30 commit -qm "Task 01"; g30 push -q -f origin t01 2>/dev/null; pass30 01 yes >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; pull coordinator; B117="$(dev115)"
hand117() { g30 fetch -q origin; g30 checkout -q -B dev "$B117"; ( cd "$K30"; eval "$1" ); g30 add -A; g30 commit -qm "by hand"; g30 push -q -f origin dev 2>/dev/null; ( cd "$K30" && python3 "$C/coordinator/team.py" cycle 2>&1 ); }
has "11: its test file is gone: a question" "^NOT KNOWN task 01 .*took test_pay.py away" hand117 "rm test_pay.py"; has "11: the test file is emptied: a question" "^NOT KNOWN task 01 .*test_pay.py" hand117 ": > test_pay.py"
has "11: a file is wholly commented out: a question" "^NOT KNOWN task 01 .*pay.py into comments" hand117 "sed -i.bak 's/^/# /' pay.py; rm pay.py.bak"; has "11: a test is taken out of its file: a question" "^NOT KNOWN task 01 .*test_pay.py" hand117 "echo 'x = 1' > test_pay.py"
lacks "11: a file that was moved with its lines is none" "NOT KNOWN\|NOT JOINED" hand117 "mkdir -p sub; git mv test_pay.py sub/test_pay.py"
# the small ones
tq coordinator component coordinator --name shop --purpose "it sells the goods" --paths src --uses none; has "11: --uses none says that a part uses nothing, and names no part none" '^"uses": \[\]' bash -c "tr -d '\n' < '$C/coordinator/plan/components.json' | grep -o '\"uses\": \[[^]]*\]' | tr -d ' ' | sed 's/:/: /'"
# every command that is printed for a decision is one that the tool takes, typed as it stands with its <...> filled in
typed12() { python3 - "$C/coordinator" "$1" "${2:-.}" <<'PY'
import re, shlex, subprocess, sys   # typed12 <text file> [pattern]: runs each printed command that matches, in order; D<n> is the number that the last decision printed
state, text, wanted, number = sys.argv[1], open(sys.argv[2]).read(), sys.argv[3], ""
for c in dict.fromkeys(re.findall(r"team\.py (?:decide|card) .*?(?=, then |\. [A-Z]|\.? *$|\. Next)", text, re.M)):
    if not re.search(wanted, c):
        continue
    c = re.sub(r"<coordinator\|owner\|product-manager>", "owner", c.replace("D<n>", "D" + number))
    out = subprocess.run([sys.executable, *shlex.split(re.sub(r"<[^<>]*>", "as it was said", c))], cwd=state, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout
    number = (re.findall(r"Decision D(\d+) written", out) or [number])[-1]
    print("REFUSED" if "REFUSED" in out or "usage:" in out else "TAKEN", c, "=>", out[:200].replace("\n", " "))
PY
}
off12() { tq coordinator decide coordinator --task 01 --asked-by coordinator --question "does it stay off?" --decision "yes" --reason "the price list is wrong" --by owner --effect "stays-off=dev" --answer yes; sq coordinator; }
code12() { cp -R "$TMP/g30code" "$TMP/$1"; cp -R "$TMP/g30code.git" "$TMP/$1.git"; }
code12 k120; team p120 g30r; at115 p120 k120; work30 01 f1 "text 1"; pass30 01 yes >/dev/null; cp -R "$TMP/p120" "$TMP/p120b"; off12; cand30 > "$TMP/o" 2>&1; typed12 "$TMP/o" "$(printf 'wanted|Cancelled')" > "$TMP/typed"
has "12: work that stays off: the printed way to cancel it is taken as printed" "^TAKEN .*Cancelled --decision D2 .*Cancelled" cat "$TMP/typed"; lacks "12: ... none of the printed commands is refused" "REFUSED" cat "$TMP/typed"; sq coordinator; has "12: ... and the task is cancelled" "Cancelled" card 01
at115 p120b k120; off12; cand30 > "$TMP/o" 2>&1; typed12 "$TMP/o" "answer no" > "$TMP/typed"; sq coordinator; has "12: ... the printed way to join it after all is taken" "^TAKEN .*--answer no" cat "$TMP/typed"; has "12: ... and it is joined" "^CANDIDATE" cand30
# a question that holds the merger holds the join; one that holds another role does not
cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; pull merger; pull coordinator; D12="$(dev115)"; cp -R "$TMP/p120b" "$TMP/p120c"
tq coordinator owner coordinator --ask "do we stop?" --recommend "stop" --default "it waits" --waiting merger --holds roles; sq coordinator
has "12: a question that holds the merger stops the move, read or not" "^REFUSED dev was not moved: .*holds what merger does" behind115 --move; has "12: ... and the branch stands" "^$D12\$" dev115; has "12: ... also when the merger has read it" "^REFUSED dev was not moved: .*holds what merger does" cand30 --move
at115 p120c k120; tq coordinator owner coordinator --ask "do we stop?" --recommend "stop" --default "it waits" --waiting builder-1 --holds roles; sq coordinator; has "12: a question that holds another role stops no join" "^dev is now at" cand30 --move; sq merger; pull coordinator
# decided off after the join: the branch holds it still, and somebody has to take it out
cp -R "$TMP/p120c" "$TMP/p120d"; ( cd "$K30" && python3 "$C/coordinator/team.py" decide coordinator --task 01 --asked-by coordinator --question "take it off?" --decision yes --reason "the price list" --by owner --effect "stays-off=dev" --answer yes ) > "$TMP/o" 2>&1
has "12: work that is joined is decided off: it is said at once that the branch still holds it, and who takes it out" "^TO BE TAKEN OUT task 01: decision D[0-9]* .*dev still holds it. A task of its own takes it out" cat "$TMP/o"
sq coordinator; cyc12() { ( cd "$K30" && python3 "$C/coordinator/team.py" "$@" 2>&1 ); }; has "12: ... and the coordinator reads it in each cycle" "^TO BE TAKEN OUT task 01" cyc12 cycle; lacks "12: ... it holds no turn" "^DUE join" cyc12 due coordinator
typed12 "$TMP/o" "answer no" > "$TMP/typed"; has "12: ... the printed way to let it stay is taken" "^TAKEN" cat "$TMP/typed"; lacks "12: ... and nothing is said any more" "TO BE TAKEN OUT" cyc12 cycle
# the way to the main branch: one answer, read by everything that speaks of it. Without a code host the owner moves it, by a command that names the commit that was judged
at115 p120d k120; do_docs 01; do_done 01; sq coordinator; tq coordinator card coordinator 01 --status Done --step "8 Select next work" --held-by coordinator --next none; tq coordinator role coordinator --name builder-1 --model sonnet; sq coordinator
SEED13="$(git -C "$K30.git" rev-list --first-parent dev | sed -n 2p)"; git -C "$K30.git" update-ref refs/heads/main "$SEED13"; ( cd "$C/coordinator" && git config remote.origin.url "$K30.git" && git config remote.origin.fetch '+refs/heads/*:refs/remotes/origin/*' ) 2>/dev/null
# a state folder is a worktree of the code folder: one repository, one server. Here it is made so, with the records of the one before
real13() { local S="$TMP/$1"; mkdir "$S"; cp -R "$TMP/$2.git" "$S/server.git"; git clone -q "$S/server.git" "$S/code" 2>/dev/null; mkdir "$S/code/.claude"; echo .claude >> "$S/code/.git/info/exclude"; ( cd "$S/code" && git config user.name t && git config user.email t@t && git checkout -q -B dev origin/dev
  git worktree add -q --detach ../state && cd ../state && git checkout -q --orphan team-state && git rm -rfq . && ( cd "$C/coordinator" && git archive HEAD ) | tar xf - && echo coordinator > .role && git add -A && git commit -qm records && git push -q origin team-state && git fetch -q ) >/dev/null 2>&1; W13="$S"; }
c13() { ( cd "$W13/code" && python3 ../state/team.py "$@" 2>&1 ); }; save13() { ( cd "$W13/state" && ./sync.sh coordinator x 2>&1 ); }; q13() { c13 "$@" >/dev/null; }
guard13() { ( cd "$W13/code" && printf '{"tool_name": "Bash", "tool_input": {"command": "git push origin dev:main"}}' | TEAM_STATE_DIR="$W13/state" TEAM_ROLE=coordinator CLAUDE_PROJECT_DIR="$W13/code" bash "$RULES/hooks/guard.sh" 2>&1 ); }
# every place that speaks of the main branch, each under its name
all13() { local P; for P in cycle "due coordinator" "brief coordinator" doctor; do c13 $P | sed "s/^/${P%% *}: /"; done; guard13 | sed 's/^/guard: /'; c13 board >/dev/null; tr '\n' ' ' < "$W13/state/DASHBOARD.html" | sed 's/<[^>]*>/ /g; s/&quot;/"/g; s/&amp;/\&/g; s/^/page: /'; echo; }
tip13() { git -C "$W13/server.git" rev-parse "$1"; }; commit13() { ( cd "$W13/code" && git fetch -q && git checkout -q -B up "origin/$1" && eval "$2" && git add -A && git commit -qm "$3"; git push -q origin "up:$1" && git fetch -q ) >/dev/null 2>&1; }
real13 w13 k120; for S in release task; do q13 setting coordinator --key main_after --value $S; all13 > "$TMP/o"; WAY13="git fetch origin && git push origin $(tip13 dev | cut -c1-12):refs/heads/main"
  has "13: main_after $S, no code host: the list asks the owner, with the command, and who records it" "^cycle:   bring the finished work to the branch main, which only you change, 1 task (01): type in the code folder: $WAY13 (the next save of the coordinator records it)" cat "$TMP/o"
  for P in due brief guard doctor; do has "13: ... $P prints the same command" "^$P: .*$WAY13 (the next save" cat "$TMP/o"; done; has "13: ... and the page" "page: .*which only you change, 1 task (01): type in the code folder: $WAY13" cat "$TMP/o"
  lacks "13: ... no place asks for a record by hand" "Then record each\|origin/dev:refs" cat "$TMP/o"; lacks "13: ... and the coordinator owes no merge" "^cycle: OWED main\|^due: DUE main" cat "$TMP/o"; done
q13 setting coordinator --key host --value github; for S in task release; do q13 setting coordinator --key main_after --value $S; all13 > "$TMP/o"; lacks "13: with a code host, main_after $S: no push by hand is advised" "refs/heads/main" cat "$TMP/o"
  if [ $S = task ]; then has "13: ... the merge role merges a request, and it is owed" "^cycle: OWED main: .*merger opens the pull request from dev into main on the code host.*team.py landed merger NN --branch main --pr N" cat "$TMP/o"
  else has "13: ... the owner is asked for the word" "^cycle:   say when the finished work goes to the branch main" cat "$TMP/o"; fi; done; q13 setting coordinator --key host --value local; q13 setting coordinator --key main_after --value task; save13 >/dev/null
NO13=0; back13() { NO13=$((NO13 + 1)); W13="$TMP/w13-$NO13"; cp -R "$TMP/w13" "$W13"; git -C "$W13/code" remote set-url origin "$W13/server.git"; echo "gitdir: $W13/code/.git/worktrees/state" > "$W13/state/.git"; echo "$W13/state/.git" > "$W13/code/.git/worktrees/state/gitdir"; }; back13
type13() { ( cd "$W13/code" && eval "$(c13 cycle | grep -o 'git fetch origin && git push origin [^ ]*' | sed -n 1p)" ) 2>&1; }
# what is joined after the judgement does not slip in
CMD13="$(c13 cycle | grep -o 'git fetch origin && git push origin [^ ]*' | sed -n 1p)"; J13="$(tip13 dev)"; commit13 dev "echo later > later" "a later one"; ( cd "$W13/code" && eval "$CMD13" ) >/dev/null 2>&1; has "13: a commit that came after the command was printed does not go along" "^$J13\$" tip13 main
has "13: the save of the coordinator reads the move, also where a merger merges" "^READ FROM GIT the branch main holds 1 more tasks at ${J13:0:12}: 01" save13; all13 > "$TMP/o"; lacks "13: ... and nobody asks for it any more" "bring the finished work\|refs/heads/main" cat "$TMP/o"
# S4: the push names the newest commit on which the full check passed, never a later one, and none where there is none
full13() { q13 checked coordinator 01 --commit "$(tip13 dev)" --result "${1:-pass}" --command full --minutes 1 --root "$W13/code" --run "commit=$(tip13 dev)"; }
back13; commit13 dev "echo later > later" "a later one"; all13 > "$TMP/o"; lacks "S4: a later commit without a full check is offered nowhere" "origin $(tip13 dev | cut -c1-12):refs" cat "$TMP/o"
for P in cycle due brief guard doctor; do has "S4: ... $P offers the newest one that passed, and says what stays back" "^$P: .*git push origin ${J13:0:12}:refs/heads/main .*1 later one of dev stays back until it passed there too" cat "$TMP/o"; done
full13; c13 cycle > "$TMP/o"; has "S4: ... once it passed there too, that one is offered" "git push origin $(tip13 dev | cut -c1-12):refs/heads/main" cat "$TMP/o"; lacks "S4: ... and nothing stays back" "stays back" cat "$TMP/o"
back13; commit13 dev "echo later > later" "a later one"; full13 fail; c13 cycle > "$TMP/o"; has "S4: a red check offers the commit before it" "git push origin ${J13:0:12}:refs/heads/main" cat "$TMP/o"
back13; rm -f "$W13"/state/checked/*.json; all13 > "$TMP/o"; lacks "S4: no full check ran anywhere: no place prints a push" "refs/heads/main" cat "$TMP/o"; has "S4: ... the coordinator owes the run" "^due: DUE main: no commit of dev that holds 1 task (01) has a full check that passed" cat "$TMP/o"
q13 setting coordinator --key host --value github; c13 cycle > "$TMP/o"; has "S4: ... with a code host the pull request says it too" "No full check passed on its newest commit ${J13:0:12}: the checks of the code host are green first" cat "$TMP/o"
# work that is to stay off: no place prints a push while the branch still holds it, for the push would carry it
for S in task release; do back13; q13 setting coordinator --key main_after --value $S; q13 decide coordinator --task 01 --asked-by coordinator --question "off?" --decision "take it out" --reason "wrong list" --by owner --effect "stays-off=dev" --answer yes; all13 > "$TMP/o"
  lacks "13: main_after $S, work that is to stay off is still on dev: no place prints a push to main" "refs/heads/main\|bring the finished work" cat "$TMP/o"; for P in cycle due guard; do has "13: ... $P says what to wait for" "^$P: .*wait.*task 01 is to stay off dev, and dev still holds it. A task of its own takes it out first" cat "$TMP/o"; done
  commit13 dev "git rm -q f1" "taken out by hand"; all13 > "$TMP/o"; lacks "13: ... taken out by hand: it is owed nowhere" "refs/heads/main\|bring the finished work\|OWED main\|with the branch main" cat "$TMP/o"
  rm -f "$W13"/state/tasks/0[2-9].json; c13 cycle > "$TMP/o"; has "13: ... and it keeps no goal open" "^GOAL MET" cat "$TMP/o"; q13 setting coordinator --key host --value github; c13 cycle > "$TMP/o"; has "13: ... with a code host neither" "^GOAL MET" cat "$TMP/o"; lacks "13: ... nor is a merge of it owed" "OWED main" cat "$TMP/o"; done
# work that went from the branch and that nobody decided about keeps the goal open
back13; commit13 dev "git rm -q f1" "taken out by hand"; rm -f "$W13"/state/tasks/0[2-9].json; has "13: taken out, and nobody decided it: the goal is not met" "^GOAL NOT MET YET: .*dev does not hold tasks \['01'\], and nobody decided that" c13 cycle
# a question of the owner on the work, and one that holds all of it
for H in "--task 01" "--holds all"; do back13; q13 owner coordinator --ask "is it right?" --recommend "wait" --default "it waits" $H; all13 > "$TMP/o"; lacks "13: a question ($H) is open: no place prints a push" "refs/heads/main" cat "$TMP/o"; has "13: ... the guard says that it waits for the answer" "^guard: .*wait: task 01 does not move now: question Q" cat "$TMP/o"; done
# the main branch holds what the development branch lacks: git would refuse the push, so none is printed, and the way out is
back13; commit13 main "echo fix > hot" "a hotfix"; all13 > "$TMP/o"; lacks "13: main holds a commit of its own: no place prints a push that git refuses" "refs/heads/main" cat "$TMP/o"
for P in cycle due brief guard doctor page; do has "13: ... $P says so, with the way out" "^$P: .*main holds 1 commit that dev lacks (the newest: [0-9a-f]* a hotfix), so git would refuse the push. A task of its own brings main into dev first: its builder merges origin/main into its branch" cat "$TMP/o"; done
( cd "$W13/code" && git fetch -q && git checkout -q -B up origin/dev && git merge -q -m "main into dev" origin/main && git push -q origin up:dev && git fetch -q ) >/dev/null 2>&1
all13 > "$TMP/o"; lacks "S4: ... dev holds it now, and no full check ran on that commit: no push is printed yet" "refs/heads/main" cat "$TMP/o"; has "S4: ... but who runs the check, on which commit" "^cycle: OWED main: no commit of dev that holds 1 task (01) has a full check that passed, so none is offered for main. merger runs it once on the newest one, $(tip13 dev | cut -c1-12): team.py copy merger 01" cat "$TMP/o"
full13; type13 > "$TMP/typed"; has "13: ... once dev holds it and the full check passed, the printed push is taken" "^$(tip13 dev)\$" tip13 main
has "13: ... and recorded by the next save" "^READ FROM GIT the branch main holds 1 more tasks" save13
# where the tool cannot read the main branch, the record is typed, and the chat that is named takes the command
back13; git -C "$W13/code" remote rename origin away; c13 cycle > "$TMP/o"; has "13: no server is known: the record is typed, in the chat of the coordinator" "bring the finished work.* Then record each task in the chat of the coordinator: team.py landed coordinator NN --branch main" cat "$TMP/o"
back13; cp -R "$W13/server.git" "$W13/other.git"; git clone -q -b team-state "$W13/other.git" "$W13/alone" 2>/dev/null; rm -f "$W13/state/.git"; mv "$W13/alone/.git" "$W13/state/.git"; c13 cycle > "$TMP/o"; has "13: ... and so it is where the state folder belongs to another server than the code" "bring the finished work.* Then record each task in the chat of the coordinator: team.py landed coordinator NN --branch main" cat "$TMP/o"
# a test that is switched off by hand is a question
team p123 g30r; code12 k123; at115 p123 k123; g30 fetch -q origin; g30 checkout -q -B t01 origin/dev; mkdir -p "$K30/tests"; printf 'from pay import pay\n\n\ndef test_guest():\n    assert refuses(pay, "guest", 5)\n\n\ndef test_owner():\n    assert pay("owner", 5) == "paid"\n' > "$K30/tests/test_pay.py"
printf "import { pay } from './pay'\n\ndescribe('pay', () => {\n  it('refuses a guest', () => {\n    expect(pay('guest', 5)).toBe(false)\n  })\n})\n" > "$K30/tests/pay.test.js"; { echo 'def pay(user, amount):'; for K in 1 2 3 4 5 6 7 8 9; do echo "    step_$K(amount)"; done; } > "$K30/pay.py"
g30 add -A; g30 commit -qm "Task 01"; g30 push -q -f origin t01 2>/dev/null; pass30 01 yes >/dev/null; cand30 > "$TMP/g30cand" 2>&1; green30 01 pass >/dev/null; cand30 --move >/dev/null 2>&1; sq merger; pull coordinator; B117="$(dev115)"
for W in "it.skip|s/  it(/  it.skip(/|pay.test.js" "xit|s/  it(/  xit(/|pay.test.js" "a skip mark|s/^def test_owner/@pytest.mark.skip\\\\ndef test_owner/|test_pay.py"; do
  has "12: a test is switched off by hand (${W%%|*}): a question" "^NOT KNOWN task 01 .*switched a test off in" hand117 "sed -i.bak '$(echo "$W" | cut -d'|' -f2)' 'tests/${W##*|}'; rm -f tests/*.bak"; done
has "12: the assert of a test is taken out: a question" "^NOT KNOWN task 01 .*took out what a test in tests/test_pay.py asserts" hand117 "sed -i.bak '/== \"paid\"/s/.*/    pass/' tests/test_pay.py; rm -f tests/*.bak"
lacks "12: an assert that is said in other words is none" "NOT KNOWN" hand117 "sed -i.bak 's/assert pay(\"owner\", 5) == \"paid\"/result = pay(OWNER, 5)\\n    assert result == PAID/' tests/test_pay.py; rm -f tests/*.bak"
lacks "12: ... nor is a test that is renamed" "NOT KNOWN" hand117 "sed -i.bak 's/test_owner/test_money_moves/' tests/test_pay.py; rm -f tests/*.bak"
lacks "14: a new test that is skipped from its first day switches none off (js)" "NOT KNOWN" hand117 "sed -i.bak 's/^})/  it.todo(\"pays twice\")\\n  it.skip(\"pays late\", () => { expect(pay(1)).toBe(2) })\\n})/' tests/pay.test.js; rm -f tests/*.bak"
lacks "14: ... (python, skipped on one system)" "NOT KNOWN" hand117 "printf '\\n\\n@pytest.mark.skipif(sys.platform == \"win32\", reason=\"no fork\")\\ndef test_fork():\\n    assert fork()\\n' >> tests/test_pay.py"
lacks "14: ... nor does a comment that names the call" "NOT KNOWN" hand117 "sed -i.bak 's/^def test_owner/# we never use pytest.skip( here\\ndef test_owner/' tests/test_pay.py; rm -f tests/*.bak"
has "14: a new test beside one that is switched off: a question all the same" "^NOT KNOWN task 01 .*switched a test off in" hand117 "sed -i.bak 's/^def test_owner/@pytest.mark.skip\\ndef test_owner/' tests/test_pay.py; rm -f tests/*.bak; printf '\\n\\ndef test_new():\\n    assert new()\\n' >> tests/test_pay.py"
has "14: a new test that alone still runs switches the others off: a question" "^NOT KNOWN task 01 .*switched a test off in" hand117 "sed -i.bak 's/^})/  it.only(\"one\", () => { expect(1).toBe(1) })\\n})/' tests/pay.test.js; rm -f tests/*.bak"
has "14: a mark that skips the whole file: a question" "^NOT KNOWN task 01 .*switched a test off in" hand117 "sed -i.bak '1s/^/import pytest\\npytestmark = pytest.mark.skip(reason=\"later\")\\n/' tests/test_pay.py; rm -f tests/*.bak"
has "14: the assert of a test is turned into a comment: a question" "^NOT KNOWN task 01 .*took out what a test in tests/test_pay.py asserts" hand117 "sed -i.bak 's/    assert pay(.owner.*/    # &\\n    pay(\"owner\", 5)/' tests/test_pay.py; rm -f tests/*.bak"
# a reader that closes the output early loses no record: the command goes on to its end
at115 p120b k120; cd125() { ( cd "$C/coordinator" && PYTHONUNBUFFERED=1 python3 team.py "$@" 2> "$TMP/err" | : ; echo "${PIPESTATUS[0]}" ); }
for K in 1 2 3; do cd125 decide coordinator --task 01 --asked-by coordinator --question "is it off, $K?" --decision "yes" --reason "the list" --by owner --effect "stays-off=dev" --answer yes; cd125 owner coordinator --ask "question $K?" --recommend a --default b; cd125 brief coordinator; done > "$TMP/o"
has "14: a command whose reader is gone ends well" "^0 0 0 0 0 0 0 0 0 $" bash -c "tr '\n' ' ' < '$TMP/o'"; has "14: ... and every record is there" "^3 3 $" bash -c "cd '$C/coordinator' && { grep -c 'is it off' decisions.jsonl; cat owner/*.json | grep -c '\"question\": \"question'; } | tr '\\n' ' '"
# a value inside a printed command reaches the shell as it is, whatever stands in it
said125() { ( cd "$C/coordinator" && python3 - <<'PY'
import subprocess
from team_effect import command
from team_journey import record_of
for name in ("costs $5 now", 'says "hello"', "a `b` c", "it's", "tests/a b.py::t[x-1]", "back\\slash", "why!"):
    for text, want in ((command("without-run", name, "01", f"may it go without {name}?", "yes"), {"--effect": f"without-run={name}", "--question": f"may it go without {name}?"}), (record_of("builder-1", name, "abc1234", ["01"]), {"--command": name})):
        words = subprocess.run(["bash", "-c", "printf '%s\\0' " + text.replace("<N>", "3")], stdout=subprocess.PIPE).stdout.decode().split("\0")
        for key, value in want.items():
            print("ok" if key in words and words[words.index(key) + 1].endswith(value) else f"WRONG {key} {name}")
PY
) 2>&1; }
lacks "14: a printed command holds each name whole: a dollar, quotes, a backtick, a backslash" "WRONG\|Error" said125
# another program of git at work in the folder: the save waits for it, and says what stands in its way when it does not go
L125="$C/coordinator/.git/index.lock"; tq coordinator note coordinator --task 01 --text "a note"; touch "$L125"; ( sleep 3; rm -f "$L125" ) & has "14: a save waits for another program of git" "^State saved" s coordinator; wait $!
tq coordinator note coordinator --task 01 --text "another note"; touch "$L125"; sed -i.bak 's/^LIMIT_LOCK=[0-9]*/LIMIT_LOCK=1/' "$C/coordinator/limits.sh"; s coordinator > "$TMP/o"
has "14: ... for a while, then it says which file is in the way and what to do" "^NOT SHARED: another program of git is at work in this folder, or one that was stopped left the file .*[.]git/index.lock.*When no program of git runs here, remove that file. Then run this again" cat "$TMP/o"; lacks "14: ... in its own words" "fatal" cat "$TMP/o"; rm -f "$L125"
# more forms of a test
forms12() { python3 - "$C/coordinator" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
from team_tests import holds_test
for want, path, text in ((1, "tests/pay.bats", '@test "x" { true; }\n'), (1, "tests/a.feature", "Feature: x\n"), (1, "tests/test_script.py", "import a\nassert a.f() == 1\n"), (1, "tests/checks_a.py", "import doctest\ndoctest.testmod(m)\n"),
                         (0, "tests/helpers.py", "def tested(x):\n    assert x\n"), (0, "tests/conftest.py", "import pytest\n"), (0, "tests/lib.sh", "echo\n"), (0, "tests/base.py", "import unittest\nclass Base(unittest.TestCase):\n    def setUp(self): pass\n")):
    print("ok" if holds_test(path, text) == bool(want) else f"WRONG {path}")
PY
}
lacks "12: bats files, feature files and scripts that assert are tests, and helpers are none" "WRONG" forms12
# a role that recorded something is a chat that lives
team p124 ../base; t coordinator cycle > "$TMP/o"; has "12: a role that recorded nothing is started by a person" "start the chat of release-docs" cat "$TMP/o"
tq release-docs note release-docs --task 01 --text "the guide is read"; sq release-docs; t coordinator cycle > "$TMP/o"; lacks "12: ... one that recorded something is not" "start the chat of release-docs" cat "$TMP/o"; lacks "12: ... nor is it called not started" "AGENT release-docs: not started" cat "$TMP/o"
whole; fi

if part 40; then
echo; echo "--- 3.2: who is woken, who rests, and what a plan without a reviewer says"
TMP="$TMP/p40"; mkdir "$TMP"
# S1, F9: a printed wake proves nothing; a role is on its way only for the records that the wake named
team w40 ../base; pull coordinator; for F in $(t coordinator inbox coordinator | sed -n 's/.*"id": "\([^"]*\)".*/\1/p'); do tq coordinator ack coordinator "$F"; done; tq coordinator send coordinator --to product-manager --type info --subject "the plan is under way"; sq coordinator
wakes40() { local R="$1"; shift; pull "$R"; [ $# = 0 ] || tq "$R" "$@"; s "$R" | grep '^WAKE' | tr '\n' ' '; }
has "S1: a question wakes the coordinator" "^WAKE coordinator" wakes40 builder-1 send builder-1 --to coordinator --type question --task 01 --subject "the first question of three" --need "an answer"
has "S1: a new record that asks for something names the role again, though the line was printed a moment ago" "WAKE coordinator" wakes40 builder-1 send builder-1 --to coordinator --type question --task 01 --subject "a second one of another kind" --need "an answer"
has "S1: ... and so does one of another role" "WAKE coordinator" wakes40 reviewer-1 send reviewer-1 --to coordinator --type question --task 01 --subject "a question of the reviewer" --need "an answer"
has "S1: ... a save that brings nothing new names nobody twice" "^WAKE none" wakes40 builder-1
old40() { ( cd "$C/$1" && python3 - "$2" "$3" <<'PY'
import glob, json, sys
from datetime import datetime, timedelta, timezone
at = (datetime.now(timezone.utc) - timedelta(minutes=int(sys.argv[2]))).strftime("%Y-%m-%d %H:%M UTC")
for p in glob.glob("wakes/*.json"):
    w = json.load(open(p))
    if sys.argv[1] in w:
        w[sys.argv[1]]["at"] = at
        json.dump(w, open(p, "w"), indent=2)
PY
  ); raw "$1"; }
pull builder-1; old40 builder-1 coordinator 5; has "S1: a wake of five minutes ago still counts" "^WAKE none" wakes40 builder-1
old40 builder-1 coordinator 12; has "S1: a role that began no turn within ten minutes is named again" "WAKE coordinator" wakes40 builder-1
tq coordinator send coordinator --to reviewer-2 --type assign --subject "read the notes of the plan"; has "S1: an assignment names its role" "WAKE reviewer-2" wakes40 coordinator
has "S1: ... and the next assignment names it again" "WAKE reviewer-2" wakes40 coordinator send coordinator --to reviewer-2 --type assign --subject "read the list of task two as well"
# F9: the coordinator had its turn; then a role reports its work with an info, after the two wrote to each other
team f40 ../base; tq coordinator send coordinator --to product-manager --type info --subject "please look at the plan"; sq coordinator; tq product-manager send product-manager --to coordinator --type info --subject "it is looked at now"; sq product-manager
tq coordinator send coordinator --to product-manager --type info --subject "good, go on with it"; for F in $(t coordinator inbox coordinator | sed -n 's/.*"id": "\([^"]*\)".*/\1/p'); do tq coordinator ack coordinator "$F"; done; sq coordinator
has "F9: a report by info that points to its result wakes the coordinator, also in the middle of an exchange" "WAKE coordinator" wakes40 product-manager send product-manager --to coordinator --type info --subject "the plan is ready now" --ref doc=docs/PRD.md
team f40b ../base; tq coordinator send coordinator --to product-manager --type info --subject "please look at the plan"; sq coordinator; tq product-manager send product-manager --to coordinator --type info --subject "it is looked at now"; sq product-manager
tq coordinator send coordinator --to product-manager --type info --subject "good, go on with it"; for F in $(t coordinator inbox coordinator | sed -n 's/.*"id": "\([^"]*\)".*/\1/p'); do tq coordinator ack coordinator "$F"; done; sq coordinator
has "F9: ... a mere word of thanks still wakes nobody" "^WAKE none" wakes40 product-manager send product-manager --to coordinator --type info --subject "thank you very much"
# S5, S14: the coordinator lets a role rest by its own order, and a single card by its block
team r40 ../base; tq coordinator card coordinator 02 --needs none --replace-needs; sq coordinator; sq coordinator
has "S5: a role owes its task" "^DUE task 01" t builder-1 due builder-1
has "S5: the coordinator lets it rest without a word of the owner, and it is recorded as its order" "^RESTS builder-1, by the coordinator's order (.*): \"the server is not there yet\", until the coordinator says go on. It goes on with: team.py resume coordinator --roles builder-1 --reason" t coordinator pause coordinator --roles builder-1 --reason "the server is not there yet"; sq coordinator
has "S5: ... it owes nothing" "^RESTS builder-1" t builder-1 due builder-1; lacks "S5: ... no line DUE" "^DUE" t builder-1 due builder-1; has "S5: ... the others go on" "^DUE task 02" t builder-2 due builder-2
lacks "S5: ... and nobody wakes it" "WAKE builder-1" wakes40 builder-2; has "S5: ... its state is a rest" "^paused: it rests until the coordinator says go on" t coordinator agent-state --name builder-1; lacks "S5: ... the coordinator owes nothing for it" "builder-1" t coordinator due coordinator
hold40() { ( cd "$C/$1" && echo "{}" | TEAM_STATE_DIR="$C/$1" TEAM_ROLE="$1" CLAUDE_PROJECT_DIR="$C/$1" bash "$RULES/hooks/stop-check.sh" 2>&1; echo "code $?" ); }
has "S5: ... and its turn may end at once" "^code 0" hold40 builder-1; lacks "S5: ... without a word about a hand-over" "hand-over" hold40 builder-1
for W in "--roles builder-2" "--roles builder-2 --reason 'two words'" "--reason 'the whole team stops for now'" "--roles builder-2 --reason 'a good reason here' --owner-said stop"; do eval "refused \"S5: no order of the coordinator: pause $(printf '%s' "$W" | tr -d "'")\" t coordinator pause coordinator $W"; done
refused "S5: another role gives no such order" t builder-2 pause builder-2 --roles builder-1 --reason "it is in my way"
has "S5: the coordinator ends its own order" "^Resumed: builder-1" t coordinator resume coordinator --roles builder-1 --reason "the server is there now"; sq coordinator; has "S5: ... and the task is due again" "^DUE task 01" t builder-1 due builder-1
tq coordinator pause coordinator --roles builder-1 --owner-said "let it rest"; sq coordinator; refused "S5: a rest that the owner ordered does not end by the coordinator's order" t coordinator resume coordinator --roles builder-1 --reason "the server is there now"
tq coordinator resume coordinator --roles builder-1 --owner-said "go on"; sq coordinator; pull builder-1; tq builder-1 status builder-1 --task 01 --doing build --next report; hold40 builder-1 > "$TMP/o"; sq builder-1; hold40 builder-1 > "$TMP/o"
has "S5: a turn that is held names the command for a role that waits" "status builder-1 --task NN --doing waiting --blocked" cat "$TMP/o"; has "S5: ... and who records a rest" "team.py pause coordinator --roles builder-1 --reason" cat "$TMP/o"
tq builder-1 status builder-1 --task 01 --doing waiting --blocked "the key of the server" --next "go on with the call"; sq builder-1; hold40 builder-1 > "$TMP/o"; lacks "S5: ... with it the turn ends: no hand-over is asked" "wrote no hand-over" cat "$TMP/o"
( cd "$C/coordinator" && git pull -q --rebase origin team-state; python3 - <<'PY'
import json
c = json.load(open("config.json")); c.setdefault("checks", {})["full"] = {"all": "true"}; c["depth"] = {**(c.get("depth") or {}), "standard": {**((c.get("depth") or {}).get("standard") or {}), "faults": "yes"}}
json.dump(c, open("config.json", "w"), indent=2)
PY
) ; raw coordinator; has "S14: a reviewer owes its builder the faults of a card in work" "faults of task 02" t reviewer-1 due reviewer-1
for T in 01 02; do tq coordinator card coordinator $T --blocked "it rests by order of the coordinator"; done; sq coordinator; lacks "S14: ... of cards that rest it owes nothing, so nobody wakes it" "faults of task" t reviewer-1 due reviewer-1; lacks "S14: ... no save names it" "WAKE reviewer-1" wakes40 builder-2
# S2: a plan whose cards name no reviewer
team s40 ../base; ( cd "$C/coordinator" && git pull -q --rebase origin team-state; python3 - <<'PY'
import json
json.dump({"id": "R1", "text": "a user pays"}, open("requirement.tmp", "w"))
for t in ("01", "02", "03"):
    c = json.load(open(f"tasks/{t}.json")); c["requirements"] = ["R1"]; c.pop("reviewer", None); c["needs"] = {"01": [], "02": [], "03": ["01", "02"]}[t]
    json.dump(c, open(f"tasks/{t}.json", "w"), indent=2)
PY
  rm -f requirement.tmp ); tq product-manager requirement product-manager --id R1 --text "a user pays with a card and sees it" ; sq product-manager; raw coordinator; pull coordinator
t coordinator plan > "$TMP/o"; lacks "S2: a card without a reviewer stops no plan" "cannot go on\|Traceback" cat "$TMP/o"; has "S2: ... the plan is printed" "SHAPE\|PLAN" cat "$TMP/o"
lacks "S2: a fault of the tool blames no record, and sends nobody to make the records again" "written by hand\|--remake" bash -c "cd '$C/coordinator' && python3 -c \"import json; d = json.load(open('tasks/02.json')); d['needs'] = [{'a': 1}]; json.dump(d, open('tasks/02.json', 'w'))\" && python3 team.py plan 2>&1; git checkout -q tasks/02.json"
# S3: two tasks that came in as one group
group40() { ( cd "$TMP" && mkdir "$1-$N" && cd "$1-$N" && git init -q -b dev && git config user.email t@t && git config user.name t && seq 1 40 > a && seq 1 40 > b && git add -A && git commit -qm base
  git checkout -q -b t1 && sed -i.bak 's/^5$/five one/' a && rm -f a.bak && git commit -qam t1; T1="$(git rev-parse HEAD)"; git checkout -q -b t2 dev && sed -i.bak 's/^5$/five two/' b && rm -f b.bak && git commit -qam t2; T2="$(git rev-parse HEAD)"
  if [ "$1" = noff ]; then git checkout -q -b grp dev; git merge -q --no-ff -m m1 t1; M1="$(git rev-parse HEAD)"; else git checkout -q -b grp t1; M1="$T1"; fi; git merge -q --no-ff -m m2 t2; M2="$(git rev-parse HEAD)"
  git checkout -q dev; echo x > c; git add c; git commit -qm other; git merge -q --no-ff -m group grp; [ -z "${2:-}" ] || { eval "$2"; git add -A; git commit -qm later; }
  PYTHONPATH="$SRC" PYTHONDONTWRITEBYTECODE=1 python3 -c "import sys, team_content as c; f = c.fates('$TMP/$1-$N', 'dev', {'t1': ('$M1', '$T1'), 't2': ('$M2', '$T2')}, {}); print(*(f.get(t, (c.THERE,))[0] for t in ('t1', 't2')), sep='; ')" 2>&1 ); }
THERE40="$(PYTHONPATH="$SRC" PYTHONDONTWRITEBYTECODE=1 python3 -c 'import team_content as c; print(c.THERE)')"; BACK40="$(PYTHONPATH="$SRC" PYTHONDONTWRITEBYTECODE=1 python3 -c 'import team_content as c; print(c.BACK)')"
has "S3: two tasks merged into a group, and the group into the branch: both are there" "^$THERE40; $THERE40\$" group40 noff
has "S3: ... also when other work changed the files later" "^$THERE40; $THERE40\$" group40 noff "sed -i.bak 's/^20\$/twenty/' a b; rm -f ./*.bak"
has "S3: a group that began on the branch of its first task" "^$THERE40; $THERE40\$" group40 second
has "S3: ... one that is taken back later is seen" "^$THERE40; $BACK40\$" group40 noff "git show HEAD~1:b > b"
whole; fi

if part 41; then
echo; echo "--- 3.2: what an earlier version left open is settled once, and many at a time"
TMP="$TMP/p41"; mkdir "$TMP"
py41() { ( cd "$C/coordinator" && git pull -q --rebase origin team-state; python3 - "$@" ); raw coordinator; }   # shapes a state as an earlier version left it
# F1: tasks that the earlier version finished, without a verdict on one commit, an approval or a merge record
team u41 ../base; tq coordinator setting coordinator --key main_after --value task; sq coordinator; py41 <<'PY'
import json, os
for t in ("01", "02"):
    c = json.load(open(f"tasks/{t}.json")); c.update(status="Done", step="8 Select next work", held_by="coordinator", next="none", updated="2026-01-02 10:00 UTC", begun={}); c.pop("rules", None); json.dump(c, open(f"tasks/{t}.json", "w"), indent=2)
for f in os.listdir("journal"):   # the lines of a version that wrote no stage
    lines = [json.loads(l) for l in open(f"journal/{f}") if l.strip()]
    open(f"journal/{f}", "w").writelines(json.dumps({k: v for k, v in e.items() if not (e.get("event") == "card" and e.get("task") in ("01", "02")) or k not in ("stage", "was", "move", "n", "at")}) + "\n" for e in lines if e.get("event") != "baseline")
PY
cp -R "$TMP/u41" "$TMP/u41q"; tq coordinator baseline coordinator; raw coordinator; t coordinator due coordinator > "$TMP/o"
lacks "F1: a task that an earlier version finished is not owed to the main branch, for nobody could record it" "DUE main" cat "$TMP/o"
has "F1: ... one line names all of them and the one command" "^DUE upgrade: 2 tasks were finished before the upgrade and no record says that main holds them (01, 02).*team.py earlier coordinator --merged all --reason" cat "$TMP/o"
refused "F1: a task that is not one of them is refused" t coordinator earlier coordinator --merged 03 --reason "the owner saw it there"; refused "F1: ... and so is a word without a reason" t coordinator earlier coordinator --merged all; refused "F1: ... and another role" t builder-1 earlier builder-1 --merged all --reason "I saw it there"
has "F1: the command records them" "^Settled: 2 tasks recorded as merged into main" t coordinator earlier coordinator --merged all --reason "the owner saw them on main"; has "F1: ... the save takes the records" "^State saved" s coordinator
t coordinator due coordinator > "$TMP/o"; lacks "F1: ... and nothing is owed any more" "DUE upgrade\|DUE main" cat "$TMP/o"; has "F1: ... nothing is left" "^Nothing of an earlier version is left open" t coordinator earlier coordinator
has "F1: ... the records are whole" "the lifecycle holds" t coordinator doctor coordinator
# F1: git shows it: at the upgrade the tool writes the records by itself
code41="$TMP/code41"; git init -q --bare "$TMP/s41.git"; git init -q -b dev "$code41"; ( cd "$code41" && git config user.email t@t && git config user.name t && echo a > a && git add -A && git commit -qm a && git remote add origin "$TMP/s41.git" && git push -q origin dev dev:main ) 2>/dev/null
C="$TMP/u41q"; for R in $ROLES; do git -C "$C/$R" remote set-url origin "$C/remote.git"; done; W41="$TMP/w41"; mkdir "$W41"
( git clone -q -b dev "$TMP/s41.git" "$W41/code" && cd "$W41/code" && git config user.name t && git config user.email t@t && git fetch -q origin main:refs/remotes/origin/main; git worktree add -q --detach ../state && cd ../state && git checkout -q --orphan team-state && git rm -rfq . && ( cd "$C/coordinator" && git archive HEAD ) | tar xf - && echo coordinator > .role && git add -A && git commit -qm records ) >/dev/null 2>&1
( cd "$W41/state" && python3 team.py baseline coordinator ) > "$TMP/o" 2>&1; has "F1: where git shows that main holds the work, the upgrade records it by itself" "^2 tasks that the earlier version finished are recorded as merged into main: git shows it" cat "$TMP/o"
lacks "F1: ... and nothing is left to do" "earlier coordinator --merged" cat "$TMP/o"
# F2: questions that were answered without naming them
team q41 ../base; tq builder-1 send builder-1 --to coordinator --type question --task 01 --subject "which port does it use" --need "the number of the port"; sq builder-1; tq reviewer-1 send reviewer-1 --to coordinator --type question --task 02 --subject "is the list still right" --need "yes or no"; sq reviewer-1
tq coordinator send coordinator --to builder-1 --type info --task 01 --subject "It uses port eighty, go on"; sq coordinator; py41 <<'PY'
import json, os
for f in os.listdir("journal"):
    lines = [json.loads(l) for l in open(f"journal/{f}") if l.strip()]
    open(f"journal/{f}", "w").writelines(json.dumps(e) + "\n" for e in lines if e.get("event") != "baseline")
PY
has "F2: before the upgrade both stand as owed replies" "2" bash -c "cd '$C/coordinator' && python3 team.py due coordinator | grep -c '^DUE reply'"
tq coordinator baseline coordinator; raw coordinator; t coordinator due coordinator > "$TMP/o"; lacks "F2: at the upgrade a question that got its answer without --reply-to is closed" "which port\|DUE reply" cat "$TMP/o"
has "F2: ... and the other one stands in one line with the command for many" "^DUE upgrade: 1 questions from before the upgrade have no reply.*team.py earlier coordinator --answered all --reason" cat "$TMP/o"
tq coordinator earlier coordinator --answered all --reason "the owner says they are old"; has "F2: ... which closes it, and the save takes it" "^State saved" s coordinator; lacks "F2: ... for good" "DUE upgrade\|DUE reply" t coordinator due coordinator
tq reviewer-1 send reviewer-1 --to coordinator --type question --task 02 --subject "a new question after the upgrade" --need "yes or no"; sq reviewer-1; has "F2: a question that comes after the upgrade is owed its reply as ever" "DUE reply" t coordinator due coordinator
refused "F2: ... and no command for old ones closes it" t coordinator earlier coordinator --answered "$(t coordinator inbox coordinator | sed -n 's/.*"id": "\([^"]*reviewer-1[^"]*\)".*/\1/p' | tail -1)" --reason "it is only old"
py41 <<'PY'
import json
c = json.load(open("tasks/02.json")); c.update(status="Done", step="8 Select next work", held_by="coordinator", updated="2099-01-02 10:00 UTC"); json.dump(c, open("tasks/02.json", "w"), indent=2)
PY
lacks "F2: a question on a task that is done since asks for nothing any more" "DUE reply" t coordinator due coordinator
# F3: hundreds of lessons of an earlier version
team l41 ../base; py41 <<'PY'
import json
open("lessons.jsonl", "w").writelines(json.dumps({"time": "2026-01-02 10:00 UTC", "role": "coordinator", "task": "none", "text": f"lesson number {n} of the old days", "check": "none: a person looks"}) + "\n" for n in range(1, 325))
PY
new41() { t coordinator lesson coordinator --text "a retry sends the same order twice" --check "none: nobody can see it by machine" --scope kind:code; }
has "F3: with too many old lessons no new one is written, and the way out for many is named" "324 rules are in force.*many at once: --retire L3-L40, or --retire all --keep" new41
has "F3: a row of rules is retired in one command" "^40 rules are retired.*284 stay" t coordinator lesson coordinator --retire L3-L40,L50,L60 --reason "they are of the old days"
has "F3: ... all but the named ones" "^282 rules are retired.*2 stay: L1, L324" t coordinator lesson coordinator --retire all --keep L1,L324 --reason "they are of the old days"; has "F3: ... and the save takes it" "^State saved" s coordinator
has "F3: ... then a new one is written" "^Rule L325 written" new41; refused "F3: a rule that is not in force is refused" t coordinator lesson coordinator --retire L5 --reason "they are of the old days"
has "F3: the text of a retired rule is still in the records" "324" bash -c "grep -c 'lesson number' '$C/coordinator/lessons.jsonl' | sed 's/^[0-9]*\$/324/'"
# S12: a card that was started by an earlier version: its reviewer reads the list, which changes nothing
team s41 ../base; H41="$(python3 -c "import json; print(json.dumps(json.load(open('$C/coordinator/acceptance/01.json')), sort_keys=True))" | cksum)"
has "S12: the reviewer of a started task records that it read the list" "^Recorded: reviewer-1 has read the acceptance list of task 01.*The task has started, so the list stays as it is" t reviewer-1 list-read reviewer-1 01; has "S12: ... the save takes it" "^State saved" s reviewer-1; pull coordinator
has "S12: ... and the list is the same" "^$H41\$" bash -c "python3 -c \"import json; print(json.dumps(json.load(open('$C/coordinator/acceptance/01.json')), sort_keys=True))\" | cksum"
refused "S12: a trait is not added after the start" t reviewer-1 list-read reviewer-1 01 --traits-add once; refused "S12: ... nor is the list checked anew" t coordinator list-check coordinator 01 --result pass --evidence "read every point of it"
# S11: a team that stands because its owner stopped it
team p41 ../base; py41 <<'PY'
import glob, json
for p in glob.glob("status/*.json") + glob.glob("tasks/*.json"):
    r = json.load(open(p)); r["updated"] = "2026-01-02 10:00 UTC"; json.dump(r, open(p, "w"), indent=2)
for p in glob.glob("messages/*.json"):
    m = json.load(open(p)); m["time"] = "2026-01-02 10:00 UTC"; json.dump(m, open(p, "w"), indent=2)
PY
t coordinator cycle > "$TMP/o"; has "S11: when every chat is silent for more than a day, one line asks whether the team is stopped, with the command" "say whether the team is stopped: no role recorded anything for .*team.py pause coordinator --owner-said" cat "$TMP/o"
has "S11: ... and no line for each chat" "^1\$" bash -c "grep -c 'open the chat of' '$TMP/o'"
tq coordinator card coordinator 03 --needs none --replace-needs; tq coordinator only coordinator --tasks 03 --owner-said "only task three for now"; lacks "S11: a holder of a task that the owner left out does not hang" "^stalled" t coordinator agent-state --name builder-1
tq coordinator only coordinator --lift --owner-said "all of them again"; has "S11: ... a holder of one that is in work does" "^stalled" t coordinator agent-state --name builder-1; tq coordinator card coordinator 01 --blocked "it waits for the server"; lacks "S11: ... and one whose task is blocked does not" "^stalled" t coordinator agent-state --name builder-1
whole; fi

if part 42; then
echo; echo "--- 3.2: what a card needs is said at once, by role, and early"
TMP="$TMP/p42"; mkdir "$TMP"; export KIT_CHECKS_LOAD=0.5; code30
team n42 g30t; tq coordinator setting coordinator --key schedule --value coordinator; tq coordinator setting coordinator --key depth.deep.faults --value yes; sq coordinator
# F8: a new deep card: every step of its list and every field, to the role that owes it, when the card is written
t coordinator card coordinator 30 --title "Task 30" --goal "command 30 works" --reviewer reviewer-1 --lane 1 --holds "src/t30" --depth deep > "$TMP/o"
has "F8: whoever writes a card reads what its start still needs, by role" "^STILL NEEDED before task 30 can start: .*product-manager: what it uses from other tasks.*product-manager: an acceptance list.*team.py lacks coordinator 30" cat "$TMP/o"
tq coordinator criterion coordinator 30 --id A1 --text "command 30 prints the expected output of the day" --check "run the command" --expect "the output says so"; sq coordinator
t coordinator lacks coordinator 30 > "$TMP/o"; has "F8: one command names the check, the final word and the reading, each to its role" "a check of its acceptance list as it reads now" cat "$TMP/o"; has "F8: ... (final)" "^- product-manager: the word that its acceptance list is final" cat "$TMP/o"
has "F8: ... (reading, and the three faults with it)" "^- reviewer-1: the reading of its acceptance list by its reviewer (team.py list-read reviewer-1 30), and with it the faults that its builder plants before the report: add --fault .* three times" cat "$TMP/o"
has "F8: ... before the report: the design, its reader and the faults" "^BEFORE ITS REPORT" cat "$TMP/o"; has "F8: ... (design)" "task 30 is deep: before the code its ways to fail are written down" cat "$TMP/o"; has "F8: ... (its reader)" "^- another role: reads that design" cat "$TMP/o"; has "F8: ... (faults)" "^- reviewer-1: faults of task 30" cat "$TMP/o"
has "F8: ... and before the verdict" "^BEFORE ITS VERDICT" cat "$TMP/o"; has "F8: ... (points)" "^- reviewer-1: each acceptance point verified as passing; open: A1" cat "$TMP/o"
t coordinator card coordinator 30 --status "In progress" --held-by builder-1 > "$TMP/o"; for W in "a check of its acceptance list" "is final" "the reading of its acceptance list" "what it uses from other tasks"; do has "F8: a refused start names all of it: $W" "REFUSED Task 30 cannot start.*$W" cat "$TMP/o"; done
# F12: an agreed interface: --uses and --passes-after
tq coordinator card coordinator 31 --title "Task 31" --goal "command 31 works" --reviewer reviewer-1 --lane 1 --holds "src/t31" --provides "the price list" --uses none; tq coordinator criterion coordinator 31 --id A1 --text "command 31 prints the expected output of the day" --check "run the command" --expect "the output says so"
tq coordinator card coordinator 30 --uses "the price list" --passes-after 31 --needs none --replace-needs; lok 30; t coordinator lacks coordinator 30 > "$TMP/o"; lacks "F12: a card may use what the task provides after which it passes: an agreed interface is enough to begin" "which is not among its needs" cat "$TMP/o"
tq coordinator card coordinator 30 --passes-after none; has "F12: ... without either it is named, with both ways" "uses 'the price list' from task 31, which is not among its needs (--need-add 31=\"the price list\"; or --passes-after 31 when" t coordinator lacks coordinator 30; tq coordinator card coordinator 30 --passes-after 31
# F11: the start in one command
t coordinator card coordinator 30 --status "In progress" --held-by builder-1 > "$TMP/o" 2>&1; has "F11: a card that is given to its builder is at the builder's step, in one command" "^Card of task 30 written: 2 Confirm pickup, held by builder-1" cat "$TMP/o"; sq coordinator
t builder-1 start builder-1 30 > "$TMP/o"; has "F11: ... and the builder begins it" "^Task 30 is begun by builder-1" cat "$TMP/o"; has "F8: whoever begins a task reads what its report will need from others" "^- reviewer-1: faults of task 30" cat "$TMP/o"; sq builder-1
# S9: a refused report and a refused verdict name everything
t builder-1 finish builder-1 --task 30 --result done --subject "the report is posted" --well built --ref commit="$(g30 rev-parse dev)" > "$TMP/o"; has "S9: a refused report names all that it still needs" "^All that this report still needs, so that it is refused once:" cat "$TMP/o"
for W in "builder-1: task 30 is deep: before the code" "reviewer-1: faults of task 30" "builder-1: the quick check of task 30 on commit" "builder-1: --attacked" "builder-1: --not-attacked"; do has "S9: ... $W" "^- $W" cat "$TMP/o"; done; has "S9: ... and it stands nowhere" "| builder-1 |" card 30
team v42 g30r; for D in standard deep; do tq coordinator setting coordinator --key depth.$D.faults --value yes; done; for T in 04; do tq coordinator criterion coordinator $T --id A2 --text "command $T prints a second line for the user" --check "run the command" --expect "two lines"; done; lok 04; pull reviewer-1; tq reviewer-1 list-read reviewer-1 04 --fault "the first line is lost"; sq reviewer-1; work30 04 f4 "text 4"; V="$(g30 rev-parse t04)"
tq coordinator card coordinator 04 --status "In progress" --held-by builder-1; sq coordinator; tq builder-1 start builder-1 04; tq builder-1 checked builder-1 04 --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"; tq coordinator setting coordinator --key depth.standard.faults --value no; sq coordinator; sq builder-1; pull builder-1
tq builder-1 finish builder-1 --task 04 --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1; tq coordinator setting coordinator --key depth.standard.faults --value yes; sq coordinator; pull reviewer-1
t reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit="$V" --body V > "$TMP/o"; has "S9: a refused PASS names all that it still needs" "^All that this verdict still needs, so that it is refused once:" cat "$TMP/o"
for W in "each acceptance point verified as passing; open: A1" "no pass of the full check is recorded for task 04" "it stands on 1 fault that reviewer-1 planted"; do has "S9: ... $W" "^- reviewer-1: $W" cat "$TMP/o"; done
for P in A1 A2; do tq reviewer-1 verify reviewer-1 04 --id $P --passes yes --evidence e --commit "$V"; done; t reviewer-1 finish reviewer-1 --task 04 --result PASS --subject "every point passes" --well ran --ref commit="$V" --body V > "$TMP/o"; lacks "S9: ... what is there is not named any more" "acceptance point verified" cat "$TMP/o"
# F13: the reading of a design goes to the reviewer with the least before it
team d42 g30t; for T in 04 05; do tq coordinator card coordinator $T --depth deep; tq coordinator card coordinator $T --status "In progress" --held-by builder-1; done; sq coordinator; tq reviewer-2 status reviewer-2 --doing ready --next wait; sq reviewer-2; tq reviewer-1 status reviewer-1 --doing ready --next wait; sq reviewer-1
ways42() { printf 'the file is %s x the program ends there -> the old one stays whole\n' written renamed "read $1" > "$TMP/way$1"; t builder-1 design builder-1 "$1" --file "$TMP/way$1"; }
for T in 04 05; do tq builder-1 start builder-1 $T; done; ways42 04 > "$TMP/o1"; ways42 05 > "$TMP/o2"; sq builder-1; cat "$TMP/o1" "$TMP/o2" > "$TMP/o"
has "F13: two designs go to two readers" "^2\$" bash -c "grep -o 'reviewer-[12] reads it' '$TMP/o' | sort -u | wc -l | tr -d ' '"; R42="$(sed -n 's/.* rows. \(reviewer-[12]\) reads it.*/\1/p' "$TMP/o1")"; O42="reviewer-$([ "$R42" = reviewer-1 ] && echo 2 || echo 1)"
tq coordinator pause coordinator --roles "$R42" --owner-said "it rests for today"; sq coordinator; has "F13: a reader that is put to rest is followed by another one" "read design 1 of task 04" t "$O42" due "$O42"
whole; fi

if part 43; then
echo; echo "--- 3.2: a command opens the files it needs, and not every record again"
TMP="$TMP/p43"; mkdir "$TMP"; team k43 ../base; K43="$C/coordinator"
( cd "$K43" && python3 - <<'PY'
from team_core import STEPS, dump
for i in range(400):
    mid = "20260102T00%02d%02dZ-coordinator-%04x" % (i // 60, i % 60, i)
    dump(f"messages/{mid}.json", {"id": mid, "time": "2026-01-02 00:00 UTC", "from": "coordinator", "to": "builder-1", "type": "info", "task": "none", "step": "", "result": "", "subject": f"note {i}", "body": "", "refs": {}, "reply_to": "", "need": "", "tried": "", "needs_reply": False, "seq": 1})
    dump(f"acks/{mid}--builder-1.json", {"message": mid, "role": "builder-1", "time": "2026-01-02 00:00 UTC", "by": "ack"})
PY
find messages acks -name '*.json' -exec touch -t 202601020000 {} + )
mkdir "$TMP/hook"; cat > "$TMP/hook/sitecustomize.py" <<'PY'
import atexit, os, sys
n = [0]
sys.addaudithook(lambda e, a: n.__setitem__(0, n[0] + 1) if e == "open" and isinstance(a[0], str) and a[0].endswith((".json", ".jsonl")) else None)
atexit.register(lambda: open(os.environ["OPENED"], "a").write(f"{n[0]}\n"))
PY
opened() { : > "$TMP/n"; ( cd "$K43" && OPENED="$TMP/n" PYTHONPATH="$TMP/hook" python3 team.py "$@" > "$TMP/o" 2>&1 ); awk '{s+=$1} END {print "OPENED " s}' "$TMP/n"; }
opened next >/dev/null; has "S8: 800 records that did not change are not opened again by the next command" "^OPENED [0-9]\{1,2\}\$" opened next
has "S6: ... nor by the doctor" "^OPENED [0-9]\{1,2\}\$" opened doctor; has "S7: ... nor by a dry run" "^OPENED [0-9]\{1,2\}\$" opened status coordinator --doing x --next y --dry-run
has "S7: ... which says what it would write" "DRY RUN: nothing was written. It would write: .*status/coordinator.json" cat "$TMP/o"
print43() { ( cd "$K43" && find . -path ./.git -prune -o -path ./.kept -prune -o -path ./.trials -prune -o -path ./__pycache__ -prune -o -type f -print | sort | xargs cat | cksum; ls .trials | wc -l | tr -d ' '; git status --porcelain | grep -v "messages/\|acks/" ); }
B43="$(print43)"; for D in "card coordinator 01 --next changed --dry-run" "send coordinator --to builder-1 --type info --subject hello --dry-run" "send coordinator --to builder-1 --type nothing --subject hello --dry-run"; do t coordinator $D >/dev/null 2>&1; done
has "S7: a trial changes no record, adds no line, and leaves no folder" "^the same\$" bash -c "[ \"\$1\" = \"\$2\" ] && echo the same" _ "$B43" "$(print43)"; has "S7: ... and what a real command wrote just before is seen by the trial" "It would write: .*tasks/01.json (changed)" t coordinator card coordinator 01 --next "one more word" --dry-run
M43="$(ls "$K43/messages" | head -1)"; has "S7: a trial finds the messages, which stay where they are" "It would write: .*messages/.*(new)" t coordinator send coordinator --to builder-1 --type info --subject "see that one" --reply-to "${M43%.json}" --dry-run
# a record that changed is read from its file, however it changed
sub43() { ( cd "$K43" && python3 -c "from team_core import load; print('SUBJECT', load('$K43/messages/$M43')['subject'])" ); }
( cd "$K43" && sed 's/note 0/note X/' "messages/$M43" > .new43 && mv .new43 "messages/$M43" ); has "S8: a file that another program replaced is read again" "^SUBJECT note X\$" sub43
opened next >/dev/null; ( cd "$K43" && sed -i.bak 's/note X/note Y/' "messages/$M43" && rm "messages/$M43.bak" ); has "S8: ... also one of the same size" "^SUBJECT note Y\$" sub43
( cd "$K43" && printf 'cut off' > .kept/messages ); has "S8: a list of this computer that was cut off is not used" "^SUBJECT note Y\$" sub43; lacks "S8: ... and nothing is refused for it" "REFUSED" t coordinator next
( cd "$K43" && python3 -c "
import marshal, zlib
head, _, body = marshal.load(open('.kept/acks', 'rb')); have = marshal.loads(body)
for n in have: have[n] = (have[n][0], marshal.dumps({}))
body = marshal.dumps(have); open('.kept/acks', 'wb').write(marshal.dumps(('another version', zlib.crc32(body), body)))" ); lacks "S8: ... nor one of another version of the tool" "REFUSED\|KeyError" t coordinator next
( cd "$K43" && python3 -c "
import marshal, zlib, json
head, _, body = marshal.load(open('.kept/tasks', 'rb')) if __import__('os').path.exists('.kept/tasks') else (None, 0, b'')" ) >/dev/null 2>&1
( cd "$K43" && printf '{"task": "01"}' > tasks/01.json ); has "S8: the check of a save reads the records themselves: one changed by hand is refused" "REFUSED\|ERROR\|cannot be used" bash -c "cd '$K43' && python3 team.py check coordinator"
( cd "$K43" && git checkout -q -- tasks/01.json && rm -rf ./.kept && : > .kept ); lacks "S8: where the list cannot be written the tool reads the files" "REFUSED\|Error" t coordinator next; rm "$K43/.kept"
has "S8: git ignores what this computer keeps for itself" "^clean\$" bash -c "cd '$K43' && python3 team.py next >/dev/null; git status --porcelain | grep -q 'kept\|trials' || echo clean"
whole; fi

if part 44; then
echo; echo "--- 3.2: what is no fault is not called one"
TMP="$TMP/p44"; mkdir "$TMP"; code30; team n44 g30t; for D in standard deep; do tq coordinator setting coordinator --key depth.$D.faults --value yes; done; sq coordinator
# S10: the test tool stands in a script that the check command calls
doc44() { t coordinator doctor --code "$K30" > "$TMP/o" 2>&1; }
check44() { tq coordinator setting coordinator --key checks.quick.unit --value "$1"; tq coordinator setting coordinator --key checks.full.all --value "$1"; doc44; }
mkdir "$K30/scripts" "$K30/.claude"; printf '#!/bin/sh\nexec ./scripts/inner.sh "$@"\n' > "$K30/scripts/test.sh"; printf '#!/bin/sh\nnpx vitest run --reporter=verbose\n' > "$K30/scripts/inner.sh"; printf '{"scripts": {"test:unit": "jest --verbose", "lint": "true"}}\n' > "$K30/package.json"; printf 'check: build\n\tgo test -v ./...\nother:\n\ttrue\n' > "$K30/Makefile"
check44 "bash scripts/test.sh"; has "S10: a check command that is a script of the project: the tool that the script starts is found" "^ok .*failed tests of a run are named by the output of jest or vitest" cat "$TMP/o"
check44 "npm run test:unit"; has "S10: ... also behind a name of package.json" "^ok .*named by the output of jest or vitest" cat "$TMP/o"; check44 "make check"; has "S10: ... and behind a target of a Makefile" "^ok .*named by the output of go test" cat "$TMP/o"
check44 "npm run lint"; lacks "S10: where nothing is seen and nothing was run yet it is no fault" "^FAULT nobody can read" cat "$TMP/o"; has "S10: ... but a note that says what decides it" "^NOTE .*which test tool the check commands start is not seen.*--key checks.fails_probe" cat "$TMP/o"
# S15: records of others that are not here yet
tq builder-1 status builder-1 --doing "one more record" --next wait; sq builder-1; doc44; lacks "S15: records of the others that are not here yet are no fault: a turn and a save take them in" "^FAULT.*behind the shared copy" cat "$TMP/o"; has "S15: ... it says that nothing is to be done" "^NOTE .*not in this folder yet. Nothing is to be done" cat "$TMP/o"
# S16: the model that the owner chose
tq builder-1 model builder-1 --seen "claude-opus-9"; tq builder-1 status builder-1 --doing "still here" --next wait; sq builder-1; sq coordinator; pull coordinator; doc44
lacks "S16: a chat on another model than the recorded one is no fault of anybody" "^FAULT.*runs on" cat "$TMP/o"; has "S16: ... the note gives both ways, with the command that records the owner's choice" "^NOTE .*builder-1 runs on claude-opus-9.*--name builder-1 --model \"claude-opus-9\" (or --model any" cat "$TMP/o"
tq coordinator role coordinator --name builder-1 --model any; doc44; lacks "S16: ... and with any nobody is told of it again" "runs on claude-opus-9" cat "$TMP/o"; lacks "S16: ... nor is a person asked to switch it" "switch the chat of builder-1" t coordinator cycle
# F7: the file of --details, from the folder of the state
mkdir -p "$K30/docs"; echo "The product tells the user the price of the day. It is for people who buy." > "$K30/docs/brief.md"; mkdir -p "$TMP/w7"; cp -R "$C/coordinator" "$TMP/w7/state"; cp -R "$K30" "$TMP/w7/code"; mkdir -p "$TMP/w7/code/.claude"
( cd "$TMP/w7/state" && python3 team.py project coordinator --name "Shop" --details docs/brief.md > "$TMP/o" 2>&1; echo "DETAILS $(cat project.md)" >> "$TMP/o" ); has "F7: a file named as it lies in the code folder is found from the state folder" "^Project 'Shop' recorded" cat "$TMP/o"; has "F7: ... and its text is taken" "^DETAILS The product tells the user the price" cat "$TMP/o"
( cd "$TMP/w7/state" && python3 team.py project coordinator --name "Other" --details docs/none.md > "$TMP/o" 2>&1 ); has "F7: a file that is nowhere: the refusal names the folders where it was looked for" "^REFUSED There is no file docs/none.md. It was looked for in .*state.*code" cat "$TMP/o"; has "F7: ... and says that nothing of the command stands" "Nothing of this command is recorded" cat "$TMP/o"
whole; fi

if part 45; then
echo; echo "--- 3.2: what a day of real use reported: parts that nobody can reach, old messages, a start on reported code, plain refusals"
TMP="$TMP/p45"; mkdir "$TMP"; export KIT_CHECKS_LOAD=0.5; code30; team n45 g30t; tq coordinator setting coordinator --key schedule --value coordinator; tq coordinator role coordinator --name reviewer-2 --model opus; sq coordinator
pass45() { t reviewer-1 finish reviewer-1 --task "$1" --result "${2:-PASS}" --subject "every point was looked at" --well ran --ref commit="$(g30 rev-parse "t$1")" --attacked "a caller that hangs" --body V "${@:3}"; }
built45() { local V; V="$(g30 rev-parse "t$1")"; tq coordinator card coordinator "$1" --status "In progress" --held-by builder-1; sq coordinator; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"
  tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
  tq builder-1 finish builder-1 --task "$1" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1; tq coordinator route coordinator --all; sq coordinator
  tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes yes --evidence e --commit "$V"; }
work30 01 f01 "text of 01"; work30 02 f02 "text of 02"; work30 03 f03 "text of 03"
# A: a part that no user can reach
refused "A: a part that waits to be connected names the task that will do it" t coordinator card coordinator 01 --reach "not yet"
refused "A: ... an open one, and not itself" t coordinator card coordinator 01 --reach "not yet: 01"
has "A: ... then the card says so" "^Card of task 01 written" t coordinator card coordinator 01 --reach "not yet: 02"; refused "A: ... two that wait for each other are refused" t coordinator card coordinator 02 --reach "not yet: 01"; sq coordinator
built45 01; has "A: the part itself passes" "^Message .* written" pass45 01; sq reviewer-1; built45 02
has "A: the task that has to connect it gets no PASS while its card names no entry" "REFUSED.*task 02 has to make 01 reachable, and its card names no entry" pass45 02
has "A: ... and what a task lacks names it before" "^- coordinator: task 02 has to make 01 reachable" t coordinator lacks coordinator 02
sq reviewer-1; tq coordinator card coordinator 02 --reach "shop order --new"; sq coordinator; has "A: ... with the entry it passes" "^Message .* written" pass45 02; sq reviewer-1
pull coordinator; edit coordinator 01 '{"status": "Done", "step": "8 Select next work"}'; t coordinator cycle > "$TMP/o"; has "A: a finished part that nobody can reach stands in the cycle until the other task is Done" "^WATCH no user can reach yet what these finished tasks built: 01 (until 02)" cat "$TMP/o"
has "A: ... and the goal is not met with it" "no user can reach what tasks .*01.* built" bash -c "cd '$C/coordinator' && python3 -c \"import team, team_main; from team_core import records; from team_plan import clip; print(team_main.goal_lacks(list(records('card')), clip))\""
edit coordinator 02 '{"status": "Cancelled"}'; has "A: ... when that task is cancelled another one has to be named" "^WATCH task 01 is finished and no user can reach it: task 02, which was to connect it, is cancelled" t coordinator cycle; undo coordinator
refused "A: the setting takes its two words only" t coordinator setting coordinator --key work.reach --value perhaps
# C: a start on code that is in review
tq coordinator card coordinator 40 --title "Task 40" --goal "command 40 works" --reviewer reviewer-1 --lane 1 --holds "src/t40" --uses none --needs 04; tq coordinator criterion coordinator 40 --id A1 --text "command 40 prints the expected output of the day" --check "run the command" --expect "the output says so"; lok 40; sq coordinator; has "C: a card waits until what it needs is Done" "needs task 04 (.*, not Done)" t coordinator card coordinator 40 --status "In progress" --held-by builder-1
tq coordinator setting coordinator --key work.needs_from --value review; edit coordinator 04 '{"status": "In progress", "step": "3 Report"}'; has "C: with work.needs_from = review it still waits for code that is not reported" "needs task 04 (.*, not Done)" t coordinator card coordinator 40 --status "In progress" --held-by builder-1
edit coordinator 04 '{"status": "In review", "step": "5 Independently verify", "held_by": "reviewer-1"}'; has "C: a review status alone has no commit to build on" "no reported commit" t coordinator card coordinator 40 --status "In progress" --held-by builder-1
undo coordinator; tq coordinator setting coordinator --key work.needs_from --value review; sq coordinator; work30 04 f04 "text of 04"; built45 04
t coordinator card coordinator 40 --status "In progress" --held-by builder-1 > "$TMP/o"
has "C: ... and starts when it is in review" "^Card of task 40 written: 2 Confirm pickup, held by builder-1" cat "$TMP/o"
has "C: ... on the commit that was reported" "^Task 40 stands on reported code: branch from $(g30 rev-parse t04)" cat "$TMP/o"
has "C: ... it closes after the task it needs, not before" "^\['04'\]" bash -c "cd '$C/coordinator' && python3 -c \"import team, team_evid; from team_core import card_of; print(team_evid.waits_for(card_of('40')))\""; undo coordinator
# L: a card to build is not given to a reviewer
has "L: a reviewer is not given a card to build: the guard would refuse its push" "REFUSED reviewer-2 is a reviewer, and the guard lets a reviewer push documents and tests only" t coordinator card coordinator 05 --status "In progress" --held-by reviewer-2
# H, F: a second reader
has "H: the reading of a second reader: the refusal says how it becomes the one that counts" "REFUSED.*the coordinator names it first: team.py card coordinator 05 --reviewer reviewer-2" t reviewer-2 list-read reviewer-2 05
built45 03; V45="$(g30 rev-parse t03)"; np45() { t reviewer-2 finish reviewer-2 --task 03 --result "NOT PASS" --subject "a second reader found a defect" --well read --ref commit="$V45" --body V --defect "data: the file is emptied"; }
has "F: a second reader found a defect: the refusal says how it gives the verdict itself" "REFUSED.*team.py card coordinator 03 --reviewer reviewer-2 --held-by reviewer-2" np45; tq coordinator card coordinator 03 --reviewer reviewer-2 --held-by reviewer-2; sq coordinator
has "F: ... and after that command its NOT PASS is taken" "^Message .* written" np45; sq reviewer-2; has "F: ... and the card is with its builder" "CARD 03: In progress | 3 Report | builder-1" card 03
# E: a decision with an answer and no effect
has "E: an answer without an effect: the refusal says that a plain decision needs neither" "REFUSED.*run the same command without --answer" t coordinator decide coordinator --question "Is red right" --decision "Red is right" --reason "it is seen" --asked-by reviewer-1 --answer yes
# M: the same work given twice
tq coordinator send coordinator --to builder-1 --type assign --task none --subject "repair the join of the two" --ref pr=77; has "M: the same pull request is assigned to a second role: the open assign of the first is named" "^NOTE builder-1 has an open assign on the same pull request (77)" t coordinator send coordinator --to builder-2 --type assign --task none --subject "repair the join of these" --ref pr=77; sq coordinator
# B: old messages
pull builder-2; ( cd "$C/builder-2" && python3 - <<'PY'
import json
for n in range(14):
    kind = "question" if n == 13 else "info"
    i = f"20200101T0000{n:02d}Z-coordinator-ab{n:02d}"
    json.dump({"id": i, "time": "2020-01-01 00:00 UTC", "from": "coordinator", "to": "builder-2", "type": kind, "task": "none", "step": "", "subject": f"old word number {n}", "body": "", "need": "an answer" if n == 13 else "", "tried": "", "result": "", "refs": {}, "reply_to": ""}, open(f"messages/{i}.json", "w"))
PY
); refused "B: --before takes a day" t builder-2 ack builder-2 --before yesterday; refused "B: ... and not a message and a day at once" t builder-2 ack builder-2 x --before 2021-01-01
( cd "$C/builder-2" && python3 team.py ack builder-2 --before 2021-01-01 ) > "$TMP/o" 2>&1; has "B: every message of before a day is acknowledged in one command, and a question stays open" "^13 messages of before 2021-01-01 acknowledged. 1 stay open, because somebody waits for them: 20200101T000013Z" cat "$TMP/o"
has "B: ... what came later is untouched" "repair the join of these" bash -c "cd '$C/builder-2' && python3 team.py inbox builder-2"
whole; fi

if part 46; then
echo; echo "--- 3.2: wrong results and skipped steps"
TMP="$TMP/p46"; mkdir "$TMP"; export KIT_CHECKS_LOAD=0.5; code30; team n46 g30t; tq coordinator setting coordinator --key schedule --value coordinator; sq coordinator
work30 01 f01 "text of 01"; work30 02 f02 "text of 02"; work30 03 f03 "text of 03"; tq coordinator card coordinator 01 --status "In progress" --held-by builder-1; sq coordinator
rep46() { local V; V="$(g30 rev-parse "t$1")"; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"
  tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
  t builder-1 finish builder-1 --task "$1" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1; tq coordinator route coordinator --all; sq coordinator; }
ver46() { local V; V="$(g30 rev-parse "t$1")"; tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes yes --evidence e --commit "$V"; t reviewer-1 finish reviewer-1 --task "$1" --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V; }
rep46 01 >/dev/null
# 21: a word of the builder on another commit is no report
tq builder-1 send builder-1 --to coordinator --type info --task 01 --subject "an old try stands here" --ref commit=c0ffee1; sq builder-1
has "21: after its report the builder names another commit in a message: the PASS on the reported one is taken" "^Message .* written" ver46 01; sq reviewer-1; tq coordinator route coordinator --all; sq coordinator
V46="$(g30 rev-parse t01)"
# 4: a PASS is taken back
refused "4: a PASS is taken back with a reason" t reviewer-1 retract reviewer-1 01 --reason no
has "4: ... by its reviewer or the coordinator, and another role hears how it says no" "REFUSED.*--command review --result fail" t merger retract merger 01 --reason "a guard is red on it"
has "4: the reviewer takes back a PASS that is not merged" "^The PASS .* of task 01 is taken back" t reviewer-1 retract reviewer-1 01 --reason "a guard over all tests is red on it"; sq reviewer-1
has "4: ... the card is in review again, with its reviewer" "CARD 01: In review | 5 Independently verify | reviewer-1" card 01
has "4: ... and it cannot be merged" "REFUSED.*took the PASS back" t merger landed merger 01 --branch dev --commit "$V46" --head "$V46"
g30 checkout -q t01; echo more >> "$K30/f01"; g30 commit -qam "Task 01: more"; g30 push -q origin t01 2>/dev/null
tq builder-1 checked builder-1 01 --commit "$(g30 rev-parse t01)" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$(g30 rev-parse t01)"
has "4: ... the builder reports again" "^Message .* written" t builder-1 finish builder-1 --task 01 --result done --subject "the guard is green now" --well built --ref commit="$(g30 rev-parse t01)" --body R; sq builder-1; tq coordinator route coordinator --all; sq coordinator
has "4: ... and the reviewer gives a new PASS on it" "^Message .* written" ver46 01; sq reviewer-1; tq coordinator route coordinator --all; sq coordinator
g30 checkout -q dev; g30 merge -q --no-ff -m "merge 01" t01; g30 push -q origin dev 2>/dev/null; tq merger checked merger 01 --commit "$(g30 rev-parse dev)" --result pass --command full --minutes 2 --root "$K30" --run "$(facts30 "$(run30 "$K30" "--for merge")")"; t merger landed merger 01 --branch dev --commit "$(g30 rev-parse dev)" --head "$(g30 rev-parse t01)" --root "$K30" > "$TMP/l46" 2>&1; has "4: ... it is merged" "recorded" cat "$TMP/l46"; sq merger
has "4: ... after the merge a PASS stays, and a new task repairs" "REFUSED Task 01 is merged, so its PASS stays" t reviewer-1 retract reviewer-1 01 --reason "found after the merge of it"
# 1: the check of the documents
tq coordinator route coordinator --all; sq coordinator; edit coordinator 01 '{"rules": 1}'; ( cd "$C/coordinator" && git add -A && git commit -qm old && git push -q origin HEAD:team-state ); do_docs 01; pull coordinator; t coordinator route coordinator --all > "$TMP/o"; sq coordinator
lacks "1: a card that began under an older version does not become Done without the check of its documents" "CARD 01: Done" card 01
D46="$( cd "$K30" && g30 checkout -q -b docs01 && echo doc > "$K30/README.md" && g30 add -A && g30 commit -qm docs && g30 rev-parse HEAD )"
tq release-docs doc release-docs 01 --file README.md --state updated --commit "$D46" --root "$K30"; sq release-docs
has "1: the documents are checked before they are merged" "^The documents of task 01 are recorded as checked" t reviewer-1 docs-check reviewer-1 01 --evidence "every sentence is backed by the verdict"; sq reviewer-1
lacks "1: ... and the card waits for that merge" "CARD 01: Done" card 01
echo again >> "$K30/README.md"; g30 commit -qam docs2; tq release-docs doc release-docs 01 --file README.md --state updated --commit "$(g30 rev-parse HEAD)" --root "$K30"; sq release-docs
has "1: a document that is recorded again after the check is checked again" "^DUE documents of task 01: every one is recorded" t reviewer-1 due reviewer-1
has "1: ... and the save takes the new check" "^State saved" bash -c "cd '$C/reviewer-1' && python3 team.py docs-check reviewer-1 01 --evidence 'every sentence is backed by the verdict' >/dev/null && ./sync.sh reviewer-1 docs 2>&1"
# 1b: with the scheduler off no card moves by itself
tq coordinator card coordinator 02 --status "In progress" --held-by builder-1; sq coordinator
V="$(g30 rev-parse t02)"; tq builder-1 start builder-1 02; tq builder-1 card builder-1 02 --step "3 Report"; tq builder-1 checked builder-1 02 --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
tq builder-1 finish builder-1 --task 02 --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1
W46="$(card 02)"; ( cd "$C/coordinator" && git pull -q --rebase origin team-state && python3 - <<'PY'
import json
c = json.load(open("tasks/02.json")); c["updated"] = "2026-01-01 00:00 UTC"; json.dump(c, open("tasks/02.json", "w"), indent=2)
PY
git add -A; git commit -qm aged; git push -q origin HEAD:team-state ); pull builder-2; tq builder-2 status builder-2 --doing "nothing new" --next wait; s builder-2 > "$TMP/o" 2>&1
lacks "1: with the scheduler off the save of another role moves no card that waited too long" "LATE HOP" cat "$TMP/o"; has "1: ... it stands where it stood" "^$W46" card 02
# 5: a failure at a high load
tq merger retract merger 02 --reason "x y z"; H46="load=90|processors=8|waited=0|host=h|disk=90|commit=$V"
has "5: a time-out at a high load is no result" "REFUSED NOT A RESULT" t reviewer-1 checked reviewer-1 02 --commit "$V" --result fail --command quick --minutes 3 --root "$K30" --run "$H46|late=unit"
has "5: a test that failed by itself is a fail at any load" "^Check run of task 02 recorded: fail" t reviewer-1 checked reviewer-1 02 --commit "$V" --result fail --command quick --minutes 3 --root "$K30" --run "$H46|failed=unit"
g30 checkout -q t02; echo '{"checks": {"quick": {"a": "exit 3", "b": "true"}, "guards": {"whole": "echo G >> '"$TMP"'/guard"}, "ties": {"queries": {"paths": ["*.sql"], "run": "echo T >> '"$TMP"'/tied"}}}}' > "$TMP/c46"
k46() { ( cd "$K30" && KIT_CHECKS_LOAD=99 bash "$SRC/checks.sh" "$@" 2>&1 ); }
has "5: ... the facts of the run name the command" "|failed=a\"" k46 quick "$TMP/c46"
# 3: guards and ties
ok "3: a guard runs in every quick check" [ -s "$TMP/guard" ]; ok "3: ... a tied test does not when nothing of its kind changed" [ ! -e "$TMP/tied" ]
echo "select 1" > "$K30/q.sql"; k46 quick "$TMP/c46" > "$TMP/o"; ok "3: ... and runs when such a file changed" [ -s "$TMP/tied" ]; has "3: ... by its name" "^ok tied to queries" cat "$TMP/o"; rm "$K30/q.sql"
refused "3: a tie names its files and its command" t coordinator setting coordinator --key checks.ties --value '{"a": {"run": "x"}}'; ok "3: the setting takes a guard" t coordinator setting coordinator --key checks.guards --value '{"rules": "true"}'; undo coordinator
# 6: every run prints its facts
has "6: a command of checks.sh run prints the facts its record needs" "^RUN load .*--commit $V --result pass .*commit=$V\"" k46 run -- true
has "6: ... a red one too" "commit=$V|failed=false\"" k46 run -- false
k46 run -- false | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p' > "$TMP/f46"; has "6: ... and the record takes them as they are" "^Check run of task 02 recorded: fail" t reviewer-1 checked reviewer-1 02 --commit "$V" --result fail --command "database run" --minutes 1 --root "$K30" --run "$(cat "$TMP/f46")"; undo reviewer-1
# 7: an order that came while a run waited
KIT_GATE_DIR="$TMP/gate7" bash "$SRC/checks.sh" run -- sleep 9 >/dev/null 2>&1 & sleep 1
( cd "$K30" && KIT_GATE_DIR="$TMP/gate7" KIT_ORDER_AFTER=2 bash "$C/reviewer-1/checks.sh" run -- touch "$TMP/ran7" > "$TMP/o7" 2>&1; echo "rc=$?" >> "$TMP/o7" ) & sleep 1
tq coordinator send coordinator --to reviewer-1 --type assign --task 02 --subject "take the newer commit of task 02"; sq coordinator; wait
has "7: a run that waited hears of an order that came meanwhile" "^ORDER .*take the newer commit of task 02" cat "$TMP/o7"; ok "7: ... and does not start" [ ! -e "$TMP/ran7" ]; has "7: ... with a code that is no failure" "^rc=5" cat "$TMP/o7"
# 19: a command that only fetches, and a refusal that is asked again
has "19: fetch says that this copy holds every record" "^FETCHED: nothing new" t builder-2 fetch builder-2
echo builder-2 > "$C/builder-2/.role"; tq coordinator send coordinator --to builder-2 --type question --need "a yes" --subject "are you free now"; sq coordinator; Q46="$(ls "$C/coordinator/messages" | tail -1)"
has "19: a refusal for a record that is on the server only fetches it and is asked again" "^Message .* written" t builder-2 send builder-2 --to coordinator --type answer --reply-to "${Q46%.json}" --subject "yes I am free"; sq builder-2
# 2: a builder wakes no builder: the coordinator is named, and its own save names the other chat
C46="$C"; team w46 g30t; for R in coordinator builder-1 builder-2; do tq $R read $R; sq $R; done; tq coordinator send coordinator --to builder-1 --type question --task 01 --subject "is the list sorted" --need "a yes or a no"; sq coordinator
( cd "$C/coordinator" && git pull -q --rebase origin team-state; rm -rf wakes; git add -A; git commit -qm "nobody sent the line"; git push -q origin HEAD:team-state ) >/dev/null 2>&1   # as after ten minutes in which no chat began
tq builder-2 status builder-2 --doing "the next part" --next "report"; O46="$(s builder-2)"
has "2: a builder's save names the coordinator for the other builder" "^WAKE coordinator" printf '%s\n' "$O46"
lacks "2: ... and not the builder, whom it does not write to" "WAKE builder-1" printf '%s\n' "$O46"
tq coordinator status coordinator --doing "looking" --next "wait"; has "2: ... and the coordinator's save names that chat" "^WAKE builder-1" s coordinator
C="$C46"
# 22: a role that stopped in the middle of its own work
tq builder-2 status builder-2 --doing "part one is written" --next "part two of the page"; sq builder-2
has "22: a role that ends its turn with a next part of its own still owes it" "^DUE you said that you go on with your own work (part two of the page)" t builder-2 due builder-2
tq builder-2 status builder-2 --doing waiting --blocked "the answer of the owner" --next "part two of the page"; lacks "22: ... not when it says what it waits for" "you said that you go on" t builder-2 due builder-2
whole; fi

if part 47; then
echo; echo "--- 3.2: heavy checks on a CI machine. The code host is a stand-in: a program gh that answers from files, and a folder in place of the server"
TMP="$TMP/p47"; mkdir "$TMP"; export KIT_CHECKS_LOAD=0.5 KIT_CI_STEP=0.2; code30; team n47 g30r; unset KIT_GATE_HELD
CI="$TMP/ci"; mkdir -p "$CI/bin" "$TMP/acme"; git clone -q --bare "$TMP/g30code.git" "$TMP/acme/shop.git"; g30 remote set-url origin "$TMP/acme/shop.git"; g30 fetch -q origin
cat > "$CI/bin/gh" <<'GH'
#!/usr/bin/env python3
"""A stand-in for the code host: what it does stands in $CI_DIR/mode; every call is written down in $CI_DIR/calls."""
import base64, json, os, subprocess, sys
at, args = os.environ["CI_DIR"], sys.argv[1:]
path = args[1].split("/shop", 1)[1] if "/shop" in args[1] else args[1]
open(at + "/calls", "a").write(" ".join(args) + "\n")
mode = open(at + "/mode").read().split()
file = at + "/run.json"
run = json.load(open(file)) if os.path.exists(file) else None
if "away" in mode: sys.exit("error connecting to the code host")
if path == "": print(json.dumps({"full_name": "acme/shop"}))
elif path.endswith("/dispatches"):
    asked = json.loads(sys.stdin.read()); n = (run or {"id": 100})["id"] + 1
    sha = subprocess.run(["git", "-C", os.environ["CI_CODE"], "rev-parse", "refs/heads/" + asked["ref"]], capture_output=True, text=True).stdout.strip()
    json.dump({"id": n, "head_branch": asked["ref"], "head_sha": "f" * 40 if "other" in mode else sha, "html_url": f"https://code.example/runs/{n}", "looks": 0, "how": next((m for m in mode if m in ("green", "red", "cancelled", "timed", "lost", "silent", "wrong", "other")), "green"), "inputs": asked["inputs"]}, open(file, "w"))
elif path.endswith("/cancel"): run["stopped"] = 1; json.dump(run, open(file, "w"))
elif path.startswith("/actions/runners"): print(json.dumps({"runners": [{"labels": [{"name": "big"}]}]}))
elif path.startswith("/contents/"): print(json.dumps({"content": base64.b64encode(b"on:\n  workflow_dispatch:\n").decode()}))
elif "/logs" in path: print("2026-01-01T00:00:00.0000000Z FAILED tests/test_pay.py::test_total - assert 1 == 2")
elif run is None: print(json.dumps({"workflow_runs": []}))
else:
    run["looks"] += 1; json.dump(run, open(file, "w"))
    how = run["how"]   # a run stays what it was started as
    over = how != "silent" and how != "wrong" and run["looks"] > 3 or run.get("stopped")
    end = {"green": "success", "other": "success", "red": "failure", "cancelled": "cancelled", "timed": "timed_out", "lost": "failure", "silent": "cancelled", "wrong": "cancelled"}[how]
    run.update(status="completed" if over else "queued" if how == "silent" else "in_progress", conclusion=end if over else None)
    job = lambda i, name, c, red: {"id": i, "name": name, "status": run["status"], "conclusion": c if over else None, "runner_name": None if how == "silent" else "box-1", "labels": ["small"] if how == "wrong" else ["big"],
        "started_at": "2026-01-01T00:00:00Z", "completed_at": "2026-01-01T00:10:00Z" if over else None, "steps": [{"name": "tests", "conclusion": "failure" if red else None if how == "lost" else c}]}
    if "/jobs" in path: print(json.dumps({"jobs": [job(1, "unit", "success" if end == "failure" else end, False), job(2, "database", end, how == "red"), job(3, "sum", "skipped" if how == "red" else end, False)]}))
    elif "/workflows/" in path: print(json.dumps({"workflow_runs": [run]}))
    else: print(json.dumps(run))
GH
chmod +x "$CI/bin/gh"; export CI_DIR="$CI" CI_CODE="$TMP/acme/shop.git"; mode47() { echo "$*" > "$CI/mode"; rm -f "$CI/calls"; : > "$COUNT30"; }; mode47 green
work30 01 f01 "text of 01"; work30 02 f02 "text of 02"; V47="$(g30 rev-parse t01)"; g30 checkout -q t01
full47() { ( cd "$K30" && PATH="$CI/bin:$PATH" TMPDIR="$TMP" bash "$C/coordinator/checks.sh" full "$@" 2>&1 ) > "$TMP/o47"; echo "rc=$?" >> "$TMP/o47"; }
here47() { [ -s "$COUNT30" ] && echo ran here || echo not here; }; heads47() { git -C "$TMP/acme/shop.git" for-each-ref --format='%(refname:short)' refs/heads; }
facts47() { sed -n 's/^RUN .*--run "\(.*\)"$/\1/p' "$TMP/o47"; }; rec47() { t coordinator checked coordinator 01 --commit "$V47" --result "$1" --command full --minutes 10 --root "$K30" --run "$(facts47)"; }
tq coordinator setting coordinator --key checks.full_by --value '["coordinator", "reviewer", "merger", "qa"]'
full47; has "no setting: the full check runs on this computer as before" "^ran here" here47; has "... and asks the code host nothing" "^none" bash -c "[ -e '$CI/calls' ] && echo asked || echo none"; cp "$TMP/o47" "$TMP/local47"
refused "a machine that nobody named is no place" t coordinator ci coordinator --where ci
refused "a ceiling without a price cannot be counted" t coordinator ci coordinator --where ci --repository acme/shop --workflow heavy.yml --label big --month-most 5
has "one command sends the heavy checks to the machine" '^HEAVY CHECKS run "ci": on the CI machine alone' t coordinator ci coordinator --where ci --repository acme/shop --workflow heavy.yml --label big --month-most 5 --per-minute 0.1 --jobs 2
tq coordinator setting coordinator --key checks.ci.wait_minutes --value 1
( cd "$C/coordinator" && python3 -c "import json; c = json.load(open('config.json')); c['checks']['ci']['wait_minutes'] = 0.02; json.dump(c, open('config.json', 'w'), indent=2)" )
mode47 green; full47; has "without the owner's right nothing is pushed" "^dev t01 t02 *$" bash -c "git -C '$TMP/acme/shop.git' for-each-ref --format='%(refname:short)' refs/heads | tr '\n' ' '"
has "... the one line for a person is printed" "^  git push origin $V47:refs/heads/check/" cat "$TMP/o47"; has "... and the run is void" "^rc=5" cat "$TMP/o47"; has "... nothing ran here" "^not here" here47
refused "the right is the owner's" t coordinator ci coordinator --may-push; ok "the owner's yes is recorded" t coordinator ci coordinator --may-push --owner-said "yes, branches that begin with check"
echo x > "$K30/loose"; full47; has "a folder with files in no commit is not sent" "NOT STARTED: the CI machine gets the commit" cat "$TMP/o47"; has "... with the code of a wrong use" "^rc=2" cat "$TMP/o47"; rm "$K30/loose"
full47; has "a green run says so for each job" "^ok database 600s" cat "$TMP/o47"; has "... with the address, the machine and the commit in its facts" "|ci=[0-9]*|url=https://code.example/runs/[0-9]*|place=CI big" facts47
has "... the computer runs nothing" "^not here" here47; has "... and ends well" "^rc=0" cat "$TMP/o47"; has "... its time and what the month cost" "^TIME 30 min 0 s on box-1, 3.00; 30 minutes on the CI machine this month, 3.00 of at most 5" cat "$TMP/o47"
has "... the branch holds exactly the commit" "^$V47" bash -c "git -C '$TMP/acme/shop.git' for-each-ref --format='%(objectname) %(refname:short)' refs/heads/check"; has "... the workflow gets the number of jobs" '"jobs": "2"' cat "$CI/run.json"
has "a new machine decides nothing before a green run of the same commit here" "REFUSED This run is not recorded: the CI machine is new to this project" rec47 pass
has "... the refusal names the way on where no computer of the team can run the tests" "ask the owner to take the machine as the measure, once: team.py ci coordinator --measure" rec47 pass
B47="$C"; team m47 n47; refused "only the owner's words make a machine the measure" t coordinator ci coordinator --measure "the tests need a database that only the machine has"
ok "the owner takes the machine as the measure" t coordinator ci coordinator --measure "the tests need a database that only the machine has" --owner-said "yes, that machine decides"
has "... its first green run counts, with no run on a computer before it" "^Check run of task 01 recorded: pass" rec47 pass; has "... the doctor names it" "NOTE.*is the measure by the owner's word" env PATH="$CI/bin:$PATH" bash -c "cd '$C/coordinator' && python3 team.py doctor coordinator --code '$K30'"
team l47 n47; tq coordinator ci coordinator --measure "the tests need a database that only the machine has" --owner-said "yes"; tq coordinator ci coordinator --label other; has "... another machine is compared anew" "REFUSED This run is not recorded: the CI machine is new" rec47 pass; C="$B47"
cp "$TMP/o47" "$TMP/green47"; full47 --here; has "--here runs on this computer" "^ran here" here47; F47="$(facts47)"; tq coordinator checked coordinator 01 --commit "$V47" --result pass --command full --minutes 1 --root "$K30" --run "$(printf '%s' "$F47" | sed 's/^load=[^|]*/load=0.1/')"
cp "$TMP/green47" "$TMP/o47"; has "... with it the run of the machine is recorded" "^Check run of task 01 recorded: pass" rec47 pass
has "a result that the run did not give is refused" "REFUSED.*gave pass, not fail" rec47 fail
sed -i.bak "s/|ci=[0-9]*/|ci=999/" "$TMP/o47"; has "a run that the kit did not start is refused" "REFUSED.*no run 999 was started by the kit" rec47 pass
tq coordinator setting coordinator --key checks.ci.month_most --value 500
mode47 red; full47; has "a red run is a fail" "^rc=1" cat "$TMP/o47"; has "... it names every job, also the one that did not run" "^DID NOT RUN sum" cat "$TMP/o47"; has "... the lines of the failed test" "^FAILED tests/test_pay.py::test_total" cat "$TMP/o47"; has "... and is recorded as one" "recorded: fail" rec47 fail
mode47 cancelled; full47; has "a cancelled run is void" "^rc=5" cat "$TMP/o47"; has "... and is recorded as no result" "NOT A RESULT" rec47 void; has "... never as a fail" "REFUSED" rec47 fail
mode47 timed; full47; has "a run that timed out is void" "^NOT A RESULT: .*time limit" cat "$TMP/o47"; mode47 silent; ( cd "$C/coordinator" && python3 -c "
import json; run = json.load(open('$CI/run.json')); json.dump({'run': str(run['id'] + 1), 'url': 'u', 'branch': 'check/left', 'commit': '$V47', 'kind': 'full', 'time': '2026-01-01 00:00 UTC', 'seconds': 0, 'result': '', 'by': 'coordinator'}, open('ciruns/%s.json' % (run['id'] + 1), 'w'))
run.update(id=run['id'] + 1, head_branch='check/left', how='green', looks=0); run.pop('conclusion', None); run.pop('stopped', None); json.dump(run, open('$CI/run.json', 'w'))" ); full47
has "a command that waited and was stopped: the next one goes on with that run" "^GOING ON with the run of this commit" cat "$TMP/o47"; lacks "... and starts no second one" "dispatches" cat "$CI/calls"; has "... and gives its result" "^rc=0" cat "$TMP/o47"
mode47 lost; full47; has "a machine that went away is void, not red" "^NOT A RESULT: job database ended without a step that failed" cat "$TMP/o47"
mode47 other; full47; has "a run on another commit is void" "^NOT A RESULT: it ran on commit ffffffffffff, and ${V47:0:12} was asked for" cat "$TMP/o47"
mode47 wrong; full47; has "a run on a machine without the label is ended" "^NOT A RESULT: job unit runs on box-1, a machine without the label big" cat "$TMP/o47"; has "... by the kit, its own run" "/cancel" cat "$CI/calls"
mode47 silent; full47; has "no machine: ci gives void" "^rc=5" cat "$TMP/o47"; has "... and says so" "^NO MACHINE with the label big" cat "$TMP/o47"; has "... nothing ran here" "^not here" here47
tq coordinator ci coordinator --where ci-then-local; full47; has "no machine: ci-then-local runs on this computer" "^ran here" here47; has "... and says that it did" "^ON THIS COMPUTER: the CI machine did not take the run" cat "$TMP/o47"
mode47 away; full47; has "the code host does not answer: the same" "^ran here" here47
mode47 green; KIT_GATE_DIR="$TMP/gate47" bash "$SRC/checks.sh" run -- sleep 20 >/dev/null 2>&1 & P47=$!; sleep 1; AT=$SECONDS; KIT_GATE_DIR="$TMP/gate47" full47; ok "a run on the machine waits for no place of this computer" [ $((SECONDS - AT)) -lt 18 ]; kill "$P47" 2>/dev/null; wait "$P47" 2>/dev/null
( cd "$K30" && PATH="$CI/bin:$PATH" bash "$C/coordinator/checks.sh" quick > "$TMP/q47" 2>&1 ); lacks "the quick check stays on the computer" "CI machine" cat "$TMP/q47"
tq coordinator setting coordinator --key checks.where_database --value local; ( cd "$K30" && PATH="$CI/bin:$PATH" bash "$C/coordinator/checks.sh" run --kind database -- touch "$TMP/db47" ) >/dev/null 2>&1; ok "the setting of one kind goes before the one for all" [ -e "$TMP/db47" ]
tq coordinator setting coordinator --key checks.ci.month_most --value 5; rm -f "$CI/calls"; full47; has "at the ceiling nothing starts" "NOT STARTED: .* of at most 5" cat "$TMP/o47"; ok "... and nothing is asked of the machine" [ ! -e "$CI/calls" ]
s coordinator > "$TMP/s47" 2>&1; has "the records of the runs are saved" "^State saved" cat "$TMP/s47"; t coordinator board >/dev/null; has "the page shows the month" "minutes on the CI machine this month" cat "$C/coordinator/DASHBOARD.html"
has "a folder that is not the code is named, not counted as no branch" "REFUSED The check branches are read through the working copy" t coordinator ci coordinator --clean --root "$TMP"
mkdir -p "$K30/.claude"; g30 push -q origin t02:refs/heads/check/by-hand 2>/dev/null; N47="$(heads47 | grep -c ^check/)"; ( cd "$K30" && PATH="$CI/bin:$PATH" t coordinator ci coordinator --clean --root "$K30" ) > "$TMP/c47"; has "only branches of the kit whose run is recorded are deleted" "^DELETED check/" cat "$TMP/c47"
has "... a branch that somebody else made stays" "^check/by-hand" heads47; has "... and one whose run is not recorded yet" "not recorded yet" t coordinator ci coordinator --branches --root "$K30"
PATH="$CI/bin:$PATH" t coordinator doctor coordinator --code "$K30" > "$TMP/d47" 2>&1; has "doctor: the sign-in" "^ok .*the sign-in works for acme/shop" cat "$TMP/d47"; has "doctor: started by hand" "^ok .*heavy.yml can be started by hand" cat "$TMP/d47"; has "doctor: the label" "^ok .*the machine label big: a machine has it" cat "$TMP/d47"
has "going back is one command" '^HEAVY CHECKS run "local"' t coordinator ci coordinator --where local; mode47 green; full47; has "... the check runs here again" "^ran here" here47; ok "... and no record is lost" [ -n "$(ls "$C/coordinator/ciruns")" ]
whole; fi

if part 48; then
echo; echo "--- 3.2: the queue of the computer. What a run waits for is what it uses, and the numbers are read while it waits"
TMP="$TMP/p48"; mkdir "$TMP"; export KIT_CHECKS_LOAD=0.5 KIT_GATE_DIR="$TMP/gate" KIT_GATE_PROCS=18; unset KIT_GATE_HELD; W48="$TMP/work"; mkdir "$W48"; echo '{"checks": {"parallel": 1}}' > "$W48/c.json"
run48() { ( cd "$W48" && exec bash "$SRC/checks.sh" run "$@" ) 2>&1; }; stop48() { for P in "$@"; do kill "$P" 2>/dev/null; wait "$P" 2>/dev/null; done; }; quick48() { [ "$(sed -n 's/^waited \([0-9]*\)s.*/\1/p' "$1")" -le "$2" ]; }
run48 c.json -- sleep 30 > "$TMP/a" & A48=$!; sleep 1; run48 c.json -- touch "$W48/second" > "$TMP/b" & B48=$!; sleep 2
ok "one heavy run at a time: the second waits" [ ! -e "$W48/second" ]
echo '{"checks": {"parallel": 2}}' > "$W48/c.json"; wait "$B48"; ok "a run that waits reads the raised number by itself and starts" quick48 "$TMP/b" 12
echo '{"checks": {"parallel": 1}}' > "$W48/c.json"; run48 c.json --kind database -- sleep 25 > "$TMP/d" & D48=$!; sleep 2; has "a database run has a place of its own beside the heavy one" "for a place (at most 1 database run" cat "$TMP/d"
run48 c.json --kind database -- touch "$W48/data2" > "$TMP/e" & E48=$!; sleep 2; ok "... and one limit of its own: the second one waits" [ ! -e "$W48/data2" ]
has "... the queue names the class of each" "^PLACE data: " bash "$SRC/checks.sh" queue; stop48 "$E48" "$D48"
( cd "$W48" && KIT_GATE_DIR="$TMP/gate2" bash "$SRC/checks.sh" run c.json -- true >/dev/null 2>&1 ); cp "$TMP/gate2/took-"* "$TMP/gate/"; run48 c.json -- true > "$TMP/s"; has "a command that was short the last time does not wait behind a long one" "^SHORT: " cat "$TMP/s"; ok "... it had a place at once" quick48 "$TMP/s" 2; stop48 "$A48"
echo '{"checks": {"parallel": 1, "short_seconds": 1}}' > "$W48/c.json"; run48 --light c.json -- sleep 3 >/dev/null; run48 --light c.json -- sleep 3 > "$TMP/l"; has "a command that was called light and was long takes the place of a heavy one" "^HEAVY: this command took [34] s here the last time" cat "$TMP/l"
has "... a run that failed says nothing about its length" "^0" bash -c "cd '$W48' && bash '$SRC/checks.sh' run c.json -- false >/dev/null 2>&1; bash '$SRC/checks.sh' run c.json -- false 2>&1 | grep -c '^SHORT'"
has "a heavy run inside a short one could wait for ever: refused" "^REFUSED A heavy run inside" bash -c "cd '$W48' && KIT_GATE_HELD='short:$$' bash '$SRC/checks.sh' run c.json -- sleep 1"
code30; team q48 g30r; export KIT_MEMORY_GB=64
has "a number is suggested from the size of the computer" "^QUEUE: one heavy run at a time is allowed, and this computer (18 processors, 64 GB) carries 3: team.py setting coordinator --key checks.parallel --value 3" t coordinator cycle
has "... memory counts too" "carries 2" bash -c "cd '$C/coordinator' && KIT_MEMORY_GB=12 python3 team.py cycle"; has "... the doctor says it" "carries 3" t coordinator doctor coordinator
KIT_MEMORY_GB=64 KIT_GATE_PROCS=4 lacks "... a small computer is asked nothing" "one heavy run at a time is allowed" bash -c "cd '$C/coordinator' && KIT_GATE_PROCS=4 python3 team.py cycle"
tq coordinator setting coordinator --key checks.parallel --value 1; lacks "... and a number that was chosen is left alone" "one heavy run at a time is allowed" t coordinator cycle
echo '{"checks": {"parallel": 1, "short_seconds": 1}}' > "$W48/c.json"; run48 c.json -- sleep 30 >/dev/null & A48=$!; sleep 1; run48 c.json -- sleep 5 >/dev/null & B48=$!; sleep 1; for F in "$TMP"/gate/who-*; do echo "builder-1|run|$(($(date +%s) - 600))" > "$F"; done
has "runs wait and the computer has room: the coordinator hears it, with the command" "^QUEUE: 1 heavy run(s) wait, the longest for 10 min, and the computer has room (load 0.5 of 18 processors): team.py setting coordinator --key checks.parallel --value 2" t coordinator cycle
lacks "... at a high load nobody is told to add runs" "the computer has room" bash -c "cd '$C/coordinator' && KIT_CHECKS_LOAD=17 python3 team.py cycle"; stop48 "$B48" "$A48"; unset KIT_MEMORY_GB
whole; fi

if part 49; then
echo; echo "--- 3.2: a small change of a list, findings on the card they belong to, shared counters, the order for the documents, the speed"
team g49 base
tq product-manager criterion product-manager 02 --id A1 --text "the page lists every order" --check "open the page" --expect "ten orders stand there"; sq product-manager
whole49() { tq coordinator list-check coordinator 02 --result pass --evidence "read it against the plan"; sq coordinator; tq product-manager list-final product-manager 02 --traits "none: it only shows"; sq product-manager; pull reviewer-1; tq reviewer-1 list-read reviewer-1 02; sq reviewer-1; }
whole49; pull product-manager; tq product-manager criterion product-manager 02 --id A1 --text "the page lists every open order" --check "open the page" --expect "ten orders stand there"; sq product-manager; pull reviewer-1
has "G: after a small change one step is left, and it is the reviewer's" "^reviewer-1: .*list-read reviewer-1 02 --change" bash -c "cd '$C/reviewer-1' && python3 -c \"
import team; from team_core import load; from team_evid import list_steps
print('\n'.join(r + ': ' + t for r, t in list_steps(load('tasks/02.json'))))\""
refused "G: ... nobody else takes it" t builder-1 list-read builder-1 02 --change --evidence "it can be checked"
refused "G: ... and it says what was checked" t reviewer-1 list-read reviewer-1 02 --change
t reviewer-1 list-read reviewer-1 02 --change --evidence "the word open can be checked on the page" > "$TMP/read49"; has "G: ... the reviewer sees the difference" "^  was: the page lists every order " cat "$TMP/read49"
has "G: ... the list lacks nothing now" "^\[\]" bash -c "cd '$C/reviewer-1' && python3 -c \"
import team; from team_core import load; from team_evid import list_steps
print(list_steps(load('tasks/02.json')))\""
ok "G: ... and the record is saved" s reviewer-1; pull product-manager
for I in 2 3; do tq product-manager criterion product-manager 02 --id A$I --text "point number $I holds" --check "run it" --expect "it prints $I"; done; sq product-manager; pull reviewer-1
has "G: three points that differ from the text that went the whole way are no small change" "REFUSED The short way is not open.*more than 2 points" t reviewer-1 list-read reviewer-1 02 --change --evidence "all of it can be checked"
team f49 reported; NP=(finish reviewer-1 --task 01 --result "NOT PASS" --subject "one defect in task 01" --well ran --ref commit=c0ffee1 --body V --defect "acceptance: the sum is off by one")
tq reviewer-1 verify reviewer-1 01 --id A1 --passes no --evidence "the output is another" --commit c0ffee1
t reviewer-1 "${NP[@]}" --follow-up "02: the page has no title" --follow-up "the help text is old" --follow-up "the log is long" > "$TMP/o49"
has "16: a finding that names a card is a point on that card" "^Point F1 written on the list of task 02: the page has no title" cat "$TMP/o49"; has "16: ... it stands on the list" "the page has no title" cat "$C/reviewer-1/acceptance/02.json"
has "16: several small ones are one card" "(1) the help text is old; (2) the log is long" cat "$C/reviewer-1/tasks/01-f1.json"; ok "16: ... and no second one" [ ! -e "$C/reviewer-1/tasks/01-f2.json" ]
has "16: ... the save of the reviewer takes the point" "^State saved" s reviewer-1
team p49 passed; do_land 01; pull coordinator; tq coordinator route coordinator 01; sq coordinator; pull release-docs
has "28: the order for the documents names the merge" "Merged as: a000001 into dev" bash -c "cd '$C/release-docs' && cat messages/*.json | grep documents -A3 -B12"
has "28: ... and the verdict with its commit" "Verdict: PASS by reviewer-1 on c0ffee1" bash -c "cd '$C/release-docs' && cat messages/*.json"
has "30: one command shows the speed" "^SPEED: 0 tasks done today .* Middle minutes of each step: .*Most open tasks stand at '7 Refresh dashboard' now (1)" t coordinator pace
has "30: ... the time of each step" "^STEP 5 Independently verify: " t coordinator pace; t coordinator board >/dev/null; has "30: ... and one line on the page" "SPEED: 0 tasks done today" cat "$C/coordinator/DASHBOARD.html"; do_docs 01; pull reviewer-1; tq reviewer-1 docs-check reviewer-1 01 --evidence "every sentence is backed"; sq reviewer-1; pull coordinator; tq coordinator route coordinator 01; sq coordinator
has "30: a task that is done counts today" "^SPEED: 1 tasks done today" t coordinator pace
code30; team c49 g30r; work30 01 f01 "text of 01"; g30 checkout -q dev; printf 'title\nlast number: 7\nkeep\n' > "$K30/ids.txt"; g30 add ids.txt; g30 commit -qm ids; g30 push -q origin dev
g30 checkout -q -b cnt; printf 'title\nlast number: 8\nkeep\n' > "$K30/ids.txt"; g30 commit -qam "next number"; C49="$(g30 rev-parse HEAD)"; printf 'title\nlast number: 9\nother\n' > "$K30/ids.txt"; g30 commit -qam "more than the rule"; D49="$(g30 rev-parse HEAD)"; mkdir -p "$K30/.claude"
add49() { ( cd "$K30" && PYTHONPATH="$C/coordinator" python3 -B -c "
import sys; from team_land import added_only
from team_core import Refused
try: print(added_only({'task': '01', 'adds': ['ids.txt'], 'holds': []}, sys.argv[1]))
except Refused as why: print('REFUSED', why)" "$1" ); }
has "18: a shared counter without a rule: a changed line is refused" "^REFUSED Task 01 only adds lines to ids.txt" add49 "$C49"
tq coordinator setting coordinator --key counters.ids.txt --value "^last number: "; has "18: with the rule the line may change" "^checked at" add49 "$C49"; has "18: ... and no other one" "^REFUSED" add49 "$D49"
has "18: two tasks that both change the counter do not wait for each other" "^False True" bash -c "cd '$C/coordinator' && python3 -c \"
from team_check import clash
print(bool(clash({'holds': ['ids.txt']}, {'holds': ['ids.txt']})), bool(clash({'holds': ['a.py']}, {'holds': ['a.py']})))\""
whole; fi

if part 50; then
echo; echo "--- 3.2: the brief of a chat with many rules, refusals that name the way out, the search program of the computer"
team b50 base; tq coordinator start coordinator 01; tq coordinator card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1; tq coordinator send coordinator --to builder-1 --type question --task 01 --subject "which of the two texts" --need "one word"; sq coordinator
( cd "$C/coordinator" && python3 -c "
import json
open('lessons.jsonl', 'a').write(''.join(json.dumps({'text': f'Rule number {i}: ' + 'look at the file before you change it, and say what you saw there. ' * 9, 'class': 'any', 'as': 'text', 'by': 'coordinator', 'time': '2026-01-01 00:00 UTC'}) + '\n' for i in range(40)))
c = json.load(open('config.json')); c['project_rules'] = c.get('project_rules', []); json.dump(c, open('config.json', 'w'), indent=2)" ); cp "$C/coordinator/lessons.jsonl" "$C/builder-1/lessons.jsonl"; pull builder-1; t builder-1 brief builder-1 > "$TMP/o50"
ok "20: the brief is under 8 KB" [ "$(wc -c < "$TMP/o50")" -lt 8192 ]
has "20: ... the task and the messages stand before the rules" "^ok" python3 -c "
t = open('$TMP/o50').read(); a, b, c = t.find('Holds task'), t.find('Open messages'), t.find('Rule number')
print('ok' if 0 <= a < b and (c < 0 or b < c) else (a, b, c))"
ok "20: show is under 8 KB too" [ "$(t builder-1 show builder-1 | wc -c)" -lt 8192 ]
code30; team r50 g30r; mkdir -p "$TMP/other/.claude"; git init -q "$TMP/other"
has "25: a commit that is not in this folder: the refusal names the folder and --root" "no commit deadbeef.*--root <folder>" bash -c "cd '$C/coordinator' && python3 -c \"
from team_land import shared_lack
print(shared_lack('deadbeef1234', '$TMP/other'))\""
work30 01 f01 "text of 01"; V50="$(g30 rev-parse t01)"; tq builder-1 checked builder-1 01 --commit "$V50" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V50|load=0.1|processors=4"; sq builder-1; pull reviewer-1
has "25: the reviewer records its own run beside the builder's" "^Check run of task 01 recorded: pass" t reviewer-1 checked reviewer-1 01 --commit "$V50" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V50|load=0.1|processors=4"
tq coordinator setting coordinator --key checks.prepare --value "make packages"; sq coordinator; pull reviewer-1
has "29: a new working copy names the one line that makes it ready" "^READY it once, in its folder, .*: make packages" t reviewer-1 copy reviewer-1 01 --commit "$V50" --root "$K30"
cat > "$TMP/big50.py" <<'PY'
import subprocess, sys, time
import team_content as c
d, n = sys.argv[1], 150
g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=d, check=True, capture_output=True, text=True).stdout.strip()
def save(message, line):
    for i in range(n):
        with open(f"{d}/f{i}.py", "w") as f:
            f.write("".join(line(i, j) for j in range(150)))
    g("add", "-A"); g("commit", "-qm", message); return g("rev-parse", "HEAD")
text = lambda i, j: f"def test_{i}_{j}():\n    assert value_{i}_{j} == {j}\n"
g("init", "-q", "-b", "main"); g("commit", "-q", "--allow-empty", "-m", "base"); g("checkout", "-qb", "work"); head = save("work", text)
g("checkout", "-q", "main"); g("merge", "-q", "--no-ff", "-m", "join", head); joined = g("rev-parse", "HEAD")
tip = save("other", lambda i, j: "# gone\n" if j == 2 else text(i, j))
began = time.process_time(); said = c.fates(d, tip, {"01": (joined, head)}, {joined: "01", head: "01"})["01"][0]; took = time.process_time() - began
print("ok" if said == c.UNSURE and took < 15 else f"{said} after {took:.0f} s of work")
PY
mkdir "$TMP/big50"; has "a merge of 150 files, all changed again by one commit, is looked at in seconds: a save does not run into its time limit" "^ok$" env PYTHONPATH="$SRC" PYTHONDONTWRITEBYTECODE=1 python3 "$TMP/big50.py" "$TMP/big50"
has "24: a search program of the computer is known by the name that ps gives for it, and a program that somebody left is not one" "^False True" bash -c "sleep 20 & Q=\$!; sleep 1; cd '$C/coordinator' && python3 -c \"
import team_programs as p
said = p.indexes(\$Q); p.INDEXERS += ('sleep',)
print(said, p.indexes(\$Q))\"; kill \$Q"   # no copy of a system program: macOS stops one at once
mkdir "$TMP/ps50"; printf '#!/bin/sh\nfor P; do :; done\ncase $P in 1) echo /System/Library/Frameworks/CoreServices.framework/Support/mdworker_shared ;; 2) echo updatedb ;; *) echo /Users/me/bin/mdworker_of_mine ;; esac\n' > "$TMP/ps50/ps"; chmod +x "$TMP/ps50/ps"
has "24: ... also when ps gives the whole path, as on a Mac, and a name that only begins like it is another program" "^True True False" env PATH="$TMP/ps50:$PATH" PYTHONPATH="$SRC" PYTHONDONTWRITEBYTECODE=1 python3 -c "from team_programs import indexes; print(indexes(1), indexes(2), indexes(3))"
whole; fi

if part 51; then
echo; echo "--- 3.3: finished work that is joined before its verdict or its merge, and a page whose upload was lost"
TMP="$TMP/p51"; mkdir "$TMP"; code30; D51="$(dev30)"; mkdir "$K30/.claude"; echo .claude >> "$K30/.git/info/exclude"
r51() { pull reviewer-1; ( cd "$K30" && python3 "$C/reviewer-1/team.py" "$@" 2>&1 ); }   # in the folder of the code, as a chat works
report51() { local V="${2:-$(g30 rev-parse "t$1")}"; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"
  tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
  tq builder-1 finish builder-1 --task "$1" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1; }
judge51() { g30 checkout -q "$2"; tq reviewer-1 checked reviewer-1 "$1" --commit "$2" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$2"; tq reviewer-1 arch reviewer-1 --root "$K30" --task "$1" --commit "$2"
  tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes yes --evidence e --commit "$2"; r51 finish reviewer-1 --task "$1" --result PASS --subject "every point passes" --well ran --ref commit="$2" --attacked "a caller that hangs" --body V; sq reviewer-1; }
joined51() { g30 checkout -q -B "$1" "$D51"; shift; local X; for X in "$@"; do g30 merge -q --no-ff -m "join $X" "$X"; done; }
share51() { g30 push -q -f origin "$1" 2>/dev/null; g30 rev-parse "$1"; }
fresh51() { g30 push -q -f origin "$D51:refs/heads/dev" 2>/dev/null; g30 push -q origin --delete "$@" 2>/dev/null; g30 fetch -q --prune origin; }
team c51 g30t; tq product-manager component product-manager --name core --paths "src" --purpose "the core of the product"; sq product-manager
for T in 01 02 03; do g30 checkout -q -B t$T origin/dev; mkdir -p "$K30/src"; printf 'text %s' "$T" > "$K30/src/t$T"; g30 add -A; g30 commit -qm "Task $T"; g30 push -q -f origin t$T 2>/dev/null; report51 $T; done
joined51 hand t01; echo "a line of nobody" >> "$K30/src/t01"; g30 add -A; g30 commit -q --amend --no-edit; H51="$(share51 hand)"
has "a join in which a hand wrote a line is not the reported work" "REFUSED PASS is for the commit the builder reported.*is not the one git makes by itself" judge51 01 "$H51"
joined51 strange t01; echo x > "$K30/stray"; g30 add -A; g30 commit -qm "something else"; H51="$(share51 strange)"
has "... nor is a join with a commit that no report names" "REFUSED PASS is for the commit the builder reported.*no report names it" judge51 01 "$H51"
joined51 without t02; H51="$(share51 without)"; has "... nor is a commit that lacks the work" "REFUSED PASS is for the commit the builder reported.*does not descend from" judge51 01 "$H51"
fresh51 hand strange without; joined51 all t01 t02; J51="$(share51 all)"
g30 push -q origin --delete t01 2>/dev/null; has "a verdict on the older commit: the refusal sends the reviewer to the joined one, and asks nobody to name it" "Judge it there: verify each point on ${J51:0:12}.*Nobody has to name" judge51 01 "$(g30 rev-parse t01)"
lacks "two finished tasks on one joined commit: the PASS of the first counts there, and its builder says nothing more" "REFUSED" judge51 01 "$J51"; has "... its card goes on" "^CARD 01: In review | 6 Close" card 01
cand30 > "$TMP/o"; has "... it waits for the task that it was joined with" "LEFT OUT task 01: .*joined with task 02 .*has no PASS" cat "$TMP/o"; lacks "... and does not go back to its builder" "goes back" cat "$TMP/o"
judge51 02 "$J51" > "$TMP/o"; has "... the second one gets its PASS the same way" "^CARD 02: In review | 6 Close" card 02; team d51 c51
cand30 > "$TMP/g30cand"; has "both go into one candidate, though they change one component: each was verified with the other" "with task 01,02, one merge" cat "$TMP/g30cand"; green30 01,02 pass > /dev/null; has "... and both are merged" "Task 02 recorded as merged" cand30 --move
C="$TMP/d51"; fresh51 x; g30 checkout -q -B merged "$D51"; g30 merge -q --no-ff -m "one request" all; M51="$(g30 rev-parse HEAD)"; g30 push -q origin merged:dev 2>/dev/null; g30 fetch -q origin
g30 checkout -q "$M51"; tq merger checked merger 01,02 --commit "$M51" --result pass --command full --minutes 2 --root "$K30" --run "$(facts30 "$(run30 "$K30" "--for merge")")"; sq merger
has "one request for the joined commit, merged on the code host: the first task is recorded" "^Task 01 recorded as merged into dev" t merger landed merger 01 --branch dev --commit "$M51" --root "$K30"
has "... and the second one with the same words" "^Task 02 recorded as merged into dev" t merger landed merger 02 --branch dev --commit "$M51" --root "$K30"
# each has its own PASS; the join comes after it
fresh51 x; team e51 g30t; for T in 01 02 03; do work30 $T "f$T" "text $T"; report51 $T; done; judge51 01 "$(g30 rev-parse t01)" >/dev/null; joined51 later t01 t02; g30 checkout -q -B merged2 "$D51"; g30 merge -q --no-ff -m "one request" later; M51="$(g30 rev-parse HEAD)"; g30 push -q origin merged2:dev later 2>/dev/null; g30 fetch -q origin
g30 checkout -q "$M51"; tq merger checked merger 01,02 --commit "$M51" --result pass --command full --minutes 2 --root "$K30" --run "$(facts30 "$(run30 "$K30" "--for merge")")"; sq merger
has "a merge that brings a task without a PASS along is not recorded" "REFUSED Task 01 cannot be recorded as merged.*joined with task 02 .*has no PASS" t merger landed merger 01 --branch dev --commit "$M51" --root "$K30"
judge51 02 "$(g30 rev-parse t02)" > "$TMP/o"; has "... once each has its PASS the merge counts without another verdict, and the record says why" "^PROOF .* holds the verdict's commit .* unchanged: .*task 02" t merger landed merger 01 --branch dev --commit "$M51" --root "$K30"
has "... for the other one too" "^Task 02 recorded as merged into dev" t merger landed merger 02 --branch dev --commit "$M51" --root "$K30"
# the page
team p51 g30t; sq coordinator; tq coordinator card coordinator 03 --title "One more page"
mkdir -p "$TMP/bin51"; printf '#!/bin/sh\ncase "$*" in "push -q origin HEAD:team-state") [ "$(%s log -1 --format=%%s)" != Dashboard ] || { echo pushed >> "%s"; exit 1; } ;; esac\nexec %s "$@"\n' "$(command -v git)" "$TMP/lost51" "$(command -v git)" > "$TMP/bin51/git"; chmod +x "$TMP/bin51/git"
( cd "$C/coordinator" && PATH="$TMP/bin51:$PATH" ./sync.sh coordinator x ) > "$TMP/o" 2>&1; ok "the upload of the page was lost" [ -s "$TMP/lost51" ]; has "... the records are saved" "^State saved" cat "$TMP/o"
has "... and no changed file is left behind" "^none$" bash -c "cd '$C/coordinator' && git status --porcelain | grep . || echo none"; tq builder-1 status builder-1 --doing "a newer record" --next y; sq builder-1
ok "... so the next update goes through" bash -c "cd '$C/coordinator' && git pull -q --rebase origin team-state"
tq coordinator card coordinator 03 --title "The page again"; sq coordinator; has "... and the next save brings the page" "The page again" git -C "$C/remote.git" show team-state:DASHBOARD.html
whole; fi

if part 52; then
echo; echo "--- 3.3: the first time: no rule asks for a proof that only an earlier success could give"
TMP="$TMP/p52"; mkdir "$TMP"; code30; team f52 g30t; work30 01 f01 "text of 01"; V52="$(g30 rev-parse t01)"
tq builder-1 start builder-1 01; tq builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 01 --step "3 Report"
report52() { t builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --ref commit="$V52" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; }
lacks "a project without any run: the refusal names the check, and guesses nothing" "No check was ever green" report52
tq builder-1 checked builder-1 01 --commit "$V52" --result fail --command quick --minutes 1 --root "$K30" --run "commit=$V52|load=0.1|processors=4|failed=old"
has "a project whose checks were red from its first day: the refusal says what goes first" "REFUSED .*the quick check of task 01 .* is not recorded.*No check was ever green in this project.*one task of its own" report52
sq builder-1; has "... and so does the doctor" "NOTE.*No check was ever green in this project" t coordinator doctor coordinator
work30 01 f01 "text of 01 again"; V52="$(g30 rev-parse t01)"; tq builder-1 checked builder-1 01 --commit "$V52" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V52"
lacks "... after the first green run nobody says it any more" "No check was ever green" report52
whole; fi

if part 53; then
echo; echo "--- 3.3: many finished tasks: what is asked once for all of them"
TMP="$TMP/p53"; mkdir "$TMP"; code30; team s53 g30t; mkdir "$TMP/bin53"; REAL53="$(command -v git)"
printf '#!/bin/sh\ncase " $* " in *" fetch "*"heads/main"*) echo x >> "%s" ;; esac\nexec "%s" "$@"\n' "$TMP/asked53" "$REAL53" > "$TMP/bin53/git"; chmod +x "$TMP/bin53/git"
( cd "$C/coordinator" && PATH="$TMP/bin53:$PATH" python3 -c "
import sys; sys.path.insert(0, '.'); import subprocess, team_land, team_core
team_land.git = lambda here, *a, **k: subprocess.run(['git', '-C', '$K30', *a], capture_output=True, text=True).stdout.strip()
one = [team_land.tip_of('main') for _ in range(9)]; team_core.KEPT.asked = {k: v - 11 for k, v in team_core.KEPT.asked.items()}; team_land.tip_of('main')" ) > "$TMP/o" 2>&1
has "the tip of a branch, asked for nine tasks: the server is asked once, and again after ten seconds" "^2$" grep -c x "$TMP/asked53"
g30 checkout -q -B probe53 "$(dev30)"; mkdir -p "$K30/tests"; printf 'def test_a():\n    pass\n' > "$K30/tests/test_a.py"; g30 add -A; g30 commit -qm "with a test"; A53="$(g30 rev-parse HEAD)"; g30 rm -q tests/test_a.py; g30 commit -qm "without"; B53="$(g30 rev-parse HEAD)"
tq coordinator setting coordinator --key checks.full.all --value true; tq coordinator setting coordinator --key checks.list_probe --value "echo x >> '$TMP/ran53'; ls tests/* 2>/dev/null || echo none"
probe53() { ( cd "$C/coordinator" && python3 -c "
import sys; sys.path.insert(0, '.'); import team_tests as t; print(t.compare('$K30', '$A53', '$B53')[0])" 2>&1 ); }
has "the tests a commit holds, as the project's command lists them" "tests/test_a.py" probe53; has "... are asked once for each commit on this computer" "^2$" grep -c x "$TMP/ran53"; probe53 > "$TMP/o"
has "... and the same answer comes without the command" "tests/test_a.py" cat "$TMP/o"; has "... which did not run again" "^2$" grep -c x "$TMP/ran53"
tq coordinator setting coordinator --key checks.list_probe --value "echo x >> '$TMP/ran53'; ls tests 2>/dev/null || echo none"; probe53 > "$TMP/o"; has "... another command is asked anew" "^4$" grep -c x "$TMP/ran53"
lacks "no hook of the kit names a folder of this computer: a project that forbids such names can keep it" "/tmp/" cat "$RULES"/hooks/session-start.sh "$RULES"/hooks/lib.sh "$RULES"/hooks/turn-start.sh "$RULES"/hooks/stop-check.sh "$RULES"/hooks/pre-compact.sh
whole; fi

if part 54; then
echo; echo "--- 3.4: a task that was built on the reported code of another one brings nothing along that no reviewer accepted"
TMP="$TMP/p54"; mkdir "$TMP"; code30; BASE54="$(dev30)"
up54() { g30 checkout -q -B "t$1" "$3"; printf '%s' "$4" > "$K30/$2"; g30 add -A; g30 commit -qm "Task $1"; g30 push -q -f origin "t$1" 2>/dev/null; }   # up54 <task> <file> <built on> <text>
no54() { # no54 <task> : build, report, NOT PASS
  local V; V="$(g30 rev-parse "t$1")"; tq builder-1 start builder-1 "$1"; tq builder-1 status builder-1 --task "$1" --step "2 Confirm pickup" --doing plan --next build; tq builder-1 card builder-1 "$1" --step "3 Report"
  tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
  tq builder-1 finish builder-1 --task "$1" --result done --subject "the report is posted" --well built --ref commit="$V" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-1
  if [ -n "${2:-}" ]; then return 0; fi
  tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes no --evidence e --commit "$V"; t reviewer-1 finish reviewer-1 --task "$1" --result "NOT PASS" --subject "one defect found" --well ran --ref commit="$V" --defect "acceptance: the output is wrong" --body N; s reviewer-1; }
fix54() { # fix54 <task> : the repaired commit is reported and passes
  local V; V="$(g30 rev-parse "t$1")"; tq builder-1 checked builder-1 "$1" --commit "$V" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V"
  tq builder-1 finish builder-1 --task "$1" --result done --subject "the defect is repaired" --well built --ref commit="$V" --body R --fixed "1=repaired"; sq builder-1
  tq reviewer-1 verify reviewer-1 "$1" --id A1 --passes yes --evidence e --commit "$V"; tq reviewer-1 finish reviewer-1 --task "$1" --result PASS --subject "every point passes" --well ran --ref commit="$V" --attacked "a caller that hangs" --body V; sq reviewer-1; }
bad54() { git -C "$TMP/g30code.git" show dev:f04 2>/dev/null | grep -c "wrong"; }
told54() { python3 - "$C/coordinator" "$1" <<'PY'
import glob, json, sys
for p in sorted(glob.glob(sys.argv[1] + "/messages/*.json")):
    m = json.load(open(p))
    if m["to"] == sys.argv[2] and m["refs"].get("for") == "below":
        print("TOLD", m["task"], m["subject"])
PY
}
for HOW54 in needs passes-after; do
  team "s54$HOW54" g30t; g30 push -q -f origin "$BASE54:refs/heads/dev" 2>/dev/null; tq coordinator setting coordinator --key work.needs_from --value review; tq coordinator card coordinator 05 "--$HOW54" 04; sq coordinator
  work30 04 f04 "wrong"; no54 04 only-report; up54 05 f05 t04 "text of 05"; W54="$(g30 rev-parse t04)"
  tq builder-2 start builder-2 05; V54="$(g30 rev-parse t05)"; tq coordinator card coordinator 05 --status "In progress" --step "2 Confirm pickup" --held-by builder-2 --next build; tq coordinator send coordinator --to builder-2 --type assign --task 05 --subject "Task 05 is yours"; sq coordinator
  tq reviewer-1 verify reviewer-1 04 --id A1 --passes no --evidence e --commit "$W54"; t reviewer-1 finish reviewer-1 --task 04 --result "NOT PASS" --subject "one defect found" --well ran --ref commit="$W54" --defect "acceptance: the output is wrong" --body N > "$TMP/o"; s reviewer-1 > "$TMP/save54"
  has "$HOW54: the task below got a NOT PASS: the command says who was told" "^builder-2 was told: task 05 was built on task 04, which got a NOT PASS" cat "$TMP/o"; pull coordinator
  has "... its builder has the message" "^TOLD 05 Task 04, on which task 05 was built, got a NOT PASS" told54 builder-2; lacks "... and the save takes it" "REFUSED\|NOT SHARED" cat "$TMP/save54"
  tq builder-2 status builder-2 --task 05 --step "2 Confirm pickup" --doing plan --next build; tq builder-2 card builder-2 05 --step "3 Report"; tq builder-2 checked builder-2 05 --commit "$V54" --result pass --command quick --minutes 1 --root "$K30" --run "commit=$V54"
  tq builder-2 finish builder-2 --task 05 --result done --subject "the report is posted" --well built --ref commit="$V54" --body R --attacked "many callers" --not-attacked "a broken stream" --faults "planted=3 caught=3 chosen-by=reviewer-1"; sq builder-2
  tq reviewer-1 verify reviewer-1 05 --id A1 --passes yes --evidence e --commit "$V54"; tq reviewer-1 finish reviewer-1 --task 05 --result PASS --subject "every point passes" --well ran --ref commit="$V54" --attacked "a caller that hangs" --body V; sq reviewer-1; pull coordinator
  if [ "$HOW54" = needs ]; then   # known from the records alone; with an agreed interface git has to say it, and the folder of the records has no code beside it here
    has "... the task above has its PASS, and it waits with the coordinator" "^CARD 05: In review | 6 Close | coordinator" card 05
    has "... the coordinator hears why" "WAITS 05: it has its PASS and is not merged yet: .*task 04, which has no PASS that counts" t coordinator route coordinator --all
  fi
  cand30 > "$TMP/g30cand" 2>&1; has "... no candidate takes it" "^LEFT OUT task 05: .*task 04, which has no PASS that counts" cat "$TMP/g30cand"
  M54="$(g30 commit-tree "t05^{tree}" -p "$BASE54" -p t05 -m by-hand)"
  has "... and no merge by hand is recorded" "^REFUSED Task 05 cannot be recorded as merged: .*task 04, which has no PASS that counts" t merger landed merger 05 --branch dev --commit "$M54" --root "$K30"
  team "k54$HOW54" "s54$HOW54"
  # the repair stands on the commit that was sent back: both go together, the one below first
  up54 04 f04 t04 "right"; fix54 04; pull merger; cand30 > "$TMP/g30cand" 2>&1; has "... the repair passed: both are joined, the one below first, though the other one passed before it" "with task 04,05, one merge commit" cat "$TMP/g30cand"
  cand30 05 > "$TMP/o" 2>&1; has "... the one above alone is not joined" "^LEFT OUT task 05: it was built on task 04, which passed on .* and is merged before it or with it" cat "$TMP/o"; cand30 > "$TMP/g30cand" 2>&1; green30 04,05 pass >/dev/null
  has "... they land" "^COMPLETE: dev holds every accepted task" cand30 --move; has "... without the text that was sent back" "^0$" bad54; sq merger
  team "l54$HOW54" "s54$HOW54"; g30 push -q -f origin "$BASE54:refs/heads/dev" 2>/dev/null
  if [ "$HOW54" = needs ]; then   # the repair is a commit that does not hold the one sent back: the task above would bring that one all the same
    work30 04 f04 "right"; fix54 04; pull merger; cand30 > "$TMP/g30cand" 2>&1
    has "... a repair made anew: the task above still holds the commit that was sent back, so it goes back to its builder" "^LEFT OUT task 05: .*holds commit .* of task 04, and task 04 was accepted on .*, which is not built on that one" cat "$TMP/g30cand"
    has "... and the one below lands alone" "with task 04, one merge commit" cat "$TMP/g30cand"; sq merger; pull coordinator; has "... its card is with its builder" "^CARD 05: In progress | 3 Report | builder-2" card 05
  else
    g30 checkout -q "$W54"; g30 branch -q -f t04 "$W54"; up54 04 f04 t04 "right"; fix54 04; tq coordinator retract coordinator 04 --reason "a second look found a defect" > /dev/null; sq coordinator; pull merger
    has "... a PASS that is taken back: the builder of the task above hears it too" "^TOLD 05 .* lost its PASS" told54 builder-2
    cand30 > "$TMP/g30cand" 2>&1; has "... and it is not joined" "^LEFT OUT task 05: .*task 04, which has no PASS that counts" cat "$TMP/g30cand"
  fi
done
whole; fi

[ -z "${ATTACK_PART:-}" ] || { [ -z "$WHOLE" ] || echo "$N $FAIL $BUSY counted"; exit 0; }
echo; busy_said
echo "$N cases, $FAIL failed."
exit $((FAIL > 0))
