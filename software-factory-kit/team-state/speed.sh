#!/usr/bin/env bash
# Speed check of the state tool with a large plan: 1,700 task cards in every status, five roles, messages, journals.
# Each command a role runs at every turn must answer well under one second, and the brief must stay short.
# Usage: ./speed.sh [cards]      (default 1700; SPEED_LIMIT=<seconds> changes the limit of 1.0 for a slow computer)
# It works in a temporary folder and touches nothing else. It ends with "N commands, M over the limit".
set -u
unset TEAM_ROLE TEAM_STATE_DIR CLAUDE_PROJECT_DIR KIT_GATE_HELD PYTHONDONTWRITEBYTECODE   # python keeps the compiled modules, as it does in a project
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
SRC="$(cd "$(dirname "$0")" && pwd)"
TMP="$(made)" && [ -d "$TMP" ] || { echo "No temporary folder could be made. Nothing was run." >&2; exit 2; }
PATH="$(python3 "$SRC/test_outside.py" "$TMP" $$):$PATH" && export PATH || exit 2   # no test reaches a real service
cd "$TMP" || exit 2   # a command whose own folder is missing runs here, never in the folder this was started from
export KIT_GATE_DIR="$TMP.bin/gate" KIT_GATE_FREE_MB=999999   # the queue of this run: it waits for no other program of this computer
trap 'clean "$TMP"' EXIT
CARDS="${1:-1700}"; LIMIT="${SPEED_LIMIT:-1.0}"; N=0; SLOW=0
cp "$SRC"/team*.py "$SRC"/limits.sh "$SRC"/import_plan.py "$SRC"/import_read.py "$TMP/"; cd "$TMP" || exit 2
PYTHONDONTWRITEBYTECODE=1 python3 - "$CARDS" <<'PY'
import json, sys
from team_core import STEPS, append, dump
n, roles = int(sys.argv[1]), ["coordinator", "product-manager", "builder-1", "builder-2", "reviewer-1", "reviewer-2", "release-docs"]
stamp = "2026-01-01 00:00 UTC"
docs = ["README.md", "docs/GUIDE.md", "CHANGELOG.md", "docs/TASKS.md", "docs/PRD.md", "docs/ARCHITECTURE.md"]
dump("config.json", {"host": "local", "tracker": "none", "roles": {r: {"model": "sonnet", "verified": "yes"} for r in roles},
                     "merge": {"dev": "dev", "main": "main"}})
for i in range(1, 301):
    append("requirements.jsonl", {"id": f"R{i}", "text": f"The product does thing number {i} for its user", "time": stamp})
for i in range(1, n + 1):
    task = f"T{i:04d}"
    status, step, holder = ("Done", STEPS[7], "coordinator") if i <= n * 0.7 else ("Closed", STEPS[5], "coordinator") if i <= n * 0.72 else \
        ("In progress", STEPS[2], "builder-1") if i <= n * 0.73 else ("In review", STEPS[4], "reviewer-1") if i <= n * 0.735 else ("Specified", STEPS[0], "coordinator")
    dump(f"tasks/{task}.json", {"task": task, "title": f"Title of task {i}", "status": status, "step": step, "held_by": holder,
                                "next": "the next action of this task", "blocked": "none", "goal": f"The user can do thing {i} and sees its result",
                                "needs": [f"T{i - 1:04d}"] if i % 7 == 0 else [], "holds": [f"src/part{i % 40}/file{i}.py"], "requirements": [f"R{i % 300 + 1}"],
                                "uses": [], "lane": "1", "updated": stamp, **({} if status == "Specified" and i % 5 == 0 else {"reviewer": "reviewer-1"})})
    dump(f"acceptance/{task}.json", {"task": task, "criteria": [{"id": "A1", "text": f"The command of thing {i} prints the expected result for a known input",
                                                                 "check": "run it", "passes": status in ("Done", "Closed"), "evidence": "ran", "checked_by": "reviewer-1", "commit": "abc1234"}]})
    if status == "Done":
        dump(f"docs/{task}.json", {"task": task, "files": {d: {"state": "no-change", "by": "release-docs", "commit": "", "reason": "none", "time": stamp} for d in docs}})
    if i % 2 == 0:
        mid = f"20260101T0000{i % 60:02d}Z-builder-1-{i:04x}"
        dump(f"messages/{mid}.json", {"id": mid, "time": stamp, "from": "builder-1", "to": "coordinator", "type": "handover", "task": task, "step": STEPS[2], "result": "done",
                                      "subject": f"the report of task {i} is posted", "body": "", "refs": {"commit": "abc1234"}, "reply_to": "", "need": "", "tried": "", "needs_reply": False, "seq": 1})
        if i > 10:   # the first five reports stay open on purpose: 3,000 messages, 2,995 acknowledgements
            dump(f"acks/{mid}--coordinator.json", {"message": mid, "role": "coordinator", "time": stamp, "by": "ack"})
    for r in ("coordinator", "builder-1", "reviewer-1"):
        append(f"journal/{r}.jsonl", {"time": stamp, "role": r, "event": "status" if r != "coordinator" else "card", "task": task, "step": step, "held_by": holder, "status": status})
