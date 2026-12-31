#!/usr/bin/env python3
"""Generated projects, stepped until nothing moves: the test of the promise that nothing stands still silently (team_due.standing).

Each project is made from a number: builders, lanes, needs, components, limits, depths and settings differ. Then its roles take turns. A role
knows nothing but the lines of `team.py due`; it does what a line says, with the command the line prints. On the way things happen: a block,
a question, a word of the owner, a red run, a conflict. When no role owes anything any more, a person does what the person list asks for.
A FAULT is: a task is left and nobody owes anything and nobody is asked; a command that a line prints is refused; the project does not end.

Usage: states.py [how many projects] [the first number]     KIT_STATES_LOG=1 prints every step. Its folders are its own and are removed."""
import io
import json
import os
import random
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE, HUB = Path(__file__).resolve().parent, "coordinator"
sys.path.insert(0, str(HERE))
import test_outside  # noqa: E402
LOUD = os.environ.get("KIT_STATES_LOG") == "1"
STRICT = os.environ.get("KIT_STATES_STRICT") == "1"   # an empty project under every strict rule at once: no rule may ask for a proof that only an earlier success could give
TURNS = 400   # so many turns end every project of this size; one that takes more goes round in a circle
END = re.compile(r"\. [A-Z]|\.$|; |\)|: | \(|, (?:or|then|and) | (?:gives|makes|writes|ends|asks|says|prints) ")


class Fault(Exception):
    pass


def git(*words):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *words], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout.strip()


def tool(*words):
    """One run of team.py in a child of this process, which has read its modules already. Returns (exit code, what it printed)."""
    read, write = os.pipe()
    pid = os.fork()
    if not pid:
        os.close(read)
        os.dup2(write, 1)
        os.dup2(write, 2)
        sys.stdout = io.TextIOWrapper(os.fdopen(1, "wb", 0), write_through=True)
        sys.stderr, code = sys.stdout, 0
        sys.argv = ["team.py", *map(str, words)]
        try:
            runpy.run_path(str(Path(os.environ["STATES_AT"]) / "team.py"), run_name="__main__")
        except SystemExit as end:
            code = end.code if isinstance(end.code, int) else 0 if end.code is None else print(end.code) or 1
        except BaseException:   # a program error is a result of this test
            import traceback
            traceback.print_exc()
            code = 99
        sys.stdout.flush()
        os._exit(code)
    os.close(write)
    with os.fdopen(read, "r", errors="replace") as f:
        said = f.read()
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) if hasattr(os, "waitstatus_to_exitcode") else os.waitpid(pid, 0)[1] >> 8
    if LOUD:
        print("   $", " ".join(shlex.quote(str(w)) for w in words), f"-> {code}", "| " + said.strip().replace("\n", " / ")[:400] if words[0] != "due" else "")
    return code, said


