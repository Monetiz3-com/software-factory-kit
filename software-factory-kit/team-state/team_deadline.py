"""Will the work be done at a given time, and what has to change. The owner names a release and a time (team.py deadline); the tool takes the tasks of that release, the hours that this project's own
finished tasks took, and the chats at work, and asks the model of team_limits: which of the five limits is the narrowest, how probable the time is, and which smallest set of changes meets it. The record holds
the owner's word alone. The answer is computed again when a save changed the plan, kept on this computer for the pages that ask, and while the time is not probable the coordinator owes the one next change."""
import hashlib
import json
from datetime import timedelta

from team_agent import able, seen_now
from team_checks import checks_of
from team_core import HUB, REPORT, ROOT, VERIFY, Refused, dump, finished, journal, load, now, on, over, put, read_time, records
from team_depth import depth_of, needs_face, risk_of
from team_evid import ends_after, list_steps
from team_help import limit
from team_hist import events, in_order
from team_limits import HELD, RUNS, limits, met, middle, model, search
from team_owner import hold
from team_queue import chain_behind
from team_release import closure, current, links, makers
from team_roles import folder_command, kind_of, list_roles, settle_role
from team_settings import setting, settings

FEW = 20      # finished tasks below which the hours of a project say little
REST = 8      # hours without a list between two lists: the team rested, and that is no time of work
ASSUMED = {"list": .5, "build": 2.0, "review": .5, "close": .2}   # said as assumed wherever nothing was measured yet
KEEP = ".deadline"
NAMES = {"lists": "lists", "hands": "hands", "chain": "the chain", "long tasks": "long tasks", "computer": "the computer"}


def hours_between(a, b):
    return max(0.0, (b - a).total_seconds() / 3600)


def measured(cards):
    """{"list", "build", "review", "close": hours of each finished task, "n": finished tasks} from the journals. A card that waits for a busy chat is no work: a piece begins when the card came or when that chat had given away the one before."""
    done, pieces, close = {c["task"] for c in cards if finished(c)}, {REPORT: {}, VERIFY: {}}, {}
    for task, lines in events().items():
        if task not in done:
            continue
        here = None
        for line in in_order(lines):
            at = read_time(line.get("time"))
            if at is None:
                continue
            if here and here[0] != (line.get("step"), line.get("held_by")):
                (step, who), since = here
                if step in pieces:
                    pieces[step].setdefault(who, []).append((at, since, task))
                here = None
            here = here or ((line.get("step"), line.get("held_by")), at)
            if step_in(line, VERIFY):
                close[task] = [None, None]
            elif task in close and close[task][0] is None:
                close[task][0] = at
            if finished(line) and task in close:
                close[task][1] = close[task][1] or at
    out = {"n": len(done), "close": [hours_between(*x) for x in close.values() if None not in x]}
    for name, step in (("build", REPORT), ("review", VERIFY)):
        per = {}
        for found in pieces[step].values():
            before = None
            for end, since, task in sorted(found):
                per[task] = per.get(task, 0.0) + hours_between(max(since, before) if before else since, end)
                before = end
        out[name], out[f"{name} of"] = list(per.values()), per
    writers = list_roles("writer") or [settle_role()]
    ready = {e["task"]: read_time(e["time"]) for e in records("journal") if e.get("event") in ("list-final", "list-read") and e.get("task") and read_time(e.get("time"))}
    times = sorted(ready.values())
    gaps = [hours_between(a, b) for a, b in zip(times, times[1:])]
    out["list"], out["lists"] = [g * len(writers) for g in gaps if g < REST], len(ready)
    return out


def step_in(line, step):
    return line.get("step") == step


def runs_each():
    """The hours of test runs for one task: every recorded run once, divided by the tasks that have one."""
    runs = {r.get("run") or (r.get("by"), r.get("time"), r.get("commit")): r for r in checks_of() if r.get("result") != "void"}
    tasks = {r.get("task") for r in checks_of()}
    return sum(r.get("minutes") or 0 for r in runs.values()) / 60 / len(tasks) if tasks else 0.0


