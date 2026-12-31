"""The scheduler: it makes the routine moves of the lifecycle itself, so that a lane does not wait for a turn of the coordinator.

It runs inside the command of the role whose record makes a move possible (a hand-over, a verdict, a merge record,
a document record). It only ever makes moves of the table in team_life, through the same check as every role.
Setting `schedule`: auto (the tool makes the routine moves) or coordinator (the coordinator makes them, as before)."""
from team_core import on, HUB, ROOT, Refused, lines_of, post, records
from team_life import ASSIGN, CREATED, PICKUP, REPORT, SCHEDULER, stage_of
from team_rest import paused
from team_settings import auto
from team_even import even
from team_queue import next_up, ready_line
from team_route import after_done, late_hops, write
from team_short import shorten


def settle(role, validate_cards=False):
    """Asked by every save, and before every run of the scheduler: a start of this role that is not shared yet, and that the
    state as it is now does not allow (team_start answers), is taken back: the card is Created again, its builder and the
    coordinator get a record. So no start is ever shared against a word of the owner, a need or a limit that came in meanwhile."""
    from team_hist import in_order
    from team_rules import shared_text
    from team_start import OWN_HAND, reasons
    starts = [e for e in lines_of(ROOT / f"journal/{role}.jsonl") if e.get("event") == "card" and e.get("was") == CREATED]
    if not starts and not validate_cards:
        return []
    mine, by = {}, {c["task"]: c for c in records("card") if stage_of(c) in (PICKUP, REPORT)}
    for e in in_order([e for e in starts if e.get("task") in by]):
        mine[e["task"]] = e
    done = []
    for task, line in sorted(mine.items(), key=lambda x: (x[1].get("at", ""), x[0]), reverse=True):   # the latest start goes first
        card, hand = by[task], line.get("by") != SCHEDULER
        why = [r for r in reasons(card, builder=card.get("builder") or card["held_by"], listed=not line.get("owner_said")) if not (hand and r[0] in OWN_HAND)]
        shared = shared_text([f"tasks/{task}.json"]) if why else {}   # empty where there is no git: nothing is ever shared from there
        known = not shared or shared[f"tasks/{task}.json"] and '"status": "Specified"' not in shared[f"tasks/{task}.json"]
        if known and not (why and why[0][0] == "room" and auto() and stage_of(card) == PICKUP):   # a shared start goes back only when a limit was lowered and nobody has begun
            continue
        builder, text = card.get("builder") or card["held_by"], why[0][1]
        new = {k: v for k, v in card.items() if k not in ("builder", "stands_on")}
        new.update(status="Specified", step=ASSIGN, held_by=HUB, next="starts again when nothing holds it")
        write(role, card, new, given={"builder": builder, "refused": True})
        post(role, HUB, "info", task, shorten(f"Start of task {task} for {builder} withdrawn: {text}", 300), {"for": "withdrawn", "builder": builder})
        told = next((m for m in reversed(list(records("message"))) if m["task"] == task and m["type"] == "assign" and m["to"] == builder and m["refs"].get("for") == "build"), None)
        if told:
            from team_inbox import assign
            assign(role, builder, task, shorten(f"Nothing to do on task {task}: its start is taken back ({text})", 300), {"for": "withdrawn", "cites": told["id"]})
        print(f"WITHDRAWN the start of task {task} for {builder}: {text}. The card is Created again and starts when nothing holds it.")
        done.append(task)
    return done


def start(role, card, builder, cites):
    """Created -> Confirm pickup for the builder of the lane, with its assign."""
    new = {**card, "status": "In progress", "step": PICKUP, "held_by": builder, "builder": builder, "next": f"team.py start {builder} {card['task']}, post the plan, build"}
    write(role, card, new)
    from team_inbox import assign, prepared
    notes = "\n".join(f"- {m['time']}, {m['from']}: {m['subject']} (id {m['id']}; team.py history {card['task']} prints the whole note)" for m in prepared(card["task"]))
    assign(role, builder, card["task"], shorten(f"Task {card['task']} is yours: {card.get('title') or card.get('goal', '')}", 160),
         {"for": "build", **({"cites": cites} if cites else {})}, **({"body": "Prepared before the start:\n" + notes} if notes else {}))
    print(f"SCHEDULED task {card['task']} for {builder}: assign written.")


def run(role, cites=None):
    """Give every builder that has room the next ready card of its lane. Returns the tasks started."""
    settle(role)
    if paused():
        return []
    late_hops(role)
    if not auto():
        return []
    started, stopped = [], set()
    for _ in range(50):   # one card for one builder at a time, until no lane has room and a ready card
        cards = list(records("card"))
        pick = next((first for _, _, first, _ in next_up(cards) if first and first[0]["task"] not in stopped), None)
        if not pick:
            break
        try:
            start(role, pick[0], pick[1], cites)
        except Refused as why:   # a start rule of the plan holds this card: its lane waits, the other lanes go on
            print(f"NOT SCHEDULED task {pick[0]['task']}: {why}")
            stopped.add(pick[0]["task"])
            continue
        started.append(pick[0]["task"])
    even(role)
    return started


def cmd_schedule(a):
    """The coordinator runs the scheduler by hand: every builder with room gets the next ready card of its lane."""
    if a.role != HUB:
        raise Refused("Only the coordinator runs the scheduler by hand; it runs by itself after every hand-over, merge and document record")
    if not auto():
        raise Refused("The scheduler is off (setting schedule = coordinator). Turn it on: team.py setting coordinator --key schedule --value auto")
    if paused():
        raise Refused(f"Nothing is scheduled. {paused()}")
    started = run(a.role)
    print("Scheduled: " + (", ".join(started) if started else "nothing; team.py plan --next says why each card waits"))


# What the scheduler does when a lower part has written a record. The parts below never import this module.
on("done", lambda role, card, cites=None: after_done(role, card, cites))
on("schedule", run)
on("ready-line", ready_line)
on("setting", lambda role, parts: run(role) if parts[0].startswith(("schedule", "work")) else None)
