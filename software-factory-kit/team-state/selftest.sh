#!/usr/bin/env bash
# Self-test of the team state tool. It works in a temporary folder and touches nothing else.
# Usage: ./selftest.sh      It prints one line per case and ends with the number that failed.
set -u
unset TEAM_ROLE TEAM_STATE_DIR CLAUDE_PROJECT_DIR KIT_GATE_HELD   # the tests never use the role or the state folder of the chat that runs them
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
SRC="$(cd "$(dirname "$0")" && pwd)"; FAIL=0; N=0
TMP="$(made)" && [ -d "$TMP" ] || { echo "No temporary folder could be made. Nothing was run." >&2; exit 2; }
PATH="$(python3 "$SRC/test_outside.py" "$TMP" $$):$PATH" && export PATH || exit 2   # no test reaches a real service
cd "$TMP" || exit 2   # a command whose own folder is missing runs here, never in the folder this was started from
export KIT_GATE_DIR="$TMP/.gate" KIT_GATE_FREE_MB=999999   # the queue of this run: it waits for no other program and no disk of this computer
[ -n "${KEEP:-}" ] || trap 'clean "$TMP"' EXIT; [ -n "${KEEP:-}" ] && echo "kept $TMP"
. "$SRC/test_busy.sh" || exit 2   # ROOMY, until_true, fails
git init -q --bare "$TMP/remote.git"
git init -q -b team-state "$TMP/seed"
cp "$SRC"/team*.py "$SRC"/sync.sh "$SRC"/gate.sh "$ROOMY" "$SRC"/.gitattributes "$SRC"/.gitignore "$TMP/seed/"
( cd "$TMP/seed" && git add -A && git -c user.email=t@t -c user.name=t commit -qm seed \
  && git push -q "$TMP/remote.git" team-state ) 2>/dev/null
for R in coordinator product-manager builder-1 builder-2 reviewer-1 release-docs; do
  git clone -q -b team-state "$TMP/remote.git" "$TMP/$R" 2>/dev/null
  git -C "$TMP/$R" config user.email t@t; git -C "$TMP/$R" config user.name "$R"
done
run()  { local role="$1"; shift; ( cd "$TMP/$role" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py "$@" 2>&1 ); }
save() { ( cd "$TMP/$1" && ./sync.sh "$1" test 2>&1 ); }
ok()      { N=$((N+1)); local name="$1"; shift; if OUT=$("$@") && ! printf '%s' "$OUT" | grep -q REFUSED; then echo "ok    $name"; else fails "$name" ": $OUT"; fi; }
refused() { N=$((N+1)); local name="$1"; shift; OUT=$("$@"); if printf '%s' "$OUT" | grep -q REFUSED; then echo "ok    $name (refused)"; else fails "$name" " was not refused: $OUT"; fi; }
has() { local name="$1" want="$2"; shift 2; N=$((N+1)); OUT=$("$@"); if printf '%s' "$OUT" | grep -q -- "$want"; then echo "ok    $name"; else fails "$name" ": wanted '$want' in: $OUT"; fi; }
lacks() { local name="$1" want="$2"; shift 2; N=$((N+1)); OUT=$("$@"); if printf '%s' "$OUT" | grep -q -- "$want"; then fails "$name" ": '$want' is in: $OUT"; else echo "ok    $name"; fi; }
lok() { # lok <runner> <task> [reviewer] : in a test of something else, the list of a card is checked with a pass, called final and read by its reviewer
  "$1" list-check product-manager "$2" --result pass --evidence "the checker agent read every point" >/dev/null; "$1" list-check coordinator "$2" --result pass --evidence "the checker agent read every point" >/dev/null   # the writer of the list is refused, the other one checks
  "$1" list-final coordinator "$2" --traits 'none: the tool is tested' >/dev/null; "$1" list-read "${3:-reviewer-1}" "$2" >/dev/null; }
ackall() { local id; for id in $(run "$1" inbox "$1" | grep -o '"id": "[^"]*' | cut -c8-); do run "$1" ack "$1" "$id" >/dev/null; done; }
V="5 Independently verify"
ok "coordinator records its status" run coordinator status coordinator --doing planning --next assign
ok "coordinator creates task 01" run coordinator card coordinator 01 --title Base --goal "base works" --reviewer reviewer-1 --holds src/core --lane 1 --requirements R1 --uses none
ok "coordinator creates task 02 that needs 01" run coordinator card coordinator 02 --title Next --goal "next works" --reviewer reviewer-1 --needs 01 --holds src/api --lane 1 --requirements R1 --uses none
ok "coordinator creates task 03 on the same files as 01" run coordinator card coordinator 03 --title Clash --goal "x" --reviewer reviewer-1 --holds src/core/db --lane 2 --requirements R1 --uses none
ok "coordinator saves" save coordinator
ok "product manager records requirements" run product-manager requirement product-manager --id R1 --text "base"
ok "product manager records a requirement no task covers" run product-manager requirement product-manager --id R2 --text "later"
ok "product manager writes acceptance point A1" run product-manager criterion product-manager 01 --id A1 --text "base command works" --check "run the command" --expect "the output says so"
refused "task 03 starts without an acceptance list" run coordinator card coordinator 03 --status "In progress" --held-by builder-2
ok "product manager writes points for tasks 02 and 03" bash -c "cd '$TMP/product-manager' && python3 team.py criterion product-manager 02 --id A1 --text x --check 'run it' --expect 'it prints x' >/dev/null && python3 team.py criterion product-manager 03 --id A1 --text x --check 'run it' --expect 'it prints x' >/dev/null"
ok "product manager saves" save product-manager
save product-manager >/dev/null; for T in 01 02 03; do run coordinator list-check coordinator $T --result pass --evidence "the checker agent read every point" >/dev/null; done; save coordinator >/dev/null   # a list is checked by a role that did not write it
for T in 01 02 03; do run product-manager list-final product-manager $T --traits 'none: the tool is tested' >/dev/null; done; save product-manager >/dev/null
for T in 01 02 03; do run reviewer-1 list-read reviewer-1 $T >/dev/null; done; save reviewer-1 >/dev/null   # the lists are checked, final and read: this test is about the steps after that
refused "builder creates a card" run builder-1 card builder-1 09 --title x
refused "task 02 starts before task 01 is closed" run coordinator card coordinator 02 --status "In progress" --held-by builder-1
refused "a task starts with its builder as reviewer" run coordinator card coordinator 01 --status "In progress" --held-by reviewer-1
ok "task 01 starts" run coordinator card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan" --budget-turns 2
refused "task 03 starts while task 01 holds the same files" run coordinator card coordinator 03 --status "In progress" --held-by builder-2
ok "coordinator assigns by message" run coordinator send coordinator --to builder-1 --type assign --task 01 --subject "Task 01 is yours" --ref issue=1
ok "coordinator saves" save coordinator
ok "next lists what waits and why" bash -c "cd '$TMP/coordinator' && python3 team.py next | grep -q 'WAITS task 02'"
refused "builder records work on a task it does not hold" run builder-2 status builder-2 --task 01 --step "3 Report" --doing x --next y
ok "builder reads and acknowledges its message" bash -c "cd '$TMP/builder-1' && git pull -q --rebase origin team-state 2>/dev/null; ID=\$(python3 team.py inbox builder-1 | python3 -c 'import json,sys; print(json.loads(sys.stdin.readline())[\"id\"])') && python3 team.py ack builder-1 \$ID"
ok "builder records status, turn 1" run builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next post --model middle
refused "builder messages the reviewer directly" run builder-1 send builder-1 --to reviewer-1 --type info --task 01 --subject "hello to you"
refused "hand-over without a reflection" run builder-1 send builder-1 --to coordinator --type handover --task 01 --subject "the plan is posted" --ref issue=1
ok "builder reflects" run builder-1 reflect builder-1 --task 01 --step "2 Confirm pickup" --well a --wrong b --weakest c --lesson d --failed "tried x, it did not work because y"
refused "hand-over without a reference" run builder-1 send builder-1 --to coordinator --type handover --task 01 --subject "the plan is posted"
ok "builder hands over" run builder-1 send builder-1 --to coordinator --type handover --task 01 --result done --subject "the plan is posted" --ref issue_comment=link --attacked "many callers at once" --not-attacked "a stream that breaks"
ok "builder saves" save builder-1
lacks "a lesson proposed in a reflection is not owed to the coordinator" "OWED lesson" run coordinator cycle
has "... it stays visible in the coordinator's show" '"lesson": "d"' run coordinator show coordinator
ok "the board files are built on this computer and are not saved" bash -c "cd '$TMP/builder-1' && [ -f BOARD.md ] && [ -f board.json ] && [ -z \"\$(git ls-files BOARD.md board.json)\" ]"
ok "a save that changes no task commits no dashboard" bash -c "cd '$TMP/builder-1' && python3 team.py status builder-1 --doing waiting --next 'wait for the verdict' >/dev/null && ./sync.sh builder-1 quiet | grep -q 'State saved' && git log -2 --name-only --format= | grep -q status/builder-1.json && ! git log -2 --name-only --format= | grep -q DASHBOARD"
refused "a builder changes a card that another role holds" run builder-2 card builder-2 01 --next x
refused "builder marks an acceptance point as passed" run builder-1 verify builder-1 01 --id A1 --passes yes --evidence x --commit abc0001
refused "reviewer writes an acceptance point" run reviewer-1 criterion reviewer-1 01 --id A9 --text x
refused "the coordinator cannot skip a step either: from Report straight to Verify" run coordinator card coordinator 01 --status "In review" --step "$V" --held-by reviewer-1 --next verify
has "... the refusal names the two stages, the next step and the only way around" "cannot go from '3 Report' to '5 Independently verify'.*the card goes to '4 Settle' next.*--owner-said" run coordinator card coordinator 01 --status "In review" --step "$V" --held-by reviewer-1 --next verify
ok "coordinator accepts the report: one step, to Settle" run coordinator card coordinator 01 --step "4 Settle" --next settle
ok "coordinator gives the task to the reviewer" run coordinator card coordinator 01 --status "In review" --step "$V" --held-by reviewer-1 --next verify
ok "coordinator clears the builder and saves" bash -c "cd '$TMP/coordinator' && python3 team.py clear coordinator builder-1 >/dev/null && ./sync.sh coordinator route"
ok "a save that changes a task's status commits the dashboard" bash -c "cd '$TMP/coordinator' && git log -2 --name-only --format= | grep -q DASHBOARD.html"
refused "task closes with an open acceptance point" run coordinator card coordinator 01 --status Closed
ok "reviewer records status" run reviewer-1 status reviewer-1 --task 01 --step "$V" --doing verify --next verdict
ok "reviewer reflects" run reviewer-1 reflect reviewer-1 --task 01 --step "$V" --well a --wrong b --weakest c
ok "reviewer verifies A1" run reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence "ran it, saw output" --commit abc0001
ok "reviewer hands over PASS" run reviewer-1 send reviewer-1 --to coordinator --type handover --task 01 --result PASS --subject "every point passes" --ref issue_comment=link
ok "reviewer saves" save reviewer-1
refused "a task does not close without the record of its merge" run coordinator card coordinator 01 --status Closed --held-by release-docs --next "update documents"
ok "the merge of task 01 is recorded" run coordinator landed coordinator 01 --branch dev --pr 1 --commit abc0001
ok "task 01 closes" run coordinator card coordinator 01 --status Closed --held-by release-docs --next "update documents"
refused "task 01 is done without document records" run coordinator card coordinator 01 --status Done
has "a task whose need is closed but not done does not start" "needs task 01 (Closed, not Done)" run coordinator card coordinator 02 --status "In progress" --held-by builder-1
ok "coordinator saves" save coordinator
has "closing wrote release-docs its documents assign" '"for": "documents"' run release-docs inbox release-docs
has "... and the product manager its own, naming its files" "docs/PRD.md" run product-manager inbox product-manager
refused "release-docs records the PRD" run release-docs doc release-docs 01 --file docs/PRD.md --state no-change --reason none
refused "a document is recorded as updated without a commit" run release-docs doc release-docs 01 --file README.md --state updated
for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do ok "release-docs records $F" run release-docs doc release-docs 01 --file "$F" --state updated --commit def0001; done
ackall release-docs; ok "release-docs saves" save release-docs
for F in docs/PRD.md docs/ARCHITECTURE.md; do ok "product manager records $F" run product-manager doc product-manager 01 --file "$F" --state no-change --reason "nothing changed"; done
ackall product-manager; ok "product manager saves" save product-manager
has "C15a: ... the coordinator, which merges here, records the merge of the documents" "The documents of task 01 are recorded as merged into dev" run coordinator landed coordinator 01 --branch dev --commit def0002 --for documents; save coordinator >/dev/null
refused "task 01 is not done before a role that did not write the documents checked them" run coordinator card coordinator 01 --status Done --held-by coordinator --next none
refused "... a role that recorded a document cannot be that role" run release-docs docs-check release-docs 01 --evidence "every claim is in the verdict"
ok "the reviewer checks the documents of task 01" run reviewer-1 docs-check reviewer-1 01 --evidence "every sentence that says it works is in the verdict"; save reviewer-1 >/dev/null
ok "task 01 is done" run coordinator card coordinator 01 --status Done --held-by coordinator --next none
ok "task 02 can start now" run coordinator card coordinator 02 --status "In progress" --step "2 Confirm pickup" --held-by builder-1
ok "coordinator records a decision and a lesson" bash -c "cd '$TMP/coordinator' && python3 team.py decide coordinator --task 01 --asked-by builder-1 --question q --decision d --reason r >/dev/null && python3 team.py lesson coordinator --task 01 --text 'what -> rule' --check tests/test_rule.sh --scope kind:code >/dev/null && python3 team.py role coordinator --name builder-1 --model middle >/dev/null && ./sync.sh coordinator close"
refused "a lesson without the check that enforces it" run coordinator lesson coordinator --task 01 --text "what -> rule"
refused "a lesson whose check is none without a reason" run coordinator lesson coordinator --task 01 --text "what -> rule" --check none
ok "a lesson that no machine can check says why" bash -c "cd '$TMP/coordinator' && python3 team.py lesson coordinator --task 01 --text 'ask before guessing' --check 'none: it is a matter of judgement' --scope all --cost '1 minute' && git checkout -q -- lessons.jsonl journal"
# C16: every command that writes takes the role that writes first; the form without it is read for one version, with a note.
C16D="$TMP/c16"; mkdir -p "$C16D"; cp "$SRC"/team*.py "$ROOMY" "$C16D/"; ( cd "$C16D" && git init -q ); c16() { ( cd "$C16D" && python3 team.py "$@" 2>&1 ); }
c16 status coordinator --doing plan --next assign >/dev/null; c16 status builder-1 --doing wait --next "wait for an answer" --needs-coordinator yes >/dev/null
ok "C16: role, with the role first" c16 role coordinator --name builder-1 --model sonnet --lane 1
ok "C16: decide, with the role first" c16 decide coordinator --asked-by owner --question "which way is taken" --decision "this way" --reason "it is the shorter one" --by owner
ok "C16: lesson, with the role first" c16 lesson coordinator --text "ask before guessing at a name" --check "none: it is a matter of judgement" --scope all --cost "1 minute"
ok "C16: clear, with the role first" c16 clear coordinator builder-1
ok "C16: setting, with the role first" c16 setting coordinator --key hold_limit --value 4
lacks "C16: ... the new form prints no note" "NOTE" bash -c "cd '$C16D' && python3 team.py role coordinator --name builder-1 --model sonnet 2>&1; python3 team.py clear coordinator builder-1 2>&1"
has "C16: ... each record names the role that wrote it: the decision beside whose decision it is, the lesson, the cleared status" "^owner coordinator | coordinator | no | 4$" bash -c "cd '$C16D' && python3 -c \"
import json
d = json.loads(open('decisions.jsonl').read().splitlines()[-1]); l = json.loads(open('lessons.jsonl').read().splitlines()[-1])
print(d['decided_by'], d['role'], '|', l['role'], '|', json.load(open('status/builder-1.json'))['needs_coordinator'], '|', json.load(open('config.json'))['hold_limit'])\""
for OLD in "role --name builder-2 --model sonnet" "decide --asked-by owner --question q --decision d --reason r" "clear builder-1"; do
  has "C16: the form without the role is read for this version, with one note: ${OLD%% *}" "^NOTE: from 3.3 this command is team.py ${OLD%% *} <role> ...: the role that writes the record comes first (team.py ${OLD%% *} coordinator ...).$" c16 $OLD; done
