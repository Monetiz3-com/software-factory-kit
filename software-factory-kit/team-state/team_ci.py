"""Heavy checks on a CI machine in place of this computer. checks.sh asks here when the setting checks.where sends a check there: the exact commit goes to a branch of its own
(checks.ci.prefix), never to another one and never with force; the workflow of the project is started on it; the result of every job is read, and the same RUN line comes out as from a run
here. No machine is rented, started, changed or deleted: a workflow is started, on a machine that is there. This module writes ciruns/ (one record for each run it started)."""
import re
import sys
import time
from os.path import abspath
from shutil import which

from team_checks import checks_of, tree_of
from team_core import HUB, ROOT, Refused, dump, emit, journal, load, now, on, quoted
from team_host import HOSTS, NoAnswer
from team_land import git
from team_place import plain
from team_ran import names_in
from team_roles import code_folder
from team_settings import save, settings

WAYS = ("local", "ci", "ci-then-local")
KINDS = ("full", "database", "long")
PASSED, RED, VOID, NOBODY = 0, 1, 5, 9   # NOBODY: no machine took the run
PLAIN = {"host": "github", "prefix": "check/", "parallel": 1, "wait_minutes": 15, "limit_minutes": 60, "per_minute": 0, "month_most": 0}   # what counts where the project names nothing


def ci(cfg=None):
    return {**PLAIN, **(((settings() if cfg is None else cfg).get("checks") or {}).get("ci") or {})}


def where(kind="full", cfg=None):
    """Where a heavy check of this kind runs: the setting of the kind goes before the one for all."""
    checks = (settings() if cfg is None else cfg).get("checks") or {}
    way = checks.get(f"where_{kind}") or checks.get("where") or "local"
    return way if way in WAYS else "local"


def host(c):
    return HOSTS[c["host"]](c["repository"])


def lack(c):
    """What the settings still lack for a run on the machine, or ""."""
    gone = [k for k in ("repository", "workflow", "label") if not c.get(k)]
    return f"the settings do not name {', '.join('checks.ci.' + k for k in gone)}: team.py ci {HUB} --where ci --repository <owner/name> --workflow <file> --label <label>" if gone else \
        f"checks.ci.host is one of {', '.join(HOSTS)}, not {c['host']}" if c["host"] not in HOSTS else ""


def runs():
    """The runs the kit started, oldest first."""
    folder = ROOT / "ciruns"
    return sorted((load(p) for p in folder.glob("*.json")), key=lambda r: r["time"]) if folder.is_dir() else []


def month(cfg=None):
    """(minutes on the machine this month, what they cost, the most that may be spent; 0: no ceiling)."""
    c, mine = ci(cfg), [r for r in runs() if r["time"][:7] == now()[:7]]
    minutes = sum(r.get("seconds", 0) for r in mine) / 60
    return minutes, minutes * float(c["per_minute"]), float(c["month_most"])


def month_line(cfg=None):
    minutes, cost, most = month(cfg)
    return f"{minutes:.0f} minutes on the CI machine this month" + (f", {cost:.2f}" if ci(cfg)["per_minute"] else ", without a price for one minute (checks.ci.per_minute)" if most else "") + (f" of at most {most:g}" if most else "")


def known(cfg=None):
    """True once a commit is recorded green on the machine and on a computer: from then on the machine decides alone. So does a machine that the owner took
    as the measure (--measure), where no computer of the team can run the tests: the first success there may not wait for one that cannot come."""
    if measure(ci(cfg)):
        return True
    seen = {}
    for r in checks_of():
        if r["result"] == "pass" and r.get("tree"):
            seen.setdefault(r["tree"], set()).add(bool(r.get("ci")))
    return any(len(s) == 2 for s in seen.values())


def measure(c):
    """The owner's word that this very machine is the measure, or {}. Another repository or label is another machine."""
    said = c.get("measure") or {}
    return said if said and all(said.get(k) == c.get(k) for k in ("repository", "label")) else {}


def here_green(commit, tree):
    return any(r["result"] == "pass" and not r.get("ci") and (tree and r.get("tree") == tree or r["commit"] == commit) and r.get("command") != "quick" for r in checks_of())


