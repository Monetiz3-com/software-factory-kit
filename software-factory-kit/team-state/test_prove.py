#!/usr/bin/env python3
"""Tests of team_prove.py on real projects in a temporary folder: git, checks.sh and gate.sh run as they do for a role.
Usage: python3 test_prove.py [word ...]     the cases whose name holds one of the words; without a word all of them
       python3 test_prove.py --faults       take each rule out of a copy of team_prove.py and see that its cases go red (minutes)
Nothing here is judged by a clock: a case waits for what has to happen, and gives up only after a minute."""
import ast
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
signal.signal(signal.SIGINT, signal.default_int_handler)   # a shell starts what runs in the background deaf to Ctrl-C, and what is started here would inherit that
sys.path.insert(0, str(HERE))
import test_outside  # noqa: E402
UNIT = [sys.executable, "-m", "unittest", "-v", "tests.test_calc"]
DRIVE = """import argparse, json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
from team_core import Refused
import team_prove
a = {"root": None, "commit": None, "chosen_by": None, "fault": [], "red_on": None, "point": "A1", **json.loads(sys.argv[2])}
try:
    sys.exit(team_prove.cmd_prove(argparse.Namespace(**a)) or 0)
except Refused as why:
    sys.exit(f"REFUSED {why}")
"""
CALC = "def small(n):\n    return n < 10\n\n\n# apart\n# apart\n# apart\n# apart\ndef double(n):\n    return n + n\n"
TEST = "import unittest\nfrom src.calc import small\n\n\nclass T(unittest.TestCase):\n    def test_small(self):\n        self.assertEqual([small(9), small(10)], [True, False])\n"
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def sh(*words, cwd=None, **more):
    return subprocess.run([str(w) for w in words], cwd=str(cwd) if cwd else None, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, check=True, **more).stdout.strip()


def until(what, why):
    end = time.time() + 60
    while time.time() < end:
        if what():
            return
        time.sleep(0.05)
    raise AssertionError(f"did not happen in a minute: {why}")


def runs(pid):
    """True while this program runs; one that ended and that nobody collected (Z) does not."""
    said = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
    return bool(said) and not said.startswith("Z")


class Project:
    def __init__(self, where, module, **checks):
        self.top, self.state, self.code = where, where / "state", where / "code"
        self.state.mkdir(parents=True)
        for p in [*HERE.glob("team*.py"), HERE / "checks.sh", HERE / "gate.sh", HERE / "limits.sh"]:
            shutil.copy(str(p), str(self.state))
        shutil.copy(str(module), str(self.state))
        self.settings(**checks)
        self.write(self.state / "tasks/01.json", json.dumps({"task": "01", "title": "One", "status": "In progress", "step": "3 Report", "held_by": "builder-1", "builder": "builder-1", "reviewer": "reviewer-1"}))
        self.write(self.state / "listchecks/01--reviewer-1--faults-x.json", json.dumps({"task": "01", "kind": "faults", "by": "reviewer-1", "faults": ["ten counts as small"], "time": "2026-01-01 10:00"}))
        self.write(self.state / "acceptance/01.json", json.dumps({"task": "01", "criteria": [{"id": "A1", "text": "small is under ten"}]}))
        sh("git", "init", "-q", self.code)
        sh("git", "-C", self.code, "symbolic-ref", "HEAD", "refs/heads/dev")
        for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            sh("git", "-C", self.code, "config", key, value)
        self.write(self.code / ".claude/x", "")
        self.write(self.code / ".gitignore", "__pycache__/\n*.log\n")
        self.write(self.code / "src/__init__.py", "")
        self.write(self.code / "tests/__init__.py", "")
        self.write(self.code / "src/calc.py", CALC.replace("n < 10", "n <= 10"))   # the defect
        self.write(self.code / "tests/test_calc.py", TEST.replace("[small(9), small(10)], [True, False]", "small(9), True"))   # does not see it
        self.write(self.code / "tests/helper_old.py", "")
        self.old = self.commit("old")
        os.unlink(str(self.code / "tests/helper_old.py"))
        self.write(self.code / "src/calc.py", CALC)
        self.write(self.code / "tests/test_calc.py", TEST)
        self.new = self.commit("repaired")
        self.report("builder-1", self.new)

    def settings(self, **checks):
        self.write(self.state / "config.json", json.dumps({"checks": {"light": 4, **checks}}))

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def commit(self, text):
        sh("git", "-C", self.code, "add", "-A")
        sh("git", "-C", self.code, "commit", "-q", "-m", text)
        return sh("git", "-C", self.code, "rev-parse", "HEAD")

    def report(self, role, commit):
        n = len(list((self.state / "messages").glob("*"))) + 1
        self.write(self.state / f"messages/{n}.json", json.dumps({"id": str(n), "from": role, "to": "reviewer-1", "type": "handover", "task": "01", "seq": n, "refs": {"commit": commit}}))

    def patch(self, name, was, new, path="src/calc.py", *flags):
        """A patch as a role makes it: change the code, git diff, put it back."""
        file = self.code / path
        before = file.read_text()
        assert was in before
        file.write_text(before.replace(was, new))
        text = subprocess.run(["git", "-C", str(self.code), "diff", *flags], stdout=subprocess.PIPE, check=True).stdout
        file.write_text(before)
        (self.top / name).write_bytes(text)
        return str(self.top / name)

    def start(self, role="reviewer-1", command=UNIT, env=None, **a):
        env = {**{k: v for k, v in os.environ.items() if k not in ("KIT_GATE_HELD", "TEAM_ROLE", "TMPDIR")}, "KIT_GATE_DIR": str(self.top / "gate"), "KIT_GATE_FREE_MB": "999999",
               "KIT_CHECKS_LOAD": "0.5", "KIT_GATE_PROCS": "4", "PROVE_TOP": str(self.top), **(env or {})}
        words = {"role": role, "task": "01", "words": command, **a}
        return subprocess.Popen([sys.executable, "-c", DRIVE, str(self.state), json.dumps(words)], cwd=str(self.code), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, start_new_session=True)

    def prove(self, *args, **a):
        p = self.start(*args, **a)
        out = p.communicate()[0]
        assert f'File "{self.state}' not in out, out   # the tool itself never ends with a traceback
        if not a.get("left"):
            self.nothing_left(out)
        return p.returncode, out

    def nothing_left(self, out=""):
        assert not list((self.top / "copies").glob("*")), f"a copy is left: {out}"
        assert not list((self.state / ".copies").glob("*")), f"a mark is left: {out}"
        assert len(sh("git", "-C", self.code, "worktree", "list").splitlines()) == 1, "git still knows a copy"
        assert not sh("git", "-C", self.code, "status", "--porcelain"), "the folder the role works in changed"
        assert not [p for p in (self.top / "gate").glob("*") if p.name.startswith(("place-", "wait-"))], "a place of the queue is still taken"

    def records(self):
        return sorted((json.loads(p.read_text()) for p in (self.state / "proofs").glob("*.json")), key=lambda r: r["at"])

    def refused(self, *words, **a):
        """A run that must be refused with these words and record nothing."""
        code, out = self.prove(**a)
        assert code == 1 and "REFUSED" in out, (code, out)
        assert all(w in out for w in words), (words, out)
        assert not self.records(), out
        return out


