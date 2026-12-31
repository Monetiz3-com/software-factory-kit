"""Help for a task that takes long, and one wake for a chat that says nothing. When a card is built or reviewed for longer than its limit (settings help.build_hours, help.review_hours), its holder answers
three questions: what is done, what is left, and which part another pair of hands can take. The tool gives that part to a free chat of the same kind, on files of its own; the card stays with
its holder, who joins the part before it reports. A chat that holds a card and leaves no sign for help.silent_minutes, while no run of its own is known, is woken once and then named to the coordinator."""
from team_agent import able, age, own_job, seen_now
from team_check import path_form, same_place
from team_core import HUB, ROOT, Refused, card_of, dump, journal, lines_of, load, now, on, read_time, records
from team_evid import builder_of
from team_inbox import assign
from team_land import git, repository, shared_lack
from team_life import REPORT, VERIFY, at, begun, in_work
from team_load import cards_now
from team_owner import hold
from team_roles import kind_of
from team_settings import GROUPS, setting

LIMITS = {"build_hours": 4, "review_hours": 3, "silent_minutes": 30}
NAMED = 15   # minutes after its one wake a silent chat is named to the coordinator
FORM = "team.py part {} {} --done \"<what is done>\" --left \"<what is left>\" "


def limit(name):
    value = setting("help").get(name)
    return value if type(value) in (int, float) and value >= 0 else LIMITS[name]


def parts(task=None):
    """The answers about long tasks, the newest last, each with what became of the part under `end`."""
    found = [load(p) for p in (ROOT / "parts").glob(f"{task or '*'}--*.json")] if (ROOT / "parts").is_dir() else []
    ends = {r["part"]: r for r in found if "part" in r}
    return sorted(({**r, "end": ends.get(r["id"])} for r in found if "part" not in r), key=lambda r: (r["task"], r["number"]))


def given(task=None):
    """The parts that somebody else has now."""
    return [p for p in parts(task) if p["give"] and not p["end"]]


def hours(text):
    return age(text).total_seconds() / 3600 if read_time(text) else 0


def long_tasks(cards):
    """[(card, its hours at this step)] over the limit whose holder did not answer since that limit, with nothing of the owner in the way."""
    memo, out, said = {}, [], {}
    for p in parts():
        said[p["task"], p["by"]] = p
    for c in cards:
        most = limit("build_hours") if at(c, REPORT) else limit("review_hours") if at(c, VERIFY) else 0
        since = (c.get("begun") or {}).get("at")
        if not most or not since or c["held_by"] == HUB or hours(since) < most or any(hold(c, memo)):
            continue
        last = said.get((c["task"], c["held_by"]))
        if not last or not (last["give"] and not last["end"]) and hours(last["time"]) >= most:
            out.append((c, hours(since)))
    return out


def long_text(card, n, behind):
    return f"LONG: task {card['task']}, {n:.0f} hours, {behind} tasks wait. Name the part that can be given away."


def free_hands(card, cards):
    """The chats of the same kind that hold nothing now, never the one that built what is reviewed."""
    kind, seen = kind_of(card["held_by"]), seen_now(cards, [])
    busy = {c["held_by"] for c in cards if in_work(c)} | {p["to"] for p in given()} | {card["held_by"], builder_of(card)}
    return [r for r in sorted(seen["status"]) if kind_of(r) == kind and r not in busy and able(r, seen)]


