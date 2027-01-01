#!/usr/bin/env bash
# Test of import_plan.py and checks.sh with real runs, in a temporary folder.
# Usage: ./test_tools.sh [folder of team.py]   (default: beside this script, else ../snap/*/team-state)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; KIT="${1:+$(cd "$1" && pwd)}"
if [ -z "$KIT" ]; then
  if [ -f "$HERE/team.py" ]; then KIT="$HERE"; else for d in "$HERE"/../snap/*/team-state; do KIT="$d"; done; fi
fi
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
TMP="$(made)" && cd "$TMP" || { echo "No temporary folder could be made in ${TMPDIR:-/tmp}. Nothing was run." >&2; exit 2; }   # a command whose own folder is missing runs here, never in the folder this was started from
PATH="$(python3 "$HERE/test_outside.py" "$TMP" $$):$PATH" && export PATH || exit 2   # no test reaches a real service
unset KIT_GATE_HELD; export KIT_GATE_DIR="$TMP/.gate" KIT_GATE_FREE_MB=999999   # the queue of this run: it waits for no other program and no disk of this computer
trap 'clean "$TMP"' EXIT
N=0; FAIL=0; S="$TMP/state"
mkdir -p "$S" "$TMP/plans" "$TMP/code"
cp "$KIT"/team*.py "$KIT"/sync.sh "$KIT"/.gitignore "$S/"; cp "$HERE"/import_plan.py "$HERE"/import_read.py "$HERE"/checks.sh "$HERE"/gate.sh "$HERE"/limits.sh "$S/"
( cd "$S" && git init -q -b team-state && git add -A && git -c user.email=t@t -c user.name=t commit -qm seed )

check() { N=$((N+1)); local name="$1"; shift; if "$@" >/dev/null 2>&1; then echo "ok    $name"; else echo "FAIL  $name"; printf '%s\n' "${OUT:-}"; FAIL=$((FAIL+1)); fi; }
has()   { printf '%s\n' "$OUT" | grep -qE -- "$1"; }
hasnt() { ! has "$1"; }
stopped() { [ -s "$1" ] || return 1; case "$(ps -o stat= -p "$(cat "$1")")" in ""|Z*) return 0 ;; *) return 1 ;; esac; }   # Z: dead, not yet reaped
code()  { [ "$RC" -eq "$1" ]; }
imp()   { OUT=$(cd "$S" && python3 import_plan.py "$@" 2>&1); RC=$?; }
snapshot() { (cd "$S" && find . -path ./.git -prune -o -print | sort && find . -path ./.git -prune -o -type f -print | sort | xargs cksum); }
json()  { (cd "$S" && python3 -c "import json; d=json.load(open('$1')); assert $2, d"); }

cat > "$TMP/plans/good.json" <<'J'
[{"id": "01", "title": "Base", "goal": "base works", "files": ["src/core"], "covers": ["R1: the base"], "lane": 1,
  "reviewer": "reviewer-1", "acceptance": ["base command works", "errors are shown"]},
 {"Task": "02", "Title": "Next", "Goal": "next works", "Depends": "01", "Holds": "src/api, src/web",
  "Requirements": "R1", "Acceptance": "first; second\nthird"}]
J
before="$(snapshot)"
imp coordinator ../plans/good.json --dry-run
check "dry run exits 0 and says what it would do" eval 'code 0 && has "WOULD CREATE card 01" && has "WOULD CREATE requirement R1"'
check "dry run writes nothing" test "$before" = "$(snapshot)"
imp builder-1 ../plans/good.json
check "a builder is refused and nothing is written" eval 'code 1 && has REFUSED && [ "$before" = "$(snapshot)" ]'
imp coordinator ../plans/good.json
check "good JSON plan maps fully" eval 'code 0 && has "2 cards, 1 requirements, 0 not mapped" && hasnt "NOT MAPPED"'
check "card has the tool format" json tasks/02.json "d['needs']==['01'] and d['holds']==['src/api','src/web'] and d['status']=='Specified' and d['held_by']=='coordinator'"
check "acceptance points split on ; and lines" json acceptance/02.json "[c['text'] for c in d['criteria']]==['first','second','third'] and not d['criteria'][0]['passes']"
check "the requirement is recorded once" test "$(wc -l < "$S/requirements.jsonl")" -eq 1
OUT=$(cd "$S" && python3 team.py check coordinator 2>&1 && python3 team.py plan 2>&1 && python3 team.py history 02 2>&1); RC=$?
check "team.py accepts the imported records" code 0
OUT=$(cd "$S" && python3 team.py check product-manager 2>&1); RC=$?
check "known limit: team rules refuse new cards saved by the product manager" eval 'code 1 && has "only the coordinator creates a task card"'

cat > "$TMP/plans/bad.md" <<'M'
Some prose above the table.

| ID | Name | Goal | Status | Covers | Acceptance |
|----|------|------|--------|--------|------------|
| 03 | Third | Next  WORKS | Done | R9 | one<br>two |
| 01 | Changed | other | | | changed |
|    | No id | lost goal | | | |
| 04 | Fourth | fourth works | | R2: later | a \| b | extra cell |
M
cp "$S/tasks/01.json" "$TMP/01.before"; cp "$S/acceptance/01.json" "$TMP/a01.before"
imp coordinator ../plans/bad.md
check "unmapped rows give exit 3" code 3
check "a column the tool does not know is kept on the card as extra, not dropped" eval 'has "card 03: Third .*kept as extra: Status" && json tasks/03.json "d[\"extra\"]=={\"Status\": \"Done\"}"'
check "the last line counts tasks read, fields mapped, fields kept and lines not read" has "^4 tasks read, 16 fields mapped, 1 fields kept as extra, 3 lines not read\.$"
check "text outside the table is reported" has "NOT MAPPED line 1: not part of a table"
check "row without id is reported" has "NOT MAPPED line 7: no valid task id.*lost goal"
check "extra cell is reported" has "NOT MAPPED line 8: more cells than columns.*extra cell"
check "a requirement that is named without a text is recorded with the title of its task" has "CREATED requirement R9: Third \(text taken"
check "existing card is reported as skipped" has "SKIPPED task 01"
check "existing card and acceptance are unchanged" eval 'cmp -s "$S/tasks/01.json" "$TMP/01.before" && cmp -s "$S/acceptance/01.json" "$TMP/a01.before"'
check "duplicate goal of another card is reported" has "DUPLICATE GOAL task 03: same goal as task 02"
check "the rows that could be mapped were created" eval 'json tasks/04.json "d[\"requirements\"]==[\"R2\"]" && json acceptance/04.json "d[\"criteria\"][0][\"text\"]==\"a | b\""'

printf 'task,title,goal,depends,acceptance\n05,Five,five works,"03, 04","x\ny"\n06,Six,five works,,z\n' > "$TMP/plans/good.csv"
imp product-manager ../plans/good.csv
check "product manager imports a CSV plan" eval 'code 0 && json acceptance/05.json "len(d[\"criteria\"])==2"'
check "duplicate goal inside one file is reported" has "DUPLICATE GOAL task 06: same goal as task 05"
echo '[{' > "$TMP/plans/broken.json"
before="$(snapshot)"; imp coordinator ../plans/broken.json
check "a broken file is refused, nothing written" eval 'code 1 && has REFUSED && [ "$before" = "$(snapshot)" ]'

# A plan as the project keeps it: a folder with one file for each task, YAML, the project's own field names.
mkdir -p "$TMP/plans/folder/later"
printf -- '---\nid: T-10\ndepends: [03]\nmust_not:\n  - delete a row\n  - change the key\nundo: "revert, then migrate back"\n---\n# T-10 - Add the pager\n\nA note under the title.\n\n## Purpose\nThe list shows twenty rows on a page.\n\n## Acceptance\n- page two starts at row 21\n- an empty list shows no pager\n' > "$TMP/plans/folder/T-10.md"
printf 'title: Second thing\ngoal: >\n  the second\n  thing works\nuses: none\nsteps:\n  - name: one\n    run: it\nthis line is not yaml\n' > "$TMP/plans/folder/later/T-11.yaml"
printf '{"title": "Third", "goal": "the third thing works", "undo": {"how": "revert"}}' > "$TMP/plans/folder/T-12.json"
echo "not a task" > "$TMP/plans/folder/notes.txt"
OUT=$(cd "$S" && python3 team.py setting coordinator --key import_fields.goal --value "purpose|why" 2>&1); RC=$?
check "the project adds its own field names in one setting" code 0
imp coordinator ../plans/folder
check "a folder with one file for each task is read: markdown with front matter, YAML and JSON" eval 'code 3 && has "CREATED card T-10: Add the pager \(2 acceptance points" && has "CREATED card T-11: Second thing" && has "CREATED card T-12: Third"'
check "two fields the tool does not know are both on the card, with their values" json tasks/T-10.json "d['extra']['must_not']==['delete a row','change the key'] and d['extra']['undo']=='revert, then migrate back' and d['needs']==['03']"
check "the project's own field name was mapped, and a folded YAML text is one line" eval 'json tasks/T-10.json "d[\"goal\"].startswith(\"The list shows\")" && json tasks/T-11.json "d[\"goal\"]==\"the second thing works\" and d[\"uses\"]==[] and d[\"extra\"][\"steps\"]==[{\"name\": \"one\", \"run\": \"it\"}]"'
check "a file without an id takes it from its name; a line that cannot be read is named with file and line" eval 'has "NOT MAPPED later/T-11.yaml: line 9: not a .name: value. line" && has "^3 tasks read, [0-9]+ fields mapped, 5 fields kept as extra, 1 lines not read\.$"'
OUT=$(cd "$S" && python3 team.py history T-10 2>&1 && python3 -c "import team, team_view; from types import SimpleNamespace; team_view.SHOW_MOST = 10 ** 6; team_view.cmd_show(SimpleNamespace(role='coordinator'))" 2>&1); RC=$?   # this role holds many cards, and show prints as many as a chat can read at one look: here all of them
check "show and history print the kept fields" eval 'has "EXTRA undo: revert, then migrate back" && has "\"must_not\": \["'
printf 'tasks:\n  - id: "40"\n    title: Forty\n    needs: [03, 04]\n  - id: 41\n    title: Forty one\n' > "$TMP/plans/list.yml"
imp coordinator ../plans/list.yml --dry-run
check "a YAML list of tasks is read, and an id stays text" eval 'code 0 && has "WOULD CREATE card 40: Forty" && has "WOULD CREATE card 41"'
printf '# 50 - Fifty\n## Goal\nfifty works\n# 51 - Fifty one\n## Goal\nfifty one works\n' > "$TMP/plans/headings.md"
imp coordinator ../plans/headings.md --dry-run
check "markdown with one heading for each task is read" eval 'code 0 && has "WOULD CREATE card 50: Fifty" && has "WOULD CREATE card 51: Fifty one"'
printf 'title,goal\nNo id,nothing\n' > "$TMP/plans/noid.csv"
before="$(snapshot)"; imp coordinator ../plans/noid.csv
check "a plan in which no task id can be found is refused, nothing written" eval 'code 1 && has "REFUSED no task id was found" && [ "$before" = "$(snapshot)" ]'

# checks.sh
BASH_BIN="$(command -v bash)"; P=""
cfg() { printf '%s' "$1" > "$TMP/code/config.json"; }
chk() { local t=$SECONDS; OUT=$(cd "$TMP/code" && PATH="${P:-$PATH}" "$BASH_BIN" "$S/checks.sh" "$@" 2>&1); RC=$?; TOOK=$((SECONDS - t)); }
cfg '{"checks": {"quick": {"good": "echo fine", "also good": "true"}}}'
chk quick config.json
check "passing checks exit 0" eval 'code 0 && has "^ok good [0-9]+s$" && has "^ok also good [0-9]+s$" && hasnt fine'
cfg '{"checks": {"quick": {"bad": "for i in $(seq 1 50); do echo line$i; done; false", "good": "true"}}}'
chk quick config.json
check "a failing check exits 1 with the last 40 lines" eval 'code 1 && has "^FAILED bad [0-9]+s$" && has "^ok good" && has "^line11$" && has "^line50$" && hasnt "^line10$"'
mkdir -p "$TMP/bin"
for t in bash python3 perl cat mktemp tail sleep; do ln -s "$(command -v $t)" "$TMP/bin/$t"; done
# rm is looked up with the normal PATH, so that any protective wrapper around it keeps working.
printf '#!/bin/sh\nPATH="%s" exec rm "$@"\n' "$PATH" > "$TMP/bin/rm"; chmod +x "$TMP/bin/rm"
check "timeout is really hidden from the second PATH" eval '! PATH="$TMP/bin" "$BASH_BIN" -c "command -v timeout"'
for how in "with timeout" "without timeout"; do
  [ "$how" = "without timeout" ] && P="$TMP/bin"
  cfg "{\"checks\": {\"time_limit_seconds\": 2, \"quick\": {\"slow\": \"echo started; sleep 30 & echo \$! > $TMP/child; wait\", \"good\": \"true\"}}}"
  KIT_CHECKS_LOAD=0.5 chk quick config.json
  check "$how: a check over the 2 s limit is TIMED OUT" eval 'code 1 && has "^TIMED OUT slow [123]s$" && has "^ok good" && has "^started$" && [ $TOOK -le 5 ]'
  sleep 0.2
  check "$how: what the check started is stopped too" stopped "$TMP/child"
  cfg '{"checks": {"quick": {"a": "sleep 2", "b": "sleep 2", "c": "sleep 2"}}}'
  chk quick config.json
  check "$how: checks run at the same time" eval 'code 0 && [ $TOOK -le 4 ]'
  cfg '{"checks": {"quick": {"gone": "no-such-command-xyz", "own 124": "exit 124"}}}'
  chk quick config.json
  check "$how: a quick failure is FAILED, not TIMED OUT" eval 'code 1 && has "^FAILED gone" && has "^FAILED own 124" && hasnt "TIMED OUT"'
done
for t in mkdir rmdir ls date awk tr sed grep sort head wc ln readlink; do [ -e "$TMP/bin/$t" ] || ln -s "$(command -v $t)" "$TMP/bin/$t"; done
cfg '{"checks": {"parallel": 1, "full": {"good": "true"}}}'
KIT_CHECKS_LOAD=0.5 chk full config.json
check "without getconf the processors are still counted: the last line of a full run names the real number, not a guess of 1" eval 'code 0 && has "^RUN load 0.5 on $(getconf _NPROCESSORS_ONLN) processors"'
( cd "$TMP/bin" && mv ln ln.away ); KIT_CHECKS_LOAD=0.5 chk full config.json; ( cd "$TMP/bin" && mv ln.away ln )
check "where no queue of full checks can be kept the run says NO PLACE and runs: it never waits for ever" eval 'code 0 && has "^NO PLACE: the folder " && has "^ok good" && [ $TOOK -le 5 ]'
P=""
cfg '{"checks": {"quick": {}, "time_limit_seconds": 5}}'
chk quick config.json
check "empty mode is not_run, exit 4, never ok" eval 'code 4 && has "^not_run: no quick checks are configured$" && hasnt "^ok"'
chk full config.json
check "missing mode is not_run" eval 'code 4 && has "^not_run: no full checks"'
chk full nowhere.json
check "missing settings file is not_run" eval 'code 4 && has "^not_run"'
printf '{"checks": {"full": {"here": "true"}}}' > "$S/config.json"
chk full
check "default settings file is ../state/config.json" eval 'code 0 && has "^ok here"'
cfg '{not json'; chk quick config.json
check "a bad settings file exits 2, never ok" eval 'code 2 && hasnt "^ok"'
# the places for the whole computer, and a time-out under load
WAS="${TMPDIR:-}"; back() { if [ -n "$WAS" ]; then export TMPDIR="$WAS"; else unset TMPDIR; fi; }   # the folder of the person again: this run can remove its own only there
export TMPDIR="$TMP/places"; mkdir -p "$TMPDIR"
cfg '{"project": {"name": "Stand in"}, "checks": {"parallel": 1, "full": {"long": "sleep 3"}}}'
( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" full config.json > "$TMP/first.out" 2>&1 ) & FIRST=$!
sleep 1; chk full config.json; wait "$FIRST"
check "two full checks at once with one place: the first does not wait" eval 'grep -q "^waited [01]s for a place" "$TMP/first.out" && grep -q "^ok long" "$TMP/first.out"'
check "... the second waits for the place and prints how long" eval 'code 0 && has "^waited [2-9]s for a place \(at most 1 full check" && has "^ok long" && [ $TOOK -ge 5 ]'
check "... and the last line gives load, processors, wait and the computer for the record" has "^RUN load [0-9.]+ on [0-9]+ processors of [A-Za-z0-9.-]+, waited [2-9]s\. .*team.py checked .* --run \"load=[0-9.]+\|processors=[0-9]+\|waited=[2-9]\|host=[A-Za-z0-9.-]+\|disk=[0-9]+\|timed=no\|place=[^\"|]+\"$"
check "... and both places are given back" eval '[ -z "$(ls "$KIT_GATE_DIR" 2>/dev/null)" ]'
ln -s 99999999 "$KIT_GATE_DIR/place-heavy-1"
chk full config.json
check "a place whose run has ended is taken, not waited for" eval 'code 0 && has "^waited [01]s for a place"'
cfg '{"project": {"name": "Stand in"}, "checks": {"parallel": 2, "full": {"long": "sleep 2"}}}'
( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" full config.json > "$TMP/first.out" 2>&1 ) & FIRST=$!
sleep 1; chk full config.json; wait "$FIRST"
check "with two places two full checks run at once" eval 'code 0 && has "^waited [01]s for a place"'
cfg '{"checks": {"parallel": 1, "time_limit_seconds": 2, "full": {"slow": "sleep 30", "good": "true"}}}'
KIT_CHECKS_LOAD=999 chk full config.json
check "a time-out while the load is above the processors is NOT A RESULT, exit 5, never a failure" eval 'code 5 && has "^NOT A RESULT slow [123]s$" && has "^ok good" && has "^NOT A RESULT: load 999 on [0-9]+ processors, run it again" && hasnt "TIMED OUT" && hasnt "^FAILED"'
KIT_CHECKS_LOAD=0.5 chk full config.json
check "... the same time-out under a normal load is TIMED OUT, exit 1" eval 'code 1 && has "^TIMED OUT slow" && hasnt "NOT A RESULT"'
cfg '{"checks": {"parallel": 1, "time_limit_seconds": 2, "full": {"slow": "sleep 30", "bad": "false"}}}'
KIT_CHECKS_LOAD=999 chk full config.json
check "... and a real failure beside it stays a failure, exit 1" eval 'code 1 && has "^NOT A RESULT slow" && has "^FAILED bad"'
cfg '{"checks": {"parallel": 1, "quick": {"good": "true"}}}'
chk quick config.json
check "a quick run takes a place of its own class: it does not wait for a full check" eval 'code 0 && has "^waited [01]s for a place \(at most [0-9]+ quick check"'
back
check "no script uses what bash 3.2 cannot read, and every temporary file goes to TMPDIR" eval 'python3 "$HERE/check_safe.py" "$HERE" | grep -q "scripts, 0 faults"'
outside() { ( mkdir -p "$TMP/o" && printf '%s\n' 'set -u' 'PATH="$(python3 "$1/test_outside.py" "$2" $$):$PATH" && export PATH || exit 2' "OUT=\$($1 --version 2>&1); echo went on" > "$TMP/o/suite.sh" && "$BASH_BIN" "$TMP/o/suite.sh" "$HERE" "$TMP/o" ) 2>&1; echo "end $?"; }
check "L: a suite that would call claude, gh or codex ends at that line with an error, and the program is not reached" eval 'for W in claude gh codex; do O="$(outside $W)"; ! printf "%s\n" "$O" | grep -q "went on" && ! printf "%s\n" "$O" | grep -q "^end 0" && grep -q "^$W --version" "$TMP/o/no-outside/.called" || exit 1; done'
# What a suite says when a case did not hold: judged <age of the records in seconds> <0: more to do than processors> [patience]
judged() { ( TMP="$TMP/judged"; mkdir -p "$TMP"; FAIL=0; KIT_TEST_BORN=$(($(date +%s) - $1)); B="$2"; . "$HERE/test_busy.sh"; python3() { return "$B"; }; [ -z "${3:-}" ] || KIT_TEST_PATIENCE="$3" until_true false; fails one ": why" ); }
check "S3: a case that did not hold is a fault, on a busy computer too" eval '[ "$(judged 0 0)" = "FAIL  one: why" ] && [ "$(judged 0 1)" = "FAIL  one: why" ]'
check "S3: ... it is not judged when something did not happen in time, or the records of the test grew old, and the computer is busy" eval 'judged 0 0 1 | grep -q "^BUSY  one: could not be judged" && judged 1900 0 | grep -q "^BUSY  one: could not be judged"'
check "S3: ... the same on a computer that has nothing else to do is a fault" eval '[ "$(judged 0 1 1)" = "FAIL  one: why" ] && [ "$(judged 1900 1)" = "FAIL  one: why" ]'
check "S3: the teams of the tests get ten times every limit of the tool, and no other line is changed" eval '( TMP="$TMP/judged"; mkdir -p "$TMP"; . "$HERE/test_busy.sh"; [ "$(sed -n "s/^LIMIT_GIT=\([0-9]*\).*/\1/p" "$ROOMY")" = "$(($(sed -n "s/^LIMIT_GIT=\([0-9]*\).*/\1/p" "$HERE/limits.sh") * 10))" ] && [ "$(grep -v "^LIMIT_" "$ROOMY")" = "$(grep -v "^LIMIT_" "$HERE/limits.sh")" ] )'
# A plan as a project keeps it: an object with a list "tasks", an unknown column, a requirement that is only named.
mkdir -p "$TMP/waves"
cat > "$TMP/waves/wave-1.json" <<'EOF'
{"wave": 1, "tasks": [{"id": "W1-01", "title": "Take a payment", "goal": "A clerk can take a payment at the desk", "depends": [], "paths": ["src/pay"],
  "requirement": "RQ-7", "reviewer": "reviewer-1", "uses": "none", "acceptance": ["A payment of ten is stored and can be listed again with its amount"], "risk": "low"}]}