def new_machine(commit, tree):
    """Why a result of the machine does not count yet, or ""."""
    return "" if known() or here_green(commit, tree) else (
        f"the CI machine is new to this project, and nobody has compared it: its first result counts beside a green run of the same commit on this computer. Run ../state/checks.sh full --here on commit {commit[:12]}, record it, then record this one. Where no computer of the team can run the tests (a database, a program or a processor that only the machine has) that run cannot come: "
        f"ask the owner to take the machine as the measure, once: team.py ci {HUB} --measure \"<why it cannot run here>\" --owner-said \"<the owner's words>\"")


def recordable(a, facts, tree):
    """Asked by team.py checked for a run on the machine: why its record cannot be written so, or ""."""
    run = next((r for r in runs() if r["run"] == facts["ci"]), None)
    if not run:
        return f"no run {facts['ci']} was started by the kit from this team, so nobody can say what it showed"
    said = run["result"] or "nothing yet"
    if a.result != said:
        return f"run {run['run']} on the CI machine gave {said}, not {a.result}: {run['url']}"
    return "" if a.result == "void" else new_machine(a.commit, tree)


on("ci-run", recordable)


def say(text):
    print(text, flush=True)


def remote_of(code, repository):
    """The name of the remote of this repository that is the one of the setting."""
    for name in (git(code, "remote") or "").split():
        url = re.sub(r"(\.git)?/*$", "", git(code, "remote", "get-url", name) or "")
        if url.lower().endswith(("/" + repository.lower(), ":" + repository.lower())):
            return name
    return ""


def bring(code, c, commit, branch):
    """The commit on its own branch of the code host: pushed here with the owner's right, else by a person. Returns why it is not there, or ""."""
    remote = remote_of(code, c["repository"])
    if not remote:
        return f"no remote of {code} is the repository {c['repository']}"
    ref = f"refs/heads/{branch}"
    line = f"git push {remote} {commit}:{ref}"
    there = lambda: (git(code, "ls-remote", remote, ref) or "").split("\t")[0] == commit
    if (c.get("may_push") or {}).get("prefix") == c["prefix"]:
        if git(code, "push", "-q", remote, f"{commit}:{ref}", limit=120) is None and not there():
            return f"the code host did not take the branch {branch}. The line that was tried: {line}"
        return ""
    say(f"NO RIGHT TO PUSH: nothing was pushed. The owner allows branches that begin with {c['prefix']} once: team.py ci {HUB} --may-push --owner-said \"<the owner's words>\". For this run a person types this one line in {abspath(code)}:\n  {line}")
    until = time.time() + 60 * c["wait_minutes"]
    while time.time() < until:
        if there():
            return ""
        time.sleep(step())
    return f"the branch {branch} did not come within {c['wait_minutes']} minutes"


def step():
    import os
    return float(os.environ.get("KIT_CI_STEP") or 15)


def note(role, record):
    dump(f"ciruns/{record['run']}.json", {**record, "by": role})


def wait_turn(h, c):
    """Wait until fewer runs of the kit than checks.ci.parallel are on the machine. False when none became free in time."""
    until, told = time.time() + 60 * c["wait_minutes"], False
    while True:
        busy = [r for r in h.runs(c["workflow"]) if r["state"] != "ended" and r["branch"].startswith(c["prefix"])]
        if len(busy) < c["parallel"]:
            return True
        if time.time() > until:
            return False
        if not told:
            say(f"waiting: {len(busy)} run(s) of the team are on the CI machine already (checks.ci.parallel = {c['parallel']}): {busy[0]['url']}")
        told = True
        time.sleep(step())


