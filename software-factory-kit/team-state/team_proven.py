"""What is built and proven, one row for each requirement, in the owner's words. Worked out from the records at the time it is read: nobody types it, and nothing an agent says about itself counts. A requirement works when
every task that builds it is Done and each point of their lists passed on the merged commit; everything less has its own word."""
from team_core import cancelled, finished, records
from team_evid import list_of
from team_life import CREATED, cut, stage_of

WORDS = (("failing", "Failing"), ("works", "Works, checked"), ("partly", "Partly proven"), ("unchecked", "Built, not checked yet"), ("building", "Being built"), ("waiting", "Not started"), ("untested", "No acceptance list"), ("nobody", "No task builds it"))
GOOD = {"works": "good", "partly": "warn", "failing": "bad", "nobody": "bad", "untested": "warn"}


def state_of(cards):
    """(the word, points passed, points in all) for the tasks of one requirement."""
    live = [c for c in cards if not cancelled(c)]
    if not live:
        return "nobody", 0, 0
    lists = {c["task"]: list_of(c["task"]).get("criteria") or [] for c in live}
    points = [p for found in lists.values() for p in found]
    good = sum(1 for p in points if p.get("passes"))
    if any(p.get("checked_by") and not p.get("passes") for p in points):
        return "failing", good, len(points)
    if any(not found for found in lists.values()):
        return "untested", good, len(points)
    if all(finished(c) for c in live):
        return ("works" if good == len(points) else "partly"), good, len(points)
    if good:
        return "partly", good, len(points)
    steps = {stage_of(c) for c in live}
    return ("waiting" if steps == {CREATED} else "unchecked" if all(finished(c) or c["status"] in ("In review", "Closed") for c in live) else "building"), good, len(points)


def rows():
    """[(id, its text, the word, points passed, in all, its tasks)] in the order of the requirements."""
    cards, wanted = list(records("card")), {}
    for r in records("requirement"):
        wanted[r["id"]] = r["text"]
    gone = cut(cards)   # the owner took them out of the scope
    out, of = [], {}
    for c in cards:
        for rid in dict.fromkeys(c.get("requirements") or []):
            of.setdefault(rid, []).append(c)
    for rid, text in wanted.items():
        mine = of.get(rid, [])
        if rid not in gone:
            out.append((rid, text, *state_of(mine), [c["task"] for c in mine if not cancelled(c)]))
    return out


def cmd_proven(a):
    """One line for each requirement: how far it is, how many points passed, which tasks."""
    found, words = rows(), dict(WORDS)
    for rid, text, word, good, of, tasks in found:
        print(f"{words[word].upper()}  {rid} {text} ({good} of {of} points passed; {'tasks ' + ', '.join(tasks) if tasks else 'no task'})")
    print(f"{sum(r[2] == 'works' for r in found)} of {len(found)} requirements work and are checked." if found else "No requirement is recorded.")
