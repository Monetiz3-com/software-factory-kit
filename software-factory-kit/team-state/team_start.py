"""May this task start now, and if not, why? One function answers, and everybody asks it: the scheduler, the list of what is
ready, the refusal of a start, the save (on the state joined with the records of the others) and the role that begins the
work. A start that the joined state does not allow is taken back in the same save (team_sched.settle)."""
from team_arch import components, start_problems
from team_check import blockers, card_index, findings, open_needs
from team_core import emit, ASSIGN, HUB, WROTE, on, records
from team_evid import list_lacks, not_started
from team_life import CREATED, at, decision_of, missing_to_start
from team_load import is_small, open_lack, room_lack
from team_owner import holding, limit_reason, hold
from team_project import has_read, start_rules
from team_rest import usage_stop
from team_stack import stack_lack

WHOLE = ("pause", "project", "pile", "open", "usage")            # said of the whole project, not of this card
WHOLE_WORK = ("open", "usage")                         # said of the work under way: the card itself is ready
OWN_HAND = ("hand", "room", "usage")                   # the scheduler leaves it to the coordinator, whose own command may start it


def unstarted(card, cards):
    """The card as if it had not started, and the list of cards with it: a start is judged on the state it would be made in."""
    if at(card, CREATED) and any(c is card for c in cards):
        return card, cards
    new = {**card, "status": "Specified", "step": ASSIGN, "held_by": HUB}
    return new, [c for c in cards if c["task"] != card["task"]] + [new]


KEPT = []   # the list of cards of the last memo_of(), how many records this run had written then, and the memo


def memo_of(cards):
    """What reasons() keeps for a caller that asks for many cards. The views of one page ask about the same list of cards one after the
    other, so they share it until a record is written."""
    if not KEPT or KEPT[0] is not cards or KEPT[1] != len(WROTE):
        KEPT[:] = [cards, len(WROTE), {}]
    return KEPT[2]


def reasons(card, cards=None, index=None, memo=None, builder=None, listed=True):
    """Every reason why this card may not start now, as (kind, text), the one to deal with first in front; nothing when it may.
    `builder`: for whom; its reading of the project and its room count then too. `memo`: what a caller that asks for many
    cards lets this function keep. `listed`: False where the owner's word stands for the check and the reading of the list."""
    cards, memo = list(records("card")) if cards is None else cards, {} if memo is None else memo
    if not at(card, CREATED) or index is None:
        card, cards = unstarted(card, cards)
        index = card_index(cards)
    task, by_id = card["task"], index[0]
    held = [(kind, f"{why}. {do}" if do else why) for kind, why, do in hold(card, memo)]   # the gate of every move, a start included
    yield from (r for r in held if r[0] == "pause")
    if task in card.get("needs", []):
        yield "circle", "it needs itself: the product manager takes that need off the card"
    elif open_needs(card, by_id):
        yield "need", "; ".join(blockers(card, cards, (by_id, [])))
    elif stack_lack(card, by_id):
        yield "stack", stack_lack(card, by_id)
    yield from filter(None, emit("start-stops", card, by_id))
    yield from (r for r in held if r[0] != "pause")
    if ("lacks", task) not in memo:
        soft = list_lacks(card)
        memo["lacks", task] = missing_to_start(card, soft), soft
    lacks, soft = memo["lacks", task]
    lacks = [x for x in lacks if listed or x not in soft]
    if "uses" in card and card["uses"] is None:   # a card made before this rule has no such entry and starts as before
        lacks.append("what it uses from other tasks (--uses \"<thing>, <thing>\", or --uses none)")
    if lacks:   # kind list: the card is whole and waits only for its acceptance list (its check, the word final, its reading)
        yield ("list" if all(x in soft or x.startswith("an acceptance list") for x in lacks) else "incomplete"), ". ".join(filter(None, (not_started([x for x in lacks if x in soft]), "the card lacks " + ", ".join(lacks))))
    if ("files", task) not in memo:
        memo["files", task] = blockers({**card, "needs": []}, cards, index)
    taken = memo["files", task]
    if taken:   # asked late: the card itself is ready
        yield "files", "; ".join(taken)
    if "found" not in memo:   # the findings of the plan check, read once for a caller that asks for many cards
        memo.update(found={}, comps=components(), reqs=any(True for _ in records("requirement")))
        for severity, t, text in findings(cards):
            if severity == "blocker":
                memo["found"].setdefault(t, []).append("it " + text)
    if memo["found"].get(task):
        yield "plan", "; ".join(memo["found"][task])
    tied = start_problems(card, memo["comps"], memo["reqs"])
    if tied:
        yield "plan", "it is not tied to the whole: " + "; ".join(tied)
    if "ready" not in memo:
        memo["ready"] = {t for e in [e for found in emit("ready-entries") for e in found] if e["lacks"] for t in e["tasks"]}
    if task in memo["ready"]:
        yield "design", "; ".join(text for found in emit("ready-stops", "build", task) for text in found)
    if "whole" not in memo:
        stops, do = start_rules()
        memo["whole"] = ("pile" if limit_reason() and not any(q.get("holds") == "all" for q in holding()) else "question" if limit_reason() else "project", "; ".join(stops) + f". {do}") if stops else None
    if memo["whole"] and memo["whole"][0] != "question":   # a question that holds all work is said by the gate
        yield memo["whole"]
    if not is_small(card) and not decision_of(card, card.get("started_on") or ""):   # the coordinator's recorded decision starts it over the limit
        if "open" not in memo:
            memo["open"] = open_lack(cards)
        if memo["open"]:
            yield "open", memo["open"].replace("NN", task)
    if "usage" not in memo:
        memo["usage"] = usage_stop()
    if memo["usage"]:
        yield "usage", memo["usage"]
    if card.get("person_step") and all(kind != "person" for kind, _ in held):
        yield "hand", f"it needs a person ({card['person_step']}); the owner's answer is recorded, the coordinator assigns it"   # the last one: whatever else the card lacks is owed by its role first
    if builder and builder_lack(builder, card, cards):
        yield builder_lack(builder, card, cards)


def wait_reason(card, cards, index=None, memo=None, but=()):
    """The first reason why a Created card does not start now, or None; `but`: kinds the caller does not count."""
    return next((r for r in reasons(card, cards, index, memo) if r[0] not in but), None)


def builder_lack(builder, card, cards):
    """Why this builder cannot be given this card now, though the card itself may start, or None."""
    if not has_read(builder):
        return "read", (f"{builder} has not read the project goal and details (it runs: team.py read {builder}). In this order: team.py send {HUB} --to {builder} --type assign --task {card['task']} "
                        f"--subject \"Read the project, then task {card['task']} is yours\" --ref for=read; then start the task once the brief of {builder} shows READ FIRST done")
    own = [text for found in emit("ready-stops", "build", None, builder) for text in found]
    if own:
        return "ready", "; ".join(own)
    return ("room", room_lack(builder, card, cards)) if room_lack(builder, card, cards) else None


def start_lacks(card, cards=None, index=None, memo=None, **more):
    """The texts for a refusal of this start, by whoever makes it: the scheduler or the coordinator's own command."""
    return [text for kind, text in reasons(card, cards, index, memo, **more) if kind not in OWN_HAND]


on("start-lacks", start_lacks)