def equal(a, b):
    assert a == b, f"{a!r} is not {b!r}"


@case
def caught(new):
    p = new()
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")])   # as long as before: a stale build would hide it
    equal(code, 0)
    r = p.records()[0]
    equal([r["result"], r["role"], r["task"], r["point"], r["commit"], r["kind"], r["files"], r["repeats"], r["command"]], ["caught", "reviewer-1", "01", "A1", p.new, "fault", ["src/calc.py"], "", UNIT])
    equal([r["tree"], r["clean"]["code"], bool(r["faulty"]["code"]), len(r["digest"])], [sh("git", "-C", p.code, "rev-parse", "HEAD^{tree}"), 0, True, 64])
    assert "+    return n > 10" in r["patch"] and "test_small" in r["faulty"]["last"] and r["failed"][0].startswith("test_small (") and "Failed: test_small" in out, (r, out)
    assert (p.state / f"proofs/{r['id']}.json").exists() and str(p.top / "copies") not in r["faulty"]["last"], r


@case
def survived(new):
    p = new()
    code, out = p.prove(fault=[p.patch("f", "n + n", "n * 3")])
    assert code == 1 and "SURVIVED" in out and "--survivors" in out, out
    equal([r["result"] for r in p.records()], ["survived"])


@case
def nothing_planted(new):
    p = new()
    empty = p.write(p.top / "empty", "")
    p.refused("NOT A PROOF: nothing was planted", "git diff", fault=[str(empty)])
    same = p.write(p.top / "same", "diff --git a/src/calc.py b/src/calc.py\n--- a/src/calc.py\n+++ b/src/calc.py\n@@ -1,3 +1,3 @@\n def small(n):\n-    return n < 10\n+    return n < 10\n \n")
    p.refused("NOT A PROOF: nothing was planted", "changes no file", fault=[str(same)])
    p.refused("REFUSED NOT A PROOF: nothing was planted: the patch f does not fit", fault=[p.patch("f", "n < 10", "n > 10")], commit=p.old)
    p.refused("is no patch file", fault=[str(p.top / "missing")])


@case
def test_file(new):
    p = new()
    p.refused("nothing was planted", "tests/test_calc.py, which is a test", fault=[p.patch("t", "True, False", "True, True", "tests/test_calc.py")])
    both = p.write(p.top / "both", Path(p.patch("f", "n < 10", "n > 10")).read_text() + Path(p.patch("t", "True, False", "True, True", "tests/test_calc.py")).read_text())
    p.refused("nothing was planted", "which is a test", "git diff -- . ':(exclude)tests/test_calc.py'", fault=[str(both)])


@case
def red_control(new):
    p = new()
    f = p.patch("f", "n < 10", "n > 10")
    p.refused("NOT A PROOF: the run without the fault is not green", "exit code 1", "checks.prepare", fault=[f], command=["sh", "-c", "echo broken; exit 1"])
    p.refused("NOT A PROOF: the run without the fault is not green", "exit code 127", fault=[f], command=["no-such-program"])


@case
def no_test_ran(new):
    p = new()
    f = p.patch("f", "n < 10", "n > 10")
    p.refused("not green", "no test ran", fault=[f], command=["sh", "-c", "echo 'Ran 0 tests in 0.000s'; echo OK"])
    code, out = p.prove(fault=[f], command=["sh", "-c", f"echo 'ok pkg/a 0.1s [no tests to run]'; echo 'ok pkg/b 0.1s'; ! grep -q '>' src/calc.py || {{ echo '--- FAIL: TestSmall (0.0s)'; exit 1; }}; echo '--- PASS: TestSmall (0.0s)'"])
    equal((code, len(p.records())), (0, 1))


HANG = 'if grep -q ">" src/calc.py; then sleep 300 & echo $! $$ > "$PROVE_TOP/pids.new"; mv "$PROVE_TOP/pids.new" "$PROVE_TOP/pids"; wait; fi; echo PASS small'


def in_the_middle(p, **a):
    run = p.start(fault=[p.patch("g", "n + n", "n * 3"), p.patch("f", "n < 10", "n > 10")], command=["bash", "-c", HANG], **a)   # the first fault has its result by then
    until((p.top / "pids").exists, "the run with the fault")
    pids = (p.top / "pids").read_text().split()
    assert len(list((p.top / "copies").glob("*"))) == 1 and all(runs(x) for x in pids), pids
    return run, pids


def stopped_by(new, word):
    p = new()
    run, pids = in_the_middle(p)
    os.kill(run.pid, word)
    try:
        out = run.communicate(timeout=60)[0]
    except subprocess.TimeoutExpired:
        run.kill()
        raise AssertionError("a minute after the request to end it still runs")
    assert run.returncode == 1 and "REFUSED The proof was stopped" in out, out
    equal(p.records(), [])
    until(lambda: not any(runs(x) for x in pids), "the end of the programs of the test")
    p.nothing_left(out)


@case
def killed_in_the_middle(new):
    stopped_by(new, signal.SIGTERM)


@case
def ctrl_c_in_the_middle(new):
    stopped_by(new, signal.SIGINT)


@case
def killed_hard(new):
    """SIGKILL leaves a program no last word: the next proof of the role ends what is left, and it alone."""
    p = new()
    run, pids = in_the_middle(p)
    run.kill()
    run.wait()   # not its output: what it started still holds that
    assert any(runs(x) for x in pids), "there is nothing left to end"
    equal(p.records(), [])
    said = sh(sys.executable, "-B", "-c", "import sys; sys.path.insert(0, sys.argv[1]); from team_copies import say_end; say_end('reviewer-1', ['01'])", p.state, cwd=p.code)
    assert "COPY KEPT" in said and list((p.top / "copies").glob("*")), said   # a hand-over names the copy and goes on
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")])   # asks itself that no copy is left
    equal((code, len(p.records())), (0, 1))
    until(lambda: not any(runs(x) for x in pids), "the end of the programs of the test")


