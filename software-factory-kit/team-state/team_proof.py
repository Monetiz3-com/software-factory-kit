"""The proof that a card is where it may be. Three places use it: the save check (every changed card is computed again
from the shared copy), doctor and the dashboard (every card, for the stage it is at now), and the argument check of
every command (task ids, commit names, role names).

The evidence is read from records that only the save of the right role can write. A journal line proves nothing here:
journals say what happened, in what order, and they carry the owner's word and the baseline of an upgrade, both only in
the coordinator's own file."""

from team_core import KEPT, HUB, ROOT, STEPS, Refused, cancelled, emit, finished, journal, lines_of, load, records, there
from team_hist import baseline, events, owner_moves, stages_passed
from team_depth import risk_of
from team_life import CANCELLED, CLOSE, CREATED, MARKS, PICKUP, PLANNER_FIELDS, REFRESH, REPORT, SELECT, SETTLE, STAGES, TABLE, VERIFY, decision_of, evidence, missing_to_start, own_record, reports, shape, stage_of

MOVE_FIELDS = {"status", "step", "held_by", "builder", "next", "updated", "rules", "frozen", "risk", "begun", "stands_on"}   # what a routine move of the tool changes on a card


def waived(card):
    """The stages whose evidence is not asked of this card: those an upgrade found it past, and those it passed on the owner's word."""
    base, free = baseline(card["task"]), set()
    if base and base.get("stage") in STAGES:
        free |= set(STAGES[:STAGES.index(base["stage"]) + 1])
    for m in owner_moves(card["task"]):
        if m["from"] in STAGES and m["to"] in STAGES:
            free |= set(STAGES[STAGES.index(m["from"]) + 1:STAGES.index(m["to"]) + 1])
    return free


def gaps(card):
    """What the records lack for the stage this card is at: the evidence of every stage before it."""
    from team_evid import builder_of, unread_tests, verdicts, verified
    from team_papers import docs_missing
    if cancelled(card):   # the last place outside the row of stages: it stands on its decision, or on the owner's word
        return [] if decision_of(card) or any(m["to"] == CANCELLED for m in owner_moves(card["task"])) else ["it is cancelled, and no decision on it is recorded"]
    if stage_of(card) not in STAGES:
        return [f"tasks/{card['task']}.json names the step '{stage_of(card)}', which this version does not know: a later version of the tool wrote it, or a hand"]
    task, at, free, out = card["task"], STAGES.index(stage_of(card)), waived(card), []
    from team_evid import list_fault
    out += [list_fault(card)] if list_fault(card) else []
    need = lambda stage: STAGES.index(stage) <= at and stage not in free
    builder = builder_of(card)
    if need(PICKUP):
        lacks = [x for x in missing_to_start(card) if x.startswith(("a goal", "an acceptance", "a reviewer"))]
        from team_evid import list_lacks, listed
        lacks += list_lacks(card, card.get("frozen")) if listed(card.get("rules")) else []
        out += [f"it left Created without {', '.join(lacks)}"] if lacks else []
        out += [] if builder and builder != HUB else ["it names no builder"]
    if need(REPORT) and builder and not own_record(task, builder):
        out.append(f"no record of its builder {builder} on the task (pickup)")
    if need(SETTLE) and builder and not reports(task, builder):
        out.append(f"no report: no hand-over of its builder {builder} with evidence")
    if need(CLOSE):
        seen = verdicts(task)
        if not seen or seen[-1]["result"] != "PASS":
            out.append(f"no PASS: the last verdict hand-over of its reviewer {card.get('reviewer')} is {seen[-1]['result'] if seen else 'missing'}")
    if need(REFRESH):
        merged = [load(f"{ROOT}/landed/{n}") for n in KEPT.of("landed", task)]
        if not [m for m in merged if m.get("by") in ("merger", HUB)]:
            out.append("no merge record of the merger (or of the coordinator)")
        if unread_tests(task):
            out.append(unread_tests(task))
        if not verified(task):
            out.append("not every acceptance point passes on one commit")
    if need(SELECT) and docs_missing(task):
        out.append(f"no document record for {docs_missing(task)}")
    return out


