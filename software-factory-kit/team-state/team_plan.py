#!/usr/bin/env python3
"""The plan side of the team state: which task is ready, what must be true before a task
starts, closes or is done, which documents and requirements are covered, which model a role uses."""
from team_core import HUB, Refused, records, over, finished, cancelled
from team_roles import kind_of
from team_gate import close_problem
from team_settings import config
from team_evid import own_review
from team_papers import docs_missing
from team_check import ACTIVE, card_index, holds_up, holds_up_text
from team_queue import by_chain, chain_behind
from team_start import WHOLE, memo_of, reasons, start_lacks, wait_reason
from team_short import shorten

def gate(old, new, owner_word=False, record=False):
    """Refuse a status change whose conditions are not met. Called on every card write. `record`: the move is the role's own finished
    work, handed over; it is taken at any time, and the next move is what the gate holds."""
    was, now_status = (old or {}).get("status", "Specified"), new["status"]
    if now_status in ACTIVE and was == "Specified":
        why = start_lacks(new, builder=new["held_by"], listed=not owner_word)   # the owner's word, which the coordinator records, stands for the check and the reading of the list; never for the list itself
        if why:
            raise Refused(f"Task {new['task']} cannot start: " + "; ".join(why))
    from team_life import CANCELLED, CREATED, stage_of
    from team_owner import hold_text
    moves = old and stage_of(new) != stage_of(old) and not {CREATED, CANCELLED} & {stage_of(old), stage_of(new)}   # a start asked above; a start taken back and a cancelled task are always possible
    if moves and not owner_word and not record and hold_text(new):
        raise Refused(f"Task {new['task']} does not move now: {hold_text(new)}. The card stays where it is; it is due again when this is settled")
    if own_review(old, new):
        raise Refused(f"The reviewer of a task is never its builder. Name another one: team.py card {HUB} {new['task']} --reviewer <another role>")
    closing = lambda c: c.get("status") == "Closed" or finished(c)
    if closing(new) and was == "Specified":
        raise Refused(f"Task {new['task']} was never started. A task is started (In progress) before it closes")
    if closing(new) and not closing(old or {}):
        from team_evid import counted
        points = counted(new["task"])
        open_points = [p["id"] for p in points if not p["passes"]]
        if not points or open_points:
            raise Refused(f"Task {new['task']} cannot close: acceptance points not passed: {open_points or 'no list'}")
        if close_problem(config(), new["task"]):
            raise Refused(close_problem(config(), new["task"]))
    if finished(new) and docs_missing(new["task"]):
        raise Refused(f"Task {new['task']} is not done: no document record for {docs_missing(new['task'])}. "
                      "Each is recorded as updated or as needing no change")


def ready(cards):
    """The cards whose start the table of moves would accept now, inside the owner's limit, in the order of work."""
    from team_life import CREATED, at
    index, memo = card_index(cards), memo_of(cards)
    return by_chain(cards, [c for c in cards if at(c, CREATED) and not wait_reason(c, cards, index, memo, WHOLE + ("person", "hand"))])

def focus(cards, pool=None, can_start=None):
    """The cards of the pool (default: all) worth showing in a large plan: in work, then blocked, then ready."""
    if can_start is None:
        can_start = {c["task"] for c in ready(cards)}

    def rank(c):
        if c["status"] in ACTIVE + ("Closed",):
            return 0
        if not over(c) and c["blocked"] != "none":
            return 1
        return 2 if c["task"] in can_start else None
    return sorted((c for c in (cards if pool is None else pool) if rank(c) is not None), key=rank)


def status_counts(cards):
    count = {}
    for c in cards:
        count[c["status"]] = count.get(c["status"], 0) + 1
    return count


def short(value, size=60):
    return shorten(value, size)


def clip(value, size=20):
    """The first entries of a long list or table, and how many more there are."""
    if isinstance(value, list) and len(value) > size:
        return value[:size] + [f"+{len(value) - size} more"]
    if isinstance(value, dict) and len(value) > size:
        return {**dict(list(value.items())[:size]), "more": len(value) - size}
    return value


def summary(cards, agents):
    """The plan lists for the board: what is ready, who is free, what is not covered."""
    cfg = config()
    from team_life import cut
    covered = cut(cards) | {r for c in cards if not cancelled(c) for r in c.get("requirements", [])}
    busy = {c["held_by"] for c in cards if c["status"] in ACTIVE}
    known = {s["role"] for s in agents} | set(cfg.get("roles", {}))
    from team_agent import able, seen_now
    seen = seen_now(cards, [], agents)
    free = sorted(r for r in known if kind_of(r) == "builder" and r not in busy and able(r, seen))
    waiting = [c["task"] for c in ready(cards)]
    from team_roles import model_gaps
    return {"ready_not_assigned": waiting, "free_builders": free,
            "builder_free_while_task_ready": bool(waiting and free),
            "closed_without_document_records": [c["task"] for c in cards if c["status"] == "Closed" and docs_missing(c["task"])],
            "requirements_without_task": [r["id"] for r in records("requirement") if r["id"] not in covered],
            "wrong_model": [f"{name} runs on {seen}, configured {want}" for name, seen, want in model_gaps(cfg)]}


def cmd_next(a):
    """List the tasks that can start now, and the builders that are free."""
    cards, agents = list(records("card")), list(records("status"))
    index, can, waits, memo, behind = card_index(cards), [], [], memo_of(cards), chain_behind(cards)[0]
    chained = lambda c: f" [chain {behind[c['task']]} behind]" if behind.get(c["task"]) else ""
    for card in cards:
        if card["status"] != "Specified":
            continue
        why = [text for _, text in reasons(card, cards, index, memo)]   # what its start would be refused for, so that READY means it can start
        if why:
            waits.append(f"WAITS task {card['task']}: " + "; ".join(why) + chained(card))
        else:
            up = holds_up_text(holds_up(card, cards, behind, index[0]))
            can.append((card, f"READY task {card['task']} (lane {card.get('lane', '-')}): {card['title']}" + chained(card) + (f"; {up}" if up else "")))
    lines = dict((c["task"], line) for c, line in can)
    can = [lines[c["task"]] for c in by_chain(cards, [c for c, _ in can], behind)]   # the order of work: the longest chain first
    free = "Free builders: " + (", ".join(summary(cards, agents)["free_builders"]) or "none")
    if a.all or len(can) + len(waits) < 20:
        print("\n".join(can + waits + [free]))
        return
    top = can[:max(12, 18 - len(waits))]
    rest = waits[:18 - len(top)]
    print("\n".join([short(text, 200) for text in top + rest]))
    print(f"Not shown: {len(can) - len(top)} ready, {len(waits) - len(rest)} waiting. team.py next --all prints everything.")
    print(free)