@case
def beside_another(new):
    """The copy of a proof that runs now is no left one, and a copy of the role's own work is never touched."""
    p = new()
    own = p.top / "copies/01-9"
    own.parent.mkdir()
    sh("git", "-C", p.code, "worktree", "add", "-q", "--detach", own, p.new)
    p.write(p.state / ".copies/01-9.json", json.dumps({"role": "reviewer-1", "task": "01", "path": str(own), "purpose": "review", "commit": p.new, "made": "x", "repository": str(p.code / ".git")}))
    p.write(own / "mine", "work")
    q = p.start(fault=[p.patch("f", "n < 10", "n > 10")], command=["bash", "-c", HANG])
    until((p.top / "pids").exists, "the first proof")
    code, out = p.prove(fault=[p.patch("f2", "n < 10", "n == 1")], left=True)
    assert code == 0 and "another proof of reviewer-1 runs now" in out, out
    equal(len(list((p.top / "copies").glob("*"))), 2)
    assert all(runs(x) for x in (p.top / "pids").read_text().split()), "the other proof was ended"
    os.kill(q.pid, signal.SIGTERM)
    q.communicate()
    equal([x.name for x in (p.top / "copies").glob("*")], ["01-9"])
    equal((own / "mine").read_text(), "work")


@case
def same_patch(new):
    p = new()
    f = p.patch("f", "n < 10", "n > 10")
    equal(p.prove("builder-1", fault=[f], chosen_by="reviewer-1")[0], 0)
    again = p.patch("again", "n < 10", "n > 10", "src/calc.py", "-U1")   # written anew: other text, the same fault
    assert Path(f).read_text() != Path(again).read_text()
    code, out = p.prove(fault=[again])
    first, second = p.records()
    equal([first["repeats"], first["chosen_by"], second["repeats"], second["digest"] == first["digest"]], ["", "reviewer-1", first["id"], True])
    assert "REPEATED: builder-1 planted the same fault" in out and "does not count" in out, out
    p.write(p.code / "src/calc.py", "# a line above\n" + CALC.replace("# apart", "# far apart", 1))
    p.report("builder-1", p.commit("the same line at another place"))
    p.prove(fault=[p.patch("moved", "n < 10", "n > 10")])
    equal(p.records()[-1]["repeats"], first["id"])
    code, out = p.prove(fault=[p.patch("own", "n < 10", "n < 12")])
    equal([p.records()[-1]["repeats"], "REPEATED" in out], ["", False])


@case
def repair(new):
    p = new()
    code, out = p.prove("builder-1", red_on=p.old)
    r = p.records()[0]
    equal([code, r["result"], r["kind"], r["red_on"], r["commit"], r["patch"], sorted(r["files"])], [0, "caught", "repair", p.old, p.new, "", ["tests/helper_old.py", "tests/test_calc.py"]])
    code, out = p.prove("builder-1", red_on=p.old, command=["sh", "-c", "test ! -e tests/helper_old.py && echo PASS gone"])   # a test the commit took away is not there either
    equal((code, p.records()[-1]["result"]), (1, "survived"))


@case
def repair_that_proves_nothing(new):
    p = new()
    p.write(p.code / "tests/test_calc.py", TEST.replace("[small(9), small(10)], [True, False]", "small(9), True"))
    weak = p.commit("the repair without a test that sees it")
    code, out = p.prove("builder-1", red_on=p.old, commit=weak)
    assert code == 1 and "green on the older commit too" in out, out
    equal([r["result"] for r in p.records()], ["survived"])
    shutil.rmtree(str(p.state / "proofs"))
    p.refused("only tests change", red_on=p.new, commit=weak)
    p.refused("is not older", red_on=weak, commit=p.new)
    p.refused("not in", red_on="abcdef1234", commit=p.new)


@case
def time_limit(new):
    p = new(time_limit_seconds=2)
    out = p.refused("NOT A RESULT", "time limit", "It is not recorded", fault=[p.patch("f", "n < 10", "n > 10")], command=["bash", "-c", HANG])
    until(lambda: not any(runs(x) for x in (p.top / "pids").read_text().split()), "the end of the programs of the test")
    p.refused("the run without the fault: it reached the time limit", fault=[p.patch("f", "n < 10", "n > 10")], command=["sleep", "300"])


@case
def quick_on_a_busy_computer(new):
    p = new()
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")], env={"KIT_CHECKS_LOAD": "4.004"})
    assert not code and "CAUGHT" in out and [r["result"] for r in p.records()] == ["caught"], out


@case
def no_result(new):
    p = new()
    f = p.patch("f", "n < 10", "n > 10")
    busy = 'if grep -q ">" src/calc.py; then %s; fi; echo PASS small'
    p.refused("NOT A RESULT", "overloaded computer", "checks.sh queue", fault=[f], command=["sh", "-c", busy % "echo 'FAIL small: timed out after 5 s'; exit 1"], env={"KIT_CHECKS_LOAD": "9"})
    slow = new(slow_fraction=0.001)
    slow.refused("NOT A RESULT", "overloaded computer", fault=[slow.patch("f", "n < 10", "n > 10")], command=["sh", "-c", busy % "sleep 3; echo 'FAIL small'; exit 1"], env={"KIT_CHECKS_LOAD": "9"})
    p.refused("NOT A RESULT", "disk was full", fault=[f], env={"KIT_ROOM_MB": "3"})
    speaks = new()
    code, out = speaks.prove(fault=[speaks.patch("f", "n < 10", "n > 10")], command=["sh", "-c", busy % "echo 'FAIL small'; echo 'expected: No space left on device'; exit 1"])
    assert not code and "CAUGHT" in out, out   # a test of a full disk prints these words, and there is room
    p.refused("NOT A RESULT", "disk was full or under its floor", fault=[f], env={"KIT_GATE_FREE_MB": "1"})
    p.refused("NOT A RESULT", "ended from outside", fault=[f], command=["bash", "-c", busy % "kill -9 $$"])


@case
def leaves_the_copy(new):
    p = new()
    form = "diff --git a/{0} b/{0}\nnew file mode 100644\n--- /dev/null\n+++ b/{0}\n@@ -0,0 +1 @@\n+out\n"
    for name in ("../../out", "src/../../../out", ".git/hooks/x"):
        p.refused("leaves the copy", fault=[str(p.write(p.top / "f", form.format(name)))])
    p.refused("leaves the copy", fault=[str(p.write(p.top / "f", f"--- /dev/null\n+++ {p.top}/out\n@@ -0,0 +1 @@\n+out\n"))])
    link = "diff --git a/src/l b/src/l\nnew file mode 120000\n--- /dev/null\n+++ b/src/l\n@@ -0,0 +1 @@\n+%s\n\\ No newline at end of file\n" % p.top
    p.refused("leaves the copy", "a link", fault=[str(p.write(p.top / "f", link))])
    p.refused("nothing was planted", fault=[str(p.write(p.top / "f", link + form.format("src/l/out")))])
    assert not (p.top / "out").exists() and not (p.top.parent / "out").exists()