has "C16: ... and lesson" "^NOTE: from 3.3 this command is team.py lesson <role>" c16 lesson --text "name the file before changing it" --check "none: it is a matter of judgement" --scope all --cost "1 minute"
has "C16: ... what the old form wrote is the coordinator's record" "^coordinator$" bash -c "cd '$C16D' && python3 -c \"import json; print(json.loads(open('lessons.jsonl').read().splitlines()[-1])['role'])\""
has "C16: another role in the first place is refused: these records are the coordinator's" "REFUSED A lesson (a rule, a refused proposal, a retired rule) is recorded by the coordinator alone: team.py lesson coordinator" c16 lesson builder-1 --text "name the file before changing it" --check "none: it is a matter of judgement"
ok "search finds a record of another agent" bash -c "cd '$TMP/builder-2' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py search 'saw output' | grep -q '1 records found'"
ok "finish writes the reflection and the hand-over in one command" bash -c "cd '$TMP/builder-1' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py status builder-1 --task 02 --step '2 Confirm pickup' --doing plan --next post >/dev/null && python3 team.py finish builder-1 --task 02 --result done --subject 'the plan is posted' --ref issue=2 --well planned > '$TMP/fin' && grep -q 'written for coordinator' '$TMP/fin' && ./sync.sh builder-1 fin"
ok "metrics counts the failed and passed rounds" bash -c "cd '$TMP/builder-2' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py metrics | grep -q 'TOTAL: 1 of 3 tasks done; verdicts 1 PASS'"
ok "the same status three times is flagged as looping" bash -c "cd '$TMP/reviewer-1' && for i in 1 2 3; do python3 team.py status reviewer-1 --doing same --next same >/dev/null; done; ./sync.sh reviewer-1 rep >/dev/null; cd '$TMP/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py cycle --strict | grep -q 'looping without progress'"
ok "a reply after an acknowledgement still saves" bash -c "cd '$TMP/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; ID=\$(ls messages | grep builder-1 | tail -1 | sed 's/.json//'); python3 team.py ack coordinator \$ID >/dev/null; python3 team.py send coordinator --to builder-1 --type answer --subject 'the answer once more' --reply-to \$ID >/dev/null && ./sync.sh coordinator again | grep -q 'State saved'"
ok "a role recorded again with another model keeps its lane and effort" bash -c "cd '$TMP/coordinator' && python3 team.py role coordinator --name rx --model a --lane 2 --effort high >/dev/null && python3 team.py role coordinator --name rx --model b >/dev/null && python3 -c 'import json;r=json.load(open(\"config.json\"))[\"roles\"][\"rx\"];assert (r[\"model\"],r[\"lane\"],r[\"effort\"])==(\"b\",\"2\",\"high\")'; R=\$?; git checkout -q -- config.json journal; exit \$R"
ok "a blocked agent is owed to the coordinator as unblock" bash -c "cd '$TMP/release-docs' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py status release-docs --doing verdict --next record --blocked 'the verdict command was refused in my chat' >/dev/null && ./sync.sh release-docs blocked >/dev/null; cd '$TMP/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py cycle | grep -q 'OWED unblock: release-docs'"
refused "an agent other than the coordinator records a question for the owner" run release-docs owner release-docs --ask q --recommend r --default d
ok "a question for the owner is shown once, on the list of what waits for a person, and is no longer owed" bash -c "cd '$TMP/coordinator' && python3 team.py owner coordinator --ask 'May release-docs record its verdict' --recommend yes --default 'the task waits' --waiting release-docs >/dev/null && python3 team.py cycle > o.txt; grep -q '^  answer Q.*May release-docs record its verdict' o.txt && ! grep -q 'OWED unblock' o.txt; R=\$?; rm -f o.txt; exit \$R"
ok "a blocked agent is due nothing; the owner's answer is stored once in the owner's words" bash -c "cd '$TMP/coordinator' && python3 team.py due release-docs && Q=\$(ls owner | head -1 | sed 's/.json//') && python3 team.py owner coordinator --answer \$Q --text 'yes, allow it' >/dev/null && ! python3 team.py owner coordinator --answer \$Q --text again >/dev/null 2>&1 && python3 team.py cycle | grep -q 'OWED unblock: release-docs' && ./sync.sh coordinator owner | grep -q 'State saved'"
ok "the agent clears its blocker and the loop owes no unblock" bash -c "cd '$TMP/release-docs' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py status release-docs --doing waiting --next wait --blocked none >/dev/null && ./sync.sh release-docs clear >/dev/null; cd '$TMP/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; ! python3 team.py cycle | grep -q 'OWED unblock'"
ok "the owner's limit: other tasks are not ready and cannot start; lifting it restores them" bash -c "cd '$TMP/coordinator' && python3 team.py card coordinator 90 --title Extra --goal 'extra works' --reviewer reviewer-1 --requirements R1 --uses none >/dev/null && python3 team.py criterion coordinator 90 --id A1 --text t --check 'run it' --expect 'it prints t' >/dev/null && python3 team.py list-check reviewer-1 90 --result pass --evidence 'read every point' >/dev/null && python3 team.py list-final coordinator 90 --traits 'none: the tool is tested' >/dev/null && python3 team.py list-read reviewer-1 90 >/dev/null && python3 team.py only coordinator --tasks 01 --owner-said 'only task 01' >/dev/null && python3 team.py card coordinator 90 --status 'In progress' --held-by builder-2 2>&1 | grep -q 'owner limited' && python3 team.py cycle | grep -q 'OWNER LIMIT' && python3 team.py only coordinator --lift --owner-said 'go on' >/dev/null && python3 team.py next | grep -q 'READY task 90'; R=\$?; git checkout -q -- . ; git clean -fdq tasks acceptance listchecks; exit \$R"
ok "due answers for a role: a message waiting gives exit 3" bash -c "cd '$TMP/coordinator' && python3 team.py send coordinator --to builder-2 --type info --subject 'hello to you' >/dev/null && python3 team.py due builder-2 | grep -q 'DUE message'; R=\$?; git checkout -q -- . ; git clean -fdq messages; exit \$R"
ok "the health dashboard is there after a save" bash -c "cd '$TMP/coordinator' && ./sync.sh coordinator dash >/dev/null; grep -q 'Project health' DASHBOARD.html && grep -q 'tasks* [a-z]* done' DASHBOARD.html"
ok "with a code host, a task closes only after a second account approved; the author cannot approve" bash -c "cd '$TMP/coordinator' && python3 -c 'import json;c=json.load(open(\"config.json\"));c[\"host\"]=\"github\";c[\"accounts\"]={\"reviewers\":[\"rev\"]};json.dump(c,open(\"config.json\",\"w\"))' && python3 -c 'import team_gate,json;assert team_gate.close_problem(json.load(open(\"config.json\")),\"01\")' && ! python3 team.py approval coordinator 01 --pr 1 --author dev --approver dev --commit abc0001 >/dev/null 2>&1 && ! python3 team.py approval coordinator 01 --pr 1 --author dev --approver stranger --commit abc0001 >/dev/null 2>&1 && python3 team.py approval coordinator 01 --pr 1 --author dev --approver rev --commit abc0001 >/dev/null && python3 -c 'import team_gate,json;assert not team_gate.close_problem(json.load(open(\"config.json\")),\"01\")'; R=\$?; git checkout -q -- config.json journal; git clean -fdq approvals; exit \$R"
ok "a document for people is refused unless it is in plain business language" bash -c "cd '$TMP/coordinator' && D=\$(mktemp -d '$TMP/in.XXXXXXXX') && mkdir -p \$D/docs && python3 -c 'import json;c=json.load(open(\"config.json\"));c[\"business_docs\"]=[\"docs/PRD.md\"];json.dump(c,open(\"config.json\",\"w\"))' && printf '# PRD\n\nThe system which is to be constructed will, subject to the constraints that are enumerated in the sections that follow and to any others that may later be found, provide a means by which operators of the facility can at their discretion begin, halt and observe each of the long running jobs.\n' > \$D/docs/PRD.md && python3 team.py doc coordinator 01 --file docs/PRD.md --state updated --commit abc0001 --root \$D 2>&1 | grep -q 'not in plain business language' && printf '# PRD\n\n## Summary\n\nOperators can start, stop and watch each job. This document says what the system must do.\n' > \$D/docs/PRD.md && python3 team.py doc coordinator 01 --file docs/PRD.md --state updated --commit abc0001 --root \$D | grep -q 'recorded as updated'; R=\$?; git checkout -q -- . ; exit \$R"
ok "plan checks: a repeated goal, a use nobody provides, a person step and the shape of the plan" bash -c "cd '$TMP/coordinator' && for T in 91 92 93; do python3 team.py card coordinator \$T --title T\$T --goal 'the same words' --reviewer reviewer-1 --requirements R1 >/dev/null; python3 team.py criterion coordinator \$T --id A1 --text short >/dev/null; done; python3 team.py card coordinator 92 --needs 91 --uses 'table orders' --person-step 'create the account' >/dev/null; python3 team.py card coordinator 93 --needs 92 >/dev/null; python3 team.py plan > p.txt; grep -q 'task 91 has the same goal as 2 other' p.txt && grep -q \"uses 'table orders', which no task provides\" p.txt && grep -q 'needs a person: create the account. 1 tasks wait' p.txt && grep -q 'fewer than ten words' p.txt && grep -q '^SHAPE' p.txt && python3 team.py card coordinator 91 --status 'In progress' --held-by builder-2 2>&1 | grep -q 'same goal' && python3 team.py card coordinator 91 --goal 'orders can be listed' --provides 'table orders' >/dev/null && ! python3 team.py plan | grep -q 'table orders'; R=\$?; rm -f p.txt; git checkout -q -- . ; git clean -fdq tasks acceptance; exit \$R"
refused "a builder names itself reviewer of the task it holds" run builder-1 card builder-1 02 --reviewer builder-1
refused "a reply to a message that does not exist" run coordinator send coordinator --to builder-1 --type answer --subject 'x y z' --reply-to nothing-here
ok "the start of a project: nothing starts or is handed over until goal, details, two accounts, the owner's agreement and the agreed plan are recorded and the builder has read them" bash -c "D=\$(mktemp -d '$TMP/in.XXXXXXXX') && cp '$TMP'/coordinator/team*.py '$TMP'/coordinator/limits.sh \$D/ && cd \$D && git init -q && T='python3 team.py' && \$T status coordinator --doing a --next b >/dev/null && \$T requirement coordinator --id R1 --text r >/dev/null && \$T card coordinator 95 --title T95 --goal 'one thing works' --reviewer reviewer-1 --requirements R1 --uses none >/dev/null && \$T criterion coordinator 95 --id A1 --text 'an order with two lines is stored and listed again' --check 'run the command' --expect 'the output says so' >/dev/null && \$T list-check reviewer-1 95 --result pass --evidence 'the checker agent read it' >/dev/null && \$T list-final coordinator 95 --traits 'none: the tool is tested' >/dev/null && \$T list-read reviewer-1 95 >/dev/null && \$T project coordinator --name Demo --host github --builders dev1 | grep -c 'MISSING the project has no goal' >/dev/null && \$T cycle | grep -c 'OWED project' >/dev/null && \$T card coordinator 95 --status 'In progress' --held-by builder-2 2>&1 | grep -c 'no reviewer account' >/dev/null && echo 'Details of the work.' > d.md && \$T project coordinator --goal 'Orders can be taken' --done-when 'the shop owner lists an order taken a minute ago' --details d.md --reviewers dev1 | grep -c 'both builder and reviewer' >/dev/null && \$T project coordinator --reviewers rev1 | grep -c 'MISSING the coordinator has not recorded' >/dev/null && \$T send coordinator --to product-manager --type assign --task 95 --subject 'plan the work' 2>&1 | grep -c 'No work is handed over yet' >/dev/null && \$T project coordinator --agreed yes 2>&1 | grep -c 'Record your understanding first' >/dev/null && \$T project coordinator --understanding 'A shop takes and lists orders; payments are out' --agreed 'yes, that is it' | grep -c 'is complete' >/dev/null && \$T send coordinator --to product-manager --type assign --task 95 --subject 'plan the work' | grep -c written >/dev/null && \$T card coordinator 95 --status 'In progress' --held-by builder-2 2>&1 | grep -c 'has not agreed the plan' >/dev/null && \$T project coordinator --plan-agreed 'go' 2>&1 | grep -c 'has not recorded the vision' >/dev/null && \$T vision product-manager --text 'A shop takes orders and lists them again' >/dev/null && \$T project coordinator --plan-agreed 'go' >/dev/null && \$T card coordinator 95 --status 'In progress' --held-by builder-2 2>&1 | grep -c 'builder-2 has not read' >/dev/null && \$T brief builder-2 | grep -c 'READ FIRST' >/dev/null && \$T read builder-2 | grep -c 'GOAL Orders can be taken' >/dev/null && \$T card coordinator 95 --status 'In progress' --held-by builder-2 | grep -c 'held by builder-2' >/dev/null && \$T project coordinator --goal 'Orders and refunds' | grep -c 'agreement is cleared' >/dev/null"
ok "due answers for the coordinator without an error" bash -c "cd '$TMP/coordinator' && python3 team.py due coordinator > d.txt 2>&1; R=\$?; ! grep -q Traceback d.txt && { [ \$R -eq 0 ] || [ \$R -eq 3 ]; }; R=\$?; rm -f d.txt; exit \$R"
ok "five questions that hold work and wait for the owner stop the start of new work" bash -c "cd '$TMP/coordinator' && T='python3 team.py' && for i in 1 2 3 4 5; do \$T owner coordinator --ask \"question \$i\" --recommend yes --default wait --task 03 >/dev/null; done; \$T card coordinator 03 --status 'In progress' --held-by builder-2 2>&1 | grep -q 'questions wait for the owner'; R=\$?; git checkout -q -- . ; git clean -fdq owner journal; exit \$R"
ok "a chat that stored its role cannot write as another role, and can still read" bash -c "cd '$TMP/builder-1' && echo builder-1 > .role && python3 team.py status reviewer-1 --doing x --next y 2>&1 | grep -q 'This chat is builder-1' && python3 team.py brief coordinator >/dev/null; R=\$?; rm -f .role; exit \$R"
ok "a record broken by a failed merge is named with the way to restore it" bash -c "cd '$TMP/coordinator' && echo '<<<<<<< x' > tasks/01.json && python3 team.py brief coordinator 2>&1 | grep -q 'cannot be read'; R=\$?; git checkout -q -- tasks/01.json; exit \$R"
ok "cycle leaves nothing unsaved" bash -c "cd '$TMP/coordinator' && B=\$(git status --porcelain | cksum); python3 team.py cycle >/dev/null; python3 team.py cycle >/dev/null; [ \"\$B\" = \"\$(git status --porcelain | cksum)\" ]"
ok "takeover prints the card, its points and the last status without an error" bash -c "cd '$TMP/builder-1' && python3 team.py takeover builder-1 > t.txt 2>&1; R=\$?; grep -q 'You take over' t.txt && ! grep -q Traceback t.txt; S=\$?; rm -f t.txt; git checkout -q -- . 2>/dev/null; [ \$R -eq 0 ] && [ \$S -eq 0 ]"
ok "qa: only the role qa records a whole-product test; a fail names its defects" bash -c "cd '$TMP/coordinator' && python3 team.py qa coordinator --commit abc1234 --result pass --ran 'all flows' 2>&1 | grep -q 'Only the role qa' && python3 team.py qa qa --commit abc1234 --result fail --ran 'all flows' 2>&1 | grep -q 'names its defects'"
refused "a merge is not recorded for a task without a PASS on one commit" run coordinator landed coordinator 03 --branch dev --pr 9 --commit abc1234
ok "a connection: only the coordinator, never a secret value, passed to infra as a message" bash -c "cd '$TMP/coordinator' && T='python3 team.py' && \$T connect coordinator --name cloud-main --kind aws --where 'key=AK'IA'ABCDEFGHIJKLMNOP' --scope read --owner-said ok 2>&1 | grep -q 'looks like a key' && \$T connect coordinator --name cloud-main --kind aws --where 'environment secret CLOUD_ROLE in the session settings' --scope 'read and deploy in the test account' --owner-said 'use the test account' | grep -q 'written for infra' && \$T inbox infra | grep -q 'Connection cloud-main'; R=\$?; git checkout -q -- . ; git clean -fdq connections messages journal; exit \$R"
refused "an agent other than the coordinator records a connection" run builder-1 connect builder-1 --name x --kind aws --where y --scope z --owner-said ok
refused "a component pattern that is a plain word or a design-pattern name" run product-manager component product-manager --name store --purpose p --paths src/store --pattern Repository
refused "a component pattern that names a design pattern in words" run product-manager component product-manager --name store2 --purpose p --paths src/store2 --pattern "Ports and adapters"
ok "the architecture check says where it cannot see: a component without a pattern" bash -c "D=\$(mktemp -d '$TMP/in.XXXXXXXX') && cp '$TMP'/coordinator/team*.py '$TMP'/coordinator/limits.sh \$D/ && cd \$D && git init -q && mkdir -p src/a && echo x > src/a/f.py && python3 team.py component product-manager --name a --purpose p --paths 'src/a/*' >/dev/null && python3 team.py arch reviewer-1 --root . | grep -q 'CANNOT SEE: component a has no pattern'"
ok "search takes several words and filters" bash -c "cd '$TMP/builder-2' && python3 team.py search 'ran output' --task 01 --kind acceptance | grep -q '1 records found'"
ok "history shows a task from card to verdict" bash -c "cd '$TMP/builder-2' && python3 team.py history 01 > h.txt; grep -q '^TASK 01' h.txt && grep -q 'ACCEPTANCE: 1 of 1' h.txt && grep -q 'DOCUMENTS' h.txt && grep -q 'PASS' h.txt; R=\$?; rm -f h.txt; exit \$R"
ok "plan names the requirement no task covers" bash -c "cd '$TMP/builder-2' && python3 team.py plan | grep -q 'PLAN requirement R2 is covered by no task'"
ok "show gives an agent its context" bash -c "cd '$TMP/builder-1' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py show builder-1 | grep -q newest_lessons"
ok "board lists the requirement no task covers" bash -c "cd '$TMP/coordinator' && python3 -c \"import json; d=json.load(open('board.json')); assert d['requirements_without_task']==['R2'], d\""
ok "board lists task 03 as ready" bash -c "cd '$TMP/coordinator' && python3 -c \"import json; d=json.load(open('board.json')); assert d['ready_not_assigned']==['03'], d['ready_not_assigned']\""
refused "a blocker without saying what is needed" run builder-2 send builder-2 --to coordinator --type blocker --task 03 --subject 'I am stuck'
ok "builder-2 records that it is free" run builder-2 status builder-2 --doing waiting --next "wait for a task"
ok "builder sends an escalation with need and tried" run builder-2 send builder-2 --to coordinator --type escalation --subject "cannot reach the test server" --need "access or another server" --tried "retried twice"
ok "builder saves" save builder-2
ok "cycle lists the escalation first and exits 3 in strict mode" bash -c "cd '$TMP/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py cycle --strict > out.txt; [ \$? -eq 3 ] && grep -m1 OWED out.txt | grep -q escalation && grep -q 'OWED assign' out.txt && grep -q 'GOAL: 1 of 3' out.txt; R=\$?; rm -f out.txt; exit \$R"
ok "coordinator replies, assigns, and nothing is owed" bash -c "cd '$TMP/coordinator' && ID=\$(ls messages | grep builder-2 | tail -1 | sed 's/.json//') && for M in \$(python3 team.py inbox coordinator | grep -o '\"id\": \"[^\"]*' | cut -c8-); do python3 team.py ack coordinator \$M >/dev/null; done; python3 team.py send coordinator --to builder-2 --type answer --subject 'use the second server' --reply-to \$ID >/dev/null && python3 team.py card coordinator 03 --requirements R2 --status 'In progress' --step '2 Confirm pickup' --held-by builder-2 >/dev/null && python3 team.py card coordinator 02 --held-by builder-1 --next build >/dev/null && python3 team.py cycle --strict >/dev/null && ./sync.sh coordinator cycle"
refused "a sent message changed by hand" bash -c "cd '$TMP/builder-1' && F=\$(ls messages/*builder-1*.json | head -1) && [ -n \"\$F\" ] && perl -pi -e 's/the plan/changed/' \$F && ./sync.sh builder-1 bad; git checkout -q -- messages"
refused "an acceptance result changed by hand" bash -c "cd '$TMP/builder-1' && perl -pi -e 's/\"passes\": true/\"passes\": false/' acceptance/01.json && ./sync.sh builder-1 bad; git checkout -q -- acceptance"
refused "another agent's status changed by hand" bash -c "cd '$TMP/builder-1' && perl -pi -e 's/\"blocked\": \"none\"/\"blocked\": \"zzz\"/' status/reviewer-1.json && ./sync.sh builder-1 bad; git checkout -q -- status"
refused "the tool changed by an agent" bash -c "cd '$TMP/builder-1' && echo '# x' >> team.py && ./sync.sh builder-1 bad; git checkout -q -- team.py"
refused "a record deleted" bash -c "cd '$TMP/builder-1' && git pull -q --rebase origin team-state 2>/dev/null; rm tasks/03.json && ./sync.sh builder-1 bad; git checkout -q -- tasks"
( cd "$TMP/builder-1" && python3 team.py status builder-1 --doing a --next b >/dev/null ); ( cd "$TMP/builder-2" && python3 team.py status builder-2 --doing a --next b >/dev/null )
( cd "$TMP/builder-1" && ./sync.sh builder-1 race >/dev/null 2>&1 ) & ( cd "$TMP/builder-2" && ./sync.sh builder-2 race >/dev/null 2>&1 ); wait
ok "two agents saving at the same moment both land" bash -c "cd '$TMP/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; ls status | grep -c builder | grep -q 2"
ok "coordinator creates task 04 and does not say what it uses" bash -c "cd '$TMP/coordinator' && python3 team.py card coordinator 04 --title Four --goal 'four works' --reviewer reviewer-1 --requirements R1 >/dev/null && python3 team.py criterion coordinator 04 --id A1 --text 'the four command prints ok when it is run with no arguments at all' --check 'run the command' --expect 'the output says so' >/dev/null && ./sync.sh coordinator four | grep -q 'State saved'"
save coordinator >/dev/null; run product-manager list-check product-manager 04 --result pass --evidence "the checker agent read every point" >/dev/null; save product-manager >/dev/null; run coordinator list-final coordinator 04 --traits 'none: the tool is tested' >/dev/null; save coordinator >/dev/null
run reviewer-1 list-read reviewer-1 04 >/dev/null; save reviewer-1 >/dev/null
has "a task whose card never said what it uses does not start" "the card lacks what it uses from other tasks" run coordinator card coordinator 04 --status "In progress" --held-by builder-2
has "... next gives the same reason" "WAITS task 04: the card lacks what it uses from other tasks" run coordinator next
has "... and the loop owes it as a plan problem" "task 04 is next in line but has no statement of what it uses" run coordinator cycle
has "the product manager does not change the goal of a card it does not hold" "sets --needs, --uses and --provides only" run product-manager card product-manager 04 --goal "another goal"
refused "the product manager does not state what a task in work uses" run product-manager card product-manager 03 --uses none
refused "a builder does not state what a task uses" run builder-1 card builder-1 04 --uses none
ok "the product manager states what a Specified task needs, uses and provides" run product-manager card product-manager 04 --needs 01 --uses none --provides "the four command"
ok "... and saves it" save product-manager
ok "... then the task starts, and the card stores its builder" bash -c "cd '$TMP/coordinator' && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py card coordinator 04 --status 'In progress' --step '2 Confirm pickup' --held-by builder-2 >/dev/null && grep -q '\"builder\": \"builder-2\"' tasks/04.json; R=\$?; git checkout -q -- . ; exit \$R"
# --- cases from the line-by-line review: a second, small state of its own ---
M="$TMP/m"; mkdir -p "$M"; git init -q --bare "$M/remote.git"; git init -q -b team-state "$M/seed"
cp "$SRC"/team*.py "$SRC"/sync.sh "$SRC"/gate.sh "$ROOMY" "$SRC"/.gitattributes "$SRC"/.gitignore "$M/seed/"
( cd "$M/seed" && git add -A && git -c user.email=t@t -c user.name=t commit -qm seed && git push -q "$M/remote.git" team-state ) 2>/dev/null
for R in coordinator builder-1 reviewer-1; do git clone -q -b team-state "$M/remote.git" "$M/$R" 2>/dev/null
  git -C "$M/$R" config user.email t@t; git -C "$M/$R" config user.name "$R"; done
