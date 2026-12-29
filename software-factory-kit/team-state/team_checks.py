"""The record of a run of a check: which tree it ran on, how it ended and what the computer was doing (load, wait, host),
so that the same tree is not checked twice and the state of the computer is a fact of the record, not a live reading.
This module alone writes checked/."""
from team_core import ROOT, Refused, aged, card_of, dump, emit, load, now, records
from team_short import shorten
import re
import subprocess

REVIEW = "review"   # the command of a second look at a commit that has a PASS


def tree_of(commit, root=None):
    from team_roles import code_folder
    folder = root or code_folder(None)
    if not folder:
        return ""
    got = subprocess.run(["git", "-C", str(folder), "rev-parse", "-q", "--verify", commit + "^{tree}"], capture_output=True, text=True)
    return got.stdout.strip() if got.returncode == 0 else ""


def struck_out():
    """The proofs and runs that were made with more than was allowed: they count for nothing."""
    if not any((ROOT / "owner").glob("Q*.json")):   # no question, no permission: nothing is read
        return set()
    return {m["strikes"] for m in records("message") if m.get("strikes")}


def proofs_of(task=None):
    """The records of the proofs of one task, or of all, in the order they were made."""
    lost = struck_out()
    return sorted((p for p in map(load, (ROOT / "proofs").glob("*.json")) if task in (None, p["task"]) and p["id"] not in lost), key=lambda p: (p["at"], p["id"]))


def checks_of(task=None):
    folder = ROOT / "checked"
    lost = struck_out() if folder.exists() else ()
    return [r for r in (load(p) for p in sorted(folder.glob("*.json")) if p.stem not in lost) if task in (None, r.get("task"))] if folder.exists() else []


def waited(r):
    """The seconds a run waited for its place; a record of an earlier version names them waited_seconds."""
    return r.get("wait_seconds", r.get("waited_seconds"))


def load_text(r, lead=""):
    """The load of the computer at one recorded run, in words; empty when the record holds none."""
    if r.get("load") is None:
        return ""
    return (f"{lead}load {r['load']:g}" + (f" on {r['processors']} processors" if r.get("processors") else "") + (f" of {r['host']}" if r.get("host") else "")
            + (f", waited {waited(r)} s for a place" if waited(r) is not None else ""))


def newest_load():
    """The newest recorded run that names the load of its computer, or None."""
    runs = [r for r in checks_of() if r.get("load") is not None]
    return max(enumerate(runs), key=lambda p: (p[1].get("time", ""), p[0]))[1] if runs else None   # of two in one minute, the later in the folder


def computers(since=""):
    """For each computer the records name (host): the newest load and processors, the longest wait and the count of runs
    that were NOT A RESULT since the given time. [(host, newest record, longest wait, void runs)]. Records only: never the live queue."""
    out = {}
    for r in checks_of():
        if r.get("load") is not None or r.get("host"):
            out.setdefault(r.get("host") or "not named", []).append(r)
    return [(host, max(enumerate(runs), key=lambda p: (p[1].get("time", ""), p[0]))[1], max((waited(r) or 0 for r in runs), default=0),
             sum(r["result"] == "void" and r.get("time", "") >= since for r in runs)) for host, runs in sorted(out.items())]


def run_facts(text):
    """The facts of one run as checks.sh prints them (--run "load=..|processors=..|waited=..|host=..|disk=..|commit=..|changed=..|timed=..|void=disk|for=..|slow=a;b|reruns=test:first:second;...")."""
    out = {}
    for part in [p for p in str(text or "").split("|") if p.strip()]:
        key, eq, value = part.partition("=")
        key, value = key.strip(), value.strip()
        try:
            if key in ("load",):
                out["load"] = float(value)
            elif key == "commit" and re.fullmatch(r"[0-9a-f]{7,64}", value):   # the commit that was tested, and how many files differed from it there
                out["commit"] = value
            elif key in ("processors", "waited", "disk", "changed"):
                out[{"waited": "wait_seconds", "disk": "disk_free_gb"}.get(key, key)] = int(value)
            elif key == "void" and value == "disk":
                out["void"] = value
            elif key == "host":
                out["host"] = value[:60]
            elif key == "timed":
                out["tests_timed"] = "yes" if value == "yes" else "no"
            elif key == "for":
                out["for"] = value
            elif key == "place":
                out["place"] = value[:200]
            elif key == "skipped":   # an empty list: the project's command looked, and no test was skipped
                out["skipped"] = [v.strip() for v in value.split(";") if v.strip()]
            elif key == "slow":
                out["slow"] = [v.strip() for v in value.split(";") if v.strip()]
            elif key == "reruns":
                out["reruns"] = [dict(zip(("test", "first", "second"), (x.strip() for x in v.split(":")))) for v in value.split(";") if v.count(":") == 2]
            else:
                raise ValueError(key)
        except ValueError:
            raise Refused(f"--run holds the facts of a run as checks.sh prints them in its RUN line; '{part}' is none of them (load, processors, waited, host, disk, commit, changed, timed, void, for, slow, reruns, place, skipped)")
    return out