@case
def failed_names(new):
    p = new(fails_probe="sed -n 's/^FAIL: //p' \"$1\"", passes_probe="sed -n 's/ \\.\\.\\. ok$//p' \"$1\"")
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")])
    assert code == 0 and p.records()[0]["failed"][0].startswith("test_small") and "Failed: test_small" in out, (out, p.records())
    shutil.rmtree(str(p.state / "proofs"))
    p.refused("names no failed test", "broke the build", fault=[p.patch("f", "return n < 10", "return n <")])
    p.refused("not green", "hides its failures", fault=[p.patch("f", "n < 10", "n > 10")], command=["sh", "-c", "echo 'FAIL: test_x'"])


@case
def never_ran(new):
    """Without checks.fails_probe: a fault that only breaks the build is none, whatever runner says so, also when it exits red."""
    p = new()
    p.refused("no failed test", "broke the build", fault=[p.patch("f", "return n < 10", "return n <")])
    shell = "sh -n run.sh 2>/dev/null || { echo 'collected 0 items / 1 error'; echo 'no tests ran in 0.01s'; exit 2; }; . ./run.sh; echo 'PASS one'"
    p.write(p.code / "run.sh", "ok=1\n")
    p.report("builder-1", p.commit("a script"))
    p.refused("no failed test", "broke the build", fault=[p.patch("g", "ok=1", "if (((", path="run.sh")], command=["sh", "-c", shell])


@case
def cannot_tell(new):
    """A tool that names no passed test: refused at the run without the fault, with what to do; with the two commands the same run counts."""
    p = new()
    quiet = ["sh", "-c", "grep -q 'n < 10' src/calc.py || { echo 'small is wrong'; exit 1; }; echo 'small is right'"]
    p.refused("NOT A PROOF", "names none of the tests that passed", "PASS <name>", "--key checks.passes_probe", fault=[p.patch("f", "n < 10", "n > 10")], command=quiet)
    p.refused("NOT A PROOF", "python3 -m unittest -v", fault=[p.patch("f", "n < 10", "n > 10")], command=[w for w in UNIT if w != "-v"])
    p.settings(fails_probe="sed -n 's/ is wrong//p' \"$1\"", passes_probe="sed -n 's/ is right//p' \"$1\"")
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")], command=quiet)
    equal((code, p.records()[0]["failed"], p.records()[0]["passed"]), (0, ["small"], 1))


@case
def failed_but_no_test(new):
    """What a build tool or a message calls FAILED is no test: only a name counts that the same command passed without the fault."""
    for said in ("FAILED: CMakeFiles/calc.dir/calc.o", "FAILED: Build did NOT complete successfully", "FAIL could not compile", "FAIL: src/calc", "not ok 1 - build", "FAILED build::step"):
        p = new()
        p.refused("NOT A RESULT", "is no test that passed without the fault", fault=[p.patch("f", "n < 10", "n > 10")],
                  command=["sh", "-c", "grep -q 'n < 10' src/calc.py || { echo \"$1\"; exit 1; }; echo 'PASS small'", "x", said])
        equal(p.records(), [])


@case
def the_code_prints(new):
    """What the code under test prints or logs stands between the name of a test and its result: the test is named all the same, and what it says itself is no result."""
    p = new()
    for n, line in enumerate(('print("got", n)', 'import logging; logging.warning("got %s", n)', 'import sys; sys.stderr.write("no end of line")', 'import warnings; warnings.warn("old")', 'print("ok\\nFAIL: small")')):
        p.write(p.code / "src/calc.py", CALC.replace("    return n < 10", f"    {line}\n    return n < 10"))
        p.report("builder-1", p.commit(f"says it {n}"))
        code, out = p.prove(fault=[p.patch(f"f{n}", "n < 10", "n <= 10")])
        assert "CAUGHT" in out and code == 0, (line, out)
    import team_ran
    for tool, text, names in (("pytest -v -s", "tests/test_a.py::test_a got 1\nPASSED [ 50%]\ntests/test_a.py::test_b got 1\nFAILED [100%]\n=========== 1 failed, 1 passed in 0.1s ===========", ["tests/test_a.py::test_a"]),
                              ("cargo test -- --nocapture", "test a::one ... got 1\nok\ntest a::two ... got 1\nFAILED\ntest result: FAILED. 1 passed; 1 failed", ["a::one"]),
                              ("go test -v", "=== RUN   TestOne\ngot 1--- PASS: TestOne (0.00s)\n=== RUN   TestTwo\ngot 1--- FAIL: TestTwo (0.00s)", ["TestOne"]),
                              ("unittest", "test_a (tests.T.test_a) ... skipped 'ok'\ntest_b (tests.T.test_b) ... ok\nexpected failure\ntest_c (tests.T.test_c) ... ok", [])):
        equal((tool, team_ran.names_in(text, passed=True)), (tool, names))
    said = team_ran.unnamed(["python3", "-m", "unittest", "-v"], None)
    assert "checks.passes_probe" in said and "The test tool can do it" not in said, said