for i in range(n // 2, 3000):   # 3,000 messages in all over 7 roles, each acknowledged by the role it went to
    to = roles[i % 7] if roles[i % 7] != "reviewer-1" else "coordinator"
    mid = f"20260102T00{i // 60 % 60:02d}{i % 60:02d}Z-{'reviewer-1' if to == 'coordinator' else 'coordinator'}-{i:04x}"
    dump(f"messages/{mid}.json", {"id": mid, "time": stamp, "from": "reviewer-1" if to == "coordinator" else "coordinator", "to": to, "type": "info", "task": f"T{i % n + 1:04d}", "step": STEPS[4], "result": "",
                                  "subject": f"note number {i}", "body": "", "refs": {}, "reply_to": "", "need": "", "tried": "", "needs_reply": False, "seq": 1})
    dump(f"acks/{mid}--{to}.json", {"message": mid, "role": to, "time": stamp, "by": "ack"})
for r in roles:
    dump(f"status/{r}.json", {"role": r, "task": "none", "step": "none", "doing": "working", "next": "the next step", "blocked": "none", "needs_coordinator": "no", "updated": stamp})
PY
ONE="T$(printf '%04d' $((CARDS / 2)))"
# The time is what the command itself used of a processor (user and system), not the clock: other work on a shared computer does not count.
timed() { local name="$1" most="$2"; shift 2; N=$((N + 1)); local out
  out="$(python3 -c 'import os, subprocess, sys
r = subprocess.run([sys.executable, "team.py"] + sys.argv[3:], capture_output=True, text=True); used = os.times(); took = used.children_user + used.children_system
lines = len(r.stdout.splitlines()); most = int(sys.argv[2])
bad = took > float(sys.argv[1]) or r.returncode not in (0, 3) or (most > 0 and lines > most) or (not lines and most >= 0)
print("%s %.2fs, %d lines%s" % ("SLOW " if bad else "ok   ", took, lines, "" if r.returncode in (0, 3) else ": the command failed: " + (r.stderr or r.stdout)[-200:]))' "$LIMIT" "$most" "$@")"
  echo "$out  $name"; case "$out" in ok*) ;; *) SLOW=$((SLOW + 1)) ;; esac; }
