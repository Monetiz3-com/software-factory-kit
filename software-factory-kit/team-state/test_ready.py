#!/usr/bin/env python3
"""The cases of what has to be ready (team_ready), of the tokens measured (team_meter) and of the looks at the code host (team_access).
Usage: python3 test_ready.py [<word of a case>]     Each case has a team of its own in a temporary folder and uses the commands of the tool. The
code host is a stand-in: a program gh that answers from a file."""
import json
import os
import shutil
import subprocess
import sys

import test_outside
from test_waits import FAILED, RUN, TMP, Team, case

GH = """#!/usr/bin/env python3
import json, os, sys
table = json.load(open(os.environ["FAKE_GH"]))
asked = [a for a in sys.argv[2:] if a not in ("-i",)][0]
if "-i" in sys.argv:
    print("HTTP/2.0 200 OK\\nX-Oauth-Scopes: " + table["scopes"] + "\\n" if table["scopes"] is not None else "HTTP/2.0 200 OK\\n")
if asked not in table:
    sys.exit("HTTP 404: Not Found")
print(json.dumps(table[asked]))
"""


class Ready(Team):
    """A team whose project lets the list hold, as a new installation does."""

    def __init__(self, name):
        super().__init__(name)
        self.home = TMP / f"{name}-home"
        self.home.mkdir()
        self.t("setting coordinator --key readiness.hold --value yes")

    def do(self, *words):
        env = {k: v for k, v in os.environ.items() if k not in ("TEAM_ROLE", "TEAM_STATE_DIR", "CLAUDE_PROJECT_DIR", "CLAUDE_CONFIG_DIR", "CODEX_HOME")}
        if hasattr(self, "home"):
            env.update(HOME=str(self.home), FAKE_GH=str(self.home / "gh.json"), PATH=f"{self.home}/bin:{env['PATH']}")
        done = subprocess.run([sys.executable, "team.py", *words], cwd=self.at, env=env, capture_output=True, text=True)
        if "Traceback" in done.stderr:
            raise SystemExit(f"team.py {' '.join(words)} broke:\n{done.stderr[-2000:]}")
        return done.stdout + done.stderr

    def ready(self, role, topic, *fields, **more):
        words = [w for f in fields for w in ("--field", f)] + [w for k, v in more.items() for w in ("--" + k.replace("_", "-"), v)]
        return self.do("ready", role, "--topic", topic, *words)

    def host(self, **answers):
        """The answers of the stand-in, and the program that gives them."""
        path = self.home / "gh.json"
        table = json.loads(path.read_text()) if path.exists() else {"scopes": None}
        path.write_text(json.dumps({**table, **answers}))
        (self.home / "bin").mkdir(exist_ok=True)
        (self.home / "bin/gh").write_text(GH)
        (self.home / "bin/gh").chmod(0o755)

    def planned(self):
        self.ready("product-manager", "requirements", "read=d.md")
        self.ready("product-manager", "architecture", "option=One server | 20 | here", "option=A cloud | 90 | abroad", "advice=One server")
        self.ready("coordinator", "architecture", "choice=One server", owner_said="one server")
        for kind in ("first-use", "full-release", "estimate"):
            self.do("note", "product-manager", "--kind", kind, "--text", "in two weeks")

    def building(self):
        self.ready("coordinator", "data", "place=development=invented")
        self.ready("coordinator", "data", owner_said="invented is right")