class Project:
    def __init__(self, number, folder):
        self.r, self.number, self.log = random.Random(number), number, []
        self.code, self.state = Path(folder) / "code", Path(folder) / "state"
        self.events = self.r.randint(0, 4)

    def types(self, text):
        """The owner types these words in the coordinator's chat: the hook of that chat hears them."""
        subprocess.run([sys.executable, "team.py", "heard", HUB], input=json.dumps({"session_id": "owner", "prompt": text}), cwd=self.state, stdout=subprocess.PIPE, universal_newlines=True)

    def exam(self, role):
        """A role answers its exam; here it knows the answers."""
        from team_exam import cases, key
        asked = [c for c in cases(role)]
        return self.do("exam", role, *(w for one, _, _, options, right in asked for w in ("--answer", f"{one}={next(o for o in options if key(one, o) == right)}")))

    def knows(self, role, task):
        """What a hand-over says of itself where the project asks for it."""
        return ["--sure", "likely", "--facts", "A1", "--not-seen", "a slow line", "--would-change", "an empty answer", "--happened", "as expected"] if STRICT else []

    def do(self, *words, may=False):
        if STRICT and words[1:2] == (HUB,):   # the owner's words are typed before they are recorded
            for name in ("--owner-said", "--agreed", "--plan-agreed", *(["--text"] if words[0] == "owner" else [])):
                if name in words:
                    self.types(words[words.index(name) + 1])
        code, said = tool(*words)
        self.log.append(" ".join(shlex.quote(str(w)) for w in words) + " -> " + said.strip()[:300])
        if "Traceback" in said or not may and ("REFUSED" in said or code not in (0, 3)):
            raise Fault(f"team.py {' '.join(shlex.quote(str(w)) for w in words)}\n    said: {said.strip()[-700:]}")
        return said

    def json(self, folder):
        return {p.stem: json.loads(p.read_text()) for p in sorted((self.state / folder).glob("*.json"))}

    def cards(self):
        return self.json("tasks")

    def when(self, message):
        return (self.state / f"messages/{message['id']}.json").stat().st_mtime_ns

    def left(self):
        return [t for t, c in self.cards().items() if c["status"] not in ("Done", "Cancelled")]

    def make(self):
        r, do, pick = self.r, self.do, self.r.choice
        do("setting", HUB, "--key", "host", "--value", "local")
        lanes = pick([[""], ["1", "2"], ["1", "web"], ["", "1"]])
        self.builders = [f"builder-{n + 1}" for n in range(r.randint(1, 3))]
        self.reviewers = [f"reviewer-{n + 1}" for n in range(r.randint(1, 2))]
        others = ["product-manager"] + ["merger"] * (r.random() < .6)
        for b in self.builders:
            do("role", HUB, "--name", b, "--model", "sonnet", "--lane", pick(lanes))
        for name in self.reviewers + others:
            do("role", HUB, "--name", name, "--model", "sonnet")
        self.roles = [HUB] + self.builders + self.reviewers + others
        for key, values in {"work.open_max": [None, 1, 2, 3], "schedule_build": [None, 2], "schedule_review": [None, 1], "checks.full_at": ["train", "review"],
                            "checks.quick.unit": [None, "true"], "checks.full.all": [None, "true"], "owner_items_max": [99, 2]}.items():
            value = pick(values)
            if value is not None:
                do("setting", HUB, "--key", key, "--value", value)
        self.proving = r.random() < .3   # the tool plants the faults: real runs, so only in some of the projects
        new = self.new = random.Random(self.number + 10 ** 6)   # a draw of its own for what came later, so that the earlier draws of a number stay what they were
        if new.random() < .4:
            do("setting", HUB, "--key", f"risk.{new.choice(['money', 'data', 'machine', 'access'])}", "--value", new.choice(['["src"]', '["trait:limit"]', '["src/p0", "component:part1"]']))
        if new.random() < .4:
            do("setting", HUB, "--key", "rethink_after", "--value", "1")
        if STRICT:
            self.proving = True
            for key, value in {"checks.quick.unit": "true", "checks.full.all": "true", "checks.full_at": pick(["train", "review"]), "depth_default": "deep", "qa_every": 1, "work.reach": "must", "work.needs_from": pick(["done", "review"]),
                               "checks.guards.whole": "true", "checks.journeys": '{"walk": {"paths": ["src/"], "run": "true"}}', "checks.places": '["Linux", "Darwin"]', "risk.data": '["src"]', "checks.clean_first": "true"}.items():
                do("setting", HUB, "--key", key, "--value", value)
            for key, value in {"work.ahead": "yes", "proof": "risk", "owner.typed": "must", "agents.definition": "must"}.items():   # as a new installation has them
                do("setting", HUB, "--key", key, "--value", value)
            self.exam(HUB)   # it plans before its first line of what is due
        for depth in ("standard", "deep") if not self.proving else ():
            do("setting", HUB, "--key", f"depth.{depth}.faults", "--value", "no")
        owner = pick(["product-manager", "none"])
        for name in ("README.md", "docs/GUIDE.md", "CHANGELOG.md", "docs/TASKS.md"):
            do("setting", HUB, "--key", "required_docs." + name, "--value", owner)
        parts = r.randint(STRICT, 2)
        for n in range(parts):
            do("component", "product-manager", "--name", f"part{n}", "--purpose", "a part of the product", "--paths", f"src/p{n}")
        self.project = r.random() < .4 or STRICT
        if self.project:   # the project is recorded: its owner agrees the plan, and every role reads it before its first task
            (self.state.parent / "about.md").write_text("A tool that prints what is asked of it.\n")
            do("project", HUB, "--name", "A tool", "--goal", "every command prints its output", "--done-when", "a user sees each output", "--details", str(self.state.parent / "about.md"), "--host", "local")
            do("project", HUB, "--understanding", "goal: print; scope: the commands; out: a page; open risks: none", "--agreed", "yes, go")
            do("vision", "product-manager", "--text", "Every command prints what is asked of it.")
            do("requirement", "product-manager", "--id", "R1", "--text", "Each command prints its output")
        if STRICT:   # a new installation: the plan, the first task and a merge wait for the list of what has to be ready
            do("setting", HUB, "--key", "readiness.hold", "--value", "yes")
            do("setting", HUB, "--key", "readiness.topics.backup", "--value", '{"stage": "merge", "who": "product-manager", "do": "show that a backup can be restored"}')
        for n in range(1, r.randint(3, 6)):
            task = f"{n:02}"
            words = ["card", HUB, task, "--title", f"Task {task}", "--goal", f"command {task} works", "--reviewer", pick(self.reviewers), "--holds", f"src/p{n % parts if parts else 0}/t{task}", "--uses", "none"]
            words += ["--lane", pick(lanes + ["other"] * (r.random() < .2))] + (["--components", f"part{n % parts}"] if parts else [])
            words += ["--requirements", "R1"] if self.project else []
            words += ["--reach", f"command {task}"] if STRICT else []
            words += ["--needs", f"{r.randint(1, n - 1):02}"] if n > 1 and r.random() < .4 else []
            words += ["--person-step", "a person signs the contract"] if r.random() < .15 else []
            words += ["--depth", pick(["light", "standard", "deep"])] if r.random() < .4 else []
            do(*words)
            do("criterion", HUB, task, "--id", "A1", "--text", f"command {task} prints the expected output of the day", "--check", "run the command", "--expect", "the output says so")
        do("setting", HUB, "--key", "schedule", "--value", "auto" if r.random() < .85 else HUB)
        self.asleep = set(r.sample(self.roles[1:], r.randint(0, 2)))   # chats that a person has not started yet
        self.asleep -= {"product-manager", self.reviewers[0]} if STRICT else set()   # here these two act before their first status (the project, the faults), so their chats live
        for role in self.roles:
            if role not in self.asleep:
                do("status", role, "--doing", "ready", "--next", "wait")

    # what a role does with a line
    def branch(self, task, fix):
        """The work of a builder: a change on its branch, on top of the development branch as it is now. Every third one touches a file others touch too."""
        card = self.cards()[task]
        git("checkout", "-q", "-B" if not fix else "-f", f"t{task}", *([] if fix else ["dev"]))
        git("merge", "-q", "-X", "ours", "-m", "up to date", "dev")
        path = self.code / (card.get("holds") or [f"src/t{task}"])[0]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{task} {self.r.random()}\n")
        if self.r.random() < .3:
            (self.code / "shared").write_text(f"{task} {self.r.random()}\n")
        git("add", "-A")
        git("commit", "-qm", f"task {task}")
        return git("rev-parse", "HEAD")

    def printed(self, role, line, **fill):
        """The first command that the line prints, run as it stands; the places it leaves open are filled in."""
        line = re.sub(r" \[chain \d+ behind\]$", "", line)
        if "team.py " not in line:
            raise Fault(f"{role} owes a line without a command, and this test does not know what to do: {line}")
        words = re.sub(r'"([^"]*)"', lambda m: '"' + m.group(1).replace(". ", ".\0").replace("; ", ";\0").replace(": ", ":\0").replace(")", "\1").replace("(", "\2").replace(", ", ",\0") + '"', line.split("team.py ", 1)[1])
        end = END.search(words)
        words = (words[:end.start()] if end else words).replace("\0", " ").replace("\1", ")").replace("\2", "(").replace("...", "it is settled as recommended").replace("pass|fail", "pass").replace("|deep", "").replace("light|", "").replace("certain|likely|unsure|unknown", "likely")
        for name, value in {"builder": self.r.choice(self.builders), "another role": self.r.choice(self.reviewers), "reviewer": self.r.choice(self.reviewers), "decision": "the first of the two",
                            "the traits, or none: why": self.r.choice(["none: it prints one line", "none: nothing of the table is here", "limit", "once,waits"]), "commit, point, record or file>,<it is settled as recommended": "A1", "what you could not look at, or nothing": "what the user of it says", "the one fact that would change your mind": "a user who asks for the other", "what was changed": "the text says it at the begin", "the one rule": "a line is counted before it is read",
                            "what is broken, and where": "the line of the task is wrong", "what you looked for, or what is missing": "every moment of the program was looked for", **fill}.items():
            words = words.replace(f"<{name}>", str(value))
        if "<" in words:
            raise Fault(f"a line prints a command with a place that this test cannot fill: {line}")
        return self.do(*shlex.split(words))

    def act(self, role, line):
        task = (re.search(r"\btask (\w+)", line) or [None, ""])[1]
        said = re.match(r"(?:message )?(?:\w+: )?(\S+Z-\S+) ", line)
        kind = line.split(":")[0]
        if said and "/" not in said[1] and (self.state / f"messages/{said[1]}.json").exists():
            return self.message(role, said[1])
        if line.startswith("read the project"):
            return self.do("read", role)
        if line.startswith(("ready ", "ready: ready ")):
            return self.prepare(role, line)
        if kind == "exam":
            return self.exam(role)
        if kind == "expect":
            return self.printed(role, line, **{"the result, and how it is seen": "the command prints its line when it is run"})
        if role == HUB and line.startswith("ready: "):
            return self.exam(role) if "exam: " in line[:14] else self.ahead(role, line) if "--ahead" in line else self.printed(role, line)
        if "--ahead" in line:
            return self.ahead(role, line)
        if role == HUB:
            return self.hub(kind, line, task)
        if line.startswith("place: "):
            tasks, commit = re.search(r"checked \S+ (\S+) --commit (\w+)", line).groups()
            from team_place import here
            return self.do("checked", role, tasks, "--commit", commit, "--result", "pass", "--command", "full", "--minutes", "2", "--run", f"load=0.1|processors=4|commit={commit}|for=merge|place={here()}")
        if line.startswith("design: ") and " --file <file>" in line:
            table = self.state.parent / f"table-{role}"
            table.write_text("".join(f"the {x} is written x the program ends in moment {self.new.random()} -> the old one stays whole\n" for x in ("file", "list", "record")))
            return self.printed(role, line, file=shlex.quote(str(table)))
        if line.startswith("design: "):
            return self.printed(role, line.replace("pass|gaps", self.new.choice(["pass", "pass", "gaps"])))
        if line.startswith("task ") and " at step " in line:
            step = re.search(r"at step (\d)", line)[1]
            if step in "23":
                return self.build(role, task, step)
            if step == "4":
                return self.printed(role, line)
            if step == "5":
                return self.review(role, task)
            if step == "6":
                return self.merge(role)
        if line.startswith("documents of task") and "from its report on" in line:   # while it is reviewed: nothing in them changes here
            for name in re.search(r"while it is reviewed: (.*?)\. Its reviewer", line)[1].split(", "):
                self.do("doc", role, task, "--file", name, "--state", "no-change", "--reason", "nothing changes for a reader")
            return None
        if line.startswith("documents of task") and "DRAFT IS OLD" in line:
            return self.do("doc", role, task, "--file", re.search(r"--file (\S+)", line)[1], "--state", "no-change", "--reason", "nothing changes for a reader")
        if line.startswith("documents of task") and "record [" in line:
            for name in re.findall(r"'([^']+)'", line.split("team.py doc")[0]):
                self.do("doc", role, task, "--file", name, "--state", "no-change", "--reason", "nothing changes for a reader")
            return None
        return self.printed(role, line)

    def prepare(self, role, line):
        """A row of what has to be ready: the command that the line prints, its fields filled in; a forecast is a note of each kind the line names."""
        for kind in re.findall(r"--kind ([\w-]+)", line):
            self.do("note", role, "--kind", kind, "--text", "in two weeks, for nothing")
        found = re.search(r"team\.py (ready \S+ --topic \S+)((?: --field \"\w+=\.\.\.\")*)", line)
        fill = {"read": ["about.md", "conflict:the text says fast | the owner says cheap", "settled:1: cheap, the owner"], "option": ["here | 0 | this computer", "there | 90 | abroad"], "advice": ["here"],
                "place": ["development=invented"], "evidence": ["it came back whole"]}
        if found and "--kind" not in line:
            words = [f"--field={'conflict=' + v[9:] if v.startswith('conflict:') else 'settled=' + v[8:] if v.startswith('settled:') else name + '=' + v}" for name in re.findall(r'"(\w+)=', found[2]) for v in fill[name]]
            return self.do(*found[1].split(), *words)
        return None

    def message(self, role, name):
        m = self.json("messages")[name]
        if m["type"] in ("question", "blocker"):
            self.do("send", role, "--to", m["from"], "--type", "answer", "--task", m["task"], "--reply-to", name, "--subject", "take the first of the two")
        self.do("ack", role, name)
        if m["type"] in ("answer", "info") and m["from"] == HUB and (self.json("status").get(role) or {}).get("blocked", "none") != "none":
            self.do("status", role, "--task", m["task"] if (self.cards().get(m["task"]) or {}).get("held_by") == role else "none", "--doing", "go on", "--next", "build", "--blocked", "none")

    def proofs(self, role, task, commit):
        """The planted faults a hand-over stands on: patches of the one file of the task, each run by the tool."""
        card = self.cards()[task]
        depth = "deep" if card.get("risk") else card.get("depth") or "standard"
        if not self.proving or depth == "light" or "checks" not in self.json(".").get("config", {}):
            return
        path = (card.get("holds") or [f"src/t{task}"])[0]
        faults = []
        for n in range(3 if depth == "deep" else 1):
            git("checkout", "-q", "-f", commit)
            (self.code / path).write_text(f"broken by {role} in place {n}\n")
            fault = self.state.parent / f"fault-{role}-{n}"
            fault.write_text(subprocess.run(["git", "-C", str(self.code), "diff"], stdout=subprocess.PIPE, universal_newlines=True).stdout)
            faults += ["--fault", str(fault)]
        git("checkout", "-q", "-f", commit)
        self.do("list-read", self.reviewers[0], task, "--fault", "the line of the task is wrong")
        self.do("prove", role, task, "--commit", commit, "--point", "A1", *faults, "--chosen-by", self.reviewers[0], "--root", str(self.code), "--", "sh", "-c", f"grep -q '^{task} ' {path} || {{ echo FAIL: the line is there; exit 1; }}; echo PASS: the line is there")

    def probed(self, task, who):
        """An answer to every question of the card."""
        found = (self.json("acceptance")[task].get("probes") or []) if self.cards()[task].get("risk") or (self.cards()[task].get("depth") or "standard") != "light" else []
        return [w for n, (one, _) in enumerate(found) for w in ("--probe", f"{one}=" + ("not here: it is a line of text" if n % 3 == 1 else f"{who} tried it twice and nothing changed"))]

    def permitted(self, role, task):
        """The words that name a permission of the owner that holds for this task; one that does not hold is tried once and has to be refused."""
        for one, q in sorted((n, q) for n, q in self.json("owner").items() if q.get("permit")):
            answer = self.state / f"owner/{one}--answer.json"
            given = answer.exists() and json.loads(answer.read_text()).get("given") == "yes" and not (self.state / f"owner/{one}--withdrawn.json").exists()
            if given and q["task"] in ("none", task):
                return ["--permit", one]
            if "does not hold here" not in self.do("send", role, "--to", HUB, "--type", "info", "--task", task, "--subject", "the server was stopped", "--permit", one, may=True):
                raise Fault(f"task {task} names permission {one}, which does not hold for it, and is not refused")
        return []

    def build(self, role, task, step):
        if step == "2":
            self.do("start", role, task)
            self.do("status", role, "--task", task, "--step", "2 Confirm pickup", "--doing", "plan", "--next", "build")
            return self.do("card", role, task, "--step", "3 Report")
        said = [m for m in self.json("messages").values() if m["task"] == task and m.get("result") in ("PASS", "NOT PASS")]
        commit = self.branch(task, bool(said))
        if "quick" in (self.state / "config.json").read_text():
            self.do("checked", role, task, "--commit", commit, "--result", "pass", "--command", "quick", "--minutes", "1", "--run", f"load=0.1|processors=4|commit={commit}")
        words = ["finish", role, "--task", task, "--result", "done", "--subject", "the report is posted", "--well", "built", "--ref", f"commit={commit}", "--body", "what was built",
                 "--attacked", "many callers", "--not-attacked", "a broken stream", "--faults", f"planted=3 caught=3 chosen-by={self.cards()[task]['reviewer']}"]
        words += (self.probed(task, role) if not said else []) + self.permitted(role, task)
        words += self.knows(role, task)
        if not said or STRICT:   # where the proof goes by risk, new code is proven anew
            self.proofs(role, task, commit)
        last = max(said, key=self.when) if said else {}
        if last.get("result") == "NOT PASS":
            words += ["--fixed", f"1={commit[:9]}"]
        elif not said and self.r.random() < .2:
            words += ["--open-question", "which of the two names is right; I recommend the first"]
        return self.do(*words)

    def review(self, role, task):
        said = [m for m in self.json("messages").values() if m["task"] == task]
        commit = max((m for m in said if m["type"] == "handover" and (m.get("refs") or {}).get("commit") and m.get("result") == "done"), key=self.when)["refs"]["commit"]
        if self.r.random() < .25 and sum(m.get("result") == "NOT PASS" for m in said) < 2:
            self.do("verify", role, task, "--id", "A1", "--passes", "no", "--evidence", "ran it", "--commit", commit)
            return self.do("finish", role, "--task", task, "--result", "NOT PASS", "--subject", "one defect was found", "--well", "ran", "--ref", f"commit={commit}", "--body", "V", "--attacked", "a caller that hangs", *self.knows(role, task), "--defect", "acceptance: the output is another")
        self.do("verify", role, task, "--id", "A1", "--passes", "yes", "--evidence", "ran it", "--commit", commit)
        git("checkout", "-q", commit)
        words = ["finish", role, "--task", task, "--result", "PASS", "--subject", "every point passes", "--well", "ran", "--ref", f"commit={commit}", "--attacked", "a caller that hangs", "--body", "V"] + self.probed(task, role) + self.knows(role, task)
        self.proofs(role, task, commit)
        out = self.do("arch", role, "--task", task, "--commit", commit, may=True) and self.do(*words, may=True)
        if "REFUSED" in out:   # the verdict says what it lacks, and the command that helps
            if "checks.sh" not in out:
                raise Fault(f"the PASS of task {task} is refused: {out.strip()[-600:]}")
            self.do("checked", role, task, "--commit", commit, "--result", "pass", "--command", "full", "--minutes", "3", "--run", f"load=0.1|processors=4|commit={commit}")
            out = self.do(*words)
        return out

    def ahead(self, role, line):
        """Reported work is joined and tested while it is reviewed."""
        out = self.printed(role, line)
        found = re.search(r"CANDIDATE (\w+)", out)
        tasks = re.search(r"team\.py checked \S+ (\S+) --commit", out)
        if found and tasks:
            from team_place import here
            git("checkout", "-q", found[1])
            return self.do("checked", role, tasks[1], "--commit", found[1], "--result", "pass", "--command", "full", "--minutes", "3", "--run", f"load=0.1|processors=4|commit={found[1]}|for=merge|place={here()}")
        return out

    def merge(self, role):
        """The merge role: the candidate, its run, which is red now and then, and the move."""
        out = self.do("candidate", role, may=True)
        if "REFUSED" in out and "--move" not in out:
            raise Fault(f"the candidate is refused: {out.strip()[-500:]}")
        found = re.search(r"CANDIDATE (\w+)\n.* with task (\S+), one merge", out)
        if not found and "--move" not in out:
            return out
        if "checks.sh" in out:
            git("checkout", "-q", found[1])
            red = self.r.random() < .15
            self.do("checked", role, found[2], "--commit", found[1], "--result", "fail" if red else "pass", "--command", "full", "--minutes", "3", "--run", f"load=0.1|processors=4|commit={found[1]}",
                    *(["--body", "a test of the pages failed"] if red else []))
            if red:
                return out
        for walk in re.findall(r"^JOURNEY .* then: team\.py (.*)$", out, re.M):
            self.do(*shlex.split(walk.replace("<N>", "1")))
        if "planted again on it" in out:
            again = self.do("candidate", role, "--prove", may=True)
            if "Every fault is caught" not in again:
                return again
        return self.do("candidate", role, "--move")

    def hub(self, kind, line, task):
        if kind == "route" and "candidate coordinator" in line:
            return self.merge(HUB)
        if kind == "approach":
            return self.do("decide", HUB, "--task", task, "--asked-by", HUB, "--question", "which approach now", "--decision", "the simpler one", "--reason", "it failed twice")
        return self.printed(HUB, line)

    # what comes from outside
    def event(self):
        cards = self.cards()
        left = self.left()
        task, r = self.r.choice(left), self.r
        started = [t for t in left if cards[t]["status"] != "Specified"]
        if self.new.random() < .3:
            self.do("owner", HUB, "--ask", "May we stop the test server?", "--permit", "stop the server", "--for", "the test server only", "--task", task, "--recommend", "yes", "--default", "it is not done", "--holds", self.new.choice(["task", "none"]))
        given = [n for n in self.json("owner") if n.endswith("--answer") and not (self.state / f"owner/{n[:-8]}--withdrawn.json").exists() and self.json("owner")[n].get("given") == "yes"]
        if given and self.new.random() < .3:
            self.do("owner", HUB, "--withdraw", given[0][:-8], "--text", "no longer")
        what = r.choice(["only", "question", "block", "pause", "rest", "person", "cancel", "open", "asked", "lane", "stuck"])
        if what == "only":
            self.do("only", HUB, "--tasks", task, "--owner-said", "only this one for now")
        elif what == "question":
            self.do("owner", HUB, "--ask", "Which of the two?", "--task", task, "--recommend", "the first", "--default", "it waits", "--holds", r.choice(["task", "none", "all"]))
        elif what == "block":
            self.do("card", HUB, task, "--blocked", "the partner must sign")
        elif what == "pause":
            self.do("pause", HUB, "--owner-said", "stop for now")
        elif what == "rest":
            self.do("pause", HUB, "--roles", ",".join(r.sample(self.roles[1:], r.randint(1, 2))), "--owner-said", "these rest for now")
        elif what == "person":
            self.do("card", HUB, task, "--person-step", "a person signs the contract")
        elif what == "cancel" and any(t != task and cards[t].get("components") == cards[task].get("components") and cards[t]["status"] != "Cancelled" for t in cards):
            self.do("decide", HUB, "--task", task, "--asked-by", HUB, "--question", "is it still wanted", "--decision", "no", "--reason", "nobody asks for it")
            self.do("card", HUB, task, "--status", "Cancelled", "--decision", f"D{sum(1 for _ in open(self.state / 'decisions.jsonl'))}", may=True)
        elif what == "open":
            self.do("setting", HUB, "--key", "work.open_max", "--value", "1")
        elif what == "lane":
            self.do("card", HUB, task, "--lane", r.choice(["3", "", "a b"]))
        elif started:   # a builder asks, or says that it is blocked
            task = r.choice(started)
            who = cards[task]["held_by"]
            if who in self.builders and who not in self.asleep:
                if what == "asked":
                    self.do("send", who, "--to", HUB, "--type", "question", "--task", task, "--subject", f"which of the two at step {len(self.log)}", "--need", "one word")
                else:
                    self.do("status", who, "--task", task, "--doing", "build", "--next", "wait", "--blocked", "the server is away")

    def person(self):
        """Nobody owes anything: a person does what the list says. Returns False when it asks for nothing."""
        out = self.do("due", HUB)
        if "PAUSED by the owner" in out:
            self.do("resume", HUB, "--owner-said", "go on")
            return True
        out = tool("cycle")[1]
        rest = re.search(r"^RESTS (\S+), by the owner's word", out, re.M)
        if rest:
            self.do("resume", HUB, "--roles", rest[1], "--owner-said", "it goes on")
            return True
        asked = [q for q in self.json("owner") if not q.endswith(("--answer", "--withdrawn")) and not (self.state / f"owner/{q}--answer.json").exists()]
        for q in asked:
            self.do("owner", HUB, "--answer", q, "--text", "yes, take the first", *(["--given", self.new.choice(["yes", "no"])] if self.json("owner")[q].get("permit") else []))
            if "limited us" in self.json("owner")[q]["question"]:
                self.do("only", HUB, "--lift", "--owner-said", "yes, go on with the rest")
        if asked:
            return True
        found = re.search(r"say whether you agree: (\S+),", out)
        if found:
            self.do("ready", HUB, "--topic", found[1], "--owner-said", "yes, that way")
            return True
        if "--plan-agreed" in out:
            self.do("project", HUB, "--plan-agreed", "yes, build it")
            return True
        for role in sorted(self.asleep):
            if f"start the chat of {role} " in out:
                self.asleep.discard(role)
                self.do("status", role, "--doing", "ready", "--next", "wait")
                return True
        found = re.search(r"start the chat of (\S+) ", out)
        if found:   # a role that the coordinator made on the way
            self.roles.append(found[1])
            self.builders += [found[1]] if found[1].startswith("builder") else []
            self.do("status", found[1], "--doing", "ready", "--next", "wait")
            return True
        found = re.search(r"clear what blocks task (\w+)", out)
        if found:
            self.do("card", HUB, found[1], "--blocked", "none")
            return True
        found = re.search(r"do the step of task (\w+) that only", out)
        if found:
            self.do("owner", HUB, "--ask", "Is it signed?", "--task", found[1], "--recommend", "sign it", "--default", "it waits")
            return True
        return False

    def due(self, role):
        return [x[4:] for x in self.do("due", role).splitlines() if x.startswith("DUE ")]

    def run(self):
        self.make()
        same = {}
        for turn in range(TURNS):
            if not self.left():
                return turn
            if self.events and self.r.random() < .12:
                self.events -= 1
                self.event()
            awake = [r for r in self.roles if r not in self.asleep]
            self.r.shuffle(awake)
            role, line = next(((r, lines[0]) for r in awake for lines in [self.due(r)] if lines), ("", ""))
            if role:
                now = (role, line, str([(t, c["step"], c["held_by"]) for t, c in self.cards().items()]))
                same[now] = same.get(now, 0) + 1
                if same[now] > 4:
                    raise Fault(f"{role} does what this line says, again and again, and it stays: {line}")
                self.act(role, line)
                self.do("after-join", role)
            elif not self.person() and self.left():
                now = {t: self.cards()[t] for t in self.left()}
                raise Fault("nobody owes anything and nobody is asked, and these are left: " + "; ".join(f"{t} at {c['step']} with {c['held_by']}" for t, c in now.items())
                            + "\n    " + tool("plan", "--next")[1].replace("\n", "\n    ")[:1500])
        raise Fault(f"{TURNS} turns, and task {', '.join(self.left())} is not done")


