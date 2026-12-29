"""What the plan lacks before work can go on: the problems of the cards, and the needs a recorded plan file gives a task
that its card does not name (read again from the file when it is on this computer)."""
from pathlib import Path
from team_core import ROOT, load, records, over, cancelled
from team_arch import card_components, components, start_problems
from team_check import in_circle
from team_settings import config, limit_split, tracker


def needs_gap(cards):
    """Cards that are not finished and name fewer needs than their row of the recorded plan file: [(task, [missing])],
    and the name of the plan. The plan files are read again when they are on this computer, so that a column name
    added to the setting import_fields after the import counts; else the needs are those read at the import."""
    path = ROOT / "plan/imported.json"
    if not path.exists():
        return [], ""
    record = load(path)
    plan, here = dict(record.get("needs") or {}), [f for f in record.get("files", []) if Path(f).exists()]
    unread = ""
    if here:
        try:   # the importer is a tool beside the state tool: a state folder without it keeps the needs read at the import
            from import_plan import NAMES, field_names, names, norm, scalar
            from import_read import read_plan
            field_names()
            for file in here:
                for label, pairs in read_plan(file, lambda *x: None):
                    row = {NAMES.get(norm(k)): v for k, v in pairs}
                    task = scalar(label, "task", row.get("task"))
                    if task and row.get("needs") is not None:
                        plan[task] = names(label, "needs", row["needs"])
        except (ImportError, OSError, ValueError, KeyError, SystemExit) as why:   # a plan file that can no longer be read: the needs read at the import stand, and the plan says so
            unread = f" (it can no longer be read: {str(why)[:80]}; the needs read at the import stand)"
    by_id = {c["task"]: c for c in cards}
    gap = [(t, [n for n in needs if n not in by_id[t].get("needs", []) and n != t]) for t, needs in sorted(plan.items())
           if t in by_id and by_id[t]["status"] != "Closed" and not over(by_id[t])]
    files = record.get("files", [])
    return [(t, n) for t, n in gap if n], ((Path(files[0]).name + (f" and {len(files) - 1} more" if len(files) > 1 else "")) if files else "that was imported") + unread


def suspicious_needs(cards):
    """Needs that may only be an order: the two cards share no path, nothing the needed card provides is used by the card that
    needs it, and the need gives no reason (field needs_why). Returns ([(task, needed task)], how many cards could start at most
    if none of them were real). First the needs that alone keep a card waiting, the most tasks behind that card first: a need
    beside the work in hand frees a card at once, one deep in the chain frees nothing yet."""
    from team_check import needs_of, open_needs, overlap, paths_of
    from team_queue import chain_behind
    by, behind, out, most = {c["task"]: c for c in cards}, chain_behind(cards)[0], [], 0
    for c in (c for c in cards if c["status"] == "Specified"):
        left = open_needs(c, by)
        odd = [n for n in needs_of(c) if n in by and not over(by[n]) and not (c.get("needs_why") or {}).get(n)
               and not overlap(paths_of(c), paths_of(by[n])) and not set(by[n].get("provides") or []) & set(c.get("uses") or [])]
        most += set(left) <= set(odd)
        out += [(len(left) > 1, -behind.get(c["task"], 0), c["task"], n) for n in odd]
    return [x[2:] for x in sorted(out, key=lambda x: x[:2])], most


def forced_rows(cards, most=5):
    """The files that tie cards into one row, however many builders there are: a file that a large share of the open cards hold,
    or more of them than the longest chain of needs is long. The largest first; then the full files that cards still add to."""
    from team_arch import too_long
    from team_check import OPEN, counted_paths, shape, share
    from team_land import repository
    todo = [c for c in cards if c["status"] in OPEN]
    top = lambda field, least: sorted(((n, p) for p, n in counted_paths(todo, field).items() if n >= least), key=lambda x: (-x[0], x[1]))
    held, adds = top("holds", min(share(todo), max(shape(cards)["chain"] + 1, 3))), top("adds", 1)
    root = repository(None) if held or adds else None
    full = too_long(root, [p for _, p in held + adds]) if root else set()
    lines = [f"FORCED ROW {p}: {n} open cards hold it, one after another" + ("; it is over the size limit, so a card that adds to it cannot pass" if p in full else "") for n, p in held]
    if held:
        lines[0] += ". Where a card only adds lines, name the file in --adds in place of --holds"
    lines = lines[:most] + ([f"FORCED ROW: and {len(lines) - most} more files"] if len(lines) > most else [])
    return lines + [f"FULL FILE {p}: {n} open cards add to it and it is over the size limit, so they cannot pass: split it first" for n, p in adds if p in full][:most]