def start_of_another(card):
    """Why the field `begun` cannot stand: it names the role that holds the card, or nobody. Two copies that meet, one began and one moved the card, end here."""
    who = (card.get("begun") or {}).get("by")
    return f"the card is begun by {who} and held by {card['held_by']}: one agent began the task and another gave it away meanwhile" if who not in (None, card["held_by"]) else ""


def said_of(card):
    return sorted((m.get("from"), m.get("to"), str(m.get("words", "")).strip()) for m in card.get("owner_moves", []))


def none_needs(cards):
    """Cards that hold the word none as a need, stored by an earlier version. It is read as no need; the coordinator can clear it."""
    return sorted(c["task"] for c in cards if "none" in c.get("needs", []))


def audit(cards=None):
    """(broken, older, owner_moves) for doctor, the dashboard and history. Broken: a card that is not where its journal
    ends (a hand change), a card whose present stage lacks evidence, a status that does not fit the step, an owner's-word
    list that differs from the coordinator's journal. Older: cards of an earlier version that no upgrade gave a baseline."""
    by_task, broken, older = events(), [], []
    upgraded = any(e.get("event") == "baseline" for e in lines_of(ROOT / f"journal/{HUB}.jsonl"))   # setup recorded where every card was
    for card in cards if cards is not None else records("card"):
        task, lines = card["task"], by_task.get(card["task"], [])
        at, base = stage_of(card), baseline(card["task"])
        earlier = not base and (any("stage" not in e for e in lines) or not lines and at != CREATED)   # moved by an earlier version
        if earlier and not upgraded:
            older.append(task)
            if not any("stage" in e for e in lines):
                continue
        for e in [e for e in lines if "stage" in e and e.get("was")]:
            if (e["was"], e["stage"]) not in TABLE and not (e.get("role") == HUB and str(e.get("owner_said") or "").strip()):
                broken.append(f"task {task} went from '{e['was']}' to '{e['stage']}' ({e.get('role')}, {e['time']}), which is no move of the table")
        end = stages_passed(task, lines)[-1]
        if at != end:
            broken.append(f"task {task} is at '{at}', and its last recorded move ended at '{end}': the card was changed by hand")
        if card.get("step") in STEPS and shape(card) and not ((card.get("status") == "Closed" or finished(card)) and card.get("step") == CLOSE) and not (earlier or base and len(lines) == 1):
            broken.append(f"task {task} is {card.get('status')} at '{card.get('step')}': status and step are one place, and these two do not fit")
        if start_of_another(card):
            broken.append(f"task {task}: {start_of_another(card)}")
        if said_of(card) != sorted((m["from"], m["to"], m["words"]) for m in owner_moves(task)):
            broken.append(f"task {task}: the moves on the owner's word on the card differ from the coordinator's journal, which is what counts "
                          f"({len(card.get('owner_moves', []))} on the card, {len(owner_moves(task))} in the journal)")
        if not (earlier and not upgraded):
            broken += [f"task {task} is at '{at}' without the evidence of a step before it: {why}" for why in gaps(card)]
    return broken, older, owner_moves()


def holder_for(stage, card):
    """The roles the tool gives a card to when it reaches a stage."""
    from team_evid import builder_of
    from team_roles import merge_role, settle_role
    return {CREATED: (HUB,), PICKUP: (builder_of(card),), REPORT: (builder_of(card),), SETTLE: (HUB, settle_role()), VERIFY: (card.get("reviewer"),),
            CLOSE: (merge_role(), HUB), REFRESH: (HUB, merge_role(), card.get("reviewer")), SELECT: (HUB, card.get("reviewer"))}.get(stage, (HUB,))