NAMED = ("roles", "required_docs", "accounts", "depth")   # maps whose keys are names, so a new key there is no field


def later(record, name=""):
    """This record as a later version of the kit might write it: a field nobody here knows, at the top and in every part."""
    if isinstance(record, list):
        return [later(x) if isinstance(x, dict) else x for x in record]
    if not isinstance(record, dict) or name in NAMED:
        return record
    return {**{k: later(v, k) for k, v in record.items()}, "of_a_later_version": {"list": [1, {"deep": None}]}}


def read_by_an_older_tool(state):
    """After a way back to this version its tool meets the records of the later one: it reads each kind and drops no field it does not know."""
    for path in [p for p in state.glob("**/*.json*") if not p.relative_to(state).parts[0].startswith(".") and p.parent.name != "docs"]:   # docs/: a map of file names
        rows = path.read_text().splitlines() if path.suffix == ".jsonl" else [path.read_text()]
        path.write_text("".join(json.dumps(later(json.loads(r))) + "\n" for r in rows if r.strip()))
    task, new = sorted(p.stem for p in (state / "tasks").glob("*.json"))[0], "20300101T000000Z-coordinator-ffff"
    message = {**json.loads(sorted((state / "messages").glob("*.json"))[0].read_text()), "id": new, "type": "of_a_later_version", "from": HUB, "to": "builder-1"}
    (state / "of_a_later_version").mkdir()   # and kinds nobody here knows: a folder of records, a type of message, an event of a journal, a setting
    (state / "of_a_later_version/one.json").write_text("{}\n"), (state / f"messages/{new}.json").write_text(json.dumps(message) + "\n")
    with open(state / f"journal/{HUB}.jsonl", "a") as lines:
        lines.write(json.dumps({"time": "2030-01-01 00:00 UTC", "role": HUB, "event": "of_a_later_version"}) + "\n")
    os.chdir(state)
    git("init", "-q"), git("add", "-A"), git("commit", "-qm", "saved by the later version")
    for words in ("cycle", "plan --all", "plan --next", "plan --chain", "next --all", "settings", "doctor", "board", "metrics", f"history {task}", f"checked --show {task}", f"check {HUB}", f"check {HUB} --joined", f"setting {HUB} --key wait_limit_minutes --value 31", f"brief {HUB}", "brief builder-1",
                  "brief reviewer-1", f"due {HUB}", "due builder-1", f"show {HUB}", f"owner {HUB}", f"card {HUB} {task} --next later"):
        code, out = tool(*words.split())
        if "Traceback" in out or "REFUSED" in out:
            raise Fault(f"a record with a field of a later version: team.py {words}: {out.strip()[-600:]}")
    if any("of_a_later_version" not in (state / kept).read_text() for kept in (f"tasks/{task}.json", "config.json")):
        raise Fault("a write of the card dropped the field that this version does not know")