mt()    { local role="$1"; shift; ( cd "$M/$role" && python3 team.py "$@" 2>&1 ); }
mpull() { git -C "$M/$1" pull -q --rebase origin team-state 2>/dev/null; }
msave() { ( cd "$M/$1" && ./sync.sh "$1" test 2>&1 ); }
mt coordinator status coordinator --doing plan --next assign >/dev/null
mt coordinator card coordinator 01 --title Base --goal "base works" --reviewer reviewer-1 --uses none >/dev/null
mt coordinator card coordinator 02 --title Later --goal "later works" --reviewer reviewer-1 --uses none >/dev/null
for T in 01 02; do mt coordinator criterion coordinator $T --id A1 --text "the base command prints ok when it is run with no arguments at all" --check "run the command" --expect "the output says so" >/dev/null; done
msave coordinator >/dev/null; mpull reviewer-1; for T in 01 02; do mt reviewer-1 list-check reviewer-1 $T --result pass --evidence "the checker agent read every point" >/dev/null; done; msave reviewer-1 >/dev/null; mpull coordinator
for T in 01 02; do mt coordinator list-final coordinator $T --traits 'none: the tool is tested' >/dev/null; done
msave coordinator >/dev/null; mpull reviewer-1; for T in 01 02; do mt reviewer-1 list-read reviewer-1 $T >/dev/null; done; msave reviewer-1 >/dev/null; mpull coordinator
mt coordinator card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next go >/dev/null
msave coordinator >/dev/null; mpull builder-1; mpull reviewer-1
mt builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing a --next b >/dev/null
mt builder-1 send builder-1 --to coordinator --type question --task 01 --subject "question number one" --need n >/dev/null; msave builder-1 >/dev/null
mpull coordinator; mt coordinator clear coordinator builder-1 >/dev/null
mt builder-1 send builder-1 --to coordinator --type info --task 01 --subject "a second report" >/dev/null
ok "two roles change one status record in the same window: the first save lands" bash -c "cd '$M/builder-1' && ./sync.sh builder-1 t | grep -q 'State saved'"
ok "... and the second save lands too, instead of being locked out for ever" bash -c "cd '$M/coordinator' && ./sync.sh coordinator t | grep -q 'State saved'"
ok "... and the first role can still save afterwards" bash -c "cd '$M/builder-1' && python3 team.py send builder-1 --to coordinator --type info --task 01 --subject 'a third report' >/dev/null && ./sync.sh builder-1 t | grep -q 'State saved'"
refused "finish with a reference that is not name=value changes nothing" mt builder-1 finish builder-1 --task 01 --result done --subject "a b c" --well w --ref nolink
ok "... the card is still with the builder after the refused finish" bash -c "grep -q '\"held_by\": \"builder-1\"' '$M/builder-1/tasks/01.json'"
BEFORE=$(ls "$M/builder-1/messages" | wc -l)
refused "a reply to a message that does not exist" mt builder-1 send builder-1 --to coordinator --type answer --task 01 --subject "a b c" --reply-to 20000101T000000Z-nobody-0000
ok "... and no message was written by the refused reply" bash -c "[ \$(ls '$M/builder-1/messages' | wc -l) = $BEFORE ]"
refused "a task that was never started cannot be verified" mt reviewer-1 verify reviewer-1 02 --id A1 --passes yes --evidence e --commit abc1234
ok "a record changed by hand and committed by hand is still caught at the save" bash -c "cd '$M/builder-1' && sed -i.bak 's/\"passes\": false/\"passes\": true/' acceptance/01.json && rm -f acceptance/01.json.bak && git commit -qam hand && ! ./sync.sh builder-1 t | grep -q 'State saved'"
ok "... and the way back is named and works" bash -c "cd '$M/builder-1' && git reset -q --hard origin/team-state && python3 team.py check builder-1 >/dev/null"
ok "an approval record written by hand by the builder is not saved" bash -c "cd '$M/builder-1' && mkdir -p approvals && echo '{\"task\": \"01\", \"pr\": \"1\", \"author\": \"a\", \"approver\": \"b\", \"commit\": \"abc\", \"by\": \"builder-1\"}' > approvals/01.json && ! ./sync.sh builder-1 t | grep -q 'State saved'"
# --- 3.1: what the tool routes itself is saved by the role that wrote it; the board files; the push that lost ---
( cd "$M/builder-1" && rm -rf ./approvals && git reset -q --hard origin/team-state ); mpull coordinator; mpull reviewer-1
mt builder-1 card builder-1 01 --step "3 Report" >/dev/null
mt builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well w --ref issue=1 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" >/dev/null; msave builder-1 >/dev/null
mpull coordinator; mt coordinator card coordinator 01 --status "In review" --step "5 Independently verify" --held-by reviewer-1 --next verify >/dev/null; msave coordinator >/dev/null; mpull reviewer-1
mt reviewer-1 verify reviewer-1 01 --id A1 --passes no --evidence "no output at all" --commit c000001 >/dev/null
mt reviewer-1 finish reviewer-1 --task 01 --result "NOT PASS" --subject "one defect found" --well w --ref issue=1 --defect "acceptance: defect 1 of the list" --followup "the help text names an option that does not exist" >/dev/null
has "a routed verdict, its assign to the builder and its follow-up card are saved by the reviewer" "State saved" msave reviewer-1
mpull coordinator; mpull builder-1
has "... the follow-up card carries the finding as its goal and names the verdict" '"followup_of": "[0-9TZ]*-reviewer-1-' cat "$M/coordinator/tasks/01-f1.json"
has "... and the plan owes it a reviewer, an acceptance list and what it uses" "task 01-f1 is next in line but has no reviewer, no acceptance list, no statement of what it uses" mt coordinator cycle
mt builder-1 finish builder-1 --task 01 --result done --subject "the defect is fixed" --well w --ref issue=1 --fixed "1=c000002" >/dev/null
has "a routed fix and its assign to the reviewer are saved by the builder" "State saved" msave builder-1
mpull reviewer-1
has "... the reviewer is due the card without a move by the coordinator" "DUE task 01 at step 5 Independently verify" mt reviewer-1 due reviewer-1
refused "a card given to another role by hand is still refused at the save" bash -c "cd '$M/reviewer-1' && sed -i.bak 's/\"held_by\": \"reviewer-1\"/\"held_by\": \"builder-2\"/' tasks/01.json && rm -f tasks/01.json.bak && ./sync.sh reviewer-1 t; git checkout -q -- tasks"
refused "a message to another agent written by hand is still refused at the save" bash -c "cd '$M/reviewer-1' && python3 -c \"import json,glob; m=json.load(open(sorted(glob.glob('messages/*reviewer-1*'))[0])); m.update(id='20200101T000000Z-reviewer-1-0000', to='builder-1', type='info'); json.dump(m, open('messages/'+m['id']+'.json','w'))\" && ./sync.sh reviewer-1 t; rm -f messages/20200101T000000Z-reviewer-1-0000.json"
refused "a follow-up card written by hand, citing nothing, is still refused at the save" bash -c "cd '$M/reviewer-1' && sed 's/\"followup_of\": \"[^\"]*\"/\"followup_of\": \"nothing\"/; s/01-f1/01-f9/' tasks/01-f1.json > tasks/01-f9.json && ./sync.sh reviewer-1 t; rm -f tasks/01-f9.json"
ok "a dry run in a shared state leaves git with nothing to save" bash -c "cd '$M/reviewer-1' && B=\$(git status --porcelain | cksum) && python3 team.py --dry-run status reviewer-1 --doing verifying --next verdict | grep -q 'It would write: .*status/reviewer-1.json' && [ \"\$B\" = \"\$(git status --porcelain | cksum)\" ]"
ok "a copy from before 3.1 that still tracks the board files stops tracking them at its next save" bash -c "cd '$M/coordinator' && python3 team.py board >/dev/null && git add -f BOARD.md board.json && git commit -qm old && python3 team.py status coordinator --doing a --next c >/dev/null && ./sync.sh coordinator t | grep -q 'State saved' && [ -z \"\$(git ls-files BOARD.md board.json)\" ] && [ -f BOARD.md ] && [ -z \"\$(git ls-tree -r --name-only origin/team-state | grep -i '^board')\" ]"
# The other save arrives while this one is on its way: the server takes it first, and git refuses the second.
printf '#!/bin/sh\n[ -e once ] && exit 0\ntouch once; echo "raw error of the server" >&2; unset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES\nexport GIT_AUTHOR_NAME=o GIT_AUTHOR_EMAIL=o@o GIT_COMMITTER_NAME=o GIT_COMMITTER_EMAIL=o@o\ngit update-ref refs/heads/team-state "$(git commit-tree -p team-state -m other "team-state^{tree}")"\n' > "$M/remote.git/hooks/pre-receive"; chmod +x "$M/remote.git/hooks/pre-receive"
mt coordinator status coordinator --doing b --next c >/dev/null; LOST=$(msave coordinator)
has "a push that lost against another save says so in plain words and tries again" "Another agent saved first; trying again." echo "$LOST"
has "... and the save lands" "State saved" echo "$LOST"
lacks "... without the raw error of git" "raw error\|rejected\|error:" echo "$LOST"
rm -f "$M/remote.git/hooks/pre-receive"
# --- 3.1: a state from before 3.1 keeps working: cards without uses and builder, verdicts without a defect count ---
U="$TMP/u"; mkdir -p "$U"; cp "$SRC"/team*.py "$ROOMY" "$U/"; ( cd "$U" && git init -q )
ut() { ( cd "$U" && python3 team.py "$@" 2>&1 ); }
strip() { ( cd "$U" && python3 -c "
import json, glob, sys
for p in glob.glob(sys.argv[1]):
    r = json.load(open(p)); [r.pop(k, None) for k in sys.argv[2:]]; json.dump(r, open(p, 'w'), indent=2)" "$@" ); }
ut status coordinator --doing plan --next assign >/dev/null
ut card coordinator 40 --title Forty --goal "forty works" --reviewer reviewer-1 >/dev/null
ut criterion coordinator 40 --id A1 --text "the forty command prints ok when it is run with no arguments at all" --check "run the command" --expect "the output says so" >/dev/null
lok ut 40
strip "tasks/40.json" uses
ok "a card from before 3.1, with no entry for what it uses, still starts" ut card coordinator 40 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next go
ut card builder-1 40 --step "3 Report" >/dev/null
strip "tasks/40.json" builder; strip "tasks/40.json" rules; strip "tasks/40.json" frozen   # a card that started before these rules has no mark of them
ok "... its first report needs no fault count" ut finish builder-1 --task 40 --result done --subject "the report is posted" --well w --ref issue=4
ut card coordinator 40 --status "In review" --step "5 Independently verify" --held-by reviewer-1 --next verify >/dev/null
ut verify reviewer-1 40 --id A1 --passes no --evidence "no output at all" --commit c000001 >/dev/null
ok "... its NOT PASS finds the builder in the journal and goes back to it" bash -c "cd '$U' && python3 team.py finish reviewer-1 --task 40 --result 'NOT PASS' --subject 'one defect found' --well w --ref pr=4 --ref commit=c000001 --defect 'acceptance: defect 1 of the list' >/dev/null && grep -q '\"held_by\": \"builder-1\"' tasks/40.json"
strip "messages/*reviewer-1*" defects seq routed_to; strip "messages/*" seq
ok "a fix after a verdict from before 3.1, which has no defect count, needs no --fixed" ut finish builder-1 --task 40 --result done --subject "the defect is fixed" --well w --ref issue=4
ut verify reviewer-1 40 --id A1 --passes yes --evidence "ran it, saw ok" --commit c000002 >/dev/null
sleep 1   # records from before 3.1 carry no place in the order of their task: the time in their id orders them
ut finish reviewer-1 --task 40 --result PASS --subject "every point passes" --well w --ref issue=4 >/dev/null
strip "messages/*" seq; strip "tasks/40.json" builder uses
has "a PASS from before 3.1, which names no commit, still counts for the merge" "recorded as merged" ut landed coordinator 40 --branch dev --pr 4 --commit a000004
has "... and history, metrics and the loop read the old records" "TOTAL: 0 of 1 tasks done; verdicts 1 PASS, 1 NOT PASS" bash -c "cd '$U' && python3 team.py history 40 >/dev/null && python3 team.py cycle >/dev/null; python3 team.py metrics"
# --- cases from the coherence review of the instruction files: two small states without a remote ---
X="$TMP/x"; mkdir -p "$X"; cp "$SRC"/team*.py "$ROOMY" "$X/"; ( cd "$X" && git init -q )
xt() { ( cd "$X" && python3 team.py "$@" 2>&1 ); }
xt status coordinator --doing plan --next assign >/dev/null
xt card coordinator 10 --title Ten --goal "ten works" --reviewer reviewer-1 --uses none >/dev/null
xt criterion coordinator 10 --id A1 --text "the ten command prints ok when it is run with no arguments at all" --check "run the command" --expect "the output says so" >/dev/null
xt criterion coordinator 10 --id A2 --text "the ten command refuses an unknown option with one plain error line" --check "run the command" --expect "the output says so" >/dev/null
lok xt 10
xt card coordinator 10 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next go >/dev/null
has "work without a task card is not handed over, and the refusal names the info message" "--type info" xt finish product-manager --task none --result done --subject "the plan is ready" --well w --ref doc=docs/TASKS.md
has "... the same for a hand-over message without a card" "--type info" xt send product-manager --to coordinator --type handover --subject "the plan is ready" --ref doc=docs/TASKS.md
has "a role that does not hold the card is told how to report other work on it" "--type info --task 10" xt finish release-docs --task 10 --result done --subject "documents are ready" --well w --ref pr=2 --ref commit=c000000
xt card builder-1 10 --step "3 Report" >/dev/null
xcard() { ( cd "$X" && python3 -c "import json; c=json.load(open('tasks/10.json')); print(c['held_by'], '|', c['step'], '|', c['status'])" ); }
xack() { local id; for id in $(xt inbox "$1" | grep -o '"id": "[^"]*' | cut -c8-); do xt ack "$1" "$id" >/dev/null; done; }
REP=(finish builder-1 --task 10 --result done --well w --ref pr=1)
has "a subject of fewer than three words is refused" "three words or more" xt "${REP[@]}" --subject report --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=2 caught=2 chosen-by=reviewer-1"
has "a report on a pull request without its head commit is refused" "add --ref commit=<sha>" xt "${REP[@]}" --subject "the report is posted" --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=2 caught=2 chosen-by=reviewer-1"
has "the first report of a code task without its planted-fault count is refused" "add --faults" xt "${REP[@]}" --subject "the report is posted" --ref commit=c000001
has "... faults chosen by the author are refused" "chosen by builder-1, which is the author of the code" xt "${REP[@]}" --subject "the report is posted" --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=2 caught=2 chosen-by=builder-1"
has "... no planted fault is no proof" "at least one planted" xt "${REP[@]}" --subject "the report is posted" --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=0 caught=0 chosen-by=reviewer-1"
has "... faults the tests missed must be named" "add --survivors" xt "${REP[@]}" --subject "the report is posted" --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=3 caught=2 chosen-by=reviewer-1"
ok "... and the refused reports left no reflection and no message behind" bash -c "! ls '$X/reflections' '$X/messages' 2>/dev/null | grep -q builder-1"
has "--dry-run runs every check and says what it would write" "DRY RUN: nothing was written. It would write: .*messages/.*builder-1.*(new).*tasks/10.json (changed)" xt --dry-run "${REP[@]}" --subject "the report is posted" --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=3 caught=2 chosen-by=reviewer-1" --survivors "an off-by-one in the pager"
ok "... and it wrote nothing: no message, and the card is still with the builder" bash -c "! ls '$X/messages' 2>/dev/null | grep -q builder-1 && grep -q '\"held_by\": \"builder-1\"' '$X/tasks/10.json'"
has "... a refused command is refused in a dry run too" "REFUSED" xt "${REP[@]}" --dry-run --subject "the report is posted"
ok "the first report with its fault count and its survivors is handed over" xt "${REP[@]}" --subject "the report is posted" --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=3 caught=2 chosen-by=reviewer-1" --survivors "an off-by-one in the pager"
has "... the record carries the count" '"planted": 3' bash -c "cat '$X'/messages/*builder-1*"
has "a report that came back: with no open question its next move is the standard one, by one command" "OWED route: 1 card takes the standard move: team.py route coordinator --all" xt cycle
xack coordinator; xt card coordinator 10 --status "In review" --step "5 Independently verify" --held-by reviewer-1 --next verify >/dev/null
xt verify reviewer-1 10 --id A1 --passes yes --evidence "ran it, saw ok" --commit c000001 >/dev/null; xt verify reviewer-1 10 --id A2 --passes yes --evidence "ran it, saw the error" --commit c000002 >/dev/null
VER=(finish reviewer-1 --task 10 --well w --ref pr=1)
refused "a PASS on two different commits is refused by finish" xt "${VER[@]}" --result PASS --subject "every point passes" --ref commit=c000002
ok "... and the refused finish left no reflection behind" bash -c "! ls '$X/reflections' 2>/dev/null | grep -q reviewer-1"
xt verify reviewer-1 10 --id A2 --passes no --evidence "no error line" --commit c000001 >/dev/null
has "a NOT PASS without its defects, each with its class, is refused" "names each defect with its class: --defect" xt "${VER[@]}" --result "NOT PASS" --subject "two defects found" --ref commit=c000001
has "... a defect count on another result is refused" "belong to a verdict of NOT PASS" xt "${VER[@]}" --result done --subject "two defects found" --ref commit=c000001 --defect "acceptance: defect 1 of the list" --defect "acceptance: defect 2 of the list"
ok "a NOT PASS with its defect count is handed over" xt "${VER[@]}" --result "NOT PASS" --subject "two defects found" --ref commit=c000001 --defect "acceptance: defect 1 of the list" --defect "acceptance: defect 2 of the list"
has "... the tool gives the card back to its builder at step 3 itself" "builder-1 | 3 Report | In progress" xcard
xt board >/dev/null
has "dashboard after one NOT PASS: an open page reads the file again by itself, the task shows 1 review and 1 of 2 points passed, and the verdict is under latest activity" "ok" python3 - "$X/DASHBOARD.html" <<'PY'
import re, sys
page = open(sys.argv[1]).read()
assert '<meta http-equiv="refresh" content="30">' in page, "no refresh tag"
work = page.split('id="work"')[1].split("</details>")[0]
heads = re.findall(r"<th[^>]*>([^<\n]+)", work)
row = next(r for r in work.split("<tr>")[1:] if 'href="#' in r and ">10<" in r)
cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.split(r"<td[^>]*>", row)[1:]]
assert cells[heads.index("Reviews")] == "1", cells
assert cells[heads.index("Points passed")] == "1 of 2", cells
assert heads.index("Last change") == len(heads) - 1 and re.match(r"\d{4}-\d\d-\d\d", cells[-1]), cells
latest = page.split("<h2>Latest activity</h2>")[1].split("</ul>")[0]
assert "two defects found" in latest and "reviewer-1" in latest and "checked acceptance point A2: does not pass" in latest, latest[:600]
assert latest.count("<li>") <= 12, latest.count("<li>")
print("ok")
PY
has "... and writes the builder its assign, which cites the verdict" '"for": "fix", "cites": "[0-9TZ]*-reviewer-1-' xt inbox builder-1
has "... the coordinator has a copy to acknowledge" "OWED info: .*two defects found. The tool gave the card to builder-1" xt cycle
lacks "... and no card to route" "OWED route" xt cycle
lacks "one failed round does not yet ask for another approach" "OWED approach" xt cycle
xack coordinator; xack builder-1
FIX=(finish builder-1 --task 10 --result done --well w --ref pr=1 --ref commit=c000003 --subject "both defects are answered")
has "a fix without --fixed is refused" "defects \[1, 2\] have no answer" xt "${FIX[@]}"
has "... a fix that skips a defect is refused" "defects \[2\] have no answer" xt "${FIX[@]}" --fixed "1=c000003"
has "... declined needs its reason" "declined with the reason" xt "${FIX[@]}" --fixed "1=c000003,2=declined:"
ok "a fix that answers every defect is handed over" xt "${FIX[@]}" --fixed "1=c000003, 2=declined: the option is documented, see the guide"
has "... the tool gives the card to the reviewer at step 5 itself" "reviewer-1 | 5 Independently verify | In review" xcard
has "... and writes the reviewer its assign, which cites the fix" '"for": "verify", "cites": "[0-9TZ]*-builder-1-' xt inbox reviewer-1
has "... the record keeps each answer" '"2": "declined: the option is documented, see the guide"' bash -c "cat '$X'/messages/*builder-1*"
xack coordinator; xack reviewer-1
has "round 2 with more defects than round 1 is refused: the list is closed" "the list is closed; 3 is more" xt "${VER[@]}" --result "NOT PASS" --subject "three defects now" --ref commit=c000003 --defect "acceptance: defect 1 of the list" --defect "acceptance: defect 2 of the list" --defect "acceptance: defect 3 of the list"
has "... a finding outside the list would become a follow-up card" "tasks/10-f1.json (new)" xt --dry-run "${VER[@]}" --result "NOT PASS" --subject "one defect is left" --ref commit=c000003 --defect "acceptance: defect 1 of the list" --followup "the help text names an option that does not exist"
ok "... unless the reviewer says why it is severe" xt "${VER[@]}" --result "NOT PASS" --subject "three defects now" --ref commit=c000003 --defect "acceptance: defect 1 of the list" --defect "acceptance: defect 2 of the list" --defect "acceptance: defect 3 of the list" --severe "an order is lost when two are saved at once"
lacks "two failed rounds: a card of this version is asked for a new design by its builder, after rethink_after of them, and the coordinator owes nothing" "OWED approach" xt cycle
python3 -c "import json, sys; c = json.load(open(sys.argv[1])); c['rules'] = 3; json.dump(c, open(sys.argv[1], 'w'))" "$X/tasks/10.json"
has "... a card of the version before: the approach must change" "OWED approach: task 10 failed verification 2 times or more" xt cycle
has "M14: ... and the line ends with the three questions" "OWED approach: .*is there a reference, is the list of exceptions closed, is the comparison exact?$" xt cycle
xt decide coordinator --task 10 --asked-by reviewer-1 --question "two failed rounds" --decision "store orders one at a time" --reason "the lock was the cause" >/dev/null
lacks "... a recorded decision settles it" "OWED approach" xt cycle
xack coordinator; xack builder-1
ok "the second fix answers the three defects of the latest verdict" xt finish builder-1 --task 10 --result done --well w --ref pr=1 --ref commit=c000004 --subject "all three are fixed" --fixed "1=c000004,2=c000004,3=c000004"
xack coordinator; xack reviewer-1
for P in A1 A2; do xt verify reviewer-1 10 --id $P --passes yes --evidence "ran it again" --commit c000004 >/dev/null; done
ok "a PASS still goes to the coordinator" xt "${VER[@]}" --result PASS --subject "every point passes" --ref commit=c000004
has "after PASS the loop names the merge: the reviewer's verified points are the acceptance, with no accept step of its own" "this project has no merger, so you merge .* at commit c000004 into dev" xt cycle
lacks "... and it sends the card to no product manager first" "held-by product-manager" xt cycle
xack coordinator; xt card coordinator 10 --held-by product-manager --next accept >/dev/null
xt finish product-manager --task 10 --result done --subject "accepted on the verified commit" --well w --ref pr=1 --ref commit=c000004 >/dev/null
has "accepted work in a project without a merger: the coordinator merges" "this project has no merger, so you merge .* at commit c000004 into dev" xt cycle
refused "the product manager does not record a merge" xt landed product-manager 10 --branch dev --pr 1 --commit a000001
refused "a builder does not record a merge" xt landed builder-1 10 --branch dev --pr 1 --commit a000001
xt status merger --doing "waiting" --next "wait for a merge" >/dev/null
has "accepted work in a project with a merger goes to the merger" "OWED route: 1 card takes the standard move" xt cycle
xack coordinator
has "a moved head: a report names another commit than the PASS stands on, and the reviewer is sent the difference" "reviewer-1 was sent the difference to check" xt send builder-1 --to coordinator --type info --task 10 --subject "one more commit pushed" --ref pr=1 --ref commit=c000005
has "... as an assign that names both commits" "moved to commit c000005 after your PASS on c000004: check the difference only" xt inbox reviewer-1
xt send builder-1 --to coordinator --type info --task 10 --subject "the same commit again" --ref pr=1 --ref commit=c000005 >/dev/null
ok "... the same head reported twice sends it once" bash -c "[ \$(cd '$X' && python3 team.py inbox reviewer-1 | grep -c difference) = 1 ]"
has "... and that PASS no longer counts for the merge" "moved to commit c000005 after the PASS on c000004" xt landed coordinator 10 --branch dev --pr 1 --commit a000001
for P in A1 A2; do xt verify reviewer-1 10 --id $P --passes yes --evidence "read the difference, ran it again" --commit c000005 >/dev/null; done
xack coordinator; xack reviewer-1
refused "the points alone are no verdict: after the return to Verify the merge waits for the reviewer's new PASS" xt landed coordinator 10 --branch dev --pr 1 --commit a000001 --head c000005
ok "the reviewer gives its PASS on the new head" xt finish reviewer-1 --task 10 --result PASS --subject "the difference is checked" --well w --ref pr=1 --ref commit=c000005
xack coordinator
ok "the coordinator records the merge into the development branch once the points pass on the new head" xt landed coordinator 10 --branch dev --pr 1 --commit a000001 --head c000005
lacks "... a report after the merge sends nothing" "was sent the difference" xt send builder-1 --to coordinator --type info --task 10 --subject "the branch was deleted" --ref pr=1 --ref commit=c000006
xack coordinator
has "merged work: the loop gives the command that closes the task" "OWED route: 1 card takes the standard move" xt cycle
has "history shows the verified commit" "Verified on commit: \['c000005'\]" xt history 10
has "history shows that no approval is recorded" "APPROVAL: none recorded" xt history 10
has "history shows the merge" "MERGED: into dev at a000001 (request 1) by coordinator" xt history 10
has "closing a task writes each document owner its assign" "Documents assign written for \['product-manager', 'release-docs'\]" xt card coordinator 10 --status Closed --held-by coordinator --next documents
has "... release-docs is told its files" "Documents for task 10: record \['README.md', 'docs/GUIDE.md', 'CHANGELOG.md', 'docs/TASKS.md'\]" xt inbox release-docs
has "... and it is due them" "DUE documents of task 10" xt due release-docs
lacks "... so the coordinator owes no documents assign" "OWED documents" xt cycle
lacks "... and is not told to give a closed card to a next role" "OWED route" xt cycle
for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md docs/PRD.md docs/ARCHITECTURE.md; do xt doc coordinator 10 --file $F --state no-change --reason "nothing a user sees changed" >/dev/null; done
xt docs-check reviewer-1 10 --evidence "every sentence that says it works is in the verdict" >/dev/null
xt card coordinator 10 --status Done --step "8 Select next work" --held-by coordinator --next none >/dev/null
has "with nothing else recorded, every task done is the goal met" "GOAL MET" xt cycle
xt setting coordinator --key merge --value '{"dev": "dev", "main": "trunk"}' >/dev/null; xt setting coordinator --key main_after --value task >/dev/null
has "a settings file that names no code host: the host is unknown, never local" "CODE HOST unknown" bash -c "cd '$X' && python3 team.py project coordinator --name X --goal 'ten works' >/dev/null; python3 team.py read coordinator"
has "... the missing setting is owed, with the command that records it" "OWED project: .*the code host is not recorded" xt cycle
has "... and the second-account approval is still required for a merge" "REFUSED Task 10 cannot be merged: no approval by a second account" xt landed coordinator 10 --branch trunk --pr 2 --commit a000002 --owner-said yes
( cd "$X" && python3 - <<'PY'
import json
c = json.load(open("config.json")); c.pop("project"); c["host"] = "local"; json.dump(c, open("config.json", "w"))
PY
)
has "work that must go to the main branch and is not there: the goal is not met" "GOAL NOT MET YET: every task is done, but tasks \['10'\] are not on trunk" xt cycle
lacks "... and GOAL MET is not printed" "GOAL MET:" xt cycle
xt send coordinator --to merger --type assign --task 10 --subject "merge into trunk" --ref for=main >/dev/null
has "without a code host the merge into the main branch, which is named from the settings, waits for the owner" "bring the finished work to the branch trunk, which only you change" xt cycle
xt setting coordinator --key host --value github >/dev/null
has "... with one it is owed, and an assign never hides it" "OWED main: tasks \['10'\] are done but not on trunk" xt cycle
xt setting coordinator --key host --value local >/dev/null
xt setting coordinator --key main_after --value release >/dev/null
refused "a merge into the main branch, whatever its name, needs the owner's words" xt landed coordinator 10 --branch trunk --pr 2 --commit a000002
xt setting coordinator --key main_after --value task >/dev/null
ok "... unless the setting main_after = task allows it" xt landed coordinator 10 --branch trunk --pr 2 --commit a000002 --head c000005
has "... and the record says on what the merge rests" "main_after = task" cat "$X/landed/10--trunk.json"
has "once it is on the main branch the goal is met" "GOAL MET" xt cycle
xt setting coordinator --key required_docs.docs/RUNBOOK.md --value infra >/dev/null
has "a document made required later is not owed for a task that was done before" "GOAL MET" xt cycle
has "... the done task carries a record that says why" "not a required document when this task was done" cat "$X/docs/10.json"
xt board >/dev/null
ok "the dashboard shows what is on the main branch" grep -q "On the main branch</dt><dd>1</dd>" "$X/DASHBOARD.html"
Y="$TMP/y"; mkdir -p "$Y"; cp "$SRC"/team*.py "$ROOMY" "$Y/"; ( cd "$Y" && git init -q )
yt() { ( cd "$Y" && python3 team.py "$@" 2>&1 ); }
yt status coordinator --doing intake --next "ask the owner" >/dev/null
yt project coordinator --name Demo --goal "Orders can be taken" >/dev/null
has "an open intake is owed" "OWED project" yt cycle
yt owner coordinator --ask "Who will see what when it is done?" --recommend "the shop owner lists an order" --default "work waits" >/dev/null
lacks "an intake question recorded for the owner is shown, not owed, so the coordinator's turn can end" "OWED project" yt cycle
ok "... and due coordinator, which the stop hook runs, owes nothing" yt due coordinator
yt board >/dev/null
ok "the dashboard shows the goal and that it is not agreed yet" bash -c "grep -q 'Orders can be taken' '$Y/DASHBOARD.html' && grep -q 'Goal agreed by the owner: not yet' '$Y/DASHBOARD.html'"
has "a document with a dot in its name can be added to the required documents" "docs/INFRA.md" yt setting coordinator --key required_docs.docs/INFRA.md --value infra
ok "... it is one entry, and the standard documents are kept" bash -c "cd '$Y' && python3 -c \"import json; d=json.load(open('config.json'))['required_docs']; assert d['docs/INFRA.md']=='infra' and d['README.md']=='release-docs' and len(d)==7, d\""
refused "... its owner must be a role" yt setting coordinator --key required_docs.docs/OTHER.md --value "not a role"
yt card coordinator 20 --title Twenty --goal "twenty works" --reviewer reviewer-1 >/dev/null
refused "... but not for a task that is not Closed yet: a document is recorded after the merge" yt doc infra 20 --file docs/INFRA.md --state no-change --reason "the runtime did not change"
xt setting coordinator --key required_docs.docs/INFRA.md --value infra >/dev/null
ok "... and infra can then record it, for a task that is closed" xt doc infra 10 --file docs/INFRA.md --state no-change --reason "the runtime did not change"
yt project coordinator --host github --builders dev1 --reviewers rev1 >/dev/null
refused "an approval whose author is not a writing account" yt approval reviewer-1 20 --pr 1 --author somebody --approver rev1 --commit abc1234
has "an approval without --verify says plainly that it is a record only" "NOT CHECKED ON THE CODE HOST" yt approval reviewer-1 20 --pr 1 --author dev1 --approver rev1 --commit abc1234
has "... and history says the same" "a record only, not checked on the code host" yt history 20
refused "a connection whose place holds a short password in plain words" yt connect coordinator --name db --kind database --where "the pw is hunter2" --scope read --owner-said ok
BEFORE=$(ls "$Y/messages" 2>/dev/null | wc -l)
refused "a message that holds a cloud key is not written" yt send coordinator --to infra --type info --subject "the key is AK""IAABCDEFGHIJKLMNOP"
ok "... nothing was written" bash -c "[ \$(ls '$Y/messages' 2>/dev/null | wc -l) = $BEFORE ]"
refused "a status that holds a password is not written" yt status builder-1 --doing "log in, the password is hunter2x" --next go
refused "a note that holds a token is not written" yt note builder-1 --task 20 --text "use tok""en: abc123def456"
refused "a finish that holds a private key is not written" yt finish builder-1 --task 20 --result done --subject "-----BEGIN RSA PRIV""ATE KEY-----" --well w --ref pr=1
ok "a link, a path and a commit id are not taken for a secret" yt send coordinator --to infra --type info --subject "see https://host.example/group/project/-/merge_requests/12 and src/components/checkout/payment_form_validation.py at 0123456789abcdef0123456789abcdef01234567" --ref "message=20260101T000000Z-product-manager-0a1b"
( cd "$Y" && python3 - <<'PY'
import glob, json
for p in glob.glob("messages/*.json"):
    m = json.load(open(p)); m["time"] = "2020-01-01 00:00 UTC"; json.dump(m, open(p, "w"), indent=2)
PY
)
has "an old message to a role that never started is followed up, and the owner is to start that chat" "^  start the chat of infra (the installer of the kit, run in the project.s folder with --role infra, makes its folder) with: You are infra" yt cycle
Z="$TMP/z"; mkdir -p "$Z"; cp "$SRC"/team*.py "$ROOMY" "$Z/"; ( cd "$Z" && git init -q && echo "Details of the work." > d.md )
zt() { ( cd "$Z" && python3 team.py "$@" 2>&1 ); }
zt status coordinator --doing intake --next plan >/dev/null
zt project coordinator --name Demo --goal "Orders can be taken" --done-when "the shop owner lists an order" --details d.md --host local >/dev/null
zt project coordinator --understanding "A shop takes orders; payments are out" --agreed "yes" >/dev/null
zt requirement coordinator --id R1 --text "an order can be taken" >/dev/null; zt vision product-manager --text "A shop takes orders and lists them again" >/dev/null
zt card coordinator 30 --title Thirty --goal "an order is stored" --reviewer reviewer-1 --requirements R1 --uses none >/dev/null
zt criterion coordinator 30 --id A1 --text "an order with two lines is stored and can be listed again" --check "run the command" --expect "the output says so" >/dev/null
lok zt 30
zt project coordinator --plan-agreed "go" >/dev/null; zt status builder-1 --doing waiting --next "wait for a task" >/dev/null
has "a free builder that has not read the project: the loop says what to do instead of an assign that would be refused" "OWED assign: task 30 is ready for builder-1: builder-1 has not read the project" zt cycle
has "C14: the start for a builder that has not read the project is refused, and the refusal gives the two commands in order: the assign, then the start" "REFUSED Task 30 cannot start: builder-1 has not read the project goal and details (it runs: team.py read builder-1). In this order: team.py send coordinator --to builder-1 --type assign --task 30 .*then start the task once the brief of builder-1 shows READ FIRST done" zt card coordinator 30 --status "In progress" --held-by builder-1
zt send coordinator --to builder-1 --type assign --task 30 --subject "task 30 is yours" >/dev/null
lacks "... once that builder is told, nothing is owed for it, so the coordinator's turn can end" "OWED assign" zt cycle
zt read builder-1 >/dev/null
has "... and when it has read the project the assign is owed" "OWED assign: task 30 is ready for builder-1: team.py card coordinator 30 .*--held-by builder-1" zt cycle
# The tracker (a recorded setting): issues of the code host, or none. With none nothing asks for an issue.
zt card coordinator 31 --title "Thirty one" --goal "an order is listed" --reviewer reviewer-1 --requirements R1 --uses none >/dev/null
zt criterion coordinator 31 --id A1 --text "an order that was stored is listed again with both of its lines" --check "run the command" --expect "the output says so" >/dev/null
lok zt 31
lacks "tracker none (no setting): no owed line and no plan line asks for an issue" "issue" bash -c "cd '$Z' && python3 team.py cycle; python3 team.py plan"
has "... and a hand-over without evidence is told to name a note or the head commit (this project has no code host), not an issue" "add --ref note=<id of your note on the task> or --ref commit=<head sha>" bash -c "cd '$Z' && python3 team.py card coordinator 31 --status 'In progress' --step '2 Confirm pickup' --held-by builder-1 --next plan >/dev/null; python3 team.py finish builder-1 --task 31 --result done --subject 'the plan is posted' --well w 2>&1"
has "... with a code host and no tracker it is told to name a note or a pull request" "add --ref note=<id of your note on the task> or --ref pr=<number>" bash -c "cd '$Z' && cp config.json c.keep && python3 team.py setting coordinator --key host --value other >/dev/null; python3 team.py finish builder-1 --task 31 --result done --subject 'the plan is posted' --well w 2>&1; mv c.keep config.json"
refused "the tracker is issues or none, nothing else" zt setting coordinator --key tracker --value board
zt setting coordinator --key tracker --value issues >/dev/null
has "tracker issues: a task next in line without an issue is owed as a plan line" "OWED plan: task 30 is next in line but has no issue in the tracker (--issue N)" zt cycle
has "... the hand-over may point to an issue comment" "add --ref issue_comment=<link>" zt finish builder-1 --task 31 --result done --subject "the plan is posted" --well w
has "... and every role reads which tracker the project uses" "TRACKER issues" zt read builder-1
zt setting coordinator --key tracker --value none >/dev/null
# The owner's limit is honoured everywhere: faults in tasks outside it are one note line and are never owed.
L="$TMP/l"; mkdir -p "$L"; cp "$SRC"/team*.py "$ROOMY" "$L/"; ( cd "$L" && git init -q && echo "Details of the work." > d.md )
lt() { ( cd "$L" && python3 team.py "$@" 2>&1 ); }
lt status coordinator --doing intake --next plan >/dev/null
lt project coordinator --name Demo --goal "Orders can be taken" --done-when "the shop owner lists an order" --details d.md --host local >/dev/null
lt project coordinator --understanding "A shop takes orders; payments are out" --agreed "yes" >/dev/null
lt requirement coordinator --id R1 --text "an order can be taken" >/dev/null; lt requirement coordinator --id R2 --text "an order can be refunded" >/dev/null
lt vision product-manager --text "A shop takes orders and lists them again" >/dev/null
lt card coordinator 01 --title One --goal "an order is stored" --reviewer reviewer-1 --requirements R1 --uses none >/dev/null
lt criterion coordinator 01 --id A1 --text "an order with two lines is stored and can be listed again" --check "run the command" --expect "the output says so" >/dev/null
lok lt 01
for I in 02 03 04 05 06 07 08 09 10 11; do lt card coordinator $I --title "Task $I" --requirements R9 >/dev/null; done
has "a plan with faults in ten tasks: without a limit each fault is owed" "OWED plan: task 02 is next in line but has no goal" lt cycle
refused "... and the plan cannot be agreed" lt project coordinator --plan-agreed "go"
lt only coordinator --tasks 01 --owner-said "only the first task for now" >/dev/null
lacks "limited to one clean task: no plan fault of another task is owed" "OWED" lt cycle
has "... the faults outside the limit are one line" "^PLAN 2[0-9] findings outside the owner's limit (team.py plan --all)" lt cycle
ok "... cycle --strict and due coordinator let the coordinator's turn end" bash -c "cd '$L' && python3 team.py cycle --strict --quiet && python3 team.py due coordinator | grep -q '^PLAN '"
ok "... and the plan can be agreed for the tasks inside the limit" lt project coordinator --plan-agreed "go, the first task only"
lt card coordinator 12 --title Twelve --requirements R9 >/dev/null; lt only coordinator --tasks 01,12 --owner-said "and task 12" >/dev/null
has "a fault of a task inside the limit is still owed" "OWED plan: task 12 is next in line but has no goal" lt cycle
lacks "... and only that task's" "OWED plan: task 02" lt cycle
# Three cards, a fault on card 3, the limit on card 1: nothing is owed, the plan is agreed, card 1 starts. Lifted: all of it is back.
M="$TMP/m"; mkdir -p "$M"; cp "$SRC"/team*.py "$ROOMY" "$M/"; ( cd "$M" && git init -q && echo "Details of the work." > d.md )
mt() { ( cd "$M" && python3 team.py "$@" 2>&1 ); }
mt status coordinator --doing intake --next plan >/dev/null
mt project coordinator --name Demo --goal "Orders can be taken" --done-when "the shop owner lists an order" --details d.md --host local >/dev/null
mt project coordinator --understanding "A shop takes orders; payments are out" --agreed "yes" >/dev/null
mt requirement coordinator --id R1 --text "an order can be taken" >/dev/null; mt vision product-manager --text "A shop takes orders and lists them again" >/dev/null
for I in 1 2; do mt card coordinator $I --title "Card $I" --goal "an order is stored in way $I" --reviewer reviewer-1 --requirements R1 --uses none --holds "src/p$I" >/dev/null
  mt criterion coordinator $I --id A1 --text "an order with two lines is stored in way $I and can be listed again" --check "run the command" --expect "the output says so" >/dev/null; lok mt $I; done
mt card coordinator 3 --title "Card 3" --requirements R9 >/dev/null
mt role coordinator --name builder-1 --model sonnet --lane 1 >/dev/null; mt role coordinator --name builder-1 --model sonnet >/dev/null; mt read builder-1 >/dev/null
mt only coordinator --tasks 1 --owner-said "card 1 only" >/dev/null
ok "three cards, a fault on card 3, the limit on card 1: due coordinator owes no plan line" bash -c "cd '$M' && ! python3 team.py due coordinator | grep -q '^DUE plan:'"
ok "... the plan is agreed under the limit" mt project coordinator --plan-agreed "yes, card 1"
ok "... nothing is owed but the start of card 1, and card 1 starts" bash -c "cd '$M' && ! python3 team.py cycle | grep -q 'OWED plan' && python3 team.py card coordinator 1 --status 'In progress' --step '2 Confirm pickup' --held-by builder-1 --next 'post the plan'"
mt card builder-1 1 --step "3 Report" >/dev/null
ok "... and with card 1 in work, due coordinator exits 0 and names the findings outside the limit in one line" bash -c "cd '$M' && python3 team.py due coordinator | grep -q '^PLAN [0-9]* findings outside'"
mt only coordinator --lift --owner-said "everything again" >/dev/null
has "the limit is lifted: the finding on card 3 is owed again" "OWED plan: task 3 " mt cycle
refused "... the agreement given under the limit no longer holds, so card 2 does not start" mt card coordinator 2 --status "In progress" --step "2 Confirm pickup" --held-by builder-2 --next "post the plan"
has "... and the refusal says why" "agreed the plan of tasks \['1'\] only" mt card coordinator 2 --status "In progress" --step "2 Confirm pickup" --held-by builder-2 --next "post the plan"
refused "... card 3 does not start" mt card coordinator 3 --status "In progress" --step "2 Confirm pickup" --held-by builder-2 --next "post the plan"
refused "... and the whole plan cannot be agreed while card 3 has its fault" mt project coordinator --plan-agreed "all of it"
# Without a code host: the text travels with the hand-over, no command names a pull request, an approval is refused.
printf 'LOOP Task 1 | 3 Report | builder-1\nWhat a user can now do: list the order\n' > "$M/report.txt"
refused "without a code host an approval is refused as not needed" mt approval coordinator 1 --pr 1 --author a --approver b --commit abc1234
has "... and the refusal says so" "not needed without a code host" mt approval coordinator 1 --pr 1 --author a --approver b --commit abc1234
refused "a hand-over without a reference and without its text is refused, and told of --body-file" mt finish builder-1 --task 1 --result done --subject "the report is in" --well w --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"
ok "the report travels with the hand-over (--body-file), with no pull request" mt finish builder-1 --task 1 --result done --subject "the report is in" --well w --body-file report.txt --ref commit=abc1234 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"
has "... and history prints the whole text" "    What a user can now do: list the order" mt history 1
lacks "... the route hint names branch and commit, not a pull request" "pull request" mt cycle
has "... the move is the standard one" "OWED route: 1 card takes the standard move" mt cycle
mt setting coordinator --key host --value github >/dev/null
refused "... and a merge record without --pr is refused" mt landed coordinator 1 --branch dev --commit abc1234
mt setting coordinator --key host --value local >/dev/null
# The whole way of one task without a code host: every report and verdict is in the history, no printed command names a pull request.
flow() { mt card coordinator 1 --status "In review" --step "5 Independently verify" --held-by reviewer-1 --next "verify the branch at its head commit"; mt read reviewer-1
  mt verify reviewer-1 1 --id A1 --passes yes --evidence "ran it and saw both lines" --commit abc1234
  mt finish reviewer-1 --task 1 --result PASS --subject "every point passes" --well w --body "LOOP Task 1 | 5 Independently verify | reviewer-1" --ref commit=abc1234; mt cycle
  mt card coordinator 1 --held-by product-manager --next "accept: run the acceptance list on the verified commit"
  mt finish product-manager --task 1 --result done --subject "accepted on the commit" --well w --body "LOOP Task 1 | 6 Close, part 1 | product-manager" --ref commit=abc1234; mt cycle
  mt landed coordinator 1 --branch dev --commit a000001 --head abc1234; mt cycle; mt card coordinator 1 --status Closed --held-by coordinator --next "documents"; mt history 1; }
flow > "$TMP/flow.out" 2>&1
ok "without a code host one task goes from the report to Closed: nothing is refused, and the merge record needs no --pr" bash -c "! grep -q REFUSED '$TMP/flow.out' && grep -q 'MERGED: into dev at a000001 by coordinator' '$TMP/flow.out' && grep -q \"'Card 1': Closed\" '$TMP/flow.out'"
ok "... the report, the verdict and the acceptance are found in the history of the task" bash -c "grep -q '    LOOP Task 1 | 3 Report | builder-1' '$TMP/flow.out' && grep -q '    LOOP Task 1 | 5 Independently verify | reviewer-1' '$TMP/flow.out' && grep -q '    LOOP Task 1 | 6 Close, part 1 | product-manager' '$TMP/flow.out'"
ok "... and no printed line names a pull request or --pr" bash -c "! grep -q -e 'pull request' -e '--pr ' '$TMP/flow.out'"
# The owner's pause (A2): nothing is due for any role, no task starts, and only the coordinator lifts it.
P2="$TMP/pause"; mkdir -p "$P2"; cp "$SRC"/team*.py "$ROOMY" "$P2/"; pt() { ( cd "$P2" && python3 team.py "$@" 2>&1 ); }
pt card coordinator 01 --title One --goal "one thing works" --reviewer reviewer-1 --uses none >/dev/null; pt criterion coordinator 01 --id A1 --text "the one thing is stored and can be listed again by its owner" --check "run the command" --expect "the output says so" >/dev/null; lok pt 01
pt send coordinator --to builder-1 --type info --subject "a note for you" >/dev/null
refused "a builder pauses the team" pt pause builder-1 --owner-said "stop"
refused "a pause without the owner's words" pt pause coordinator
refused "a resume when the team is not paused" pt resume coordinator --owner-said "go on"
has "before a pause the builder's message is due" "DUE message" pt due builder-1
ok "the coordinator pauses the team with the owner's words" pt pause coordinator --owner-said "stop until Monday"
ok "paused: due prints one line, PAUSED by the owner, and exits 0 for the coordinator and for a builder" bash -c "cd '$P2' && for R in coordinator builder-1; do O=\$(python3 team.py due \$R) && [ \"\$(echo \"\$O\" | wc -l)\" -eq 1 ] && echo \"\$O\" | grep -q '^PAUSED by the owner.*stop until Monday' || exit 1; done"
ok "paused: the brief shows the pause first, and the strict cycle owes nothing" bash -c "cd '$P2' && python3 team.py brief builder-1 | head -1 | grep -q '^PAUSED by the owner' && python3 team.py cycle --strict | grep -q '^PAUSED by the owner'"
refused "paused: no task starts" pt card coordinator 01 --status "In progress" --held-by builder-1
ok "the coordinator resumes with the owner's words, and the message is due again" bash -c "cd '$P2' && python3 team.py resume coordinator --owner-said 'go on' >/dev/null && ! python3 team.py due builder-1 >/dev/null && grep -q '\"event\": \"resume\"' journal/coordinator.jsonl"
# The size rule of the architecture check (A5): only source code counts, and a file that was long before the work is no fault.
Z5="$TMP/size"; mkdir -p "$Z5/state" "$Z5/code/src" "$Z5/code/.ci" "$Z5/code/db"; cp "$SRC"/team*.py "$ROOMY" "$Z5/state/"; gc() { git -c user.email=t@t -c user.name=t "$@"; }
( cd "$Z5/code" && git init -q -b dev && seq 1 500 > src/old.py && seq 1 500 > src/grows.py && seq 1 390 > src/small.py && seq 1 600 > .ci/flow.yml && seq 1 700 > db/0001.sql && git add -A && gc commit -qm base
  git checkout -q -b task-2 && echo x > src/other.py && git add -A && gc commit -qm "touches no long file"
  git checkout -q -b task-1 dev && seq 1 20 >> src/grows.py && seq 1 401 > src/new.py && seq 1 400 > src/fits.py && seq 1 30 >> src/small.py && git add -A && gc commit -qm work ) >/dev/null 2>&1
st5() { ( cd "$Z5/state" && python3 team.py "$@" 2>&1 ); }; arch5() { st5 arch reviewer-1 --root ../code "$@"; }
st5 card coordinator 01 --title One --goal "one thing works" --reviewer reviewer-1 --uses none >/dev/null
A5="$(arch5)"; A5RC=$?; a5() { printf '%s\n' "$A5"; }
has "an old file of 500 lines that the work did not touch is listed as ARCH OLD" "^ARCH OLD src/old.py: 500 lines, 500 on dev" a5
lacks "... and is not a fault" "^ARCH src/old.py" a5
has "an old long file that grew by 20 lines is a fault" "^ARCH src/grows.py: 520 lines; it had 500 on dev and grew by 20" a5
has "a new file of 401 lines is a fault" "^ARCH src/new.py: 401 lines, the limit is 400" a5
has "a file that the work took over the limit is a fault" "^ARCH src/small.py: 420 lines, the limit is 400" a5
lacks "a new file of 400 lines is not over the limit" "fits.py" a5
lacks "a workflow file of 600 lines and a migration of 700 are not source code: not counted" "flow.yml\|0001.sql" a5
ok "three faults: the check exits 3 and counts them" bash -c "[ $A5RC -eq 3 ] && printf '%s' \"\$1\" | grep -q '^3 violations.'" _ "$A5"
ok "settings size.grace, size.limit and size.exclude change the rule" bash -c "cd '$Z5/state' && python3 team.py setting coordinator --key size.grace --value 20 >/dev/null && python3 team.py setting coordinator --key size.exclude --value 'src/new.py, src/sm*' >/dev/null && python3 team.py arch reviewer-1 --root ../code | grep -q 'The code follows the recorded architecture' && python3 team.py setting coordinator --key size.limit --value 300 >/dev/null && python3 team.py arch reviewer-1 --root ../code | grep -q '^ARCH src/fits.py: 400 lines, the limit is 300'"
ok "setting size.include names the file endings that count" bash -c "cd '$Z5/state' && python3 team.py setting coordinator --key size.limit --value 400 >/dev/null && python3 team.py setting coordinator --key size.include --value '.yml .sql' >/dev/null && python3 team.py arch reviewer-1 --root ../code > out.txt; grep -q '^ARCH OLD .ci/flow.yml: 600 lines' out.txt && grep -q '^ARCH OLD db/0001.sql' out.txt && ! grep -q 'src/' out.txt"; rm -f "$Z5/state/config.json" "$Z5/state/out.txt"
( cd "$Z5/code" && git checkout -q task-2 ) 2>/dev/null
has "with --task, old long files that are untouched leave the check clean, and the record says clean" '"clean": true' bash -c "cd '$Z5/state' && python3 team.py arch reviewer-1 --root ../code --task 01 --commit \$(git -C ../code rev-parse --short HEAD) >/dev/null; cat arch/01.json"
( cd "$Z5/code" && git checkout -q task-1 ) 2>/dev/null
has "with --task, the grown file and the new long file make the record not clean" '"clean": false' bash -c "cd '$Z5/state' && python3 team.py arch reviewer-1 --root ../code --task 01 --commit \$(git -C ../code rev-parse --short HEAD) >/dev/null; cat arch/01.json"
( cd "$Z5/code" && git checkout -q dev ) 2>/dev/null
ok "on the development branch itself every long file is older work: listed, and the check is clean" bash -c "cd '$Z5/state' && python3 team.py arch reviewer-1 --root ../code > out.txt && grep -q '^ARCH OLD src/grows.py: 500 lines' out.txt && grep -q 'The code follows' out.txt"
# Components are worked out from the paths a card holds (A6): one recorded component puts no duty on every card.
Z6="$TMP/comp"; mkdir -p "$Z6"; cp "$SRC"/team*.py "$ROOMY" "$Z6/"; ct() { ( cd "$Z6" && python3 team.py "$@" 2>&1 ); }
ct component product-manager --name api --purpose "the commands" --paths "src/api" --pattern "import api" >/dev/null
ct card coordinator 01 --title Api --goal "the api command lists the orders" --reviewer reviewer-1 --holds src/api/x.ts --uses none >/dev/null
ct card coordinator 02 --title Guide --goal "the guide says how to list the orders" --reviewer reviewer-1 --holds docs/ --uses none >/dev/null
has "a card of code that lies outside every component does not start: the refusal lists what the card lacks" "the card lacks an acceptance list (team.py criterion), a component (--components" ct card coordinator 02 --status "In progress" --step "2 Confirm pickup" --held-by builder-2 --next "post the plan"
ct card coordinator 02 --kind documents >/dev/null
for T in 01 02; do ct criterion coordinator $T --id A1 --text "the command prints the orders of today, one for each line" --check "run the command" --expect "the output says so" >/dev/null; lok ct $T; done
has "a card that holds no path inside a component is a warning in the plan" "PLAN warning task 02 holds no path inside a component" ct plan
lacks "... and no card is a plan fault for naming no component; the component is built by the card that holds its path" "names no component\|is built by no task\|task 01 holds no path" ct plan
OUT6="$(ct card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan")"; o6() { printf '%s\n' "$OUT6"; }
has "a card that holds src/api/x.ts starts without --components" "Card of task 01 written: 2 Confirm pickup, held by builder-1" o6
lacks "... with no warning" "WARNING\|REFUSED" o6
OUT6="$(ct card coordinator 02 --status "In progress" --step "2 Confirm pickup" --held-by builder-2 --next "post the plan")"
has "a card that holds docs/ starts" "Card of task 02 written: 2 Confirm pickup, held by builder-2" o6
has "... with a warning, not a refusal" "^WARNING task 02 holds no path inside a component of the architecture" o6
has "the takeover of the role names the component worked out from the paths" "components \['api'\]" ct takeover builder-1
refused "a component named on the card that is not recorded is still refused" bash -c "cd '$Z6' && python3 team.py card coordinator 03 --title X --goal 'the third thing works well' --reviewer reviewer-1 --uses none --components nosuch >/dev/null; python3 team.py criterion coordinator 03 --id A1 --text 'the third thing prints its result on one line' --check 'run the command' --expect 'the output says so' >/dev/null; python3 team.py card coordinator 03 --status 'In progress' --held-by builder-3 2>&1"
# Unknown fields of an imported plan are printed by show, for the role that holds the card.
has "show prints the unknown fields of an imported card" '"must_not": "change the price list"' bash -c "D='$TMP/extra'; mkdir -p \$D && cp '$SRC'/team*.py '$ROOMY' '$SRC'/import_*.py \$D/ && cd \$D && printf 'id,title,goal,must_not\nT1,One,Orders can be taken at the desk,change the price list\n' > p.csv && python3 import_plan.py coordinator p.csv >/dev/null; python3 team.py show coordinator"
# Two roles write the same new record file at the same moment: the entries of both are kept. One entry that both wrote
# with different content is the only thing that stops the save, and it is named.
for R in coordinator product-manager; do ( cd "$TMP/$R" && git fetch -q origin && git reset -q --hard origin/team-state && git clean -fdq ) 2>/dev/null; done
both() { ( cd "$TMP/product-manager" && python3 team.py component product-manager --name "$1" --purpose "the first part" --paths "$2" >/dev/null && ./sync.sh product-manager part 2>&1 | grep "^State saved"
           cd "$TMP/coordinator" && python3 team.py component coordinator --name "$3" --purpose "the second part" --paths "$4" >/dev/null; ./sync.sh coordinator part 2>&1 ); }
