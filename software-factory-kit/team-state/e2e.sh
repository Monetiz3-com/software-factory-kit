#!/usr/bin/env bash
# End-to-end runs of the team state tool. Each works in a temporary folder and touches nothing else.
#   main:  a whole small project, three tasks in two lanes, from an empty register to "GOAL MET" through all eight
#          steps, with a failed verification that the tool routes to the builder and back to the reviewer itself,
#          a head that moves after a PASS, a blocker and a note on the way. Every agent works in its own copy.
#   local: one task without a code host: every report and verdict is found in the history of the task, and no
#          printed line names a pull request.
#   auto:  two tasks go from assign to Done with no person: run.sh starts every turn, and a stand-in for the agent
#          command does what the due lines ask.
#   sched: three tasks in a chain over two lanes with the scheduler (schedule = auto): the coordinator makes no
#          move; the same with a coordinator that never takes a turn; the same with schedule = coordinator.
# Usage: ./e2e.sh [main|local|auto|sched]     Without a word all four run. It prints each stage and ends with
#        "E2E PASSED" or the first stage that failed.
set -u
unset TEAM_ROLE TEAM_STATE_DIR CLAUDE_PROJECT_DIR KIT_GATE_HELD   # the tests never use the role or the state folder of the chat that runs them
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
SRC="$(cd "$(dirname "$0")" && pwd)"
TMP="$(made)" && [ -d "$TMP" ] || { echo "No temporary folder could be made. Nothing was run." >&2; exit 2; }
PATH="$(python3 "$SRC/test_outside.py" "$TMP" $$):$PATH" && export PATH || exit 2   # no test reaches a real service
cd "$TMP" || exit 2   # a command whose own folder is missing runs here, never in the folder this was started from
export KIT_GATE_DIR="$TMP/.gate" KIT_GATE_FREE_MB=999999   # the queue of this run: it waits for no other program and no disk of this computer
[ -n "${KEEP:-}" ] || trap 'clean "$TMP"' EXIT; [ -z "${KEEP:-}" ] || echo "kept $TMP"
. "$SRC/test_busy.sh" || exit 2   # ROOMY, until_true, fails
ROLES="coordinator product-manager builder-1 builder-2 reviewer-1 reviewer-2 release-docs"
WANT="${1:-all}"; want() { [ "$WANT" = all ] || [ "$WANT" = "$1" ]; }; W="$TMP"; LOG=/dev/null; PASSED=""
# team_at <folder> <state folder inside each role folder, or .> <roles>: a shared copy with the tool, and one copy for each role.
team_at() { local at="$1" sub="$2" R; shift 2; mkdir -p "$at"; git init -q --bare "$at/remote.git"; git init -q -b team-state "$at/seed"
  cp "$SRC"/team*.py "$SRC"/sync.sh "$SRC"/gate.sh "$ROOMY" "$SRC"/run.sh "$SRC"/.gitattributes "$SRC"/.gitignore "$at/seed/"
  ( cd "$at/seed" && git add -A && git -c user.email=t@t -c user.name=t commit -qm seed && git push -q "$at/remote.git" team-state ) 2>/dev/null
  for R in "$@"; do D="$at/$R"; [ "$sub" = . ] || D="$D/$sub"; git clone -q -b team-state "$at/remote.git" "$D" 2>/dev/null; git -C "$D" config user.email t@t; git -C "$D" config user.name "$R"; done; }
team_at "$TMP" . $ROLES
die() { { if too_busy; then echo "BUSY  $STAGE: could not be judged, this computer is busy"; else echo "E2E FAILED at: $STAGE"; fi; echo "$1"; } >&2; exit 1; }   # on the error output: a caller that hides what a command prints still shows the failure
stage() { STAGE="$1"; echo "stage: $1"; }
# as ROLE command...  : pull, run one tool command as that agent, fail on a refusal
# W is the folder of the run in work; LOG takes every line the tool prints in it.
as() { local r="$1"; shift; local out; out=$(cd "$W/$r" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py "$@" 2>&1) || die "$r: team.py $*: $out"
       case "$out" in *REFUSED*) die "$r: team.py $*: $out";; esac; LAST="$out"; echo "$out" >> "$LOG"; }
no() { local r="$1"; shift; local out; out=$(cd "$W/$r" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py "$@" 2>&1)
       case "$out" in *REFUSED*) echo "$out" >> "$LOG";; *) die "$r: team.py $* should have been refused: $out";; esac; }
save() { local out; out=$(cd "$W/$1" && ./sync.sh "$1" e2e 2>&1); case "$out" in *"State saved."*) ;; *) die "$1 could not save: $out";; esac; }
owed() { local out; out=$(cd "$W/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py cycle --strict 2>&1); local rc=$?
         [ "$1" = yes ] && { [ $rc -eq 3 ] || die "the loop should owe something: $out"; }
         [ "$1" = no ] && { [ $rc -eq 0 ] || die "the loop should owe nothing: $out"; }; CYCLE="$out"; echo "$out" >> "$LOG"; }
has() { case "$CYCLE" in *"$1"*) ;; *) die "the loop output lacks '$1': $CYCLE";; esac; }
tip() { git -C "$CODE" rev-parse --short HEAD; }
inbox_has() { local out; out=$(cd "$W/$1" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py inbox "$1"); case "$out" in *"$2"*) ;; *) die "the inbox of $1 lacks '$2': $out";; esac; }
inbox_ack() { local r="$1" id; for id in $(cd "$W/$r" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py inbox "$r" | grep -o '"id": "[^"]*' | cut -c8-); do as "$r" ack "$r" "$id"; done; }
# build TASK BUILDER REVIEWER : steps 2 and 3 by the builder
build() { inbox_ack "$2"; as "$2" status "$2" --task "$1" --step "2 Confirm pickup" --doing "plan" --next "post the plan"
          as "$2" reflect "$2" --task "$1" --step "2 Confirm pickup" --well plan --wrong none --weakest none
          as "$2" send "$2" --to coordinator --type handover --task "$1" --result done --subject "the plan is posted" --ref issue=1; save "$2"
          owed yes; has "OWED handover"; inbox_ack coordinator; save coordinator; owed no   # the plan is posted, the card stays with its builder
          as "$2" status "$2" --task "$1" --step "3 Report" --doing "building" --next "report"
          as "$2" reflect "$2" --task "$1" --step "3 Report" --well built --wrong none --weakest "edge cases" --unverified "nothing on real hardware"
          no "$2" send "$2" --to coordinator --type handover --task "$1" --result done --subject "the report is posted" --ref pr="${1#0}" --ref commit="$(tip)"
          as "$2" send "$2" --to coordinator --type handover --task "$1" --result done --subject "the report is posted" --ref pr="${1#0}" --ref commit="$(tip)" \
             --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=2 caught=2 chosen-by=$3"; save "$2"
          owed yes; inbox_ack coordinator
          has "OWED route: 1 card takes the standard move"; as coordinator route coordinator --all; case "$LAST" in *"ROUTED 1"*) ;; *) die "route moved nothing: $LAST";; esac
          as coordinator clear "$2"; save coordinator; owed no; }