def world_of(record, cards=None):
    """(the world of the model for this release, what was measured, the facts beside it)."""
    cards = list(records("card")) if cards is None else cards
    by, found, seen, memo = {c["task"]: c for c in cards}, closure(record["targets"], cards), seen_now(cards, []), {}
    was, made, how = measured(cards), makers(cards), {"review": "build", "pass": "review"}.get((settings().get("work") or {}).get("needs_from"), "done")
    tasks, held = {}, []
    for t in found["tasks"]:
        c = by.get(t)
        if not c or over(c):
            continue
        step, since = c["step"] if c["status"] != "Specified" else "", read_time((c.get("begun") or {}).get("at") or c.get("updated"))
        phase = "build" if not step or int(step[0]) <= 3 else "review" if int(step[0]) <= 5 else "close"
        steps = [] if step else list_steps(c)
        tasks[t] = {"phase": "list" if steps else phase, "listed": not steps, "lane": str(c.get("lane") or ""), "deep": depth_of(c) == "deep" and not risk_of(c),
                    "spent": round(hours_between(since, read_time(now())), 1) if step in (REPORT, VERIFY) and since else 0,
                    "links": [(n, "face" if n in needs_face(c) else how) for n, kind, _ in links(c, made) if kind != "passes after" and n in by and not over(by[n])], "after": [n for n in ends_after(c) if n in by and not over(by[n])]}
        held += [t] if any(kind in ("question", "person", "blocked", "limit") for kind, *_ in hold(c, memo)) else []
    at_work = [r for r in {*seen["status"], *(settings().get("roles") or {})} if able(r, seen)]
    hands = {("reviewer", ""): sum(kind_of(r) == "reviewer" for r in at_work), ("writer", ""): max(1, len([r for r in list_roles("writer") if r in at_work]))}
    for r in at_work:
        if kind_of(r) == "builder":
            lane = str(((settings().get("roles") or {}).get(r) or {}).get("lane") or "")
            hands["builder", lane] = hands.get(("builder", lane), 0) + 1
    hours = {k: was[k] or [v] for k, v in ASSUMED.items()}
    deep = [h for t, h in was["review of"].items() if depth_of(by[t]) == "deep"]
    plain = [h for t, h in was["review of"].items() if depth_of(by[t]) == "standard"]
    helps = {k: limit(f"{k}_hours") for k in ("build", "review") if limit(f"{k}_hours")}
    world = {"tasks": tasks, "hands": hands, "hours": hours, "run": runs_each(), "places": (settings().get("checks") or {}).get("parallel") or 1, "help": helps or None,
             "lighter": max(0.0, middle(deep) - middle(plain)) if deep and plain else 0, "order_only": set(found["no_reason"]), "behind": chain_behind(cards)[0]}
    return world, was, {"found": found, "held": held, "assumed": [k for k in ASSUMED if not was[k]], "cards": by}


def h(n):
    return f"{n:.1f} h" if n < 10 else f"{n:.0f} h"


def said(name, facts, was):
    """The records one limit comes from, in words."""
    if name == "lists":
        return f"{facts['bare']} tasks have no ready list, {h(facts['each'])} each ({was['lists']} lists measured), {facts['writers']} writer{'' if facts['writers'] == 1 else 's'}"
    if name == "hands":
        kind, lane = facts["who"]
        return f"{h(facts['work'])} of work for {facts['chats']} {kind}{'' if facts['chats'] == 1 else 's'}{f' of lane {lane}' if lane else ''} at work ({len(was['build' if kind == 'builder' else 'review'])} tasks measured)"
    if name == "chain":
        return f"{len(facts['path'])} tasks need each other: {' > '.join(facts['path'][:8])}{' > ...' if len(facts['path']) > 8 else ''}"
    if name == "long tasks":
        return f"the longest of {facts['near']} tasks on or near the chain, by the {len(was['build'])} measured ones" + (f": task {facts['task']}" if facts["task"] else "")
    return f"{h(facts['each'])} of test runs for each task, {facts['places']} place{'' if facts['places'] == 1 else 's'}"


def do(name, facts, world, cards):
    """The one command that widens this limit."""
    if name == "lists":
        have = list_roles("writer") or [settle_role()]
        n = 2
        while f"writer-{n}" in have:
            n += 1
        more = json.dumps([*have, f"writer-{n}"])
        return f"one more writer of lists: team.py role {HUB} --name writer-{n} --model <the model class of your {have[0]}>, then team.py setting {HUB} --key lists.writer --value '{more}'"
    if name == "hands":
        kind, lane = facts["who"]
        names = {*(settings().get("roles") or {}), *(s["role"] for s in records("status"))}
        n = 1 + sum(kind_of(r) == kind for r in names)
        return f"one more {kind}: {folder_command(f'{kind}-{n}')}" + (f" then team.py role {HUB} --name {kind}-{n} --model <its model class> --lane {lane or n}" if kind == "builder" else "")
    if name == "chain":
        pairs = [(u, t) for t, u in zip(facts["path"], facts["path"][1:]) if "done" in dict(world["tasks"][u]["links"]).get(t, "")]
        if not pairs:
            return "cut the longest task of the chain in two that run side by side: team.py plan --chain"
        u, t = min(pairs, key=lambda p: (p not in world["order_only"], p))
        return (f"task {u} needs task {t}: if that is order alone, take it off: team.py card {HUB} {u} --need-drop {t} --reason \"<why nothing of it is used>\"; "
                f"else start on its interface: the same command with --needs-interface {t}")
    if name == "long tasks":
        card = cards.get(facts["task"]) or {}
        if facts["task"] and world["tasks"][facts["task"]]["spent"]:
            return f"team.py part {card['held_by']} {facts['task']} --done \"<what is done>\" --left \"<what is left>\" --give \"<the part>\"" + (" --files <path>,<path>" if facts["phase"] == "build" else "")
        return f"cut the longest tasks before they begin, and share those in work: team.py setting {HUB} --key help.build_hours --value 4" if not world["help"] else "cut the longest open tasks of the chain into parts that run side by side (team.py plan --chain names them); those in work are shared after " + f"{h(max(world['help'].values()))}"
    return f"one more heavy run at once, or the heavy runs on another machine (team.py ci): team.py setting {HUB} --key checks.parallel --value {facts['places'] + 1}"