def path_proof(old, new, extra=()):
    """None when moves of the table, each with its evidence in the records, lead from the saved card to this one; else why not.
    `extra` holds the moves the coordinator recorded on the owner's word since the last save."""
    was, to = stage_of(old) if old else CREATED, stage_of(new)
    if was == to:
        return None
    why, known = [], {}

    def lack(name):
        if name not in known:
            known[name] = evidence(name, old if name == "withdrawn" else new)
        return known[name]

    def walk(at, used, free):
        if at == to:
            return True
        for i, (a, b) in enumerate(free):
            if a == at and walk(b, used, free[:i] + free[i + 1:]):
                return True
        for (a, b), (name, _) in TABLE.items():
            if a != at or (a, b) in used:
                continue
            if lack(name):
                why.append(f"'{a}' to '{b}' ({name}): {lack(name)}")
            elif walk(b, used | {(a, b)}, free):
                return True
        return False
    if walk(was, frozenset(), list(extra)):
        return None
    first = next((w for w in why if w.startswith(f"'{was}'")), why[0] if why else "no move of the table leads there")
    return (f"the card cannot go from '{was}' to '{to}': each step is a move of the table with its evidence in the records of the role that owns it "
            f"(team.py moves), and this is missing: {first}. A journal line is no evidence; the only way around is the owner's word, recorded by the coordinator")


def save_card(role, old, new, new_lines):
    """Why this card may not be saved by this role, or None. `new_lines` are the lines the coordinator's journal gained since the last save."""
    task = new["task"]
    was, to = stage_of(old) if old else CREATED, stage_of(new)
    from team_evid import list_fault, own_review, start_rules
    if old and was == CREATED and to != CREATED and (new.get("rules") != start_rules(new) or not new.get("frozen") or list_fault(new)):
        return "a card that starts carries the marks the tool sets at the start (rules, frozen): start it with team.py card, not by hand"
    if old and was == CREATED and to != CREATED and (new.get("risk") or "") != risk_of({**new, "status": "Specified"}):
        return "a card that starts carries what of the project's risks it touches (risk): start it with team.py card, not by hand"
    if old and was != CREATED and old.get("rules") and [old.get(k) for k in MARKS] != [new.get(k) for k in MARKS]:
        return "the marks 'rules', 'frozen' and 'risk' of a started card are never changed"
    if (old is None or (old["step"], old["status"]) != (new["step"], new["status"])) and shape(new) \
            and not (new["step"] == CLOSE and old and all(c["status"] == "Closed" or finished(c) for c in (old, new))):
        return shape(new)
    if old and was == to and new["step"] not in (old["step"], to):
        return f"the card is at '{to}' (status {new['status']}): its step cannot be set to '{new['step']}'"
    if (old or {}).get("shared_files") != new.get("shared_files"):
        if role != HUB or was != CREATED:
            return "only the coordinator records shared files before the task starts"
        from team_shared import agreement_fault
        fault = agreement_fault(new)
        if fault:
            return fault
    if said_of(new) != sorted((m["from"], m["to"], m["words"]) for m in owner_moves(task)):
        return ("the moves on the owner's word on the card differ from the coordinator's journal. Only team.py card coordinator ... --owner-said writes one, "
                "and none is ever taken away")
    if start_of_another(new):
        return start_of_another(new)
    if old and old["held_by"] != new["held_by"] and new.get("begun") and role not in (new["held_by"], HUB):
        return f"only {new['held_by']} says that it began the task (team.py start)"
    said = [(e.get("was"), e.get("stage")) for e in new_lines if e.get("event") == "card" and e.get("task") == task and str(e.get("owner_said") or "").strip()]
    if own_review(old, new):
        return "the reviewer of a task is never its builder"
    lacks = path_proof(old, new, said if role == HUB else ())
    if lacks:
        return lacks
    if role == HUB:
        return None
    if to == CANCELLED != was:
        return "only the coordinator cancels a task"
    if old is None:
        cited = f"messages/{new.get('followup_of')}.json"
        ours = there(cited) and load(ROOT / cited)["from"] == role and (new["status"], new["held_by"]) == ("Specified", HUB)
        return None if ours else "only the coordinator creates a task card"
    changed = {k for k in set(old) | set(new) if old.get(k) != new.get(k)}
    if role == "product-manager" and old["status"] == "Specified":   # its own fields; the tool may start the same card in the same save
        changed -= set(PLANNER_FIELDS)
        if changed <= {"updated"}:
            return None
    evened = was == to and new["held_by"] != old["held_by"] and any(emit("holder-fits", old, new))   # work that nobody began, moved by the tool to a role that has none
    if evened and changed <= MOVE_FIELDS | {"reviewer"}:
        return None
    if new.get("reviewer") != old.get("reviewer"):
        return "only the coordinator names the reviewer of a card"
    if new.get("builder") != old.get("builder") and not ((was, to) == (CREATED, PICKUP) and new.get("builder") == new["held_by"] or (was, to) == (PICKUP, CREATED)):
        return "only the coordinator names the builder of a card; the tool names it when it starts the card for the builder of its lane"
    routine = new["held_by"] in holder_for(to, new)
    if old["held_by"] != role:   # a routine move the tool made inside this role's command: only the fields of a move, to the holder of that stage
        from team_settings import auto
        if not changed <= MOVE_FIELDS:
            return f"held by {old['held_by']}, not by {role}: the tool changes only the step and the holder of such a card, not {sorted(changed - MOVE_FIELDS)}"
        back = was == to == CREATED and changed <= {"next", "updated", "rules", "frozen", "risk", "begun"} and not new.get("begun")   # a start the tool made and took back before it was shared
        if was == to and not back or not routine or (was, to) in ((CREATED, PICKUP), (PICKUP, CREATED)) and not auto():
            return f"held by {old['held_by']}, not by {role}"
        return None
    if new["held_by"] not in (role, HUB) and not routine:
        return "only the coordinator gives the card to a role; the tool gives it to the holder of the next step"
    return None


