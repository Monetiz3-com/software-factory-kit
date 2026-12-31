"""What a release needs, computed from what must work. The owner names tasks or requirements (the targets); the tool follows every link of the cards from there: what a card needs, what it
passes after, whose interface it stands on, and who makes what it uses. So nobody writes the list of tasks by hand and nobody forgets one. While something is used that nobody makes, the
release is not closed, and nothing calls the work ready. The record holds the owner's targets alone; the tasks are computed anew each time, because the plan moves."""
import re

from team_check import needs_of
from team_core import HUB, ROOT, Refused, cancelled, dump, finished, journal, load, now, on, over, records
from team_depth import needs_face
from team_short import shorten


def releases():
    """Every release of the project, the newest word last."""
    return sorted((load(p) for p in (ROOT / "releases").glob("*.json")), key=lambda r: r["time"]) if (ROOT / "releases").is_dir() else []


def current(name=None):
    found = [r for r in releases() if name in (None, r["name"])]
    if name and not found:
        raise Refused(f"There is no release {name}. The owner says what must work, and the coordinator records it: team.py release {HUB} {name} --targets <task or requirement>,<...>")
    return found[-1] if found else None


def makers(cards):
    """{thing: the tasks that make it}, cancelled ones left out."""
    out = {}
    for c in cards:
        for thing in ([] if cancelled(c) else c.get("provides") or []):
            out.setdefault(thing, []).append(c["task"])
    return out


def links(card, made):
    """[(the other task, how the two hang together, True when somebody said why)] of one card."""
    whys, used = card.get("needs_why") or {}, {t: thing for thing in card.get("uses") or [] for t in made.get(thing, [])[:1] if t != card["task"]}
    said = lambda n: bool(whys.get(n) or n in used)
    out = [(n, "needs", said(n)) for n in needs_of(card)] + [(n, "passes after", True) for n in card.get("passes_after") or []] + [(n, "stands on the interface of", True) for n in needs_face(card)]
    return out + [(n, f"uses '{thing}' of", True) for n, thing in used.items() if n not in {t for t, _, _ in out}]


def closure(targets, cards):
    """What these targets bring along: {"tasks": in the order of their needs, "missing": [text], "extra": open tasks that nothing asks for, "no_reason": [(task, need)]}."""
    from team_check import order
    by, made, missing, bare = {c["task"]: c for c in cards}, makers(cards), [], []
    todo, seen = [], set()
    for t in targets:
        mine = [t] if t in by else [c["task"] for c in cards if t in (c.get("requirements") or []) and not cancelled(c)]
        missing += [] if mine else [f"no task builds {t}"]
        todo += mine
    while todo:
        t = todo.pop()
        if t in seen:
            continue
        seen.add(t)
        card = by[t]
        if cancelled(card):
            missing.append(f"task {t} is cancelled, and the release asks for it")
        for thing in [] if finished(card) else card.get("uses") or []:
            missing += [] if made.get(thing) else [f"task {t} uses '{thing}', and nobody makes it"]
        for n, how, said in links(card, made):
            if n not in by or cancelled(by[n]):
                missing.append(f"task {t} {how} task {n}, which {'has no card' if n not in by else 'is cancelled'}")
                continue
            todo.append(n)
            if not said and not over(card) and not over(by[n]):
                bare.append((t, n))
    placed = [t for t in order(cards)[0] if t in seen]
    return {"tasks": placed + sorted(seen - set(placed)), "missing": sorted(set(missing)), "extra": [c["task"] for c in cards if c["task"] not in seen and not over(c)], "no_reason": sorted(set(bare))}


def status(record, cards):
    """(the closure, open tasks, the one word for it)."""
    found, by = closure(record["targets"], cards), {c["task"]: c for c in cards}
    left = [t for t in found["tasks"] if not over(by[t])]
    word = (f"RELEASE NOT CLOSED: {len(found['missing'])} missing" if found["missing"] else f"RELEASE {record['name']} READY: every one of its {len(found['tasks'])} tasks is done" if not left else
            f"RELEASE {record['name']} CLOSED: {len(found['tasks'])} tasks, {len(found['tasks']) - len(left)} done, {len(left)} open")
    return found, left, word


def cmd_release(a):
    """What the owner wants to work (--targets), and the tasks it needs: what is missing, what is not needed, which link says no reason."""
    if a.targets is not None:
        if a.role != HUB:
            raise Refused("The owner says what a release is, and the coordinator records it")
        targets = list(dict.fromkeys(t.strip() for t in a.targets.split(",") if t.strip()))
        known = {c["task"] for c in records("card")} | {r["id"] for r in records("requirement")}
        wrong = [t for t in targets if t not in known]
        if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", a.name or "") or not targets or wrong:
            raise Refused(f"A release has a name of letters, digits, dots and dashes, and targets that are tasks or requirements" + (f"; {', '.join(wrong)} is none of them" if wrong else ""))
        dump(f"releases/{a.name}.json", {"name": a.name, "targets": targets, "by": a.role, "time": now(), "owner_said": a.owner_said or ""})
        journal(a.role, "release", name=a.name, targets=targets, **({"owner_said": a.owner_said} if a.owner_said else {}))
    record = current(a.name)
    if not record:
        return print(f"No release is recorded. The owner says what must work: team.py release {HUB} <name> --targets <task or requirement>,<...>")
    cards = list(records("card"))
    found, left, word = status(record, cards)
    print(f"TARGETS {', '.join(record['targets'])}" + (f" (the owner: \"{record['owner_said']}\")" if record.get("owner_said") else ""))
    print(f"TASKS {', '.join(found['tasks']) or 'none'}")
    for text in found["missing"]:
        print(f"MISSING {text}")
    for task, need in found["no_reason"]:
        print(f"NO REASON task {task} needs task {need}. Say what for: team.py card {HUB} {task} --needs-why {need}=\"<file or name used>\"; or take it off: --need-drop {need} --reason \"...\"")
    if found["extra"]:
        print(f"NOT NEEDED {', '.join(found['extra'])}: open, and nothing of this release asks for {'them' if len(found['extra']) > 1 else 'it'}. The tool cuts nothing; the owner may move them")
    print(word)


def open_releases(cards):
    """[text] for each release that is not closed: the goal is not met before, and the coordinator owes it."""
    out = []
    for r in releases():
        found, _, word = status(r, cards)
        if found["missing"]:
            out.append(f"{word} ({r['name']}): {shorten('; '.join(found['missing'][:3]), 300)}")
    return out


on("goal-lacks", open_releases)
on("duties", lambda role: [f"{text}. All of it: team.py release {HUB} <name>. Make a card for what is missing, or correct the card that names it" for text in open_releases(list(records('card')))] if role == HUB else [])