# verify TASK REVIEWER COMMIT yes|no
verify() { local sha="$3"; [ "$4" = yes ] && sha=$(git -C "$CODE" rev-parse --short HEAD); set -- "$1" "$2" "$sha" "$4"; as "$2" status "$2" --task "$1" --step "5 Independently verify" --doing verifying --next verdict
           as "$2" verify "$2" "$1" --id A1 --passes "$4" --evidence "ran the command, saw the output" --commit "$3"
           as "$2" reflect "$2" --task "$1" --step "5 Independently verify" --well ran --wrong none --weakest none
           if [ "$4" = yes ]; then no "$2" send "$2" --to coordinator --type handover --task "$1" --result PASS --subject "every point passes" --ref pr="${1#0}" --ref commit="$3"
             as "$2" arch "$2" --root "$CODE" --task "$1" --commit "$3"; as "$2" send "$2" --to coordinator --type handover --task "$1" --result PASS --subject "every point passes" --ref pr="${1#0}" --ref commit="$3"
           else no "$2" send "$2" --to coordinator --type handover --task "$1" --result "NOT PASS" --subject "one defect found" --ref pr="${1#0}" --ref commit="$3"
             as "$2" send "$2" --to coordinator --type handover --task "$1" --result "NOT PASS" --subject "one defect found" --ref pr="${1#0}" --ref commit="$3" --defect "acceptance: defect 1 of the list"; fi; save "$2"; }
# close TASK : steps 6 to 8
close() { inbox_ack coordinator; as coordinator card coordinator "$1" --step "6 Close" --held-by product-manager --next "merge and close"; save coordinator
          as product-manager reflect product-manager --task "$1" --step "6 Close" --well merged --wrong none --weakest none
          VC=$(cd "$TMP/product-manager" && python3 -c 'import json,sys;print(json.load(open("acceptance/"+sys.argv[1]+".json"))["criteria"][0]["commit"])' "$1")
          as product-manager send product-manager --to coordinator --type handover --task "$1" --result done --subject "accepted and merged" --ref pr="${1#0}" --ref commit="$VC"; save product-manager
          inbox_ack coordinator
          [ -f "$TMP/coordinator/landed/$1--dev.json" ] || { no coordinator card coordinator "$1" --status Closed --held-by release-docs --next "update the documents"   # no close without the record of the merge
            as coordinator landed coordinator "$1" --branch dev --pr "${1#0}" --commit "$VC"; }
          as coordinator card coordinator "$1" --status Closed --held-by release-docs --next "update the documents"
          case "$LAST" in *"Documents assign written for ['product-manager', 'release-docs']"*) ;; *) die "closing wrote no documents assign: $LAST";; esac; save coordinator
          inbox_has release-docs "Documents for task $1"; inbox_has product-manager "docs/PRD.md"; inbox_ack release-docs; inbox_ack product-manager
          no coordinator card coordinator "$1" --status Done
          for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do as release-docs doc release-docs "$1" --file "$F" --state updated --commit d0c5d0c; done; save release-docs
          for F in docs/PRD.md docs/ARCHITECTURE.md; do as product-manager doc product-manager "$1" --file "$F" --state no-change --reason "nothing changed"; done; save product-manager
          no coordinator card coordinator "$1" --status Done --step "8 Select next work" --held-by coordinator --next none   # documents recorded, not yet checked by a role that did not write them
          RV=$(cd "$TMP/product-manager" && python3 -c 'import json,sys;print(json.load(open("tasks/"+sys.argv[1]+".json"))["reviewer"])' "$1")
          no "$RV" docs-check "$RV" "$1" --evidence "every sentence that says it works is backed by the verdict"   # C15a: the documents were updated at a commit no merge record holds
          as coordinator landed coordinator "$1" --branch dev --pr "${1#0}" --commit d0c5d0d --for documents; save coordinator
          as "$RV" docs-check "$RV" "$1" --evidence "every sentence that says it works is backed by the verdict"; save "$RV"
          as coordinator card coordinator "$1" --status Done --step "8 Select next work" --held-by coordinator --next none; save coordinator; }

if want main; then
CODE="$TMP/code"; git init -q -b dev "$CODE"; mkdir -p "$CODE/src/core" "$CODE/src/api" "$CODE/src/fetch"
echo "x = 1" > "$CODE/src/core/a.py"; echo "import core" > "$CODE/src/api/b.py"; echo "y = 2" > "$CODE/src/fetch/c.py"
( cd "$CODE" && git add -A && git -c user.email=t@t -c user.name=t commit -qm code )
stage "the product manager records the vision, the architecture and the requirements; the coordinator builds the register"
as product-manager vision product-manager --text "One command line tool that fetches and serves data, simple to run"
as product-manager component product-manager --name core --purpose "shared types" --paths "src/core/*" --pattern "import core"
as product-manager component product-manager --name api --purpose "commands" --paths "src/api/*" --pattern "import api" --uses core
as product-manager component product-manager --name fetch --purpose "fetching" --paths "src/fetch/*" --pattern "import fetch"
for R in R1 R2 R3; do as product-manager requirement product-manager --id $R --text "requirement $R"; done; save product-manager
as coordinator status coordinator --doing planning --next assign
as coordinator card coordinator 01 --title "Base" --goal "the base command works" --reviewer reviewer-1 --lane 1 --holds src/core --requirements R1 --components core --uses none
as coordinator card coordinator 02 --title "On top" --goal "the second command works" --reviewer reviewer-1 --lane 1 --needs 01 --holds src/api --requirements R2 --components api --uses none
as coordinator card coordinator 03 --title "Other lane" --goal "the fetcher works" --reviewer reviewer-2 --lane 2 --holds src/fetch --requirements R3 --components fetch --uses none
for R in builder-1 builder-2 reviewer-1 reviewer-2 release-docs; do as coordinator role coordinator --name $R --model sonnet --effort medium; done; save coordinator
for B in builder-1 builder-2; do as $B status $B --doing "ready" --next "wait for a task"; save $B; done

