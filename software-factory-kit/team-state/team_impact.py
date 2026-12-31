"""When a requirement or an answer changes, only what rests on it is worked over. The tool follows the links of the records: the tasks of a requirement, those that stand on their interface or need them, and where each
one is. What rested on the old text is stale until somebody looked: its task does not start and its report does not pass on, and whoever owns the list says for each one that it still holds or changes it. Everything else
goes on. Work that is Done is not opened again: what has to change there is a new task."""
from team_core import HUB, ROOT, Refused, card_of, cancelled, dump, finished, journal, load, now, on, over, records
from team_depth import needs_face
from team_life import stage_of
from team_roles import settle_role, writes_lists
from team_short import shorten


def changes(open_only=True):
    found = [load(p) for p in sorted((ROOT / "impacts").glob("*.json"))] if (ROOT / "impacts").is_dir() else []
    return sorted((r for r in found if not open_only or set(r["tasks"]) - set(r["settled"])), key=lambda r: r["id"])


def rests_on(ref, cards):
    """{task: why it rests on this requirement} of the tasks that are not cancelled: those that name it, and those that stand on the interface of one of them."""
    out = {c["task"]: f"it builds {ref}" for c in cards if ref in (c.get("requirements") or []) and not cancelled(c)}
    for c in cards:
        below = [n for n in needs_face(c) if n in out]
        if below and not cancelled(c):
            out.setdefault(c["task"], f"it stands on the interface of {below[0]}")
    return out


def changed(role, ref, was, new):
    """A requirement got another text: what rested on the old one is stale."""
    hit = {t: why for t, why in rests_on(ref, list(records("card"))).items() if (ROOT / f"acceptance/{t}.json").exists()}   # without a list nothing was built on the old text
    if not hit:
        return
    from team_evid import list_hash
    n = 1 + sum(1 for r in changes(False) if r["ref"] == ref)
    dump(f"impacts/{ref}--{n}.json", {"id": f"{ref}--{n}", "n": n, "ref": ref, "was": was, "now": new, "tasks": hit, "lists": {t: list_hash(t) for t in hit}, "settled": {}, "by": role, "time": now()})
    journal(role, "impact", ref=ref, tasks=sorted(hit))
    print(f"CHANGED {ref}: {len(hit)} task{'' if len(hit) == 1 else 's'} rested on the old text ({', '.join(sorted(hit))}); every other one goes on. For each: team.py impact {settle_role()} {ref} --task NN --holds \"<why nothing changes>\", or change its list and say --changed")


def cmd_impact(a):
    """What rests on a requirement; or the word on one task of a change: --holds or --changed."""
    if not a.ref:
        found = changes()
        return print("\n".join(line(r) for r in found) if found else "Nothing is stale.")
    if not a.task:
        cards = {c["task"]: c for c in records("card")}
        for t, why in sorted(rests_on(a.ref, list(cards.values())).items()):
            print(f"task {t}: {why}; it is {'Done' if finished(cards[t]) else 'at ' + stage_of(cards[t])}")
        for r in changes():
            if r["ref"] == a.ref:
                print(line(r))
        return None
    if not writes_lists(a.role):
        raise Refused("Whoever writes the lists says whether a task still holds: the coordinator, the product manager or a writer of lists")
    mine = [r for r in changes() if r["ref"] == a.ref and a.task in r["tasks"] and a.task not in r["settled"]]
    if not mine:
        raise Refused(f"Task {a.task} has nothing open from a change of {a.ref}")
    from team_evid import list_hash
    record, card, words = mine[0], card_of(a.task), (a.holds or a.changed or "").strip()
    if bool(a.holds) == bool(a.changed) or len(words.split()) < 3:
        raise Refused("One of the two, with why: --holds \"<why nothing changes>\" or --changed \"<what the list says now>\"")
    if a.changed and not over(card) and list_hash(a.task) == record["lists"].get(a.task):
        raise Refused(f"--changed stands on a list that was changed since {record['time']}, and the list of task {a.task} was not. Change it first: team.py criterion {a.role} {a.task} ... (--amend --reason once it is started)")
    dump(f"impacts/{record['id']}.json", {**record, "settled": {**record["settled"], a.task: {"by": a.role, "holds": bool(a.holds), "text": words, "time": now()}}})
    journal(a.role, "impact-settled", ref=a.ref, task=a.task, holds=bool(a.holds))
    print(f"Task {a.task}: {'it holds as it is' if a.holds else 'worked over'} after the change of {a.ref}.")


def line(r):
    left = sorted(set(r["tasks"]) - set(r["settled"]))
    return f"STALE {', '.join(left)}: {r['ref']} was \"{shorten(r['was'], 160)}\" and is now \"{shorten(r['now'], 160)}\""


def open_of(task):
    return next((r for r in changes() if task in r["tasks"] and task not in r["settled"]), None)


def start_stops(card, by):
    r = open_of(card["task"])
    return ("stale", f"{r['ref']} changed after its list was written, and nobody said yet whether task {card['task']} still holds: team.py impact {settle_role()} {r['ref']} --task {card['task']} --holds \"<why nothing changes>\", or --changed \"<what its list says now>\"") if r else None


def report_stops(card, move, given):
    r = open_of(card["task"])
    return f"{r['ref']} changed while this was built (\"{shorten(r['now'], 160)}\"). {settle_role()} says first whether task {card['task']} still holds: team.py impact {settle_role()} {r['ref']} --task {card['task']} --holds \"<why nothing changes>\", or --changed \"<what its list says now>\"" if r else ""


def duties(role):
    done = {c["task"] for c in records("card") if finished(c)} if changes() else set()
    return [f"impact: {line(r)}. For each task: team.py impact {role} {r['ref']} --task NN --holds \"<why>\" or --changed \"<what>\"" + (f". {', '.join(sorted(done & set(r['tasks']) - set(r['settled'])))} is Done: what has to change there is a new task" if done & set(r["tasks"]) - set(r["settled"]) else "")
            for r in changes()] if role == settle_role() else []


on("requirement-changed", changed)
on("start-stops", start_stops)
on("report-stops", report_stops)
on("duties", duties)


def in_hand():
    return [(line(r), settle_role(), "for each task: it holds, or its list is changed") for r in changes()]


on("in-hand", in_hand)