def in_words(change, world):
    """The set of changes, one line each."""
    out = []
    if change.get("lists"):
        out.append(f"{change['lists']} more writer{'' if change['lists'] == 1 else 's'} of lists")
    if change.get("long tasks"):
        out.append("share every task that takes longer than " + " or ".join(f"{v:g} hours of {k}" for k, v in world["help"].items()))
    if change.get("links"):
        out.append(f"start {len(change['links'])} tasks before the one they need is done, on its interface, or without it where the link is order alone: " + ", ".join(f"{u} needs {t}" for u, t in change["links"][:12]) + (" and more" if len(change["links"]) > 12 else ""))
    if change.get("proof"):
        names = [t for t, x in world["tasks"].items() if x["deep"]]
        out.append(f"proof by risk: {', '.join(names[:12])} ha{'s' if len(names) == 1 else 've'} the deep proof and touch{'es' if len(names) == 1 else ''} no risk that the project names; the standard one takes {h(world['lighter'])} less of each review")
    for (kind, lane), n in (change.get("hands") or {}).items():
        out.append(f"{n} more {kind}{'' if n == 1 else 's'}{f' for lane {lane}' if lane else ''}")
    if change.get("computer"):
        out.append(f"{change['computer']} more place{'' if change['computer'] == 1 else 's'} for heavy runs, or one run for a group of tasks")
    return out


def records_of():
    return [load(p) for p in sorted((ROOT / "deadlines").glob("*.json")) if (ROOT / "releases" / p.name).exists()] if (ROOT / "deadlines").is_dir() else []


def the_time(text):
    until = read_time(text)
    if until is None:
        raise Refused("--by is a time in UTC, YYYY-MM-DD HH:MM. Nothing was written")
    return until


def look(record):
    """{"text": the line of the coordinator or "", "met": in how many of 100 runs} for one deadline, computed once for each state of the plan and half hour."""
    cards, release = list(records("card")), load(ROOT / f"releases/{record['name']}.json")
    until, clock = read_time(record["until"]), read_time(now())
    left = (until - clock).total_seconds() / 3600
    mark = hashlib.sha256(json.dumps([record, release["targets"], int(left * 2), sorted((c["task"], c["status"], c["step"], c["held_by"], c.get("needs"), c.get("needs_interface"), c.get("list_ready")) for c in cards), sorted(settings().get("roles") or {}),
                                      sum(1 for _ in (ROOT / "acceptance").glob("*.json")) if (ROOT / "acceptance").is_dir() else 0, settings().get("lists"), settings().get("checks")], default=str).encode()).hexdigest()
    path = ROOT / KEEP
    kept = json.loads(path.read_text()) if path.exists() else {}
    if (kept.get(record["name"]) or {}).get("mark") == mark:
        return kept, kept[record["name"]]
    world, was, beside = world_of(release, cards)
    seen = {"mark": mark, "text": "", "met": 100}
    if world["tasks"] and was["n"] >= FEW:
        n = met(model(world), left)
        name, _, facts = limits(world)[0]
        seen.update(met=n, text="" if n >= HELD else f"BEHIND: {NAMES[name]} is the narrowest place. Do: {do(name, facts, world, beside['cards'])} (release {record['name']}, {record['until']}: met in {n} of 100 runs of the model; all of it: team.py deadline {HUB} --release {record['name']})")
    kept[record["name"]] = seen
    return kept, seen


def after_save(role):
    """Asked by every save: the answer for each deadline, kept on this computer, so that the pages that follow need no second run."""
    for record in records_of():
        put(KEEP, json.dumps(look(record)[0]))


