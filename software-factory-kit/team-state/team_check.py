#!/usr/bin/env python3
"""Checks of the plan that a graph of needs does not show: goals that say nothing, things used that nobody
provides, steps only a person can do and how much waits behind them, points that are titles and not tests, and
whether more builders would make the work faster. `team.py plan` prints the findings. A blocker stops the start
of its card; the rest are warnings. The setting `profile` (small, standard, large) says which are blockers."""
from functools import lru_cache
import posixpath
import re
import unicodedata
from collections import deque

from team_core import ROOT, emit, cancelled, finished, load, records
from team_depth import ends_after
from team_settings import settings

OPEN = ("Specified", "In progress", "In review")


def profile():
    return settings().get("profile", "standard")


def order(cards):
    """Cards in an order where each comes after its needs, without recursion; and the cards left in a circle."""
    by_id = {c["task"]: c for c in cards}
    waits = {t: [n for n in c.get("needs", []) if n in by_id] for t, c in by_id.items()}
    after, left = {t: [] for t in by_id}, {t: len(n) for t, n in waits.items()}
    for t, needs in waits.items():
        for n in needs:
            after[n].append(t)
    queue, out = deque(t for t, n in left.items() if n == 0), []
    while queue:
        t = queue.popleft()
        out.append(t)
        for nxt in after[t]:
            left[nxt] -= 1
            if left[nxt] == 0:
                queue.append(nxt)
    return out, sorted(set(by_id) - set(out)), after, waits


def counted_paths(todo, field):
    """{path: how many of these cards name it in this list}."""
    held = {}
    for c in todo:
        for path in c.get(field) or []:
            held[path] = held.get(path, 0) + 1
    return held


