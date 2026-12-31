"""The acceptance lists of the cards that start soon. Without this a list is asked for when its card waits for nothing else, and then the card waits
for its list: to write it, to check it, to call it final and to read it are four turns of three roles. So the list of a card is owed while at most
so many tasks that nobody has begun (setting lists.ahead) stand in a row before it. A longer way ahead costs repairs, because the plan still moves; 0 turns it off."""
from team_core import HUB, Refused, on, over, records
from team_settings import GROUPS, setting
from team_short import shorten

AHEAD = 2   # the setting lists.ahead where a project names none
FIRST = 3   # so many lines each role gets: the others come up when these are done


def ahead():
    """How many tasks not begun may stand in a row before a card whose list is asked for; 0: no list is asked for before its card is free."""
    value = setting("lists").get("ahead", AHEAD)
    return value if type(value) is int and value >= 0 else AHEAD


def distances(cards, most):
    """{task: how many tasks that nobody has begun stand in a row before it} for the Created cards with at most so many: 0 when each task it needs is in work or done.
    Found level by level, so tasks that need each other, and one that needs a task without a card, are at no level."""
    from team_check import open_needs
    by_id, near = {c["task"]: c for c in cards}, {}
    needs = {c["task"]: [n for n in open_needs(c, by_id) if n not in by_id or by_id[n]["status"] == "Specified"] for c in cards if c["status"] == "Specified"}
    for level in range(most + 1):
        ready = {t: level for t, before in needs.items() if t not in near and all(n in near for n in before)}
        if not ready:
            break
        near.update(ready)
    return near


def runway(cards, most=None):
    """[(card, how many before it, its steps)] of the Created cards that start soon, the most tasks behind first. What the owner's word, a question or a person holds is
    not among them, and neither is a card that lacks more than its list: that is owed already. Kept with the reasons, because one page asks several times.
    `most`: how far to look, for a caller that asks what the setting would bring where it is off."""
    from team_queue import by_chain, reasons, steps_of
    from team_start import memo_of
    from team_owner import hold
    memo, most = memo_of(cards), ahead() if most is None else most
    if not most or ("runway", most) in memo:
        return memo.get(("runway", most), [])
    why, near, held = reasons(cards), distances(cards, most), {}
    soon = [c for c in cards if c["task"] in near and (why.get(c["task"]) or ("",))[0] not in ("incomplete", "circle") and not any(hold(c, held))]
    return memo.setdefault(("runway", most), [(c, near[c["task"]], steps_of(c, cards)) for c in by_chain(cards, soon)])


def line_of(card, before, what, behind):
    soon = f"{before} not begun before it" if before else "it starts when the work it needs is done"
    return f"runway: list of task {card['task']} ({soon}): it lacks {shorten(what, 300)}" + (f" [chain {behind} behind]" if behind else "")


def owed_early(cards):
    """{role: its first lines} of the lists that are asked for before their card is free. A card that waits for its list alone has a line of its own already (team_queue.lists_owed)."""
    from team_queue import chain_behind, reasons
    found = [(c, n, steps) for c, n, steps in runway(cards) if steps]
    if not found:
        return {}
    why, behind, out = reasons(cards), chain_behind(cards)[0], {}
    for card, before, steps in found:
        role, what = steps[0]
        if (why[card["task"]] or ("",))[0] != "list" and len(out.setdefault(role, [])) < FIRST:
            out[role].append(line_of(card, before, what, behind.get(card["task"], 0)))
    return {role: lines for role, lines in out.items() if lines}


def runway_line(cards):
    """The line of the coordinator's brief and cycle; empty when no card starts soon."""
    found = runway(cards)
    late = [(c, steps[0]) for c, _, steps in found if steps]
    return f"RUNWAY {len(found) - len(late)} of {len(found)} lists ready" + (("; next: " + ", ".join(f"task {c['task']} ({role})" for c, (role, _) in late[:FIRST])) if late else "") + ". team.py runway lists them" if found else ""


def cmd_runway(a):
    """Every card that starts soon and lacks something of its list, the most tasks behind first, with what is missing and who owes it."""
    from team_queue import chain_behind
    cards = list(records("card"))
    if not ahead():
        return print(f"No list is asked for ahead (lists.ahead = 0). team.py setting {HUB} --key lists.ahead --value 2 asks for those of the cards with at most two tasks not begun before them.")
    found, behind = runway(cards), chain_behind(cards)[0]
    for card, before, steps in found:
        if steps:
            print(f"{steps[0][0]}: " + line_of(card, before, steps[0][1], behind.get(card["task"], 0))[len("runway: "):] + (f". Then: {', '.join(dict.fromkeys(role for role, _ in steps[1:]))}" if steps[1:] else ""))
    print(runway_line(cards).split(". team.py")[0] + "." if found else f"No Created card has {ahead()} or fewer tasks not begun before it" + ("." if any(not over(c) for c in cards) else ": no task is open."))


def lists_setting(parts, value):
    """The check of a key lists.<name>: the writer of a list never checks it, so one role is never both."""
    from team_roles import list_roles, role_name
    name = parts[1] if len(parts) == 2 else ""
    if name == "ahead" and type(value) is int and value >= 0:
        return
    names = [value] if isinstance(value, str) else value
    if name not in ("writer", "checker") or not isinstance(names, list) or not all(isinstance(r, str) and r.strip() for r in names):
        raise Refused(f"lists.ahead is a whole number, 0 or more; lists.writer and lists.checker name one role or a list of roles; {'.'.join(parts)} = '{value}' is none of that")
    for role in names:
        role_name(role, f"the {name} of the lists")
    both = set(names) & set(list_roles("checker" if name == "writer" else "writer"))
    if both:
        raise Refused(f"{', '.join(sorted(both))} would write the lists and check them: these are never the same role")


GROUPS["lists"] = (lists_setting, lambda: [])
on("runway", owed_early)
on("runway-line", runway_line)