EOF
cat > "$TMP/waves/wave-2.json" <<'EOF'
{"tasks": [{"id": "W2-01", "title": "Refund a payment", "goal": "A clerk can refund a stored payment", "depends": ["W1-01"], "paths": ["src/refund"],
  "requirement": "RQ-7", "reviewer": "reviewer-1", "uses": "none", "acceptance": ["A refund of ten is stored and the payment shows it in the list"], "risk": "high"}]}
EOF
imp coordinator "$TMP/waves/wave-1.json" --strict
check "--strict refuses a plan with an unknown column and writes nothing" eval 'code 1 && has "REFUSED --strict" && has "risk" && [ ! -e "$S/tasks/W1-01.json" ]'
imp coordinator "$TMP/waves/wave-*.json"
check "an object with a list named tasks is read, from several files named by a pattern" eval 'has "2 tasks read" && json tasks/W1-01.json "d[\"needs\"]==[] and d[\"holds\"]==[\"src/pay\"]" && json tasks/W2-01.json "d[\"needs\"]==[\"W1-01\"]"'
check "... the unknown column is on the card" json tasks/W1-01.json 'd["extra"]=={"risk": "low"}'
check "... a requirement that a task names and nobody recorded becomes a record with the task title, marked for the product manager" eval 'has "CREATED requirement RQ-7: Take a payment \(text taken" && grep -q "\"RQ-7\"" "$S/requirements.jsonl"'
OUT=$(cd "$S" && python3 team.py plan 2>&1 | grep -v "^  task ")   # a need that may be only an order is a question to the product manager (D21), not a fault of the plan
check "... and team.py plan reports no fault for these tasks" eval 'hasnt "W1-01" && hasnt "W2-01" && hasnt "RQ-7"'
( cd "$S" && python3 team.py card coordinator W1-01 --blocked "waits for the desk" >/dev/null 2>&1 )
printf 'id,size,lane,risk\nW1-01,120,2,middle\n' > "$TMP/update.csv"
imp coordinator "$TMP/update.csv"
check "without --update a card that exists is left as it is" eval 'has "SKIPPED task W1-01" && json tasks/W1-01.json "\"size\" not in d"'
imp coordinator "$TMP/update.csv" --update
check "--update changes the named fields of a card that exists and keeps the rest" eval 'has "UPDATED card W1-01" && json tasks/W1-01.json "d[\"size\"]==\"120\" and d[\"lane\"]==\"2\" and d[\"extra\"][\"risk\"]==\"middle\" and d[\"blocked\"]==\"waits for the desk\" and d[\"status\"]==\"Specified\" and d[\"goal\"].startswith(\"A clerk\") and d[\"holds\"]==[\"src/pay\"]"'
imp coordinator "$TMP/waves/wave-1.json" "$TMP/waves/wave-2.json" --dry-run
check "several files can be named one after the other" has "2 tasks read"
# Many cards in one checked command, many requirements, the grouped plan, and the needs of the plan file.
B="$TMP/bulk"; mkdir -p "$B"; cp "$KIT"/team*.py "$KIT"/limits.sh "$HERE"/import_plan.py "$HERE"/import_read.py "$B/"
bt() { OUT=$(cd "$B" && python3 team.py "$@" 2>&1); RC=$?; }
cards_sum() { (cd "$B" && cat tasks/*.json | cksum); }
python3 - "$B" <<'PY'
import csv, sys
d = sys.argv[1]
rows = [[f"W{i:03d}", f"Title {i}", f"A clerk can do thing number {i} at the desk", f"W{i - 1:03d}" if i % 10 == 0 else ""] for i in range(1, 501)]
csv.writer(open(d + "/plan.csv", "w", newline="")).writerows([["id", "title", "goal", "depends"]] + rows)
tie = [[r[0], "R1; R2", "none", "reviewer-1"] for r in rows]
csv.writer(open(d + "/tie.csv", "w", newline="")).writerows([["task", "requirements", "uses", "reviewer"]] + tie)
bad = [list(r) for r in tie]; bad[249][1] = "R9"
csv.writer(open(d + "/bad.csv", "w", newline="")).writerows([["task", "requirements", "uses", "reviewer"]] + bad)
open(d + "/reqs.csv", "w").write("id,text\nR1,A clerk can take an order\nR2,A clerk can list the orders\nR3,\"A clerk can, with a reason, cancel an order\"\n")
open(d + "/gated.csv", "w").write("task,status\nW001,Done\n")
open(d + "/needs.json", "w").write('{"cards": [{"task": "W010", "needs": ["W009"]}, {"task": "W020", "needs": "W019"}]}')
PY
( cd "$B" && python3 import_plan.py coordinator plan.csv >/dev/null 2>&1 )
bt requirement product-manager --from reqs.csv
check "requirement --from records many requirements in one command, with one journal line" eval 'code 0 && has "3 requirements read from reqs.csv: 3 recorded" && [ "$(grep -c "\"event\": \"requirement" "$B/journal/product-manager.jsonl")" = 1 ] && [ "$(wc -l < "$B/requirements.jsonl")" -eq 3 ]'
bt requirement product-manager --from reqs.csv
check "... a second run records nothing twice" eval 'code 0 && has "0 recorded, 3 were recorded before" && [ "$(wc -l < "$B/requirements.jsonl")" -eq 3 ]'
bt plan
check "500 cards with the same fault are one line of the plan: the count, what is wrong, the first three, how many more" eval 'has "^PLAN blocker 500 tasks, each is not tied to the whole: .*: W001, W002, W003 and 497 more$" && [ "$(printf "%s\n" "$OUT" | grep -c "not tied to the whole")" = 1 ]'
check "the plan says first what blocks a start, and stays short" eval '[ "$(printf "%s\n" "$OUT" | head -1 | grep -c "^PLAN BLOCKS A START: ")" = 1 ] && [ "$(printf "%s\n" "$OUT" | wc -l)" -lt 12 ] && has "plan problems block a start"'
bt plan --all
check "plan --all names every task of a finding" eval 'has "W001, W002, W003, W004" && has ", W499, W500" && hasnt "497 more"'
bt plan --json
check "plan --json gives the findings as data: severity, text, count and every id" eval 'printf "%s" "$OUT" | python3 -c "import json, sys; d = json.load(sys.stdin); f = [x for x in d[\"findings\"] if \"not tied\" in x[\"text\"]][0]; assert (f[\"severity\"], f[\"count\"], len(f[\"ids\"]), d[\"aligned\"]) == (\"blocker\", 500, 500, False), f"'
before="$(cards_sum)"
bt cards coordinator --from bad.csv
check "cards --from: one wrong line refuses the whole file and names the line; no card is changed" eval 'code 1 && has "REFUSED bad.csv line 251: task W250 names requirement R9, which is not recorded" && has "Nothing was written" && [ "$before" = "$(cards_sum)" ] && ! grep -q "\"event\": \"cards\"" "$B/journal/coordinator.jsonl"'
bt cards coordinator --from gated.csv
check "cards --from: status, step and holder are not set for many cards at once" eval 'code 1 && has "REFUSED gated.csv line 1: the column status cannot be set for many cards" && [ "$before" = "$(cards_sum)" ]'
bt cards builder-1 --from tie.csv
check "cards --from: a builder is refused" eval 'code 1 && has REFUSED && [ "$before" = "$(cards_sum)" ]'
T0=$(python3 -c 'import time; print(time.time())'); bt cards coordinator --from tie.csv; TOOK=$(python3 -c 'import sys, time; print("%.2f" % (time.time() - float(sys.argv[1])))' "$T0")
check "cards --from: 500 cards changed from one file by one command in under 5 seconds (took ${TOOK}s)" eval 'code 0 && has "500 cards read from tie.csv: 500 changed" && python3 -c "import sys; sys.exit(float(sys.argv[1]) >= 5)" "$TOOK"'
check "... with one journal line for the whole file, and every card holds the new fields" eval '[ "$(grep -c "\"event\": \"cards\"" "$B/journal/coordinator.jsonl")" = 1 ] && [ "$(grep -c "\"event\": \"card\"" "$B/journal/coordinator.jsonl")" = 500 ] && (cd "$B" && python3 -c "import glob, json; c = [json.load(open(p)) for p in glob.glob(\"tasks/*.json\")]; assert len(c) == 500 and all(x[\"requirements\"] == [\"R1\", \"R2\"] and x[\"uses\"] == [] and x[\"reviewer\"] == \"reviewer-1\" and x[\"status\"] == \"Specified\" for x in c)")'
bt cards coordinator --from tie.csv
check "... a second run changes nothing and writes nothing" eval 'code 0 && has "0 changed" && has "Nothing was written" && [ "$(grep -c "\"event\": \"cards\"" "$B/journal/coordinator.jsonl")" = 1 ]'
bt plan
check "after the one command the 500 tasks are tied: that finding is gone" hasnt "not tied to the whole"
check "a card that names every need of its plan row is no finding" hasnt "fewer needs"
( cd "$B" && python3 team.py card coordinator W010 --needs "" --replace-needs >/dev/null && python3 team.py card coordinator W020 --needs "" --replace-needs >/dev/null ); bt plan
check "cards with fewer needs than their row of the recorded plan file are one grouped finding that names each card and the need" eval 'has "^PLAN warning 2 tasks have fewer needs on the card than in the plan file plan.csv: W010 \(the plan also names W009\), W020 \(the plan also names W019\)" && [ "$(printf "%s\n" "$OUT" | grep -c "fewer needs")" = 1 ]'
bt cards product-manager --from needs.json
check "the product manager sets the needs of many Specified cards from a JSON file, and the finding is gone" eval 'code 0 && has "2 cards read from needs.json: 2 changed \(needs\)" && (cd "$B" && python3 -c "import json; assert json.load(open(\"tasks/W020.json\"))[\"needs\"] == [\"W019\"]" && ! python3 team.py plan | grep -q "fewer needs")'
OUT=$(bash "$HERE/speed.sh" 2>&1); RC=$?
check "speed.sh: with 1,700 cards brief, cycle, due, next, plan, show, history and search each answer in under 1 second" eval 'code 0 && has "23 commands with 1700 cards, 0 over the limit"'
check "R18: speed.sh: cards of version 3.0, which do not say who built them: cycle, due, plan, brief and schedule in the same limit" eval '[ "$(printf "%s\n" "$OUT" | grep -c "^ok .* cards of version 3.0: ")" -eq 5 ]'
check "speed.sh: the save of one changed card with 3,000 messages passes its limit, asks the server at most four times, and wakes each of the two silent chats once, with no other message" eval 'has "^ok .* [234] questions to the server  save of one changed card, which wakes 2 silent chats, with 3302 messages"'
check "speed.sh: the board of 1,700 cards, 3,000 messages and their acknowledgements builds within its limit, and one build reads no file twice" eval 'has "^ok .* board: the dashboard of 1700 cards, 3000 messages" && has "^ok .* one board build reads no file twice"'
# D13, D17, D24: one computer, many roles. The queue has an order, the merger's run goes first, any heavy command takes a place, and the record holds the wait.
export TMPDIR="$TMP/places"
cfg '{"project": {"name": "Queue"}, "checks": {"parallel": 1, "full": {"long": "sleep 3"}}}'
( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" full config.json > "$TMP/q1.out" 2>&1 ) & Q1=$!
sleep 1; ( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" full config.json > "$TMP/q2.out" 2>&1 ) & Q2=$!
sleep 1; chk full config.json --for merge; wait "$Q1" "$Q2"
wait_of() { sed -n 's/^waited \([0-9]*\)s for a place.*/\1/p' "$1"; }
printf '%s\n' "$OUT" > "$TMP/q3.out"
check "D13: of two runs that wait for one place, the run for the merge (--for merge) came later and runs first" eval 'has "this run is for the merge and went to the head of the queue" && [ "$(wait_of "$TMP/q3.out")" -lt "$(wait_of "$TMP/q2.out")" ] && [ "$(wait_of "$TMP/q2.out")" -ge 5 ]'
check "D13: ... the second prints its wait, and the facts of its run for the record name it" eval 'grep -qE "^RUN .*--run \"load=[0-9.]+\|processors=[0-9]+\|waited=[5-9]\|host=" "$TMP/q2.out" && has "\|for=merge\|place=[^\"|]+\"$"'
check "D13: ... the queue is empty afterwards: no place and no waiting line is left" eval '[ -z "$(ls "$KIT_GATE_DIR" 2>/dev/null)" ]'
FACTS="$(sed -n 's/^RUN .*--run "\(.*\)"$/\1/p' "$TMP/q2.out")"
( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" run config.json -- sleep 4 > "$TMP/r1.out" 2>&1 ) & R1=$!
sleep 1; ( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" run config.json -- sh -c "echo first >> $TMP/turns" > "$TMP/r2.out" 2>&1 ) & R2=$!
sleep 1; ( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" run config.json -- sh -c "echo second >> $TMP/turns" > "$TMP/r3.out" 2>&1 ) & R3=$!; wait "$R1" "$R2" "$R3"
check "D48: of runs of one kind the one that has waited longest is first" eval '[ "$(tr "\n" " " < "$TMP/turns")" = "first second " ]'
bt checked reviewer-1 W001 --commit abc1234 --result pass --command "make check" --minutes 1 --run "$FACTS"
check "D13: the record of that run holds how long it waited and the computer it ran on" eval 'code 0 && (cd "$B" && python3 -c "
import json; r = json.load(open(\"checked/W001--reviewer-1--abc1234.json\")); assert r[\"wait_seconds\"] >= 5 and r[\"host\"] and r[\"processors\"] >= 1 and r[\"tests_timed\"] == \"no\", r")'
( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" full config.json > "$TMP/q1.out" 2>&1 ) & Q1=$!
sleep 1; chk run config.json -- ls "$KIT_GATE_DIR"; wait "$Q1"
check "D13: any heavy command takes a place in the same queue (checks.sh run -- <command>): it waits for the full check, and holds a place while it runs" eval 'code 0 && has "^waited [1-9]s for a place" && has "^place-heavy-1$" && has "^RUN ended with exit code 0 after waiting [1-9]s for a place: ls "'
chk run config.json -- sh -c "exit 7"
check "D13: ... and its own exit code is the answer" eval 'code 7 && has "^RUN ended with exit code 7"'
chk run config.json
check "D13: ... without a command it is wrong use, exit 2" code 2
cfg '{"project": {"name": "Queue"}, "checks": {"parallel": 1, "workers": 3, "full": {"count": "echo $KIT_WORKERS > workers.txt"}}}'
chk full config.json
check "D17: the workers one command may start are given to it (checks.workers, as KIT_WORKERS)" eval 'code 0 && [ "$(cat "$TMP/code/workers.txt")" = 3 ]'
cfg '{"project": {"name": "Queue"}, "checks": {"full": {"count": "echo $KIT_WORKERS > workers.txt"}, "quick": {"count": "echo $KIT_WORKERS > workers.txt"}}}'
KIT_GATE_PROCS=18 chk full config.json
check "D17: ... by default one heavy run at a time gets two thirds of the processors: 12 of 18" eval 'code 0 && has "at most 1 full check" && [ "$(cat "$TMP/code/workers.txt")" = 12 ]'
KIT_GATE_PROCS=18 chk quick config.json
check "M5: ... and the quick checks share what is left: 3 at once with 2 workers each" eval 'code 0 && has "at most 3 quick check" && [ "$(cat "$TMP/code/workers.txt")" = 2 ]'
KIT_GATE_PROCS=1 chk quick config.json
check "M5: ... on a computer with one processor each run still has one worker and one place" eval 'code 0 && has "at most 1 quick check" && [ "$(cat "$TMP/code/workers.txt")" = 1 ]'
cfg '{"project": {"name": "Queue"}, "checks": {"parallel": 1, "time_limit_seconds": 2, "full": {"slow": "sleep 30"}}}'
KIT_CHECKS_LOAD=999 chk full config.json
FACTS="$(printf '%s\n' "$OUT" | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p')"
bt checked reviewer-1 W002 --commit abc1234 --result fail --command "make check" --minutes 1 --run "$FACTS"
check "D13: a time-out under a load above the processors is NOT A RESULT, and the record refuses it as a failure" eval 'code 1 && has "^REFUSED NOT A RESULT: this run was made at load 999" && has "recorded as what it is with --result void"'
bt checked reviewer-1 W002 --commit abc1234 --result void --command "make check" --minutes 1 --run "$FACTS"
check "D24: ... it is recorded as what it is, and counts neither for nor against the task" eval 'code 0 && has "NOT A RESULT \(it counts neither for nor against the task\)" && (cd "$B" && python3 team.py checked --show W002 | grep -q "No pass is recorded")'
( cd "$B" && python3 team.py board >/dev/null 2>&1 )
check "D24: the dashboard shows each computer of the records: load, processors, longest wait, runs that were no result. From the records, never the live queue" eval '(cd "$B" && python3 -c "
import re; h = open(\"DASHBOARD.html\").read(); i = h.index(\"The computers the checks ran on\"); t = re.sub(r\"<[^>]+>\", \" \", h[i:i + 1500]); assert re.search(r\"999\\s+\\d+\\s+[5-9] s\\s+1\\s+reviewer-1\", t), t")'
# D19: commands near their limit are named before they fail; a known time-out is run once more, alone.
cfg '{"project": {"name": "Queue"}, "checks": {"parallel": 1, "time_limit_seconds": 4, "slow_fraction": 0.5, "full": {"near": "sleep 3", "fast": "true"}}}'
KIT_CHECKS_LOAD=0.5 chk full config.json
check "D19: a command that takes more than checks.slow_fraction of the limit is listed as slow, and the facts for the record name it" eval 'code 0 && has "^SLOW near: [34]s of the limit of 4s" && hasnt "^SLOW fast" && has "\|slow=near\|place=[^\"|]+\"$"'
check "D19: ... without a probe the run says that single tests are not timed" eval 'has "^TESTS NOT TIMED: " && has "\|timed=no\|"'
cfg '{"project": {"name": "Queue"}, "checks": {"parallel": 1, "time_limit_seconds": 10, "timings_probe": "printf \"t_long 7\\nt_short 0.2\\n\"", "full": {"fast": "true"}}}'
KIT_CHECKS_LOAD=0.5 chk full config.json
check "D19: with the project's probe (checks.timings_probe) each test over the fraction is listed: one at 70 % of the limit is" eval 'code 0 && has "^SLOW test t_long: 7s of the limit of 10s" && hasnt "t_short" && has "\|timed=yes\|slow=test t_long\|place=[^\"|]+\"$"'
FACTS="$(printf '%s\n' "$OUT" | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p')"
bt checked reviewer-1 W003 --commit abc1234 --result pass --command "make check" --minutes 1 --run "$FACTS"
check "D19: ... and the record lists it" eval 'code 0 && (cd "$B" && python3 -c "
import json; r = json.load(open(\"checked/W003--reviewer-1--abc1234.json\")); assert r[\"slow\"] == [\"test t_long\"] and r[\"tests_timed\"] == \"yes\", r")'
rm -f "$TMP/code/once"
cfg '{"project": {"name": "Queue"}, "checks": {"parallel": 1, "time_limit_seconds": 2, "flaky": ["wobbly"], "full": {"wobbly": "if [ -e once ]; then exit 0; fi; : > once; sleep 30", "fast": "true"}}}'
KIT_CHECKS_LOAD=0.5 chk full config.json
check "D19: a check named in checks.flaky that times out is run once more, alone; it passes then, and the run passes" eval 'code 0 && has "^RERUN wobbly: timed out with the others, run again alone: ok$" && has "^ok wobbly" && has "\|reruns=wobbly:TIMED OUT:ok\|place=[^\"|]+\"$"'
FACTS="$(printf '%s\n' "$OUT" | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p')"
bt checked reviewer-1 W004 --commit abc1234 --result pass --command "make check" --minutes 1 --run "$FACTS"
check "D19: ... the record keeps both runs and the result pass" eval 'code 0 && (cd "$B" && python3 -c "
import json; r = json.load(open(\"checked/W004--reviewer-1--abc1234.json\")); assert r[\"reruns\"] == [{\"test\": \"wobbly\", \"first\": \"TIMED OUT\", \"second\": \"ok\"}] and r[\"result\"] == \"pass\", r")'
cfg '{"project": {"name": "Queue"}, "checks": {"parallel": 1, "time_limit_seconds": 2, "flaky": ["other"], "full": {"slow": "sleep 30"}}}'
KIT_CHECKS_LOAD=0.5 chk full config.json
check "D19: ... a time-out of a check that is not listed stays a failure" eval 'code 1 && has "^TIMED OUT slow" && hasnt "^RERUN"'
# M5: one gate for the computer. Quick checks have places too, every project and every TMPDIR shares one queue, a run inside a
# run that holds a place takes no second one, and a full disk starts nothing and is no failure of a task.
most() { sort -n "$1" | awk '{ n += $2; if (n > m) m = n } END { print m + 0 }'; }   # lines "<time> 1" at a start and "<time> -1" at an end: the most at once
: > "$TMP/code/at.txt"
cfg '{"project": {"name": "Queue"}, "checks": {"light": 2, "quick": {"one": "python3 -c \"import time; print(time.time(), 1)\" >> at.txt; sleep 0.5; python3 -c \"import time; print(time.time(), -1)\" >> at.txt"}}}'
Q=""; for i in 1 2 3 4 5 6 7 8 9 10; do ( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" quick config.json >/dev/null 2>&1 ) & Q="$Q $!"; done; wait $Q
check "M5: ten quick checks started at once never run more than checks.light at a time" eval '[ "$(wc -l < "$TMP/code/at.txt" | tr -d " ")" = 20 ] && [ "$(most "$TMP/code/at.txt")" = 2 ]'
: > "$TMP/code/at.txt"; mkdir -p "$TMP/other-tmp"
cfg '{"project": {"name": "First"}, "checks": {"parallel": 1, "full": {"one": "python3 -c \"import time; print(time.time(), 1)\" >> at.txt; sleep 2; python3 -c \"import time; print(time.time(), -1)\" >> at.txt"}}}'
sed 's/First/Second/' "$TMP/code/config.json" > "$TMP/code/second.json"
( cd "$TMP/code" && "$BASH_BIN" "$S/checks.sh" full config.json >/dev/null 2>&1 ) & Q1=$!
( cd "$TMP/code" && TMPDIR="$TMP/other-tmp" "$BASH_BIN" "$S/checks.sh" full config.json >/dev/null 2>&1 ) & Q2=$!
chk full second.json; wait "$Q1" "$Q2"
check "M5: two projects, and a chat with another TMPDIR, share one queue: three full checks with one place never overlap" eval 'code 0 && [ "$(wc -l < "$TMP/code/at.txt" | tr -d " ")" = 6 ] && [ "$(most "$TMP/code/at.txt")" = 1 ]'
cfg '{"checks": {"parallel": 1, "light": 1, "time_limit_seconds": 5, "full": {"good": "true"}, "quick": {"fine": "true"}}}'
timed() { python3 -c 'import os, signal, subprocess, sys
p = subprocess.Popen(sys.argv[2:], start_new_session=True)
try: sys.exit(p.wait(timeout=int(sys.argv[1])))
except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); sys.exit(99)' "$@"; }
OUT="$(cd "$TMP/code" && timed 20 "$BASH_BIN" "$S/checks.sh" run config.json -- "$BASH_BIN" "$S/checks.sh" full config.json 2>&1)"; RC=$?
check "M5: a full check inside a heavy run, with one place, ends: it runs in the place of the outer run" eval 'code 0 && has "^ok good" && has "it runs inside the heavy run that holds one"'
OUT="$(cd "$TMP/code" && timed 20 "$BASH_BIN" "$S/checks.sh" run config.json -- "$BASH_BIN" "$S/checks.sh" quick config.json 2>&1)"; RC=$?
check "M5: ... and so does a quick check inside a heavy run" eval 'code 0 && has "^ok fine"'
OUT="$(cd "$TMP/code" && timed 20 "$BASH_BIN" "$S/checks.sh" run --light config.json -- "$BASH_BIN" "$S/checks.sh" full config.json 2>&1)"; RC=$?
check "M5: a heavy run inside a light one is refused with exit 2 and the right command" eval 'code 2 && has "checks.sh run -- <command>" && hasnt "^ok good"'
KIT_GATE_HELD="heavy:99999999.1" chk quick config.json
check "M5: the word of a run that has ended opens nothing: the run takes a place of its own" eval 'code 0 && has "^waited [01]s for a place \(at most 1 quick"'
( cd "$TMP/code" && exec sleep 60 ) & ALIVE=$!; mkdir -p "$KIT_GATE_DIR"; ln -s "$ALIVE.1" "$KIT_GATE_DIR/place-heavy-1"
OUT="$(cd "$TMP/code" && timed 20 "$BASH_BIN" "$S/checks.sh" full config.json 2>&1)"; RC=$?
check "M5: a place whose process id belongs to another program now (another start time) is free" eval 'code 0 && has "^waited [01]s for a place"'
kill "$ALIVE" 2>/dev/null; wait "$ALIVE" 2>/dev/null
# Another run takes the last place after this one has counted the places and before it links its own: the count is wrong once.
cat > "$TMP/race.sh" <<'RACE'
set -u; . "$1/gate.sh"; GATE_PLACES=1; eval "$(declare -f gate_taken | sed '1s/gate_taken/counted/')"
gate_taken() { counted "$1"; [ -e "$KIT_GATE_DIR/raced" ] || { : > "$KIT_GATE_DIR/raced"; ln -s "$(gate_run "$PPID")" "$KIT_GATE_DIR/place-heavy-1"; }; }
( sleep 3; rm -f "$KIT_GATE_DIR/place-heavy-1" ) & gate_enter heavy; gate_leave; wait
RACE
OUT="$(KIT_GATE_DIR="$TMP/.race" timed 20 "$BASH_BIN" "$TMP/race.sh" "$S" 2>&1)"; RC=$?
check "M5: a run that loses the last place to another at that very moment waits for it, and never takes one above the limit" eval 'code 0 && has "^waited [2-6]s for a place"'
rm -f "$TMP/code/started"; cfg '{"checks": {"full": {"mark": "touch started"}, "quick": {"mark": "touch started"}}}'
for MODE in full quick; do KIT_GATE_FREE_MB=100 chk "$MODE" config.json
  check "M5: under the floor of free disk a $MODE check starts nothing and says so, exit 5" eval 'code 5 && has "^DISK 0 GB free, the floor is [0-9]+: nothing starts" && [ ! -e "$TMP/code/started" ]'; done
KIT_GATE_FREE_MB=100 chk run config.json -- touch started
check "M5: ... nor does any other heavy command" eval 'code 5 && [ ! -e "$TMP/code/started" ]'
# A stand-in for df: the free space is what the file "free" says, so a command can fill the disk while it runs.
mkdir -p "$TMP/bin"; printf '#!/usr/bin/env bash\necho "Filesystem 1024-blocks Used Available Capacity Mounted"; echo "disk 100000000 1 $(cat "%s/free") 1%% /"\n' "$TMP" > "$TMP/bin/df"; chmod +x "$TMP/bin/df"
fills() { echo 90000000 > "$TMP/free"; OUT="$(cd "$TMP/code" && unset KIT_GATE_FREE_MB && PATH="$TMP/bin:$PATH" timed 20 "$BASH_BIN" "$S/checks.sh" run config.json -- bash -c "echo $1 > '$TMP/free'; exit $2" 2>&1)"; RC=$?; }
fills 1000 1; check "M5: a command of run -- that fails while the free space fell under the floor is NOT A RESULT, exit 5" eval 'code 5 && has "^NOT A RESULT: the disk was full .the free space at its end was under the floor" && hasnt "^RUN ended"'
fills 1000 0; check "M5: ... one that passes there has passed" eval 'code 0 && has "^RUN ended with exit code 0"'
fills 90000000 3; check "M5: ... and one that fails with room on the disk has failed, with its own exit code" eval 'code 3 && has "^RUN ended with exit code 3"'
cfg '{"disk_floor_gb": 0, "checks": {"full": {"mark": "touch started"}}}'; KIT_GATE_FREE_MB=100 chk full config.json
check "M5: ... with disk_floor_gb = 0 the floor is off" eval 'code 0 && [ -e "$TMP/code/started" ]'
cfg '{"disk_floor_gb": 0, "checks": {"full": {"full disk": "echo expected: No space left on device; exit 1", "good": "true"}}}'; KIT_CHECKS_LOAD=0.5 chk full config.json
check "14: a test that prints the words of a full disk has failed, while there is room: the space is measured" eval 'code 1 && has "^FAILED full disk" && hasnt "NOT A RESULT"'
cfg '{"disk_floor_gb": 0, "checks": {"full": {"full disk": "sleep 1; exit 1", "good": "true"}}}'; KIT_GATE_FREE_MB=3 KIT_CHECKS_LOAD=0.5 chk full config.json
check "M5: a command that fails because no space is left is NOT A RESULT, exit 5, and the facts say so" eval 'code 5 && has "^NOT A RESULT full disk" && has "^NOT A RESULT: the disk was full" && has "\|disk=[0-9]+\|timed=no\|void=disk\|place=[^\"|]+\"$"'
FACTS="$(printf '%s\n' "$OUT" | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p')"
bt checked reviewer-1 W005 --commit abc1234 --result fail --command "make check" --minutes 1 --run "$FACTS"
check "M5: ... it is refused as a failure" eval 'code 1 && has "^REFUSED NOT A RESULT: the disk was full" && has "with --result void"'
bt checked reviewer-1 W005 --commit abc1234 --result void --command "make check" --minutes 1 --run "$FACTS"
check "M5: ... and recorded as what it is" eval 'code 0 && has "NOT A RESULT"'
bt brief reviewer-1; check "M5: the brief of every role names the free disk, and is quiet while there is room" eval 'has "^Disk: [0-9]+ GB free$" && hasnt "^DISK"'
OUT="$(cd "$B" && KIT_GATE_FREE_MB=100 python3 team.py brief reviewer-1)"; check "M5: ... under the floor it says that nothing heavy starts" has "^DISK 0 GB free, the floor is [0-9]+: no check"
( cd "$B" && rm -f ./DASHBOARD.html && KIT_GATE_FREE_MB=100 python3 team.py board >/dev/null ); check "M5: ... and so does the page" eval 'grep -q "DISK 0 GB free, the floor is" "$B/DASHBOARD.html" && grep -q "Disk: 0 GB free on the computer that built this page" "$B/DASHBOARD.html"'
bt setting coordinator --key checks.light --value 0; check "M5: checks.light is a whole number from 1" eval 'code 1 && has REFUSED'
back
# C21: the architecture check keeps and counts every finding, and with --task it prints the ones in the files the task holds.
AR="$TMP/arch"; mkdir -p "$AR/state" "$AR/code/src/held" "$AR/code/src/other"; cp "$KIT"/team*.py "$KIT"/limits.sh "$AR/state/"
( cd "$AR/code" && git init -q -b dev . && git -c user.email=t@t -c user.name=t commit -q --allow-empty -m base && git checkout -q -b task-01
  for i in $(seq 1 117); do printf 'a\nb\nc\nd\ne\nf\n' > "src/other/f$i.py"; done; for i in 1 2 3; do printf 'a\nb\nc\nd\ne\nf\n' > "src/held/h$i.py"; done
  git add -A && git -c user.email=t@t -c user.name=t commit -qm "120 long files" ) >/dev/null 2>&1
at() { OUT=$(cd "$AR/state" && python3 team.py "$@" 2>&1); RC=$?; }
( cd "$AR/state" && git init -q -b team-state . && python3 team.py status coordinator --doing a --next b && python3 team.py setting coordinator --key size.limit --value 5
  python3 team.py card coordinator 01 --title "One" --goal "the held files are short" --reviewer reviewer-1 --uses none --holds "src/held" ) >/dev/null 2>&1
at arch reviewer-1 --root ../code --task 01 --commit "$(git -C "$AR/code" rev-parse --short HEAD)"
check "C21: with --task the total comes first, with how many findings lie in a file the task holds" eval 'code 3 && has "^ARCH 120 findings: 120 new against dev, 3 in files that task 01 holds\.$"'
check "C21: ... every finding in a held file is printed, the first of the others, and where all of them are" eval '[ "$(printf "%s\n" "$OUT" | grep -c "^ARCH src/held/h[123].py: 6 lines, the limit is 5")" = 3 ] && has "^ARCH \.\.\. and 100 more; all in arch/01.json$" && has "^120 violations\.$"'
check "C21: ... the record holds all 120 and both counts" eval '(cd "$AR/state" && python3 -c "
import json; r = json.load(open(\"arch/01.json\")); assert len(r[\"violations\"]) == 120 and r[\"count\"] == 120 and r[\"held\"] == 3 and \"cut_at\" not in r, (len(r[\"violations\"]), r.get(\"count\"))")'
# N1: the same findings, told apart by whether the development branch had them where this work left it.
AN="$TMP/archnew"; mkdir -p "$AN/code/web" "$AN/code/store"; cp -R "$AR/state" "$AN/state"
( cd "$AN/code" && git init -q -b dev . && git config user.email t@t && git config user.name t && echo "import store" > web/old.py && echo 'x = 1' > web/page.py && echo 'y = 2' > store/a.py && git add -A && git commit -qm base && git checkout -q -b task-01
  echo "import store  # still" > web/old.py; echo "import store" > web/page.py; echo "import store" > web/more.py; git add -A && git commit -qm work
  cd "$AN/state" && python3 team.py setting coordinator --key size.limit --value 400; python3 team.py component coordinator --name web --paths web --purpose "the pages"; python3 team.py component coordinator --name store --paths store --purpose "the records" --pattern "import store"
  python3 team.py card coordinator 01 --holds web/page.py ) >/dev/null 2>&1
an() { OUT=$(cd "$AN/state" && python3 team.py arch reviewer-1 --root ../code --task 01 --commit "$(git -C "$AN/code" rev-parse --short HEAD)" 2>&1); RC=$?; }
an; check "N1: the first line says how many findings the development branch did not have" eval 'code 3 && has "^ARCH 3 findings: 2 new against dev, 1 in files that task 01 holds\.$"'
check "N1: ... after the files the task holds the new ones come first" eval '[ "$(printf "%s\n" "$OUT" | grep "^ARCH web/" | sed "s/:.*//" | tr "\n" " ")" = "ARCH web/page.py ARCH web/more.py ARCH web/old.py " ]'
check "N1: ... the record keeps the number" eval 'grep -q "\"new\": 2" "$AN/state/arch/01.json"'
git -C "$AN/code" branch -q -m dev trunk; an; check "N1: where the development branch is not found it says not known, never 0" eval 'has "^ARCH 3 findings: new: not known .the branch dev was not found here., 1 in files" && grep -q "\"new\": null" "$AN/state/arch/01.json"'
( cd "$AR/state" && python3 team.py setting coordinator --key size.findings_max --value 100 ) >/dev/null 2>&1
at arch reviewer-1 --root ../code --task 01 --commit "$(git -C "$AR/code" rev-parse --short HEAD)"
check "C21: the ceiling of the record is a setting (size.findings_max), and a record that was cut says so" eval 'has "^ARCH the record keeps the first 100 of 120 findings" && (cd "$AR/state" && python3 -c "
import json; r = json.load(open(\"arch/01.json\")); assert len(r[\"violations\"]) == 100 and r[\"count\"] == 120 and r[\"cut_at\"] == 100, r.get(\"cut_at\")")'
# N2: the parts of one task and its acceptance list.
SP="$TMP/parts"; mkdir -p "$SP"; cp "$KIT"/team*.py "$KIT"/limits.sh "$HERE"/import_plan.py "$HERE"/import_read.py "$SP/"; ( cd "$SP" && git init -q -b team-state . && python3 team.py status coordinator --doing a --next b ) >/dev/null 2>&1
sp() { OUT=$(cd "$SP" && python3 "$@" 2>&1); RC=$?; }
cp -R "$SP" "$TMP/parts2"; LIST="A1: the list shows every open order; A2: a late order is red; A3: the total is right"
printf 'id,title,goal,parent,acceptance\n7a,Store,orders are kept,7,"%s"\n7b,Page,orders are shown,7,"%s"\n7c,Totals,totals are shown,7,"%s"\n8,Other,another thing works,,"%s"\n' "$LIST" "$LIST" "$LIST" "$LIST" > "$SP/p.csv"
sp import_plan.py coordinator p.csv; check "N2: parts of one task with the same points: one finding for the group, and nothing is guessed" eval 'code 3 && [ "$(printf "%s\n" "$OUT" | grep -c "NOT MAPPED points: 3 parts of 7 carry the same 3 points (7a, 7b, 7c): say which part owes each")" = 1 ] && hasnt "\(.*, 8\)" && [ "$(grep -c "\"id\"" "$SP/acceptance/7b.json")" = 3 ]'
sp team.py plan --all; check "N2: ... team.py plan says the same of the cards" has "warning task 7a 3 parts of 7 carry the same 3 points .7a, 7b, 7c.: say which part owes each: team.py criterion product-manager"
python3 - "$SP" <<'PY'
import json, sys, pathlib
p = pathlib.Path(sys.argv[1], "tasks/7a.json"); c = json.loads(p.read_text()); c["extra"] = {"Parent": c.pop("part_of")}; p.write_text(json.dumps(c))
PY
sp team.py plan --all; check "N2: ... and of a card that an earlier version imported, which has the column under extra" has "3 parts of 7 carry the same 3 points"
sp team.py criterion product-manager 7b --id A1 --moved-to 7a --reason "the store owes it"; sp team.py criterion product-manager 7c --id A1 --moved-to 7a --reason "the store owes it"
check "N2: the printed command gives the point to one part: the list there holds it once" eval 'code 0 && [ "$(grep -c "\"id\": \"A" "$SP/acceptance/7a.json")" = 3 ]'
sp team.py plan --all; check "N2: ... and the plan counts what is left" eval 'has "2 parts|3 parts of 7 carry the same 2 points" && hasnt "same 3 points"'
SP="$TMP/parts2"
printf 'id,title,goal,parent,owes,acceptance\n7a,Store,orders are kept,7,A1,"%s"\n7b,Page,orders are shown,7,"A2;A9","%s; A4: the page prints"\n7c,Totals,totals are shown,7,,"%s"\n' "$LIST" "$LIST" "$LIST" > "$SP/q.csv"
sp import_plan.py coordinator q.csv
check "N2: a plan that says which part owes a point: that part has it, no other, and a point of one part alone stays" eval '[ "$(cd "$SP" && python3 -c "
import json; print(*[t + \":\" + \",\".join(p[\"id\"] for p in json.load(open(f\"acceptance/{t}.json\"))[\"criteria\"]) for t in (\"7a\", \"7b\")])")" = "7a:A1 7b:A2,A4" ]'
check "N2: ... a point that no part owes, a part that owes none and an unknown point are findings" eval 'code 3 && has "no part of 7 owes point A3 .the total is right., so no card carries it" && has "task 7c, a part of 7, owes no point" && has "task 7b owes point A9, which is not on its list" && [ ! -e "$SP/acceptance/7c.json" ]'
# N3: a list and its card name the same files. The state folder belongs to a repository, as setup makes it.
L3="$TMP/names"; mkdir -p "$L3/src/a" "$L3/src/b" "$L3/.claude"; ( cd "$L3" && git init -q -b dev . && git config user.email t@t && git config user.name t && echo 1 > src/a/one.py && echo 1 > src/b/other.py && echo 1 > README.md && git add -A && git commit -qm base && git worktree add -q -b team-state .state ) >/dev/null 2>&1
cp "$KIT"/team*.py "$KIT"/limits.sh "$L3/.state/"; nt() { OUT=$(cd "$L3/.state" && python3 team.py "$@" 2>&1); RC=$?; }
nt status coordinator --doing a --next b
nt card coordinator 02 --title "Two" --goal "the reader reads" --reviewer reviewer-1 --uses none --holds src/b/other.py
nt card coordinator 01 --title "One" --goal "the page prints" --reviewer reviewer-1 --uses none --holds src/a/one.py
nt criterion product-manager 01 --id A1 --text "the page of a day prints and/or shows its lines, see README.md and src/none/x.py" --check "python3 src/a/one.py; pytest src/a/test_one.py::test_day src/b/other.py" --expect "as https://example.org/a.html says"
nt list-check coordinator 01 --result pass --evidence "each point was read"; nt list-final product-manager 01 --traits 'none: the tool is tested'
check "N3: a list called final names each path that its card does not: one in the repository, one beside a file of the card" eval 'code 0 && has "^NOTE point A1 names README.md, and the card of task 01 neither holds it" && has "names src/a/test_one.py, .*--holds \"src/a/one.py,src/a/test_one.py\"" && has "names src/b/other.py"'
check "N3: ... no other word is taken for a path, and the list is final all the same" eval '[ "$(printf "%s\n" "$OUT" | grep -c "^NOTE point")" = 3 ] && has "^The acceptance list of task 01 is final"'
nt card product-manager 01 --needs 02; nt card coordinator 01 --adds README.md --holds src/a; nt list-final product-manager 01 --traits 'none: the tool is tested'
check "N3: ... what the card holds, adds to, or reads from a task that it needs is no gap" eval 'code 0 && hasnt "^NOTE point"'
# D21: a line that only orders work is no need. One real need (a shared file) and one order-only line.
O="$TMP/order"; mkdir -p "$O"; cp "$KIT"/team*.py "$KIT"/limits.sh "$HERE"/import_plan.py "$HERE"/import_read.py "$O/"; ( cd "$O" && git init -q -b team-state . && python3 team.py status coordinator --doing a --next b ) >/dev/null 2>&1
ot() { OUT=$(cd "$O" && python3 "$@" 2>&1); RC=$?; }
printf 'id,title,goal,needs,comes after,files\nA1,First,the first thing works,,,src/a\nB1,Second,the second thing works,A1,,src/a\nC1,Third,the third thing works,,A1,src/c\n' > "$O/p.csv"
ot import_plan.py coordinator p.csv
check "D21: a column that only orders the work fills the field after, not the needs, and the import says how many rows went there" eval 'code 0 && has "ORDER ONLY 1 rows name the tasks they come after" && [ "$(cd "$O" && python3 -c "
import json; b, c = (json.load(open(\"tasks/%s.json\" % t)) for t in (\"B1\", \"C1\")); print(b[\"needs\"], b.get(\"after\"), c[\"needs\"], c[\"after\"])")" = "['"'"'A1'"'"'] None [] ['"'"'A1'"'"']" ]'
( cd "$O" && python3 -c "
import json; c = json.load(open('tasks/A1.json')); c.update(status='In progress', step='2 Confirm pickup', held_by='builder-1'); json.dump(c, open('tasks/A1.json', 'w'), indent=2)" )
ot team.py plan --all
check "D21: ... one card waits for its real need and one can start: the plan prints the longest chain and the count" has "PLAN ORDER: longest chain 2, 1 can start"
check "D21: ... a need that shares a file with the needed task is not called suspicious" hasnt "task B1 needs task A1"
ot team.py card coordinator C1 --needs A1 --after none
ot team.py plan --all
check "D21: the same order-only line, recorded as a need, is listed under the suspicious needs, with the way to turn it into an order" eval 'has "PLAN SUSPICIOUS NEEDS: 1 needs join two tasks that share no file" && has "^  task C1 needs task A1" && has "--after <task>" && has "longest chain 2, 0 can start"'
ot team.py card product-manager C1 --needs none --replace-needs --after A1
check "D21: the product manager turns it into an order: the card waits for nothing" eval 'code 0 && [ "$(cd "$O" && python3 team.py plan --all | grep -c "task C1 needs task A1")" = 0 ] && (cd "$O" && python3 team.py plan --all | grep -q "longest chain 2, 1 can start")'
( cd "$O" && python3 team.py setting coordinator --key import_fields.after --value "depends" >/dev/null 2>&1; printf 'id,title,goal,depends\nD1,Fourth,the fourth thing works,A1\n' > q.csv )
ot import_plan.py coordinator q.csv
check "D21: a project whose one column says both is told to the tool once (setting import_fields.after): that column is an order, not a need" eval 'code 0 && [ "$(cd "$O" && python3 -c "import json; c = json.load(open(\"tasks/D1.json\")); print(c[\"needs\"], c[\"after\"])")" = "[] ['"'"'A1'"'"']" ]'
# M17: a place says who has it and since when; a named run has a time limit, and at the limit everything it started ends.
echo builder-1 > "$S/.role"; echo builder-2 > "$B/.role"; cp "$S/checks.sh" "$S/gate.sh" "$S/limits.sh" "$B/"
cfg '{"checks": {"parallel": 1, "time_limit_seconds": 30, "full": {"long": "sleep 6"}}}'
( cd "$TMP/code" && exec "$BASH_BIN" "$S/checks.sh" full config.json > "$TMP/w1.out" 2>&1 ) & Q1=$!
sleep 1.5; ( cd "$TMP/code" && exec "$BASH_BIN" "$B/checks.sh" run config.json -- true > "$TMP/w2.out" 2>&1 ) & Q2=$!
sleep 1.5; chk queue
check "M17: checks.sh queue says who has the place, with what and since when, and who waits" eval 'code 0 && has "^PLACE heavy: builder-1, full, for [0-9]+ s" && has "^WAITS heavy: builder-2, run, for [0-9]+ s"'
kill -KILL "$Q1"; pkill -KILL -P "$Q1" 2>/dev/null; wait "$Q2"
check "M17: ... the line of the run that waits names the run it waits for" grep -q "^waiting: .*builder-1 has it (full, for [0-9]* s)" "$TMP/w2.out"
chk queue; check "M17: ... a run that was killed is off the list, and nothing of it is left" eval 'code 0 && has "^QUEUE empty" && [ -z "$(ls "$KIT_GATE_DIR" | grep -v "^took-")" ]'
cfg '{"checks": {"parallel": 1, "time_limit_seconds": 2, "full": {"good": "true"}}}'; rm -f "$TMP/code/late"
OUT="$(cd "$TMP/code" && timed 15 "$BASH_BIN" "$S/checks.sh" run config.json -- "$BASH_BIN" -c '(sleep 5; touch late) & echo begun; sleep 60' 2>&1)"; RC=$?
check "M17: a named run ends at the time limit of the checks: the exit code and the line say time limit, not a result" eval 'code 124 && has "^begun" && has "^TIME LIMIT: .*2 s.*NOT A RESULT.*--limit"'
sleep 5; check "M17: ... with everything it had started, and its place is free" eval '[ ! -e "$TMP/code/late" ] && [ -z "$(ls "$KIT_GATE_DIR" | grep -v "^took-")" ]'
chk run --limit 20 config.json -- sleep 3
check "M17: a longer run names its own limit" eval 'code 0 && has "^RUN ended with exit code 0"'
chk run --limit soon config.json -- true; check "M17: ... a limit that is no number is wrong use, exit 2" code 2
OUT="$(cd "$TMP/code" && echo word | "$BASH_BIN" "$S/checks.sh" run config.json -- cat 2>&1)"; RC=$?
check "M17: ... what is piped into the run still reaches the command" eval 'code 0 && has "^word$"'
mkdir -p "$TMP/plain"; cp "$S/gate.sh" "$S/limits.sh" "$S"/*.py "$TMP/plain/"; sed 's/if command -v timeout >/if false \&\& command -v timeout >/' "$S/checks.sh" > "$TMP/plain/checks.sh"   # a computer without the timeout command
OUT="$(cd "$TMP/code" && timed 15 "$BASH_BIN" "$TMP/plain/checks.sh" run config.json -- "$BASH_BIN" -c 'sleep 60' 2>&1)"; RC=$?
check "M17: ... the limit holds on a computer without the timeout command too" eval 'code 124 && has "^TIME LIMIT: " && ! cmp -s "$S/checks.sh" "$TMP/plain/checks.sh"'
# the brief: silent for a usual run, one line for a run that takes more than twice as long as usual
run17() { "$BASH_BIN" -c '. "$0/gate.sh"; GATE_WHAT="$1"; gate_enter heavy >/dev/null 2>&1; exec sleep 30' "$S" "$1" & Q1=$!; sleep 1; python3 -I - "$KIT_GATE_DIR" "$2" <<'PY'
import glob, sys, time
for p in glob.glob(sys.argv[1] + "/who-*"):
    role, what, _ = open(p).read().split("|"); open(p, "w").write("%s|%s|%d\n" % (role, what, time.time() - int(sys.argv[2])))
PY
}
rm -f "$B/.role"; bt setting coordinator --key checks.time_limit_seconds --value 300; echo builder-2 > "$B/.role"
run17 full 200; bt brief builder-2; check "M17: the brief says nothing of a run that takes as long as usual" hasnt "^QUEUE:"
kill -KILL "$Q1"; wait "$Q1" 2>/dev/null; run17 full 1500; bt brief builder-2
check "M17: a run that takes more than twice as long as usual stands in the brief of every role: who, how long, what is usual" has "^QUEUE: builder-1 has the place for 25 min \(full\), usual [0-9]+; 0 wait"
kill -KILL "$Q1"; wait "$Q1" 2>/dev/null; rm -f "$S/.role" "$B/.role"
# F15: the checks run from a copy as the skills say: the commit of the copy is tested and named, and a result for another commit is never recorded.
F="$TMP/copyrun"; mkdir -p "$F/state" "$F/server"; cp "$KIT"/team*.py "$KIT"/.gitignore "$HERE"/checks.sh "$HERE"/gate.sh "$HERE"/limits.sh "$F/state/"
G=(git -c user.email=t@t -c user.name=t)
( git init -q --bare "$F/server/r.git" && git init -q -b dev "$F/code" && cd "$F/code" && mkdir -p .claude src && echo a > src/a && echo "*.log" > .gitignore && touch .claude/x && git add -A && "${G[@]}" commit -qm base
  git remote add origin "$F/server/r.git" && git push -q origin dev && git checkout -q -b claude/x && echo b > src/a && "${G[@]}" commit -qam reported && git push -q origin claude/x && git checkout -q dev
  cd "$F/state" && git init -q -b team-state . && python3 team.py status coordinator --doing a --next b && python3 team.py card coordinator 01 --title One --goal "it works" --reviewer reviewer-1 --uses none --holds src
  python3 team.py setting coordinator --key checks.full.tests --value "git log -1 --format=%s > '$F/seen'; pwd > '$F/where'; sh '$F/meanwhile'"; python3 team.py setting coordinator --key checks.quick.unit --value "echo fine" ) >/dev/null 2>&1
: > "$F/meanwhile"; REPORTED="$(git -C "$F/code" rev-parse claude/x)"; BASE="$(git -C "$F/code" rev-parse dev)"
ft() { OUT=$(cd "$F/code" && python3 ../state/team.py "$@" 2>&1); RC=$?; }
from() { local where="$1"; shift; OUT=$(cd "$where" && KIT_CHECKS_LOAD=0.5 "$BASH_BIN" "$@" 2>&1); RC=$?; FACTS="$(printf '%s\n' "$OUT" | sed -n 's/^RUN .*--run "\(.*\)"$/\1/p')"; }
rec() { ft checked reviewer-1 01 --commit "$1" --result "${2:-pass}" --command "${3:-full}" --minutes 1 --run "$FACTS"; }
ft copy reviewer-1 01 --commit claude/x --for check; COPY="$(printf '%s\n' "$OUT" | sed -n 's/^COPY //p')"; COPY="$(cd "${COPY:-/nowhere}" 2>/dev/null && pwd -P || echo "$TMP")"
from "$COPY" ../../state/checks.sh full
check "F15: in a copy, ../../state/checks.sh full finds the state folder and its settings by itself, and runs on the commit of the copy" eval 'code 0 && has "^ok tests" && [ "$(cat "$F/seen")" = reported ]'
check "F15: ... it prints that commit, and the facts of the run carry it" eval 'has "^COMMIT $REPORTED in $COPY$" && has "^RUN .*--commit $REPORTED .*\|commit=$REPORTED\|"'
KEEPF="$FACTS"; from "$COPY/src" ../../../state/checks.sh full
check "F15: ... from a folder inside the copy too: the commands run in its top folder" eval 'code 0 && has "^COMMIT $REPORTED" && [ "$(cat "$F/where")" = "$COPY" ]'
ln -s "$F/state" "$F/copies/state"; from "$COPY" ../state/checks.sh full; rm -f "$F/copies/state"
check "F15: ... and through a link to the state folder" eval 'code 0 && has "^COMMIT $REPORTED"'
from "$F/code" ../state/checks.sh full
check "F15: in the code folder the commit of the code folder is tested, and named" eval 'code 0 && has "^COMMIT $BASE" && [ "$(cat "$F/seen")" = base ]'
rec "$REPORTED"; check "F15: that run is refused as a pass of the reported commit, with both commits and the way on" eval 'code 1 && has "^REFUSED This run tested commit $(echo "$BASE" | cut -c1-12), not $REPORTED" && has "team.py copy reviewer-1 01 --commit $REPORTED"'
rec "$REPORTED" fail; check "F15: ... and as a fail of it: that would give the card back for another commit" eval 'code 1 && has "^REFUSED This run tested commit"'
ft checked reviewer-1 01 --commit "$REPORTED" --result pass --command "make check" --minutes 1
check "F15: ... leaving the facts out does not help: where the project names its checks, a record says which commit was tested" eval 'code 1 && has "^REFUSED This record does not say which commit was tested"'
git -C "$COPY" config status.showUntrackedFiles no; echo new > "$COPY/src/forgotten"; from "$COPY" ../../state/checks.sh full; git -C "$COPY" config --unset status.showUntrackedFiles
rec "$REPORTED"; check "F15: a run beside a file that is in no commit is no result for the commit, also when git is set not to list it" eval 'code 1 && has "^REFUSED This run is no result for commit $REPORTED: 1 files"'
from "$COPY" ../../state/checks.sh full; check "F15: ... the run itself names the file and what to do" has "^NO RESULT FOR A COMMIT: .* in 1: src/forgotten .*team.py copy"
rm -f "$COPY/src/forgotten"; echo "echo c > src/a" > "$F/meanwhile"; from "$COPY" ../../state/checks.sh full; : > "$F/meanwhile"; git -C "$COPY" checkout -q -- src/a
rec "$REPORTED"; check "F15: ... nor is a run while which a file was changed" eval 'code 1 && has "^REFUSED This run is no result"'
echo "git checkout -q --detach $BASE" > "$F/meanwhile"; from "$COPY" ../../state/checks.sh full; : > "$F/meanwhile"; git -C "$COPY" checkout -q --detach "$REPORTED"
rec "$REPORTED"; check "F15: ... nor one while which another commit was checked out" eval 'code 1 && has "^REFUSED This run is no result"'
echo x > "$COPY/run.log"; FACTS="$KEEPF"; rec "$REPORTED"; check "F15: the run in the copy is recorded for its commit" eval 'code 0 && has "recorded: pass on commit $REPORTED"'
for HIDE in skip-worktree assume-unchanged; do
  git -C "$COPY" update-index --$HIDE src/a; echo more >> "$COPY/src/a"; from "$COPY" ../../state/checks.sh full; rec "$REPORTED"
  check "F15: a changed file marked $HIDE makes the state unproven: the run names it and is not recorded" eval 'code 1 && has "^REFUSED This run is no result for commit $REPORTED: 1 files"'
  git -C "$COPY" update-index --no-$HIDE src/a; git -C "$COPY" checkout -q -- src/a
done
from "$COPY" ../../state/checks.sh quick; rec "$REPORTED" pass quick
check "F15: a quick check gives the same facts, and a file that git ignores is no hindrance" eval 'code 0 && has "recorded: pass"'
from "$F/state" checks.sh full; check "F15: called from the state folder it runs nothing and says where to go, exit 2" eval 'code 2 && has "holds no code" && hasnt "^ok"'
# Files of an earlier run that git ignores: named before a full check, and again beside a failure.
LO="$TMP/lo"; mkdir -p "$LO/src" "$LO/node_modules/x" "$LO/gen/node_modules"; git init -q "$LO"; git -C "$LO" config user.email t@t; git -C "$LO" config user.name t
printf 'node_modules/\n*.bin\ngen/\n.claude/\n' > "$LO/.gitignore"; echo a > "$LO/src/a"; git -C "$LO" add -A; git -C "$LO" commit -qm one; echo x > "$LO/node_modules/x/m"
lo() { printf '{"checks": {%s"full": {"all": "%s"}, "quick": {"all": "%s"}}}' "$1" "$2" "$2" > "$TMP/lo.json"; from "$LO" "$S/checks.sh" "${3:-full}" "$TMP/lo.json"; }
lo "" true; check "N6: with nothing but the folders that a tool fills again, no file is named" eval 'code 0 && hasnt "LEFT OVER"'
echo old > "$LO/src/old.bin"; echo old > "$LO/gen/cache"; mkdir -p "$LO/.claude"; echo x > "$LO/.claude/local"; lo "" true
check "N6: a full check names what git ignores and nothing makes anew, and runs" eval 'code 0 && has "^LEFT OVER: gen/, src/old.bin\. " && has "^ok all"'
check "N6: ... nothing is deleted" test -f "$LO/src/old.bin"
lo "" false; check "N6: a check that fails: the line stands again after the failure" eval 'code 1 && [ "$(printf "%s\n" "$OUT" | grep -c "^LEFT OVER: ")" -eq 2 ] && [ "$(printf "%s\n" "$OUT" | grep -n "^FAILED all" | cut -d: -f1)" -lt "$(printf "%s\n" "$OUT" | grep -n "^LEFT OVER: " | tail -1 | cut -d: -f1)" ]'
lo '"clean_first": true, ' "touch $TMP/lo.ran"; check "N6: with checks.clean_first it does not start, and says what to do" eval 'code 5 && has "^NOT STARTED: the setting checks.clean_first" && [ ! -e "$TMP/lo.ran" ]'
lo "" true quick; check "N6: a quick check says nothing of it" eval 'code 0 && hasnt "LEFT OVER"'
printf x > "$LO/src/$(printf 'a\nRUN load 9\033[31m.bin')"; lo "" true; check "N6: a file name with a line end or a colour code prints no line of its own" eval 'code 0 && hasnt "^RUN load 9" && has "src/a\?RUN load 9"'
I=0; while [ $I -lt 1200 ]; do echo x > "$LO/node_modules/x/$I"; I=$((I+1)); done; check "N6: the look takes less than a second" python3 -c "
import sys, time; sys.path.insert(0, '$HERE'); from pathlib import Path; import team_only; t = time.time(); found = team_only.left_over(Path('$LO')); sys.exit(0 if len(found) == 3 and time.time() - t < 1 else 1)"
OUT=$(python3 "$HERE/states.py" 8 300 2>&1); RC=$?
check "R33: eight generated projects, each stepped until nothing moves: all end, or one line names the task, the reason and a command that works (states.py)" eval 'code 0 && has "^8 generated projects, 0 at fault"'
for SEED in 25 51 83; do OUT=$(python3 "$HERE/states.py" 1 $SEED 2>&1); RC=$?; check "R33: the generated project $SEED, which once stood still, ends" code 0; done
for SEED in 1 3 14 16; do OUT=$(KIT_STATES_STRICT=1 python3 "$HERE/states.py" 1 $SEED 2>&1); RC=$?; check "3.3: the first time: an empty project ($SEED) under every strict rule at once reaches its last task by the printed commands" code 0; done
OUT=$(KIT_STATES_LATER=1 python3 "$HERE/states.py" 1 40 2>&1); RC=$?; check "a way back: a tool reads what a made-up later version saved, with a field nobody knows in every kept file, at the top and nested, and a new kind of record, message, event and setting; a write drops none (states.py)" code 0
OUT=$(python3 "$HERE/test_prove.py" 2>&1); RC=$?; check "M20: a proof on real small projects: a queue, a time limit, a stop in the middle, a patch that leaves the copy (test_prove.py)" eval 'code 0 && has "^[0-9]+ cases, 0 failed"'
OUT=$(python3 "$HERE/test_size.py" 2>&1); RC=$?; check "3.3: three times as many finished tasks: no view asks git more often, and none does more than its share of work (test_size.py)" eval 'code 0 && has "^8 cases, 0 failed"'
FIN="$(made)"; for W in found again exceptions impact outside bug cause known proven trouble; do python3 "$HERE/test_borrowed.py" "$W" > "$FIN/b-$W" 2>&1 || echo "failed" >> "$FIN/b-$W" & done
for W in train change long silence needs release writers interface faces deadline proof author agent sure late exam; do python3 "$HERE/test_finish.py" "$W" > "$FIN/$W" 2>&1 & done; wait   # each case has a team of its own
for W in train change long silence needs release writers interface faces deadline proof author agent sure late exam; do OUT="$(cat "$FIN/$W")"; RC=0; check "3.5: finish by a given time, the case $W (test_finish.py $W)" eval 'has "^[1-9][0-9]* cases, 0 failed"'; done
for W in found again exceptions impact outside bug cause known proven trouble; do OUT="$(cat "$FIN/b-$W")"; RC=0; check "3.5: borrowed ideas, the case $W (test_borrowed.py $W)" eval 'has "^[1-9][0-9]* cases, 0 failed"'; done; clean "$FIN"
OUT=$(python3 "$HERE/test_agents.py" 2>&1); RC=$?; check "3.5: the audit: a chat that ignores its instructions tries to break each of the twelve parts and the limits of each kind of role (test_agents.py)" eval 'code 0 && has "^[1-9][0-9]* cases, 0 failed"'
OUT=$(python3 "$HERE/test_waits.py" 2>&1); RC=$?; check "3.4: a stopped chat, the lists ahead and a start on reported code (test_waits.py)" eval 'code 0 && has "^[0-9]+ cases, 0 failed"'
OUT=$(python3 "$HERE/test_saves.py" 2>&1); RC=$?; check "3.4: many saves at once go one after the other, and none is lost (test_saves.py)" eval 'code 0 && has "^[0-9]+ cases, 0 failed"'
OUT=$(python3 "$HERE/test_ready.py" 2>&1); RC=$?; check "3.4: what has to be ready, the tokens measured, the looks at the code host (test_ready.py)" eval 'code 0 && has "^[0-9]+ cases, 0 failed"'
OUT=$(python3 "$HERE/test_mainword.py" 2>&1); RC=$?; check "3.5.1: the owner's yes for the main branch is a fixed field, and no wording of an answer opens the branch (test_mainword.py)" eval 'code 0 && has "^[0-9]+ cases, 0 failed"' 
for AT in "$HERE/../../codex" "$HERE/../kit31/codex"; do [ -f "$AT/test_dispatch.py" ] || continue   # only beside the source of the kit: a project holds no adapter of its own to test
  for ONE in test_adapter test_dispatch test_cost; do OUT=$(cd "$AT" && python3 -B "$ONE.py" 2>&1); RC=$?; check "the Codex adapter: $ONE.py" eval 'code 0 && has "^OK"'; done; break; done
for T34 in test_dependencies test_role_access; do OUT=$(python3 "$HERE/$T34.py" 2>&1); RC=$?; check "3.4: $T34.py" eval 'code 0 && has "^OK"'; done
OUT=$(python3 "$HERE/test_top.py" 2>&1); RC=$?; check "N5: the head of the page with every number at its edge (test_top.py)" eval 'code 0 && has "^[0-9]+ cases, 0 failed"'
check "import_plan.py is under 250 lines" test "$(wc -l < "$HERE/import_plan.py")" -lt 250
check "import_read.py is under 250 lines" test "$(wc -l < "$HERE/import_read.py")" -lt 250

echo; echo "$N cases, $FAIL failed, ${SECONDS}s."
exit $((FAIL > 0))