def follow(h, c, run, began):
    """Wait for the whole run, not for its first failure: (the run, its jobs, "" or why it is over without a result)."""
    told, until, seen = "", began + 60 * c["limit_minutes"], None
    while True:
        try:
            one, jobs = h.look(run), h.jobs(run)
        except NoAnswer as why:   # a look that got no answer is no end: the clock decides
            one, jobs = seen or ({"state": "queued", "result": ""}, [])
            told = told if told == str(why) else say(f"no answer from the code host just now ({why}); looking again") or str(why)
        seen = (one, jobs)
        if one["state"] == "ended":
            return one, jobs, ""
        wrong = [j for j in jobs if j["machine"] and j["labels"] and c["label"] not in j["labels"]]
        began_there = any(j["machine"] for j in jobs)
        why = (f"job {wrong[0]['name']} runs on {wrong[0]['machine']}, a machine without the label {c['label']}" if wrong else
               "no machine" if not began_there and time.time() - began > 60 * c["wait_minutes"] else f"it took more than checks.ci.limit_minutes = {c['limit_minutes']}" if time.time() > until else "")
        if why:
            try:
                h.stop(run)
            except NoAnswer as gone:
                say(f"NOTE the run could not be ended ({gone}): end it by hand")
            return one, jobs, why
        words = f"{sum(j['state'] == 'ended' for j in jobs)} of {len(jobs)} jobs ended" + "".join(f", {j['name']} failed" for j in jobs if j["result"] == "fail")
        if words != told:
            say(f"  {int((time.time() - began) / 60)} min: {words}")
            told = words
        time.sleep(step())


def judge(jobs):
    """(PASSED, RED or VOID, why): a red step is a failure; a job that failed without one lost its machine."""
    red = [j for j in jobs if j["result"] == "fail" and j["red"]]
    odd = [j for j in jobs if j["result"] not in ("pass", "skipped") and j not in red]
    if red:
        return RED, ", ".join(j["name"] for j in red)
    if odd:
        words = {"cancelled": "was cancelled", "timeout": "was ended at a time limit", "fail": "ended without a step that failed: its machine went away"}
        return VOID, "; ".join(f"job {j['name']} {words.get(j['result'], 'has no result')}" for j in odd[:5])
    return (PASSED, "") if any(j["result"] == "pass" for j in jobs) else (VOID, "no job ran")