def plan_stage():
    t = Ready("plan-stage")
    due = t.t("due product-manager")
    case("Each agent is told what it has to get ready", all(f"ready {k}" in due for k in ("requirements", "architecture", "forecast")) and "ready data" not in due and "ready data" in t.t("due coordinator"), due)
    agree = lambda: t.do("project", "coordinator", "--plan-agreed", "go")
    case("The plan is not agreed before the list allows it", "REFUSED" in agree() and "requirements:" in agree() and "architecture:" in agree() and "forecast:" in agree(), agree())
    out = t.ready("product-manager", "requirements", "read=d.md", "conflict=d.md says fast | the owner says cheap", "conflict=a | b")
    case("SF-14: a contradiction holds until somebody settles it", "contradiction 1 is not settled" in out and "contradiction 2" in out, out)
    t.ready("product-manager", "requirements", "settled=1: cheap, the owner")
    out = t.ready("product-manager", "requirements", "settled=2: a, the owner")
    case("SF-14: ... and each one is settled by its number", "READY requirements" in out, out)
    out = t.ready("product-manager", "architecture", "option=One server | 20 | here", "advice=One server")
    case("SF-30: one way is no choice", "two ways" in out, out)
    out = t.ready("product-manager", "architecture", "option=One server | 20 | here", "option=A cloud | 90", "advice=One server")
    case("SF-30: a way without a place of its data is not compared", "A cloud says no cost, or not where its data lies" in out, out)
    out = t.ready("product-manager", "architecture", "option=One server | 20 | here", "option=A cloud | 90 | abroad", "advice=One server")
    case("SF-30: then only the owner's word is missing, and a person is asked", "the owner has not agreed" in out and "say whether you agree: architecture" in t.t("due coordinator") + t.t("brief coordinator") + t.do("cycle"), out)
    case("SF-30: nobody but the coordinator records that word", "REFUSED" in t.ready("product-manager", "architecture", owner_said="yes"))
    case("SF-30: a choice outside the list is refused", "names no way of the list" in t.ready("coordinator", "architecture", "choice=Paper", owner_said="paper"))
    t.ready("coordinator", "architecture", "choice=One server", owner_said="one server")
    case("SF-30: the word closes it", "ok   architecture" in t.t("ready coordinator"), t.t("ready coordinator"))
    t.ready("product-manager", "architecture", "option=One server | 900 | here", "option=A cloud | 90 | abroad")
    case("SF-30: a changed content needs the word again", "since it changed" in t.t("ready coordinator"), t.t("ready coordinator"))
    out = t.ready("product-manager", "architecture", not_needed="a page without a server")
    case("A row may be left out with a reason, which is shown", "READY" in out and "left out: a page without a server" in t.t("ready coordinator"), out)
    case("... but not one that guards data or access", "REFUSED" in t.ready("coordinator", "data", not_needed="small") and "REFUSED" in t.ready("builder-1", "tools", not_needed="small"))
    case("SF-01, SF-07: the last line names the one next step", "NEXT forecast: product-manager" in t.t("ready coordinator"), t.t("ready coordinator"))


def build_stage():
    t = Ready("build-stage")
    t.planned()
    t.t("role coordinator --name builder-1 --model fixture --lane 1")
    t.agreed([("01", "none", "1"), ("02", "none", "1")])
    start = lambda task="01": t.do("card", "coordinator", task, "--status", "In progress", "--held-by", "builder-1", "--dry-run")
    case("SF-31: no task starts before it is said what data is used", "REFUSED" in start() and "data:" in start(), start())
    t.ready("coordinator", "data", "place=development=invented", "place=live=real")
    case("SF-31: real data needs named roles", "no role is named" in t.t("ready coordinator"), t.t("ready coordinator"))
    t.ready("coordinator", "data", "roles=builder-1")
    case("SF-31: ... whose computer was looked at", "its computer was not looked at" in t.t("ready coordinator"), t.t("ready coordinator"))
    os.chmod(TMP, 0o755)
    os.chmod(t.at, 0o755)
    t.t("read builder-1")
    case("SF-02: reading the project makes the role look at its own computer", (t.at / "ready/tools--builder-1.json").exists())
    case("SF-31: ... and an open folder is refused for real data", "can be read by other users" in t.t("ready coordinator"), t.t("ready coordinator"))
    os.chmod(t.at, 0o700)
    t.t("ready builder-1 --topic tools")
    out = t.ready("coordinator", "data", owner_said="only builder-1")
    case("SF-31: a closed one is right, and the owner's word ends it", "Recorded" in out and "ok   data" in t.t("ready coordinator"), t.t("ready coordinator"))
    case("SF-31: every role that reads the project is told", "DATA live: real; only builder-1 may touch it" in t.t("read reviewer-1"), t.t("read reviewer-1"))
    case("Then the task may start", "REFUSED" not in start(), start())
    t.do("setting", "coordinator", "--key", "checks.needs", "--value", '{"programs": ["no-such-program"]}')
    t.t("ready builder-1 --topic tools")
    case("SF-02: a missing program holds this builder, and a person is told what to install", "no-such-program is not on the computer of builder-1" in start() and "no-such-program" in t.do("cycle") + t.t("brief coordinator"), start())
    t.do("setting", "coordinator", "--key", "checks.needs", "--value", '{}')
    t.t("ready builder-1 --topic tools")
    out = t.ready("product-manager", "design", "artifact=design/pay.png@abc1234", "tasks=01", name="pay")
    case("SF-26: a design holds the tasks that wait for it, and no other", "design--pay" in start("01") and "design--pay" not in start("02"), start("02"))
    t.ready("coordinator", "design", name="pay", owner_said="fine")
    case("SF-26: ... until the owner agrees to this version", "REFUSED" not in start(), start())
    t.ready("product-manager", "design", "artifact=design/pay.png@def5678", name="pay")
    case("SF-26: another version of it needs the word again", "since it changed" in start(), start())
    case("Nobody writes what another role takes care of", "REFUSED" in t.ready("builder-1", "data", "place=x=invented"))
    out = t.do("setting", "coordinator", "--key", "readiness.topics.backup", "--value", '{"stage": "build", "who": "infra", "do": "show that a backup can be restored"}')
    case("A project adds a row of its own, and it holds like the others", "backup:" in start("02"), out + start("02"))
    t.ready("infra", "backup", "evidence=restored on the second machine")
    case("... until its role has shown it", "REFUSED" not in start("02"), start("02"))
    t.t("board")
    case("The page shows the list", "What has to be ready" in (t.at / "DASHBOARD.html").read_text())
    t.do("setting", "coordinator", "--key", "readiness.hold", "--value", "no", "--owner-said", "the list is only a reminder here")
    t.do("setting", "coordinator", "--key", "checks.needs", "--value", '{"programs": ["no-such-program"]}')
    t.t("ready builder-1 --topic tools")
    case("Without the setting the list is shown and holds nothing", "holds nothing" in t.t("ready coordinator") and "REFUSED" not in start("02"), start("02"))


