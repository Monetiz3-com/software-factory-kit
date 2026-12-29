"""How a user reaches what a task builds. A part can pass every point of its list while no command, page or call leads to it: then unfinished work
looks finished. So a card names its entry (--reach "<command, page or call>"), or the open task that will connect it (--reach "not yet: <task>");
that task gets its PASS only with a real entry of its own, and until it is Done the goal is not met and the cycle names the part."""
import re
from team_core import HUB, Refused, card_of, cancelled, emit, finished, over, records
from team_depth import depth_of
from team_roles import kind_of
from team_settings import settings


def until(card):
    """The task that connects this one, or an empty text."""
    found = re.fullmatch(r"not yet: *(\S+)", str(card.get("reach") or ""))
    return found.group(1) if found else ""


def fields(a, card):
    """What cmd_card asks other parts about the fields it was given: the entry, the kind of the role that builds, the urgent mark."""
    if a.reach is not None:
        card["reach"] = reach(a, card)
    begins = a.held_by and card["status"] == "In progress" and (a.step[0] in "123" if a.step else a.status == "In progress")
    if begins and kind_of(a.held_by) == "reviewer" and card.get("kind") != "documents":
        raise Refused(f"{a.held_by} is a reviewer, and the guard lets a reviewer push documents and tests only, so it cannot build task {a.task}. Give it to a builder "
                      f"(--held-by <builder>), or give that chat another role: a role that built is never the one that verifies")
    return emit("urgent", a, card)[0] if a.urgent is not None else card


def reach(a, card):
    said = " ".join(a.reach.split())
    if said in ("", "none"):
        return ""
    if not said.lower().startswith("not yet"):
        if len(said) < 3:
            raise Refused('Name the entry as a user types or opens it: --reach "<command, page or call>"')
        return said
    task = said[7:].lstrip(": ").strip()
    other = next((c for c in records("card") if c["task"] == task), None)
    if not other or over(other) or task == a.task:
        raise Refused(f'A part that no user can reach yet names the open task that will connect it: --reach "not yet: <task>"; {task or "no task"} is not another open task. '
                      f"Create that card first (team.py card {HUB} <task> --title ... --goal \"<what the user can then do>\")")
    if until(other) == a.task:
        raise Refused(f"Task {task} waits for task {a.task} to connect it, and each cannot wait for the other. One of them names the real entry")
    return f"not yet: {task}"


def parts_of(task, cards=None):
    """The parts that wait for this task to connect them."""
    return [c["task"] for c in (cards if cards is not None else records("card")) if until(c) == task and not cancelled(c)]


def reach_lack(card, move="pass"):
    """What a PASS lacks: a task that has to connect others names a real entry, always; every other code card where the setting work.reach is must."""
    if move != "pass" or card.get("kind") == "documents":
        return ""
    parts, how = parts_of(card["task"]), f'team.py card {HUB} {card["task"]} --reach "<command, page or call>"'
    if parts and (until(card) or not card.get("reach")):
        return f"task {card['task']} has to make {', '.join(parts)} reachable, and its card names no entry that a user can use: {how}. The reviewer goes in by that entry"
    if not card.get("reach") and depth_of(card) != "light" and (settings().get("work") or {}).get("reach") == "must":
        return f"the card does not say how a user reaches this (setting work.reach = must): {how}, or --reach \"not yet: <the task that connects it>\""
    return ""


def unreachable(cards):
    """[(part, task that connects it)] of the finished parts that no user can reach: the task that connects them is not Done."""
    by = {c["task"]: c for c in cards}
    return [(c["task"], until(c)) for c in cards if until(c) and finished(c) and not finished(by.get(until(c)) or {})]


def reach_lines(cards):
    found, by = unreachable(cards), {c["task"]: c for c in cards}
    lost = [(p, t) for p, t in found if t not in by or cancelled(by[t])]
    out = [f"WATCH no user can reach yet what these finished tasks built: {', '.join(f'{p} (until {t})' for p, t in found if (p, t) not in lost)}. Do not call it finished to the owner"] if len(found) > len(lost) else []
    return out + [f"WATCH task {p} is finished and no user can reach it: task {t}, which was to connect it, is cancelled. Name another one: team.py card {HUB} {p} --reach \"not yet: <task>\"" for p, t in lost]