def cmd_deadline(a):
    """The release and the time (--release, --by), and what stands between them: the five limits, how probable the time is, the smallest set of changes that meets it."""
    record = current(a.release)
    if not record:
        raise Refused(f"No release is recorded, so nothing can be late. First: team.py release {HUB} <name> --targets <task or requirement>,<...>")
    path = f"deadlines/{record['name']}.json"
    if a.by:
        if a.role != HUB:
            raise Refused("The owner names the time, and the coordinator records it")
        until = the_time(a.by)
        if until <= read_time(now()):
            raise Refused(f"{a.by} is over: a time that is to be met lies ahead, in UTC. Nothing was written")
        dump(path, {"name": record["name"], "until": until.strftime("%Y-%m-%d %H:%M UTC"), "by": a.role, "time": now(), "owner_said": a.owner_said or ""})
        journal(a.role, "deadline", name=record["name"], until=a.by, **({"owner_said": a.owner_said} if a.owner_said else {}))
    if not (ROOT / path).exists():
        raise Refused(f"No time is recorded for release {record['name']}: team.py deadline {HUB} --release {record['name']} --by \"YYYY-MM-DD HH:MM\" (UTC)")
    until = the_time(load(ROOT / path)["until"])
    world, was, beside = world_of(record)
    within = (until - read_time(now())).total_seconds() / 3600
    print(f"RELEASE {record['name']}: {len(world['tasks'])} tasks open, {h(max(0, within))} until {until:%Y-%m-%d %H:%M} UTC. {was['n']} finished tasks are measured")
    if beside["found"]["missing"]:
        print(f"RELEASE NOT CLOSED: {len(beside['found']['missing'])} missing; what is not in the plan is not in these hours: team.py release {HUB} {record['name']}")
    if not world["tasks"]:
        return print("Nothing is open.")
    found = limits(world)
    for n, (name, hours, facts) in enumerate(found, 1):
        print(f"LIMIT {n} {NAMES[name]}: {h(hours)}. {said(name, facts, was)}")
    print_money(world, was)
    if beside["assumed"]:
        print(f"ASSUMED, because nothing was measured yet: {', '.join(f'{ASSUMED[k]:g} hours for one {k}' for k in beside['assumed'])}")
    if beside["held"]:
        print(f"HELD {', '.join(beside['held'][:20])}: the owner's word, a person or a block holds {'it' if len(beside['held']) == 1 else 'them'}; the hours count as if that ended now")
    ends = model(world)
    at = lambda part: (read_time(now()) + timedelta(hours=middle(ends, part))).strftime("%Y-%m-%d %H:%M")
    if was["n"] < FEW:
        return print(f"TOO FEW TASKS MEASURED: {was['n']} finished, {FEW} are needed. A range and no more: between {at(0)} and {at(.999)} UTC")
    n = met(ends, within)
    print(f"MODEL {RUNS} runs: the middle {at(.5)} UTC, 8 of 10 between {at(.1)} and {at(.9)} UTC. The time is met in {n} of 100. These hours are a model and no promise")
    name, _, facts = found[0]
    if n < HELD:
        print(f"BEHIND: {NAMES[name]} is the narrowest place. Do: {do(name, facts, world, beside['cards'])}")
    change, better, good = search(world, within)
    if change:
        print(f"{'SMALLEST SET OF CHANGES that meets it' if good else 'NOT ENOUGH: with all of this it is met'} in {met(better, within)} of 100, the middle {(read_time(now()) + timedelta(hours=middle(better))).strftime('%Y-%m-%d %H:%M')} UTC:")
        for text in in_words(change, world):
            print(f"  {text}")
    elif good:
        print("NOTHING HAS TO CHANGE.")
    if not good:
        spare = beside["found"]["extra"]
        print(f"The tool cuts no scope. What the owner can move: the time, or a target of the release ({', '.join(record['targets'][:12])})" + (f"; open and not needed by it: {', '.join(spare[:12])}" if spare else "") + ".")


def print_money(world, was):
    """The sixth limit, where the owner recorded prices: what the open tasks will cost at the cost of the finished ones."""
    from team_meter import cost, used
    known = [x for x in (cost(model_, seen) for _, model_, seen in used()) if x is not None]
    if known and was["n"]:
        print(f"MONEY {sum(known) / was['n'] * len(world['tasks']):.2f} {setting('prices').get('currency') or 'USD'} for the open tasks, at {sum(known) / was['n']:.2f} for each finished one, by the recorded prices")


def duties(role):
    return [seen["text"] for seen in (look(r)[1] for r in records_of()) if seen["text"]] if role == HUB else []


on("saving", after_save)
on("duties", duties)