RUNS = (   # (the test tool, what it prints when one test failed, the names, what it prints when nothing could be built or read, what it prints when all passed)
    ("pytest", "FAILED tests/test_a.py::test_small[9] - assert 1 == 2\n1 failed, 3 passed", ["tests/test_a.py::test_small[9]"], "ERROR tests/test_a.py - SyntaxError\n___ ERROR collecting tests/test_a.py ___\n1 error in 0.1s",
     "PASSED tests/test_a.py::test_small[9]\n4 passed"),
    ("unittest", "FAIL: test_small (tests.test_a.T)\nERROR: test_big (tests.test_a.T.test_big)\nRan 2 tests", ["test_small (tests.test_a.T)", "test_big (tests.test_a.T.test_big)"],
     "ERROR: tests.test_a (unittest.loader._FailedTest.tests.test_a)\nERROR: test_a (unittest.loader._FailedTest)\nRan 1 test in 0.0s\nFAILED (errors=1)",
     "test_small (tests.test_a.T) ... ok\ntest_big (tests.test_a.T.test_big)\nA longer word on it ... ok\nRan 2 tests\nOK"),
    ("go", "--- FAIL: TestSmall (0.00s)\n    --- FAIL: TestSmall/nine (0.00s)\nFAIL\nFAIL\texample.com/a\t0.01s", ["TestSmall", "TestSmall/nine"], "./a.go:3:1: syntax error\nFAIL\texample.com/a [build failed]",
     "--- PASS: TestSmall (0.00s)\n    --- PASS: TestSmall/nine (0.00s)\nPASS\nok  \texample.com/a\t0.01s"),
    ("cargo", "test calc::small ... FAILED\ntest result: FAILED. 0 passed; 1 failed", ["calc::small"], "error[E0425]: cannot find value\nerror: could not compile `a` due to 1 previous error",
     "test calc::small ... ok\ntest result: ok. 1 passed"),
    ("jest", "FAIL src/a.test.js\n  ● calc › small is under ten\n    ✕ small is under ten (3 ms)", ["calc › small is under ten", "small is under ten"], "FAIL src/a.test.js\n  ● Test suite failed to run\n    SyntaxError",
     "PASS src/a.test.js\n  calc\n    ✓ small is under ten (3 ms)"),
    ("vitest", " FAIL  src/a.test.ts > calc > small\n   × calc > small 4ms", ["calc > small", "src/a.test.ts > calc > small"], " FAIL  src/a.test.ts [ src/a.test.ts ]\nError: Failed to parse",
     " ✓ src/a.test.ts > calc > small 4ms"),
    ("mocha", "  3 passing (5ms)\n  1 failing\n\n  1) calc small:", ["calc small:"], "SyntaxError: Unexpected token\n    at wrapSafe",
     "  calc\n    ✓ calc small:\n\n  4 passing (5ms)"),
    ("node --test", "✖ small is under ten (0.4ms)\n✖ failing tests:", ["small is under ten"], "✖ tests/a.test.js (30ms)\nSyntaxError: Unexpected token",
     "✔ small is under ten (0.4ms)\nℹ tests 1"),
    ("TAP", "ok 1 - a\nnot ok 2 - small\nnot ok 3 - later # TODO", ["small"], "Bail out!",
     "ok 1 - a\nok 2 - small\nok 3 - later # TODO"),
    ("the JVM", "[ERROR] com.x.CalcTest.small  Time elapsed: 0.1 s  <<< FAILURE!\nCalcTest > small() FAILED", ["com.x.CalcTest.small", "CalcTest > small()"], "> Task :compileJava FAILED\n[ERROR] COMPILATION ERROR :",
     "[INFO] Tests run: 1, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.1 s -- in com.x.CalcTest\nCalcTest > small() PASSED"),
    ("rspec", "rspec ./spec/a_spec.rb:12 # calc small", ["./spec/a_spec.rb:12 # calc small"], "An error occurred while loading ./spec/a_spec.rb.\n0 examples, 0 failures, 1 error occurred",
     "\ncalc\n  small\n\n1 example, 0 failures"),
    ("phpunit", "There was 1 failure:\n1) Tests\\CalcTest::testSmall", ["Tests\\CalcTest::testSmall"], "PHP Parse error: syntax error",
     "Test 'Tests\\CalcTest::testSmall' started\nTest 'Tests\\CalcTest::testSmall' ended\nOK (1 test, 1 assertion)"),
    ("dotnet", "  Failed Calc.Tests.Small [12 ms]", ["Calc.Tests.Small"], "error CS1002: ; expected\nBuild FAILED.",
     "  Passed Calc.Tests.Small [12 ms]"),
    ("a script", "ok    one\nFAIL  small is under ten", ["small is under ten"], "run.sh: line 3: syntax error",
     "ok    one\nPASS  small is under ten"))


@case
def names_of_the_usual_tools(new):
    import team_ran
    for tool, red, names, broken, green in RUNS:
        before = team_ran.names_in(green, passed=True)
        equal((tool, sorted(team_ran.proved(1, red, None, before)[1])), (tool, sorted(names)))
        equal((tool, team_ran.proved(2, broken, None, before)[0]), (tool, team_ran.NEVER))
        equal((tool, team_ran.proved(1, red, None, ["another test"])[0]), (tool, team_ran.NEVER))
    equal(team_ran.proved(2, "boom", None, ["small"])[0], team_ran.NEVER)
    equal(team_ran.names_in("ok  \texample.com/a\t0.01s\nok  \texample.com/b\t(cached)\nOK (3 tests)", passed=True), [])
    equal(team_ran.proved(0, "FAIL is a word of a green run", None)[0], team_ran.PASSED)


NAMED = (   # (a file of the project, what it holds, the names of its tests)
    ("tests/test_a.py", "class T:\n    def test_small(self): pass\n    async def test_big(self): pass\ndef helper(): pass\n", ["test_small", "test_big"]),
    ("src/a.test.ts", "describe('calc', () => { it('is small', () => {}); test.each([1])(`x`, f); test(\"it's big\", f) })", ["is small", "it's big"]),
    ("a_test.go", "func TestSmall(t *testing.T) {}\nfunc helper() {}\n", ["TestSmall"]), ("tests/a.rs", "#[tokio::test]\nasync fn small() {}\n#[test]\n#[ignore]\nfn big() {}\nfn other() {}", ["small", "big"]),
    ("src/test/ATest.java", "@Test\n  public void small() {}\n  @Test void big() {}\n  void other() {}", ["small", "big"]), ("spec/a_spec.rb", "it 'is small' do\nend\ndef test_big\nend", ["is small", "test_big"]),
    ("tests/ATest.php", "public function testSmall() {}", ["testSmall"]), ("tests/A.cs", "[Fact]\npublic void Small() {}\npublic void Other() {}", ["Small"]), ("tests/a.bats", "@test \"is small\" {\n}", ["is small"]),
    ("tests/check_all.sh", "grep -q x src", None), ("tests/data.json", "{}", []), ("tests/helper.py", "x = 1\n", []), ("tests/empty.sh", " \n", []))


@case
def names_of_tests(new):
    """The inventory of a commit: the names in the test files, and those of the project's own command where it names one."""
    import team_tests
    for path, text, names in NAMED:
        equal((path, team_tests.names_of(path, text)), (path, [path] if names is None else [f"{path}::{n}" for n in names]))
    p = new(full={"all": "true"}, list_probe="sed -n 's/^    def /T./p' tests/test_*.py")
    ask = "import sys; sys.path.insert(0, sys.argv[1]); import team_tests as t; print(sorted(t.inventory(*sys.argv[2:4])), t.gone(*sys.argv[2:]))"
    p.write(p.code / "tests/test_calc.py", TEST.replace("test_small", "test_other"))
    said = sh(sys.executable, "-B", "-c", ask, p.state, p.code, p.new, p.commit("another name"))
    equal(said, "['T.test_small(self):'] ('T.test_small(self):',)")


