#!/usr/bin/env python3
"""A project that finished many tasks: a view may not ask git, or read all records, once more for each of them.

Two projects are made, one with three times as many finished tasks as the other: real merges in git, a server, a main branch that is far behind, runs on two
places, messages. Each view runs on both, and what is counted is its work: the calls of git, which have to be as many in both, and the steps of the
program, which may grow with the number of tasks and not with its square. No time is measured, so a slow computer changes nothing.

Usage: test_size.py [finished tasks of the small one]     (default 40). Its folders are its own and are removed. It ends with "N cases, M failed"."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_outside  # noqa: E402
COUNT = """import cProfile, io, pstats, runpy, subprocess, sys
sys.path.insert(0, ".")
sys.argv, asked, run = ["team.py", *sys.argv[1:]], [], subprocess.run
subprocess.run = lambda words, *a, **k: (asked.append(words) if words[0] == "git" else None, run(words, *a, **k))[1]
seen = cProfile.Profile()
seen.enable()
code = 0
try:
    runpy.run_path("team.py", run_name="__main__")
except SystemExit as end:
    code = end.code if isinstance(end.code, int) else 1 if end.code else 0
seen.disable()
print("COUNTED", len(asked), pstats.Stats(seen, stream=io.StringIO()).total_calls, code)
"""
STAMP, AT = "2026-01-02 00:00 UTC", "20260102T000000.000000Z"
VIEWS = (["brief", "coordinator"], ["cycle"], ["due", "coordinator"], ["board"], ["doctor", "coordinator"], ["brief", "builder-1"], ["next"])


def git(at, *words, text=None):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-C", str(at), *words], input=text, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode().strip()


def history(many):
    """What git reads at once: for each task a commit with a file and a test, and its merge. The main branch stands after the first tenth."""
    out = [b"commit refs/heads/dev\nmark :1\ncommitter t <t@example.com> 1767225600 +0000\ndata 4\nbase\nM 100644 inline README.md\ndata 2\na\n\n"]
    for n in range(1, many + 1):
        test = f"def test_{n}():\n    assert {n}\n"
        body = f"M 100644 inline src/f{n}\ndata {len(str(n))}\n{n}\nM 100644 inline tests/test_{n}.py\ndata {len(test)}\n{test}\n"
        head = f"committer t <t@example.com> {1767225600 + n * 60} +0000\ndata 1\nx\n"
        out.append(f"commit refs/heads/work\nmark :{2 * n}\n{head}from :{2 * n - 1}\n{body}\n".encode())
        out.append(f"commit refs/heads/dev\nmark :{2 * n + 1}\n{head}from :{2 * n - 1}\nmerge :{2 * n}\n{body}\n".encode())
    return b"".join(out) + f"reset refs/heads/main\nfrom :{2 * (many // 10) + 1}\n\n".encode()


def make(home, many):
    """A project with so many finished tasks: the code with its server, and the state folder beside it as every role has it."""
    code, state = home / "code", home / "state"
    code.mkdir(parents=True)
    git(home, "init", "-q", "--bare", "server.git")
    git(code, "init", "-q", "-b", "start")
    git(code, "fast-import", "--quiet", f"--export-marks={home}/marks", text=history(many))
    git(code, "checkout", "-q", "dev")
    git(code, "remote", "add", "origin", str(home / "server.git"))
    git(code, "push", "-q", "origin", "dev", "main")
    name = dict(line.split() for line in open(home / "marks"))
    tree = lambda commit: git(code, "rev-parse", commit + "^{tree}")
    git(code, "worktree", "add", "-q", "--detach", str(state))
    git(state, "checkout", "-q", "--orphan", "team-state")
    git(state, "rm", "-rqf", ".")
    for path in [*HERE.glob("team*.py"), *HERE.glob("*.sh"), HERE / ".gitignore", HERE / ".gitattributes"]:
        shutil.copy(path, state)
    put = lambda where, record: ((state / where).parent.mkdir(exist_ok=True), (state / where).write_text(json.dumps(record)))
    roles = ["builder-1", "reviewer-1", "product-manager", "release-docs"]
    put("config.json", {"host": "local", "tracker": "none", "roles": {r: {"model": "sonnet"} for r in roles}, "merge": {"dev": "dev", "main": "main"}, "main_after": "task",
                        "checks": {"quick": {"a": "true"}, "full": {"b": "true", "c": "true"}, "places": ["Linux", "Darwin"]}})
    for r in ["coordinator", *roles]:
        put(f"status/{r}.json", {"role": r, "task": "none", "step": "none", "doing": "working", "next": "the next step", "blocked": "none", "needs_coordinator": "no", "updated": STAMP})
    for n in range(1, many + 1):
        task, head, made = f"T{n:04}", name[f":{2 * n}"], name[f":{2 * n + 1}"]
        put(f"tasks/{task}.json", {"task": task, "title": f"Title {n}", "status": "Done", "step": "8 Select next", "held_by": "coordinator", "next": "none", "blocked": "none", "goal": f"thing {n} works",
                                   "needs": [], "holds": [f"src/f{n}"], "uses": [], "lane": "1", "updated": STAMP, "reviewer": "reviewer-1", "builder": "builder-1", "rules": 3})
        put(f"acceptance/{task}.json", {"task": task, "criteria": [{"id": "A1", "text": f"thing {n} prints its result", "check": "run it", "passes": True, "evidence": "ran", "checked_by": "reviewer-1", "commit": head}]})
        for seq, (who, to, kind, more) in enumerate((("coordinator", "builder-1", "assign", {}), ("builder-1", "reviewer-1", "handover", {"result": "done", "refs": {"commit": head}, "body": "R"}),
                                                     ("reviewer-1", "coordinator", "handover", {"result": "PASS", "refs": {"commit": head}, "body": "V"}), ("coordinator", "builder-1", "info", {}))):
            one = f"20260102T00{n // 60 % 60:02}{n % 60:02}Z-{who}-{n * 8 + seq:04x}"
            put(f"messages/{one}.json", {"id": one, "time": STAMP, "from": who, "to": to, "type": kind, "task": task, "step": "", "result": "", "subject": f"message {seq}", "body": "", "refs": {},
                                         "reply_to": "", "need": "", "tried": "", "needs_reply": False, "seq": seq + 1, **more})
            put(f"acks/{one}--{to}.json", {"message": one, "role": to, "time": STAMP, "by": "ack"})
        put(f"landed/{task}--dev.json", {"task": task, "branch": "dev", "pr": None, "commit": made, "owner_said": "", "by": "coordinator", "time": STAMP, "at": AT, "head": head, "checked": "repository",
                                         "tree": tree(made), "run_on": made, "run_tree": tree(made), "ran_nowhere": [f"tests/test_{n}.py::test_{n}"] if n % 5 == 0 else []})
        put(f"checked/{task}--coordinator--{made[:12]}.json", {"task": task, "commit": made, "tree": tree(made), "result": "pass", "command": "full", "minutes": 1, "by": "coordinator", "time": STAMP, "at": n,
                                                               "run": f"r{n}", "place": "Linux x86_64, root", "skipped": []})
    (state / ".role").write_text("coordinator\n")
    git(state, "add", "-A")
    git(state, "commit", "-qm", "records")
    git(state, "push", "-q", "origin", "HEAD:team-state")
    return state


def counted(state, words):
    """(the calls of git, the steps of the program, what it printed) of one view; the first run fills what this computer keeps, the second one is counted."""
    for _ in range(2):
        out = subprocess.run([sys.executable, "-c", COUNT, *words], cwd=state, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8").stdout
    found = re.search(r"^COUNTED (\d+) (\d+) (\d+)$", out, re.M)
    return (int(found[1]), int(found[2]), out) if found and "Traceback" not in out else (None, None, out)


def main():
    test_outside.block()
    many, home, bad, cases = int(sys.argv[1]) if len(sys.argv) > 1 else 40, Path(tempfile.mkdtemp(prefix="tmp.", dir=os.environ.get("TMPDIR") or None)), 0, 0
    os.environ.update(KIT_GATE_DIR=str(home / "gate"), KIT_GATE_FREE_MB="999999")
    try:
        small, large = make(home / "small", many), make(home / "large", 3 * many)
        for words in VIEWS:
            (asked, steps, said), (asked3, steps3, said3) = counted(small, words), counted(large, words)
            cases += 1
            good = steps and steps3 and asked3 <= asked + 2 and steps3 <= 3.5 * steps
            bad += not good
            print(f"{'ok   ' if good else 'FAIL '} team.py {' '.join(words)}: {many} finished tasks: {asked} calls of git, {steps} steps; {3 * many}: {asked3}, {steps3}" + ("" if steps and steps3 else "\n" + (said if not steps else said3)[-900:]))
        cases += 1
        held = re.search(r"task T\d+ does not go to the main branch yet: .*more reasons", counted(large, ["brief", "coordinator"])[2])
        bad += not held
        print(f"{'ok   ' if held else 'FAIL '} the work was looked at: what holds each task back is said")
    finally:
        os.chdir("/")
        shutil.rmtree(home, ignore_errors=True)   # made by this very run
    print(f"{cases} cases, {bad} failed")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
