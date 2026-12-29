"""Work that nobody began is spread evenly: a card goes from a role that holds two or more such cards to a role of the same kind
that stands ready and holds none. It is asked by the scheduler (schedule = auto) and by team.py route coordinator --even.
Work that is begun never moves by itself (team_cards.begin)."""
from team_agent import agent_state, seen_now
from team_core import HUB, Refused, now, on, over, records
from team_inbox import assign
from team_evid import builder_of, thread, verdicts
from team_life import PICKUP, VERIFY, begun, in_work, stage_of
from team_load import room_lack
from team_queue import by_chain
from team_roles import builders, kind_of
from team_route import Hop, report_of, send_on, stopped, to_review, write
from team_settings import auto, setting
from team_speed import minutes
from team_short import shorten


def movable(card, to):
    """True when this card may go to another role of its holder's kind with nothing lost: nobody began it, nothing stops it, and
    at the pickup its new builder has room in its lane; at the review the new reviewer did not build it and no verdict was given yet."""
    if begun(card) or stopped(card):
        return False
    if stage_of(card) == PICKUP:
        return to != card.get("reviewer") and to in builders(card.get("lane")) and not room_lack(to, card, list(records("card")))
    return stage_of(card) == VERIFY and to != builder_of(card) and not verdicts(card["task"])


def even(role):
    """Work that nobody began goes from a role that holds two or more such cards to a role of the same kind that stands ready
    and holds none: the last one in the order of work, one at a time. Returns the tasks moved."""
    moved = []
    for card in late(list(records("card"))):   # an urgent card first: it goes from whoever did not begin it to whoever is free
        seen = seen_now()
        full = {c["held_by"] for c in seen["cards"] if in_work(c) and not begun(c)}
        to = next((r for r in sorted(seen["status"]) if kind_of(r) == kind_of(card["held_by"]) and r not in full and agent_state(r, seen)[0] in ("ready", "working") and movable(card, r)), None)
        if to:
            hand_on(role, card, to)
            moved.append(card["task"])
    for kind in ("builder", "reviewer"):
        while True:
            cards = list(records("card"))
            seen, waits = seen_now(cards), {}
            for c in by_chain(cards, [c for c in cards if in_work(c) and not begun(c)]):
                waits.setdefault(c["held_by"], []).append(c)
            free = [r for r in sorted(seen["status"]) if kind_of(r) == kind and r not in waits and agent_state(r, seen)[0] in ("ready", "working")]
            full = sorted((r for r in waits if kind_of(r) == kind and len(waits[r]) > 1), key=lambda r: (-len(waits[r]), r))
            pick = next(((c, r) for f in full for r in free for c in reversed(waits[f]) if movable(c, r)), None)
            if not pick:
                break
            hand_on(role, *pick)
            moved.append(pick[0]["task"])
    return moved


def late(cards):
    """The urgent cards that the role they went to did not begin within urgent_minutes."""
    out = []
    for c in [c for c in cards if c.get("urgent") and in_work(c) and c["held_by"] != HUB and not begun(c) and not stopped(c)]:
        told = next((m for m in reversed(thread(c["task"])) if m["type"] == "assign" and m["to"] == c["held_by"]), None)
        if min(minutes(x["time"]) for x in (told, c["urgent"]) if x) >= setting("urgent_minutes"):
            out.append(c)
    return out


def urgent(a, card):
    """The coordinator says that a card goes before every other one, and why; each builder has at most one such card."""
    if a.role != HUB:
        raise Refused("Only the coordinator marks a card as urgent. Send it an info that says why")
    if a.urgent.strip() in ("", "none"):
        return {k: v for k, v in card.items() if k != "urgent"}
    if len(a.urgent.split()) < 3 or over(card):
        raise Refused(f"Say why it goes before every other open card, in three words or more: team.py card {HUB} {a.task} --urgent \"<why>\" (--urgent none takes it back)")
    others = [c for c in records("card") if c.get("urgent") and not over(c) and c["task"] != a.task]
    mine = next((c["task"] for c in others if card.get("builder") and c.get("builder") == card["builder"]), None)
    room = len(builders(card.get("lane"))) or 1
    if mine or not card.get("builder") and sum(str(c.get("lane") or "") == str(card.get("lane") or "") for c in others) >= room:
        raise Refused(f"Each builder has at most one urgent card, and task {mine or ', '.join(c['task'] for c in others)} is one already. When everything is urgent nothing is: finish it first, or take it back: "
                      f"team.py card {HUB} {mine or others[0]['task']} --urgent none")
    return {**card, "urgent": {"why": " ".join(a.urgent.split()), "time": now()}}


def hand_on(role, card, to):
    """One card that nobody began goes to another role of the same kind, with its assign; the role that held it gets a record."""
    was, task = card["held_by"], card["task"]
    told = next((m for m in reversed(thread(task)) if m["type"] == "assign" and m["to"] == was), None)   # what it was told before
    if stage_of(card) == PICKUP:
        hop = Hop("", {**card, "builder": to, "held_by": to}, to, "build", told, shorten(f"Task {task} is yours: {card.get('title') or card.get('goal', '')}", 160), (told or {}).get("body", ""))
    else:
        hop = to_review({**card, "reviewer": to}, task, to, report_of(thread(task), builder_of(card)), False)
    write(role, card, hop.card)
    send_on(role, card, hop)
    if told:   # the tool's own word to a role is an assign that names its cause, like every other
        assign(role, was, task, f"Nothing to do on task {task}: it went to {to}, which had nothing left to begin, and you had not begun it", {"for": "evened", "cites": told["id"]})
    print(f"EVENED task {task}: from {was} to {to}.")


def fits(old, new):
    """Asked by the save: is this change of holder one that `even` makes? The role named on the card for that step goes with it."""
    mine = "builder" if stage_of(old) == PICKUP else "reviewer"
    return (auto() and movable(old, new["held_by"]) and kind_of(new["held_by"]) == kind_of(old["held_by"]) == mine
            and (old.get(mine), new.get(mine)) == (old["held_by"], new["held_by"]))


def assign_back(role, card, verdict, reason):
    """A PASS that is taken back opens the review of the card again: the named return of the table, and an assign when somebody else took it back."""
    write(role, card, {**card, "step": VERIFY, "held_by": card["reviewer"], "next": f"the PASS was taken back ({shorten(reason, 200)}): verify again, or give NOT PASS with each defect"}, record=True)
    if role != card["reviewer"]:
        assign(role, card["reviewer"], card["task"], f"Verify task {card['task']} again: its PASS was taken back", {"for": "verify", "cites": verdict["id"], "commit": verdict["refs"].get("commit", "")}, body=reason)


on("holder-fits", fits)
on("even", even)
on("urgent", urgent)
on("late", late)
