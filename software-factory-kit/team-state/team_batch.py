"""The states of a candidate, the joined commit that waits to become the development branch. One table says for each state what the two
commands do and which command comes next; the state itself is worked out at every look, from git and the records, and never kept.
"Closed" only stops new tasks joining: a red run, a hold or a branch that moved meanwhile is asked before it."""
import re

from team_core import card_of
from team_joined import waiting, not_ready
from team_land import git, same
from team_owed import owed_on
from team_settings import work
from team_speed import minutes

NONE, OPEN, CLOSED, RED, GREEN, HELD, OVERTAKEN, MOVED = "none", "open", "closed", "checked red", "checked green", "held", "overtaken", "moved"
# state: (what it means, what `candidate` does, what `candidate --move` does, the command that comes next)
STATES = {
    NONE: ("no joined commit waits", "makes one of every task with a PASS that may go", "refuses", "team.py candidate {role}"),
    OPEN: ("its full run is owed", "makes it anew, with what passed since", "refuses", "{run}"),
    CLOSED: ("its full run is owed, and it takes no more work", "names it again; what passed since goes into the next one", "refuses", "{run}"),
    RED: ("the run on several tasks was red", "splits it: one task at a time, the smallest change first", "refuses", "team.py candidate {role}"),
    GREEN: ("its full run passed", "refuses", "moves the branch, once the proofs and the journeys are known on it", "{last}"),
    HELD: ("a task in it may not go now: held, sent back, or passed anew", "makes a new one of the others", "refuses", "team.py candidate {role}"),
    OVERTAKEN: ("the branch moved after it was made", "makes a new one on the branch as it is", "refuses", "team.py candidate {role}"),
    MOVED: ("the branch holds it, and merge records are missing", "refuses", "writes the records", "team.py candidate {role} --move")}


def full_run(role, made, held):
    """The commands of the run that a candidate owes, one after another."""
    from team_settings import setting
    tasks, kind = ",".join(t for t, _, _ in held), "full" if (setting("checks") or {}).get("full") else "quick"
    return [f"team.py copy {role} {held[0][0]} --commit {made} --for check", f"in that copy: ../../state/checks.sh {kind}" + (" --for merge" if kind == "full" else ""),
            f"team.py checked {role} {tasks} --commit {made} --result pass --command {kind} --minutes <N> --run \"<the facts it printed>\" (or --result fail, with --body \"<its last lines>\")"]


def steps_on(role, root, base, made, held):
    """What comes next for a checked candidate: the journeys and the proofs of its deep tasks, where their record is missing, then the move."""
    owed, move = owed_on(role, root, base, made, held), f"team.py candidate {role} --move"
    return ", then ".join([f"{', '.join(n for k, n, _ in owed if k == 'journey')}: walk what the lines JOURNEY of team.py candidate {role} name"] * any(k == "journey" for k, *_ in owed)
                          + [f"team.py candidate {role} --prove"] * any(k == "proofs" for k, *_ in owed) + [move])


def closed(held):
    """Why this candidate takes no more work, or "": it is full, or its first task has waited long enough. What passes later goes into the next one, so that one run ends."""
    from team_evid import verdicts
    most, wait = work("batch_most", 8), work("batch_minutes", 120)
    oldest = max((minutes(verdicts(t)[-1]["time"]) for t, _, _ in held), default=0)
    return f"it holds {len(held)} tasks (work.batch_most {most})" if len(held) >= most else f"its first task waits for {int(oldest)} minutes (work.batch_minutes {wait})" if oldest >= wait else ""


def lack_of_run(part, candidate, root):
    from team_evid import run_lack
    task, _, head = part
    return run_lack(card_of(task), "close", {"refs": {"commit": candidate}, "verdict": head, "root": root})


def red_on(made, tasks):
    """The tasks whose newest run on joined work was red on this very commit."""
    from team_evid import batch_fail
    return [t for t in tasks for run in [batch_fail(card_of(t))] if run and same(run["commit"], made)]


def state_of(role, root, now_at, made, held, base):
    """(the state, why in words) of the joined commit `made`, which holds these tasks on this base."""
    if not held:
        return NONE, "there is no candidate"
    waits, name = {c["task"]: (c, commit) for c, commit in waiting()}, f"the candidate {made[:12]} (task {', '.join(t for t, _, _ in held)})"
    lost = [t for t, _, head in held if t not in waits or not same(waits[t][1], head)]
    if git(root, "merge-base", "--is-ancestor", made, now_at) is not None:
        return (MOVED, f"the branch holds {name} already, and its merges are not recorded yet") if len(lost) < len(held) else (NONE, "there is no candidate")
    if base != now_at:
        return OVERTAKEN, f"the branch moved to {now_at[:12]} after {name} was made from {base[:12]}: what would be there was not checked"
    if lost:
        return HELD, f"task {', '.join(lost)} has no PASS on the commit that is in {name} any more"
    stop = [(t, why) for t, _, _ in held for why, _ in [not_ready(root, *waits[t])] if why]
    if stop:
        return HELD, f"{name} may not go as it is: " + "; ".join(f"task {t}: {why}" for t, why in stop)
    if red_on(made, [t for t, _, _ in held]):
        return RED, f"the run on {name} was red, so its tasks go one at a time"
    if not any(lack_of_run(p, made, root) for p in held):
        return GREEN, f"{name} is checked"
    return (CLOSED, closed(held)) if closed(held) else (OPEN, f"{name} waits for its full run")


def next_of(state, role, root, made, held, base):
    """The command that leads out of this state, as it is typed."""
    form = STATES[state][3]
    return form.format(role=role, run=", ".join(full_run(role, made, held)) if "{run}" in form else "", last=steps_on(role, root, base, made, held) if "{last}" in form else "")


def refusal(text, way):
    """A refusal that ends with the next command. One that names a command already is left as it is."""
    return text if re.search(r"team\.py|checks\.sh", text) else f"{text}. Next: {way}"