def cmd_part(a):
    """The answer of the holder of a long task, and the end of a part that somebody else took."""
    card, mine = card_of(a.task), given(a.task)
    if a.take_back is not None or a.commit and not a.give or a.found:
        return end(a, card, mine)
    if a.role != card["held_by"] or not (at(card, REPORT) or at(card, VERIFY)):
        raise Refused(f"Task {a.task} is held by {card['held_by']} at '{card['step']}': who builds or reviews it says which part can be given away")
    form = FORM.format(a.role, a.task)
    if not a.done or not a.left or bool(a.give) == bool(a.nothing):
        raise Refused(f"Say what is done, what is left, and one of two: {form}--give \"<the part>\" --files <path>,<path> --commit <where it begins>; or {form}--nothing \"<why no part can be given away>\"")
    if len((a.nothing or a.give).split()) < 3:
        raise Refused("Say it in three words or more")
    if mine:
        raise Refused(f"A part of task {a.task} is with {mine[-1]['to']} already: {mine[-1]['give']}")
    build, files = at(card, REPORT), [path_form(f) for f in (a.files or "").split(",") if f.strip()]
    if a.give and build:
        held = same_place(card.get("holds") or [])
        wrong = [f for f in same_place(files) if not any(f == h or f.startswith(h.rstrip("/") + "/") for h in held)]
        if not files or wrong or not a.commit:
            raise Refused(f"A part has files of its own, and a commit it begins from: --files <path>,<path> --commit <sha>" + (f". {', '.join(wrong)} is no file that task {a.task} holds" if wrong else ""))
        if shared_lack(a.commit):
            raise Refused(shared_lack(a.commit))
    cards = list(records("card"))
    to = next(iter(free_hands(card, cards)), a.role) if a.give else ""
    number = len(parts(a.task)) + 1
    dump(f"parts/{a.task}--{number}.json", {"id": f"{a.task}--{number}", "task": a.task, "number": number, "by": a.role, "done": a.done, "left": a.left, "give": a.give or "", "nothing": a.nothing or "",
                                            "files": files, "commit": a.commit or "", "to": to, "time": now()})
    journal(a.role, "part", task=a.task, to=to)
    if not a.give:
        return print(f"Recorded for task {a.task}: no part can be given away. The tool asks again after the same time.")
    if to == a.role:
        return print(f"No other chat is free, so a helper of yours takes the part: team.py copy {a.role} {a.task} --for helper --branch <name>, then team.py helper {a.role} {a.task} prints its brief. "
                     f"When you joined its work: {end_form(a.role, a.task, build)}")
    assign(a.role, to, a.task, f"Take a part of task {a.task}: {a.give}", {"for": "part", **({"commit": a.commit} if a.commit else {})},
           body=(f"Branch from {a.commit} and change only: {', '.join(files)}\n" if build else "") + f"Done so far: {a.done}\nLeft: {a.left}\nThe task stays with {a.role}, who joins your work. When it is done: {end_form(to, a.task, build)}")
    print(f"The part goes to {to}" + (f", on {', '.join(files)}: change none of them until it is back" if build else "") + f". Task {a.task} stays with you.")


def end_form(role, task, build):
    return f"team.py part {role} {task} " + ("--commit <sha>" if build else "--found \"<what you looked at, and what you found>\"")


def end(a, card, mine):
    """A part is back, or its holder takes it back."""
    last = mine[-1] if mine else None
    if not last or a.role != (last["by"] if a.take_back is not None else last["to"]):
        raise Refused(f"No part of task {a.task} is with {a.role}" if not last else f"The part of task {a.task} is with {last['to']}, and {last['by']} gave it")
    build = bool(last["files"])
    if a.take_back is not None:
        if len(a.take_back.split()) < 2:
            raise Refused("Say why the part is taken back")
    elif build:
        root = repository(None)
        if not a.commit or shared_lack(a.commit, root):
            raise Refused(shared_lack(a.commit, root) if a.commit else f"Name the commit that holds the part: {end_form(a.role, a.task, True)}")
        if root:
            changed = git(root, "diff", "--name-only", f"{last['commit']}...{a.commit}")
            outside = [f for f in (changed or "").splitlines() if not any(f == h or f.startswith(h.rstrip("/") + "/") for h in last["files"])]
            if changed == "" or outside:
                raise Refused(f"The part of task {a.task} is {', '.join(last['files'])}, and commit {a.commit} " + (f"changes {', '.join(outside[:5])} too: these belong to {last['by']}" if outside else "changes nothing"))
    elif len((a.found or "").split()) < 4:
        raise Refused(f"Say what you looked at and what you found: {end_form(a.role, a.task, False)}")
    dump(f"parts/{last['id']}--{a.role}.json", {"task": a.task, "part": last["id"], "by": a.role, "commit": a.commit or "", "found": a.found or "", "taken_back": a.take_back or "", "time": now()})
    journal(a.role, "part-back", task=a.task)
    other = last["to"] if a.take_back is not None else last["by"]
    if other != a.role:
        assign(a.role, other, a.task, f"The part of task {a.task} is taken back: {a.take_back}" if a.take_back is not None else f"The part of task {a.task} is done: " + (f"join {a.commit}" if build else "read what was found"), {"for": "part"}, body=a.found or "")
    print(f"The part of task {a.task} is " + ("taken back." if a.take_back is not None else f"back with {last['by']}, who judges it and goes on."))