def code_host():
    t = Ready("code-host")
    subprocess.run(["git", "remote", "add", "origin", "https://someone:hidden-part@github.com/Shop/App.git"], cwd=t.at, check=True)
    t.t("project coordinator --host github --builders dev-login --reviewers review-login")
    t.host(**{"user": {"login": "dev-login"}, "repos/shop/app": {"full_name": "shop/app", "permissions": {"push": True}}})
    out = t.ready("coordinator", "repository", "target=github.com/shop/other")
    case("SF-05: another repository than the one of the folder is named", "this folder shares with github.com/shop/app" in out, out)
    t.ready("coordinator", "repository", "target=github.com/shop/app")
    out = t.ready("coordinator", "repository", owner_said="yes, that one")
    records = "".join(p.read_text() for p in (t.at / "ready").glob("*.json"))
    case("SF-05: the owner confirms the right one, and no part of the address with a key is recorded", "ok   repository" in t.t("ready coordinator") and "hidden-part" not in records + t.t("ready coordinator"), out)
    out = t.t("ready builder-1 --topic access")
    case("SF-04: a sign-in for this repository alone, with the right account, is ready", "READY access--builder-1" in out, out)
    t.host(scopes="gist, repo")
    out = t.t("ready builder-1 --topic access")
    case("SF-04: one that reaches every repository of its account is not", "reaches every repository" in out, out)
    t.ready("coordinator", "access", "accept=builder-1", owner_said="accepted for now")
    case("SF-04: ... unless the owner accepts it for this role", "ok   access--builder-1" in t.t("ready coordinator"), t.t("ready coordinator"))
    out = t.t("ready reviewer-1 --topic access")
    case("SF-04, SF-06: a reviewer signed in with the builder's account is found", "not recorded for its kind" in out, out)
    t.host(**{"repos/shop/app": {"permissions": {"push": False}}})
    case("SF-04: an account that may not write is found", "may not write" in t.t("ready builder-1 --topic access"))
    where = "repos/shop/app/collaborators/review-login/permission"
    t.host(**{"repos/shop/app/invitations?per_page=100": []})
    say = lambda: t.t("ready coordinator --topic reviewer")
    case("SF-18: a reviewer who is not invited", "is not invited" in say(), say())
    t.host(**{"repos/shop/app/invitations?per_page=100": [{"invitee": {"login": "Review-Login"}}]})
    case("SF-18: ... who is invited and has not accepted", "has not accepted" in say(), say())
    t.host(**{where: {"permission": "read"}, "repos/shop/app/invitations?per_page=100": []})
    case("SF-18: ... who may only read", "may only read" in say(), say())
    t.host(**{where: {"permission": "write"}})
    case("SF-18: ... who can approve", "READY reviewer" in say(), say())
    (t.home / "gh.json").write_text('{"scopes": null}')   # a code host that answers nothing
    out = t.do("ready", "builder-2", "--topic", "access")
    case("Without an answer of the code host nothing is guessed", "cannot see with which account" in out, out)


