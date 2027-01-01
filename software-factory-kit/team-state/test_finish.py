#!/usr/bin/env python3
"""The cases of "finish by a given time": needs one by one and the closed release, the lists ahead, the start on an interface, help for a long task, the
five limits and the model, the train and the documents during the review, the proof by risk, and who wrote an answer of the owner.
Usage: python3 test_finish.py [<word of a case>]     Each case has a team of its own in a temporary folder and uses the commands of the tool."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
from pathlib import Path

import test_outside
from test_waits import FAILED, RUN, TMP, Team, ago, begin, case, report, whole_list, write_list


class Finish(Team):
    """A team with builders on lanes of their own and an agreed plan; `code`: a repository with one commit stands beside the state folder."""

    def __init__(self, name, cards=(), code=False, builders=2):
        (TMP / name).mkdir()
        super().__init__(f"{name}/state")
        for n in range(1, builders + 1):
            self.t(f"role coordinator --name builder-{n} --model fixture --lane {n}")
            if n > 2:
                self.t(f"read builder-{n}")
                self.t(f"status builder-{n} --doing ready --next wait")
        self.code = TMP / name / "code"
        if code:
            self.code.mkdir()
            self.git("init", "-qb", "dev")
            self.commit({"README.md": "A shop.\n"})
            (self.code / ".claude").mkdir()   # the folder of a role: from now on each command runs there
        if cards:
            self.agreed(cards)

    def do(self, *words):
        if not (getattr(self, "code", None) and (self.code / ".claude").is_dir()):
            return super().do(*words)
        env = {k: v for k, v in os.environ.items() if k not in ("TEAM_ROLE", "TEAM_STATE_DIR", "CLAUDE_PROJECT_DIR")}
        done = subprocess.run([sys.executable, str(self.at / "team.py"), *words], cwd=self.code, env=env, capture_output=True, text=True)
        if "Traceback" in done.stderr:
            raise SystemExit(f"team.py {' '.join(words)} broke:\n{done.stderr[-2000:]}")
        return done.stdout + done.stderr

    def git(self, *words, env=None):
        return subprocess.run(["git", "-C", str(self.code), "-c", "user.name=t", "-c", "user.email=t@example.com", *words], check=True, capture_output=True, text=True, env={**os.environ, **(env or {})}).stdout.strip()

    def commit(self, files, on=None):
        """A commit with these files; `on`: the commit it begins at. Returns its id."""
        if on:
            self.git("checkout", "-q", "--detach", on)
        for path, text in files.items():
            (self.code / path).parent.mkdir(parents=True, exist_ok=True)
            (self.code / path).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", "work")
        self.git("branch", "-f", f"b{self.git('rev-list', '--count', 'HEAD')}-{len(files)}")
        return self.git("rev-parse", "HEAD")

    def read(self, rel):
        return json.loads((self.at / rel).read_text())

    def change(self, rel, **fields):
        """A record as an earlier version, or an earlier hour, left it."""
        path = self.at / rel
        path.write_text(json.dumps({**json.loads(path.read_text()), **fields}))
        shutil.rmtree(self.at / ".kept", ignore_errors=True)

    def sent(self, **want):
        return [m for m in (json.loads(p.read_text()) for p in (self.at / "messages").glob("*.json")) if all(m.get(k) == v for k, v in want.items())]


def needs():
    t = Finish("needs", [("01", "none", "1"), ("02", "none", "1"), ("03", "01,02", "2")])
    has = lambda: t.read("tasks/03.json")["needs"]
    out = t.do("card", "product-manager", "03", "--needs", "02")
    case("7: a list that forgets a need is refused, and the need is named", "REFUSED" in out and "WOULD DROP 01 from 03" in out and has() == ["01", "02"], out)
    out = t.do("card", "product-manager", "03", "--need-drop", "01")
    case("7: a need does not go without a reason", "REFUSED" in out and has() == ["01", "02"], out)
    out = t.do("card", "product-manager", "03", "--need-drop", "01", "--reason", "it reads no file of 01")
    case("7: ... and goes with one, which is kept", "DROPPED 01 from 03" in out and has() == ["02"] and "it reads no file of 01" in (t.at / "journal/product-manager.jsonl").read_text(), out)
    out = t.do("card", "product-manager", "03", "--need-add", "01=src/t01/orders.py")
    case("7: a need is added beside the others, with what it is for", has() == ["02", "01"] and t.read("tasks/03.json")["needs_why"] == {"01": "src/t01/orders.py"}, out)
    case("7: a need without its use is refused", "REFUSED" in t.do("card", "product-manager", "03", "--need-add", "02"))
    out = t.do("card", "product-manager", "03", "--needs", "none", "--replace-needs")
    case("7: the whole list is replaced on purpose, and each loss is printed", out.count("DROPPED") == 2 and "src/t01/orders.py" in out and has() == [], out)
    t.do("card", "product-manager", "03", "--needs", "01,02")
    (t.at / "cards.csv").write_text("task,needs\n03,02\n")
    out = t.do("cards", "coordinator", "--from", "cards.csv")
    case("7: a file of cards forgets no need either", "REFUSED" in out and "WOULD DROP 01 from 03" in out and has() == ["01", "02"], out)
    t.do("cards", "coordinator", "--from", "cards.csv", "--replace-needs")
    case("7: ... unless it says so", has() == ["02"])
    case("7: a builder takes no need off", "REFUSED" in t.do("card", "builder-1", "03", "--need-drop", "02", "--reason", "I can go on") and has() == ["02"])


def release():
    t = Finish("release", [("01", "none", "1"), ("02", "none", "1"), ("03", "01", "2"), ("04", "none", "2")])
    t.do("card", "product-manager", "02", "--provides", "the price list")
    t.do("card", "product-manager", "03", "--uses", "the price list,the mail text")
    out = t.do("release", "coordinator", "first", "--targets", "03", "--owner-said", "orders must be listed")
    case("3: the tool finds the tasks behind the target, by need and by use", "TASKS" in out and set(out.split("TASKS ")[1].split("\n")[0].split(", ")) == {"01", "02", "03"}, out)
    case("3: what nobody makes is named, and the release is not closed", "MISSING task 03 uses 'the mail text', and nobody makes it" in out and "RELEASE NOT CLOSED: 1 missing" in out, out)
    case("3: a task that nothing asks for is named, and stays", "NOT NEEDED 04" in out and t.read("tasks/04.json")["status"] == "Specified", out)
    case("3: a link without a reason is named", "NO REASON task 03 needs task 01" in out, out)
    case("3: the coordinator owes what is missing", "RELEASE NOT CLOSED" in t.due("coordinator"))
    t.do("card", "product-manager", "03", "--needs-why", "01=src/t01/orders.py")
    t.do("card", "product-manager", "01", "--provides", "the mail text")
    out = t.t("release coordinator first")
    case("3: with everything made and said it is closed, and not called ready", "RELEASE first CLOSED: 3 tasks, 0 done, 3 open" in out and "MISSING" not in out and "NO REASON" not in out and "READY" not in out, out)
    t.do("requirement", "product-manager", "--id", "R9", "--text", "a clerk can send a bill")
    out = t.do("release", "coordinator", "second", "--targets", "R9")
    case("3: a requirement without a task is missing", "MISSING no task builds R9" in out and "NOT CLOSED" in out, out)
    case("3: a target that is neither task nor requirement is refused", "REFUSED" in t.do("release", "coordinator", "third", "--targets", "R77"))
    case("3: only the coordinator records the owner's word", "REFUSED" in t.do("release", "builder-1", "first", "--targets", "01"))
    t.change("tasks/01.json", status="Cancelled")
    out = t.t("release coordinator first")
    case("3: a cancelled task on the way opens the release again", "NOT CLOSED" in out and "is cancelled" in out, out)
    for task in ("01", "02", "03", "04"):
        t.change(f"tasks/{task}.json", status="Done", step="8 Select next work")
    out = t.t("release coordinator second")
    case("3: every task done and one requirement open: still not ready", "NOT CLOSED" in out and "READY" not in out, out)
    case("3: ... and then the goal is not met", "GOAL MET" not in t.t("cycle") and "RELEASE NOT CLOSED" in t.t("cycle"), t.t("cycle"))
    case("3: a release whose tasks are all done is ready", "RELEASE first READY" in t.t("release coordinator first"), t.t("release coordinator first"))


def lists():
    t = Finish("writers", [("01", "none", "1"), ("02", "none", "2")])
    start = lambda task, who: t.do("card", "coordinator", task, "--status", "In progress", "--held-by", who, "--dry-run")
    record = t.read("acceptance/01.json")
    record.pop("rules")
    (t.at / "acceptance/01.json").write_text(json.dumps(record))
    for path in (t.at / "listchecks").glob("01--*read*"):
        path.unlink()
    out = start("01", "builder-1")
    case("2: a card of an earlier version whose list nobody read does not start", "REFUSED" in out and "NOT STARTED: the list lacks reading" in out, out)
    for path in (t.at / "listchecks").glob("01--*"):
        path.unlink()
    out = start("01", "builder-1")
    case("2: ... and each of the three is named", "NOT STARTED: the list lacks check, final, reading" in out, out)
    case("2: ... the checker is asked for it", "list of task 01" in t.due("coordinator"))
    t.do("list-check", "coordinator", "01", "--result", "pass", "--evidence", "every point was read again")
    t.do("list-final", "product-manager", "01", "--traits", "none: the tool is tested")
    t.do("list-read", "reviewer-1", "01")
    case("2: ... and with all three it starts", "REFUSED" not in start("01", "builder-1"), start("01", "builder-1"))
    for name in ("writer-1", "writer-2", "checker-1"):
        t.t(f"role coordinator --name {name} --model fixture")
        t.t(f"read {name}")
        t.t(f"status {name} --doing ready --next wait")
    t.do("setting", "coordinator", "--key", "lists.writer", "--value", '["writer-1", "writer-2"]')
    t.t("setting coordinator --key lists.checker --value checker-1")
    case("2: the writer of the lists never checks them", "REFUSED" in t.t("setting coordinator --key lists.checker --value writer-2") and "REFUSED" in t.do("setting", "coordinator", "--key", "lists.writer", "--value", '["checker-1"]'))
    for n in range(10, 22):
        t.card(str(n), "none", "reviewer-1", "--lane", "1")
    first, second = t.due("writer-1"), t.due("writer-2")
    mine = lambda due: {n for n in map(str, range(10, 22)) if f"task {n}:" in due}
    case("2: two writers divide the lists, and none is owed twice", mine(first) and mine(second) and not mine(first) & mine(second), first + second)
    one = min(mine(first))
    case("2: a writer writes", "written" in t.do("criterion", "writer-1", one, "--id", "A1", "--text", "the command prints its line", "--check", "run it", "--expect", "the line"))
    out = t.do("list-check", "reviewer-1", one, "--result", "pass", "--evidence", "I read every point")
    case("2: only the named checker checks", "REFUSED" in out and "checker-1" in out, out)
    case("2: ... and it does", f"task {one}" in t.due("checker-1") and "recorded: pass" in t.do("list-check", "checker-1", one, "--result", "pass", "--evidence", "I read every point"))
    case("2: ... and the word final is its writer's", "is final" in t.do("list-final", "writer-1", one, "--traits", "none: the tool is tested"))
    t.shared()
    write = t.do("criterion", "writer-2", min(mine(second)), "--id", "A1", "--text", "the command prints its line", "--check", "run it", "--expect", "the line")
    case("2: the save takes a list from its writer", "REFUSED" not in t.t("check writer-2"), write + t.t("check writer-2"))
    chain = Finish("order", [("01", "none", "1")])
    for task, need in (("05", "none"), ("06", "none"), ("07", "06"), ("08", "07")):
        chain.card(task, need, "reviewer-1", "--lane", "1")
    due = chain.due("product-manager")
    case("2: the list with the most tasks behind it is asked for first", 0 < due.find("list of task 06") < due.find("list of task 05"), due)


STUB = "class Price:\n    amount: int\n\n\ndef price(item: str) -> int:\n    raise NotImplementedError\n"


def interface():
    t = Finish("interface", [("01", "none", "1"), ("02", "none", "2")], code=True)
    out = t.do("card", "product-manager", "02", "--needs-interface", "01")
    start = lambda *more: t.do("card", "coordinator", "02", "--status", "In progress", "--held-by", "builder-2", *more)
    out = start("--dry-run")
    case("4: a card does not begin on an interface that nobody published", "REFUSED" in out and "interface of task 01, which is not published yet" in out, out)
    case("4: two cards never wait for each other", "REFUSED" in t.do("card", "product-manager", "01", "--needs-interface", "02"))
    begin(t, "01", "builder-1")
    case("4: the builder below is told that others wait for its interface", "wait" in t.due("builder-1") and "interface builder-1 01" in t.due("builder-1"), t.due("builder-1"))
    one = t.commit({"src/t01/price.py": STUB})
    case("4: only its builder publishes it", "REFUSED" in t.do("interface", "builder-2", "01", "--commit", one, "--files", "src/t01/price.py"))
    case("4: a file that the commit lacks is refused", "REFUSED" in t.do("interface", "builder-1", "01", "--commit", one, "--files", "src/t01/none.py"))
    out = t.do("interface", "builder-1", "01", "--commit", one, "--files", "src/t01/price.py")
    case("4: it is published, and another role reads it", "published on" in out and "interface-read reviewer-" in out, out)
    case("4: ... before that nobody begins on it", "nobody read yet" in start("--dry-run"))
    case("4: ... and never its builder", "REFUSED" in t.do("interface-read", "builder-1", "01", "--result", "pass", "--text", "I read every name myself"))
    reader = out.split("interface-read ")[1].split()[0]
    case("4: ... the reader owes it", "read the interface of task 01" in t.due(reader), t.due(reader))
    t.do("interface-read", reader, "01", "--result", "pass", "--text", "names and types are whole")
    out = start()
    t.t("start builder-2 02")
    case("4: then the upper card begins, on that commit", t.read("tasks/02.json").get("stands_on") == {"01": one} and "its interface" in out, out)
    t.commit({"src/t02/list.py": "import price\n"}, on=one)
    upper = t.git("rev-parse", "HEAD")
    out = report(t, "02", "builder-2", upper)
    case("4: it is not reported before the lower one", "REFUSED" in out and "not reported yet" in out, out)
    body = t.commit({"src/t01/price.py": STUB.replace("raise NotImplementedError", "return 5")}, on=one)
    out = report(t, "01", "builder-1", body)
    case("4: a changed body is silent", "written" in out.lower() and not any("INTERFACE CHANGED" in m["subject"] for m in t.sent(to="builder-2")), out)
    t.do("send", "builder-1", "--to", "coordinator", "--type", "info", "--task", "01", "--subject", "the head moved once more", "--ref", f"commit={body}", "--ref", f"replaces={one}")
    ok = t.do("finish", "builder-2", "--task", "02", "--result", "done", "--subject", "the report is posted", "--well", "built", "--ref", f"commit={upper}", "--body", "R", "--attacked", "many callers at once",
              "--not-attacked", "a stream that breaks", "--faults", "planted=1 caught=1 chosen-by=reviewer-1", "--dry-run")
    case("4: ... and the report of the upper card goes through", "REFUSED" not in ok, ok)
    t.t("route coordinator --all")
    t.do("verify", "reviewer-1", "01", "--id", "A1", "--passes", "no", "--evidence", "no output", "--commit", body)
    t.do("finish", "reviewer-1", "--task", "01", "--result", "NOT PASS", "--subject", "one defect found", "--well", "ran", "--ref", f"commit={body}", "--defect", "acceptance: point A1 prints nothing", "--body", "1 x")
    new = t.commit({"src/t01/price.py": STUB.replace("item: str", "item: str, day: str")}, on=body)
    out = report(t, "01", "builder-1", new, "--fixed", f"1={new}")
    case("4: a changed signature is told to the builder above", any(f"INTERFACE CHANGED in src/t01/price.py: join {new}" in m["subject"] for m in t.sent(to="builder-2")), out)
    out = report(t, "02", "builder-2", upper)
    case("4: ... and its report is refused until it is joined", "REFUSED" in out and f"INTERFACE CHANGED in src/t01/price.py: join {new}" in out, out)
    joined = t.commit({"src/t02/list.py": "import price\n"}, on=new)
    out = report(t, "02", "builder-2", joined)
    case("4: ... and taken when it is joined", "REFUSED" not in out, out)
    out = t.t("release coordinator")
    from team_evid import waits_for
    case("4: it closes only after the lower one is Done", waits_for({"task": "02", "needs_interface": ["01"]}, [{"task": "01", "status": "In review"}]) == ["01"] and not waits_for({"task": "02", "needs_interface": ["01"]}, [{"task": "01", "status": "Done"}]))


def faces():
    from team_face import face
    same = lambda path, one, two: face(path, one) == face(path, two)
    ts = "export interface A { x: number }\nexport function f(a: A): number {\n  if (a.x) { return 1 }\n  return 2 // }\n}\nexport class B extends C(1) {\n  go(n: string) { return '}' }\n}\n"
    case("4: braces: a body changes nothing", same("a.ts", ts, ts.replace("return 1", "while (true) { a.x() }").replace("'}'", "'{'")))
    case("4: braces: a field, a parameter and a method change it", not any(same("a.ts", ts, ts.replace(a, b)) for a, b in (("x: number", "x: string"), ("a: A", "a: A, b: A"), ("go(n: string)", "go(n: number)"))))
    go = "type R struct {\n\tA int\n}\n\nfunc (r *R) Name(a int) (string, error) {\n\treturn \"x\", nil\n}\n"
    case("4: go: the same", same("a.go", go, go.replace('"x"', '"y"')) and not same("a.go", go, go.replace("A int", "A string")) and not same("a.go", go, go.replace("(a int)", "(a, b int)")))
    case("4: a table is its own face, spaces aside", same("a.sql", "CREATE TABLE a (x int);", "CREATE TABLE a\n  (x int);") and not same("a.sql", "CREATE TABLE a (x int);", "CREATE TABLE a (x int, y int);"))
    case("4: python: a default, a field and a base count; a comment does not", same("a.py", STUB, STUB + "# note\n") and not same("a.py", STUB, STUB.replace("item: str", "item: str = ''")) and not same("a.py", STUB, STUB.replace("amount: int", "amount: float")))
    case("4: a file that nobody can parse is compared as a whole", not same("a.py", "def (", "def ( x") and face("a.py", None) is None)


def long_task():
    t = Finish("long", [("01", "none", "1"), ("02", "01", "1"), ("03", "02", "2")], code=True, builders=3)
    begin(t, "01", "builder-1")
    base = t.commit({"src/t01/a.py": "a = 1\n"})
    back = lambda minutes, **more: t.change("tasks/01.json", begun={"by": "builder-1", "at": ago(minutes)}, **more)
    back(230)
    case("5: before four hours nobody is asked", "LONG" not in t.due("builder-1"), t.due("builder-1"))
    back(250)
    due = t.due("builder-1")
    case("5: after four hours the holder names a part", "LONG: task 01, 4 hours, 2 tasks wait. Name the part that can be given away." in due, due)
    case("5: ... and the coordinator sees it", "LONG: task 01" in t.t("cycle"))
    t.t("setting coordinator --key help.build_hours --value 6")
    case("5: the hours are a setting", "LONG" not in t.due("builder-1"))
    t.t("setting coordinator --key help.build_hours --value 4")
    say = lambda *more: t.do("part", "builder-1", "01", "--done", "the first half", "--left", "the second half", *more)
    case("5: an answer names a part or why there is none", "REFUSED" in say())
    case("5: a part has files of its own", "REFUSED" in say("--give", "the list of orders", "--commit", base) and "REFUSED" in say("--give", "the list of orders", "--files", "src/t02/x.py", "--commit", base))
    out = say("--give", "the list of orders", "--files", "src/t01/list.py", "--commit", base)
    to = t.read("parts/01--1.json")["to"]
    case("5: the tool gives it to a free builder", to in ("builder-2", "builder-3") and f"goes to {to}" in out and "part of task 01" in t.due(to), out)
    case("5: ... the card stays with its holder, who is not asked again", t.read("tasks/01.json")["held_by"] == "builder-1" and "LONG" not in t.due("builder-1"))
    out = report(t, "01", "builder-1", base)
    case("5: no report while the part is away", "REFUSED" in out and "is with " + to in out, out)
    wrong = t.commit({"src/t01/a.py": "a = 2\n", "src/t01/list.py": "b = 1\n"}, on=base)
    out = t.do("part", to, "01", "--commit", wrong)
    case("5: the part changes no file of the holder", "REFUSED" in out and "src/t01/a.py" in out, out)
    good = t.commit({"src/t01/list.py": "b = 1\n"}, on=base)
    out = t.do("part", to, "01", "--commit", good)
    case("5: it comes back, and the holder hears of it", f"join {good}" in t.due("builder-1") and "DUE part of task 01" not in t.due(to), t.due("builder-1") + t.due(to))
    out = report(t, "01", "builder-1", good)
    case("5: ... and then reports", "REFUSED" not in out, out)
    t.shared()
    t.t("route coordinator --all")
    t.t("start reviewer-1 01")
    t.change("tasks/01.json", begun={"by": "reviewer-1", "at": ago(190)})
    due = t.due("reviewer-1")
    case("5: a review is long after three hours", "LONG: task 01, 3 hours" in due, due)
    out = t.do("part", "reviewer-1", "01", "--done", "the first point", "--left", "the second point", "--give", "read the empty list", )
    case("5: ... and its part goes to another reviewer, never to a builder", "goes to reviewer-2" in out, out)
    out = t.do("part", "reviewer-2", "01", "--found", "an empty list prints a line")
    case("5: ... who says what it found", "back with reviewer-1" in out and "read what was found" in t.due("reviewer-1"), out)


def silence():
    t = Finish("silence", [("01", "none", "1")])
    begin(t, "01", "builder-1")

    def quiet(minutes, **turn):
        t.change("tasks/01.json", updated=ago(minutes), begun={"by": "builder-1", "at": ago(minutes)})
        t.change("status/builder-1.json", updated=ago(minutes))
        path = t.at / "journal/builder-1.jsonl"
        path.write_text("".join(json.dumps({**json.loads(line), "time": ago(minutes)}) + "\n" for line in path.read_text().splitlines()))
        t.turn("builder-1", minutes, **{"open": True, **turn})
        shutil.rmtree(t.at / ".kept", ignore_errors=True)
    wakes = lambda: t.sent(to="builder-1", type="assign", refs={"for": "awake"})
    quiet(25)
    t.woken("reviewer-1")
    case("5: 25 minutes are no silence", not wakes())
    quiet(35, job={"what": "the full check", "at": ago(35), "minutes": 60, "computer": "another"})
    t.woken("reviewer-1")
    case("5: a running test is not called silence", not wakes())
    quiet(35, job=None)
    named = t.woken("reviewer-1", True)
    case("5: after 30 minutes without a sign the chat is woken", len(wakes()) == 1 and "builder-1" in named, named)
    t.woken("reviewer-2", True)
    case("5: ... once", len(wakes()) == 1)
    case("5: ... and the coordinator is not told yet", "SILENT" not in t.due("coordinator"))
    path = next(p for p in (t.at / "messages").glob("*.json") if json.loads(p.read_text())["refs"].get("for") == "awake")
    quiet(60)
    path.write_text(json.dumps({**json.loads(path.read_text()), "time": ago(20)}))
    case("5: still nothing: the coordinator gets its name", "SILENT: builder-1 holds task 01" in t.due("coordinator"), t.due("coordinator"))
    t.t("status builder-1 --doing building --next go~on")
    case("5: a sign of life ends it", "SILENT" not in t.due("coordinator"))


def train():
    t = Finish("train", [("01", "none", "1"), ("02", "none", "2")], code=True)
    t.do("setting", "coordinator", "--key", "checks", "--value", '{"full": {"all": "true"}, "full_at": "train"}')
    t.t("setting coordinator --key depth.standard.faults --value no")
    dev, work = t.git("rev-parse", "HEAD"), {}
    t.do("setting", "coordinator", "--key", "required_docs", "--value", '{"README.md": "release-docs"}')

    def run(commit, *tasks):
        """The record of a full run, as the tool writes it."""
        for task in tasks:
            (t.at / "checked").mkdir(exist_ok=True)
            (t.at / f"checked/{task}--merger--{commit[:12]}.json").write_text(json.dumps({"task": task, "commit": commit, "tree": t.git("rev-parse", commit + "^{tree}"), "result": "pass", "command": "full", "minutes": 5,
                                                                                          "by": "merger", "time": ago(0), "at": time.time(), "run": "r", "seq": 0, "tasks": list(tasks)}))

    def passed(task, commit):
        t.do("verify", "reviewer-1", task, "--id", "A1", "--passes", "yes", "--evidence", "it prints the line", "--commit", commit)
        return t.do("finish", "reviewer-1", "--task", task, "--result", "PASS", "--subject", "every point passes", "--well", "ran", "--ref", f"commit={commit}", "--body", "V")
    for task, who in (("01", "builder-1"), ("02", "builder-2")):
        begin(t, task, who)
        work[task] = t.commit({f"src/t{task}/a.py": f"a = {task[1]}\n"}, on=dev)
        report(t, task, who, work[task])
    t.t("route coordinator --all")
    case("6: without the setting nobody is asked to prepare anything", "ahead" not in t.due("merger") and "while it is reviewed" not in t.due("release-docs"))
    t.t("setting coordinator --key work.ahead --value yes")
    case("6: the merge role joins what is under review", "--ahead" in t.due("merger"), t.due("merger"))
    out = t.t("candidate merger --ahead")
    joined = re.search(r"AHEAD (\w+)", out).group(1) if "AHEAD" in out else ""
    case("6: ... on one commit that holds both", joined and all(t.git("show", f"{joined}:src/t{n}/a.py") for n in ("01", "02")) and "checks.sh full" in out, out)
    case("6: ... and is not asked twice", "--ahead" not in t.due("merger"), t.due("merger"))
    case("6: the branch has not moved", t.git("rev-parse", "dev") == dev)
    run(joined, "01", "02")
    out = t.t("candidate merger --ahead --move")
    case("6: without a verdict nothing lands", f"NOT LANDED: 01 has no PASS on {work['01'][:12]}" in out and "NOT LANDED: 02" in out and t.git("rev-parse", "dev") == dev, out)
    # the documents, while the review runs
    out = t.do("doc", "release-docs", "01", "--file", "README.md", "--state", "no-change", "--reason", "the command names itself", "--root", str(t.code))
    case("6: a document is written from the report during the review", "recorded as no-change" in out and t.read("docs/01.json")["files"]["README.md"]["on"] == work["01"], out)
    out = t.do("docs-check", "reviewer-1", "01", "--evidence", "every sentence is backed by the run")
    case("6: ... and read in the same visit", "recorded as checked" in out, out)
    out = passed("01", work["01"])
    out = t.t("candidate merger --ahead --move")
    case("6: one PASS of two: the other is named, and nothing lands", "NOT LANDED: 02" in out and "NOT LANDED: 01" not in out and t.git("rev-parse", "dev") == dev, out)
    keep = shutil.copytree(t.at, t.at.parent / "kept"), shutil.copytree(t.code, t.at.parent / "kept-code")
    out = passed("02", work["02"])
    out = t.t("candidate merger --ahead --move")
    case("6: with both on exactly the joined commits it lands, without another run", t.git("rev-parse", "dev") == joined and "is now at" in out, out)
    t.t("route coordinator --all")
    one = t.read("tasks/01.json")
    case("6: after the merge the documents and their check count as they are", one["status"] == "Done", str(one) + t.t("lacks coordinator 01"))
    # the other way: the second one comes back with another commit
    t.at, t.code = keep
    t.do("verify", "reviewer-1", "02", "--id", "A1", "--passes", "no", "--evidence", "no output", "--commit", work["02"])
    t.do("finish", "reviewer-1", "--task", "02", "--result", "NOT PASS", "--subject", "one defect found", "--well", "ran", "--ref", f"commit={work['02']}", "--defect", "acceptance: point A1 prints nothing", "--body", "1 x")
    out = t.t("candidate merger")
    alone = re.search(r"CANDIDATE (\w+)", out).group(1) if "CANDIDATE" in out else ""
    case("6: a card without its PASS is taken out, and the rest is tested again", alone not in ("", joined) and "checks.sh full" in out and t.git("ls-tree", "-r", "--name-only", alone).count("src/") == 1, out)
    run(alone, "01")
    t.t("candidate merger --move")
    case("6: ... and lands", t.git("rev-parse", "dev") == alone)
    out = t.t("candidate merger --ahead --move")
    case("6: what was joined on the branch as it was before never lands", "NOT LANDED" in out and t.git("rev-parse", "dev") == alone, out)
    out = t.do("doc", "release-docs", "02", "--file", "README.md", "--state", "no-change", "--reason", "nothing to say here", "--root", str(t.code))
    case("6: nobody writes documents of a task that is being built", "REFUSED" in out, out)
    new = t.commit({"src/t02/a.py": "a = 22\n"}, on=work["02"])
    report(t, "02", "builder-2", new, "--fixed", f"1={new}")
    t.do("doc", "release-docs", "02", "--file", "README.md", "--state", "no-change", "--reason", "the command names itself", "--root", str(t.code))
    passed("02", new)
    path = t.at / "docs/02.json"
    record = json.loads(path.read_text())
    record["files"]["README.md"]["on"] = work["02"]   # written from the first report
    path.write_text(json.dumps(record))
    shutil.rmtree(t.at / ".kept", ignore_errors=True)
    out = t.do("docs-check", "reviewer-1", "02", "--evidence", "every sentence is backed by the run")
    case("6: a text written from an older commit is old", "REFUSED" in out and f"DRAFT IS OLD: it was written from commit {work['02'][:12]}, and the work stands on {new[:12]} now" in out, out)


def past(t, build, review=.5, gap=.2, finished=20, lists=None):
    """A project that finished so many tasks before today: their cards and the lines of the journal, `build` and `review` hours each (a number, or one for each task)."""
    hub, pm, one, pick = t.at / "journal/coordinator.jsonl", t.at / "journal/product-manager.jsonl", t.read("tasks/01.json"), lambda x, i: x[i % len(x)] if isinstance(x, list) else x
    begin_, rows, wrote = datetime.now(timezone.utc) - timedelta(hours=2000), [], []
    for i in range(finished):
        task, at = f"9{i:02}", begin_ + timedelta(hours=40 * i)
        line = lambda n, step, who, status, h: rows.append(json.dumps({"time": f"{at + timedelta(hours=h):%Y-%m-%d %H:%M} UTC", "at": f"{at + timedelta(hours=h):%Y-%m-%d %H:%M:%S} UTC", "role": "coordinator", "event": "card", "task": task, "step": step, "held_by": who, "status": status, "n": n, "stage": step}))
        b, r = pick(build, i), pick(review, i)
        line(1, "3 Report", "builder-1", "In progress", 0)
        line(2, "5 Independently verify", "reviewer-1", "In review", b)
        line(3, "6 Close", "coordinator", "Closed", b + r)
        line(4, "8 Select next work", "coordinator", "Done", b + r + gap)
        wrote.append(json.dumps({"time": f"{begin_ + timedelta(hours=(lists or 1) * i):%Y-%m-%d %H:%M} UTC", "role": "product-manager", "event": "list-final", "task": task, "hash": "x"}))
        (t.at / f"tasks/{task}.json").write_text(json.dumps({**one, "task": task, "goal": f"done {task}", "status": "Done", "step": "8 Select next work", "held_by": "coordinator", "needs": []}))
    for path, found in ((hub, rows), (pm, wrote)):
        path.write_text("\n".join(found) + "\n" + (path.read_text() if path.exists() else ""))
    shutil.rmtree(t.at / ".kept", ignore_errors=True)


def by(hours):
    return f"{datetime.now(timezone.utc) + timedelta(hours=hours):%Y-%m-%d %H:%M}"


def deadline():
    """One made-up project for each of the five limits: the tool has to name the one it was made with."""
    many = lambda n, need=lambda i: "none", lane=lambda i: "1": [(f"{i:02}", need(i), lane(i)) for i in range(1, n + 1)]
    made = {}

    def project(word, cards, says, within, prepared=True, **hours):
        t = made[word] = Finish(f"limit-{word}", cards, builders=max(int(lane) for *_, lane in cards))
        past(t, **hours)
        if not prepared:   # nobody has written a list yet
            for folder in ("acceptance", "listchecks"):
                shutil.rmtree(t.at / folder)
            shutil.rmtree(t.at / ".kept", ignore_errors=True)
        t.t("release coordinator first --targets " + ",".join(task for task, *_ in cards))
        out = t.do("deadline", "coordinator", "--release", "first", "--by", by(within), "--owner-said", "it has to be there by then")
        first = out.split("LIMIT 1 ")[1].split(":")[0] if "LIMIT 1 " in out else ""
        case(f"1: the project made with too few {word} is named by that limit", first == says and f"BEHIND: {says} is the narrowest place. Do: " in out and "20 finished tasks are measured" in out, out)
        case(f"1: ... each limit says the records it comes from, and the smallest set begins with it ({word})", all(f"LIMIT {n} " in out for n in range(1, 6)) and out.count("measured") >= 3 and "SMALLEST SET OF CHANGES that meets it" in out, out)
        return t, out

    t, out = project("lists", many(6, lane=str), "lists", 8, prepared=False, build=.5, review=.1, gap=.1, lists=3)
    case("1: ... more writers, with the setting that adds one", re.search(r"\d more writers? of lists", out) and "--key lists.writer" in out, out)
    t, out = project("hands", many(5), "hands", 7, build=2.0)
    case("1: ... more builders, and nothing else", re.search(r"\d more builders?", out) and "writer of lists\n" not in out and "interface" not in out.split("SMALLEST")[1], out)
    owed = t.due("coordinator")
    case("1: the coordinator owes the one next change", "BEHIND: hands" in owed and "met in 0 of 100" in owed, owed)
    t.t("after-join coordinator")
    case("1: ... and a save computes it again for the pages that follow", json.loads((t.at / ".deadline").read_text())["first"]["met"] == 0)
    t.do("deadline", "coordinator", "--by", by(300))
    case("1: with time enough nothing is owed", "BEHIND" not in t.due("coordinator") and "NOTHING HAS TO CHANGE" in t.t("deadline coordinator"), t.due("coordinator"))
    t, out = project("links", many(6, lambda i: f"{i - 1:02}" if i > 1 else "none", str), "the chain", 9, build=2.0)
    case("1: ... an interface or no link, with the command for one link", "--needs-interface" in out and "--need-drop" in out and "on its interface" in out.split("SMALLEST")[1], out)
    t, out = project("help", many(3, lane=str), "long tasks", 19, build=[2.0] * 6 + [30.0])
    case("1: ... long tasks are shared", "share every task that takes longer than 4 hours of build" in out, out)
    t = Finish("limit-places", many(6, lane=str), builders=6)
    past(t, .5, .1)
    for i in range(3):
        t.do("checked", "reviewer-1", f"90{i}", "--commit", f"abcdef{i}", "--result", "pass", "--command", "checks.sh full", "--minutes", "180")
    t.t("release coordinator first --targets 01,02,03,04,05,06")
    out = t.do("deadline", "coordinator", "--by", by(12))
    case("1: the project made with too few places is named by that limit", "LIMIT 1 the computer: 18 h" in out and "BEHIND: the computer" in out and "--key checks.parallel --value 2" in out, out)
    case("1: ... and gets more of them", "more place" in out.split("SMALLEST")[1], out)
    case("1: the tool cuts no scope", all(t.read(f"tasks/{n:02}.json")["status"] == "Specified" for n in range(1, 7)))
    out = t.do("deadline", "coordinator", "--by", by(1))
    case("1: what no change can meet is said, with what the owner can move", "NOT ENOUGH" in out and "The tool cuts no scope. What the owner can move: the time, or a target" in out, out)
    case("1: the time lies ahead, in the form that is named", "REFUSED" in t.do("deadline", "coordinator", "--by", "2020-01-01 10:00") and "REFUSED" in t.do("deadline", "coordinator", "--by", "Friday"))
    case("1: only the coordinator writes the owner's time", "REFUSED" in t.do("deadline", "builder-1", "--by", by(50)))
    few = Finish("limit-few", many(3))
    past(few, 2.0, finished=5)
    few.t("release coordinator first --targets 01,02,03")
    out = few.do("deadline", "coordinator", "--by", by(2))
    case("1: with five finished tasks there is a range and no promise", "TOO FEW TASKS MEASURED: 5 finished, 20 are needed" in out and "BEHIND" not in out and "MODEL" not in out and "BEHIND" not in few.due("coordinator"), out)
    case("1: without a release there is nothing to be late for", "REFUSED" in Finish("limit-none", many(1)).do("deadline", "coordinator", "--by", by(5)))


def checks(t):
    t.t("setting coordinator --key depth.standard.faults --value no")
    t.do("setting", "coordinator", "--key", "checks", "--value", '{"full": {"all": "true"}, "full_at": "train", "fails_probe": "sed -n s/^FAIL.//p $1", "passes_probe": "sed -n s/^ok.//p $1"}')
    for file in ("checks.sh", "gate.sh"):
        shutil.copy(Path(__file__).parent / file, t.at)


def proof():
    """Which points get a planted fault of their own; what the reviewer plants; that a fault that stays green puts the card back."""
    t = Finish("proof", [("01", "none", "1"), ("02", "none", "2")], code=True)
    checks(t)
    whole_list(t, "02")
    for one, text in (("A2", "the list of orders is printed in order"), ("A3", "a refund is booked once"), ("A4", "the title is shown")):
        t.do("criterion", "product-manager", "01", "--id", one, "--text", f"command {one}: {text}", "--check", "run the command", "--expect", "the output says so")
    write_list(t, "01")
    t.do("list-check", "coordinator", "01", "--result", "pass", "--evidence", "the checker agent read every point")
    t.do("list-final", "product-manager", "01", "--traits", "none: the tool is tested")
    t.do("list-read", "reviewer-1", "01", "--fault", "the refund is booked twice")
    base = t.git("rev-parse", "HEAD")
    names = ("a1", "a2", "a3", "a4")
    work = t.commit({**{f"src/t01/{n}.py": f"def {n}():\n    return 1\n" for n in names}, "tests/run.sh": 'cd "$(dirname "$0")/.." && for n in "$@"; do grep -q "return 1" src/t01/$n.py && echo "ok $n" || { echo "FAIL $n"; exit 1; }; done\n'}, on=base)

    def plant(role, point, name, test=None, commit=None, by_=None):
        patch = t.at.parent / f"{role}-{point}-{name}.patch"
        patch.write_text(f"--- a/src/t01/{name}.py\n+++ b/src/t01/{name}.py\n@@ -1,2 +1,2 @@\n def {name}():\n-    return 1\n+    return 2\n")
        t.git("checkout", "-q", "--detach", commit or work)
        return t.do("prove", role, "01", "--point", point, "--commit", commit or work, "--fault", str(patch), *(["--chosen-by", by_] if by_ else []), "--", "bash", "tests/run.sh", *(test or [name]))

    begin(t, "01", "builder-1")
    case("8: without the setting a card owes what its depth asks, and no more", "full proof" not in t.t("show reviewer-1"), t.t("show reviewer-1"))
    t.t("setting coordinator --key proof --value risk")
    seen = t.t("show builder-1")
    case("8: the point that speaks of money has full proof, the others have light", "full proof" in seen and "A3, it speaks of money" in seen and "A2" not in seen.split("full proof")[1].split("\n")[0], seen)
    out = report(t, "01", "builder-1", work)
    case("8: a report without the fault of that point is refused, and the point is named", "REFUSED" in out and "full proof is owed for point A3" in out, out)
    out = plant("builder-1", "A3", "a3", by_="reviewer-1")
    case("8: the planted fault is caught", "CAUGHT" in out, out)
    out = report(t, "01", "builder-1", work)
    case("8: with it the report stands", "REFUSED" not in out, out)
    t.t("route coordinator --all")

    def verdict(commit, *more):
        for n in ("A1", "A2", "A3", "A4"):
            t.do("verify", "reviewer-1", "01", "--id", n, "--passes", "yes", "--evidence", "ran it, saw the output", "--commit", commit)
        return t.do("finish", "reviewer-1", "--task", "01", "--result", "PASS", "--subject", "every point holds", "--well", "ran each point", "--ref", f"commit={commit}", "--ref", "judged=1", "--body", "ran each point", *more)

    out = verdict(work)
    case("8: a PASS needs three faults of the reviewer among the light points", "REFUSED" in out and "plants 3 faults of its own among them, and 0 are recorded" in out, out)
    plant("reviewer-1", "A1", "a1"), plant("reviewer-1", "A2", "a2")
    case("8: ... a fault at a point with full proof is none of them", "and 2 are recorded" in verdict(work) and plant("reviewer-1", "A3", "a3") and "and 2 are recorded" in verdict(work))
    keep = shutil.copytree(t.at, t.at.parent / "kept"), t.code
    plant("reviewer-1", "A4", "a4")
    out = verdict(work)
    case("8: with three caught the PASS stands", "REFUSED" not in out, out)
    t.at, t.code = keep
    out = plant("reviewer-1", "A4", "a4", test=["a1"])
    case("8: a fault that no test sees is written down", "SURVIVED" in out, out)
    out = verdict(work, "--survivors", "the title may be wrong for a day")
    case("8: ... and no word lifts that: it puts the whole card back to full proof", "REFUSED" in out and all(f"{n} (fault" in out for n in ("A1", "A2", "A4")) and "stayed green" in out, out)
    # what failed once, and what the change really touches
    begin(t, "02", "builder-2")
    report(t, "02", "builder-2", work)
    t.t("route coordinator --all")
    t.do("verify", "reviewer-1", "02", "--id", "A1", "--passes", "no", "--evidence", "no output", "--commit", work)
    seen = subprocess.run([sys.executable, "-B", "-c", "import team; from team_core import card_of; from team_weight import told; print(told(card_of('02')))"], cwd=t.at, capture_output=True, text=True).stdout
    case("8: a point that failed once has full proof from then on", "A1, it failed once" in seen, seen)


def change():
    """The report compares what was really changed with the places of the risks."""
    third = Finish("proof-change", [("01", "none", "1")], code=True)
    third.t("setting coordinator --key proof --value risk")
    third.do("setting", "coordinator", "--key", "risk.tenant", "--value", '["src/other/"]')
    checks(third)
    whole_list(third, "01")
    begin(third, "01", "builder-1")
    base = third.git("rev-parse", "HEAD")
    calm = third.commit({"src/t01/a.py": "a = 1\n"}, on=base)
    out = report(third, "01", "builder-1", calm)
    case("8: a change that touches no risk is reported without a planted fault", "REFUSED" not in out, out)
    fourth = Finish("proof-real", [("01", "none", "1")], code=True)
    fourth.t("setting coordinator --key proof --value risk")
    fourth.do("setting", "coordinator", "--key", "risk.tenant", "--value", '["src/shared/keep/"]')
    checks(fourth)
    whole_list(fourth, "01")
    begin(fourth, "01", "builder-1")
    hot = fourth.commit({"src/shared/keep/a.py": "a = 1\n"}, on=fourth.git("rev-parse", "HEAD"))
    out = report(fourth, "01", "builder-1", hot)
    case("8: the report compares what was really changed with the risks: the card said nothing of it", "REFUSED" in out and "the change touches tenant: src/shared/keep/" in out, out)


def author():
    """Who wrote an answer of the owner."""
    t = Finish("author", [("01", "none", "1")])
    chat = lambda text, role="coordinator", **more: subprocess.run([sys.executable, str(t.at / "team.py"), "heard", role], input=json.dumps({"session_id": "chat-7", "prompt": text, **more}), capture_output=True, text=True, cwd=t.at)
    ask = lambda text, *more: re.search(r"Question (Q\S+) recorded", t.do("owner", "coordinator", "--ask", text, "--recommend", "yes", "--default", "it waits", *more)).group(1)
    answer = lambda q, text, *more: t.do("owner", "coordinator", "--answer", q, "--text", text, *more)
    q = ask("Which name does the page get?")
    out = answer(q, "Call it orders")
    one = t.read(f"owner/{q}--answer.json")["origin"]
    case("9: an answer that nobody typed here is reported, with role, chat, computer and message", one["kind"] == "reported by coordinator" and one["role"] == "coordinator" and one["computer"] and one["message"] == "", str(one) + out)
    q = ask("Which colour does the page get?")
    chat("Take the blue one, please.")
    out = answer(q, "take the blue one")
    one = t.read(f"owner/{q}--answer.json")["origin"]
    case("9: the words that the owner typed are found, whatever the signs around them", one["kind"] == "typed by the owner" and one["chat"] == "chat-7" and one["message"], str(one))
    case("9: the message itself is kept nowhere", not any(b"please" in p.read_bytes() for p in t.at.rglob("*") if p.is_file()))
    chat("yes spend it", role="builder-1"), chat("new record from builder-1 0123456789ab yes spend it"), chat("<task-notification>yes spend it</task-notification>"), chat("Nobody typed this: yes spend it")
    q = ask("May the team spend 40 on a second machine?")
    out = answer(q, "yes spend it")
    case("9: what a program, another chat or a runner began is nobody's word", t.read(f"owner/{q}--answer.json")["origin"]["kind"] == "reported by coordinator", out)
    t.t("setting coordinator --key owner.typed --value must")
    q = ask("May the team spend 90 on a third machine?", "--task", "01")
    out = answer(q, "yes do that")
    case("9: money needs words that the owner typed", "REFUSED" in out and "ANSWER WITHOUT AN AUTHOR: money" in out and not (t.at / f"owner/{q}--answer.json").exists(), out)
    whole_list(t, "01")
    out = t.do("card", "coordinator", "01", "--status", "In progress", "--held-by", "builder-1")
    case("9: ... and the work waits", "REFUSED" in out and q in out, out)
    chat("yes do that")
    out = answer(q, "yes do that")
    case("9: ... with them the answer is recorded, and says so", "recorded, typed by the owner" in out, out)
    q = ask("May the team spend 95 on a fourth machine?")
    kept = t.read(".heard")
    kept["said"][-1]["at"] = "2020-01-01 10:00 UTC"
    (t.at / ".heard").write_text(json.dumps(kept))
    case("9: words that are older than the question answer another one", "ANSWER WITHOUT AN AUTHOR" in answer(q, "yes do that"))
    p = ask("May the builder read the live log?", "--permit", "read", "--for", "the live log of the shop", "--until", by(20))
    case("9: a permission needs them too", "ANSWER WITHOUT AN AUTHOR: a permission" in answer(p, "yes it may", "--given", "yes"))
    case("9: a no opens nothing, so it needs no proof", "recorded" in answer(p, "no it may not", "--given", "no"))
    q = ask("Which word does the button get?")
    case("9: any other answer is recorded as before", "recorded, reported by coordinator" in answer(q, "send"))
    out = t.do("landed", "coordinator", "01", "--branch", "main", "--commit", "abcdef1", "--owner-said", "put it on main")
    case("9: the main branch does not move on a reported word", "REFUSED" in out, out)


def agent():
    """The definition of an agent: a part that is missing is named and holds the start."""
    t = Finish("agent", [("01", "none", "1"), ("02", "none", "2")], code=True)
    skill = t.code / ".claude/skills/builder/SKILL.md"
    skill.parent.mkdir(parents=True)
    (t.code / ".claude/hooks").mkdir()
    for hook in ("turn-start.sh", "stop-check.sh", "guard.sh"):
        (t.code / ".claude/hooks" / hook).write_text("true\n")
    lines = "".join(f"- **{w}:** something.\n" for w in ("When", "Do", "Never", "Done when", "Records", "If stuck"))
    skill.write_text(lines + "- **Checked by:** reviewer: another chat.\n")
    out = t.do("definition", "builder-1")
    case("12: the twelve parts are printed, each with what carries it", all(f"{n:>2} " in out for n in range(1, 13)) and "Metacognition" in out, out)
    start = lambda: t.do("card", "coordinator", "01", "--status", "In progress", "--held-by", "builder-1", "--dry-run")
    case("12: without the setting nothing waits for it", "no whole agent" not in start(), start())
    t.t("setting coordinator --key agents.definition --value must")
    case("12: an agent without its exam starts no work", "no whole agent yet" in start() and "Learning" in start(), start())
    pass_exam(t, "builder-1")
    case("12: with all twelve it does", "REFUSED" not in start(), start())
    skill.write_text(lines)
    case("12: a skill that does not say who checks it holds the start", "its skill does not say: Checked by" in start(), start())
    skill.write_text(lines + "- **Checked by:** builder: itself.\n")
    case("12: ... and so does one that is checked by itself", "checked by itself" in start(), start())
    skill.unlink()
    case("12: ... or no skill at all", "Identity (no skill" in start(), start())
    out = t.do("doctor", "builder-1")
    case("12: doctor names it", "FAULT builder-1 lacks a part" in out, out)
    case("12: each command has one kind", set(json.loads(t.do("definition", "--json"))["commands"].values()) == {"reads", "proposes", "acts"})


RIGHT = {"K1": "c", "K2": "b", "K3": "a", "K4": "d", "K5": "b", "K6": "c", "K7": "a", "K8": "d", "K9": "d"}


def pass_exam(t, role, **other):
    asked = re.findall(r"^([KP]\d+) ", t.do("exam", role), re.M)
    return t.do("exam", role, *(x for k in asked for x in ("--answer", f"{k}={ {**RIGHT, **other}.get(k, 'a')}".replace(" ", ""))))


def whole(name, cards):
    """A team as a new install makes it: the skills and hooks of the kit stand in the code folder."""
    t = Finish(name, cards, code=True)
    here = Path(__file__).resolve().parent.parent
    shutil.copytree(next(p for p in (here / "dev/.claude", here / "code/.claude") if (p / "hooks/guard.sh").is_file()), t.code / ".claude", dirs_exist_ok=True)
    return t


def exam():
    """The exam after a change of model, skill or rule."""
    t = Finish("exam", [("01", "none", "1")])
    t.t("setting coordinator --key agents.definition --value must")
    case("12: a role that took no exam owes it", "exam: it took no exam yet" in t.due("builder-1"), t.due("builder-1"))
    out = t.do("exam", "builder-1")
    case("12: a question whose facts give no answer is among them, and no answer is told", "unknown: the facts do not say it" in out and "right" not in out, out)
    out = t.do("exam", "builder-1", "--answer", "K1=c")
    case("12: each question gets an answer", "REFUSED" in out and "Without one: K2" in out, out)
    out = pass_exam(t, "builder-1", K1="a")
    case("12: a guess where the facts say nothing is wrong", "6 of 7 right" in out and "Passed" in out, out)
    t.do("model", "builder-1", "--seen", "another-model")
    case("12: another model owes it again", "its model changed" in t.due("builder-1"), t.due("builder-1"))
    out = pass_exam(t, "builder-1", K1="a", K2="a")
    case("12: worse than before: the change is not used", "5 of 7 right, 6 before. NOT PASSED" in out and "its last exam has 5 of 7" in t.due("builder-1"), out)
    out = pass_exam(t, "builder-1")
    case("12: as good or better: it is", "7 of 7 right" in out and "exam:" not in t.due("builder-1"), out)
    pass_exam(t, "coordinator")
    t.do("lesson", "coordinator", "--task", "01", "--text", "a new page has a title that says what it shows", "--check", "none: a machine cannot read it", "--scope", "role:builder", "--as", "text", "--why-text", "a machine cannot read it")
    case("12: a new rule for this kind of role asks for it again", "its rules changed" in t.due("builder-1"), t.due("builder-1"))
    case("12: ... and not of another kind", "rules changed" not in t.due("reviewer-1"))
    pass_exam(t, "builder-1")
    out = t.do("exam", "coordinator", "--add", "Which folder holds the prices of the shop?", "--options", "a=src/price;b=docs", "--right", "a", "--for", "builder")
    case("12: a project adds a question of its own, and no record holds its answer in words", "Question P1" in out and "P1 Which folder" in t.do("exam", "builder-1") and '"right"' not in (t.at / "questions/P1.json").read_text(), out)
    case("12: only the coordinator does", "REFUSED" in t.do("exam", "builder-1", "--add", "Which folder holds the prices now?", "--options", "a=x;b=y", "--right", "a", "--for", "builder"))
    for _ in range(3):
        pass_exam(t, "builder-1", K1="a", K2="a", K3="b")
    case("12: nobody guesses for ever", "tried 3 times" in pass_exam(t, "builder-1"))


def sure():
    """Expected, happened, how sure, on which facts; and the score."""
    t = whole("sure", [("01", "none", "1"), ("02", "none", "1"), ("03", "none", "1"), ("04", "none", "1")])
    t.t("setting coordinator --key schedule_build --value 3")
    work = t.commit({"src/t01/a.py": "a = 1\n", "src/t02/a.py": "a = 1\n", "src/t03/a.py": "a = 1\n"})
    begin(t, "01", "builder-1")
    out = report(t, "01", "builder-1", work, "--dry-run")
    case("10: without the setting a hand-over needs none of it", "REFUSED" not in out, out)
    t.t("setting coordinator --key agents.definition --value must")
    for role in ("builder-1", "reviewer-1"):
        pass_exam(t, role)
    case("11: the builder owes its expectation", "expect: write down what will come out of task 01" in t.due("builder-1"), t.due("builder-1"))
    told = lambda sure="certain", facts="A1", happened="as expected": ("--sure", sure, "--facts", facts, "--not-seen", "a slow network", "--would-change", "an empty list", "--happened", happened)
    out = report(t, "01", "builder-1", work)
    case("10: a report that does not say how sure it is is refused, and what lacks is named", "REFUSED" in out and "--sure, --facts" in out, out)
    out = report(t, "01", "builder-1", work, *told())
    case("11: ... and one without an expectation from before the work", "REFUSED" in out and "Nothing was written down before the work" in out, out)
    t.do("expect", "builder-1", "01", "--text", "the page lists both orders in the test")
    out = report(t, "01", "builder-1", work, *told(facts="A1,src/t01/none.py"))
    case("3: a fact that is not there is refused", "REFUSED" in out and "nothing here is called src/t01/none.py" in out, out)
    out = report(t, "01", "builder-1", work, *told(facts=f"A1,src/t01/a.py,{work[:10]}"))
    note = next(m["knows"] for m in t.sent(task="01", type="handover") if m.get("knows"))
    case("10: a point, a file of the commit and a commit are facts, and the record holds all of it", "REFUSED" not in out and note["sure"] == "certain" and note["expected"].startswith("the page lists") and note["happened"] == "as expected", out)
    last = max((t.at / "reflections").glob("*.json"), key=lambda p: p.name)
    case("11: the reflection holds what was expected beside what happened", json.loads(last.read_text())["expected"].startswith("the page lists"), last.read_text())
    t.t("route coordinator --all")

    def verdict(task, result, *more):
        t.do("expect", "reviewer-1", task, "--text", "the command prints its line, seen by my run")
        t.do("verify", "reviewer-1", task, "--id", "A1", "--passes", "yes" if result == "PASS" else "no", "--evidence", "ran it and saw it", "--commit", work)
        return t.do("finish", "reviewer-1", "--task", task, "--result", result, "--subject", "the verdict is here", "--well", "ran", "--ref", f"commit={work}", "--body", "V", *(["--defect", "acceptance: point A1 prints nothing"] if result != "PASS" else []), *more)

    out = verdict("01", "PASS", *told("unknown"))
    case("10: a PASS that is not sure is no PASS", "REFUSED" in out and "unknown is a good answer" in out, out)
    verdict("01", "NOT PASS", *told())
    for task in ("02", "03"):
        t.t("setting coordinator --key agents.definition --value note")
        begin(t, task, "builder-1")
        t.t("setting coordinator --key agents.definition --value must")
        t.do("expect", "builder-1", task, "--text", "the page lists both orders in the test")
        report(t, task, "builder-1", work, *told())
        t.t("route coordinator --all")
        case(f"10: before three wrong ones nobody is told ({task})", "SURE AND WRONG" not in t.due("coordinator"))
        verdict(task, "NOT PASS", *told())
    owed = t.due("coordinator")
    case("10: certain and wrong three times: the coordinator tells the owner", "SURE AND WRONG: builder-1 said certain and was wrong in 3 of its last 3" in owed, owed)
    t.t("setting coordinator --key agents.definition --value note")
    t.t("setting coordinator --key schedule_build --value 9")
    out = t.t("plan --next")
    case("10: ... and the tool gives it one task at a time, whatever the limit of the project is", "it gets 1 at a time" in out, out)
    out = t.do("definition", "builder-1")
    case("10: the score is there to be read", "certain and right 0 of 3" in out, out)


def late():
    """Written down before the work, or after it: compared to the second, also where the minute changes in between."""
    t = whole("late", [("01", "none", "1")])
    begin(t, "01", "builder-1")
    card = t.read("tasks/01.json")
    case("the start of a task holds its second", abs(card["begun"]["second"] - time.time()) < 60 and card["begun"]["at"].endswith("UTC"), card["begun"])
    minute = int(time.time()) // 60 * 60 - 600
    stamp = lambda at, form: time.strftime(form, time.gmtime(at))

    def asked(start, commit, wrote, second=True):
        t.git("commit", "-q", "--allow-empty", "-m", f"work at {commit}", env={"GIT_COMMITTER_DATE": f"{minute + commit} +0000"})
        now = {**card, "begun": {"by": "builder-1", "at": stamp(minute + start, "%Y-%m-%d %H:%M UTC"), **({"second": minute + start} if second else {})}}
        was = {"id": stamp(minute + wrote, "%Y%m%dT%H%M%SZ") + "-builder-1-aaaa", "role": "builder-1", "time": stamp(minute + wrote, "%Y-%m-%d %H:%M UTC")}
        out = subprocess.run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, {str(t.at)!r}); import team, team_sure; print(team_sure.too_late({was!r}, {now!r}, {t.git('rev-parse', 'HEAD')!r}))"], cwd=t.code, capture_output=True, text=True)
        t.git("reset", "-q", "--hard", "HEAD~1")
        return (out.stdout + out.stderr).strip()
    for name, want, got in (
            ("a commit from before the start, and the minute changes before the expectation: not late", "False", asked(40, 30, 61)),
            ("a commit after the start and the expectation after it, all in one minute: late", "True", asked(10, 20, 30)),
            ("the expectation before the first commit, in one minute: not late", "False", asked(10, 20, 15)),
            ("a start that an older version wrote, with a commit of that minute: nobody can tell, so not late", "False", asked(10, 30, 70, second=False)),
            ("... and with a commit of the next minute before the expectation: late", "True", asked(10, 70, 90, second=False))):
        case(f"11: {name}", got == want, got)


CASES = {"late": late, "agent": agent, "sure": sure, "exam": exam, "deadline": deadline, "proof": proof, "change": change, "author": author, "train": train, "long": long_task, "silence": silence, "needs": needs, "release": release, "writers": lists, "interface": interface, "faces": faces}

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