timed "brief coordinator (at most 40 lines)" 40 brief coordinator
timed "brief builder-1 (at most 40 lines)" 40 brief builder-1
timed "cycle (at most 120 lines)" 120 cycle
timed "plan --next (the order of work of the whole plan)" 400 plan --next
timed "due coordinator" 0 due coordinator
timed "due builder-1" 0 due builder-1
timed "due product-manager" 0 due product-manager
timed "next (at most 40 lines)" 40 next
timed "plan (at most 60 lines)" 60 plan
timed "show coordinator" 0 show coordinator
timed "show builder-1" 0 show builder-1
timed "history $ONE" 0 history "$ONE"
timed "search thing" 0 search thing
timed "inbox coordinator" 0 inbox coordinator
timed "inbox builder-2" 0 inbox builder-2
KEEP_LIMIT="$LIMIT"; LIMIT="${BOARD_LIMIT:-4.0}"; timed "board: the dashboard of $CARDS cards, $(ls messages | wc -l | tr -d ' ') messages and $(ls acks | wc -l | tr -d ' ') acknowledgements (limit ${BOARD_LIMIT:-4.0} s; it prints nothing)" -1 board; LIMIT="$KEEP_LIMIT"
# One build of the board reads each file a fixed number of times. A build that asks about each message by reading every
# message again would read millions of files: this counts the reads, adds 600 records and counts again.
reads() { PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import builtins, io, subprocess, sys
def count():
    code = """
import builtins, io, sys
n = [0]; real = io.open
def counted(*a, **k):
    n[0] += "w" not in str((a[1:2] or (k.get("mode", "r"),))[0])   # a page is written only when its text changed, and that is no read
    return real(*a, **k)
io.open = builtins.open = counted
import team_board
team_board.build_board()
sys.stderr.write("READS %d\\n" % n[0])
"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    return int(r.stderr.split("READS ")[-1].split()[0]) if "READS " in r.stderr else -1
import glob
files = lambda: len(glob.glob("*/*.json")) + len(glob.glob("*/*.jsonl")) + len(glob.glob("*.json*"))
f1, r1 = files(), count()
from team_core import dump
for i in range(300):
    mid = "20260103T0000%02dZ-coordinator-%04x" % (i % 60, 60000 + i)
    dump("messages/%s.json" % mid, {"id": mid, "time": "2026-01-03 00:00 UTC", "from": "coordinator", "to": "builder-2", "type": "info", "task": "none", "step": "", "result": "",
                                    "subject": "note %d of the count" % i, "body": "", "refs": {}, "reply_to": "", "need": "", "tried": "", "needs_reply": False, "seq": 1})
    dump("acks/%s--builder-2.json" % mid, {"message": mid, "role": "builder-2", "time": "2026-01-03 00:00 UTC", "by": "ack"})
f2, r2 = files(), count()
bad = r1 < 0 or r2 < 0 or r1 > f1 or (r2 - r1) > f2 - f1
print("%s %d reads for %d files; %d more reads for %d more files" % ("SLOW " if bad else "ok   ", r1, f1, r2 - r1, f2 - f1))
PY
}
N=$((N + 1)); OUT="$(reads)"; echo "$OUT  one board build reads no file twice, also with files added"; case "$OUT" in ok*) ;; *) SLOW=$((SLOW + 1)) ;; esac
# The save: one changed card is checked, saved and shared, with the dashboard rebuilt. It asks the server at most three
# times (one fetch, one push, and one push of the page when it changed), because on a real server every question costs a second or more.
cp "$SRC/sync.sh" "$SRC/gate.sh" "$SRC/limits.sh" "$SRC/.gitattributes" "$SRC/.gitignore" "$TMP/" 2>/dev/null
( git init -q -b team-state . && git config user.email t@t && git config user.name t && git add -A && git commit -qm start
  git init -q --bare "$TMP.origin" && git remote add origin "$TMP.origin" && git push -q origin team-state ) >/dev/null 2>&1
trap 'cd /; clean "$TMP" "$TMP.origin" "$TMP.bin"' EXIT   # leave the folder before it goes
mkdir -p "$TMP.bin"; REAL="$(command -v git)"; : > "$TMP.bin/asked"
printf '#!/usr/bin/env bash\ncase " $* " in *" ls-remote "*|*" pull "*|*" push "*|*" fetch "*) echo "$*" >> "%s" ;; esac\nexec "%s" "$@"\n' "$TMP.bin/asked" "$REAL" > "$TMP.bin/git"; chmod +x "$TMP.bin/git"
python3 team.py card coordinator "$ONE" --next "changed for the save" >/dev/null 2>&1
N=$((N + 1)); SAVE="${SAVE_LIMIT:-3.0}"
OUT="$(PATH="$TMP.bin:$PATH" python3 -c 'import os, subprocess, sys
r = subprocess.run(["./sync.sh", "coordinator", "one card"], capture_output=True, text=True); used = os.times(); took = used.children_user + used.children_system
asked = len(open(sys.argv[2]).read().splitlines()); saved = "State saved." in r.stdout.splitlines()   # the lines after it say whom the save wakes
bad = took > float(sys.argv[1]) or not saved or asked > 4
print("%s %.2fs, %d questions to the server%s" % ("SLOW " if bad else "ok   ", took, asked, "" if saved else ": not saved: " + (r.stdout + r.stderr)[-200:]))' "$SAVE" "$TMP.bin/asked")"
WOKE="$(grep -l '"for": "awake"' messages/*.json | wc -l | tr -d ' ')"   # two chats of this plan gave no sign since January: the save wakes each of them once
echo "$OUT  save of one changed card, which wakes $WOKE silent chats, with $(ls messages | wc -l | tr -d ' ') messages (limit $SAVE s, at most 4 questions to the server)"; case "$OUT" in ok*) ;; *) SLOW=$((SLOW + 1)) ;; esac
# The same plan as version 3.0 left it: no card says who built it, 150 of them may start, and files, rules, merges and checks are many.
python3 - "$CARDS" <<'PY'
import json, sys, time
from team_core import append, dump, records
n = int(sys.argv[1])
for c in list(records("card")):
    k = int(c["task"][1:]); c.pop("builder", None)
    if c["status"] == "Specified":
        c.update(reviewer="reviewer-1", needs=[f"T{k - 1:04d}"] if k % 4 and k > n * 0.76 else [], lane=str(1 + k % 2), adds=["docs/index.md"] + ([] if k % 3 == 0 else ["src/registry.py"]),
                 holds=[f"src/part{k % 9}/file{k}.py"] + (["src/registry.py"] if k % 3 == 0 else []))
    elif c["status"] in ("Done", "Closed"):
        dump(f"landed/{c['task']}--dev.json", {"task": c["task"], "branch": "dev", "pr": None, "commit": "%040x" % k, "owner_said": "", "by": "merger", "time": "2026-01-01 00:00 UTC", "at": "20260101T000000.0Z"})
        dump(f"checked/{c['task']}--reviewer-1--abc1234.json", {"task": c["task"], "commit": "abc1234", "tree": "", "result": "pass", "command": "full", "minutes": 7, "by": "reviewer-1", "time": "2026-01-01 00:00 UTC", "at": time.time() - 60 * k, "run": c["task"], "host": "h1"})
    dump(f"tasks/{c['task']}.json", c)
for i in range(25):
    append("lessons.jsonl", {"time": f"2026-01-01 00:{i:02d} UTC", "task": "T0001", "text": f"Rule number {i} says what to do in this case", "scope": "kind:code", "cost": ""})
config = json.load(open("config.json")); config["schedule"] = "auto"; config["checks"] = {"quick": {"a": "true"}, "full": {"b": "true"}}; dump("config.json", config)
PY
OLD="cards of version 3.0:"
timed "$OLD cycle" 120 cycle
timed "$OLD due coordinator" 0 due coordinator
timed "$OLD plan --next" 400 plan --next
timed "$OLD brief coordinator" 45 brief coordinator
timed "$OLD schedule" 0 schedule coordinator
echo "$N commands with $CARDS cards, $SLOW over the limit of $LIMIT s or too long."
[ "$SLOW" -eq 0 ]
