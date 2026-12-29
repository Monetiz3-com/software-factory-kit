"""A proof is a run the tool makes, not a number a role types. team.py prove takes a copy of the commit, runs the test there
without the fault, plants the fault, runs the same test again and records what the exit codes said (proofs/). With --red-on the
tests of the commit are put on an older commit that has the defect: red there and green here is the proof of a repair.
The copy ends with the command, also when it is stopped half way; then nothing is recorded. This module alone writes proofs/."""
import argparse
import base64
import contextlib
import fcntl
import hashlib
import io
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from team_checks import probe, proofs_of
from team_copies import cmd_copy, folder, marked
from team_core import ROOT, UNDO, Refused, card_of, dump, load, new_id, now, put, typed
from team_evid import builder_of, reported
from team_room import Room
from team_only import OWN, CannotTell, forget, programs_in, take_away
from team_ran import FAILED, NEVER, NOBODY, PASSED, Unseen, near_limit, stopped_by, passed_in, proved, unnamed
from team_joined import one_commit
from team_programs import STOP, Stopped, asks, indexes, session_of
from team_project import SECRET_TEXT
from team_roles import code_folder, commit_id
from team_stand import chosen_faults
from team_settings import no_tests, settings
from team_short import shorten

PURPOSE = "proof"   # of the mark of a copy: one that a killed run left behind is known by it
MOST = 100000   # bytes of a patch: its text is kept in the record, which every role gets
KEPT = ("code", "seconds", "load", "processors")   # what a record holds of each run
AGAIN = "Nothing was recorded. "
# The run notes the number of its session, and the command that of its group, so that all they started can be ended. The output of the command goes to a file of its own.
OUTER = 'echo $$ > "$1/prove.session"; : > "$1/prove.group"; : > "$1/prove.out"; shift; exec bash "$@"'
INNER = 'ps -o pgid= -p $$ > "$1/prove.group"; exec > "$1/prove.out" 2>&1; shift; exec "$@"'


def surroundings(**more):
    """The environment without what a caller set for git: that names another folder than the copy."""
    return {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **more}


def names(out):
    return [os.fsdecode(x) for x in out.split(b"\0") if x]