@case
def made_ready(new):
    """What checks.prepare brings and git does not ignore is there in the run with the fault too: else its loss would look like a catch."""
    p = new(prepare='ln -s "$KIT_CODE/.claude" deps; echo changed >> src/__init__.py')
    code, out = p.prove(fault=[p.patch("f", "n + n", "n * 3")], command=["sh", "-c", "test -e deps/x && test ! -s src/__init__.py && test ! -e left && echo x > left && echo PASS made"])
    assert "SURVIVED" in out and "They are put back" in out, out
    p.settings(prepare="echo no network; exit 3")
    shutil.rmtree(str(p.state / "proofs"))
    p.refused("could not be made ready", "exit code 3", "no network", fault=[p.patch("f", "n < 10", "n > 10")])


@case
def one_state(new):
    """Both runs start from one state: a file that git ignores and that the run before left is gone."""
    p = new()
    green_the_second_time = ["sh", "-c", "grep -q 'n > 10' src/calc.py && test ! -e seen.log && echo 'FAIL: small' && exit 1; echo x > seen.log; echo 'PASS: small'"]
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")], command=green_the_second_time)
    equal((code, p.records()[0]["result"]), (0, "caught"))


@case
def secrets(new):
    p, key = new(), "pass" + "word = 'abc12345x'"
    p.refused("looks like it holds a key", fault=[p.patch("f", "return n < 10", f"{key}\n    return n > 10")])
    p.refused("the command looks like it holds a key", fault=[p.patch("h", "n < 10", "n > 10")], command=["sh", "-c", f"echo {key}"])
    code, out = p.prove(fault=[p.patch("g", "n < 10", "n > 10")], command=["sh", "-c", 'echo "$SAID"; ! grep -q "n > 10" src/calc.py || { echo "FAIL: small"; exit 1; }; echo "PASS: small"'], env={"SAID": key})
    equal((code, "abc12345x" in out, "abc12345x" in json.dumps(p.records())), (0, False, False))
    assert "looks like a key" in p.records()[0]["faulty"]["last"], out


@case
def dry_run(new):
    p = new()
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")], dry=True, command=["sh", "-c", 'echo ran > "$PROVE_TOP/ran"'])
    assert code == 0 and "src/calc.py" in out and p.new in out and "Nothing was run" in out, out
    equal((p.records(), (p.top / "ran").exists()), ([], False))


@case
def built_in_the_same_second(new):
    """A build tool that compares whole seconds builds again after the fault was planted."""
    p = new()
    build = "import os, sys, time; s, b = 'src/calc.py', os.environ['PROVE_TOP'] + '/built'\nif not os.path.exists(b) or int(os.stat(s).st_mtime) > int(os.stat(b).st_mtime): time.sleep(1.02 - time.time() % 1); open(b, 'w').write(open(s).read())\n\nif '>' in open(b).read(): sys.exit('FAIL: small')\nprint('PASS: small')"
    code, out = p.prove(fault=[p.patch("f", "n < 10", "n > 10")], command=[sys.executable, "-c", build])
    equal((code, p.records()[0]["result"]), (0, "caught"))


@case
def fault_taken_away(new):
    p = new()
    p.refused("NOT A RESULT", "the command itself changed src/calc.py", fault=[p.patch("f", "n < 10", "n > 10")], command=["sh", "-c", "git checkout -q HEAD -- src/calc.py; echo PASS x"])


@case
def server_left_running(new):
    """What a run leaves in the background ends with it, so that it cannot answer the next run."""
    p = new()
    p.prove(fault=[p.patch("f", "n + n", "n * 3")], command=["bash", "-c", '[ ! -e "$PROVE_TOP/first" ] || ! kill -0 "$(cat "$PROVE_TOP/first")" || exit 1; cd /; sleep 300 & echo $! > "$PROVE_TOP/first"; echo PASS x'])
    equal([r["result"] for r in p.records()], ["survived"])
    until(lambda: not runs((p.top / "first").read_text().strip()), "the end of the server")


@case
def branch_stays(new):
    """A command that stands on a branch of the project afterwards does not take that branch along."""
    p = new()
    sh("git", "-C", p.code, "branch", "side", p.old)
    p.prove(fault=[p.patch("f", "n < 10", "n > 10")], command=["bash", "-c", "grep -q '>' src/calc.py || git checkout -q side; echo PASS x"])
    equal(sh("git", "-C", p.code, "rev-parse", "side"), p.old)


@case
def several_faults(new):
    p = new()
    one, two = p.patch("f", "n < 10", "n > 10"), p.patch("g", "n + n", "n * 3")
    code, out = p.prove(fault=[one, two], command=["sh", "-c", 'echo x >> "$PROVE_TOP/runs"; exec "$@"', "x", *UNIT])
    equal([code, [r["result"] for r in p.records()], (p.top / "runs").read_text().count("x")], [1, ["caught", "survived"], 3])   # one clean run for both
    shutil.rmtree(str(p.state / "proofs"))
    p.refused("plant the same fault", fault=[one, p.patch("h", "n < 10", "n > 10", "src/calc.py", "-U1")])


@case
def wrong_use(new):
    p = new()
    f = p.patch("f", "n < 10", "n > 10")
    p.refused("no point A7", "A1", fault=[f], point="A7")
    p.refused("--fault <patch file> | --red-on", fault=[f], red_on=p.old)
    p.refused("--fault <patch file> | --red-on", fault=[f], command=[])
    p.refused("--chosen-by", role="builder-1", fault=[f])
    p.refused("--chosen-by", role="builder-1", fault=[f], chosen_by="builder-1")
    p.refused("nobody named none for task 01. Named by: reviewer-1", role="builder-1", fault=[f], chosen_by="nobody")
    p.refused("the folder you work in", fault=[f], command=["sh", f"{p.code}/tests/run.sh"])
    p.refused("hexadecimal", fault=[f], commit="--force")
    shutil.rmtree(str(p.state / "messages"))
    p.refused("no reported commit", "--commit", fault=[f])


@case
def which_commit(new):
    """Any other role proves the reported commit; the builder the one it stands on."""
    p = new()
    p.write(p.code / "src/more.py", "")
    later = p.commit("not reported yet")
    f = p.patch("f", "n < 10", "n > 10")
    p.prove(fault=[f])
    p.prove("builder-1", fault=[f], chosen_by="reviewer-1")
    equal([r["commit"] for r in p.records()], [p.new, later])
    read = "import sys; sys.path.insert(0, sys.argv[1]); import team_prove as t; print([r['role'] for r in t.proofs_of('01')], t.proofs_of('02'), len(t.proofs_of()))"
    equal(sh(sys.executable, "-B", "-c", read, p.state), "['reviewer-1', 'builder-1'] [] 2")