OUT8="$(both shop src/shop desk src/desk)"; o8() { printf '%s\n' "$OUT8"; }
has "two roles create the same new record file at the same moment: both saves succeed" "^State saved.*State saved" bash -c "printf '%s' '$OUT8' | tr '\n' ' '"
has "... and the file holds the entries of both" "desk.*shop" bash -c "cd '$TMP/coordinator' && python3 -c 'import json; print(sorted(json.load(open(\"plan/components.json\"))[\"components\"]))'"
OUT8="$(both pay src/pay pay src/other)"
has "the same new entry written by both with different content: the entry is named" "plan/components.json: the entry pay was written by you and by another agent" o8
has "... and the command of the second is run again on the state of the first, and shared" "REPLAYED 1, REFUSED 0.*State saved" bash -c "printf '%s' \"\$1\" | tr '\n' ' '" _ "$OUT8"
( cd "$TMP/coordinator" && git reset -q --hard origin/team-state ) 2>/dev/null
# Two roles change the same task card at the same moment: changes to different fields are both kept; one field that
# both set to different values is named with both values, and the command of the second is run again: the table decides.
( cd "$TMP/coordinator" && python3 team.py card coordinator 60 --title Sixty --goal "the sixtieth command works" --reviewer reviewer-1 --uses none >/dev/null && ./sync.sh coordinator "card 60" >/dev/null 2>&1
  cd "$TMP/product-manager" && git pull -q --rebase origin team-state ) 2>/dev/null