stage "the loop sends the missing acceptance lists to the product manager, and refuses a start without one"
owed yes; has "OWED plan"; no coordinator card coordinator 01 --status "In progress" --held-by builder-1
for T in 01 02 03; do as product-manager criterion product-manager $T --id A1 --text "the command prints the expected output" --check "run the command" --expect "the output says so"; done; save product-manager
stage "a list is checked, called final and read by the card's reviewer before its task can start"
OUT="$(cd "$W/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py card coordinator 01 --status "In progress" --held-by builder-1 2>&1)" && die "a task started although nobody had checked its acceptance list"
case "$OUT" in *"a check of its acceptance list as it reads now"*) ;; *) die "the refusal does not name the check of the list: $OUT";; esac
save product-manager; for T in 01 02 03; do as coordinator list-check coordinator $T --result pass --evidence "the checker agent read every point"; done; save coordinator   # a list is checked by a role that did not write it
for T in 01 02 03; do as product-manager list-final product-manager $T --traits 'none: the tool is tested'; done; save product-manager
for T in 01 02 03; do R="$(cd "$W/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; python3 -c 'import json, sys; print(json.load(open(f"tasks/{sys.argv[1]}.json"))["reviewer"])' $T)"; as "$R" list-read "$R" $T; save "$R"; done
as product-manager plan; case "$LAST" in *"The plan is aligned"*) ;; *) die "plan not aligned: $LAST";; esac

stage "the loop owes two assignments; task 02 cannot start before 01"
owed yes; has "OWED assign"; no coordinator card coordinator 02 --status "In progress" --held-by builder-1
as coordinator card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan" --budget-turns 20
as coordinator send coordinator --to builder-1 --type assign --task 01 --subject "Task 01 is yours" --ref issue=1
as coordinator card coordinator 03 --status "In progress" --step "2 Confirm pickup" --held-by builder-2 --next "post the plan"
as coordinator send coordinator --to builder-2 --type assign --task 03 --subject "Task 03 is yours" --ref issue=3; save coordinator; owed no

stage "lane 2: builder-2 is blocked, the coordinator replies, the builder leaves a note"
inbox_ack builder-2
no builder-2 send builder-2 --to coordinator --type blocker --task 03 --subject "no test server"
as builder-2 send builder-2 --to coordinator --type blocker --task 03 --subject "no test server" --need "a server address or a fake" --tried "looked in the docs"; save builder-2
owed yes; has "OWED blocker"; has "builder-2: waiting"
BID=$(cd "$TMP/coordinator" && python3 team.py inbox coordinator | grep -o '"id": "[^"]*' | cut -c8- | head -1)
as coordinator ack coordinator "$BID"; owed yes; has "OWED reply"
as coordinator send coordinator --to builder-2 --type answer --task 03 --reply-to "$BID" --subject "use the fake in tests/support"
as coordinator decide coordinator --task 03 --asked-by builder-2 --question "no test server" --decision "use the fake" --reason "no server exists yet"; save coordinator; owed no
as builder-2 note builder-2 --task 03 --text "the fake needs the port option, see tests/support"; save builder-2

stage "a refused command: the agent reports blocked, the coordinator asks the owner once, the answer is recorded"
as reviewer-2 status reviewer-2 --doing "recording a verdict" --next "record it" --blocked "the verdict command was refused in my chat"; save reviewer-2
owed yes; has "OWED unblock: reviewer-2"
as coordinator owner coordinator --ask "May reviewer-2 run the verdict command" --recommend "yes" --default "its task waits" --waiting reviewer-2; save coordinator
owed no; has "WAITS FOR A PERSON"; has "May reviewer-2 run the verdict command"
QID=$(cd "$TMP/coordinator" && ls owner | head -1 | cut -d. -f1)
as coordinator owner coordinator --answer "$QID" --text "yes, allow it"; save coordinator
as reviewer-2 status reviewer-2 --doing "waiting" --next "wait for a card" --blocked none; save reviewer-2; owed no

stage "code that breaks the architecture is caught: core may not use api, and no file may pass 400 lines"
( cd "$CODE" && git checkout -q -b claude/task-bad ) 2>/dev/null   # the size rule compares with the development branch, so the work is on a branch of its own
echo "import api" > "$CODE/src/core/bad.py"; seq 1 450 > "$CODE/src/core/long.py"; ( cd "$CODE" && git add -A && git -c user.email=t@t -c user.name=t commit -qm bad )
OUT=$(cd "$TMP/reviewer-1" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py arch reviewer-1 --root "$CODE"); [ $? -eq 3 ] || die "the architecture check should fail: $OUT"
case "$OUT" in *"component core uses api"*"src/core/long.py: 450 lines, the limit is 400"*) ;; *) die "wrong violations: $OUT";; esac
( cd "$CODE" && git rm -q src/core/bad.py src/core/long.py && git -c user.email=t@t -c user.name=t commit -qm fixed && git checkout -q dev && git merge -q --ff-only claude/task-bad ) 2>/dev/null
as builder-1 code "import core" --root "$CODE"; case "$LAST" in *"src/api/b.py"*) ;; *) die "code search found nothing: $LAST";; esac

stage "lane 1: task 01 is built, fails verification once, is fixed and passes"
build 01 builder-1 reviewer-1
verify 01 reviewer-1 aaa1111 no
stage "the NOT PASS went to the builder by itself, the fix goes to the reviewer by itself; the coordinator only acknowledges its copies"
owed yes; has "OWED info"; has "The tool gave the card to builder-1"; inbox_ack coordinator; save coordinator; owed no
no coordinator card coordinator 01 --status Closed
inbox_has builder-1 '"for": "fix"'; inbox_ack builder-1
as builder-1 status builder-1 --task 01 --step "3 Report" --doing fixing --next report
as builder-1 reflect builder-1 --task 01 --step "3 Report" --well fixed --wrong "missed an edge" --weakest none --failed "a regular expression; it missed encoded input" --lesson "decode before checking"
no builder-1 send builder-1 --to coordinator --type handover --task 01 --result done --subject "the defect is fixed" --ref pr=1 --ref commit="$(tip)"
as builder-1 send builder-1 --to coordinator --type handover --task 01 --result done --subject "the defect is fixed" --ref pr=1 --ref commit="$(tip)" --fixed "1=$(tip)"; save builder-1
owed yes; has "The tool gave the card to reviewer-1"; inbox_ack coordinator
no coordinator lesson coordinator --task 01 --text "decode input before checking it" --source "builder-1 reflection"
as coordinator lesson coordinator --task 01 --text "decode input before checking it" --source "builder-1 reflection" --check tests/test_decode.sh --scope kind:code; save coordinator; owed no
inbox_has reviewer-1 '"for": "verify"'; inbox_ack reviewer-1
verify 01 reviewer-1 bbb2222 yes; owed yes