@case
def other_bytes(new):
    """A patch that is no UTF-8 is kept whole, and the record can be read."""
    p = new()
    (p.code / "src/calc.py").write_bytes(b"# -*- coding: latin-1 -*-\n# \xe9\n" + CALC.encode())
    p.report("builder-1", p.commit("latin"))
    (p.code / "src/calc.py").write_bytes(b"# -*- coding: latin-1 -*-\n# \xe9\n" + CALC.replace("n < 10", "n > 10").encode())
    (p.top / "f").write_bytes(subprocess.run(["git", "-C", str(p.code), "diff"], stdout=subprocess.PIPE, check=True).stdout)
    sh("git", "-C", p.code, "checkout", "-q", "--", ".")
    equal(p.prove(fault=[str(p.top / "f")])[0], 0)
    import base64
    equal(base64.b64decode(p.records()[0]["patch_base64"]), (p.top / "f").read_bytes())


def counted(p, commit, role="reviewer-1"):
    """How many proofs of this role count on this commit, asked as a hand-over asks it."""
    code = ("import sys, json; sys.path.insert(0, sys.argv[1]); from team_stand import proofs\n"
            "print(len(proofs(json.load(open(sys.argv[1] + '/tasks/01.json')), sys.argv[2], sys.argv[3])[0]))")
    return int(subprocess.run([sys.executable, "-B", "-c", code, str(p.state), role, commit], cwd=str(p.code), stdout=subprocess.PIPE, check=True, universal_newlines=True).stdout)


@case
def counts_on_later_work(new):
    """A proof counts on a later commit while the files of its fault and of its test are the same, and no longer."""
    p = new()
    p.prove(fault=[p.patch("f", "n < 10", "n > 10")])
    p.write(p.code / "README.md", "words")
    words = p.commit("a word more")
    equal([counted(p, p.new), counted(p, words), counted(p, p.old)], [1, 1, 0])
    p.write(p.code / "tests/test_calc.py", TEST + "\n# another line\n")
    equal(counted(p, p.commit("the test changed")), 0)


@case
def fault_of_the_list(new):
    """A fault that a point of the acceptance list names counts as named, by the role that wrote the list, never for that role itself."""
    p = new()
    os.unlink(str(p.state / "listchecks/01--reviewer-1--faults-x.json"))
    f = p.patch("f", "n < 10", "n > 10")
    p.refused("named by another role", role="builder-1", fault=[f], chosen_by="product-manager")
    p.write(p.state / "acceptance/01.json", json.dumps({"task": "01", "by": "product-manager", "criteria": [{"id": "A1", "text": "small is under ten", "fault": "ten counts as small"}]}))
    code, out = p.prove(role="builder-1", fault=[f], chosen_by="product-manager")
    equal([code, [r["chosen_by"] for r in p.records()]], [0, ["product-manager"]])


@case
def stopped_by_the_installation(new):
    """A fault that the product's own installation refuses is caught, and the record says by what; without the setting it is no result."""
    p = new(install_words="^INSTALL REFUSED")
    f = p.patch("f", "n < 10", "n > 10")
    run = ["sh", "-c", 'grep -q "n < 10" src/calc.py || { echo "INSTALL REFUSED: a rule of the installation is broken"; exit 3; }; exec "$@"', "x", *UNIT]
    code, out = p.prove(fault=[f], command=run)
    equal([code, [r["result"] for r in p.records()]], [0, ["caught"]])
    assert "INSTALL REFUSED" in p.records()[0]["failed"][0], p.records()[0]["failed"]
    p.settings()
    shutil.rmtree(str(p.state / "proofs"))
    p.refused("NOT A PROOF", fault=[f], command=run)


@case
def newer_than_the_report(new):
    """The folder stands on newer work than the report: the tool asks which commit is meant, and guesses neither."""
    p = new()
    sh("git", "-C", p.code, "checkout", "-q", "-b", "work")
    p.write(p.code / "README.md", "words")
    head = p.commit("newer")
    f = p.patch("f", "n < 10", "n > 10")
    p.refused("Say which one", head[:12], fault=[f])
    p.prove(fault=[f], commit=head)
    equal([r["commit"] for r in p.records()], [head])


@case
def the_code_itself(new):
    text = MODULE.read_text()
    assert len(text.splitlines()) < 400, len(text.splitlines())
    tree = ast.parse(text)
    used = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module.startswith(("team", "import_"))}
    assert used <= {"team_core", "team_settings", "team_programs", "team_copies", "team_only", "team_checks", "team_roles", "team_evid", "team_joined", "team_project", "team_ran", "team_room", "team_stand", "team_short"}, used
    silent = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler) and not any(isinstance(x, (ast.Raise, ast.Call)) for b in n.body for x in ast.walk(b))]
    equal(silent, [])
    kinds = {n.args[0].values[0].value.split("/")[0] for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("dump", "put", "append") and isinstance(n.args[0], ast.JoinedStr)}
    equal(kinds, {"proofs"})


MODULE = HERE / "team_prove.py"


def play(fn, top, module):
    """"" when the case is green, else what went wrong."""
    made = []

    def new(**checks):
        made.append(Project(top / fn.__name__ / str(len(made)), module, **checks))
        return made[-1]
    try:
        fn(new)
        return ""
    except Exception as why:   # a case that cannot read what it got has failed
        return f"{type(why).__name__}: {str(why)[:900]}"