def journal_lines(role, path, lines, base_card):
    """Why the new lines of a journal may not be saved. A line names its own file's role; the owner's word and a baseline
    are written in the coordinator's file only, and a baseline only repeats the stage the shared card has."""
    for e in lines:
        if e.get("role") != role or path != f"journal/{role}.jsonl":
            return f"a line of this journal names the role {e.get('role')}: a role writes only its own lines"
        if e.get("event") != "card":
            continue
        if e.get("was") == CREATED and stage_of(base_card(e.get("task")) or {}) != CREATED:
            return f"task {e.get('task')} was started already by another role: one task has one start and one assign"
        if role != HUB and (e.get("owner_said") or e.get("baseline")):
            return "only the coordinator records the owner's word or the baseline of an upgrade"
        if e.get("baseline"):
            shared = base_card(e.get("task"))
            if shared is None or stage_of(shared) != e.get("stage"):
                return (f"the baseline of task {e.get('task')} says '{e.get('stage')}', and the shared card is at "
                        f"'{stage_of(shared) if shared else 'no card'}': a baseline records where a card already is, it places none")
    return None


def cmd_baseline(a):
    """At an upgrade: write one line for each card that says the stage it is at, so that a later hand change is found."""
    from team_hist import moved
    if a.role != HUB:
        raise Refused("Only the coordinator records the baseline of an upgrade (setup does it)")
    done = 0
    for card in records("card"):
        lines = events(card["task"])
        if baseline(card["task"]) or lines and all("stage" in e for e in lines) or not lines and stage_of(card) == CREATED:
            continue   # a card of this version has its whole history
        moved(HUB, card, {"stage": stage_of(card), "baseline": True})
        done += 1
    journal(HUB, "baseline", cards=done)
    from team_owner import old_questions
    said = old_questions()
    if said:
        print(f"{len(said)} open questions to the owner are from version 3.0. Each holds nothing, as before: its default applies until the answer. Show them to the owner once; one that must stop its task is asked again with --holds task:")
        print("\n".join(said))
    print(f"Baseline written for {done} cards of the earlier version: each is recorded at the step it has now.")
    for line in [x for found in emit("upgraded") for x in found]:
        print(line)