stage "the head of the pull request moves after the PASS: the reviewer is sent the difference, and the PASS does not count until it is checked"
echo "x = 2" > "$CODE/src/core/a.py"; ( cd "$CODE" && git -c user.email=t@t -c user.name=t commit -qam "one more commit" )
as builder-1 send builder-1 --to coordinator --type info --task 01 --subject "one more commit pushed" --ref pr=1 --ref commit="$(tip)"; save builder-1
inbox_has reviewer-1 "check the difference only"; inbox_ack coordinator; save coordinator
no coordinator landed coordinator 01 --branch dev --pr 1 --commit a000001
as reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence "read the difference, ran the command again" --commit "$(tip)"; inbox_ack reviewer-1; save reviewer-1
no coordinator landed coordinator 01 --branch dev --pr 1 --commit a000001 --head "$(tip)"   # the card went back to Verify: the points alone are no verdict
as reviewer-1 arch reviewer-1 --root "$CODE" --task 01 --commit "$(tip)"; as reviewer-1 reflect reviewer-1 --task 01 --step "5 Independently verify" --well "read the difference" --wrong none --weakest none
as reviewer-1 send reviewer-1 --to coordinator --type handover --task 01 --result PASS --subject "the difference passes too" --ref pr=1 --ref commit="$(tip)"; save reviewer-1; inbox_ack coordinator
no coordinator landed coordinator 01 --branch dev --pr 1 --commit a000001   # the merge commit is not the verdict's commit: the merged head must be named
as coordinator landed coordinator 01 --branch dev --pr 1 --commit a000001 --head "$(tip)"; save coordinator

stage "task 01 closes: documents are required before it is done; then task 02 becomes ready"
close 01; owed yes; has "task 02 is ready for builder"

stage "lane 2 finishes task 03 while lane 1 takes task 02"
as coordinator card coordinator 02 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan"; save coordinator; owed no
build 03 builder-2 reviewer-2; verify 03 reviewer-2 ccc3333 yes; close 03
build 02 builder-1 reviewer-1; verify 02 reviewer-1 ddd4444 yes
stage "with a code host, task 02 closes only after the reviewer's account approved the merge"
( cd "$TMP/coordinator" && git pull -q --rebase origin team-state 2>/dev/null; python3 -c 'import json;c=json.load(open("config.json")) if __import__("os").path.exists("config.json") else {};c["host"]="github";c["accounts"]={"reviewers":["rev-account"]};json.dump(c,open("config.json","w"),indent=2)' ); save coordinator
no coordinator card coordinator 02 --status Closed
no reviewer-1 approval reviewer-1 02 --pr 1 --author dev-account --approver dev-account --commit ddd4444
as reviewer-1 approval reviewer-1 02 --pr 1 --author dev-account --approver rev-account --commit ddd4444; save reviewer-1
no coordinator card coordinator 02 --status Closed
V02=$(cd "$TMP/reviewer-1" && python3 -c 'import json;print(json.load(open("acceptance/02.json"))["criteria"][0]["commit"])')
as reviewer-1 approval reviewer-1 02 --pr 1 --author dev-account --approver rev-account --commit "$V02"; save reviewer-1
close 02
as coordinator board; [ -s "$TMP/coordinator/DASHBOARD.html" ] && grep -q "3 of 3 tasks are done" "$TMP/coordinator/DASHBOARD.html" || die "the dashboard is missing or stale"

stage "a chat dies: a new chat takes over the role from the records alone"
clean "$TMP/builder-1"; git clone -q -b team-state "$TMP/remote.git" "$TMP/builder-1" 2>/dev/null; git -C "$TMP/builder-1" config user.email t@t; git -C "$TMP/builder-1" config user.name new
as builder-1 takeover builder-1; case "$LAST" in *"You take over the role builder-1"*"LESSON: decode input"*) ;; *) die "takeover pack is incomplete: $LAST";; esac

stage "the goal is met, nothing is owed, and the workspace can be read"
owed no; has "GOAL: 3 of 3 tasks done"; has "GOAL MET"
as reviewer-2 history 01; case "$LAST" in *"NOT PASS"*"PASS"*) ;; *) die "history of 01 lacks the two verdicts: $LAST";; esac
case "$LAST" in *"encoded input"*) ;; *) die "history of 01 lacks the failed approach";; esac
as builder-1 search "fake port" --task 03 --kind note; case "$LAST" in *"1 records found"*) ;; *) die "search did not find the note: $LAST";; esac
as product-manager plan; case "$LAST" in *"The plan is aligned"*) ;; *) die "plan not aligned at the end: $LAST";; esac
as coordinator metrics; case "$LAST" in *"TOTAL: 3 of 3 tasks done; verdicts 4 PASS, 1 NOT PASS"*) ;; *) die "metrics are wrong: $LAST";; esac
as builder-2 brief builder-2; case "$LAST" in *"Vision: One command line tool"*) ;; *) die "the brief lacks the vision: $LAST";; esac
PASSED="3 tasks, 2 lanes, 7 agents, from an empty register to GOAL MET"
fi

