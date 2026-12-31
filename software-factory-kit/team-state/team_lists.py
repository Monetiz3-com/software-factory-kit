"""The life of an acceptance list before the start: its check, the final word, its reading by the reviewer (listchecks/). And the short way for a small change of a list that went the whole
way already: one step in place of three. Its reviewer sees the difference and answers for it (team.py list-read <reviewer> NN --change
--evidence ...); that record stands for the check, the final word and the reading of the text as it is now. Before the start only; a started list changes by an amendment, as before."""
from pathlib import Path

from team_cards import criteria_of, save_list
from team_core import HUB, ROOT, Refused, card_of, dump, emit, journal, new_id, now, on, quoted, records
from team_evid import counted, list_hash, list_of, list_records, points_lack
from team_short import shorten

MOST = 2   # points that may differ from the last text that went the whole way


def points(task):
    """{id: what the point says} of the list as it is now, with all that a check reads."""
    return {c["id"]: {k: c.get(k, "") for k in ("text", "check", "expect", "level")} for c in list_of(task)["criteria"] if not c.get("moved")}


def differ(was, new):
    return {k: (was.get(k), new.get(k)) for k in sorted({*was, *new}) if was.get(k) != new.get(k)}


def whole_way(task):
    """The reading of a text that was checked with a pass, called final and read, with the points it had: of several the one nearest to the text of now, and of equal ones the last that was read. None when there is none."""
    passed = {r["hash"] for r in list_records(task, "check") if r.get("result") == "pass"} & {r["hash"] for r in list_records(task, "final")}
    read = [r for r in list_records(task, "read") if r.get("points") and r["hash"] in passed]
    if len(read) < 2:   # nothing to choose from: the journal, the longest record of all, is not read for it
        return read[0] if read else None
    order = [e.get("hash") for e in records("journal") if e.get("event") == "list-read" and e.get("task") == task]   # a time holds minutes only; a journal is written in order
    last = {text: n for n, text in enumerate(order)}
    return min(read, key=lambda r: (len(differ(r["points"], points(task))), -last.get(r["hash"], -1)))


def small_change(card):
    """{id: (what the point said, what it says now)} when the short way is open for this list; else {}."""
    task, base = card["task"], whole_way(card["task"]) if card["status"] == "Specified" else None
    if not base or base["hash"] == list_hash(task) or points_lack(task):
        return {}
    found = differ(base["points"], points(task))
    return found if len(found) <= MOST and all(n for _, n in found.values()) else {}   # a point that went is no small change


def step(card):
    """The one step that is left on the short way, in words; "" where it is not open."""
    if not small_change(card) or list_of(card["task"]).get("by") == card.get("reviewer") or not card.get("reviewer"):
        return ""
    return (f"the reading of a small change of its acceptance list ({', '.join(small_change(card))}): team.py list-read {card['reviewer']} {card['task']} --change --evidence \"<what you checked about it>\". "
            "It stands for the check, the final word and the reading")


def read_change(a, card):
    found, base = small_change(card), whole_way(card["task"])
    if a.role != card.get("reviewer") or list_of(a.task).get("by") == a.role:
        raise Refused(f"A small change of the list of task {a.task} is read by its reviewer ({card.get('reviewer') or 'none yet'}), who did not write it")
    if not found:
        raise Refused(f"The short way is not open for the list of task {a.task}: " + ("no earlier text of it was checked, final and read by this version" if not base else
                      "it is the text that was read" if base["hash"] == list_hash(a.task) else f"more than {MOST} points differ from the text that was read, one went, or one cannot be checked as it is written")
                      + ". The whole way: list-check, list-final, list-read")
    for one, (was, new) in found.items():
        print(f"POINT {one}\n  was: " + (" | ".join(v for v in was.values() if v) if was else "not there") + "\n  now: " + " | ".join(v for v in new.values() if v))
    if len((a.evidence or "").split()) < 3:
        raise Refused(f"Say what you checked about this change: team.py list-read {a.role} {a.task} --change --evidence \"<it can be checked, it fits the others, and what you found>\"")
    dump(f"listchecks/{a.task}--{a.role}--read-{list_hash(a.task)}.json", {"task": a.task, "kind": "read", "hash": list_hash(a.task), "by": a.role, "time": now(), "change_of": base["hash"], "evidence": a.evidence})
    journal(a.role, "list-read", task=a.task, hash=list_hash(a.task))
    print(f"Recorded: the small change of the acceptance list of task {a.task} is checked and read in one step.")