def merge_stage():
    """The gate of a merge asks the same list: here with a row of the project's own, on a project without a code host."""
    t = Ready("merge-stage")
    t.do("setting", "coordinator", "--key", "readiness.topics.backup", "--value", '{"stage": "merge", "who": "infra", "do": "show that a backup can be restored"}')
    ask = lambda: subprocess.run([sys.executable, "-c", "import team, team_gate; from team_settings import settings; print(team_gate.close_problem(settings(), '01'))"], cwd=t.at, capture_output=True, text=True).stdout
    case("A merge waits for what is listed before it", "cannot close: backup:" in ask(), ask())
    t.ready("infra", "backup", "evidence=restored")
    case("... and goes on once it is there", ask().strip() == "None", ask())


def answer(one, model, *numbers, **more):
    return json.dumps({"type": "assistant", "message": {"id": one, "model": model, "usage": dict(zip(("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"), numbers))}, **more}) + "\n"


def meter():
    t = Ready("meter")
    here = str(t.at)
    logs = t.home / ".claude/projects" / "".join(c if c.isalnum() and c.isascii() else "-" for c in here)
    other = t.home / ".claude/projects/-another-project"
    for place in (logs / "one/subagents", other):
        place.mkdir(parents=True)
    log = logs / "one.jsonl"
    log.write_text(json.dumps({"type": "user", "message": {"content": "a secret sentence with usage"}}) + "\n" + answer("m1", "model-a", 5, 0, 0, 1) + answer("m1", "model-a", 10, 20, 30, 40) + "not json usage\n")
    (logs / "one/subagents/agent.jsonl").write_text(answer("m2", "model-b", 1, 1, 1, 1))
    (other / "x.jsonl").write_text(answer("m9", "model-a", 9999, 0, 0, 0))
    sessions = t.home / ".codex/sessions/2026/01/01"
    sessions.mkdir(parents=True)

    def codex(name, cwd, *sums):
        lines = [{"type": "session_meta", "payload": {"cwd": cwd}}, {"type": "turn_context", "payload": {"model": "model-c"}}]
        lines += [{"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"input_tokens": i, "cached_input_tokens": c, "output_tokens": o}}}} for i, c, o in sums]
        (sessions / f"rollout-{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    codex("a", here, (100, 40, 5), (300, 140, 25))
    codex("b", "/somewhere/else", (7777, 0, 0))
    helper = [{"type": "session_meta", "payload": {"cwd": here}}, {"type": "event_msg", "payload": {"type": "token_count", "info": None}}, {"type": "turn_context", "payload": {"model": "model-d"}}]
    helper += [{"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"input_tokens": n, "output_tokens": 0}, "last_token_usage": {"input_tokens": 7, "output_tokens": 0}}}} for n in (5007, 5007, 5014)]
    (sessions / "rollout-helper.jsonl").write_text("".join(json.dumps(x) + "\n" for x in helper))
    save = lambda role="builder-1": t.t(f"after-join {role}")
    save()
    record = lambda role="builder-1": next(iter(json.loads((t.at / f"usage/{role}.json").read_text())["places"].values()))
    case("SF-22, SF-32: the tokens of this folder's chats and their helpers are counted once, by the model that answered",
         record() == {"model-a": [10, 20, 30, 40], "model-b": [1, 1, 1, 1], "model-c": [160, 0, 140, 25], "model-d": [14, 0, 0, 0]}, record())
    case("... a helper of Codex that begins with the sum of its parent adds its own part alone", record()["model-d"] == [14, 0, 0, 0], record())
    case("... no text of a chat and no other project is in the record", "secret" not in (t.at / "usage/builder-1.json").read_text() and "secret" not in (t.at / ".meter").read_text())
    before = (t.at / "usage/builder-1.json").read_text()
    save()
    case("... a save without anything new writes nothing", (t.at / "usage/builder-1.json").read_text() == before)
    with open(log, "a") as f:
        f.write(answer("m1", "model-a", 10, 20, 30, 50) + answer("m3", "model-a", 1, 0, 0, 0) + answer("m4", "model-a", 1000, 0, 0, 0)[:40])
    save()
    case("... the next save adds what is new, and a line that is half written waits", record()["model-a"] == [11, 20, 30, 50], record())
    out = t.t("usage")
    case("SF-22: without a price the cost is said to be unknown", "cost unknown" in out and "TOTAL" in out, out)
    t.do("setting", "coordinator", "--key", "prices.model-a", "--value", '{"input": 1000000, "cache_write": 0, "cached": 0, "output": 0}')
    out = t.t("usage")
    case("SF-22: with a price it is counted, and a model without one is named", "11.00 USD" in out and "not a bill" in out and "without model-b, model-c, model-d" in out, out)
    case("... a price with a missing part is refused", "REFUSED" in t.do("setting", "coordinator", "--key", "prices.x-1.5", "--value", '{"input": 1}'))
    save("builder-2")
    case("... another role that gets this folder does not inherit the use of the first", not (t.at / "usage/builder-2.json").exists())
    codex("a", here, (100, 40, 5), (300, 140, 25), (310, 140, 26))
    save("builder-2")
    case("... only what it uses itself", record("builder-2") == {"model-c": [10, 0, 0, 1]}, record("builder-2"))
    save()
    case("... and the first one, back again, keeps its own", record()["model-a"] == [11, 20, 30, 50], record())
    (t.at / ".meter").write_text("{cut")
    save()
    case("... a lost mark counts nothing twice", record()["model-a"] == [11, 20, 30, 50], record())
    os.remove(log)
    os.symlink("/", log)   # what cannot be read, whoever runs this test
    out = t.t("after-join builder-1") + t.t("usage")
    case("... a log that may not be read stops no save, and it is said", "NOT COUNTED builder-1: 1" in out and record()["model-a"] == [11, 20, 30, 50], out)
    os.remove(log)
    save()
    (t.at / ".role").write_text("builder-1\n")
    shutil.move(str(sessions.parents[2]), str(t.home / "logs"))   # from here on the tools of the role may not open the folder of the logs
    os.symlink(sessions.parents[2], sessions.parents[2])
    was = record()
    with open(t.home / "logs/2026/01/01/rollout-a.jsonl", "a") as f:
        f.write(json.dumps({"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {"input_tokens": 410, "cached_input_tokens": 140, "output_tokens": 46}}}}) + "\n")
    out = t.t("after-join builder-1") + t.t("usage")
    case("a folder of logs that may not be opened stops no save and is never taken for an empty one", "FAULT" not in out and "Traceback" not in out and "NOT COUNTED builder-1: 1" in out and record() == was, out)
    os.remove(sessions.parents[2])
    shutil.move(str(t.home / "logs"), str(sessions.parents[2]))
    record_was = (t.at / "usage/builder-1.json").read_text()
    out = t.t("usage --read builder-1")
    case("the launcher counts from outside, and touches no record", "are counted up to now" in out and (t.at / "usage/builder-1.json").read_text() == record_was, out)
    shutil.move(str(sessions.parents[2]), str(t.home / "logs"))
    os.symlink(sessions.parents[2], sessions.parents[2])
    save()
    want = [was["model-c"][0] + 100, 0, was["model-c"][2], was["model-c"][3] + 20]   # what stood there before was used by the other role
    case("... and the next save, for which the logs are closed, records it", record()["model-c"] == want and record()["model-d"] == was["model-d"] and "NOT COUNTED" not in t.t("usage"), record())
    save()
    case("... once", record()["model-c"] == want, record())
    case("... a role counts its own folder alone", "REFUSED" in t.do("usage", "--read", "builder-2"))
    os.remove(t.at / ".role")
    t.t("board")
    case("The page shows the use", "What the agents used" in (t.at / "DASHBOARD.html").read_text() and "model-c" in (t.at / "DASHBOARD.html").read_text())


def shells():
    """Every path the tool prints is typed by a person: in bash, and in zsh, which a Mac opens and which reads more signs as its own."""
    paths = ["/a b/it's", "/x (1)/[2]", "=start", "~me", "/q?*", "/$HOME/`x`", "/a#b !c"]
    from team_core import typed
    for shell, more in (("bash", ["--norc"]), ("zsh", ["-f", "-i"])):
        if not shutil.which(shell):
            print(f"--    SF-09: {shell} is not on this computer: not run")
            continue
        said = subprocess.run([shell, *more, "-c", "printf '%s\\n' " + " ".join(map(typed, paths))], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
        case(f"SF-09: a printed path is read by {shell} as it stands", said.splitlines() == paths, said)
    if shutil.which("zsh"):
        t = Ready("a shop (new)")
        out = subprocess.run(["zsh", "-f", "-i", "-c", f"cd {typed(str(t.at))}\npython3 team.py ready coordinator\npython3 team.py ready product-manager --topic requirements --field \"read=d.md\""],
                             env=dict(os.environ, HOME=str(t.home)), capture_output=True, text=True, stdin=subprocess.DEVNULL)
        case("SF-09: ... and commands typed in zsh, in a folder with spaces, do what they say", "READY requirements" in out.stdout, out.stdout + out.stderr)


CASES = {"shells": shells, "plan": plan_stage, "build": build_stage, "host": code_host, "merge": merge_stage, "meter": meter}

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