def ran_on(a, facts):
    """A result is recorded for the commit that was tested, and for no other: the facts of the run name it. Where the project
    names its check commands, a pass or a fail without them is refused, because nobody can say what was tested."""
    from team_settings import setting
    tested, changed = facts.pop("commit", ""), facts.get("changed")
    if a.result == "void":
        return
    if tested and not (len(a.commit) >= 7 and tested.startswith(a.commit) or a.commit.startswith(tested)):   # an id may be written short
        raise Refused(f"This run tested commit {tested[:12]}, not {a.commit}: a result is recorded only for the commit it was made on. Run the check in a copy of that commit "
                      f"(team.py copy {a.role} {a.task.split(',')[0]} --commit {a.commit}), or record this run for its own commit")
    if changed:
        raise Refused(f"This run is no result for commit {a.commit}: {changed} files there were not as in the commit. Commit what belongs to it, name in .gitignore what a run makes itself, or run the check in a clean copy "
                      f"(team.py copy {a.role} {a.task.split(',')[0]} --commit {a.commit})")
    if not tested and (setting("checks") or {}).get("quick" if a.command == "quick" else "full"):
        raise Refused("This record does not say which commit was tested. Run the check with checks.sh in a copy of the commit, and give the facts of its RUN line to the record: "
                      "--run \"<the facts it printed>\"")


def whole(run):
    """Is this a run of the full check? One of the quick check is, where the project's two commands are the same: the same steps on the same files are never owed twice."""
    from team_settings import setting
    checks, command = setting("checks") or {}, str(run.get("command") or "")
    return not command.startswith("journey ") and (command != "quick" or bool(checks.get("full")) and set((checks.get("quick") or {}).values()) >= set(checks["full"].values()))


def passed_on(task, tree, commit, command=None, place=None):
    """The pass records of a task on a tree (or, where no tree was read, on the commit), of one command and one place when they are named."""
    return [r for r in checks_of(task) if r["result"] == "pass" and (tree and r.get("tree") == tree or r["commit"] == commit) and command in (None, r.get("command"))
            and (not place or r.get("place", place) == place)]


def show_line(task, found):
    passed = sorted({r["tree"] or r["commit"] for r in found if r["result"] == "pass"})
    return f"{len(found)} runs recorded for task {task}. " + (f"A pass is recorded for {', '.join(passed)}: on the same tree do not run the full check again; "
                                                              "run only what your role adds." if passed else "No pass is recorded: the full check is still to run.")


def disk_room():
    """(free disk, floor) of this computer in MB. The floor is the one of gate.sh: the smaller of disk_floor_gb and a
    twentieth of the disk; 0 turns it off."""
    import os
    import shutil
    from team_settings import setting
    seen = shutil.disk_usage(str(ROOT))
    return int(os.environ.get("KIT_GATE_FREE_MB") or seen.free / 2 ** 20), int(min(setting("disk_floor_gb") * 1024, seen.total / 2 ** 20 / 20))


def disk_lines():
    """The free disk for the brief and the page, and under the floor the line that says why nothing heavy starts."""
    free, floor = disk_room()
    return [f"Disk: {aged(free // 1024)} GB free"] + ([f"DISK {aged(free // 1024)} GB free, the floor is {floor // 1024}: no check and no heavy run starts on this computer until there is room. "
                                                 "Take away copies you do not need (team.py copies <role> --remove-ended) and build folders you made; records are still saved"] if free < floor else [])


