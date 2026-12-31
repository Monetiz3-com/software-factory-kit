#!/usr/bin/env python3
"""The cases of what waits for whom: an open turn that nobody ended (team_awake), the lists of the cards
that start soon (team_runway). Usage: python3 test_waits.py [<word of a case>]
Each case has a small team of its own in a temporary folder and uses the commands of the tool, as a role does."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import test_outside

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="tmp.waits-")).resolve()
FAILED, RUN = [], [0]
ROLES = "coordinator product-manager builder-1 builder-2 reviewer-1 reviewer-2 release-docs merger".split()


def case(name, good, seen=""):
    RUN[0] += 1
    print(f"{'ok   ' if good else 'FAIL '} {name}" + ("" if good else f": {str(seen)[-500:]}"))
    if not good:
        FAILED.append(name)


class Team:
    """A state folder with a complete project; each role has read it and recorded its status."""

    def __init__(self, name):
        self.at = TMP / name
        self.at.mkdir()
        for file in [*HERE.glob("team*.py"), HERE / "limits.sh", HERE / ".gitignore"]:
            shutil.copy(file, self.at)
        (self.at / "d.md").write_text("Details of the work.\n")
        subprocess.run(["git", "init", "-q"], cwd=self.at, check=True)
        self.t("status coordinator --doing planning --next assign")
        self.do("project", "coordinator", "--name", "Demo", "--goal", "Orders can be taken", "--done-when", "an order is listed", "--details", "d.md", "--host", "local")
        self.do("project", "coordinator", "--understanding", "A shop takes orders", "--agreed", "yes")
        for role in ROLES:
            self.t(f"read {role}")
            self.t(f"status {role} --doing ready --next wait")

    def do(self, *words):
        env = {k: v for k, v in os.environ.items() if k not in ("TEAM_ROLE", "TEAM_STATE_DIR", "CLAUDE_PROJECT_DIR")}
        done = subprocess.run([sys.executable, "team.py", *words], cwd=self.at, env=env, capture_output=True, text=True)
        if "Traceback" in done.stderr:   # a tool that does not run says nothing, and nothing would look like "nobody is woken"
            raise SystemExit(f"team.py {' '.join(words)} broke:\n{done.stderr[-2000:]}")
        return done.stdout + done.stderr

    def t(self, line):
        """One command, its words divided by spaces; a word with spaces is written with ~ between its parts."""
        return self.do(*[w.replace("~", " ") for w in line.split()])

    def send(self, to, subject, task="none", kind="assign", role="coordinator", *more):
        out = self.do("send", role, "--to", to, "--type", kind, "--task", task, "--subject", subject, *more)
        found = re.search(r"Message (\S+) written", out)
        return found.group(1) if found else out

    def card(self, task, needs="none", reviewer="reviewer-1", *more):
        return self.do("card", "coordinator", task, "--title", f"Task {task}", "--goal", f"command {task} prints its own line", "--reviewer", reviewer,
                       "--needs", needs, "--holds", f"src/t{task}", "--uses", "none", "--requirements", "R1", *more)

    def agreed(self, cards):
        """The plan of these cards is agreed by the owner, and each has its list."""
        self.do("vision", "product-manager", "--text", "A shop takes orders and lists them again")
        self.do("requirement", "product-manager", "--id", "R1", "--text", "an order can be taken")
        for task, needs, lane in cards:
            self.card(task, needs, "reviewer-1", "--lane", lane)
            whole_list(self, task)
        self.do("project", "coordinator", "--plan-agreed", "yes, begin")

    def shared(self):
        """What is here so far is saved: a check looks at what comes after it."""
        subprocess.run("git add -A && git -c user.email=t@t -c user.name=t commit -qm base", shell=True, cwd=self.at, check=True)

    def woken(self, role, ended=False):
        """Whom the save of this role names."""
        return re.findall(r"^WAKE (\S+)", self.do("after-join", role, *["--ended"] * ended), re.M)

    def turn(self, role, minutes, **fields):
        """The record of a turn as an older save left it."""
        path = self.at / f"turns/{role}.json"
        path.parent.mkdir(exist_ok=True)
        was = json.loads(path.read_text()) if path.exists() else {"role": role, "ended": 1, "idle": ""}
        path.write_text(json.dumps({**was, "at": ago(minutes), **fields}))

    def in_turn(self, there):
        """The mark of this computer that the start of a turn leaves and its end takes away: for the save that is made now."""
        (self.at / ".turn-open").touch() if there else (self.at / ".turn-open").unlink(missing_ok=True)

    def due(self, role):
        return self.t(f"due {role}")


def ago(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M UTC")


def open_turns():
    """A turn whose end never reached the others. The example: the last save says `open` at 00:35, the chat stops at 00:36, three orders come in, and every save until 01:35 wakes nobody."""
    t = Team("turns")
    t.turn("release-docs", 20, open=True)
    t.send("release-docs", "Record the documents of the last batch")
    case("F2: an open turn that is 20 minutes old does not cover an order that came in since", t.woken("coordinator", True) == ["release-docs"], (t.at / "turns/release-docs.json").read_text())
    case("F2: ... and the same order wakes it once: when the chat works on, it gets one line and no second one", "release-docs" not in t.woken("coordinator", True))
    t.send("release-docs", "One more sentence for the guide")
    case("F2: ... a later order is named again", t.woken("coordinator", True) == ["release-docs"])
    t.turn("release-docs", 5, open=True)
    t.send("release-docs", "A third order, a moment after its last save")
    case("F2: an open turn with a sign of life a few minutes ago is let be", "release-docs" not in t.woken("coordinator", True))
    t.in_turn(True)
    t.do("after-join", "release-docs")   # it goes on, and its save saw all three
    saw = json.loads((t.at / "turns/release-docs.json").read_text())
    t.in_turn(False)
    t.turn("release-docs", 30)
    case("F2: a role that is still at work after a long time is not woken for what its own last save saw", saw["open"] and len(saw["saw"]) == 3 and "release-docs" not in t.woken("coordinator", True), saw)
    t.turn("release-docs", 70)
    case("F2: ... but an hour without a sign of life ends the turn, as before", t.woken("coordinator", True) == ["release-docs"])
    sys.path.insert(0, str(t.at))
    from team_awake import going
    is_open, wakes = {"r": {"open": True, "at": ago(20), "ended": 4, "saw": ["a"]}}, lambda *ids: {"x": {"r": {"turn": 4, "at": ago(1), "named": list(ids)}}}
    case("F2: two roles save at one moment: the one whose save has to be made again finds the wake of the other and names nobody twice",
         not going("r", is_open, {}, {"r": ["a", "b"]}) and going("r", is_open, wakes("a", "b"), {"r": ["a", "b"]}))
    case("F2: ... a record of an earlier version, which does not say what it saw, is let be when nothing asks", going("r", {"r": {"open": True, "at": ago(20), "ended": 4}}, {}, {}))


def write_list(t, task):
    return t.do("criterion", "product-manager", task, "--id", "A1", "--text", f"command {task} prints the expected output of the day", "--check", "run the command", "--expect", "the output says so")


def whole_list(t, task, reviewer="reviewer-1"):
    """The list of a card is written, checked, called final and read."""
    write_list(t, task)
    t.do("list-check", "coordinator", task, "--result", "pass", "--evidence", "the checker agent read every point")
    t.do("list-final", "product-manager", task, "--traits", "none: the tool is tested")
    return t.do("list-read", reviewer, task)


def lists_ahead():
    """The list of a card is owed before the card is free: 01 is in work, 02 needs it, 03 needs 02, and so on."""
    t = Team("lists")
    for task, needs in (("01", "none"), ("02", "01"), ("03", "02"), ("04", "03"), ("05", "04"), ("06", "05")):
        t.card(task, needs)
    whole_list(t, "01")
    seen = t.t("runway")
    case("B: 02 waits for 01, which nobody has begun: its list is asked for, with who owes it", re.search(r"^product-manager: list of task 02 \(1 not begun before it\): it lacks an acceptance list", seen, re.M), seen)
    case("B: ... and so is that of 03 with two before it, and not that of 04 with three", "list of task 03 (2 not begun" in seen and "task 04" not in seen, seen)
    case("B: the line of the brief counts them", "RUNWAY 1 of 3 lists ready; next: task 02 (product-manager), task 03 (product-manager)" in t.t("brief coordinator"), t.t("brief coordinator"))
    due = t.due("product-manager")
    case("B: the product manager owes them", due.count("DUE runway: list of task") == 2, due)
    t.t("ack product-manager --before 2030-01-01")
    case("B: ... and the save of another role wakes it for them", "product-manager" in t.woken("coordinator", True))
    write_list(t, "02")
    case("B: a list that is written is owed by another role, its check", re.search(r"^(?!product-manager)\S+: list of task 02 .*a check of its acceptance list", t.t("runway"), re.M), t.t("runway"))
    t.do("list-check", "coordinator", "02", "--result", "pass", "--evidence", "the checker agent read every point")
    t.do("list-final", "product-manager", "02", "--traits", "none: the tool is tested")
    due = t.due("reviewer-1")
    case("B: ... then by its reviewer, the reading", "DUE runway: list of task 02" in due and "list-read reviewer-1 02" in due, due)
    t.t("list-read reviewer-1 02")
    case("B: a list that went the whole way is owed by nobody", "task 02" not in t.t("runway").split("RUNWAY")[0], t.t("runway"))
    t.t("setting coordinator --key lists.ahead --value 3")
    seen = t.t("runway")
    case("B: with lists.ahead = 3 the next one is asked for too", "list of task 04 (3 not begun" in seen and "task 05" not in seen, seen)
    t.t("setting coordinator --key lists.ahead --value 5")
    due = t.due("product-manager")
    case("B: a role gets the first three lines, not all of them", due.count("DUE runway:") == 3 and t.t("runway").count("product-manager: list of task") == 4, due)
    t.t("card coordinator 03 --blocked the~owner~decides~it")
    case("B: what a word of a person holds is asked of nobody", "task 03" not in t.t("runway"), t.t("runway"))
    t.t("setting coordinator --key lists.ahead --value 0")
    case("B: 0 turns it off", "runway:" not in t.due("product-manager") and "RUNWAY" not in t.t("brief coordinator") and "lists.ahead = 0" in t.t("runway"))
    case("B: the setting takes a whole number only", "REFUSED" in t.t("setting coordinator --key lists.ahead --value -1") and "REFUSED" in t.t("setting coordinator --key lists.behind --value 2"))
    t.t("setting coordinator --key lists.ahead --value 2")
    path = t.at / "tasks/04.json"   # 04 and 05 have no list and need each other
    path.write_text(json.dumps({**json.loads(path.read_text()), "needs": ["05"]}))
    shutil.rmtree(t.at / ".kept", ignore_errors=True)
    seen = t.t("runway")
    case("B: tasks that need each other are no way ahead, and nothing hangs", "list of task 04" not in seen and "list of task 05" not in seen, seen)


def report(t, task, builder, commit, *more):
    return t.do("finish", builder, "--task", task, "--result", "done", "--subject", "the report is posted", "--well", "built", "--ref", f"commit={commit}", "--body", "R",
                "--attacked", "many callers at once", "--not-attacked", "a stream that breaks", "--faults", "planted=1 caught=1 chosen-by=reviewer-1", *more)


def begin(t, task, builder):
    out = t.do("card", "coordinator", task, "--status", "In progress", "--held-by", builder)
    return out + (t.t(f"start {builder} {task}") if "written" in out else "")


def dependent_starts():
    """Exercise all three start policies on the same task pair via the public state CLI."""
    t = Team("dependent-starts")
    for role, lane in (("builder-1", "1"), ("builder-2", "2")):
        t.t(f"role coordinator --name {role} --model fixture --lane {lane}")
    t.agreed([("01", "none", "1"), ("02", "01", "2")])
    begin(t, "01", "builder-1")
    report(t, "01", "builder-1", "aaaaaa1")
    t.t("route coordinator --all")
    dry = lambda: t.do("card", "coordinator", "02", "--status", "In progress", "--held-by", "builder-2", "--dry-run")
    case("Default start waits for completion", "REFUSED" in dry(), dry())
    t.t("setting coordinator --key work.needs_from --value pass")
    case("Start after PASS waits for a review verdict", "REFUSED" in dry(), dry())
    t.t("setting coordinator --key work.needs_from --value review")
    out = begin(t, "02", "builder-2")
    upper = json.loads((t.at / "tasks/02.json").read_text())
    case("Both assignment and pickup name the pinned report", out.count("branch from aaaaaa1") >= 2 and upper.get("stands_on") == {"01": "aaaaaa1"}, out)
    case("A returning builder can recover the base from its brief", "Base: branch from aaaaaa1" in t.t("brief builder-2"))
    t.do("verify", "reviewer-1", "01", "--id", "A1", "--passes", "no", "--evidence", "no output", "--commit", "aaaaaa1")
    t.do("finish", "reviewer-1", "--task", "01", "--result", "NOT PASS", "--subject", "one defect found", "--well", "ran", "--ref", "commit=aaaaaa1", "--defect", "acceptance: point A1 prints nothing", "--body", "1 x")
    messages = lambda: [json.loads(p.read_text()) for p in (t.at / "messages").glob("*.json")]
    case("Lower rejection reaches upper builder", any(m["to"] == "builder-2" and m["task"] == "02" and m["refs"].get("for") == "below" for m in messages()))
    out = report(t, "01", "builder-1", "aaaaaa2", "--fixed", "1=aaaaaa2")
    case("Corrected base reaches upper builder", any(m["to"] == "builder-2" and m["refs"].get("for") == "stacked" and m["refs"].get("commit") == "aaaaaa2" for m in messages()), out)


def wait_a_second():
    """An id begins with its second: what follows is later than what was."""
    import time
    time.sleep(1.1)


def plan_before_accounts():
    """On a code host the plan is made before the second account exists; nothing is built before it does."""
    t = Team("plan-first")
    t.t("project coordinator --host github --builders dev-login")
    ready = t.t("project coordinator --readiness")
    case("A missing reviewer account holds the building, not the planning", "no reviewer account is named (holds the building" in ready and "intake complete" in ready, ready)
    sent = t.send("product-manager", "Draft the plan")
    case("The product manager gets the plan to make without a reviewer account", "REFUSED" not in sent and "T" in sent, sent)
    out = t.send("builder-1", "begin the first task early")
    case("A builder gets no work without a reviewer account", "REFUSED No work is handed to a builder yet" in out and "no reviewer account" in out, out)
    t.t("role coordinator --name builder-1 --model fixture --lane 1")
    t.agreed([("01", "none", "1")])
    start = lambda: t.do("card", "coordinator", "01", "--status", "In progress", "--held-by", "builder-1", "--dry-run")
    case("An agreed plan alone starts nothing without a reviewer account", "REFUSED" in start() and "no reviewer account" in start(), start())
    t.t("project coordinator --reviewers dev-login")
    case("One account in both places holds the building", "both builder and reviewer" in start(), start())
    t.t("project coordinator --reviewers review-login")
    case("With two accounts the task may start", "REFUSED" not in start(), start())
    t.t("project coordinator --goal Orders~and~refunds")
    out = t.send("product-manager", "Draft it again")
    case("A changed goal still holds the planning until the owner agrees", "REFUSED No work is handed over yet" in out and "has not agreed the goal" in out, out)


CASES = {"accounts": plan_before_accounts, "turns": open_turns, "lists": lists_ahead, "dependent": dependent_starts}

if __name__ == "__main__":
    test_outside.block()
    try:
        for word, run in CASES.items():
            if len(sys.argv) < 2 or sys.argv[1] in word:
                run()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"{RUN[0]} cases, {len(FAILED)} failed")
    sys.exit(bool(FAILED))
