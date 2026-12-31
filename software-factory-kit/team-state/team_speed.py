"""The three clocks of the team and the records that stop a second run of the same work: how long records wait for
the coordinator, how long a free task waits for a builder, how many minutes the full check takes; the shape of the plan
(team.py plan --chain); the record of a check run (team.py checked); and the programs a role left running."""
from datetime import datetime, timezone

from team_core import KEPT, read_time, HUB, ROOT, aged, load, records
from team_roles import folder_command, kind_of
from team_rest import paused
from team_settings import settings, auto
from team_checks import checks_of
from team_load import load_of, open_lack
from team_queue import next_up, over_limit, ready_line, with_room
from team_short import shorten


def minutes(text):
    """Minutes since a recorded time; 0 when it cannot be read."""
    then = read_time(text)
    if then is None:   # no time recorded: nothing has waited
        return 0
    return max(0, int((datetime.now(timezone.utc) - then).total_seconds() // 60))


def coordinator_wait(cards=None, messages=None):
    """What waits for the coordinator now, oldest first: (minutes, text). A card in work that it holds, and a question,
    blocker or escalation to it that it has not acknowledged."""
    out = [(minutes(c.get("updated", "")), f"task {c['task']} at '{c['step']}'") for c in (cards if cards is not None else records("card"))
           if c["held_by"] == HUB and c["status"] in ("In progress", "In review", "Closed")]
    acked = {n.split("--")[0] for n in KEPT.names("acks") if n.endswith(f"--{HUB}.json")}
    out += [(minutes(m["time"]), f"the {m['type']} of {m['from']}" + (f" on task {m['task']}" if m.get("task") not in (None, "none") else ""))
            for m in (messages if messages is not None else records("message"))
            if m["to"] == HUB and m["type"] in ("question", "blocker", "escalation") and m["id"] not in acked]
    return sorted(out, reverse=True)


def wait_line(cards=None, messages=None):
    from team_settings import setting
    waits = coordinator_wait(cards, messages)
    if not waits:
        return ""
    over = waits[0][0] > setting("wait_limit_minutes")
    return (f"WAITS FOR THE COORDINATOR: {len(waits)} records, the oldest for {aged(waits[0][0])} minutes ({waits[0][1]})."
            + (f" That is over the limit of {setting('wait_limit_minutes')} minutes: the next run of the scheduler by any role makes the routine hops itself; "
               "what needs a decision stays with the coordinator." if over and setting("schedule") == "auto" else
               f" That is over the limit of {setting('wait_limit_minutes')} minutes. The scheduler is off, so nothing moves by itself: team.py route {HUB} <task>." if over else ""))


def longest_wait(messages):
    """The longest time, in minutes, that a record to the coordinator waited for its acknowledgement (or waits now)."""
    acks = {n.split("--")[0]: load(ROOT / f"acks/{n}").get("time", "") for n in KEPT.names("acks") if n.endswith(f"--{HUB}.json")}
    best = None
    for m in messages:
        if m["to"] == HUB and m["type"] in ("handover", "question", "blocker", "escalation"):
            took = minutes(m["time"]) - (minutes(acks[m["id"]]) if m["id"] in acks else 0)
            best = took if best is None or took > best else best
    return best


def chain(cards):
    """The shape of the plan: longest chain of needs, the tasks that block most others, tasks free to start, free builders."""
    from team_queue import chain_behind
    from team_plan import ready
    behind, depth, order = chain_behind(cards)
    longest = max(depth.values(), default=0)
    blocks = sorted(((behind[t], t) for t in order), reverse=True)[:5]
    free = [c["task"] for c in ready(cards)]
    waiting = [c["task"] for c in cards if c["status"] == "Specified"]
    return {"longest": longest, "blocks": [(t, n) for n, t in blocks if n], "free": free, "not_started": waiting, "free_builders": with_room(cards)}


def chain_note(cards, shape=None):
    """The sentence for doctor and the dashboard when builders have room and no task is free to start."""
    shape = shape or chain(cards)
    from team_queue import reasons
    if shape["not_started"] and not shape["free"] and shape["free_builders"] and any(why and why[0] in ("need", "circle") for why in reasons(cards).values()):   # what lacks only its list or an answer is no chain
        worst = f"; task {shape['blocks'][0][0]} blocks {shape['blocks'][0][1]} others" if shape["blocks"] else ""
        return (f"the plan is a chain: {len(shape['not_started'])} tasks are not started, none is free to start and {len(shape['free_builders'])} builders have room"
                f"{worst}. Loosen needs to an agreed interface (team.py card product-manager NN --need-drop <task> --reason \"<why nothing of it is used>\", with --needs-interface <task> where its interface is used) or cut the blocking task; team.py plan --chain")
    return ""


def lane_note(cards, shape=None):
    """The sentence when tasks are free and no builder has room: how long the oldest waits, and the command that adds a lane."""
    shape = shape or chain(cards)
    if not shape["free"] or shape["free_builders"] or open_lack(cards):   # over the limit on started work no lane is missing: what is started is finished first
        return ""
    by = {c["task"]: c for c in cards}
    waited = max(minutes(by[t].get("updated", "")) for t in shape["free"])
    names = {s["role"] for s in records("status")} | {c.get("builder") for c in cards} | set(settings().get("roles") or {})
    n = 1 + sum(1 for r in names if kind_of(r) == "builder")
    return (f"{len(shape['free'])} tasks are free to start and 0 builders have room, for {aged(waited)} minutes: add a lane. "
            f"{folder_command(f'builder-{n}')} and the same for reviewer-{n}, then team.py role coordinator --name builder-{n} --model <the model class of your builders> --lane {n}")


def free_waits(cards):
    """For each task that is free to start: the minutes it has waited for a builder."""
    from team_plan import ready
    return [] if open_lack(cards) else [(c["task"], minutes(c.get("updated", ""))) for c in ready(cards)]


def cmd_chain(cards):
    shape = chain(cards)
    print(f"PLAN: {len(shape['not_started'])} tasks not started, {len(shape['free'])} free to start now ({', '.join(shape['free'][:20]) or 'none'}), "
          f"{len(shape['free_builders'])} builders with room ({', '.join(shape['free_builders']) or 'none'}). The longest chain of needs is {shape['longest']} tasks.")
    for task, n in shape["blocks"]:
        print(f"  BLOCKS task {task} blocks {n} other tasks")
    for task, waited in free_waits(cards):
        print(f"  FREE task {task} has waited {waited} minutes for a builder")
    for note in (chain_note(cards, shape), lane_note(cards, shape)):
        if note:
            print("NOTE  " + note)


def speed_numbers(cards, messages):
    """The numbers of the speed rules for the dashboard and team.py metrics. None where the records hold nothing."""
    from team_depth import DUTIES, applies, depth_of
    from team_settings import DEPTHS
    from team_inbox import missed, rule_applies
    amended = {}
    for p in sorted((ROOT / "acceptance").glob("*.json")) if (ROOT / "acceptance").exists() else []:
        n = load(p).get("amendments", 0)
        if n:
            amended[p.stem] = n
    runs, tasks = checks_of(), {c["task"] for c in cards}
    checked = {r["task"] for r in runs}
    lessons = list(records("lesson"))
    refused = (ROOT / "lessons-refused.jsonl").read_text().count("\n") if (ROOT / "lessons-refused.jsonl").exists() else 0
    proposed = sum(1 for r in records("reflection") if r.get("lesson"))
    duties = {}
    for d in DEPTHS:
        card = {"depth": d, "components": [], "kind": "code"}
        duties[d] = sum(1 for k in DUTIES if applies(card, k)) + sum(1 for l in lessons if rule_applies(l, card))
    mine = sum(1 for m in messages if m["from"] == HUB)
    return {"coordinator_records": mine, "all_records": len(messages), "longest_wait": longest_wait(messages), "amended": amended,
            "amendments": sum(amended.values()), "check_runs": round(len(runs) / len(checked), 1) if checked else None,
            "check_minutes": round(sum(r.get("minutes", 0) for r in runs) / len(checked), 1) if checked else None,
            "lessons": {"proposed": max(proposed, len(lessons) + refused), "accepted": len(lessons), "refused": refused, "retired": sum(1 for l in lessons if l.get("retired")),
                        "forms": {f: sum(1 for l in lessons if not l.get("retired") and (l.get("as") or "text") == f) for f in ("probe", "gate", "setting", "test", "text")}, "missed": [f"L{i}" for i, _ in missed()[:5]]},
            "duties": duties, "depths": {d: sum(1 for c in cards if depth_of(c) == d) for d in DEPTHS}, "tasks": len(tasks)}


def speed_challenges(cards, messages, numbers):
    """Rows for "Challenges and open questions": (kind, task, what, what is needed)."""
    from team_settings import setting
    out, shape = [], chain(cards)
    if chain_note(cards, shape):
        out.append(("The plan is a chain", "none", chain_note(cards, shape).split(". Loosen")[0], "The product manager loosens every need that is not real to an agreed interface (--needs-interface), or the coordinator cuts the blocking task"))
    if lane_note(cards, shape):
        out.append(("Free tasks, no free builder", "none", lane_note(cards, shape).split(": add a lane")[0], "The owner adds a lane, a builder and a reviewer: " + lane_note(cards, shape).split("add a lane. ")[1]))
    still = stands_still(cards)
    if still:
        out.append(("The project stands still", still[2][0]["task"], " ".join(line.strip() for line in still_lines(still)), "The coordinator brings the nearest task to Done before a new one starts"))
    for waited, what in coordinator_wait(cards, messages):
        if waited > setting("wait_limit_minutes"):
            out.append(("Waits for the coordinator", what.split()[1] if what.startswith("task ") else "none", f"{what} has waited {waited} minutes for the coordinator",
                        "The coordinator decides; a routine hop is made by the next run of the scheduler"))
    for task, n in sorted(numbers["amended"].items()):
        if n > 2:
            out.append(("Acceptance list amended more than twice", task, f"{n} amendments after the task started", "The product manager says why the list was not final at the assign"))
    return out[:40]


PAUSE = 30   # minutes without any record: the team rested, and that is no time of work


def stands_still(cards):
    """(the last closing, the hours of recorded work since then, the started tasks, the nearest to Done first) when work was recorded for
    longer than the setting work.still_hours and no task closed; else None. A time with no record at all is a pause and does not count."""
    from team_core import finished, over
    from team_queue import by_chain
    from team_settings import work
    begun = [c for c in cards if c["status"] in ("In progress", "In review")]
    if not begun or paused():
        return None
    when = lambda e: e.get("at") or e.get("time", "")
    lines = list(records("journal"))
    moved = [e for e in lines if e.get("event") == "card" and ("stage" not in e or e.get("was"))]
    closed = max((when(e) for e in moved if e.get("status") == "Closed" or finished(e)), default="")
    first = closed or min((when(e) for e in moved if e.get("status") == "In progress"), default="")
    times = [t for t in (read_time(x) for x in sorted({when(e) for e in lines if first and when(e) >= first})) if t]
    gaps = [(b - a).total_seconds() / 60 for a, b in zip(times, times[1:])]
    hours = sum(g for g in gaps if g <= PAUSE) / 60
    return (closed or "none", hours, by_chain(cards, [c for c in begun if not over(c)])) if hours > work("still_hours", 3) else None


def still_lines(still):
    """What the coordinator is told once: the three tasks nearest to Done, and the one step each lacks."""
    _, hours, near = still
    return [f"STANDS STILL: {hours:.0f} hours of recorded work and no task closed; {len(near)} started. Finish the nearest first, start nothing new until one is closed:"] + [
        shorten(f"  task {c['task']} at {c['step']}, with {c['held_by']}: {(c.get('blocked') if c.get('blocked', 'none') != 'none' else c.get('next')) or 'its next step is not recorded'}", 290) for c in near[:3]]


def next_lines(cards=None, most=40):
    """The text of team.py plan --next, also shown on the dashboard."""
    mode = "the tool starts it" if auto() else "the coordinator assigns it (setting schedule = coordinator)"
    lines = [f"PAUSED by the owner: no card starts and the tool makes no routine move. Records of work done are still taken (a report, a verdict): "
             "the card then waits with the coordinator, who routes it after team.py resume."] if paused() else [ready_line(cards)]
    lines += [f"OVER THE LIMIT {b}: {len(build)} cards in build ({', '.join(build)}), the limit is {most}. The next save takes back a start nobody picked up; "
              "else the coordinator decides which card waits" for b, build, most in (over_limit(cards) if auto() else [])]
    from team_queue import chain_behind
    behind = chain_behind(list(records("card")) if cards is None else cards)[0]
    chained = lambda c: f" [chain {behind[c['task']]} behind]" if behind.get(c["task"]) else ""   # how many open tasks wait for this one, directly or through others
    for lane, who, first, waits in next_up(cards):
        name = f"LANE {lane or '-'} ({', '.join(who) or 'no builder'})"
        lines.append(f"{name}: next is task {first[0]['task']} '{first[0].get('title', '')}' for {first[1]}; {mode}{chained(first[0])}" if first else f"{name}: nothing starts now")
        lines += [f"  WAITS task {c['task']} ({kind}): {why}{chained(c)}" for c, kind, why in waits[:most]]
        if len(waits) > most:
            lines.append(f"  and {len(waits) - most} more waiting cards")
        ahead = next((c for c, kind, _ in waits if kind == "need"), None)   # a builder with nothing to build may prepare the next task of its lane
        lines += [f"  PREPARE {b}: it has no task now, and task {ahead['task']} of its lane waits for another task. It may prepare it (read, a design note, questions, a dry run) and record "
                  f"what it found: team.py send {b} --to {HUB} --type info --task {ahead['task']} --subject \"<what you prepared>\" --ref for=prepare. That is no start and no hold: the card stays Created"
                  for b in who if ahead and not first and not any(load_of(b, list(cards if cards is not None else records("card"))))]
    all_cards = list(cards if cards is not None else records("card"))
    lines += [f"FREE task {t} has waited {m} minutes for a builder" for t, m in free_waits(all_cards)[:most]]
    lines += [x for x in (lane_note(all_cards), wait_line(all_cards)) if x]
    return lines or ["No lane and no card yet."]