def run_there(kind, commit, role, purpose=""):
    """One check on the CI machine. Prints what checks.sh prints for a run here, and returns its exit code; NOBODY when no machine took it."""
    cfg = settings()
    c, code = ci(cfg), "."
    c["workflow"] = c.get(f"workflow_{kind}") or c.get("workflow")
    if lack(c):
        raise Refused(lack(c))
    _, cost, most = month(cfg)
    if most and cost >= most:
        raise Refused(f"NOT STARTED: {month_line(cfg)}. Nothing starts on the machine until the owner decides: " + (f"team.py owner {HUB} --ask \"...\"" if role == HUB else f"team.py send {role or '<role>'} --to {HUB} --type question --subject \"the month's money for the CI machine is used up\" --need \"the owner's word\"")
                      + f". A new ceiling: team.py setting {HUB} --key checks.ci.month_most --value <money>. On this computer: checks.sh full --here")
    h, branch = host(c), f"{c['prefix']}{commit[:12]}-{int(time.time())}"
    left = next((r for r in reversed(runs()) if r["commit"] == commit and r["kind"] == kind and not r["result"]), None)   # the command that waited for it was stopped
    try:
        mine, began = h.look(left["run"]) if left else None, time.time()
        if left:
            say(f"GOING ON with the run of this commit that was started {left['time']} and has no result here yet")
            branch = left["branch"]
        elif not wait_turn(h, c):
            say(f"NO PLACE on the CI machine within {c['wait_minutes']} minutes")
            return NOBODY
        else:
            gone, began = bring(code, c, commit, branch), time.time()
            if gone:
                say(f"NOT A RESULT: {gone}. Nothing was started")
                return VOID
            h.start(c["workflow"], branch, {k: str(v) for k, v in {**(c.get("inputs") or {}), **({"jobs": c["jobs"]} if c.get("jobs") else {})}.items()})
        while mine is None and time.time() - began < 60 * c["wait_minutes"]:
            mine = next((r for r in h.runs(c["workflow"]) if r["branch"] == branch), None)
            time.sleep(0 if mine else min(step(), 5))
    except NoAnswer as why:
        say(f"NO ANSWER from the code host: {why}")
        return NOBODY
    if mine is None:
        say(f"NO ANSWER: the workflow {c['workflow']} was asked to start on {branch}, and no run of it came")
        return NOBODY
    say(f"STARTED {mine['url']} on commit {commit[:12]} (branch {branch}, machine with the label {c['label']}); waiting for the whole run")
    record = {"run": mine["id"], "url": mine["url"], "branch": branch, "commit": commit, "kind": kind, "time": left["time"] if left else now(), "seconds": 0, "result": ""}
    note(role, record)
    one, jobs, over = follow(h, c, mine["id"], began)
    spent = sum(j["seconds"] for j in jobs) or int(time.time() - began) * any(j["machine"] for j in jobs)
    result, why = (VOID, over) if over else judge(jobs)
    if one.get("commit") and one["commit"] != commit:
        result, why = VOID, f"it ran on commit {one['commit'][:12]}, and {commit[:12]} was asked for"
    machine = plain(", ".join(sorted({j["machine"] for j in jobs if j["machine"]})) or "none", 60)
    for j in jobs:
        say(f"{ {'pass': 'ok', 'fail': 'FAILED', 'skipped': 'DID NOT RUN', 'cancelled': 'CANCELLED', 'timeout': 'TIMED OUT'}.get(j['result'], 'NO RESULT')} {j['name']} {j['seconds']}s")
    red = []
    for j in [j for j in jobs if j["result"] == "fail"][:10]:
        text = re.sub(r"\x1b\[[0-9;]*m", "", re.sub(r"(?m)^\d{4}-\d\d-\d\dT[\d:.]+Z ", "", h.log(j["id"])))
        red += names_in(text)
        say(f"\n--- {j['name']}: last 40 lines of output ---\n" + "\n".join(text.splitlines()[-40:]))
    tree = tree_of(commit, code)
    if result == RED and not known(cfg) and here_green(commit, tree):   # the first look at a machine: it is measured, not the code
        needs = (cfg.get("checks") or {}).get("needs")
        result, why = VOID, (f"SET-UP OR TIME LIMIT? The same commit is green on a computer, and red on this new machine: {', '.join(red[:20]) or why}. Look there for a missing program, a missing database, the main branch that was not fetched, or a time limit "
                             f"that its processors do not reach" + (f". What the tests need (checks.needs): {needs}" if needs else f". Write down what the tests need: team.py setting {HUB} --key checks.needs --value '{{\"programs\": [...], \"database\": \"...\", \"branches\": [\"main\"]}}'"))
    note(role, {**record, "seconds": spent, "result": {PASSED: "pass", RED: "fail"}.get(result, "void"), "machine": machine})
    say(f"TIME {spent // 60} min {spent % 60} s on {machine}" + (f", {spent / 60 * float(c['per_minute']):.2f}" if c["per_minute"] else "") + f"; {month_line(cfg)}")
    if over == "no machine":
        say(f"NO MACHINE with the label {c['label']} took the run within {c['wait_minutes']} minutes: it is off, or it is full. The run was ended.")
        return NOBODY
    facts = "|".join([f"host={re.sub(r'[^A-Za-z0-9.-]', '-', machine)[:60]}", f"commit={commit}", f"ci={mine['id']}", f"url={mine['url']}", f"place=CI {plain(c['label'], 40)}"] + ["void=ci"] * (result == VOID) + [f"for={purpose}"] * bool(purpose)
                     + ["failed=" + ";".join(plain(j["name"], 60) for j in jobs if j["result"] == "fail")] * (result == RED))
    if result == VOID:
        say(f"NOT A RESULT: {why}. It counts neither for nor against the task")
    elif new_machine(commit, tree):
        say(f"NOT COUNTED YET: {new_machine(commit, tree)}")
    say(f"RUN on the CI machine {machine}, {mine['url']}. Give the facts of this run to its record: team.py checked <role> <task> --commit {commit} --result <pass|fail|void> --command \"{kind}\" --minutes {(spent + 59) // 60} --run \"{facts}\"")
    return result


def branches(code, c):
    """[(branch, its commit there, the run of the kit it belongs to or None)] of the check branches on the code host."""
    remote = remote_of(code, c.get("repository") or "-") if code else ""
    mine = {r["branch"]: r for r in runs()}
    listed = git(code, "ls-remote", "--heads", remote, f"refs/heads/{c['prefix']}*") if remote else ""
    return remote, [(ref[len("refs/heads/"):], tip, mine.get(ref[len("refs/heads/"):])) for tip, ref in (l.split("\t") for l in (listed or "").splitlines())]


def ended(run):
    """Is this run over and written down: recorded for a task, or no result at all?"""
    return run["result"] == "void" or bool(run["result"]) and any(r.get("ci") == run["run"] for r in checks_of())