if want local; then
W="$TMP/local"; LOG="$TMP/local.log"; : > "$LOG"; team_at "$W" . coordinator product-manager builder-1 reviewer-1 release-docs
stage "without a code host: one task is planned and assigned"
as coordinator setting coordinator --key host --value local
as coordinator status coordinator --doing planning --next assign
as coordinator card coordinator 01 --title "Local" --goal "the command works" --reviewer reviewer-1 --holds src/core --uses none --branch task-01
for R in builder-1 reviewer-1 release-docs; do as coordinator role coordinator --name $R --model sonnet; done; save coordinator
as product-manager criterion product-manager 01 --id A1 --text "the command prints the expected output of the day" --check "run the command" --expect "the output says so"
save product-manager; as coordinator list-check coordinator 01 --result pass --evidence "the checker agent read every point"; save coordinator; as product-manager list-final product-manager 01 --traits 'none: the tool is tested'; save product-manager
as reviewer-1 list-read reviewer-1 01; save reviewer-1
as builder-1 status builder-1 --doing ready --next "wait for a task"; save builder-1
as coordinator card coordinator 01 --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan"
as coordinator send coordinator --to builder-1 --type assign --task 01 --subject "Task 01 is yours"; save coordinator
stage "without a code host: the plan and the report travel with the hand-over"
inbox_ack builder-1; as builder-1 status builder-1 --task 01 --step "2 Confirm pickup" --doing plan --next "post the plan"
no builder-1 finish builder-1 --task 01 --result done --subject "the plan is posted" --well planned
as builder-1 finish builder-1 --task 01 --result done --subject "the plan is posted" --well planned --body "PLAN-TEXT: one file and one test"; save builder-1
owed yes; inbox_ack coordinator; save coordinator; owed no
printf 'REPORT-TEXT: built it.\nOutput of the run: ok\n' > "$W/report.txt"
as builder-1 status builder-1 --task 01 --step "3 Report" --doing building --next report
as builder-1 finish builder-1 --task 01 --result done --subject "the report is posted" --well built --body-file "$W/report.txt" --ref commit=aaa1111 --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1"; save builder-1
owed yes; has "OWED route"; inbox_ack coordinator
as coordinator route coordinator --all; as coordinator clear builder-1; save coordinator
stage "without a code host: a NOT PASS, the fix and the PASS carry their text"
as reviewer-1 status reviewer-1 --task 01 --step "5 Independently verify" --doing verifying --next verdict
as reviewer-1 verify reviewer-1 01 --id A1 --passes no --evidence "ran it, the output is wrong" --commit aaa1111
as reviewer-1 finish reviewer-1 --task 01 --result "NOT PASS" --subject "one defect found" --well ran --ref commit=aaa1111 --defect "acceptance: defect 1 of the list" --body "VERDICT-ONE: defect 1, the output is wrong"; save reviewer-1
owed yes; inbox_ack coordinator; save coordinator; inbox_ack builder-1
as builder-1 status builder-1 --task 01 --step "3 Report" --doing fixing --next report
as builder-1 finish builder-1 --task 01 --result done --subject "the defect is fixed" --well fixed --ref commit=bbb2222 --fixed "1=bbb2222" --body "FIX-TEXT: the output is corrected"; save builder-1
owed yes; inbox_ack coordinator; save coordinator; inbox_ack reviewer-1
as reviewer-1 status reviewer-1 --task 01 --step "5 Independently verify" --doing verifying --next verdict
as reviewer-1 verify reviewer-1 01 --id A1 --passes yes --evidence "ran it again, the output is right" --commit bbb2222
as reviewer-1 finish reviewer-1 --task 01 --result PASS --subject "every point passes" --well ran --ref commit=bbb2222 --body "VERDICT-TWO: PASS on bbb2222"; save reviewer-1
stage "without a code host: accepted, merged without a request, closed and done"
owed yes; has "OWED route"; inbox_ack coordinator; no reviewer-1 approval reviewer-1 01 --pr 1 --author one --approver two --commit bbb2222
save coordinator
owed yes; has "this project has no merger, so you merge its branch at commit bbb2222"; has "team.py landed coordinator 01 --branch dev --commit"
as coordinator landed coordinator 01 --branch dev --commit a000001 --head bbb2222
as coordinator route coordinator 01; save coordinator; owed no
inbox_ack release-docs; inbox_ack product-manager
for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do as release-docs doc release-docs 01 --file "$F" --state no-change --reason "nothing changed"; done; save release-docs
for F in docs/PRD.md docs/ARCHITECTURE.md; do as product-manager doc product-manager 01 --file "$F" --state no-change --reason "nothing changed"; done
as product-manager send product-manager --to coordinator --type info --task 01 --subject "documents of task 01 recorded" --ref doc=docs/PRD.md --body "CLOSE-TEXT: went well: one round; went wrong: the first output; one change: a known input in the list"; save product-manager
( cd "$W/reviewer-1" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py due reviewer-1 2>&1 ) | grep -q "DUE documents of task 01: every one is recorded" || die "the reviewer is not told that the documents wait for its check"
as reviewer-1 docs-check reviewer-1 01 --evidence "every sentence that says it works is backed by the verdict"; save reviewer-1
inbox_ack coordinator; owed yes; has "OWED route: 1 card takes the standard move"; as coordinator route coordinator --all; save coordinator
owed no; has "GOAL MET"
stage "without a code host: every report and verdict is in the history, and no printed line names a pull request"
as reviewer-1 history 01
for TEXT in "PLAN-TEXT: one file and one test" "REPORT-TEXT: built it." "    Output of the run: ok" "VERDICT-ONE: defect 1" "FIX-TEXT: the output is corrected" "VERDICT-TWO: PASS on bbb2222" "CLOSE-TEXT: went well: one round" "MERGED: into dev at a000001 by coordinator"; do
  case "$LAST" in *"$TEXT"*) ;; *) die "the history of the task lacks '$TEXT': $LAST";; esac; done
BAD="$(grep -n -E -e 'pull request|--pr( |=|$)|--ref pr=' "$LOG" | head -3)"; [ -z "$BAD" ] || die "a printed line names a pull request: $BAD"
PASSED="${PASSED:+$PASSED; }one task without a code host, every report and verdict in its history"; W="$TMP"; LOG=/dev/null
fi

if want auto; then
A="$TMP/auto"; LOG="$TMP/auto.log"; team_at "$A" state coordinator product-manager builder-1 reviewer-1 release-docs
for R in coordinator product-manager builder-1 reviewer-1 release-docs; do mkdir -p "$A/$R/code"; echo "$R" > "$A/$R/state/.role"; done
at() { local r="$1"; shift; ( cd "$A/$r/state" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py "$@" 2>&1 ) || die "$r: team.py $*"; }
stage "no person: the coordinator's plan of two tasks is ready, and nobody is assigned"
at coordinator setting coordinator --key host --value local >/dev/null; at coordinator status coordinator --doing planning --next assign >/dev/null
for T in 01 02; do at coordinator card coordinator $T --title "Task $T" --goal "command $T works" --reviewer reviewer-1 --holds "src/t$T" --uses none >/dev/null
  at coordinator criterion coordinator $T --id A1 --text "command $T prints the expected output of the day" --check "run the command" --expect "the output says so" >/dev/null
  done