SLICES = 3   # from so many cards on, one requirement is built in slices


def whole_lacks(cards):
    """[what a feature built in slices still lacks]: a last card that needs all the others of its requirement and plays the whole, judged by somebody who
    judged none of them. Each slice passes by itself; what only their meeting shows, no reviewer of a slice looks for."""
    from team_check import needs_of
    from team_evid import verdicts
    from team_roles import kind_of
    by, out = {c["task"]: c for c in cards if not cancelled(c)}, []

    def below(task):
        todo, found = [task], set()
        while todo:
            for n in needs_of(by[todo.pop()]):
                if n in by and n not in found:
                    found.add(n)
                    todo.append(n)
        return found
    for r in [r["id"] for r in records("requirement")]:
        mine = {t for t, c in by.items() if r in (c.get("requirements") or []) and c.get("kind") != "documents"}
        if len(mine) < SLICES or all(over(by[t]) for t in mine):
            continue
        last = next((t for t in sorted(mine) if mine - {t} <= below(t)), None)
        if not last:
            out.append((r, f"is built in {len(mine)} slices, and no last card plays the whole of it: one that needs all of them (--needs), with a list that walks the feature from one end to the other"))
            continue
        judged = {by[t].get("reviewer") for t in mine - {last}} - {None, ""} | {v["from"] for t in mine - {last} for v in verdicts(t)}   # a card that names no reviewer yet is judged by nobody
        free = sorted(role for role in config().get("roles") or {} if kind_of(role) == "reviewer" and role not in judged)
        if by[last].get("reviewer") in judged and free and not over(by[last]):
            out.append((r, f"is played as a whole by task {last}, and its reviewer {by[last]['reviewer']} judged slices of it: name one who judged none (--reviewer {free[0]})"))
    return out


def agreement_lacks(cards):
    """Why the plan cannot be agreed yet. The record of the owner's word asks here, and so does the line that asks for it."""
    from team_check import findings
    if not cards:
        return ["there are no task cards"]
    return limit_split(plan_problems(cards) + [f"task {t} {text}" for sev, t, text in findings(cards) if sev == "blocker"])[0] \
        + [f"the product manager has not recorded {what}" for what, there in (("the vision (team.py vision)", (ROOT / "plan/vision.json").exists()),
                                                                             ("any requirement (team.py requirement)", any(True for _ in records("requirement")))) if not there]


def plan_problems(cards):
    """Ways the task register and the requirements have drifted apart. The product manager fixes each."""
    known = {r["id"] for r in records("requirement")}
    by_id = {c["task"]: c for c in cards}
    comps = components()
    from team_life import cut
    known_cut, cards = cut(cards), [c for c in cards if not cancelled(c)]
    covered = known_cut | {r for c in cards for r in c.get("requirements", [])}
    out = [f"requirement {r} is covered by no task" for r in sorted(known - covered)]
    used = {c for card in cards for c in card_components(card, comps)}
    out += [f"component {c} of the architecture is built by no task" for c in sorted(set(comps) - used)]
    for c in cards:
        if c["status"] == "Specified" and known:
            why = start_problems(c, comps, True)
            if why:
                out.append(f"task {c['task']} is not tied to the whole: " + "; ".join(why))
    for c in cards:
        out += [f"task {c['task']} names requirement {r}, which is not recorded" for r in c.get("requirements", []) if known and r not in known]
        out += [f"task {c['task']} needs task {n}, which has no card" for n in c.get("needs", []) if n not in by_id and n != "none"]
        if c["status"] == "Specified":
            missing = [what for what, ok in (("goal", c.get("goal")), ("reviewer", c.get("reviewer")),
                                             ("acceptance list", (ROOT / f"acceptance/{c['task']}.json").exists()),
                                             ("statement of what it uses", c.get("uses", []) is not None),
                                             ("issue in the tracker (--issue N)", c.get("issue") or tracker() != "issues")) if not ok]
            if missing and all(n in by_id and by_id[n]["status"] != "Specified" for n in c.get("needs", [])):
                out.append(f"task {c['task']} is next in line but has no " + ", no ".join(missing))
    stuck = in_circle(cards)
    out += [f"task {c['task']} is in a circle of needs" for c in cards if c["task"] in stuck]
    return out