# (the rule that is taken out, the text in team_prove.py, what stands there instead, the case that has to go red)
FAULTS = [
    ("the clean run has to be green", "        if said != PASSED:", "        if said == NEVER:", "red_control"),
    ("a clean run in which no test ran", "        if said != PASSED:", "        if one['code']:", "no_test_ran"),
    ("a run that hides its failures", "        if said != PASSED:", "        if one['code'] or said == NEVER:", "failed_names"),
    ("a patch that changes no file", "if tests or not files:", "if tests:", "nothing_planted"),
    ("a patch that does not fit", 'raise Refused(f"{none} does not fit', 'print(f"{none} does not fit', "nothing_planted"),
    ("a patch on a test file", "if tests or not files:", "if not files:", "test_file"),
    ("a path that leaves the copy", "        if out:\n", "        if False:\n", "leaves_the_copy"),
    ("a patch that makes a link", "        if links:\n", "        if False:\n", "leaves_the_copy"),
    ("green with the fault is survived", 'PASSED: "survived"', 'PASSED: "caught"', "survived"),
    ("the exit code says that something survived", 'return int(any(one["result"] != "caught" for *_, one in found))', "return 0", "survived"),
    ("the copy ends", "            copy.end()\n", "", "caught"),
    ("a request to end is taken", "        if not held:\n            raise Stopped()", "        pass", "killed_in_the_middle"),
    ("a stopped run ends its programs", "            p.terminate()", "            p.kill()", "killed_in_the_middle"),
    ("what a run left running ends", "            self.end_group()", "            pass", "server_left_running"),
    ("the copy of a killed proof is swept", "                    Copy(mark).end()", "                    pass", "killed_hard"),
    ("only a copy that nobody works in is swept", "        fcntl.flock(lock, fcntl.LOCK_EX)\n", "", "beside_another"),
    ("only copies of proofs are swept", 'if m.get("purpose") == PURPOSE', "", "beside_another"),
    ("the same fault of another role is named", 'r["digest"] == p["digest"] and r["role"] != a.role', "False", "same_patch"),
    ("the digest is that of the fault, not of the text", 'if x and not x.startswith((b"index ", b" "))', "if x", "same_patch"),
    ("green on the older commit is no proof", "clean, self.faulty_run(words, files, clean))]", 'clean, {**self.faulty_run(words, files, clean), "result": "caught"})]', "repair_that_proves_nothing"),
    ("the tests of the commit are put on the older one", "        for f in tests:   #", "        for f in []:   #", "repair"),
    ("a repair changes the product", "        if not product:\n", "        if False:\n", "repair_that_proves_nothing"),
    ("the older commit is older", "if old == self.commit or self.git(", "if False and self.git(", "repair_that_proves_nothing"),
    ("the time limit is no result", "if word and word.group(3):", "if False:", "time_limit"),
    ("an overloaded computer is no result", "elif number and busy > procs and near_limit(", "elif False and near_limit(", "no_result"),
    ("the load alone throws no quick result away", "elif number and busy > procs and near_limit(", "elif number and busy > procs or False and near_limit(", "quick_on_a_busy_computer"),
    ("a full disk is no result", 'number and room.full:', 'False:', "no_result"),
    ("a run ended from outside is no result", "elif number in (130, 137, 143):", "elif False:", "no_result"),
    ("a red run without a failed test is no result", "said == NEVER", "False", "never_ran"),
    ("a failed name counts only when it passed before", 'one["failed"], clean["passed"])', 'one["failed"], proved(1, one["text"], one["failed"], ())[1] or __import__("team_ran").names_in(one["text"]))', "failed_but_no_test"),
    ("a clean run names its tests", '        if not one["passed"]:', "        if False:", "cannot_tell"),
    ("the copy is made ready", "        if command:\n", "        if False:\n", "made_ready"),
    ("the copy is made ready again for the run with the fault", '"-ffdx")\n        self.prepare()', '"-ffdx")\n        None if (self.notes / "prove.out").exists() else self.prepare()', "made_ready"),
    ("what a run left beside the files goes", '        self.git("clean", "-q", "-ffdx")\n', "", "made_ready"),
    ("what git ignores goes too", '"-ffdx"', '"-ffd"', "one_state"),
    ("no secret in a patch", "    if secret:", "    if False:", "secrets"),
    ("no secret in the lines that are kept", 'SECRET_TEXT.sub("(looks like a key or a password)", ', '(lambda s: s)(', "secrets"),
    ("a dry run runs nothing", '    if getattr(a, "dry", False):', "    if False:", "dry_run"),
    ("what is tested is the commit", '                self.git("checkout", "-q", "--", ".")', "                pass", "made_ready"),
    ("the clock shows another second", "        time.sleep(1.05 - time.time() % 1)\n", "", "built_in_the_same_second"),
    ("the fault is still there after the run", "if gone and not", "if False and not", "fault_taken_away"),
    ("no branch is moved", 'self.git("checkout", "-q", "--force", "--detach", commit)\n        self.git("clean"', 'self.git("reset", "-q", "--hard", commit)\n        self.git("clean"', "branch_stays"),
    ("each fault once", 'if len({p["digest"] for p in plan}) < len(plan):', "if False:", "several_faults"),
    ("the point is on the list", "if a.point not in points:", "if False:", "wrong_use"),
    ("the builder does not choose its own faults", "if a.fault and a.role == builder and", "if False and", "wrong_use"),
    ("the command reads the copy", "if code and any(", "if False and any(", "wrong_use"),
    ("a patch that is no UTF-8 is kept whole", "if patch.encode() == p[\"patch\"]", "if True", "other_bytes"),
    ("the builder proves the commit it stands on", "if a.role == builder and code else", "if False else", "which_commit"),
]


def main():
    words = [w for w in sys.argv[1:] if not w.startswith("--")]
    top, began, bad = Path(tempfile.mkdtemp(prefix="tmp.")).resolve(), time.time(), 0
    by = {fn.__name__: fn for fn in CASES}
    try:
        with ThreadPoolExecutor(3) as pool:
            if "--faults" in sys.argv:
                jobs = []
                for i, (rule, was, new, name) in enumerate(f for f in FAULTS if not words or any(w in f[0] or w in f[3] for w in words)):
                    module = next((m for m in (MODULE, HERE / "team_programs.py") if was in m.read_text()), MODULE)   # the runner, or what it takes from the programs of a role
                    text = module.read_text()
                    assert text.count(was) == 1, f"{rule}: the text to take out is there {text.count(was)} times"
                    (top / str(i)).mkdir()
                    (top / str(i) / module.name).write_text(text.replace(was, new))
                    jobs.append((rule, name, pool.submit(play, by[name], top / str(i), top / str(i) / module.name)))
                for rule, name, job in jobs:
                    said = " ".join(job.result().split())
                    bad += not said
                    print(f"{'red  ' if said else 'GREEN'} without the rule '{rule}': {name}{': ' + said[:170] if said else ''}", flush=True)
                print(f"\n{len(jobs)} rules taken out, {bad} not seen, {time.time() - began:.0f}s.")
            else:
                jobs = [(fn.__name__, pool.submit(play, fn, top, MODULE)) for fn in CASES if not words or any(w in fn.__name__ for w in words)]
                for name, job in jobs:
                    bad += bool(job.result())
                    print(f"FAIL  {name}: {job.result()}" if job.result() else f"ok    {name}", flush=True)
                print(f"\n{len(jobs)} cases, {bad} failed, {time.time() - began:.0f}s.")
    finally:
        shutil.rmtree(str(top), ignore_errors=True)
    sys.exit(bool(bad))


if __name__ == "__main__":
    test_outside.block()
    main()