def cmd_list(a):
    """The life of an acceptance list before the assign: its check (list-check), the word that it is final (list-final), the
    reading by the card's reviewer (list-read). Each record names the text it is about by its hash, so any change of the text clears it."""
    from team_evid import checker_for, counted, list_hash, list_records, points_lack
    from team_roles import kind_of, list_roles, writes_lists
    kind, card = a.command[5:], card_of(a.task)
    if getattr(a, "change", None):
        return read_change(a, card) or emit("schedule", a.role) and None
    if not criteria_of(a.task)["criteria"]:
        raise Refused(f"Task {a.task} has no acceptance list yet (team.py criterion)")
    named = [" ".join(f.split()) for f in getattr(a, "fault", None) or []]
    if named:
        if a.role == card.get("builder") or min(len(f.split()) for f in named) < 3:
            raise Refused(f"The faults that the builder of task {a.task} plants are named by another role, each in three words or more: what is broken, and where")
        dump(f"listchecks/{a.task}--{a.role}--faults-{new_id(a.role)}.json", {"task": a.task, "kind": "faults", "by": a.role, "faults": named, "time": now()})
        journal(a.role, "list-faults", task=a.task)
        print(f"Recorded: {a.role} chose {len(named)} fault{'s' if len(named) > 1 else ''} for the builder of task {a.task} to plant (team.py prove ... --chosen-by {a.role}).")
        if card["status"] != "Specified" or a.role != card.get("reviewer"):
            return None   # the reading was before the start, or is another role's
    text, begun = list_hash(a.task), card["status"] != "Specified"
    if begun and (kind != "read" or a.traits_add):
        raise Refused(f"Task {a.task} has started: its list is frozen, and a change is an amendment (team.py criterion product-manager {a.task} ... --amend --reason ...)")
    record = {"task": a.task, "kind": kind, "hash": text, "by": a.role, "time": now()}
    if kind == "read":
        if a.role != card.get("reviewer"):
            raise Refused(f"The reviewer named on the card of task {a.task} ({card.get('reviewer') or 'none yet'}) reads its list before the assign; another role's reading does not count. When {a.role} is to review it, the coordinator names it first: team.py card {HUB} {a.task} --reviewer {a.role}")
        listed = criteria_of(a.task)
        if a.traits_add:
            from team_depth import final_traits
            save_list(a.task, listed["criteria"], **{**{k: v for k, v in listed.items() if k not in ("task", "criteria")},
                                                     **final_traits(card, listed, ",".join(dict.fromkeys([*(listed.get("traits") or []), *[t.strip() for t in a.traits_add.split(",")]])))})
        for one, question in criteria_of(a.task).get("probes") or []:
            print(f"PROBE {one}: {question}")
        print(f"Recorded: {a.role} has read the acceptance list of task {a.task} as it reads now." + (" The task has started, so the list stays as it is." if begun else " A change of the text needs a new reading."))
        dump(f"listchecks/{a.task}--{a.role}--{kind}-{text}.json", {**record, **({} if begun else {"points": points(a.task)})})
        journal(a.role, "list-" + kind, task=a.task, hash=text)
        return emit("schedule", a.role) and None   # the last evidence of the start: the scheduler, when it is on, starts what can start
    elif kind == "check" and list_roles("checker") and a.role not in list_roles("checker"):
        raise Refused(f"The lists of this project are checked by {', '.join(list_roles('checker'))} (setting lists.checker)")
    elif not writes_lists(a.role) and not (kind == "check" and (kind_of(a.role) == "reviewer" or a.role in list_roles("checker"))):
        raise Refused("The product manager calls an acceptance list final (the coordinator where the project has no product manager); "
                      "its check is recorded by the coordinator, a reviewer or the product manager, never by the role that wrote the list")
    elif kind == "check":
        if criteria_of(a.task).get("by") == a.role:
            raise Refused(f"{a.role} wrote the last change of the acceptance list of task {a.task}, and a list is checked by a role that did not write it: "
                          f"team.py list-check {checker_for(card)} {a.task} --result pass|fail --evidence \"...\"")
        if a.result not in ("pass", "fail") or len((a.evidence or "").split()) < 3:
            raise Refused(f"A check names its result and what was checked: team.py list-check {a.role} {a.task} --result pass|fail --evidence \"<who checked it, and what was found>\"")
        record.update(result=a.result, evidence=a.evidence)
        print(f"Check of the acceptance list of task {a.task} recorded: {a.result}." + ("" if a.result == "pass" else " The list is not final and the task is not assigned until a check of the corrected text passes."))
    else:
        if points_lack(a.task):
            raise Refused(f"The acceptance list of task {a.task} is not final: {points_lack(a.task)}")
        last = [r for r in list_records(a.task, "check") if r.get("hash") == text][-1:]
        if not last or last[0].get("result") != "pass":
            raise Refused(f"The acceptance list of task {a.task} is not final: " + (f"its last check failed on {last[0].get('time')} ({last[0].get('by')}: {shorten(str(last[0].get('evidence')), 160)}). "
                          "Correct the list and check it again" if last else "the text as it reads now has no check (a change of the text clears an earlier pass). "
                          f"Check it: team.py list-check {checker_for(card)} {a.task} --result pass|fail --evidence \"...\""))
        from team_depth import final_traits
        listed = criteria_of(a.task)
        found = final_traits(card, listed, a.traits)
        if found:
            save_list(a.task, listed["criteria"], **{**{k: v for k, v in listed.items() if k not in ("task", "criteria")}, **found})
            print(f"Traits: {', '.join(found['traits']) or 'none, ' + found['traits_none']}." + "".join(f"\nPROBE {one}: {question}" for one, question in found["probes"]))
        from team_check import proved_elsewhere, unnamed
        for point, other, its, commit in proved_elsewhere(a.task, counted(a.task)):
            print(f"NOTE point {point} is proven already: task {other}, point {its}, on commit {commit}. When it asks nothing new, it is checked there and not built again: "
                  f"team.py criterion product-manager {a.task} --id {point} --moved-to {other} --reason \"proven there\"")
        from team_land import repository
        root = repository(None)
        for path, point in unnamed(card, counted(a.task), {c["task"]: c for c in records("card")}, lambda p: bool(root) and (Path(root) / p).exists()):
            print(f"NOTE point {point} names {path}, and the card of task {a.task} neither holds it nor adds to it. When the task changes it: team.py card {HUB} {a.task} "
                  f"--holds {quoted(','.join([*(card.get('holds') or []), path]))} (--adds where it only adds lines). When it only reads it, nothing is to do")
        print(f"The acceptance list of task {a.task} is final. Its reviewer reads it before the assign: team.py list-read {card.get('reviewer') or '<reviewer>'} {a.task}")
    dump(f"listchecks/{a.task}--{a.role}--{kind}-{text}.json", record)
    journal(a.role, "list-" + kind, task=a.task, hash=text, **({"result": a.result} if kind == "check" else {}))
    emit("schedule", a.role)   # any of the three records can be the last evidence of the start


def add_point(a, task, point, listed):
    """A finding of a review becomes a point on the list of a card that has not started: its text says where it came from."""
    save_list(task, [*listed["criteria"], point], **{k: v for k, v in listed.items() if k not in ("task", "criteria")})
    return True


on("small-change", step)
on("add-point", add_point)