def one(number):
    folder = tempfile.mkdtemp(prefix="tmp.", dir=os.environ.get("TMPDIR") or None)
    code, state = os.path.join(folder, "Mein Café", "code"), os.path.join(folder, "Mein Café", "state")   # a path that a printed command has to quote
    try:
        os.makedirs(os.path.join(code, ".claude"))
        os.makedirs(state)
        for path in [*HERE.glob("team*.py"), HERE / ".gitattributes", HERE / ".gitignore", HERE / "checks.sh", HERE / "gate.sh", HERE / "limits.sh"]:
            shutil.copy(path, state)
        os.chdir(code)
        git("init", "-q", "-b", "dev")
        Path("shared").write_text("a\n")
        Path(".claude/keep").write_text("\n")
        rules = next((p for p in (HERE.parent / "dev/.claude", HERE.parent / "code/.claude") if STRICT and (p / "skills").is_dir()), None)
        for part in ("skills", "hooks") if rules else ():
            shutil.copytree(rules / part, f".claude/{part}")
        git("config", "user.email", "t@t"), git("config", "user.name", "t"), git("add", "-A"), git("commit", "-qm", "base")
        sys.path.insert(0, state)
        os.environ.update(STATES_AT=state, KIT_GATE_DIR=os.path.join(folder, "gate"), KIT_GATE_FREE_MB="999999", KIT_CHECKS_LOAD="0.1")   # a queue of its own: a proof waits for no other program of this computer
        for path in HERE.glob("team_*.py"):
            __import__(path.stem)
        project = Project(number, os.path.dirname(code))
        try:
            turns = project.run()
            if os.environ.get("KIT_STATES_LATER"):
                read_by_an_older_tool(Path(state))
            print(f"ok    project {number}: {turns} turns")
        except Fault as why:
            print(f"FAULT project {number}: {why}")
            if os.environ.get("KIT_STATES_LAST"):
                print("    before it:\n    " + "\n    ".join(project.log[-int(os.environ["KIT_STATES_LAST"]):]))
            return 1
    finally:
        os.chdir("/")
        shutil.rmtree(folder, ignore_errors=True)   # made two lines above by this very run
    return 0


def main():
    many, first = int(sys.argv[1]) if len(sys.argv) > 1 else 40, int(sys.argv[2]) if len(sys.argv) > 2 else 1
    if many == 1:
        sys.exit(one(first))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:   # each project in a process of its own: the tool knows one state folder
        done = list(pool.map(lambda n: subprocess.run([sys.executable, str(Path(__file__).resolve()), "1", str(n)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True), range(first, first + many)))
    for d in done:
        if d.returncode:
            print(d.stdout.strip())
    bad = sum(bool(d.returncode) for d in done)
    print(f"{many} generated projects, {bad} at fault.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    test_outside.block()
    main()