def cmd_ci(a):
    """Where the heavy checks run, what the CI machine cost this month, and the check branches. With --where the coordinator changes it; nothing else has to be done to go back."""
    cfg = settings()
    c, code = ci(cfg), code_folder(a.root)
    typed = {k: getattr(a, k) for k in ("repository", "workflow", "label", "month_most", "per_minute", "jobs") if getattr(a, k) is not None}
    if (a.where or typed or a.may_push) and a.role != HUB:
        raise Refused("Only the coordinator changes where the heavy checks run")
    if a.may_push:
        if len((a.owner_said or "").split()) < 1:
            raise Refused(f"It is the owner's to allow: ask \"May this team push branches that begin with {c['prefix']}, and nothing more? They hold one commit each for a check, never the main branch and never with force.\", then: team.py ci {HUB} --may-push --owner-said \"<the answer>\"")
        cfg.setdefault("checks", {}).setdefault("ci", {})["may_push"] = {"prefix": c["prefix"], "owner_said": a.owner_said, "time": now()}
        save(cfg)
        journal(a.role, "setting", key="checks.ci.may_push")
        return print(f"RECORDED: checks.sh may push new branches that begin with {c['prefix']}. Pushes to the main branch and pushes with force stay refused. Taken back: team.py setting {HUB} --key checks.ci.may_push --value '{{}}'")
    if a.measure:
        if a.role != HUB or not (a.owner_said or "").strip() or len(a.measure.split()) < 3:
            raise Refused(f"To take the machine as the measure is the owner's to say, and the {HUB} records it with the reason in three words or more: team.py ci {HUB} --measure \"<why no computer of the team can run the tests>\" --owner-said \"<the owner's words>\"")
        if lack(c):
            raise Refused(lack(c))
        cfg.setdefault("checks", {}).setdefault("ci", {})["measure"] = {"repository": c["repository"], "label": c["label"], "why": a.measure, "owner_said": a.owner_said, "time": now()}
        save(cfg)
        journal(a.role, "setting", key="checks.ci.measure")
        return print(f"RECORDED: a result of the machine {c['label']} counts without a run on a computer of the team. It still has to be green. Another machine is compared anew. Taken back: team.py setting {HUB} --key checks.ci.measure --value '{{}}'")
    if a.where or typed:
        checks = cfg.setdefault("checks", {})
        if typed:
            checks["ci"] = {**(checks.get("ci") or {}), **typed}
        if a.where:
            checks["where"] = a.where
        if a.where in ("ci", "ci-then-local") and lack(ci(cfg)):
            raise Refused(lack(ci(cfg)))
        if ci(cfg)["month_most"] and not ci(cfg)["per_minute"]:
            raise Refused("A ceiling for the month needs the price of one minute: --per-minute <money>; without it nobody can add up what the runs cost. A machine that costs the same whether it runs or not: --month-most 0")
        save(cfg)
        journal(a.role, "setting", key="checks.where")
        emit("setting", a.role, ["checks", "where"])
        c = ci(cfg)
    if (a.clean or a.branches) and not (code and c.get("repository") and remote_of(code, c["repository"])):
        raise Refused("The check branches are read through the working copy of the code, and " + ("the settings name no repository (checks.ci.repository)" if not c.get("repository") else f"no remote of {code} is {c['repository']}" if code else "no such copy was found here: --root <the folder of the code>"))
    if a.clean:
        remote, found = branches(code, c)
        gone = [b for b, tip, r in found if r and r["commit"] == tip and ended(r)]
        kept = [b for b in gone if git(code, "push", "-q", remote, f":refs/heads/{b}", limit=60) is None]
        for b in gone:
            print(f"DELETED {b}" if b not in kept else f"NOT DELETED {b}: the code host refused it. A person types: git push {remote} --delete {b}")
        return print(f"{len(gone) - len(kept)} check branches of the kit whose run is recorded are deleted; {len(found) - len(gone) + len(kept)} stay.")
    print(f"HEAVY CHECKS run {quoted(where('full', cfg))}" + "".join(f", {k} {quoted(where(k, cfg))}" for k in KINDS[1:] if where(k, cfg) != where("full", cfg)) + {"local": ": on this computer", "ci": ": on the CI machine alone", "ci-then-local": ": on the CI machine, and on this computer when it does not answer"}[where("full", cfg)])
    if c.get("repository"):
        print(f"CI {c['repository']}, workflow {c.get('workflow')}, machine {c.get('label')}. " + month_line(cfg) + ".")
        if where("full", cfg) != "local" and not (c.get("may_push") or {}).get("prefix") == c["prefix"]:
            print(f"The right to push {c['prefix']}* is not given yet. Ask the owner, then: team.py ci {HUB} --may-push --owner-said \"<the owner's words>\"")
        for b, tip, r in branches(code, c)[1] if a.branches and code else []:
            print(f"BRANCH {b} at {tip[:12]}: " + ("not made by the kit, so it is left alone" if not r else "recorded, team.py ci " + a.role + " --clean deletes it" if ended(r) else "its run is not recorded yet"))
    for r in runs()[-5:]:
        print(f"RAN {r['time']} {r['kind']} on {r['commit'][:12]}: {r['result'] or 'not ended'}, {r['seconds'] // 60} min, {r['url']}")