for R in builder-1 reviewer-1 release-docs; do at coordinator role coordinator --name $R --model sonnet >/dev/null; done
( cd "$A/coordinator/state" && ./sync.sh coordinator plan ) >/dev/null 2>&1 || die "the plan could not be saved"
( cd "$A/reviewer-1/state" && git pull -q --rebase origin team-state && for T in 01 02; do python3 team.py list-check reviewer-1 $T --result pass --evidence "the checker agent read every point" && python3 team.py list-read reviewer-1 $T || exit 1; done && ./sync.sh reviewer-1 "the lists are checked and read" ) >/dev/null 2>&1 || die "the reviewer could not record that it read the lists"
( cd "$A/coordinator/state" && git pull -q --rebase origin team-state && python3 team.py list-final coordinator 01 --traits 'none: the tool is tested' && python3 team.py list-final coordinator 02 --traits 'none: the tool is tested' && ./sync.sh coordinator "the lists are final" ) >/dev/null 2>&1 || die "the lists could not be called final"
( cd "$A/builder-1/state" && git pull -q --rebase origin team-state && python3 team.py status builder-1 --doing ready --next "wait for a task" && ./sync.sh builder-1 ready ) >/dev/null 2>&1 || die "the builder could not record its status"
# The stand-in for the agent command. It is started in <role>/code with the due lines, and does the next step of its role.
mkdir -p "$A/bin"; cat > "$A/bin/claude" <<'FAKE'
#!/usr/bin/env bash
cd ../state || exit 1; R="$(cat .role)"; exec 3>&1 >> "$FAKE_LOG" 2>&1; echo "== turn of $R: $2" | head -1
T() { python3 team.py "$@"; }
for ID in $(python3 team.py inbox "$R" | grep -o '"id": "[^"]*' | cut -c8-); do T ack "$R" "$ID"; done
cards() { python3 -c 'import glob, json
for p in sorted(glob.glob("tasks/*.json")):
    c = json.load(open(p)); print(c["task"], c["status"].replace(" ", "-"), c["step"][0], c["held_by"])'; }
[ "$R" != coordinator ] || T route coordinator --all
CY="$(python3 team.py cycle --strict 2>&1)"; BUSY="$(cards | grep -c -e " In-progress " -e " In-review ")"
for LINE in $(cards | tr ' ' ':'); do
  N="${LINE%%:*}"; REST="${LINE#*:}"; STATUS="${REST%%:*}"; REST="${REST#*:}"; STEP="${REST%%:*}"; HOLDER="${REST#*:}"
  case "$R:$HOLDER:$STATUS:$STEP" in
    coordinator:coordinator:Specified:*) [ "$BUSY" -gt 0 ] || { BUSY=1; T card coordinator $N --status "In progress" --step "2 Confirm pickup" --held-by builder-1 --next "post the plan"
       T send coordinator --to builder-1 --type assign --task $N --subject "Task $N is yours"; } ;;
    coordinator:coordinator:In-review:6) case "$CY" in *"task $N is with you at '6 Close': this project has no merger, so you merge"*) T landed coordinator $N --branch dev --commit "a0000$N" --head c0ffee1; T route coordinator $N ;; esac ;;
    reviewer-1:*:Closed:*) case "$(python3 team.py due reviewer-1 2>&1)" in *"documents of task $N: every one is recorded"*) T docs-check reviewer-1 $N --evidence "every sentence that says it works is backed by the verdict" ;; esac ;;
    builder-1:builder-1:In-progress:2) T status builder-1 --task $N --step "2 Confirm pickup" --doing plan --next build
       T note builder-1 --task $N --text "LOOP plan of task $N: one file and one test"; T start builder-1 $N ;;
    builder-1:builder-1:In-progress:3) T status builder-1 --task $N --step "3 Report" --doing building --next report
       T finish builder-1 --task $N --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body "REPORT of task $N" --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" ;;
    reviewer-1:reviewer-1:In-review:5) T status reviewer-1 --task $N --step "5 Independently verify" --doing verifying --next verdict
       T verify reviewer-1 $N --id A1 --passes yes --evidence "ran it, saw the output" --commit c0ffee1
       T finish reviewer-1 --task $N --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body "VERDICT of task $N: PASS" ;;
    product-manager:*:Closed:*) for F in docs/PRD.md docs/ARCHITECTURE.md; do T doc product-manager $N --file $F --state no-change --reason "nothing changed"; done ;;
    release-docs:*:Closed:*) for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do T doc release-docs $N --file $F --state no-change --reason "nothing changed"; done ;;
  esac
done
[ "$R" != coordinator ] || T status coordinator --doing routing --next "the next cycle"
./sync.sh "$R" "a turn without a person"; echo '{"type": "result", "total_cost_usd": 0.01}' >&3
FAKE
chmod +x "$A/bin/claude"; runner() { ( cd "$A/coordinator/state" && PATH="$A/bin:$PATH" FAKE_LOG="$LOG" RUN_PAUSE=0 ./run.sh "$A" "$@" 2>&1 ); }
stage "no person: the runner stops at the most turns, and at the most money"
OUT="$(runner 1 5)"; case "$OUT" in *"turn 1: coordinator"*"Stopped: 1 turns are the most allowed. 1 turns were started, 0.01 USD spent. Start it again, in a terminal: "*"run.sh "*" 1 5"*) ;; *) die "the limit of turns did not stop the runner: $OUT";; esac
OUT="$(runner 50 0.015)"; case "$OUT" in *"Stopped: the most allowed is 0.015 USD. 2 turns were started, 0.02 USD spent."*) ;; *) die "the limit of money did not stop the runner: $OUT";; esac
stage "no person: the runner takes both tasks from assign to Done, then stops because nothing moves"
OUT="$(runner 120 5)"; case "$OUT" in *"Stopped: nothing moved in two rounds: "*) ;; *) die "the runner did not end by itself: $OUT";; esac
CYCLE="$(at coordinator cycle)"; has "GOAL: 2 of 2 tasks done"; has "GOAL MET"
DOC="$(cd "$A/builder-1/state" && python3 team.py doctor 2>&1)"; case "$DOC" in *"a wake-up is configured: run.sh last started a turn in this folder on 20"*) ;; *) die "doctor does not read the mark of the runner: $DOC";; esac
[ -z "$(git -C "$A/builder-1/state" status --porcelain .runner)" ] || die "the mark of the runner would be saved with the state"
for T in 01 02; do LAST="$(at coordinator history $T)"; case "$LAST" in *"MERGED: into dev"*"DOCUMENTS: "*"REPORT of task $T"*"VERDICT of task $T: PASS"*) ;; *) die "the history of task $T is not complete: $LAST";; esac; done
! grep -q REFUSED "$LOG" || die "a turn without a person was refused: $(grep REFUSED "$LOG" | head -3)"
# C18, R12: every save says whom it wakes. The coordinator is woken once for each turn it has to take, whatever asks for it (a message,
# or a merge that is its own), never twice for one; and a save that leaves nobody with something to do says WAKE none.
SAVES="$(grep -c "^State saved\.$" "$LOG")"; WOKE="$(grep -c "^WAKE coordinator$" "$LOG")"; QUIET="$(grep -c "^WAKE none$" "$LOG")"
TURNS="$(grep -c "^== turn of coordinator" "$LOG")"
[ "$WOKE" -ge 1 ] && [ "$WOKE" -le "$((TURNS + 1))" ] || die "the saves woke the coordinator $WOKE times for $TURNS turns of it"
[ "$QUIET" -ge 1 ] && [ "$(grep -c "^WAKE " "$LOG")" -ge "$SAVES" ] || die "a save said nothing about whom it wakes: $SAVES saves, $QUIET of them WAKE none"
stage "no person: a paused team is not run"
( cd "$A/coordinator/state" && python3 team.py pause coordinator --owner-said "stop for today" && ./sync.sh coordinator pause ) >/dev/null 2>&1
OUT="$(runner 5 5)"; case "$OUT" in "Stopped: the owner paused the team, and no end is recorded. When the owner says go on: "*"Start it again, in a terminal: "*) ;; *) die "the runner did not stop for the pause: $OUT";; esac
PASSED="${PASSED:+$PASSED; }two tasks from assign to Done with no person"
fi
if want sched; then
# The stand-in for the agent command in the runs of the scheduler. Each role does only the work of its own role.
# The coordinator's part is the routine of schedule = coordinator; with schedule = auto it has no part, and with
# the file "stalled" beside the team it does not even read its messages.
mkdir -p "$TMP/chainbin"; cat > "$TMP/chainbin/claude" <<'FAKE'
#!/usr/bin/env bash
cd ../state || exit 1; R="$(cat .role)"; exec 3>&1 >> "$FAKE_LOG" 2>&1; echo "== turn of $R"
[ "$R" != coordinator ] || [ ! -e ../../stalled ] || { echo '{"type": "result", "total_cost_usd": 0.01}' >&3; exit 0; }
T() { python3 team.py "$@"; }
for ID in $(python3 team.py inbox "$R" | grep -o '"id": "[^"]*' | cut -c8-); do T ack "$R" "$ID"; done
MODE="$(python3 -c 'import json; print(json.load(open("config.json")).get("schedule", "coordinator"))')"
cards() { python3 -c 'import glob, json
for p in sorted(glob.glob("tasks/*.json")):
    c = json.load(open(p)); print(c["task"], c["status"].replace(" ", "-"), c["step"][0], c["held_by"], c.get("lane", ""))'; }
[ "$MODE:$R" != coordinator:coordinator ] || T route coordinator --all   # the whole routine of schedule = coordinator is this one command
CY="$(python3 team.py cycle --strict 2>&1)"
for LINE in $(cards | tr ' ' ':'); do
  N="${LINE%%:*}"; REST="${LINE#*:}"; STATUS="${REST%%:*}"; REST="${REST#*:}"; STEP="${REST%%:*}"; REST="${REST#*:}"; HOLDER="${REST%%:*}"; LANE="${REST#*:}"
  case "$MODE:$R:$HOLDER:$STATUS:$STEP" in
    coordinator:coordinator:coordinator:Specified:*) case "$CY" in *"Ready: ["*"'$N'"*"]. Requirements"*) cards | grep -q " In-progress . builder-$LANE " || {
         T card coordinator $N --status "In progress" --step "2 Confirm pickup" --held-by "builder-$LANE" --next "post the plan"
         T send coordinator --to "builder-$LANE" --type assign --task $N --subject "Task $N is yours"; } ;; esac ;;
    *:reviewer-*:*:Closed:*) case "$(python3 team.py due "$R" 2>&1)" in *"documents of task $N: every one is recorded"*) T docs-check "$R" $N --evidence "every sentence that says it works is backed by the verdict" ;; esac ;;
    *:builder-*:"$R":In-progress:2) T status "$R" --task $N --step "2 Confirm pickup" --doing plan --next build
       T note "$R" --task $N --text "CHAIN plan of task $N: one file and one test"; T start "$R" $N ;;
    *:builder-*:"$R":In-progress:3) T status "$R" --task $N --step "3 Report" --doing building --next report
       T finish "$R" --task $N --result done --subject "the report is posted" --well built --ref commit=c0ffee1 --body "REPORT of task $N" --attacked "many callers at once" --not-attacked "a stream that breaks" --faults "planted=1 caught=1 chosen-by=reviewer-1" ;;
    *:reviewer-1:reviewer-1:In-review:5) T status reviewer-1 --task $N --step "5 Independently verify" --doing verifying --next verdict
       T verify reviewer-1 $N --id A1 --passes yes --evidence "ran it, saw the output" --commit c0ffee1
       T finish reviewer-1 --task $N --result PASS --subject "every point passes" --well ran --ref commit=c0ffee1 --body "VERDICT of task $N: PASS" ;;
    auto:reviewer-1:reviewer-1:Closed:7) T finish reviewer-1 --task $N --result done --subject "the documents are checked" --well checked --ref doc=README.md --body "DOCUMENTS of task $N are checked" ;;
    *:merger:merger:In-review:6) T landed merger $N --branch dev --commit "a0000$N" --head c0ffee1 ;;
    *:product-manager:*:Closed:*) for F in docs/PRD.md docs/ARCHITECTURE.md; do grep -qs "\"$F\"" "docs/$N.json" || T doc product-manager $N --file $F --state no-change --reason "nothing changed"; done ;;
    *:release-docs:*:Closed:*) for F in README.md docs/GUIDE.md CHANGELOG.md docs/TASKS.md; do grep -qs "\"$F\"" "docs/$N.json" || T doc release-docs $N --file $F --state no-change --reason "nothing changed"; done ;;
  esac