two() { ( cd "$TMP/product-manager" && python3 team.py card product-manager 60 "$1" "$2" >/dev/null && ./sync.sh product-manager "card 60" 2>&1 | grep "^State saved"
          cd "$TMP/coordinator" && python3 team.py card coordinator 60 "$3" "$4" >/dev/null; ./sync.sh coordinator "card 60" 2>&1 ); }
OUT9="$(two --provides "orders-api" --next "write the acceptance list")"; o9() { printf '%s\n' "$OUT9"; }
has "two roles change different fields of one card at the same moment: both saves succeed" "^State saved.*State saved" bash -c "printf '%s' '$OUT9' | tr '\n' ' '"
has "... and the card holds both changes" "\['orders-api'\] | write the acceptance list" bash -c "cd '$TMP/coordinator' && python3 -c 'import json; c = json.load(open(\"tasks/60.json\")); print(c[\"provides\"], \"|\", c[\"next\"])'"
( cd "$TMP/product-manager" && git pull -q --rebase origin team-state ) 2>/dev/null
OUT9="$(two --provides "phone-api" --provides "desk-api")"
has "the same field set to two values: the field and both values are named" 'tasks/60.json: the field provides was changed by another agent to \["phone-api"\] and by you to \["desk-api"\]' o9
has "... and the command of the second is run again on the state of the first, and shared" "REPLAYED 1, REFUSED 0.*State saved" bash -c "printf '%s' \"\$1\" | tr '\n' ' '" _ "$OUT9"
has "... the shared card holds the value of the command that ran last" "desk-api" bash -c "cd '$TMP/coordinator' && git show origin/team-state:tasks/60.json"
( cd "$TMP/coordinator" && git reset -q --hard origin/team-state ) 2>/dev/null
# The model of a chat is read by its session-start hook. Something is owed only when it differs from the configured one.
mdl() { ( cd "$TMP/coordinator" && python3 team.py "$@" 2>&1 ); }
mdl role coordinator --name builder-9 --model sonnet >/dev/null
lacks "a role whose model no hook has reported owes nothing" "switch the chat of builder-9" mdl cycle
mdl model builder-9 --seen claude-sonnet-4-5 >/dev/null
lacks "a chat seen on its configured model owes nothing" "switch the chat of builder-9" mdl cycle
mdl model builder-9 --seen claude-haiku-4-5 >/dev/null
lacks "a chat seen on another model that has recorded no status yet owes nothing: its folder may exist without a chat (C15b)" "switch the chat of builder-9" mdl cycle
mdl status builder-9 --doing "reads the project" --next "wait for a task" >/dev/null
has "a chat seen on another model: one line for the person who sits there, and it names both" "^  switch the chat of builder-9 to sonnet: it runs on claude-haiku-4-5" mdl cycle
has "... one line only" "^1$" bash -c "cd '$TMP/coordinator' && python3 team.py cycle | grep -c 'switch the chat of builder-9'"
# ---- The field report, second round: the limit lets a needed task start; lifting is its own option; the brief carries the owner's words ----
A1D="$TMP/a1"; mkdir -p "$A1D"; cp "$SRC"/team*.py "$ROOMY" "$A1D/"; ( cd "$A1D" && git init -q && echo "Details of the work." > d.md )
at() { ( cd "$A1D" && python3 team.py "$@" 2>&1 ); }
at status coordinator --doing intake --next plan >/dev/null
at project coordinator --name Demo --goal "Orders can be taken" --done-when "the shop owner lists an order" --details d.md --host local >/dev/null
at project coordinator --understanding "A shop takes orders; payments are out" --agreed "yes" >/dev/null
at requirement coordinator --id R1 --text "an order can be taken" >/dev/null; at vision product-manager --text "A shop takes orders and lists them again" >/dev/null
for I in 1 2 3; do at card coordinator $I --title "Card $I" --goal "an order is stored in way $I" --reviewer reviewer-1 --requirements R1 --uses none --holds "src/p$I" >/dev/null
  at criterion coordinator $I --id A1 --text "an order with two lines is stored in way $I and can be listed again" --check "run the command" --expect "the output says so" >/dev/null; lok at $I; done