def report_stops(card, move, asked):
    """A hand-over waits for the part that somebody else still has."""
    left = given(card["task"]) if move == "report" else []
    return f"the part '{left[-1]['give']}' is with {left[-1]['to']} still. Join it when it is back, or take it back: team.py part {left[-1]['by']} {card['task']} --take-back \"<why>\"" if left else ""


def signs(role):
    """The time of the last sign of life of a chat: its turn, its status, its last line in the journal."""
    found = [load(ROOT / f"{kind}/{role}.json").get(key) for kind, key in (("turns", "at"), ("status", "updated")) if (ROOT / f"{kind}/{role}.json").exists()]
    lines = lines_of(ROOT / f"journal/{role}.jsonl")
    return max([t for t in [*found, *(e.get("time") for e in lines[-1:])] if read_time(t)], key=read_time, default="")


def silent(cards):
    """[(card, its last sign, the time of its one wake or "")] of the begun cards whose chat says nothing. A run of its own that is not over is no silence."""
    most, memo, out, woken = limit("silent_minutes"), {}, [], {}
    for m in records("message"):
        if (m.get("refs") or {}).get("for") == "awake":
            woken[m["to"]] = m["time"]
    for c in cards if most else []:
        role = c["held_by"]
        if role == HUB or not in_work(c) or not begun(c):
            continue
        last = max([t for t in (signs(role), c.get("updated", "")) if read_time(t)], key=read_time, default="")
        job, over_ = own_job(role)
        if last and age(last).total_seconds() > most * 60 and not (job and not over_) and not any(hold(c, memo)) and role not in seen_now(cards, [])["resting"]:
            wake = woken.get(role, "")
            out.append((c, last, wake if wake and read_time(wake) >= read_time(last) else ""))
    return out


def wake_once(role):
    """Asked by every save: each silent chat gets one record, and the same save wakes it for that."""
    told = set()
    for card, last, wake in silent(cards_now()):
        if not wake and card["held_by"] not in {role, *told}:
            told.add(card["held_by"])
            assign(role, card["held_by"], card["task"], f"No sign of you since {last}: go on with task {card['task']}, or say what you wait for", {"for": "awake"})


def duties(role):
    cards = cards_now()
    slow = long_tasks([c for c in cards if c["held_by"] == role])
    behind = {}
    if slow:
        from team_queue import chain_behind
        behind = chain_behind(cards)[0]
    out = [f"{long_text(c, n, behind.get(c['task'], 0))} {FORM.format(role, c['task'])}--give \"<the part>\"{' --files <path>,<path> --commit <where it begins>' if at(c, REPORT) else ''}, or --nothing \"<why>\"" for c, n in slow]
    out += [f"part of task {p['task']}: {p['give']}. When it is done: {end_form(role, p['task'], bool(p['files']))}" for p in given() if p["to"] == role != p["by"]]
    if role == HUB:
        out += [f"SILENT: {c['held_by']} holds task {c['task']} and left no sign since {last}, though it was woken at {wake}. Look at that chat; if it is gone, a new one begins with team.py takeover {c['held_by']}"
                for c, last, wake in silent(cards) if wake and age(wake).total_seconds() > NAMED * 60]
    return out


def long_line(cards):
    """For the brief and the cycle of the coordinator."""
    from team_queue import chain_behind
    slow = long_tasks(cards)
    behind = chain_behind(cards)[0] if slow else {}
    return "\n".join(f"{long_text(c, n, behind.get(c['task'], 0))} ({c['held_by']} was asked)" for c, n in slow)


def help_setting(names, value):
    if len(names) != 2 or names[1] not in LIMITS or isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise Refused(f"The settings of this group are {', '.join(f'help.{n} ({v})' for n, v in LIMITS.items())}, each a number; 0 turns it off")


GROUPS["help"] = (help_setting, lambda: [])
on("report-stops", report_stops)
on("saving", wake_once)
on("duties", duties)
on("runway-line", long_line)