done
[ "$R" != coordinator ] || [ "$MODE" = auto ] || T status coordinator --doing routing --next "the next cycle"
./sync.sh "$R" "a turn without a person"; echo '{"type": "result", "total_cost_usd": 0.01}' >&3
FAKE
chmod +x "$TMP/chainbin/claude"
# chain <folder> <auto|coordinator>: three tasks in a chain over two lanes (01 in lane 1, 02 in lane 2 needs 01, 03 in lane 1 needs 02).
# The coordinator's only commands are the ones below: the plan as the owner approved it, and the setting.
chain() { C="$1"; LOG="$C.log"; : > "$LOG"; team_at "$C" state coordinator product-manager builder-1 builder-2 reviewer-1 merger release-docs
  for R in coordinator product-manager builder-1 builder-2 reviewer-1 merger release-docs; do mkdir -p "$C/$R/code"; echo "$R" > "$C/$R/state/.role"; done
  ct() { ( cd "$C/coordinator/state" && python3 team.py "$@" 2>&1 ) || die "coordinator: team.py $*"; }
  ct setting coordinator --key host --value local >/dev/null; ct status coordinator --doing planning --next "the owner approves the plan" >/dev/null
  for R in builder-1 builder-2 reviewer-1 merger release-docs product-manager; do ct role coordinator --name "${R%%:*}" --model sonnet >/dev/null; done
  ct role coordinator --name builder-1 --model sonnet --lane 1 >/dev/null; ct role coordinator --name builder-2 --model sonnet --lane 2 >/dev/null
  for T in 01:1: 02:2:01 03:1:02; do N="${T%%:*}"; REST="${T#*:}"
    ct card coordinator "$N" --title "Task $N" --goal "command $N works" --reviewer reviewer-1 --lane "${REST%%:*}" --holds "src/t$N" --uses none >/dev/null
    [ -z "${REST#*:}" ] || ct card coordinator "$N" --needs "${REST#*:}" >/dev/null
    ct criterion coordinator "$N" --id A1 --text "command $N prints the expected output of the day" --check "run the command" --expect "the output says so" >/dev/null
    done
  ( cd "$C/coordinator/state" && ./sync.sh coordinator "the plan the owner approved" ) >/dev/null 2>&1 || die "the plan could not be saved"
  ( cd "$C/reviewer-1/state" && git pull -q --rebase origin team-state && for N in 01 02 03; do python3 team.py list-check reviewer-1 $N --result pass --evidence "the checker agent read every point" && python3 team.py list-read reviewer-1 $N || exit 1; done && ./sync.sh reviewer-1 "the lists are checked and read" ) >/dev/null 2>&1 || die "the reviewer could not record that it read the lists"
  for R in builder-1 builder-2; do ( cd "$C/$R/state" && git pull -q --rebase origin team-state && python3 team.py status $R --doing ready --next "wait for a task" && ./sync.sh $R ready ) >/dev/null 2>&1 || die "$R could not record its status"; done
  ( cd "$C/coordinator/state" && git pull -q --rebase origin team-state ) >/dev/null 2>&1   # each builder's chat has started: a role that never started is no free builder
  for N in 01 02 03; do ct list-final coordinator "$N" --traits 'none: the tool is tested' >/dev/null; done   # the reviewer checked each list, which the coordinator wrote
  ct setting coordinator --key schedule --value "$2" >> "$LOG"
  ( cd "$C/coordinator/state" && ./sync.sh coordinator "the scheduler is set" ) >/dev/null 2>&1 || die "the setting could not be saved"; }