at card coordinator 2 --needs 1 >/dev/null
at role coordinator --name builder-1 --model sonnet --lane 1 >/dev/null; at role coordinator --name builder-1 --model sonnet >/dev/null; at read builder-1 >/dev/null; at status builder-1 --doing "read the project" --next "wait for a task" >/dev/null
refused "the limit: --tasks none is not a limit" at only coordinator --tasks none --owner-said "all of it"
has "... and the refusal names the command that lifts" 'team.py only coordinator --lift --owner-said' at only coordinator --tasks none --owner-said "all of it"
refused "the limit: a task that has no card" at only coordinator --tasks 2,77 --owner-said "two tasks"
has "... is named" "There is no task 77" at only coordinator --tasks 2,77 --owner-said "two tasks"
refused "the limit: neither --tasks nor --lift" at only coordinator --owner-said "go on"
refused "the limit: both --tasks and --lift" at only coordinator --tasks 2 --lift --owner-said "go on"
lacks "... and none of the refused commands stored a limit" '"only": \[' cat "$A1D/config.json"
has "the help of only says how the limit is lifted" "lift the limit" at only -h
ok "the limit is set to task 2, which needs task 1" at only coordinator --tasks 2 --owner-said "task 2 only, then stop"
at project coordinator --plan-agreed "yes, task 2" >/dev/null
has "limited to a task that needs another: the needed task is ready" "^READY task 1 " at next
has "... the limited task waits for its need, not for the limit" "^WAITS task 2: needs task 1" at next
has "... and a third task is still outside the limit" "^WAITS task 3: the owner limited the work to tasks \['2'\]" at next
has "... so something is owed: the coordinator is told to assign the needed task" "assign: task 1 is ready for builder-1" at due coordinator
has "the brief of every role shows the limit with the owner's words and the time" '^OWNER LIMIT (20[0-9-]* [0-9:]* UTC): only tasks \[.2.\]: "task 2 only, then stop"' at brief builder-1
refused "a task outside the limit that no limited task needs does not start" at card coordinator 3 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan"
has "... and the refusal carries the owner's words" 'limited the work to tasks \[.2.\] ("task 2 only, then stop")' at card coordinator 3 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan"
ok "... the needed task outside the limit starts" at card coordinator 1 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan"
has "lifting the limit prints Limit lifted" "^Limit lifted" at only coordinator --lift --owner-said "all tasks again, the limit is off"
has "... and the brief of every role shows the lifting with the owner's words" '^OWNER LIMIT LIFTED (20[0-9-]* [0-9:]* UTC): "all tasks again, the limit is off"' at brief builder-1
lacks "... the stored words are a setting the preflight knows" "UNKNOWN SETTING only_said" at doctor coordinator
# A role that works without a task of its own is not called stuck: the count starts again with each new subject.
for I in 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do at status product-manager --doing "the acceptance list of task $I" --next "the next list" >/dev/null; done
lacks "fourteen status records without a task, each on another subject: no WATCH line" "WATCH product-manager" at cycle
has "... the count of turns on one step is 1" '"turns_on_step": 1' cat "$A1D/status/product-manager.json"
at board >/dev/null
lacks "... and the dashboard does not call that agent possibly stuck" "product-manager<td><span class=\"badge b-warn\">Possibly stuck" cat "$A1D/DASHBOARD.html"
for I in 1 2 3; do at status product-manager --doing "the same list again" --next "the next list" >/dev/null; done; at vision product-manager --text "A shop takes orders and lists them again" >/dev/null
at status product-manager --doing "the same list again" --next "the next list" >/dev/null
has "... another record of that role in between starts the count again, also on the same subject" '"turns_on_step": 1' cat "$A1D/status/product-manager.json"
for I in 1 2 3 4 5 6 7 8 9 10 11 12 13; do at status product-manager --doing "the same list again" --next "the next list" >/dev/null; done
has "... the same subject for more than twelve turns with no other record is still flagged" "WATCH product-manager has spent 14 turns" at cycle
# A decision or a lesson for the whole project needs no task, and every role reads it in its brief.
ok "a decision without a task is written" at decide coordinator --asked-by owner --question "What if an input is missing" --decision "Assume the smallest order and say so" --reason "the owner said so" --by owner
ok "a lesson without a task is written" at lesson coordinator --text "Ask before a guess costs a day" --check "none: it is a matter of judgement" --scope all --cost "1 minute"
at decide coordinator --task 1 --asked-by builder-1 --question "Which store" --decision "The file store" --reason "it is enough" >/dev/null
has "the brief of any role prints the decision for the whole project" "^PROJECT RULE (decided by owner, 20.* UTC): What if an input is missing -> Assume the smallest order and say so" at brief builder-1
has "... and the lesson for the whole project" "^PROJECT RULE (lesson, 20.* UTC): Ask before a guess costs a day" at brief product-manager
lacks "... a decision of one task is not printed as a project rule" "Which store" at brief builder-1
has "... search finds the decision without a task" "1 records found" at search "smallest order"
at board >/dev/null
has "... the dashboard shows it as a decision for the whole project" 'The whole project<td class="w">What if an input is missing' cat "$A1D/DASHBOARD.html"
has "... and the lesson too" 'The whole project<td class="w">Ask before a guess costs a day' cat "$A1D/DASHBOARD.html"
# No development branch to compare with: one line says so, and no older long file is called a fault.
Z9="$TMP/nodev"; mkdir -p "$Z9/state" "$Z9/code/src"; cp "$SRC"/team*.py "$ROOMY" "$Z9/state/"
( cd "$Z9/code" && git init -q -b work && seq 1 500 > src/old.py && seq 1 450 > src/older.py && git add -A && git -c user.email=t@t -c user.name=t commit -qm base ) >/dev/null 2>&1
A9="$(cd "$Z9/state" && python3 team.py arch reviewer-1 --root ../code 2>&1)"; a9() { printf '%s\n' "$A9"; }
has "the development branch is not found: one line says so and names the setting" "^ARCH CANNOT SEE: the development branch dev was not found here (setting merge.dev), so the 2 files over the limit" a9
lacks "... and no long file is reported as a new fault" "^ARCH src/old" a9
has "... the check ends clean" "The code follows the recorded architecture" a9
# STALLED counts a cycle only when a turn ended since the one before, or ten minutes passed.
rm -f "$L/.cycle-marks" "$L/.turn-count"
ok "four cycles in a row within one turn, the same action owed each time: no STALLED line" bash -c "cd '$L' && python3 team.py cycle | grep -q '^OWED' && for I in 1 2 3; do python3 team.py cycle; done | grep -c '^STALLED' | grep -qx 0"
ok "with a turn ended between them, the third cycle says STALLED" bash -c "cd '$L' && rm -f .cycle-marks && for I in 1 2 3; do echo \$I > .turn-count; python3 team.py cycle > o.txt; done; grep -q '^STALLED' o.txt; R=\$?; rm -f o.txt .turn-count; exit \$R"
ok "... and so does the third of three cycles more than ten minutes apart" bash -c "cd '$L' && rm -f .cycle-marks && for I in 1 2 3; do python3 team.py cycle > o.txt; python3 -c \"
import re; lines = [l.split() for l in open('.cycle-marks').read().splitlines()]
open('.cycle-marks', 'w').write(''.join('%s %d %s\n' % (m, int(t) - 601, n) for m, t, n in lines))\"; done; grep -q '^STALLED' o.txt; R=\$?; rm -f o.txt .cycle-marks; exit \$R"
# ---- The owner's health dashboard: one page, every number from the records, the same look in every section ----
DB="$TMP/dash"; mkdir -p "$DB" "$TMP/dash0" "$TMP/dashbig"; for D in "$DB" "$TMP/dash0" "$TMP/dashbig"; do cp "$SRC"/team*.py "$ROOMY" "$D/"; done
cat > "$TMP/dashfix.py" <<'PY'
"""Records with known answers for the dashboard. Arguments: how many tasks (60: the fixture with every case; more: a large plan)."""
import sys
from datetime import datetime, timedelta, timezone
from team_core import STEPS, append, dump
from team_evid import list_hash
N = int(sys.argv[1]); small = N == 60
ago = lambda hours: (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M UTC")
docs = ["README.md", "docs/GUIDE.md", "CHANGELOG.md", "docs/TASKS.md", "docs/PRD.md", "docs/ARCHITECTURE.md"]
roles = ["coordinator", "product-manager", "builder-1", "builder-2", "builder-3", "builder-4", "reviewer-1", "reviewer-2", "release-docs"]
dump("config.json", {"host": "local", "tracker": "none", "merge": {"dev": "dev", "main": "main"}, "roles": {r: {"model": "sonnet", "verified": "yes"} for r in roles},
                     "project": {"name": "Sample", "goal": "A shop can take an order", "done_when": "a test order ends with a receipt", "agreed": "yes, that is it", "plan_agreed": False}})
dump("plan/vision.json", {"text": "Shops sell online in an afternoon", "by": "product-manager", "time": ago(900)})
dump("plan/components.json", {"time": ago(900), "components": {
    "web": {"purpose": "The pages", "paths": ["src/web/*"], "pattern": "", "uses": ["api"]},
    "api": {"purpose": "Takes orders", "paths": ["src/api/*"], "pattern": "", "uses": ["store"]},
    "store": {"purpose": "Keeps orders", "paths": ["src/store/*"], "pattern": "", "uses": []}}})
for i in range(1, 11):
    append("requirements.jsonl", {"id": f"R{i}", "text": f"Requirement {i}", "time": ago(900)})
k, a, b, c, d, e = N // 3, N // 3 + 3, N // 3 + 5, N // 3 + 6, N // 3 + 10, N // 3 + 20   # 60 tasks: 20 done, 3 in work, 2 in review, 1 closed, 4 blocked, 10 ready, 20 in a chain
count = [0]
def msg(sender, to, kind, task, subject, time, **more):
    count[0] += 1
    mid = f"20260101T{count[0]:06d}Z-{sender}-{count[0]:04x}"
    dump(f"messages/{mid}.json", {"id": mid, "time": time, "from": sender, "to": to, "type": kind, "task": task, "step": "", "result": "", "subject": subject, "body": "", "refs": {},
                                  "reply_to": "", "need": "", "tried": "", "needs_reply": kind in ("question", "blocker", "escalation"), "seq": count[0], **more})
    return mid
for i in range(1, N + 1):
    task = f"T{i:0{len(str(N))}d}"; name = lambda j: f"T{j:0{len(str(N))}d}"
    status, step, holder = ("Done", 7, "coordinator") if i <= k else ("In progress", 2, f"builder-{i - k}") if i <= a else ("In review", 4, f"reviewer-{i - a}") if i <= b else \
        ("Closed", 5, "release-docs") if i <= c else ("Specified", 0, "coordinator")
    needs = [name(1)] if 1 < i <= k else [name(k + 1)] if i == e + 1 else [name(i - 1)] if i > e + 1 else []
    card = {"task": task, "title": f"Title of task {i}", "status": status, "step": STEPS[step], "held_by": holder, "next": "the next action", "goal": f"Goal {i}",
            "blocked": "waiting for the price list" if c < i <= d else "none", "needs": needs, "holds": [f"src/{('web', 'api', 'store')[i % 3]}/part{i}"],
            "requirements": [f"R{(i - 1) % 4 + 1}"] if i <= k else [f"R{5 + i % 2}"], "uses": [], "lane": str(i % 2 + 1), "reviewer": holder if status == "In review" else "reviewer-1", "builder": "builder-1", "updated": ago(30)}   # a verdict counts only from the task's reviewer
    if small and i == d + 1:
        card["title"] = "A title with <script>alert(1)</script> & more"
    if small and i == k + 2:
        card["pr"] = "https://code.example/pull/7"
    if i == k + 1:
        card["budget_turns"] = 2
    dump(f"tasks/{task}.json", card)
    dump(f"acceptance/{task}.json", {"task": task, "criteria": [{"id": "A1", "text": "The command prints the expected result for a known input", "check": "run it", "expect": "the result",
                                                                 "passes": i <= c, "evidence": "ran", "checked_by": "reviewer-1", "commit": "abc1234"}]})
    for kind, by in (("check", "coordinator"), ("final", "product-manager"), ("read", card["reviewer"])):   # a card starts on a list that went the whole way
        dump(f"listchecks/{task}--{by}--{kind}-x.json", {"task": task, "kind": kind, "by": by, "result": "pass", "hash": list_hash(task), "evidence": "read every point", "time": ago(890)})
    if status == "Done":
        dump(f"docs/{task}.json", {"task": task, "files": {f: {"state": "no-change", "by": "release-docs", "commit": "", "reason": "none", "time": ago(900)} for f in docs}})
        if i <= k // 2:
            dump(f"landed/{task}--main.json", {"task": task, "branch": "main", "pr": "", "commit": "abc1234", "owner_said": "yes", "by": "coordinator", "time": ago(900)})
        dump(f"landed/{task}--dev.json", {"task": task, "branch": "dev", "pr": "", "commit": "abc1233", "owner_said": "", "by": "coordinator", "time": ago(950)})   # every done task is merged into dev
        msg("coordinator", "builder-1", "assign", task, f"task {i} is yours", "2026-01-01 00:00 UTC")
        if i <= 4:
            msg("reviewer-1", "coordinator", "handover", task, "one point fails", "2026-01-02 00:00 UTC", result="NOT PASS", defects=1)
        msg("reviewer-1", "coordinator", "handover", task, "every point passes", "2026-01-02 10:00 UTC", result="PASS")
        append("journal/coordinator.jsonl", {"time": ago(1) if i <= 3 else "2026-01-03 00:00 UTC", "role": "coordinator", "event": "card", "task": task, "step": STEPS[7], "held_by": "coordinator", "status": "Done"})
one = lambda j: f"T{j:0{len(str(N))}d}"
msg("reviewer-1", "coordinator", "handover", one(a + 1), "the totals are wrong", ago(20), result="NOT PASS", defects=2)
for hours in (40, 22):
    msg("reviewer-2", "coordinator", "handover", one(a + 2), "the receipt is wrong", ago(hours), result="NOT PASS", defects=3)
msg("builder-1", "coordinator", "question", one(k + 1), "which currency does the form show", ago(5), need="the currency of the form")
msg("builder-3", "coordinator", "blocker", one(k + 3), "the payment test account is missing", ago(9))
done = msg("builder-1", "coordinator", "question", one(k + 1), "may the form use the shared style", ago(12))
msg("coordinator", "builder-1", "answer", one(k + 1), "yes, use the shared style", ago(11), reply_to=done)
for _ in range(3):
    append("journal/builder-1.jsonl", {"time": ago(3), "role": "builder-1", "event": "status", "task": one(k + 1), "step": STEPS[2], "doing": "build", "model": ""})
for role, task, step, hours, extra in (("coordinator", "none", "none", 1, {}), ("builder-1", one(k + 1), STEPS[2], 1, {}), ("builder-2", one(k + 2), STEPS[2], 1, {"turns_on_step": 14}),
        ("builder-3", one(k + 3), STEPS[2], 2, {"blocked": "no test account"}), ("reviewer-1", one(a + 1), STEPS[4], 30, {}), ("reviewer-2", one(a + 2), STEPS[4], 1, {}),
        ("release-docs", one(b + 1), STEPS[5], 2, {})):
    dump(f"status/{role}.json", {"role": role, "task": task, "step": step, "doing": f"the work of {role}", "next": "the next step", "blocked": "none", "needs_coordinator": "no",
                                 "updated": ago(hours), "turns_on_step": 2, "repeats": 0, "model": "", **extra})
    dump(f"models/{role}.json", {"role": role, "model": "claude-haiku-4-5" if role == "release-docs" else "claude-sonnet-4-5", "time": ago(100)})
dump("models/builder-4.json", {"role": "builder-4", "model": "claude-sonnet-4-5", "time": ago(100)})
dump("status/builder-4.json", {"role": "builder-4", "task": "none", "step": "none", "doing": "read the project", "next": "wait for a task", "blocked": "none", "needs_coordinator": "no",
                               "updated": ago(1), "turns_on_step": 1, "repeats": 0, "model": ""})   # its chat has started (it recorded a status) and has no task: a free builder
dump("owner/Q1.json", {"id": "Q1", "task": one(c + 1), "question": "Which price list applies", "options": "", "recommend": "the new list", "default": "the task waits", "time": ago(30), "roles": []})
append("decisions.jsonl", {"time": ago(90), "task": one(2), "asked_by": "builder-1", "question": "Where is the basket kept", "decision": "On the server", "reason": "r", "decided_by": "product-manager"})
append("lessons.jsonl", {"time": ago(80), "task": one(2), "text": "A total is checked with three known baskets", "from_owner": False, "source": "", "check": "tests/test_totals.sh"})
PY
cat > "$TMP/dashcheck.py" <<'PY'
"""One check of a built dashboard. Arguments: the check's name and the folder. It ends with an error when the check fails."""
import html, json, re, sys
from pathlib import Path
case, root = sys.argv[1], Path(sys.argv[2])
page = (root / "DASHBOARD.html").read_text()
body = re.sub(r"<style>.*?</style>|<script>.*?</script>", "", page, flags=re.S)
words = lambda part: html.unescape(re.sub(r"<[^>]+>", " ", part))
upper = re.search(r'<div class="top">.*?\n</div>\n', body, re.S).group(0)   # its own cases are in test_top.py
body, page = body.replace(upper, ""), re.sub(r'<div class="top">.*?\n</div>\n<script>.*?</script>', "", page, flags=re.S)
text = words(body)
HEADS = ["Waits for a person", "Goal", "What is built and proven", "Key numbers", "Challenges and open questions", "Rows", "In work or blocked, with every column", "Every task", "How a task moves", "How tasks are connected",
         "Architecture", "Agents: health and model", "Recent decisions", "Lessons", "Documents still owed"]
tiles = {html.unescape(lab): html.unescape(num) for num, lab in re.findall(r'<div class="tile"><div class="num">(.*?)</div><div class="lab">(.*?)</div>', page)}
sect = lambda ident: re.search(r'<(section|details) class="sec" id="%s">(.*?)</\1>\n(?=<(?:section|details) class="sec"|<footer)' % ident, page, re.S).group(2)
rows = lambda ident: [re.sub(r"<[^>]+>", " ", html.unescape(r)) for r in re.findall(r"<tr[^>]*>(?!<th)(.*)", sect(ident))]
def need(ok, why):
    if not ok:
        sys.exit(f"{case}: {why}")
if case == "sections":
    need(re.findall(r"<h2>(.*?)</h2>", page) == HEADS, f"the sections are {re.findall(r'<h2>(.*?)</h2>', page)}")
    need(re.search(r"Project health: .*(On track|Blocked|Needs the owner)", page) and re.search(r"<h1>\d+ of \d+ tasks (is|are) done", upper), "no header with the number and the health")
    need("The eight steps of every task: 1 Assign, 2 Confirm pickup" in page and "8 Select next work" in page, "no footer with the eight steps")
elif case == "rows":
    ids = set(re.findall(r'<tr id="([^"]+)"', page))
    cards = [json.loads(p.read_text()) for p in (root / "tasks").glob("*.json")]
    need(len(ids) == len(cards) == int(sys.argv[3]), f"{len(ids)} rows for {len(cards)} tasks")
    need(all("t-" + c["task"] in ids for c in cards), "a task has no row")
    every = set(re.findall(r'id="([^"]+)"', page))
    links = re.findall(r'href="#([^"]+)"', page)
    need(links and all(l in every for l in links), f"links that lead nowhere: {[l for l in links if l not in every][:5]}")
    if len(cards) == 60:
        row = lambda task: re.search(r'<tr id="t-%s">(.*)' % task, page).group(1).split("<td")
        need('href="#t-T01"' in row("T02")[9] and 'href="#t-T02"' in row("T01")[10] and 'href="#t-T20"' in row("T01")[10], "needs and unblocks are not linked both ways")
        need(row("T01")[11].startswith(">yes") and row("T60")[11].startswith(">no"), "the column for the main branch is wrong")
elif case == "numbers":
    need("The branch main changes only with the owner's approval: 10 tasks wait for it. What to do stands in the list of what waits for a person" in text, "C17: the sentence under the three numbers of delivery is missing or counts wrong")
    up = dict(re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", upper))
    need(up == {"Done": "33 %", "In work now": "6", "Not started": "34", "On the main branch": "10"} and "20 of 60 tasks are done" in upper, f"the upper numbers: {up}")
    want = {"Merged into dev": "20 of 60", "In review": "2", "Finished, documents open": "1", "Ready, not assigned": "10",
            "Blocked": "4", "Requirements covered": "4 of 10", "Review verdicts": "20 / 7", "First-review pass rate": "73%",
            "Reviews for a done task": "1.2", "Hours from assign to Done": "2 d", "Done in the last 7 days": "3", "Moves made on the owner's word": "0",
            "Tasks with documents owed": "1", "Agents healthy": "5 of 8"}
    speed = {"Longest wait for the coordinator", "Records written by the coordinator", "Amendments after start", "Full check runs for a task", "Check minutes for a task",
             "Lessons", "Duties for a task at each depth"}   # the numbers of the speed rules: their values are checked in attack.sh
    need({k: v for k, v in tiles.items() if k not in speed} == want and speed <= set(tiles),
         "tiles differ: " + str({k: (tiles.get(k), v) for k, v in want.items() if tiles.get(k) != v} or sorted(set(tiles) - set(want) - speed) or sorted(speed - set(tiles))))
    need(tiles["Amendments after start"] == "0" and tiles["Full check runs for a task"] == "not recorded" and re.fullmatch(r"\d+ / \d+ / \d+", tiles["Duties for a task at each depth"]),
         "the tiles of the speed rules: " + str({k: tiles[k] for k in speed}))
    need(re.search(r"Project health: .*Needs the owner", page) and "1 question waits for the owner" in words(upper) and "4 tasks are blocked" in words(upper), "the header does not say why")
elif case == "agents":
    got = {r.split()[0]: r for r in rows("agents")}
    for role, word, why in (("coordinator", "Ready", "it holds no task in work"), ("builder-1", "Waiting", "for coordinator to answer its question"),
                            ("builder-2", "Stalled", "14 turns on one step"), ("builder-3", "Waiting", "blocked: no test account"),
                            ("reviewer-1", "Stalled", "it holds task T\\d+ and recorded nothing for 6 hours"), ("reviewer-2", "Working", "task T"), ("release-docs", "Working", "task T")):
        need(role in got and re.match(r"\s*%s\s+%s\s+%s" % (role, word, why), got[role]), f"{role} is not {word} ({why}): {got.get(role)}")
    need(re.search(r"\s30 h\s", got["reviewer-1"]) and " 14 " in got["builder-2"], "the age or the turns are missing")
    need("seven states: not started, ready, working, waiting, paused, stalled, replaced" in text, "the page does not name the seven states")
    need("claude-haiku-4-5 / sonnet (differs)" in got["release-docs"] and "claude-sonnet-4-5 / sonnet" in got["builder-1"] and "(differs)" not in got["builder-1"], "the model check is missing")
    need(re.search(r"T21\s+3 of 8: Report\s+the work of builder-1\s+the next step\s+no\s", got["builder-1"]), "task, step, doing and next are not shown: " + got["builder-1"])
    need(re.search(r"\s2\s+0\s+2\s*, oldest", got["coordinator"]) or re.search(r"\d+\s*, oldest", got["coordinator"]), "records not yet read are not counted: " + got["coordinator"])
elif case == "agentnumbers":
    clean = lambda x: html.unescape(re.sub(r"<[^>]+>", "", x)).strip()   # a cell has no closing tag: it ends where the next one starts
    heads = [clean(h) for h in re.split(r"<th(?: [^>]*)?>", sect("agents").split("</thead>")[0])[1:]]
    at = {name: heads.index(name) for name in ("Messages written", "Verdicts given", "Tasks passed at the first review")}
    cells = {}
    for r in re.findall(r"<tr[^>]*>(?!<th)(.*)", sect("agents")):
        c = [clean(x) for x in re.split(r"<td[^>]*>", r)[1:]]
        cells[c[0]] = c
    msgs = sorted((json.load(open(p)) for p in (root / "messages").glob("*.json")), key=lambda m: (m.get("time", ""), m.get("seq", 0), m["id"]))
    cards = {c["task"]: c for c in (json.load(open(p)) for p in (root / "tasks").glob("*.json"))}
    verdicts = {}
    for m in msgs:
        if m["type"] == "handover" and m.get("result") in ("PASS", "NOT PASS") and m["task"] in cards and cards[m["task"]].get("reviewer") == m["from"]:
            verdicts.setdefault(m["task"], []).append(m)
    need(len(cells) >= 8 and sum(len(v) for v in verdicts.values()) >= 5, "the fixture is too small to say anything")
    for role, c in cells.items():
        written = sum(m["from"] == role for m in msgs)
        given = sum(m["from"] == role for v in verdicts.values() for m in v)
        judged = [v for t, v in verdicts.items() if cards[t].get("builder") == role]
        first = f"{sum(v[0]['result'] == 'PASS' for v in judged)} of {len(judged)}" if judged else "-"
        want = [str(written), str(given) if given else "-", first]
        need([c[at[k]] for k in at] == want, f"{role}: the page says {[c[at[k]] for k in at]}, the records say {want}")
    need(any(c[at["Verdicts given"]] != "-" for c in cells.values()) and any(c[at["Tasks passed at the first review"]] not in ("-", "0 of 0") for c in cells.values()), "no agent of the fixture has a verdict or a judged task")
elif case == "challenges":
    got = rows("challenges")
    for what in (r"Question without a reply\s+T21\s+builder-1\s+coordinator\s+which currency does the form show\s+A reply from coordinator. Needed: the currency of the form\s+5 h",
                 r"Blocker without a reply\s+T23\s+builder-3\s+coordinator", r"Failed review more than once\s+T25\s.*2 review rounds did not pass.*coordinator changes the approach",
                 r"Review not passed\s+T24\s.*with 2 defects\s+builder-1 fixes the defects, then reviewer-1 verifies again", r"Review not passed\s+T25\s.*with 3 defects",
                 r"Task blocked\s+T27\s.*waiting for the price list", r"Possibly stuck\s+T22\s.*builder-2 has spent 14 turns", r"Over the turn budget\s+T21\s.*budget of 2",
                 r"Ready while a builder is free\s.*10 tasks are ready and builder-4 is free\s+The coordinator assigns", r"Finished without documents\s+T26\s.*README.md",
                 r"Requirement without a task\s.*Requirement R7 ", r"Agent on another model\s.*release-docs runs on claude-haiku-4-5"):
        need(any(re.search(what, r) for r in got), f"no line for: {what}")
    need(not any("may the form use the shared style" in r for r in got), "a question that has a reply is listed as open")
    need(page.index('id="numbers"') < page.index('id="challenges"') < page.index('id="work"'), "the section is not right after the key numbers")
elif case == "connected":
    part = sect("connected")
    chain = re.findall(r">(T\d+)</a>", part.split("</p>")[0])
    need(chain == ["T21"] + [f"T{i}" for i in range(41, 61)], f"the longest chain is {chain}")
    need(re.search(r"Next up.*?<p><a href=\"#t-T41\">T41</a></p>", part, re.S), "next up is not task 41")
    boxes = re.findall(r'<a href="#(t-T\d+)"><g', part)
    need("<svg" in part and {"t-T21", "t-T22", "t-T25", "t-T41"} <= set(boxes) and "Not drawn" not in part and "Each box leads to its task" in part, f"the drawing holds {boxes}")
    arch = rows("architecture")
    need(any(re.search(r"api\s+Takes orders\s+store\s+7\s+20\s", r) for r in arch) and any(re.search(r"store\s+Keeps orders\s+nothing\s", r) for r in arch), f"components: {arch}")
elif case == "look":
    need(upper.count("<h1>") == 1 and page.count("<h1>") == 0 and page.count("<style>") == 1, "more than one title or style sheet")
    styles = re.findall(r'style="([^"]*)"', body)
    need(all(re.fullmatch(r"width:\d+%", s) for s in styles), f"style attributes other than the width of a bar: {[s for s in styles if not re.fullmatch(r'width:[0-9]+%', s)][:3]}")
    sys.path.insert(0, str(root))
    import team_page
    need(team_page.CSS in page, "the page does not carry the kit's one style sheet")
    known = set(re.findall(r"\.([a-z][a-z0-9-]*)", team_page.CSS))
    used = {c for group in re.findall(r'class="([^"]*)"', body) for c in group.split()}
    need(used <= known and not re.search(r"class='", body), f"classes that the shared style does not define: {sorted(used - known)}")
    sections = re.findall(r'<(?:section|details) class="sec" id="([a-z]+)">(?:<summary>)?<h2>', page)
    need(len(sections) == len(HEADS) == page.count("class=\"sec\"") == page.count("<h2>"), "a section without an id or with another heading level")
    need(re.findall(r'<a href="#([a-z]+)">', page.split("</nav>")[0]) == sections, "the bar of contents does not link every section")
    need("prefers-color-scheme:dark" in page and "@media print" in page and "position:sticky" in page and "overflow-x:auto" in page, "dark, print, sticky bar or scrolling tables are missing")
    cards = [json.loads(p.read_text()) for p in (root / "tasks").glob("*.json")]
    rest = page
    for c in cards:
        if c.get("pr"):
            rest = rest.replace(html.escape(c["pr"]), "")
    need(not re.search(r"https?:|//", rest.replace('<meta http-equiv="refresh" content="30">', "", 1)) and "src=" not in rest and "@import" not in rest and "url(" not in rest, "the page reaches outside itself")
    need("https://code.example/pull/7" in page, "a recorded pull request is not linked")
    jargon = re.findall(r".{30}\b(?:cards?|hub|acks?)\b.{20}", text, re.I)[:3]   # named outside the f-string: Python before 3.12 reads no backslash inside one
    need(not re.search(r"\b(cards?|hub|acks?)\b", text, re.I), f"jargon in the text: {jargon}")
    need("The times below are UTC" in text and text.count("UTC") == 1, f"UTC is named {text.count('UTC')} times")
    need(not re.search(r"\d{4}-\d\d-\d\dT|\d\d:\d\d:\d\d", text), "a date in another format")
elif case == "escaped":
    need("<script>alert" not in page and "&lt;script&gt;alert(1)&lt;/script&gt; &amp; more" in page, "the title is not escaped")
elif case == "empty":
    need(re.findall(r"<h2>(.*?)</h2>", page) == HEADS, "sections are missing")
    for words in ("No goal is recorded yet.", "Done when: not recorded.", "Vision: not recorded", "No task is recorded yet.", "No architecture is recorded yet.",
                  "No flow is recorded yet.", "No agent has recorded a status yet.", "On track"):
        need(words in text, f"the empty project does not say: {words}")
    need("0 of 0 tasks are done" in upper and "The plan has no tasks yet." in upper and tiles["Requirements covered"] == "not recorded" and tiles["First-review pass rate"] == "not recorded"
         and tiles["Reviews for a done task"] == "not recorded" and tiles["Hours from assign to Done"] == "not enough data" and tiles["Agents healthy"] == "not recorded", str(tiles))
    need(text.count("None.") >= 6, "empty lists are not written the same way")
PY
( cd "$DB" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 "$TMP/dashfix.py" 60 && python3 team.py board ) > "$TMP/dash.out" 2>&1
dc() { python3 "$TMP/dashcheck.py" "$@" 2>&1; }
ok "the dashboard of a project of 60 tasks builds without an error" bash -c "! grep -q 'Traceback\|Error' '$TMP/dash.out' && [ -s '$DB/DASHBOARD.html' ]"
ok "dashboard: the header, every section in its order, and the eight steps at the foot" dc sections "$DB"
ok "dashboard: every one of the 60 tasks has a row, and every link to a task, from needs, unblocks and the other sections, leads to a row" dc rows "$DB" 60
ok "dashboard: the key numbers equal what the records give (done, ready, blocked, coverage, verdicts, first-pass rate, rounds, time to done)" dc numbers "$DB"
ok "dashboard: every agent has one line with its state, one of seven, and the reason, as team_agent works them out" dc agents "$DB"
ok "dashboard, row 91: for every agent the messages written, the verdicts given and the tasks passed at the first review equal the records" dc agentnumbers "$DB"
ok "dashboard: challenges and open questions name what is needed and from whom, right after the key numbers" dc challenges "$DB"
ok "dashboard: the longest chain, what comes next, the drawing of the tasks in work, and the components with their tasks" dc connected "$DB"
ok "dashboard: one look: the shared style sheet, only its classes, no style of its own, one heading level, nothing from outside, no jargon" dc look "$DB"
ok "dashboard: a title that holds a script is shown as text" dc escaped "$DB"
( cd "$TMP/dash0" && python3 team.py board ) > "$TMP/dash0.out" 2>&1
ok "dashboard: an empty project builds without an error and says what is not recorded" bash -c "! grep -q 'Traceback' '$TMP/dash0.out' && python3 '$TMP/dashcheck.py' empty '$TMP/dash0'"
ok "dashboard: not written again when only an agent's line or the clock changed; written again when a task changed" bash -c "cd '$DB' && cp DASHBOARD.html before.html && sleep 1 && python3 -c \"
import json; s=json.load(open('status/builder-1.json')); s.update(doing='something else now', updated='2031-01-01 00:00 UTC', turns_on_step=20, blocked='stuck on a tool'); json.dump(s, open('status/builder-1.json','w'))
m=json.load(open('models/builder-1.json')); json.dump(m, open('models/builder-1.json','w'))\" && python3 team.py board && cmp -s DASHBOARD.html before.html && python3 -c \"
import json; c=json.load(open('tasks/T31.json')); c['blocked']='a new reason'; json.dump(c, open('tasks/T31.json','w'))\" && python3 team.py board && ! cmp -s DASHBOARD.html before.html && grep -q 'something else now' DASHBOARD.html; R=\$?; rm -f before.html; exit \$R"
dfl() { ( cd "$DB" && python3 team.py "$@" 2>&1 ); }
refused "a builder records a flow of the architecture" dfl flow builder-1 --name "Place an order" --steps "web > api > store"
refused "a flow with one step" dfl flow product-manager --name "Place an order" --steps "web"
ok "the product manager records a flow" dfl flow product-manager --name "Place an order" --steps "web > api > store" --about "A customer sends the basket"
dfl board >/dev/null
has "dashboard: a recorded flow is shown with its steps in order" "Place an order<td class=\"w\">web → api → store<td class=\"w\">A customer sends the basket" cat "$DB/DASHBOARD.html"
BIG="$( cd "$TMP/dashbig" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 "$TMP/dashfix.py" 2000 && python3 -c '
import os, re, subprocess, sys, time
t = time.time(); r = subprocess.run([sys.executable, "team.py", "board"], capture_output=True, text=True); took = time.time() - t
page = open("DASHBOARD.html").read() if os.path.exists("DASHBOARD.html") else ""
print("%d rows, %d bytes, %.1f s%s" % (len(re.findall("<tr id=\"t-", page)), len(page.encode()), took, r.stderr[-300:]))' 2>&1 )"
# Time never fails this test: it runs on the computer of whoever installs the kit, beside whatever else runs there. The
# seconds are printed as information. The limits of speed live in speed.sh alone, which is run alone.
echo "      a plan of 2,000 tasks: $BIG (the board and the dashboard together; limit: 1,500,000 bytes; the time is information, its limit is in speed.sh)"
python3 -c "import sys; sys.exit(0 if float(sys.argv[5]) <= 60 else 1)" $BIG 2>/dev/null || echo "      NOTE: a slow computer, or one that is busy: the page of 2,000 tasks took more than 60 s to build. Nothing fails on time here."
ok "dashboard: a plan of 2,000 tasks lists 2,000 rows in under 1.5 MB" python3 -c "
import sys; rows, size = int(sys.argv[1]), int(sys.argv[3]); assert rows == 2000 and size < 1500000, sys.argv[1:]" $BIG
ok "... and every link of the large page leads to a row" dc rows "$TMP/dashbig" 2000
# --- the lifecycle: Created and eight steps, one table of moves for every role, evidence for each move, the owner's word as the only way around ---
L="$TMP/life"; mkdir -p "$L"; cp "$SRC"/team*.py "$ROOMY" "$L/"; ( cd "$L" && git init -q && git config user.email t@t && git config user.name t )
lt() { ( cd "$L" && python3 team.py "$@" 2>&1 ); }
lstage() { ( cd "$L" && python3 -c "import json, sys; from team_life import stage_of; print(stage_of(json.load(open('tasks/' + sys.argv[1] + '.json'))))" "$1" ); }
S2="2 Confirm pickup"; S3="3 Report"; S4="4 Settle"; S5="5 Independently verify"; S6="6 Close"; S7="7 Refresh dashboard"; S8="8 Select next work"
# skips FROM-NAME ROLE STEP...: every listed step is refused for that role, and the card stays where it is
skips() { local from="$1" role="$2" at s; shift 2; at="$(lstage 01)"; for s in "$@"; do
    refused "from $from, $role cannot put the card at '$s'" lt card "$role" 01 --step "$s"; done
  N=$((N+1)); if [ "$(lstage 01)" = "$at" ]; then echo "ok    ... and the card is still at $at"; else fails "the card left $at" ": $(lstage 01)"; fi; }
lt setting coordinator --key host --value local >/dev/null; lt status coordinator --doing plan --next assign >/dev/null
lt card coordinator 01 --title One --goal "the first command works" --reviewer reviewer-1 --uses none >/dev/null
has "the tool prints the table of moves: Created and eight steps, seven moves forward and five named returns" "Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify > 6 Close > 7 Refresh dashboard > 8 Select next work" lt moves
ok "... each move forward is one step, and the returns are named" bash -c "cd '$L' && [ \$(python3 team.py moves | grep -c '^MOVE ') = 7 ] && [ \$(python3 team.py moves | grep -c '^RETURN') = 5 ]"
has "a new card is Created: show says so" '"step": "Created"' lt show coordinator
has "... by the one name everywhere: the step shown with it is no other" '"step": "Created"' lt show coordinator
has "a card that is not complete does not leave Created, and one message lists all that is missing" "the card lacks an acceptance list (team.py criterion)" lt card coordinator 01 --status "In progress" --step "$S2" --held-by builder-1
lt card coordinator 09 --title Bare >/dev/null
has "... goal, acceptance list and reviewer are named together" "the card lacks a goal (--goal), an acceptance list (team.py criterion), a reviewer (--reviewer)" lt card coordinator 09 --status "In progress" --step "$S2" --held-by builder-1
lt criterion coordinator 01 --id A1 --text "the first command prints its one line when it is run" --check "run the command" --expect "the output says so" >/dev/null
lok lt 01
for S in "$S3" "$S4" "$S5" "$S6" "$S7" "$S8"; do refused "from Created, the coordinator cannot start the card at '$S'" lt card coordinator 01 --status "In progress" --step "$S" --held-by builder-1; done
ok "Created -> Confirm pickup: the assign is accepted" lt card coordinator 01 --status "In progress" --step "$S2" --held-by builder-1 --next "post the plan"
skips "Confirm pickup" coordinator "$S4" "$S5" "$S6" "$S7" "$S8"
skips "Confirm pickup" builder-1 "$S4" "$S5" "$S6" "$S7" "$S8"
refused "... a role that does not hold the card moves nothing" lt card reviewer-1 01 --step "$S3"
refused "... and no card goes back to Created" lt card coordinator 01 --status Specified
has "Confirm pickup -> Report without a record of the builder is refused, and the refusal names what is missing" "no record of builder-1 on task 01 yet" lt card coordinator 01 --step "$S3"
ok "... the builder's own move is that record" lt card builder-1 01 --step "$S3"
skips "Report" coordinator "$S2" "$S5" "$S6" "$S7" "$S8"
skips "Report" builder-1 "$S2" "$S5" "$S6" "$S7" "$S8"
has "Report -> Settle without the builder's hand-over is refused" "no hand-over of builder-1, the builder, with its evidence" lt card coordinator 01 --step "$S4"
lt finish builder-1 --task 01 --result done --subject "the report is posted" --well w --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" >/dev/null
ok "... the hand-over with its head commit moves the card to Settle" [ "$(lstage 01)" = "$S4" ]
skips "Settle" coordinator "$S2" "$S3" "$S6" "$S7" "$S8"
skips "Settle" product-manager "$S5" "$S6"
ok "Settle -> Verify: the coordinator gives the card to the reviewer" lt card coordinator 01 --status "In review" --step "$S5" --held-by reviewer-1 --next verify
skips "Verify" coordinator "$S2" "$S4" "$S7" "$S8"
skips "Verify" reviewer-1 "$S4" "$S7" "$S8"
has "Verify -> Close without a verdict is refused" "the last verdict of reviewer-1, the card's reviewer .* is not a PASS" lt card coordinator 01 --step "$S6"
has "Verify -> Report, the named return, is refused without a NOT PASS" "the last verdict of reviewer-1, the card's reviewer .* is not a NOT PASS" lt card coordinator 01 --status "In progress" --step "$S3" --held-by builder-1
lt verify reviewer-1 01 --id A1 --passes yes --evidence "ran it and saw the line" --commit c000001 >/dev/null
lt finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well w --ref commit=c000001 >/dev/null
ok "... the PASS moves the card to Close" [ "$(lstage 01)" = "$S6" ]
skips "Close" coordinator "$S2" "$S3" "$S4" "$S8"
has "Close -> Verify, the named return, is refused without a later commit" "no report of the builder that names another commit" lt card coordinator 01 --step "$S5" --held-by reviewer-1
has "Close -> Refresh dashboard without the record of the merge is refused" "no record of the merge: team.py landed" lt card coordinator 01 --status Closed
lt landed coordinator 01 --branch dev --commit c000001 >/dev/null
ok "... with the merge recorded the card closes" lt card coordinator 01 --status Closed --next documents
ok "... and it is at Refresh dashboard" [ "$(lstage 01)" = "$S7" ]
skips "Refresh dashboard" coordinator "$S2" "$S3" "$S4" "$S5" "$S6"
has "Refresh dashboard -> Select next work without the document records is refused" "no document record for" lt card coordinator 01 --status Done
for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md docs/PRD.md docs/ARCHITECTURE.md; do lt doc coordinator 01 --file $F --state no-change --reason "nothing changed" >/dev/null; done
has "... with every document recorded and no check of them the card is not Done" "are not checked by a role that did not write them" lt card coordinator 01 --status Done --next none
has "... the coordinator recorded documents itself, so it cannot be the role that checks them" "checked by its reviewer" lt docs-check coordinator 01 --evidence "every claim is in the verdict"
lt docs-check reviewer-1 01 --evidence "every sentence that says it works is in the verdict" >/dev/null
has "... with every document recorded and checked the card is Done, and the tool names what it unblocks" "Task 01 is Done. It unblocks: no task" lt card coordinator 01 --status Done --next none
skips "Select next work" coordinator "$S2" "$S3" "$S4" "$S5" "$S6" "$S7"
has "the history prints the step names in order" "STEPS: Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify > 6 Close > 7 Refresh dashboard > 8 Select next work. Now: 8 Select next work" lt history 01
has "doctor: every recorded move is a move of the table" "ok    the lifecycle holds: each of 2 cards is where its records put it, by moves of the table" lt doctor
# doctor reads the mark that run.sh leaves in a role folder as a wake-up
has "doctor: with no wait, no wake setting and no runner, nothing wakes a role: a fault" "FAULT nothing wakes a role when work arrives" lt doctor
echo "2026-01-01 10:00 UTC" > "$L/.runner"
has "doctor: the mark of run.sh in this folder counts as a wake-up, and the line says when it last started a turn" "ok    a wake-up is configured: run.sh last started a turn in this folder on 2026-01-01 10:00 UTC" lt doctor
lacks "... and the fault is gone" "nothing wakes a role" lt doctor
: > "$L/.runner"
has "doctor: an empty mark is no wake-up" "FAULT nothing wakes a role when work arrives" lt doctor
rm -f "$L/.runner"
# the owner's word is the only way around, and it is recorded
lt card coordinator 02 --title Two --goal "the second command works" --reviewer reviewer-1 --uses none >/dev/null
lt criterion coordinator 02 --id A1 --text "the second command prints its one line when it is run" --check "run the command" --expect "the output says so" >/dev/null
lok lt 02
lt card coordinator 02 --status "In progress" --step "$S2" --held-by builder-1 >/dev/null
has "a move outside the table is accepted on the owner's word, and says so" "Recorded as a move on the owner's word: \"skip the plan, the report is in the old system\"" lt card coordinator 02 --step "$S4" --held-by coordinator --owner-said "skip the plan, the report is in the old system"
has "... the history shows the words" "MOVED ON THE OWNER'S WORD: from '2 Confirm pickup' to '4 Settle' by coordinator" lt history 02
has "... doctor counts it and reports no fault for it" "1 move made on the owner's word" lt doctor
lt board >/dev/null
has "... the dashboard counts the moves made on the owner's word" 'class="num">1</div><div class="lab">Moves made on the owner' cat "$L/DASHBOARD.html"
has "... and lists the move under challenges" "Move made on the owner&#x27;s word" cat "$L/DASHBOARD.html"
has "the dashboard shows Created as a stage" "<td>Created" bash -c "cd '$L' && python3 team.py card coordinator 03 --title Three --goal 'the third command works' --reviewer reviewer-1 --uses none >/dev/null && python3 team.py board >/dev/null && cat DASHBOARD.html"
has "Settle -> Verify without a report is refused" "no report of builder-1, the builder, is recorded" lt card coordinator 02 --status "In review" --step "$S5" --held-by reviewer-1
# a card changed by hand: the save check refuses it for the coordinator too, doctor and the dashboard name it
( cd "$L" && git add -A && git commit -qm base )
( cd "$L" && sed -i.bak 's/"step": "4 Settle"/"step": "6 Close"/; s/"status": "In progress"/"status": "In review"/' tasks/02.json && rm -f tasks/02.json.bak )
has "a card moved by hand is refused at the save, also for the coordinator" "REFUSED tasks/02.json: the card cannot go from '4 Settle' to '6 Close': each step is a move of the table with its evidence in the records" lt check coordinator
has "... doctor reports it as a fault" "FAULT lifecycle broken: task 02 is at '6 Close', and its last recorded move ended at '4 Settle': the card was changed by hand" lt doctor
lt board >/dev/null
has "... and the dashboard lists it under challenges" "Lifecycle broken" cat "$L/DASHBOARD.html"
( cd "$L" && git checkout -q -- tasks/02.json )
# cards moved by an older version: listed, not faults; a need that names no card is a fault
( cd "$L" && python3 - <<'PY'
import glob, json
for path in glob.glob("journal/*.jsonl"):
    lines = [json.loads(l) for l in open(path)]
    for e in lines:
        if e.get("event") == "card" and e.get("task") == "01":
            for k in ("stage", "was", "move", "by", "why"):
                e.pop(k, None)
    open(path, "w").write("".join(json.dumps(e) + "\n" for e in lines))
PY
)
has "a card whose moves were recorded by an older version is listed as older history" "NOTE  older history: 1 cards were moved by an earlier version, which recorded no step (01)" lt doctor
lacks "... and is not a fault" "lifecycle broken" lt doctor
lt card coordinator 03 --needs 77 >/dev/null
has "a need that names a task without a card is a fault in doctor" "FAULT 1 needs name a task that has no card (03 needs 77)" lt doctor
has "... and that card is not ready: plan --next says what it waits for" "WAITS task 03 (need): needs task 77 (no card)" lt plan --next
# --- the scheduler: with schedule = auto the tool makes the routine moves, only moves of the table, within its limits ---
SC="$TMP/sched"; mkdir -p "$SC"; cp "$SRC"/team*.py "$ROOMY" "$SC/"; ( cd "$SC" && git init -q )
st() { ( cd "$SC" && python3 team.py "$@" 2>&1 ); }
scard() { ( cd "$SC" && python3 -c "import json, sys; c = json.load(open('tasks/' + sys.argv[1] + '.json')); print(c['held_by'], '|', c['step'], '|', c['status'])" "$1" ); }
st setting coordinator --key host --value local >/dev/null; st status coordinator --doing plan --next assign >/dev/null
for R in builder-1:1 builder-2:2 reviewer-1:; do st role coordinator --name "${R%%:*}" --model sonnet --lane "${R#*:}" >/dev/null; done
for R in builder-1 builder-2 reviewer-1; do st model "$R" --seen sonnet >/dev/null; st status "$R" --doing ready --next "wait for a task" >/dev/null; done   # each chat started and recorded a status: a role without one is no free builder
mk() { st card coordinator "$1" --title "Task $1" --goal "command $1 works well" --lane "$2" --uses none ${3:+--reviewer "$3"} ${4:+--needs "$4"} >/dev/null
       st criterion coordinator "$1" --id A1 --text "command $1 prints its one line when it is run" --check "run the command" --expect "the output says so" >/dev/null; lok st "$1" "${3:-reviewer-1}"; }
mk 01 1 reviewer-1; mk 02 1 reviewer-1 03; mk 03 1 reviewer-1; mk 07 1 reviewer-1; mk 04 2 reviewer-1; mk 05 2 ""; mk 06 2 reviewer-1
st card coordinator 04 --person-step "a person signs the contract" >/dev/null
has "the scheduler is off until it is turned on, and says how" "The scheduler is off (setting schedule = coordinator). Turn it on: team.py setting coordinator --key schedule --value auto" st schedule coordinator
lacks "... with it off, creating cards started nothing" "In progress" bash -c "cat '$SC'/tasks/*.json"
st setting coordinator --key schedule_order.1 --value "03" >/dev/null
OUTS="$(st setting coordinator --key schedule --value auto)"; os() { printf '%s\n' "$OUTS"; }
has "turned on, the scheduler starts the pinned card of lane 1 first, not the first of the plan" "SCHEDULED task 03 for builder-1: assign written" os
has "... and in lane 2 the first card that can start: not the one that needs a person, not the one without a reviewer" "SCHEDULED task 06 for builder-2" os
lacks "... one card in build for each builder, no more" "SCHEDULED task 01\|SCHEDULED task 07\|SCHEDULED task 04\|SCHEDULED task 05" os
has "... the card is at Confirm pickup with its builder" "builder-1 | 2 Confirm pickup | In progress" scard 03
has "... and the builder has its assign" '"for": "build"' st inbox builder-1
OUTN="$(st plan --next)"; on() { printf '%s\n' "$OUTN"; }
has "plan --next: a card that waits for a need says which" "WAITS task 02 (need): needs task 03 (In progress, not Done)" on
has "... a card that waits for the limit says the count and the limits" "WAITS task 01 (room): builder-1 has 1 in build, 0 small beside and 0 in review (limits: schedule_build 1, schedule_small 3, schedule_review 2)" on
has "... a card that needs a person says so" "WAITS task 04 (person): it needs a person (a person signs the contract)" on
has "... a card without a reviewer is not assigned, and says what it lacks" "WAITS task 05 (incomplete): the card lacks a reviewer (--reviewer)" on
has "... and each lane names its builder" "^LANE 1 (builder-1): nothing starts now" on
st card builder-1 03 --step "3 Report" >/dev/null
OUTS="$(st finish builder-1 --task 03 --result done --subject "the report is posted" --well w --ref commit=c000003 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")"
has "the first report goes straight to the card's reviewer" "reviewer-1 | 5 Independently verify | In review" scard 03
has "... with its assign, which cites the report" '"for": "review", "cites": "[0-9TZ]*-builder-1-' bash -c "cd '$SC' && python3 team.py inbox reviewer-1 | tr -d '\n' | sed 's/  */ /g'"
has "... and the builder gets the next ready card of its lane at once" "SCHEDULED task 01 for builder-1" os
lacks "the coordinator has a copy, not a duty: its cycle shows no routine hop" "OWED handover\|OWED info\|OWED route\|OWED assign\|OWED schedule" st cycle
has "... the history of the task shows Settle was passed by the tool" "STEPS: Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify" st history 03
st card builder-1 01 --step "3 Report" >/dev/null
OUTS="$(st finish builder-1 --task 01 --result done --subject "the report is posted" --well w --ref commit=c000001 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1")"
lacks "two cards in review: the builder gets no third card" "SCHEDULED" os
has "... plan --next names the limit" "WAITS task 07 (room): builder-1 has 0 in build, 0 small beside and 2 in review (limits: schedule_build 1, schedule_small 3, schedule_review 2)" st plan --next
has "... a wider limit, set by the coordinator, starts it" "SCHEDULED task 07 for builder-1" st setting coordinator --key schedule_review --value 3
st pause coordinator --owner-said "stop for today" >/dev/null
has "a paused team is not scheduled" "Nothing is scheduled" st schedule coordinator
has "... and plan --next says every card waits for the pause" "WAITS task 02 (pause): the team is paused by the owner" st plan --next
st resume coordinator --owner-said "go on" >/dev/null
st verify reviewer-1 03 --id A1 --passes yes --evidence "ran it and saw the line" --commit c000003 >/dev/null
st finish reviewer-1 --task 03 --result PASS --subject "every point passes" --well w --ref commit=c000003 >/dev/null
has "a PASS opens the merge by itself: the card is at Close with the role that merges" "coordinator | 6 Close | In review" scard 03
has "... the merge is a duty of that role, and the tool merges nothing" "task 03 is with you at '6 Close': this project has no merger, so you merge its branch at commit c000003" st cycle
OUTS="$(st landed coordinator 03 --branch dev --commit c000003)"
has "the record of the merge closes the card" "Task 03 is Closed" os
has "... and gives every owner of a required document its duty" "Documents assign written for \['product-manager', 'release-docs'\]" os
has "... the card is at Refresh dashboard" "coordinator | 7 Refresh dashboard | Closed" scard 03
for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do OUTS="$(st doc release-docs 03 --file $F --state no-change --reason "nothing changed")"; done
lacks "while a document is open the reviewer has no check to do" "checks them" os
for F in docs/PRD.md docs/ARCHITECTURE.md; do OUTS="$(st doc product-manager 03 --file $F --state no-change --reason "nothing changed")"; done
has "with the last document recorded the reviewer gets the check of the documents" "Task 03 went to reviewer-1 with its assign" os
has "... as an assign" '"for": "documents-check"' st inbox reviewer-1
OUTS="$(st finish reviewer-1 --task 03 --result done --subject "the documents are checked" --well w --ref doc=README.md)"
has "the reviewer's hand-over makes the card Done" "coordinator | 8 Select next work | Done" scard 03
has "... every card it unblocks is named" "Task 03 is Done. It unblocks: 02" os
has "... in one record" '"unblocks": \["02"\]' bash -c "tr -d '\n' < '$SC/unblocked/03.json' | sed 's/  */ /g; s/\[ /[/; s/ \]/]/'"
has "... and the history prints the step names in order" "STEPS: Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify > 6 Close > 7 Refresh dashboard > 8 Select next work. Now: 8 Select next work" st history 03
ok "every move the scheduler made is a move of the table" bash -c "cd '$SC' && python3 -c \"
import json, glob
from team_life import TABLE
made = [e for p in glob.glob('journal/*.jsonl') for e in map(json.loads, open(p)) if e.get('by') == 'scheduler' and e.get('was')]
assert len(made) >= 6 and all((e['was'], e['stage']) in TABLE for e in made), made\""
has "... and the scheduler cannot make a move the table does not hold" "The scheduler may not move task 02 from 'Created' to '5 Independently verify'" bash -c "cd '$SC' && python3 -c \"
import json, team_route
from team_core import Refused
old = json.load(open('tasks/02.json'))
try:
    team_route.write('coordinator', old, {**old, 'status': 'In review', 'step': '5 Independently verify'})