def queue_state():
    """What the gate of this computer knows of the runs on it: [(place or wait, class, role, what, seconds)]. The gate alone reads its folder."""
    gate = ROOT / "checks.sh"
    if not gate.exists():
        return []
    try:
        got = subprocess.run(["bash", str(gate), "queue", "--lines"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as why:
        print(f"NOTE who has a place in the queue of this computer cannot be read ({type(why).__name__}): ../state/checks.sh queue")
        return []
    rows = [line.split("|") for line in got.stdout.splitlines() if line.count("|") == 4]
    return [(*r[:4], int(r[4])) for r in rows]


def queue_lines():
    """One line for a run that has its place for more than twice as long as such a run usually takes (the median of the recorded
    runs of that command; where there is none, the time limit). Silent otherwise."""
    from statistics import median
    from team_settings import CHECK_SECONDS, settings
    rows, out = queue_state(), []
    waits = sum(r[0] == "wait" for r in rows)
    for kind, _, role, what, seconds in rows:
        if kind != "place":
            continue
        took = [r["minutes"] * 60 for r in checks_of() if r.get("command") == what and r["result"] != "void" and r.get("minutes")]
        usual = median(took) if took else (settings().get("checks") or {}).get("time_limit_seconds", CHECK_SECONDS)
        if seconds > 2 * usual:
            out.append(f"QUEUE: {role} has the place for {aged(seconds // 60)} min ({what}), usual {max(1, round(usual / 60))}; {waits} wait. Look at that run: it may hang. ../state/checks.sh queue shows all")
    return out


def queue_used(minutes=60):
    """How many of the last minutes the queue was in use, from the records of the full runs: a run recorded for several tasks counts
    once, and runs side by side count as one. The number of the busiest computer. (minutes, its name)"""
    import time
    end, spans = time.time(), {}
    for r in checks_of():
        if r.get("command") != "quick" and r.get("minutes") and r.get("at", 0) > end - minutes * 60:
            spans.setdefault(r.get("host") or "", {})[r.get("run") or r["at"]] = (max(r["at"] - r["minutes"] * 60, end - minutes * 60), r["at"])
    best = (0, "")
    for host, runs in spans.items():
        used, till = 0, 0
        for start, stop in sorted(runs.values()):
            used, till = used + max(0, stop - max(start, till)), max(till, stop)
        best = max(best, (round(used / 60), host))
    return best


def used_line():
    """The use of the queue for the cycle and the page; "" where no full run was recorded in the last hour."""
    used, host = queue_used()
    return "" if not used else (f"QUEUE used {aged(used)} of the last 60 minutes" + (f" on {host}" if host else "")
                                + (": more work in progress brings nothing until this falls" if used >= 50 else ""))


def cmd_checked(a):
    """Record one run of a check on a commit, or show the runs of a task so that nobody runs it twice on one tree."""
    if a.may:   # asked by checks.sh before it takes a place
        from team_roles import full_lack
        if a.may == "full" and full_lack(a.role):
            raise Refused(full_lack(a.role))
        return
    if a.show:
        from team_roles import task_id
        a.task = task_id(a.show, "task id")
        found = checks_of(a.task)
        for r in found:
            print(f"CHECKED task {r['task']} commit {r['commit']} tree {r['tree'] or 'not read'}: {'NOT A RESULT' if r['result'] == 'void' else r['result']} by {r['by']}, {r['minutes']} minutes, {r['time']}: {r['command']}"
                  + load_text(r, "; ") + (f"; on {r['place']}" if r.get("place") else "") + (f"; skipped {len(r['skipped'])}" if "skipped" in r else "; skipped: not known" if r["command"] != "quick" else "") + (f"; slow: {', '.join(r['slow'])}" if r.get("slow") else "") + (f"; run again alone: {', '.join(x['test'] for x in r['reruns'])}" if r.get("reruns") else ""))
        print(show_line(a.task, found))
        return
    form = "team.py checked <role> <task> --commit <id> --result pass|fail|void --command \"...\" --minutes N --run \"<the facts checks.sh printed>\""
    if not a.role or not a.task:
        raise Refused(f"{form}, or team.py checked --show <task>")
    tasks = [t.strip() for t in a.task.split(",") if t.strip()]   # one run of the merger may cover several tasks: one record for each, with the same run id
    for task in tasks:
        if not (ROOT / f"tasks/{task}.json").exists():
            raise Refused(f"There is no card of task {task}")
    if not a.commit or a.result not in ("pass", "fail", "void") or not a.command or a.minutes is None or a.minutes < 0:
        raise Refused(f"A check run names its commit, result, command and minutes: {form}")
    if a.command == REVIEW and (a.result != "fail" or not (a.body or "").strip() or a.role in [card_of(t).get("builder") for t in tasks] or len(tasks) > 1):
        raise Refused("A second look at a commit that has a PASS is recorded when it says no: --command review --result fail --body \"<each defect>\", for one task, by a role that did not build it. A second yes needs no record")
    facts = run_facts(getattr(a, "run", None))
    for key, value in (("load", getattr(a, "load", None)), ("processors", getattr(a, "processors", None)), ("wait_seconds", getattr(a, "waited", None))):
        if value is not None and (key != "processors" or value):
            facts[key] = value
    load, procs = facts.get("load"), facts.get("processors")
    if a.result == "fail" and load is not None and procs and load > procs:
        raise Refused(f"NOT A RESULT: this run was made at load {load:g} on {procs} processors, so a failure or a time-out of it says nothing about task {a.task}. "
                      "It is not recorded as a fail. Run the full check again (checks.sh waits for a place) and record that run; this one is recorded as what it is with --result void")
    if a.result == "fail" and facts.get("void") == "disk":
        raise Refused(f"NOT A RESULT: the disk was full in this run, so a failure of it says nothing about task {a.task}. "
                      "It is not recorded as a fail. Make room, run the check again and record that run; this one is recorded as what it is with --result void")
    if a.command != REVIEW:   # a review reads: there is no run whose facts could name the commit
        ran_on(a, facts)
    tree = tree_of(a.commit, a.root)
    for task in tasks:   # one record for each tree and command: a second pass on the same tree is a run nobody needed
        if a.result == "pass" and passed_on(task, tree, a.commit, a.command, facts.get("place")):
            raise Refused(f"Task {task} has a pass of this check on this tree already ({passed_on(task, tree, a.commit, a.command, facts.get('place'))[0]['by']}). " + show_line(task, checks_of(task)))
    write_run(a.role, tasks, a.commit, tree, a.result, a.command, a.minutes, facts, a.body)


def write_run(role, tasks, commit, tree, result, command, minutes, facts, body=""):
    """Write one run, a record for each task it covers, and tell those that wait for it."""
    import time
    stamp, tail = now(), "\n".join((body or "").strip().splitlines()[-40:])[-4000:]
    run = f"{role}-{stamp}-{commit[:12]}"
    for task in tasks:
        name = f"checked/{task}--{role}--{commit[:12]}"
        mine = [r for r in checks_of(task) if r["by"] == role and r["commit"][:12] == commit[:12]]
        if any(r.get("command") != command or r.get("place") != facts.get("place") or r["result"] == "void" or result == "void" for r in mine):   # another command or place, or a run that was no result: its own record
            name += f"--{len(mine) + 1}"
        dump(name + ".json", {"task": task, "commit": commit, "tree": tree, "result": result, "command": command, "minutes": minutes, "by": role,
                              "time": stamp, "at": round(time.time(), 3), "run": run,   # seq: the newest message of the task this run comes after
                              "seq": max((m.get("seq", 0) for m in records("message") if m["task"] == task), default=0), **({"body": tail} if tail else {}), **({"tasks": tasks} if len(tasks) > 1 else {}), **facts})
    what = "NOT A RESULT (it counts neither for nor against the task)" if result == "void" else result
    print(f"Check run of task {', '.join(tasks)} recorded: {what} on commit {commit}" + (f", tree {tree}" if tree else ", tree not read (no code folder: --root <code folder>)") + ".")
    for task in tasks:
        emit("began", role, task)
    if result == "pass" and facts.get("skipped"):
        emit("skipped", tasks, commit)
    if result == "fail":
        emit("check-failed", role, tasks)


def probe(cfg, name, code, *args, **env):
    """The lines one of the project's own probe commands prints (checks.<name>), run in the code folder; None when the
    project names no such command or it does not answer in a minute."""
    import os
    command = str((cfg.get("checks") or {}).get(name) or "").strip()
    if not command:
        return None
    try:
        got = subprocess.run(["bash", "-c", command, name, *args], cwd=str(code), capture_output=True, text=True, timeout=60, env={**os.environ, **env})
    except (OSError, subprocess.TimeoutExpired) as why:
        print(f"NOTE the project's command checks.{name} gave no answer ({type(why).__name__}), so what it would say is not checked")
        return None
    return [line.strip() for line in got.stdout.splitlines() if line.strip()]


def prepare_note(out, cfg):
    """What may be missing when the first proof ended with a red run without a fault, so that nobody searches for it."""
    if (ROOT / ".proof-red").exists() and not (cfg.get("checks") or {}).get("prepare"):
        out("NOTE", "a proof ended because its test was not green without the fault, and the project names no command that makes a fresh copy ready to run: a copy holds only what git holds, "
                    f"so installed packages and generated files are missing there. Name it: team.py setting coordinator --key checks.prepare --value \"<the command that links or installs them>\"")


def listed(cfg, code):
    """({full check: the tests it would start, None when nobody can tell}, [why not]), by the project's own command checks.list_probe. Nothing is run. A command that
    fails is no empty list, also in the middle of a pipe: a part that drops out in silence is what only the joining step would notice."""
    import os
    checks, found, faults = cfg.get("checks") or {}, {}, []
    command = str(checks.get("list_probe") or "").strip()
    for name, line in (checks.get("full") or {}).items() if command else ():
        try:
            got = subprocess.run(["bash", "-o", "pipefail", "-c", command, "list_probe", name], cwd=str(code), capture_output=True, text=True, timeout=60, env={**os.environ, "KIT_CHECK_NAME": name, "KIT_CHECK_COMMAND": line})
        except (OSError, subprocess.TimeoutExpired) as why:
            found[name] = None
            faults.append(f"the part {name}: checks.list_probe gave no answer ({type(why).__name__})")
            continue
        names, said = [one.strip() for one in got.stdout.splitlines() if one.strip()], got.stderr.strip()
        bad = got.returncode > 1 and got.returncode != 141 or got.returncode == 1 and not names and said   # 1 without a word: a search that found nothing; 141: the end of a pipe that had enough
        found[name] = None if bad else names
        if bad:
            faults.append(f"the part {name}: checks.list_probe ended with code {got.returncode}: {shorten((said.splitlines() or ['no reason was given'])[-1], 200)}")
    return found, faults


def dry_join(cfg, code):
    """The parts of the full check, joined as lists before anything runs: (a line, True when they can be joined). ("", True) without a command that lists them."""
    found, faults = listed(cfg, code)
    if not found:
        return "", True
    if faults:
        return "PARTS CANNOT BE JOINED: " + "; ".join(faults), False
    every = {one for names in found.values() for one in names}
    if not every:
        return f"PARTS CANNOT BE JOINED: checks.list_probe names no test in any part ({', '.join(found)})", False
    none = [name for name, names in found.items() if not names]
    twice = sorted(one for one in every if sum(one in names for names in found.values()) > 1)
    return f"PARTS {len(every)} tests in {len(found)} part{'s' if len(found) > 1 else ''}, listed and joined, none run" + (f"; no test in {', '.join(none)}" if none else "") + (f"; {len(twice)} in more than one part: {', '.join(twice[:3])}" if twice else ""), True


def chained(cfg):
    """[(full check, how many steps)] of those that are a chain of steps in one command: a step after a red one does not run, so its own fault stays hidden behind the other."""
    out = []
    for name, line in ((cfg.get("checks") or {}).get("full") or {}).items():
        plain = re.sub(r"\"[^\"]*\"|'[^']*'", "x", str(line))
        steps = [one for one in re.split(r"&&|;|\n", plain) if one.strip() and not re.match(r"\s*(cd|export|set|source|\.|exit)\b|\s*\. |\s*\w+=\S*\s*$", one)]
        out += [(name, len(steps))] if len(steps) > 1 else []
    return out


def probe_lines(out, code, cfg):
    """What the project's probes say about its check commands, for team.py doctor --code. Without a probe the line says: not checked."""
    full = (cfg.get("checks") or {}).get("full") or {}
    limit = probe(cfg, "limit_probe", code)
    if limit is None:
        out("NOTE", "the check command's own time limit for each test: not checked (the project names no command that prints it: setting checks.limit_probe)")
    else:
        out("NOTE", f"the check command's own time limit for each test is the framework's default ({limit[0] if limit else 'nothing printed'} s); name it in the project, "
                    "so that a test on a busy computer does not end at a limit nobody chose")
    for name, steps in chained(cfg):
        out("NOTE", f"the full check {name} runs {steps} steps one after another in one command: a step after a red one may not run, and its own fault stays hidden. Give each step that needs nothing of the others a name of its own (checks.full): they run side by side and each one reports")
    if len(full) < 2:
        return
    found, faults = listed(cfg, code)
    lists = [found.get(name) for name in full]
    if faults:
        out("FAULT", "the parts of the full check cannot be joined: " + "; ".join(faults))
        return
    if any(one is None for one in lists):
        out("NOTE", f"{len(full)} full commands are set ({', '.join(full)}); whether they start the same tests: not checked (the project names no command that prints "
                    "the tests a command would start: setting checks.list_probe). One full command is the rule: every role runs the same one")
        return
    names = list(full)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            both = len(set(lists[i]) & set(lists[j]))
            out("NOTE" if both else "ok", f"the two full commands {names[i]} and {names[j]} start {both} of the same tests" + (": each run of both runs them twice. Keep one full command, or take the shared tests out of one" if both else ""))