crun() { ( cd "$C/coordinator/state" && PATH="$TMP/chainbin:$PATH" FAKE_LOG="$LOG" RUN_PAUSE=0 ./run.sh "$C" "$@" 2>&1 ); }
cat_c() { ( cd "$C/coordinator/state" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py "$@" 2>&1 ); }
# done_chain <words>: the three tasks are Done, each history holds its report, its verdict and the steps in order, and nothing was refused.
done_chain() { CYCLE="$(cat_c cycle)"; has "GOAL: 3 of 3 tasks done"
  for T in 01 02 03; do LAST="$(cat_c history $T)"; case "$LAST" in *"STEPS: Created > 1 Assign > 2 Confirm pickup > 3 Report > 4 Settle > 5 Independently verify > 6 Close > 7 Refresh dashboard > 8 Select next work. Now: 8 Select next work"*"REPORT of task $T"*"VERDICT of task $T: PASS"*) ;; *) die "$1: the history of task $T is not complete: $LAST";; esac; done
  ! grep -q "REFUSED\|Traceback" "$LOG" || die "$1: a turn was refused: $(grep "REFUSED\|Traceback" "$LOG" | head -3)"; }
# by_tool: every change of stage in the journals was made by the scheduler or by the role that did the work; none by the coordinator.
by_tool() { ( cd "$C/coordinator/state" && python3 -c "
import glob, json
from team_life import TABLE
moves = [e for p in glob.glob('journal/*.jsonl') for e in map(json.loads, open(p)) if e.get('event') == 'card' and e.get('was')]
own = [e for e in moves if e['role'] == 'coordinator' and e.get('by') != 'scheduler']
made = [e for e in moves if e.get('by') == 'scheduler']
assert not own, own
assert made and all((e['was'], e['stage']) in TABLE for e in made), made
assert all((e['was'], e['stage']) in TABLE for e in moves), moves
print(len(moves), len(made))" 2>&1 ); }
stage "scheduler: three tasks in a chain over two lanes reach Done, and the coordinator makes no move"
chain "$TMP/chain-auto" auto
grep -q "SCHEDULED task 01 for builder-1" "$LOG" || die "turning the scheduler on did not start task 01: $(cat "$LOG")"
OUT="$(crun 200 9)"; case "$OUT" in *"Stopped: nothing moved in two rounds: "*) ;; *) die "the runner did not end by itself: $OUT";; esac
done_chain "schedule = auto"
OUT="$(by_tool)" || die "a move was made by the coordinator, or the scheduler made a move the table does not hold: $OUT"
[ -f "$C/coordinator/state/unblocked/01.json" ] && grep -q '"02"' "$C/coordinator/state/unblocked/01.json" || die "the record of what task 01 unblocks is missing"
! grep -A30 "== turn of coordinator" "$LOG" | grep -q "^Card of task" || die "a turn of the coordinator wrote a card"
stage "scheduler: a coordinator that never takes a turn stops no lane"
chain "$TMP/chain-stalled" auto; : > "$C/stalled"
OUT="$(crun 200 9)"; case "$OUT" in *"Stopped: nothing moved in two rounds: "*) ;; *) die "the runner did not end by itself: $OUT";; esac
done_chain "a stalled coordinator"; OUT="$(by_tool)" || die "with a stalled coordinator: $OUT"
# A3: from the first report to the last Done the coordinator writes no record: no message, and no move of a card.
A3="$( cd "$C/coordinator/state" && python3 -c "
import glob, json
msgs = [json.load(open(p)) for p in glob.glob('messages/*.json')]
first = min(m['id'] for m in msgs if m['type'] == 'handover' and m['from'].startswith('builder'))
later = [m['id'] for m in msgs if m['from'] == 'coordinator' and m['id'] > first]
moved = [e for e in map(json.loads, open('journal/coordinator.jsonl')) if e.get('event') == 'card' and e.get('was') and e.get('stage') not in ('1 Assign', '2 Confirm pickup')]
done = [c for c in map(json.load, map(open, glob.glob('tasks/*.json'))) if c['status'] == 'Done']
assert len(done) == 3, done
print(len(later) + len(moved), later, moved)" 2>&1 )" || die "the records of the stalled chain could not be counted: $A3"
case "$A3" in "0 "*) ;; *) die "from the first report to Done the coordinator wrote records, and it should write none: $A3";; esac
INBOX="$(cat_c inbox coordinator)"; case "$INBOX" in *'"id"'*) ;; *) die "the stalled coordinator should still hold its unread copies: $INBOX";; esac
CYCLE="$(cat_c cycle)"; case "$CYCLE" in *"OWED "*) die "with the scheduler on, a routine hop is shown to the coordinator as a duty: $CYCLE";; esac
stage "scheduler: the same chain with schedule = coordinator: the coordinator makes every routine move, as before"
chain "$TMP/chain-coord" coordinator
! grep -q "SCHEDULED" "$LOG" || die "with schedule = coordinator the tool started a task"
OUT="$(crun 300 9)"; case "$OUT" in *"Stopped: nothing moved in two rounds: "*) ;; *) die "the runner did not end by itself: $OUT";; esac
done_chain "schedule = coordinator"
( cd "$C/coordinator/state" && python3 -c "
import glob, json
moves = [e for p in glob.glob('journal/*.jsonl') for e in map(json.loads, open(p)) if e.get('event') == 'card' and e.get('was')]
assert not [e for e in moves if e.get('stage') == '2 Confirm pickup' and e.get('by') == 'scheduler'], 'the scheduler assigned'
assert len([e for e in moves if e['role'] == 'coordinator' and e.get('stage') == '2 Confirm pickup']) == 3, 'the coordinator assigns each task'" ) || die "schedule = coordinator did not behave as before"
[ ! -e "$C/coordinator/state/DASHBOARD.html" ] || grep -q "What starts next in each lane" "$C/coordinator/state/DASHBOARD.html" || die "the dashboard lacks the lanes"
PASSED="${PASSED:+$PASSED; }a chain of three tasks over two lanes with the scheduler, with a stalled coordinator (0 records of the coordinator from the first report to the last Done), and with schedule = coordinator"
fi
[ -n "$PASSED" ] || { echo "Usage: ./e2e.sh [main|local|auto|sched]"; exit 2; }
echo "E2E PASSED: $PASSED."