except Refused as why:
    print(why)\""
has "doctor says the scheduler is on" "ok    the scheduler is on (schedule = auto)" st doctor
st board >/dev/null
has "the dashboard shows what starts next in each lane and why each waiting task waits" "What starts next in each lane, and why each waiting task waits" cat "$SC/DASHBOARD.html"
has "... with the same reasons as plan --next" "(person): it needs a person (a person signs the contract)" cat "$SC/DASHBOARD.html"
# a late commit after the PASS re-opens the review of that commit: the named return of the table
st verify reviewer-1 01 --id A1 --passes yes --evidence "ran it and saw the line" --commit c000001 >/dev/null
st finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well w --ref pr=1 --ref commit=c000001 >/dev/null
has "a commit reported after the PASS puts the card back at Verify with its reviewer" "Task 01 is back at '5 Independently verify' with reviewer-1" st send builder-1 --to coordinator --type info --task 01 --subject "one more commit pushed" --ref pr=1 --ref commit=c000009
has "... and the history names the return" "6 Close > 5 Independently verify" st history 01
# a report with an open question of its builder is the coordinator's: the tool does not pass Settle for it
st send builder-1 --to coordinator --type question --task 07 --subject "which price list applies to task 07" --need "the name of the price list" >/dev/null
st card builder-1 07 --step "3 Report" >/dev/null
st finish builder-1 --task 07 --result done --subject "the report is posted" --well w --ref commit=c000007 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" >/dev/null
has "a report whose builder has an open question is not sent on by the tool: it waits at Settle with the coordinator" "coordinator | 4 Settle | In progress" scard 07
has "... and it is a duty of the coordinator, an exception the tool leaves to it" "OWED route: task 07 is with you at .4 Settle.: question .* of builder-1 has no reply" st cycle
# --- the merge record: the merged head is the verdict's commit, on the present base ---
SM="$TMP/merge"; mkdir -p "$SM/state" "$SM/code/src/core"; cp "$SRC"/team*.py "$ROOMY" "$SM/state/"; ( cd "$SM/state" && git init -q )
G() { git -C "$SM/code" -c user.email=t@t -c user.name=t "$@"; }
( cd "$SM/code" && git init -q -b dev . && echo "x = 1" > src/core/a.py && echo "y = 1" > src/core/b.py && G add -A && G commit -qm base ) >/dev/null
G checkout -q -b t1; echo "x = 2" > "$SM/code/src/core/a.py"; G commit -qam "task 01"; V1=$(G rev-parse HEAD)
G commit -q --allow-empty -m "the same tree"; H1=$(G rev-parse HEAD); echo "x = 3" > "$SM/code/src/core/a.py"; G commit -qam "another change"; H2=$(G rev-parse HEAD)
G checkout -q -b t2 dev; echo "y = 2" > "$SM/code/src/core/b.py"; G commit -qam "task 02"; V2=$(G rev-parse HEAD)
mt2() { ( cd "$SM/state" && python3 team.py "$@" 2>&1 ); }
mt2 setting coordinator --key host --value local >/dev/null; mt2 component product-manager --name core --purpose "the core" --paths "src/core/*" --pattern "import core" >/dev/null
mpass() { mt2 verify reviewer-1 "$1" --id A1 --passes yes --evidence "$3" --commit "$2" >/dev/null; G checkout -q --detach "$2" 2>/dev/null; mt2 arch reviewer-1 --root "$SM/code" --task "$1" --commit "$2" >/dev/null
  mt2 finish reviewer-1 --task "$1" --result PASS --subject "every point passes" --well ran --ref commit="$2" --body V; }
for T in 01 02; do mt2 card coordinator $T --title "Task $T" --goal "command $T works well" --reviewer reviewer-1 --holds "src/core/$T.py" --uses none >/dev/null
  mt2 criterion coordinator $T --id A1 --text "command $T prints its one line when it is run" --check "run the command" --expect "the output says so" >/dev/null; lok mt2 $T
  mt2 card coordinator $T --status "In progress" --step "2 Confirm pickup" --held-by builder-1 >/dev/null
  mt2 card coordinator $T --status "In review" --step "5 Independently verify" --held-by reviewer-1 --owner-said "set up for the test of the merge record" >/dev/null; done