def share(todo):
    """The share of the open cards from which one card, or one file, stands in front of too much of the plan."""
    return max(len(todo) // 4, 3)


def shape(cards):
    """The longest chain of needs, how many tasks can run side by side, and the file most tasks hold."""
    todo = [c for c in cards if c["status"] in OPEN]
    seq, _, after, waits = order(todo)
    depth = {}
    for t in seq:
        depth[t] = 1 + max((depth[n] for n in waits[t]), default=0)
    stages = {}
    for t, d in depth.items():
        stages[d] = stages.get(d, 0) + 1
    widths = sorted(stages.values())
    held = counted_paths(todo, "holds")
    top = max(held.items(), key=lambda kv: kv[1], default=("none", 0))
    return {"open": len(todo), "chain": max(depth.values(), default=0), "median_width": widths[len(widths) // 2] if widths else 0,
            "most_held": top}


def behind(seq, after):
    """{task: how many tasks come after it, directly or not}, for tasks given in an order where each comes after its needs."""
    bit, below = {t: 1 << i for i, t in enumerate(seq)}, {}
    for t in reversed(seq):   # from the last task of each chain back to the first
        below[t] = 0
        for n in after.get(t, []):
            if n in bit:
                below[t] |= bit[n] | below[n]
    return {t: bin(below[t]).count("1") for t in seq}


def findings(cards):
    """Every finding as (severity, task, text). Severity is "blocker" or "warning"."""
    level, out = profile(), []
    gone, cards = {c["task"] for c in cards if cancelled(c)}, [c for c in cards if not cancelled(c)]
    out += [("blocker", c["task"], f"needs task {n}, which is cancelled: take the need off the card, or plan what it was needed for again") for c in cards
            if c["status"] in OPEN for n in needs_of(c) + ends_after(c) if n in gone]
    if gone:   # the same rule for an acceptance point that was moved to a task and lost it
        from team_evid import moved_to
        known = {c["task"] for c in cards}
        out += [("blocker", r["task"], f"point {p['id']} of its acceptance list was moved to task {p['moved']['to']}, and is checked nowhere now: it is an open item of task {r['task']} again. "
                 "Move it to a task that is not cancelled (--moved-to), or check it here") for r in records("acceptance") if r["task"] in known for p in r["criteria"] if p.get("moved") and not moved_to(p)]
    strict = "blocker" if level != "small" else "warning"
    todo = [c for c in cards if c["status"] in OPEN]
    seq, circle, after, waits = order(cards)
    many, quarter = behind(*[order(todo)[k] for k in (0, 2)]), share(todo)   # what waits for one step of a person or for one list
    out += [("blocker", t, "is in a circle of needs") for t in circle]
    goals = {}
    for c in cards:
        goals.setdefault(" ".join(c.get("goal", "").lower().split()), []).append(c["task"])
    for goal, tasks in goals.items():
        if goal and len(tasks) > 1:
            out += [(strict, t, f"has the same goal as {len(tasks) - 1} other tasks; a goal is true only for its own task")
                    for t in tasks if t in {c['task'] for c in todo}]
    parts = {}
    for c in todo:   # cards of an import that gave every part the whole list
        if c["status"] == "Specified" and parent_of(c) and (ROOT / f"acceptance/{c['task']}.json").exists():
            parts.setdefault(parent_of(c), {})[c["task"]] = [p for p in load(ROOT / f"acceptance/{c['task']}.json")["criteria"] if not p.get("moved")]
    out += [("warning", tasks[0], same_text(f"task {parent}" if parent in {c["task"] for c in cards} else parent, tasks, texts)
             + ": team.py criterion product-manager <part> --id <point> --moved-to <the part that owes it> --reason \"...\"") for parent, lists in sorted(parts.items()) for tasks, texts in same_points(lists)]
    owner = {}
    for c in cards:
        for thing in c.get("provides", []):
            owner.setdefault(thing, []).append(c["task"])
    out += [(strict, tasks[1], f"provides '{thing}', which task {tasks[0]} also provides; each thing has one owner")
            for thing, tasks in owner.items() if len(tasks) > 1]
    before = {}
    for t in seq:
        before[t] = set(waits[t]).union(*(before[n] for n in waits[t])) if waits[t] else set()
    for c in todo:
        later = ends_after(c)   # a card that passes after another one builds on the agreed interface of that one, and of what comes before it
        agreed = before.get(c["task"], set()).union(later, *(before.get(t, set()) for t in later))
        for thing in c.get("uses") or []:
            if thing not in owner:
                out.append((strict, c["task"], f"uses '{thing}', which no task provides (record it as existing with --provides on a done task, or name a stand-in)"))
            elif not any(o in agreed or o == c["task"] for o in owner[thing]):
                out.append((strict, c["task"], f"uses '{thing}' from task {owner[thing][0]}, which is not among its needs (--need-add {owner[thing][0]}=\"{thing}\"; or --passes-after {owner[thing][0]} when an agreed interface of it is enough to begin)"))
        if level == "large" and not c.get("provides"):
            out.append(("warning", c["task"], "names nothing it provides; cannot check who owns what"))
        if c.get("person_step"):
            n = many.get(c["task"], 0)
            out.append(("warning", c["task"], f"needs a person: {c['person_step']}. {n} tasks wait behind it"
                        + ("; make it small and bring it forward" if n > quarter else "")))
        path = ROOT / f"acceptance/{c['task']}.json"
        points = load(path)["criteria"] if path.exists() else []
        if c["status"] == "Specified" and many.get(c["task"], 0) > quarter:   # the same rule for a list: one that is late holds as many
            from team_evid import list_lacks
            if not path.exists() or list_lacks(c):
                out.append(("warning", c["task"], f"has no final acceptance list, and {many[c['task']]} tasks wait behind it; write it, have it checked and read, before any other list"))
        thin = [p["id"] for p in points if len(p["text"].split()) < 10 and not p.get("check")]
        if thin:
            out.append(("warning", c["task"], f"points {thin[:8]} have fewer than ten words and name no check; a point is a test case, not a title"))
        if level == "large":
            out += [("blocker", c["task"], f"point {p['id']} names no check, expected value or planted fault")
                    for p in points if not (p.get("check") and p.get("expect") and p.get("fault"))][:3]
    return out


def shape_lines(cards):
    s = shape(cards)
    if not s["open"]:
        return []
    lines = [f"SHAPE {s['open']} open tasks; the longest chain of needs is {s['chain']}; {s['median_width']} tasks can run side by side at the median; "
             f"'{s['most_held'][0]}' is held by {s['most_held'][1]} tasks."]
    if s["median_width"] < 2 or s["chain"] > s["open"] * 0.6:
        lines.append("SHAPE The plan is mostly one chain: a second builder would not make it faster. Split work so tasks need less of each other first.")
    return lines


PART = "part of|parent|parent task|parent id"   # the names a plan gives to the task that a card is a part of


def words(text):
    return " ".join(str(text).lower().replace("_", " ").replace("-", " ").split())


def parent_of(card):
    """The task that this card is a part of, or "". A card imported by an earlier version has it under `extra`."""
    return str(card.get("part_of") or next((v for k, v in (card.get("extra") or {}).items() if words(k) in PART.split("|")), "")).strip()


def same_points(parts):
    """[(tasks, texts)] for {task: its points}: the points that several parts of one task carry word for word, the largest group first."""
    who = {}
    for task, points in parts.items():
        for text in {words(p["text"]) for p in points}:
            who.setdefault(text, []).append(task)
    groups = {}
    for text, tasks in who.items():
        if len(tasks) > 1:
            groups.setdefault(tuple(tasks), []).append(text)
    return sorted(groups.items(), key=lambda g: (-len(g[1]), g[0]))


def proved_elsewhere(task, points):
    """[(point, task, its point, commit)]: the points of this list that another task has proven already, word for word. Asked before anything is built for them."""
    has = {}
    for r in records("acceptance"):
        for p in r["criteria"] if r["task"] != task else []:
            if p.get("passes") and not p.get("moved"):
                has.setdefault(words(p["text"]), (r["task"], p["id"], p.get("commit") or "?"))
    return [(p["id"], *has[words(p["text"])]) for p in points if not p.get("passes") and not p.get("moved") and words(p["text"]) in has]


def same_text(parent, tasks, texts):
    """The one sentence about such a group, at the import and in the plan."""
    return f"{len(tasks)} parts of {parent} carry the same {len(texts)} points ({', '.join(tasks[:8])}{' ...' if tasks[8:] else ''}): say which part owes each"


def share_out(cards, miss):
    """At the import: the points of the parts of one task, each given to the part that owes it. `cards` is [(card, points)], where a card may
    carry `owes`, the ids of the points it owes, as the plan names them. Returns [(card, points)] and says each finding with miss(place, text): without a word of the plan nothing is
    guessed and nothing taken away. A point that no part owes is on no card then, so it is a finding, and so is a part that owes none."""
    groups, found, out = {}, [], dict((c["task"], points) for c, points in cards)
    for card, points in cards:
        if parent_of(card) and points:
            groups.setdefault(parent_of(card), []).append((card, points))
    for parent, parts in groups.items():
        shared = same_points({c["task"]: points for c, points in parts})
        if not any(c.get("owes") for c, _ in parts):
            found += [same_text(parent, tasks, texts) + " (a column named owes with the ids of its points, or the setting import_fields.owes)" for tasks, texts in shared]
            continue
        common, owed = {t for _, texts in shared for t in texts}, set()
        for card, points in parts:
            mine = [p for p in points if p["id"] in (card.get("owes") or [])]
            found += [f"task {card['task']} owes point {i}, which is not on its list" for i in card.get("owes") or [] if i not in [p["id"] for p in points]]
            owed |= {words(p["text"]) for p in mine}
            out[card["task"]] = [p for p in points if p in mine or words(p["text"]) not in common]
            if not out[card["task"]]:
                found.append(f"task {card['task']}, a part of {parent}, owes no point: say which one, or it is checked by nothing")
        lost = {words(p["text"]): p for _, points in parts for p in points if words(p["text"]) in common - owed}
        found += [f"no part of {parent} owes point {p['id']} ({p['text'][:80]}), so no card carries it: say which part owes it" for p in lost.values()]
    for line in found:
        miss("points", line)
    return [(c, out[c["task"]]) for c, _ in cards]


ACTIVE = ("In progress", "In review")




BIG_PLAN = 100   # more cards than this: the board and the cycle show what matters now and count the rest


def path_form(path):
    """The one form of a path in the repository: ./src//x.py, src/x.py and src/x.py/ name one file. Raises ValueError for a path that leaves the repository."""
    form = posixpath.normpath(unicodedata.normalize("NFC", str(path)).strip()) if str(path).strip() else ""
    if form.startswith("/") or form.split("/")[0] in ("..", "~"):
        raise ValueError(f"{path} leaves the repository: name each path from its top folder")
    return "" if form == "." else form


def same_place(paths):
    """The paths of a card as they are compared. A card of an earlier version may hold one that is refused today: its text counts."""
    return [compared(p)[0] for p in paths]


@lru_cache(maxsize=None)   # a plan compares each path with those of many cards
def compared(path):
    """The form of a path, and the start of every path below it."""
    try:
        form = path_form(path)
    except ValueError:
        form = str(path)
    return form, form.rstrip("/") + "/"


def overlap(one, two):
    """True when two lists of paths share a file or folder."""
    if not one or not two:
        return False
    two = [compared(p) for p in two]
    return any(a == b or a.startswith(below_b) or b.startswith(below_a) for a, below_a in map(compared, one) for b, below_b in two)


def paths_of(card):
    """Every path a card works on: those it holds and those it only adds lines to."""
    return list(card.get("holds") or []) + list(card.get("adds") or [])


def paths_in(text):
    """The words of a text that can be a path in the repository: with a / in it, or with the ending of a file."""
    out = []
    for word in re.split(r"[\s`'\"()<>\[\]{},;:|=*?$]+", text):
        word = word.rstrip(".")
        if re.search(r"[^/]/|\.\w{1,8}$", word) and word[0] not in "/~" and ".." not in word.split("/"):   # a path outside the repository, or an address, is no file of a card
            out.append(path_form(word))
    return [p for p in dict.fromkeys(out) if p]


def unnamed(card, points, by, exists):
    """[(path, point)] that the acceptance list names and the card does not: a path that is in the repository (`exists`), or beside a file of the
    card. A path of a task that it needs, or named under `uses`, is only read, and is no gap. A hint: a path in a text can be an example."""
    known = paths_of(card) + list(card.get("uses") or []) + [p for n in needs_of(card) if n in by for p in paths_of(by[n]) + list(by[n].get("provides") or [])]
    beside = {posixpath.dirname(p) for p in same_place(paths_of(card))} - {""}
    found = {}
    for point in points:
        for path in paths_in(" \n".join(str(point.get(k) or "") for k in ("text", "check", "expect"))):
            if path not in found and not overlap([path], known) and (exists(path) or posixpath.dirname(path) in beside):
                found[path] = point["id"]
    return list(found.items())


def clash(one, two):
    """True when two cards may not be in work at the same time. A file is held against a second change of the same lines; two cards
    that only add lines to it (field `adds`) do not disturb each other. The one answer for the start, the scheduler and every view."""
    meet = lambda one, two: overlap(one.get("holds") or [], paths_of(two)) or overlap(one.get("adds") or [], two.get("holds") or [])
    if not meet(one, two):   # most pairs: the setting below can only take files away, so it is read for a pair that meets and for no other
        return False
    from team_settings import settings
    free = set(settings().get("counters") or {})   # changed by a rule, by every task: nobody waits for them
    for upper, lower in ((one, two), (two, one)):
        for path, agreement in (upper.get("shared_files") or {}).items():
            if agreement.get("after") == lower.get("task") and path in (lower.get("holds") or []) and path in (upper.get("holds") or []):
                # Only this exact pair of claims is shared. An overlapping directory still blocks.
                a = {**upper, "holds": [p for p in upper.get("holds", []) if p != path]}
                b = {**lower, "holds": [p for p in lower.get("holds", []) if p != path]}
                if meet(a, {"holds": [path]}) or meet({"holds": [path]}, b):
                    return True
                free.add(path)
    return not free or meet(*({**c, "holds": [p for p in c.get("holds") or [] if p not in free], "adds": [p for p in c.get("adds") or [] if p not in free]} for c in (one, two)))


def card_index(cards):
    """Cards by number, and the cards in work: what blockers() needs, built once for many cards."""
    return {c["task"]: c for c in cards}, [c for c in cards if c["status"] in ACTIVE]


def needs_of(card):
    """The needs of a card. An earlier version stored the word none as a need; it is read as no need."""
    return [n for n in card.get("needs", []) if n != "none"]


def open_needs(card, by_id):
    return [n for n in needs_of(card) if n not in by_id or not (finished(by_id[n]) or in_review(by_id[n]))]


def in_review(card):
    """True when a need on this card is met before it is Done, for the start alone: the project builds on reported code (work.needs_from = review)."""
    if cancelled(card) or card["status"] == "Specified" or card["step"][0] not in "5678":
        return False
    mode = (settings().get("work") or {}).get("needs_from")
    return mode == "review" or mode == "pass" and any(emit("passed-head", card))


def held_by(card, in_work):
    """The tasks in work that keep the files of this card from it."""
    return [c["task"] for c in in_work if c["task"] != card["task"] and clash(card, c)]


def blockers(card, cards, index=None):
    """Why this task may not start yet. An empty list means it is ready."""
    by_id, in_work = index or card_index(cards)
    return [f"needs task {n} ({by_id[n]['status'] + ', not Done' if n in by_id else 'no card'})" for n in open_needs(card, by_id)] \
        + [f"task {t} is in work and holds the same files" for t in held_by(card, in_work)]


def holds_up(card, cards, behind, by_id):
    """[(tasks behind it, task)] of the Created cards that wait for nothing but would wait for a file of this card once it is in work,
    where more tasks stand behind them than behind this one. The largest first."""
    return sorted(((behind.get(c["task"], 0), c["task"]) for c in cards if c["status"] == "Specified" and c["task"] != card["task"]
                   and behind.get(c["task"], 0) > behind.get(card["task"], 0) and clash(card, c) and not open_needs(c, by_id)), reverse=True)


def holds_up_text(found, most=3):
    """HOLDS UP task NN (n behind): same file, for the first ones."""
    return "" if not found else "HOLDS UP " + ", ".join(f"task {t} ({n} behind)" for n, t in found[:most]) + (f" and {len(found) - most} more" if len(found) > most else "") + ": same file"


def in_circle(cards):
    """Tasks whose needs lead into a circle. One pass without recursion: take away every task whose needs
    are all taken away; what is left cannot be ordered."""
    ids = {c["task"] for c in cards}
    left = {c["task"]: {n for n in c.get("needs", []) if n in ids} for c in cards}
    users = {}
    for task, needs in left.items():
        for n in needs:
            users.setdefault(n, []).append(task)
    free = [task for task, needs in left.items() if not needs]
    for n in free:   # the list grows while it is walked
        for task in users.get(n, []):
            left[task].discard(n)
            if not left[task]:
                free.append(task)
    return {task for task, needs in left.items() if needs}