class Copy:
    """A working copy of one commit for one proof, made and marked by team_copies. What the tool notes about a run lies in git's own
    folder of the copy, outside the files of the project, and goes with it."""
    def __init__(self, mark, code=None):
        self.mark, self.path, self.code, self.commit = mark, Path(mark["path"]).resolve(), code, mark["commit"]
        said = self.git("rev-parse", "--absolute-git-dir", must=False).stdout if self.path.is_dir() else b""
        self.notes = Path(os.fsdecode(said).strip() or "/none")

    def git(self, *args, given=None, must=True):
        """What git answers, in bytes, with the tool's own settings and not those of the user."""
        done = subprocess.run(["git", "-C", str(self.path), *OWN, "-c", "apply.ignoreWhitespace=no", *args], input=given,
                              stdin=subprocess.DEVNULL if given is None else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=surroundings(GIT_LITERAL_PATHSPECS="1"))
        if must and done.returncode:
            raise Refused(f"git {args[0]} failed in the copy ({done.stderr.decode('utf-8', 'replace').strip()[-300:]}). {AGAIN}Repair that, then run it again")
        return done

    def full_id(self, name, kind="commit"):
        return self.git("rev-parse", "-q", "--verify", f"{name}^{{{kind}}}", must=False).stdout.decode().strip()

    def noted(self, name):
        """A number that was noted about the last run, or 0."""
        text = (self.notes / name).read_text().strip() if (self.notes / name).exists() else ""
        return int(text) if text.isdigit() and int(text) > 1 else 0

    def end_group(self):
        """End what the last run left running, with its group."""
        group, until = self.noted("prove.group"), time.time() + 5
        while group and asks(group, signal.SIGKILL) and time.time() < until:
            time.sleep(0.05)

    def end_programs(self):
        """End every program of the last run that still works in the copy: one is of that run when it is in its session. A number is
        used again by the system, so both have to be true. Another program is named and left alone."""
        session = self.noted("prove.session")
        for word, until in ((signal.SIGTERM, time.time() + 5), (signal.SIGKILL, time.time() + 7)):
            ours = [p for p in programs_in(self.path) if session and session_of(p) == session]
            for p in ours:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(p, word)
            while any(session_of(p) == session for p in ours) and time.time() < until:
                time.sleep(0.1)
        left = [p for p in programs_in(self.path) if not indexes(p)]
        if left:
            print(f"NOTE a program that the tool did not start, or that left its session, works in {self.path} (process {', '.join(map(str, left[:3]))}). Look at it, and stop it by hand")

    def end(self):
        """Nothing in this copy is anybody's work, so it goes with the fault and all that the test left there."""
        path, home, mark, why = self.path, self.mark["repository"], ROOT / f".copies/{self.mark['name']}.json", ""
        if Path(self.mark["path"]).is_symlink() or path.parent != folder().resolve() or path.name != self.mark["name"]:
            return print(f"COPY KEPT {self.mark['path']}: its mark names a path outside {folder()}, so nothing there is touched. Look at it, then remove {typed(mark)}")
        try:
            self.end_programs() if path.exists() else None
        except CannotTell as reason:
            print(f"NOTE {reason}")
        try:
            for _ in range(5):   # a program that is ending may still write a file
                why = take_away(path, [], home) if path.exists() else ""
                if not path.exists():
                    forget(home, path)
                    return mark.unlink()
                time.sleep(0.2)
        except CannotTell as reason:
            why = str(reason)
        print(f"COPY KEPT {path}: {why}. The next proof of this role tries again")

    def run(self, words):
        """Run a command in the top folder of the copy, in a light place of the queue, by checks.sh and its rules. Gives the exit code, the
        failed tests (None: no probe names them), the last lines, and `void`: why the run is no result, or ""."""
        out, began, void = self.notes / "prove.out", time.time(), ""
        STOP.held = True
        p = subprocess.Popen(["bash", "-c", OUTER, "prove", str(self.notes), str(ROOT / "checks.sh"), "run", "--light", "--", "bash", "-c", INNER, "prove", str(self.notes), *words], cwd=str(self.path),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, env=surroundings(PWD=str(self.path), KIT_CODE=str(self.code or "")), start_new_session=True)
        try:
            STOP.let()
            with Room(self.path) as room:
                answer = p.communicate()[0].decode("utf-8", "replace")
        finally:
            STOP.held = True
            p.terminate()   # nothing when it ended by itself; else checks.sh ends the command with all it started, and gives its place back
            p.wait()
            self.end_group()   # a server that the test left running would answer the next run with the code of this one
        STOP.let()   # a request that came meanwhile
        text = out.read_bytes().decode("utf-8", "replace")
        last = SECRET_TEXT.sub("(looks like a key or a password)", "\n".join(x[:300] for x in [x for x in re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text).replace(str(self.path), ".").splitlines() if x.strip()][-12:]))
        word = re.search(r"(?m)^(?:RUN ended with exit code (\d+) after waiting (\d+)s|(TIME LIMIT)|(NOT A RESULT))", answer)
        if not word and p.returncode != 5:
            raise Refused(f"checks.sh did not run the command (exit code {p.returncode}; what it said stands above). {AGAIN}Repair that, then run it again")
        number, waited = (int(word.group(1)), int(word.group(2))) if word and word.group(1) else (p.returncode, 0)
        procs = os.environ.get("KIT_GATE_PROCS", "")   # the load and the processors as checks.sh reads them
        busy, procs = float(os.environ.get("KIT_CHECKS_LOAD") or os.getloadavg()[0]), int(procs) if procs.isdigit() and int(procs) else os.cpu_count() or 1
        if word and word.group(3):
            void = "it reached the time limit, and a run that hangs cannot be told from a slow computer. Name a shorter test, or give the checks more time (setting checks.time_limit_seconds)"
        elif not word or word.group(4) or number and room.full:
            void = "the disk was full or under its floor. Make room (team.py copies <role> --remove-ended)"
        elif number in (130, 137, 143):
            void = f"it was ended from outside (exit code {number}): somebody stopped it, or the memory was short. Look which"
        elif number and busy > procs and near_limit(settings(), probe(settings(), "limit_probe", self.path), time.time() - began - waited, text):
            void = f"it was red at load {busy:g} on {procs} processors, and a failure on an overloaded computer says nothing. Wait until the others are done (../state/checks.sh queue)"
        failed = probe(settings(), "fails_probe", self.path, str(out), KIT_RUN_OUTPUT=str(out)) if not void else None
        passed = probe(settings(), "passes_probe", self.path, str(out), KIT_RUN_OUTPUT=str(out)) if not void and not number else None
        return {"code": number, "void": void, "failed": failed, "passed": passed, "last": last, "text": text,
                "seconds": max(0, round(time.time() - began - waited)), "load": busy, "processors": procs}

    def prepare(self):
        """Make the copy ready to run by the project's own command (checks.prepare)."""
        command = str((settings().get("checks") or {}).get("prepare") or "").strip()
        if command:
            done = self.run(["bash", "-c", command])
            if done["void"] or done["code"]:
                raise Refused(f"NOT A PROOF: the copy could not be made ready to run: checks.prepare: {done['void'] or 'exit code ' + str(done['code'])}. {AGAIN}"
                              f"Try that command in a copy (team.py copy); the coordinator changes it (setting checks.prepare). Its last lines:\n{done['last']}")
            if self.git("diff", "--quiet", must=False).returncode:
                print("NOTE checks.prepare changed files of the commit. They are put back: what is tested is the commit")
                self.git("checkout", "-q", "--", ".")

    def back_to(self, commit):
        """The files of this commit and nothing else, so that every run starts from one state: what the last run left is gone, also what git
        ignores (a test that is green only because an earlier run left a file would hide a fault, or make one), and checks.prepare runs again.
        HEAD is moved by itself, so no branch follows it. First the clock has to show another second: tools that compare times in whole seconds would run what they built before."""
        time.sleep(1.05 - time.time() % 1)
        self.git("checkout", "-q", "--force", "--detach", commit)
        self.git("clean", "-q", "-ffdx")
        self.prepare()

    def seen(self, files):
        """What these files hold now."""
        return {f: os.readlink(str(p)) if p.is_symlink() else hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "" for f, p in ((f, self.path / f) for f in files)}

    def plant(self, name, patch):
        """Apply one patch and read from git what it changed: (files, digest). The digest is that of the changed lines alone, so the same
        fault has the same one when its patch was written anew or lies at another line."""
        none, form = f"NOT A PROOF: nothing was planted: the patch {name}", "Make it in the top folder of the code with git diff > <file>, on that commit"
        headers = [os.fsdecode(x).split("\t")[0].strip().strip('"') for pair in re.findall(rb"(?m)^--- (.*)\n\+\+\+ (.*)\n@@ -", patch) for x in pair]
        paths = [x.split("\t", 2)[-1] for x in names(self.git("apply", "--numstat", "-z", "-", given=patch, must=False).stdout)] + headers
        out = [p for p in paths if p != "/dev/null" and (p.startswith("/") or {"..", ".git"} & set(p.split("/")))]
        if out:
            raise Refused(f"The patch {name} leaves the copy: it names {out[0]}. {AGAIN}A planted fault changes files of the project and nothing else. {form}")
        done = self.git("apply", "--index", "--whitespace=nowarn", "-", given=patch, must=False)
        if done.returncode:
            raise Refused(f"{none} does not fit commit {self.commit[:12]} ({done.stderr.decode('utf-8', 'replace').strip()[:300]}). {AGAIN}{form}")
        parts = names(self.git("diff", "--cached", "--raw", "-z", "--no-renames", self.commit).stdout)
        files, links = parts[1::2], [f for facts, f in zip(parts[0::2], parts[1::2]) if facts.split()[1] in ("120000", "160000")]
        if links:
            raise Refused(f"The patch {name} leaves the copy: it makes {links[0]} a link. {AGAIN}Plant the fault in a file of the project itself. {form}")
        tests = [f for f in files if f not in no_tests(files)]
        if tests or not files:
            why = f"{tests[0]}, which is a test (setting checks.test_paths)" if tests else f"no file of commit {self.commit[:12]}"
            raise Refused(f"{none} changes {why}. {AGAIN}A fault lies in the product, and the test has to see it. " + (f"Take the tests and their data out of the patch: git diff -- . {' '.join(typed(':(exclude)' + t) for t in tests[:4])} > <file>. The run uses them as they are in the commit" if tests and len(tests) < len(files) else form))
        diff = self.git("diff", "--cached", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv", "--binary", "--src-prefix=a/", "--dst-prefix=b/", self.commit).stdout
        lines = [b"@@" if x.startswith(b"@@") else x for x in diff.split(b"\n") if x and not x.startswith((b"index ", b" "))]
        return files, hashlib.sha256(b"\n".join(lines)).hexdigest()

    def clean_run(self, words):
        """The control run: refused when it is not green."""
        one, none = self.run(words), f"NOT A PROOF: the run without the fault is not green on commit {self.commit[:12]}"
        if one["void"]:
            raise Refused(f"NOT A RESULT: the run without the fault: {one['void']}. {AGAIN}Then run it again")
        said, failed, why = proved(one["code"], one["text"], one["failed"])
        if said != PASSED:
            why = f"exit code {one['code']}" if one["code"] else f"exit code 0, and checks.fails_probe names {', '.join(failed[:3])}: the command hides its failures" if failed else why
            put(".proof-red", self.commit + "\n")   # doctor names what may be missing, so that nobody searches for it
            UNDO.done()
            raise (Unseen if why == NOBODY else Refused)(f"{none} ({why}). {AGAIN}A test that is red without a fault, or does not run, proves nothing. Make it green on that commit; where the copy only lacks what git "
                          f"does not hold, the coordinator names the command that brings it (setting checks.prepare). Its last lines:\n{one['last']}")
        one["passed"] = [n for n in passed_in(one["text"], one["passed"]) if n.strip()]
        if not one["passed"]:
            raise Unseen(f"NOT A PROOF: {unnamed(words, one['failed'])}. {AGAIN}Its last lines:\n{one['last']}")
        return one

    def faulty_run(self, words, files, clean):
        """The run with the fault in these files, after the `clean` one: what run() gives, with its result (caught, survived) or, in `void`, why it is none."""
        before = self.seen(files)
        one = self.run(words)
        gone = [f for f, now_there in self.seen(files).items() if now_there != before[f]]
        if gone and not one["void"]:
            one["void"] = f"the command itself changed {gone[0]}, so what ran is not what was planted. Is that file generated? Plant the fault in the file it is made from"
        said, one["failed"], why = proved(one["code"], one["text"], one["failed"], clean["passed"]) if not one["void"] else ("", None, one["void"])
        if said == NEVER and one["code"] and stopped_by(settings(), one["text"], clean["text"]):
            said, one["failed"] = FAILED, [f"the installation, before any test: {stopped_by(settings(), one['text'], clean['text'])}"]
        one["void"] = why if said in ("", NEVER) else ""
        return {**one, "failed": [x[:200] for x in (one["failed"] or [])[:20]] or None, "result": {PASSED: "survived", FAILED: "caught"}.get(said, "") if not one["void"] else ""}

    def by_faults(self, words, patches):
        """One clean run, then one run for each fault: [(what was planted, the clean run, the run with it)]."""
        plan, out = [], []
        for name, patch in patches:   # all of them before the first run: a bad patch costs no run
            plan.append(dict(zip(("files", "digest", "name", "patch"), (*self.plant(name, patch), name, patch))))
            self.git("checkout", "-q", "--force", "--detach", self.commit)
        if len({p["digest"] for p in plan}) < len(plan):
            raise Refused(f"NOT A PROOF: two of these patches plant the same fault. {AGAIN}Name each fault once")
        self.back_to(self.commit)
        clean = self.clean_run(words)
        for p in plan:
            self.back_to(self.commit)
            self.plant(p["name"], p["patch"])
            out.append((p, clean, self.faulty_run(words, p["files"], clean)))
        return out

    def by_repair(self, words, old):
        """Green on the commit; then its tests on the older commit, which has the defect."""
        if old == self.commit or self.git("merge-base", "--is-ancestor", self.commit, old, must=False).returncode == 0:
            raise Refused(f"--red-on names an older commit that still has the defect, and {old[:12]} is not older than {self.commit[:12]}. {AGAIN}Name the commit before the repair")
        files = names(self.git("diff", "--name-only", "-z", "--no-renames", old, self.commit).stdout)
        product, here = no_tests(files), set(names(self.git("ls-tree", "-r", "-z", "--name-only", self.commit).stdout))
        if not product:
            raise Refused(f"NOT A PROOF: from {old[:12]} to {self.commit[:12]} only tests change, so there is no repair to prove. {AGAIN}Name the commit before the repair")
        self.back_to(self.commit)
        clean, tests = self.clean_run(words), [f for f in files if f not in product]
        self.back_to(old)
        for f in tests:   # as the commit has them; one that it does not have any more goes
            self.git(*(("checkout", "-q", self.commit) if f in here else ("rm", "-q", "--force")), "--", f)
        return [({"files": tests, "digest": hashlib.sha256(f"red-on {old}".encode()).hexdigest(), "name": f"the tests on {old[:12]}", "patch": b""}, clean, self.faulty_run(words, files, clean))]


def make_copy(a, commit, code):
    """(a new copy of this commit, the lock on its mark: the system lets it go when this program ends, however it ends). Before that the
    copies of proofs go that were killed too hard to end them. One proof at a time does this."""
    (ROOT / ".copies").mkdir(exist_ok=True)
    door = os.open(str(ROOT / ".copies"), os.O_RDONLY)
    try:
        fcntl.flock(door, fcntl.LOCK_EX)
        for mark in [m for m in marked(a.role) if m.get("purpose") == PURPOSE]:
            with open(ROOT / f".copies/{mark['name']}.json") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    Copy(mark).end()
                except BlockingIOError:
                    print(f"NOTE another proof of {a.role} runs now in {mark['path']}")
        with contextlib.redirect_stdout(io.StringIO()) as said:
            cmd_copy(argparse.Namespace(role=a.role, task=a.task, root=getattr(a, "root", None), branch=None, commit=commit, purpose=PURPOSE))
        name = Path(said.getvalue().splitlines()[0][len("COPY "):]).name
        lock = open(ROOT / f".copies/{name}.json")
        fcntl.flock(lock, fcntl.LOCK_EX)
        return Copy({**load(ROOT / f".copies/{name}.json"), "name": name}, code), lock
    finally:
        os.close(door)


def asked(a, card, code):
    """Check what was typed before anything is made. Gives (the commit, [(name, patch)]): for the builder the commit it stands on and will report, for any other role the reported one."""
    form, path, builder = f"team.py prove {a.role} {a.task} --point <A1> (--fault <patch file> | --red-on <commit>) -- <test command>", ROOT / f"acceptance/{a.task}.json", builder_of(card)
    if bool(a.fault) == bool(a.red_on) or not a.words:
        raise Refused(f"A proof names its point, faults or an older commit, and the command of its test: {form}")
    points = [c["id"] for c in (load(path)["criteria"] if path.exists() else []) if not c.get("moved")]
    if a.point not in points:
        raise Refused(f"Task {a.task} has no point {a.point or '(none named)'} on its list: --point is one of {', '.join(points) or '(the list is empty: team.py criterion)'}")
    if code and any(f"{code}/" in w + "/" for w in a.words):
        raise Refused(f"The command names {code}, the folder you work in, and the fault is planted in a copy. Write its paths from the top folder of the code, for example tests/test_one.py")
    if a.fault and a.role == builder and (a.chosen_by or a.role) not in {r for r in chosen_faults(a.task) if r != a.role}:
        raise Refused(f"The faults that {a.role}, the author of the code, plants are named by another role in a record of its own, and " + (f"{a.chosen_by} named none for task {a.task}" if a.chosen_by else "none is given") +
                      f". Named by: {', '.join(sorted(chosen_faults(a.task))) or 'nobody yet'} (--chosen-by <role>). To name them: team.py list-read {card.get('reviewer') or '<reviewer>'} {a.task} --fault \"<what is broken, and where>\"")
    bad = next((n for n in a.fault or [] if not Path(n).is_file() or Path(n).stat().st_size > MOST), None)
    if bad:
        raise Refused(f"{bad} is no patch file of at most {MOST // 1000} KB. Make one: change the code in one place so that it is wrong, git diff > <file>, and put the code back")
    secret = next((n for n, text in [("the command", " ".join(a.words))] + [(n, Path(n).read_bytes().decode("utf-8", "replace")) for n in a.fault or []] if SECRET_TEXT.search(text)), None)
    if secret:   # before anything runs: both are kept in a record that every role gets, and a record is never taken back
        raise Refused(f"{secret} looks like it holds a key or a password. {AGAIN}Plant the fault in lines that hold none, and let the test read it where it lies")
    commit_id(a.red_on, "--red-on")
    commit = commit_id(a.commit) or (Copy({"path": str(code), "commit": ""}).full_id("HEAD") if a.role == builder and code else reported(a.task, builder))
    one_commit(a.task, code, commit) if code and commit and not a.commit and a.role != builder else None   # nobody guesses
    if not commit:
        raise Refused(f"Task {a.task} has no reported commit yet: name the one to prove with --commit <sha>")
    return commit, [(Path(n).name, Path(n).read_bytes()) for n in a.fault or []]


def changes(patch):   # the files a patch names, as it names them
    return sorted({os.fsdecode(x).split("\t")[0].split("/", 1)[-1] for x in re.findall(rb"(?m)^\+\+\+ (.*)\n@@ -", patch)} - {"dev/null"}) or ["no file"]


def carry(a):   # asked by a save that lost against another one: the runs were made, so the proofs are taken over from the kept commit
    for path in a.words:
        done = subprocess.run(["git", "-C", str(ROOT), "show", f"{a.kept}:{path}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if done.returncode or not re.fullmatch(r"proofs/[\w.-]+\.json", path):
            raise Refused(f"{path} is no proof in the commit {a.kept}. Run the proof again")
        dump(f"proofs/{Path(path).name}", json.loads(done.stdout.decode("utf-8")))


def in_copy(a, commit, code, patches):
    """The runs of one proof, in a copy that ends with them: (the copy, the tree of its commit, the older commit or "", what the runs gave)."""
    copy, lock = make_copy(a, commit, code)
    try:
        STOP.let()
        old, tree = copy.full_id(a.red_on) if a.red_on else "", copy.full_id(copy.commit, "tree")
        if a.red_on and not old:
            raise Refused(f"The commit {a.red_on} of --red-on is not in {code}. {AGAIN}Fetch it, or name one that is there")
        return copy, tree, old, copy.by_repair(a.words, old) if old else copy.by_faults(a.words, patches)
    except Stopped:
        raise Refused(f"The proof was stopped. {AGAIN}Its programs and its copy are ended. Run it again")
    finally:
        STOP.held = True   # from here on nothing stops the end of the copy
        copy.end()
        lock.close()


def once_more(role, p, commit, root):
    """Run a kept proof of a planted fault again, on another commit: ("caught" or "survived", the last lines), ("not run", ..) where its test does not run there any more, or ("not repeatable", why)."""
    a = argparse.Namespace(role=role, task=p["task"], root=root, red_on=None, words=p["command"])
    patch = base64.b64decode(p["patch_base64"]) if p.get("patch_base64") else p["patch"].encode()
    try:
        with STOP:
            _, _, _, found = in_copy(a, commit, code_folder(root), [(p["id"], patch)])
    except Refused as why:
        return "not run" if isinstance(why, Unseen) else "not repeatable", shorten(" ".join(str(why).split()), 400)
    return found[0][2]["result"] or "not repeatable", found[0][2]["void"] or found[0][2]["last"]


def cmd_prove(a):
    """Run a test without and with a planted fault, or on an older commit that has the defect, in a copy of the commit, and record what the runs say."""
    if getattr(a, "kept", None):
        return carry(a)
    card, code = card_of(a.task), code_folder(getattr(a, "root", None))
    commit, patches = asked(a, card, code)
    if getattr(a, "dry", False):
        prepare = (settings().get("checks") or {}).get("prepare")
        return print(f"DRY RUN: a copy of commit {commit} is made in {folder()}" + (f" and made ready with: {prepare}" if prepare else "") + f". There runs, once as it is and once "
                     + (f"with the files that are no tests as they were at {a.red_on}" if a.red_on else f"with each of {len(patches)} faults ({', '.join(f'{n}: ' + ', '.join(changes(p)) for n, p in patches)})")
                     + f": {' '.join(map(typed, a.words))}. Nothing was run and nothing was written.")
    with STOP:
        copy, tree, old, found = in_copy(a, commit, code, patches)
        for p, clean, one in found:
            write(a, card, copy.commit, tree, old, p, clean, one)
    if not any(one["result"] for *_, one in found):
        raise Refused(f"NOT A PROOF: no run with the fault gave a result, as said above. {AGAIN}Then run it again")
    return int(any(one["result"] != "caught" for *_, one in found))


def write(a, card, commit, tree, old, p, clean, one):
    """Record one proof and say it."""
    what, last = f"{p['name']} for point {a.point} of task {a.task} on commit {commit[:12]}", f" Its last lines:\n{one['last']}" if one["last"] else " It printed nothing"
    if one["void"]:
        return print(f"NOT A RESULT {what}: {one['void']}. It is not recorded.{last}")
    same = next((r for r in proofs_of(a.task) if r["digest"] == p["digest"] and r["role"] != a.role), None)
    patch, name = p["patch"].decode("utf-8", "replace"), new_id(a.role)
    dump(f"proofs/{name}.json", {
        "id": name, "role": a.role, "task": a.task, "point": a.point, "kind": "repair" if old else "fault", "commit": commit, "tree": tree, "red_on": old, "digest": p["digest"], "files": p["files"],
        "patch": patch, **({} if patch.encode() == p["patch"] else {"patch_base64": base64.b64encode(p["patch"]).decode()}),   # a patch that is no UTF-8
        "command": a.words, "clean": {k: clean[k] for k in KEPT}, "faulty": {k: one[k] for k in (*KEPT, "last")}, "failed": one["failed"], "passed": len(clean["passed"]), "result": one["result"],
        "chosen_by": "" if old else a.chosen_by or a.role, "repeats": same["id"] if same else "", "time": now(), "at": round(time.time(), 6)})
    if one["result"] == "caught":
        print(f"CAUGHT {what}: green without the fault, exit code {one['code']} with it. Failed: {', '.join(one['failed'])}")
    else:
        print(f"SURVIVED {what}: " + ("the test is green on the older commit too, so it does not see the defect. Write one that is red there, then prove it again" if old else
              "the test is green with the fault. Write a test that sees it, and prove the same patch again; or say why it may stay in --survivors. When the test should have seen it, "
              "look whether the command reads the code of the copy and not an installed one"))
    if same and a.role != builder_of(card):
        print(f"REPEATED: {same['role']} planted the same fault ({same['id']}). It does not count as a proof of your own: plant one that nobody planted")
    (ROOT / ".proof-red").unlink(missing_ok=True)
    print(f"Proof {name} recorded.")