( cd "$SM/state" && sed -i.bak 's#"src/core/0[12].py"#"src/core/a.py"#' tasks/01.json tasks/02.json && rm -f tasks/*.bak )
ok "set-up: the reviewer verifies task 01 and gives its PASS, and the card is at Close" mpass 01 "$V1" "ran it and saw the line"
ok "set-up: the same for task 02" mpass 02 "$V2" "ran it and saw the line"
has "a merge record whose head is not the verdict's commit is refused, and says how to name the head" "the verdict is for commit $V1, and the merged head is $H1. Name the head that was merged with --head" mt2 landed coordinator 01 --branch dev --commit "$H1"
has "... another commit that gives another tree on the base is refused, and the tool prints both trees" "they give the trees [0-9a-f]\{40\} and [0-9a-f]\{40\}. The reviewer verifies the points on $H2" mt2 landed coordinator 01 --branch dev --commit "$H2" --root "$SM/code"
has "... another commit that gives the same tree on the base is accepted, with the proof" "PROOF the verdict's commit $V1 and the merged head $H1 give the same tree on the base [0-9a-f]*: \([0-9a-f]\{40\}\) and \1" mt2 landed coordinator 01 --branch dev --commit "$H1" --root "$SM/code"
has "the second change to the same component is refused: the first was merged after its points were verified" "task 01 changed the component core on dev ($H1, .*) after the points of task 02 were verified" mt2 landed coordinator 02 --branch dev --commit "$V2"
has "... the refusal says what to do" "Bring the branch of task 02 up to the present dev, run the checks on that commit, and the reviewer verifies the points on it" mt2 landed coordinator 02 --branch dev --commit "$V2"
mt2 card coordinator 02 --step "5 Independently verify" --held-by reviewer-1 --owner-said "verify it again on the same commit" >/dev/null
ok "... the reviewer verifies it again and gives a new PASS" mpass 02 "$V2" "ran it again"
has "... verified again on a commit that does not hold the first merge, it is still refused when the tool can see the code" "task 01 changed the component core" mt2 landed coordinator 02 --branch dev --commit "$V2" --root "$SM/code"
G checkout -q t2; G merge -q -m "bring task 02 up to the base" "$H1" >/dev/null 2>&1; W2=$(G rev-parse HEAD)
has "... the builder reports the new head, and the card goes back to its reviewer" "Task 02 is back at '5 Independently verify' with reviewer-1" mt2 send builder-1 --to coordinator --type info --task 02 --subject "brought up to the base" --ref commit="$W2"
ok "... who verifies the points on it and gives its PASS" mpass 02 "$W2" "ran the checks on the commit that holds the base"
has "... on a commit that holds the present base and was verified there, the merge is recorded" "Task 02 recorded as merged into dev at $W2" mt2 landed coordinator 02 --branch dev --commit "$W2" --root "$SM/code"
mt2 setting coordinator --key host --value github >/dev/null
has "the merge duty names the second account where the code host needs one, and the person where the task needs one" "This task needs a person first (a person signs the release): the merge waits for that. A second account approves the request before the merge (team.py approval); a request is merged by the push of the candidate or on the code host." bash -c "cd '$SM/state' && python3 -c \"from team_flow import merge_text; print(merge_text({'task': '02', 'person_step': 'a person signs the release'}, 'abc1234'))\""
has "every routine move has its listener: with team.py loaded, each event of the tool has a registered handler" "ok" bash -c "cd '$TMP/coordinator' && python3 -c \"
import team, team_core
want = {'closed', 'done', 'landed', 'docs-recorded', 'docs-checked', 'schedule', 'setting', 'board'}
assert set(team_core.HANDLERS) >= want and all(team_core.HANDLERS[e] for e in want), sorted(want - set(team_core.HANDLERS))
print('ok')\""
has "the limits of the scheduler and the required documents have one default each, in the table of settings" "ok" bash -c "D=\$(mktemp -d '$TMP/in.XXXXXXXX') && cp '$SRC'/team*.py '$ROOMY' \$D/ && cd \$D && python3 -c \"
import team_settings as s
assert s.limit('build') == s.SETTINGS['schedule_build'][0] == 1 and s.limit('review') == s.SETTINGS['schedule_review'][0] == 2
assert s.config()['required_docs'] == s.setting('required_docs') == s.SETTINGS['required_docs'][0] and len(s.setting('required_docs')) == 6
s.save({'schedule_build': 'many'}); assert s.limit('build') == 1
print('ok')\""
has "the chart has no table of its own: who acts, the command and what the scheduler does are columns of the one table of moves" "ok" bash -c "cd '$SRC' && python3 -c \"
import team_chart, team_life
assert not hasattr(team_chart, 'STAGE') and all(len(m) == 7 and all(isinstance(x, str) and x.strip() for x in m) for m in team_life.MOVES)
doc = team_chart.flow_document()
assert '## Each move' in doc and all(m[4] in doc and m[5].replace('|', '/') in doc and m[6] in doc for m in team_life.MOVES), 'a move is not in the document'
old = team_life.MOVES[3]; team_life.MOVES[3] = old[:4] + ('somebody else',) + old[5:]
assert 'somebody else' in team_chart.flow_document() and 'somebody else' in team_chart.diagram_html(str, lambda h, r, **k: str(r))
print('ok')\""
# E4: a role that is registered and whose chat never wrote a record
E4="$(made)"; cp "$SRC"/team*.py "$ROOMY" "$SRC"/import_*.py "$E4/"; ( cd "$E4" && python3 team.py role coordinator --name builder-7 --model m --lane core >/dev/null 2>&1
  python3 team.py card coordinator 1 --title "First" --goal "A first thing works" --reviewer reviewer --lane core >/dev/null 2>&1
  python3 team.py send coordinator --to builder-7 --type info --subject "Welcome to the team" >/dev/null 2>&1 )
has "a registered role without any record of its chat has one line in the cycle: not started, with the way to start it" "AGENT builder-7: not started, 1 messages wait for it" bash -c "cd '$E4' && python3 team.py cycle"
lacks "nothing is owed for a role that has not started, a follow-up of its unread messages included" "OWED.*builder-7" bash -c "cd '$E4' && python3 -c \"
import json, pathlib
for p in pathlib.Path('messages').glob('*.json'):
    m = json.loads(p.read_text()); m['time'] = '2020-01-01T00:00:00Z'; p.write_text(json.dumps(m))\" && python3 team.py cycle"
lacks "a role that has not started is not listed as a free builder" "Free builders:.*builder-7" bash -c "cd '$E4' && python3 team.py next"
has "once its chat has written a record it is a free builder" "Free builders:.*builder-7" bash -c "cd '$E4' && python3 team.py status builder-7 --task none --step none --doing 'reads the project' --next 'wait for an assign' >/dev/null 2>&1; python3 team.py next"
# D16: the order of work follows the chain. Task 01 stands alone and comes first in the plan; 02 has two open tasks behind it (03 needs 02, 04 needs 03).
D16="$TMP/d16"; mkdir -p "$D16"; cp "$SRC"/team*.py "$ROOMY" "$D16/"; ( cd "$D16" && git init -q -b team-state . && python3 team.py setting coordinator --key work.open_max --value 9 >/dev/null ); d16() { ( cd "$D16" && python3 team.py "$@" 2>&1 ); }
( d16 status coordinator --doing plan --next assign; d16 role coordinator --name builder-1 --model m --lane 1; d16 role coordinator --name reviewer-1 --model m; d16 status builder-1 --doing wait --next "take a task"
  for T in 01 02 03 04; do d16 card coordinator $T --title "Task $T" --goal "command $T prints its own line" --reviewer reviewer-1 --lane 1 --uses none --holds "src/t$T"
    d16 criterion product-manager $T --id A1 --text "command $T prints the line: ok $T" --check "run command $T" --expect "ok $T"; d16 list-check coordinator $T --result pass --evidence "read every point"
    d16 list-final product-manager $T --traits 'none: the tool is tested'; d16 list-read reviewer-1 $T; done
  d16 card coordinator 03 --needs 02; d16 card coordinator 04 --needs 03 ) >/dev/null 2>&1
has "D16: of two tasks that can start, the one with the longer chain behind it is listed first, with the chain" "^READY task 02 (lane 1): Task 02 \[chain 2 behind\]|READY task 01 (lane 1): Task 01|WAITS task 03: needs task 02 (Specified, not Done) \[chain 1 behind\]|" bash -c "cd '$D16' && python3 team.py next | tr '\n' '|'"
has "D16: ... the lane starts that task next, and the line names the chain" "^LANE 1 (builder-1): next is task 02 .* \[chain 2 behind\]$" d16 plan --next
has "D16: ... the task that stands alone waits for it" "WAITS task 01 (limit): task 02 starts first in this lane" d16 plan --next
has "D16: ... the cycle lists the ready tasks in the same order" "Ready: \['02', '01'\]" d16 cycle
has "D16: the plan prints the longest chain and how many can start" "^PLAN ORDER: longest chain 3, 2 can start" d16 plan
d16 board >/dev/null 2>&1
has "D16: the dashboard says the longest open chain in tasks, with its sentence" "The longest chain, not the count of tasks, says how far the end is: the plan cannot end sooner than 3 tasks in a row" cat "$D16/DASHBOARD.html"
( d16 send coordinator --to builder-1 --type assign --task 01 --subject "build task 01" --ref for=build; d16 send coordinator --to builder-1 --type assign --task 02 --subject "build task 02" --ref for=build
  d16 setting coordinator --key schedule_build --value 2; d16 card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1; d16 card coordinator 02 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 ) >/dev/null 2>&1
has "D16: a builder that holds both is shown the task with the chain behind it, in its brief" "Holds task 02 .*\[chain 2 behind\]" d16 brief builder-1
( d16 status reviewer-1 --doing wait --next "verify"; d16 status builder-1 --task 02 --step "2 Confirm pickup" --doing plan --next build; d16 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next build
  for T in 01 02; do d16 card builder-1 $T --step "3 Report"; d16 finish builder-1 --task $T --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body R --attacked "an empty input" --not-attacked "a broken stream" --faults "planted=1 caught=1 chosen-by=reviewer-1"
    d16 card coordinator $T --status "In review" --step "5 Independently verify" --held-by reviewer-1 --next "verify the branch"; done ) >/dev/null 2>&1
has "D16: the duties of a reviewer that holds both name the task with the chain behind it first" "^02 01 $" bash -c "cd '$D16' && python3 team.py due reviewer-1 | grep -o '^DUE task 0[12]' | cut -c10- | tr '\n' ' '"
has "D16: ... and that line says how long the chain is" "^DUE task 02 at step 5 Independently verify: .*\[chain 2 behind\]$" d16 due reviewer-1
has "D16: an order-only line (--after) breaks a tie and makes no task wait" "^READY task 06 .*|READY task 05 " bash -c "cd '$D16' && for T in 05 06; do python3 team.py card coordinator \$T --title \"Task \$T\" --goal \"command \$T prints its own line\" --reviewer reviewer-1 --lane 2 --uses none --holds src/t\$T >/dev/null; python3 team.py criterion product-manager \$T --id A1 --text \"command \$T prints the line: ok \$T\" --check \"run command \$T\" --expect \"ok \$T\" >/dev/null; python3 team.py list-check coordinator \$T --result pass --evidence 'read every point' >/dev/null; python3 team.py list-final product-manager \$T --traits 'none: the tool is tested' >/dev/null; python3 team.py list-read reviewer-1 \$T >/dev/null; done; python3 team.py card coordinator 05 --after 06 >/dev/null; python3 team.py next | grep '^READY task 0[56]' | tr '\n' '|'"
# D22: five cards that nothing keeps from starting but the list; two lists are final. Both numbers are printed.
D22="$TMP/d22"; mkdir -p "$D22"; cp "$SRC"/team*.py "$ROOMY" "$D22/"; ( cd "$D22" && git init -q -b team-state . ); d22() { ( cd "$D22" && python3 team.py "$@" 2>&1 ); }
( d22 status coordinator --doing plan --next assign; d22 role coordinator --name builder-1 --model m --lane 1; d22 role coordinator --name reviewer-1 --model m; d22 status builder-1 --doing wait --next "take a task"
  for T in 01 02 03 04 05; do d22 card coordinator $T --title "Task $T" --goal "command $T prints its own line" --reviewer reviewer-1 --lane 1 --uses none --holds "src/t$T"
    d22 criterion product-manager $T --id A1 --text "command $T prints the line: ok $T" --check "run command $T" --expect "ok $T"; done
  for T in 01 02; do d22 list-check coordinator $T --result pass --evidence "read every point"; d22 list-final product-manager $T --traits 'none: the tool is tested'; d22 list-read reviewer-1 $T; done ) >/dev/null 2>&1
has "D22: plan --next prints how many cards are ready and how many of them have a final list" "^ready: 5 (with a final list: 2); 3 wait only for their acceptance list" d22 plan --next
d22 board >/dev/null 2>&1
has "D22: ... the board prints both numbers" "^\*\*Ready:\*\* \"ready: 5 (with a final list: 2); 3 wait only for their acceptance list" cat "$D22/BOARD.md"
has "D22: ... and so does the dashboard, in the lanes" "ready: 5 (with a final list: 2)" cat "$D22/DASHBOARD.html"
has "D22: ... only the two with a final list are ready to assign (C20)" "Ready: \['01', '02'\]" d22 cycle
# C13: the health page is reachable from elsewhere: the save runs the owner's command on the page when it changed.
C13="$TMP/c13"; mkdir -p "$C13/out"; git init -q --bare "$C13/remote.git"; git init -q -b team-state "$C13/state"; cp "$SRC"/team*.py "$SRC"/sync.sh "$SRC"/gate.sh "$ROOMY" "$SRC"/.gitignore "$C13/state/"
c13() { ( cd "$C13/state" && python3 team.py "$@" 2>&1 ); }; s13() { ( cd "$C13/state" && ./sync.sh coordinator "a save" 2>&1 ); }
( cd "$C13/state" && git config user.email t@t && git config user.name t && git remote add origin ../remote.git && echo coordinator > .role && git add -A && git commit -qm seed && git push -q origin team-state
  python3 team.py status coordinator --doing plan --next assign; python3 team.py card coordinator 01 --title One --goal "command 01 prints its line" --uses none ) >/dev/null 2>&1
has "C13: with no setting the coordinator's brief says that the page is not published, and how to change that" "^DASHBOARD: not published; set publish.command and publish.url, or send ../state/DASHBOARD.html to the owner$" c13 brief coordinator
lacks "C13: ... and a save publishes nothing" "PUBLISHED" s13
printf '#!/bin/sh\ncp "$1" "%s/page.html" && echo "$KIT_PAGE" > "%s/env.txt"\n' "$C13/out" "$C13/out" > "$C13/copy.sh"; chmod +x "$C13/copy.sh"
ok "C13: the coordinator names the command and the address (publish.command, publish.url)" bash -c "cd '$C13/state' && python3 team.py setting coordinator --key publish.command --value '$C13/copy.sh' && python3 team.py setting coordinator --key publish.url --value 'https://pages.example/health'"
c13 card coordinator 02 --title Two --goal "command 02 prints its line" --uses none >/dev/null
has "C13: a save that changed the page prints PUBLISHED and the address, after State saved." "State saved\..*PUBLISHED https://pages.example/health" bash -c "cd '$C13/state' && ./sync.sh coordinator 'a save' 2>&1 | tr '\n' ' '"
has "C13: ... the copy is the page of this save, with its visible Built time; the command got the path as its argument and as KIT_PAGE" "^same DASHBOARD.html$" bash -c "cmp -s '$C13/state/DASHBOARD.html' '$C13/out/page.html' && grep -q 'Built 20[0-9-]* [0-9:]* from the team.s records' '$C13/out/page.html' && echo same \$(basename \$(cat '$C13/out/env.txt'))"
lacks "C13: a save that did not change the page publishes nothing again" "PUBLISHED" s13
printf '#!/bin/sh\necho "no route to the host of the page" >&2; exit 9\n' > "$C13/copy.sh"; c13 card coordinator 03 --title Three --goal "command 03 prints its line" --uses none >/dev/null
has "C13: when the command fails the save is still saved, and one line says why the page is not published" "State saved\..*NOT PUBLISHED: no route to the host of the page" bash -c "cd '$C13/state' && ./sync.sh coordinator 'a save' 2>&1 | tr '\n' ' '"
has "N5: a page whose last send failed is owed by the coordinator, with the reason and the way on" "OWED publish: the health page that people open is older than the records: its last send failed (no route to the host of the page). Send it: team.py publish coordinator" c13 cycle
printf '#!/bin/sh\ncp "$1" "%s/page.html"\n' "$C13/out" > "$C13/copy.sh"; c13 publish coordinator >/dev/null; lacks "N5: ... and no more once it went out" "OWED publish" c13 cycle
( cd "$C13/state" && sed -i.b 's/<!-- lines \([a-f0-9]*\) at [^>]* -->/<!-- lines \1 at 2030-01-01 10:00 UTC -->/' DASHBOARD.html && rm DASHBOARD.html.b ); lacks "N5: a page that was written a moment ago waits for the next save" "OWED publish" c13 cycle
( cd "$C13/state" && sed -i.b 's/at 2030-01-01/at 2020-01-01/' DASHBOARD.html && rm DASHBOARD.html.b ); has "N5: ... one that has not gone out for more than ten minutes is owed" "OWED publish: .*it changed and was not sent from here" c13 cycle
line5() { ( cd "$C13/state" && cp DASHBOARD.html ../before.html && python3 -c "
import json; s = json.load(open('status/coordinator.json')); s.update(doing='$1'); json.dump(s, open('status/coordinator.json', 'w'))" && python3 team.py board >/dev/null; cmp -s DASHBOARD.html ../before.html && echo same || echo new ); }
has "N5: a role's own line is on the page again once the written page is older than ten minutes" "^new$" line5 "something else"
has "N5: ... and not before" "^same$" line5 "one more thing"
has "C13: the coordinator's brief prints the address" "^DASHBOARD: https://pages.example/health$" c13 brief coordinator
has "C13: a command of the never list is not set" "REFUSED publish.command matches the never list of the team" c13 setting coordinator --key publish.command --value "terraform apply -auto-approve"
has "C13: a command that holds a key is not set: the owner keeps it in the environment" "REFUSED publish.command looks like it holds a key or a password" c13 setting coordinator --key publish.command --value "upload --token ghp_""abcdefghijklmnopqrstuvwxyz0123456789"
has "C13: the doctor has one line for it" "DASHBOARD: https://pages.example/health" c13 doctor coordinator
# M3: what stands behind each card, the rows of work and who runs dry. All of it is counted when it is asked.
# Card 01 lacks its list (30 tasks behind it), 40 waits for the owner (12), 60 is blocked (3). 80 to 84 are at the review.
M3="$TMP/m3"; mkdir -p "$M3"; cp "$SRC"/team*.py "$ROOMY" "$M3/"; ( cd "$M3" && git init -q -b team-state . && git config user.email t@t && git config user.name t ); m3() { ( cd "$M3" && python3 team.py "$@" 2>&1 ); }
( m3 status coordinator --doing plan --next assign; m3 role coordinator --name builder-1 --model m --lane 1; for R in reviewer-1 reviewer-2 product-manager; do m3 role coordinator --name $R --model m; done
  for R in builder-1 reviewer-1 reviewer-2 product-manager; do m3 status $R --doing wait --next "take a task"; done; m3 read product-manager ) >/dev/null 2>&1
m3plan() { ( cd "$M3" && python3 - "$@" <<'PY'
import json, sys
from team_core import now
def card(t, needs=(), **more):
    c = {"task": t, "title": "Task " + t, "status": "Specified", "step": "1 Assign", "held_by": "coordinator", "next": "assign", "blocked": "none", "updated": now(), "goal": f"command {t} prints its own line",
         "reviewer": "reviewer-1", "builder": "", "needs": list(needs), "uses": "none", "lane": "1", "holds": ["src/t" + t], "notes": "", "requirements": [], "begun": {}, **more}
    json.dump(c, open(f"tasks/{t}.json", "w"))
import os
os.makedirs("tasks", exist_ok=True)
if sys.argv[1] == "more":
    card("99", ["40"])
elif sys.argv[1] == "plan":
    for head, first, n, more in (("01", 2, 30, {}), ("40", 41, 12, {}), ("60", 61, 3, {"blocked": "no test account"})):
        card(head, **more)
        for i in range(first, first + n):
            card(f"{i:02d}", [head])
elif sys.argv[1] == "reviews":
    for i in range(5):
        card(f"8{i}", status="In review", step="5 Independently verify", held_by="reviewer-1", builder="builder-1", next="verify")
    card("90", status="In progress", step="4 Settle", held_by="product-manager", builder="builder-1", next="settle the open question")
PY
) }
m3plan plan
has "M3: a question to the owner says how many tasks wait for its answer" "12 tasks wait for this answer" m3 owner coordinator --ask "Which of the two shops goes first" --task 40 --recommend "the first" --default "the task waits"
m3 brief coordinator > "$TMP/m3.brief"
has "M3: the brief names the cards that hold others back, the largest number first, each with its number" "^HOLDS BACK 30: task 01 HOLDS BACK 12: task 40 HOLDS BACK 3: task 60 $" bash -c "grep -o 'HOLDS BACK [0-9]*: task [0-9]*' '$TMP/m3.brief' | tr '\n' ' '"
has "M3: ... with what each waits for" "HOLDS BACK 30: task 01 waits for its acceptance list.*HOLDS BACK 12: task 40 waits for the owner.*HOLDS BACK 3: task 60 waits for what blocks it: no test account" bash -c "tr '\n' ' ' < '$TMP/m3.brief'"
has "M3: ... and the cycle says the same" "^HOLDS BACK 30: task 01" m3 cycle
m3plan more
has "M3: the number of the question is counted when it is shown: 13 once a task was added" "Which of the two shops goes first.*13 tasks wait for this answer" m3 cycle
ok "M3: ... and no number is written into the question" bash -c "! grep -rq 'tasks wait' '$M3/owner'"
m3plan reviews; ( for T in 80 81; do m3 status reviewer-1 --task $T --step "5 Independently verify" --doing "reading the change" --next verify; done ) >/dev/null 2>&1
has "M3: ROWS counts each row for each role, begun and not begun" "^ROWS .*settle 1 .*verify 5 (reviewer-1 2+3)" m3 brief coordinator
has "M3: ... marks the longest row of work that nobody began" "^ROWS .*verify 5 (reviewer-1 2+3) <- longest" m3 cycle
has "M3: DRY names the roles that have nothing after their present card, and what could feed them" "^DRY builder-1, reviewer-2: nothing waits for them; [0-9]* cards are ready, [0-9]* cards lack only a final list" m3 brief coordinator
has "M3: the product manager is told the settle first, then the lists, the one with the most tasks behind it first" "^task 90 list of task 01 $" bash -c "cd '$M3' && python3 team.py due product-manager | grep -o '^DUE task 90\|^DUE list of task 01' | cut -c5- | tr '\n' ' '"
has "M3: ... and that line says how many stand behind it" "^DUE list of task 01: .*\[chain 30 behind\]" m3 due product-manager
has "M3: the plan warns of a card without a final list that more than a quarter of the open plan waits for" "task 01.*no final acceptance list, and 30 tasks wait behind it" m3 plan --all
m3 board >/dev/null 2>&1
ok "M3: the page has one table of the rows, and what holds others back comes first among the challenges" python3 - "$M3/DASHBOARD.html" <<'PY'
import re, sys
p = open(sys.argv[1]).read(); sec = lambda i: re.search(r'<details class="sec" id="%s">(.*?)</details>' % i, p, re.S).group(1)
rows, hard = re.sub(r"<[^>]+>", " ", sec("rows")), re.sub(r"<[^>]+>", " ", sec("challenges"))
assert re.search(r"verify \(the longest\)\s+5\s+3\s+reviewer-1 2 \+ 3", rows), rows
assert re.search(r"Age\s+Holds back other tasks\s+01\s.*30 tasks stand behind it", hard, re.S), hard[:400]
PY
# M4: one list of what waits for a person. One entry of each source; none of them is owed besides.
M4="$TMP/m4"; mkdir -p "$M4"; cp "$SRC"/team*.py "$ROOMY" "$M4/"; ( cd "$M4" && git init -q -b team-state . && git config user.email t@t && git config user.name t ); m4() { ( cd "$M4" && python3 team.py "$@" 2>&1 ); }
( m4 status coordinator --doing plan --next assign; for R in builder-1 builder-2 builder-3; do m4 role coordinator --name $R --model opus --lane 1; done; m4 role coordinator --name reviewer-1 --model opus
  m4 status builder-1 --doing wait --next "take a task"; m4 status builder-2 --doing wait --next "take a task"; m4 status reviewer-1 --doing wait --next verify; m4 model builder-2 --seen haiku
  for T in 01 02 03; do m4 card coordinator $T --title "Task $T" --goal "command $T prints its own line" --reviewer reviewer-1 --lane 1 --uses none --holds "src/t$T"; done
  for T in 11 12; do m4 card coordinator $T --title "Task $T" --goal "command $T prints its own line" --needs 02 --uses none; done; m4 card coordinator 13 --title "Task 13" --goal "command 13 prints" --needs 01 --uses none
  m4 card coordinator 02 --person-step "press the button on the test device"; m4 card coordinator 03 --blocked "the test account is locked"
  m4 owner coordinator --ask "May the page be public" --task 01 --recommend no --default "it stays closed" ) >/dev/null 2>&1
has "M4: a blocker names the one thing a person has to press in the chat of its sender (--person)" "written for coordinator" m4 send builder-1 --to coordinator --type blocker --subject "the product asks for a permission" --need "a person answers it" --person "answer its permission question: may it run the device tool"
refused "... and no other type of message does" m4 send builder-1 --to coordinator --type question --subject "the product asks for a permission" --need "a person answers it" --person "answer it"
refused "... and no secret stands in it" m4 send builder-1 --to coordinator --type blocker --subject "the product asks for a key" --need "a person answers it" --person "type the pass""word=hunter2hunter2"
m4 brief coordinator > "$TMP/m4.brief"; m4 cycle > "$TMP/m4.cycle"
has "M4: the brief begins with what waits for a person, and with their number" "^WAITS FOR A PERSON 6$" head -1 "$TMP/m4.brief"
has "M4: ... the entry with the most tasks behind it first, then the others, one line each" "^  do the step of task 02.*press the button.*2 tasks behind it)   answer .*May the page be public.*1 task waits for this answer" bash -c "sed -n '2,3p' '$TMP/m4.brief' | tr '\n' ' '"
for W in "open the chat of builder-1 and answer its permission question: may it run the device tool" "clear what blocks task 03: the test account is locked" "start the chat of builder-3 " "switch the chat of builder-2 to opus"; do
  has "M4: ... it holds: $W" "^  $W" cat "$TMP/m4.brief"; done
lacks "M4: ... and nothing of it is owed by the coordinator besides" "^OWED \(answer\|unblock\|person\|model\|follow-up\|recover\)" cat "$TMP/m4.cycle"
m4 board >/dev/null 2>&1
ok "M4: the page begins with the same list" python3 - "$M4/DASHBOARD.html" <<'PY'
import re, sys
p = open(sys.argv[1]).read()
assert re.findall(r'<section class="sec" id="([a-z]+)">', p)[0] == "waits"
s = re.search(r'<section class="sec" id="waits">(.*?)</section>', p, re.S).group(1)
assert len(re.findall(r"<tr[^>]*>", s)) == 6 and "press the button" in s and "May the page be public" not in s and "May the page be public" in p.split("Waiting for you</h2>")[1].split("<h2>Team")[0], s
PY
m4 status builder-1 --doing "the permission was given" --next "take a task" >/dev/null
lacks "M4: the entry of a chat goes with the next record of that role; nobody has to clear it" "open the chat of builder-1" m4 brief coordinator
has "M4: ... a card that was marked as blocked by hand stays until the mark is taken away" "clear what blocks task 03" m4 brief coordinator
( Q="$(ls "$M4/owner" | head -1)"; m4 owner coordinator --answer "${Q%.json}" --text "no" ) >/dev/null 2>&1
lacks "M4: ... and a question goes with the owner's answer" "May the page be public" m4 cycle
# M4: the preflight of a chat: the commands it will need, run once while a person is there.
m4 setting coordinator --key checks.quick.unit --value "true" >/dev/null; m4 setting coordinator --key checks.preflight --value '["device-tool list"]' >/dev/null
has "M4: preflight prints the commands this chat will need: state, checks, a push that sends nothing, the project's own" "team.py inbox builder-1.*sync.sh builder-1.*checks.sh quick.*git push --dry-run origin .*device-tool list" bash -c "cd '$M4' && python3 team.py preflight builder-1 | tr '\n' ' '"
has "M4: ... with --done it is recorded, with what the product did not allow" "^PREFLIGHT DONE builder-1: the product did not allow device-tool list" m4 preflight builder-1 --done --refused "device-tool list"
m4 model builder-1 --seen opus >/dev/null
ok "M4: ... as a field of the record the chat makes of itself, and a new model keeps it" python3 -c "import json; r = json.load(open('$M4/models/builder-1.json')); assert r['model'] == 'opus' and r['preflight']['refused'] == ['device-tool list'], r"
has "M4: ... the doctor has a note for each role without one, never a fault" "^NOTE  no preflight is recorded for builder-2, coordinator, reviewer-1" m4 doctor coordinator
has "M4: ... and for a command the product refused" "^NOTE  the product did not allow builder-1: device-tool list" m4 doctor coordinator
# M8: a cancelled task on the page and in its history.
M8="$TMP/m8"; mkdir -p "$M8"; cp "$SRC"/team*.py "$ROOMY" "$M8/"; ( cd "$M8" && git init -q -b team-state . ); m8() { ( cd "$M8" && python3 team.py "$@" 2>&1 ); }
( m8 status coordinator --doing plan --next assign; for T in 01 02; do m8 card coordinator $T --title "Task $T" --goal "command $T prints its own line" --uses none; done
  m8 decide coordinator --task 02 --asked-by coordinator --question "is task 02 needed" --decision "no, task 01 does it" --reason "the two commands print the same" ) >/dev/null 2>&1
has "M8: the coordinator cancels a task by a recorded decision" "^Card of task 02 written: Cancelled at 1 Assign, held by coordinator" m8 card coordinator 02 --status Cancelled --decision D1
m8 board >/dev/null 2>&1
ok "M8: the page counts it apart: the totals speak of one task, a line says that one was cancelled, and its row names the decision" python3 - "$M8/DASHBOARD.html" <<'PY'
import re, sys
p = open(sys.argv[1]).read(); text = re.sub(r"<[^>]+>", " ", p)
assert "0 of 1 task is done" in text or "0 of 1 task are done" in text and "1 task was cancelled by a decision and is not counted" in text, text[:900]
assert "Cancelled by D1, it was at Created" in text
PY
has "M8: ... history names the decision and the last place" "STEPS: Created > Cancelled. Now: Cancelled" m8 history 02
has "M8: ... a search finds the decision by its number" "D1" m8 search "print the same" --kind decision
has "M8: ... the table of moves prints the way to it" "^END    any place before the merge -> Cancelled (cancel): a recorded decision" m8 moves
# M11: one paragraph for the brief of every helper, made from the settings; the doctor looks at the deny rules of this folder.
M11="$TMP/m11"; mkdir -p "$M11/code/.claude" "$M11/state"; M11="$(cd "$M11" && pwd -P)"; cp "$SRC"/team*.py "$ROOMY" "$M11/state/"; ( cd "$M11/state" && git init -q . ; cd "$M11/code" && git init -q -b dev . && git config user.email t@t && git config user.name t && echo '{}' > .claude/settings.json && git add -A && git commit -qm c )
m11() { ( cd "$M11/code" && python3 ../state/team.py "$@" 2>&1 ); }
( m11 status coordinator --doing plan --next assign; m11 card coordinator 01 --title "Task 01" --goal "command 01 prints its own line" --uses none; m11 setting coordinator --key private --value '["/srv/private notes", "/srv/keys"]' ) >/dev/null
has "M11: a private folder is named by its whole path" "^REFUSED" m11 setting coordinator --key private --value '["notes"]'
has "M11: a helper has a copy of its own first" "^REFUSED A helper works in a copy of its own.*team.py copy builder-1 01 --for helper" m11 helper builder-1 01
m11 copy builder-1 01 --for helper --branch claude/h1 --commit dev >/dev/null; m11 helper builder-1 01 > "$TMP/m11.txt"
ok "M11: the paragraph names the copy, the folder it may search, the private folders, and what a helper never does" bash -c "[ \"\$(wc -l < '$TMP/m11.txt')\" -eq 1 ] && grep -q 'You work in $M11/copies/01-1 .*search only in $M11 .*never read /srv/private notes, /srv/keys.*no full check, no quick check.*never publish.*write no record' '$TMP/m11.txt'"
has "M11: the doctor names a private folder without a deny rule here, and who adds it" "FAULT no deny rule for the private folders /srv/private notes, /srv/keys in .*the installer with --role" m11 doctor --code "$M11/code"
echo '{"permissions": {"deny": ["Read(//srv/private notes/**)", "Read(//srv/keys/**)"]}}' > "$M11/code/.claude/settings.local.json"
has "M11: ... and is content when each has one" "^ok    each of 2 private folders has a deny rule" m11 doctor --code "$M11/code"
mkdir -p "$TMP/besides"; m11 setting coordinator --key private --value "[\"$(cd "$TMP/besides" && pwd -P)\"]" --owner-said "another folder" >/dev/null
has "M11: ... a private folder beside the folders of the team is a note, with the advice to move it" "NOTE  .*/besides lies beside the folders of the team" m11 doctor --code "$M11/code"
echo; busy_said; echo "$N cases, $FAIL failed."
exit $((FAIL > 0))