def doctor_lines(out, cfg, code):
    c, ways = ci(cfg), {k: where(k, cfg) for k in KINDS}
    if set(ways.values()) == {"local"}:
        return out("ok", "the heavy checks run on this computer (team.py ci coordinator --where ci sends them to a CI machine)")
    out("ok", "the heavy checks run: " + ", ".join(f"{k} {w}" for k, w in ways.items()))
    if lack(c):
        return out("FAULT", lack(c))
    h = host(c)
    if h.signed_in():
        return out("FAULT", f"the sign-in to the code host does not work for {c['repository']}: {h.signed_in()}. A person signs in on this computer once (gh auth login)")
    out("ok", f"the sign-in works for {c['repository']}")
    hand = h.by_hand(c["workflow"])
    out({True: "ok", False: "FAULT"}.get(hand, "NOTE"), f"the workflow {c['workflow']} " + {True: "can be started by hand", False: "cannot be started by hand: it is not on the default branch of the code host, or it has no trigger workflow_dispatch"}.get(hand, "could not be read, so nobody knows whether it can be started by hand"))
    labels = h.machines()
    out("NOTE" if labels is None else "ok" if c["label"] in labels else "FAULT", f"the machine label {c['label']}: " + ("not checked, this sign-in may not list the machines" if labels is None else "a machine has it" if c["label"] in labels else f"no machine of the repository has it (there are: {', '.join(labels) or 'none'}; one of the organization or of the code host itself is not in that list)"))
    out("ok" if (c.get("may_push") or {}).get("prefix") == c["prefix"] else "NOTE", f"branches that begin with {c['prefix']}: " + ("the owner allowed the push" if (c.get("may_push") or {}).get("prefix") == c["prefix"] else "the owner has not allowed the push yet, so a person pushes each one (team.py ci coordinator --may-push)"))
    if measure(c):
        out("NOTE", f"the machine {c['label']} is the measure by the owner's word, and nobody compared it with a computer: {measure(c)['why']}")
    if c["month_most"] and not c["per_minute"]:
        out("FAULT", "checks.ci.month_most is set and checks.ci.per_minute is not, so nobody can add up the cost")
    remote, merge = remote_of(code, c["repository"]), cfg.get("merge") or {}
    main, dev = merge.get("main") or "main", merge.get("dev") or "dev"
    far = git(code, "rev-list", "--count", f"refs/remotes/{remote}/{main}..refs/remotes/{remote}/{dev}") if remote else None
    if far and int(far) > 200:
        out("NOTE", f"the branch {main} on the code host is {far} commits behind {dev}: a check that compares with {main} gives a wrong red on the machine")
    missing = [p for p in ((cfg.get("checks") or {}).get("needs") or {}).get("programs") or [] if not which(p)]
    if missing:
        out("NOTE", f"programs of checks.needs that are not on this computer: {', '.join(missing)}")


if __name__ == "__main__":   # asked by checks.sh: where <kind> | run <kind> <commit> <role> <for>
    try:
        if sys.argv[1] == "where":
            print(where(sys.argv[2]))
        else:
            sys.exit(run_there(*sys.argv[2:6]))
    except Refused as why:
        sys.exit(print(f"REFUSED {why}", file=sys.stderr) or 2)
