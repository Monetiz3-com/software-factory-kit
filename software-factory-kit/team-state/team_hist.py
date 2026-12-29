"""What happened to a card, read from the journals: its lines in order, the stages it passed, the moves on the owner's
word, the baseline of an upgrade. A journal line says what happened and proves nothing; the evidence is in team_life."""
from team_core import HUB, ROOT, journal, lines_of, records
from team_life import CREATED, passed, stage_of


def events(task=None):
    """Card lines of every journal, for one task or by task. They say what happened and in what order; they prove nothing."""
    found = {}
    for e in records("journal"):
        if e.get("event") == "card" and e.get("task") and (task is None or e["task"] == task):
            found.setdefault(e["task"], []).append(e)
    return found.get(task, []) if task is not None else found


def in_order(lines):
    """Journal lines of one card in the order they were written: the number of the line, then the time to the second."""
    return sorted(lines, key=lambda e: (e.get("n", 0), e.get("at") or e.get("time", "")))


def moved(role, card, entry):
    """The journal line of a card write. Every line names the stage and its number on this card; a change of stage names the move too."""
    n = 1 + max((e.get("n", 0) for e in events(card["task"])), default=0)
    journal(role, "card", task=card["task"], step=card["step"], held_by=card["held_by"], status=card["status"], n=n, **(entry or {"stage": stage_of(card)}))


BY_TASK = {}   # the card lines of that file by task, for the list that lines_of holds now


def hub_lines(task=None):
    """Card lines of the coordinator's own journal file: only they carry the owner's word and the baseline of an upgrade."""
    lines = lines_of(ROOT / f"journal/{HUB}.jsonl")
    if BY_TASK.get("lines") is not lines:   # one pass over the file, not one for each card: it is the longest of all
        BY_TASK.clear()
        BY_TASK.update(lines=lines, cards=[e for e in lines if e.get("event") == "card"], task={})
        for e in BY_TASK["cards"]:
            BY_TASK["task"].setdefault(e.get("task"), []).append(e)
    return list(BY_TASK["cards"] if task is None else BY_TASK["task"].get(task, []))


def owner_moves(task=None):
    """Every move made on the owner's word, read from the coordinator's journal: a card cannot drop one."""
    return [{"task": e["task"], "from": e.get("was"), "to": e.get("stage"), "words": e["owner_said"], "time": e.get("time", ""), "by": HUB}
            for e in in_order(hub_lines(task)) if str(e.get("owner_said") or "").strip() and e.get("was")]


def baseline(task):
    """The stage an upgrade recorded for a card of an earlier version, or None."""
    found = [e for e in in_order(hub_lines(task)) if e.get("baseline")]
    return found[-1] if found else None


def stages_passed(task, lines=None):
    """The stage names of a task in the order it passed them, from its journal lines; the last one is where the card must be."""
    lines = in_order(events(task) if lines is None else lines)
    base = baseline(task)
    if base:   # an upgrade recorded where the card was: its history of this version starts there
        lines = [e for e in lines if (e.get("n", 0), e.get("at") or e.get("time", "")) > (base.get("n", 0), base.get("at") or base.get("time", ""))]
    out = [base["stage"] if base else CREATED]
    for e in lines:
        if "stage" not in e:   # a line of an older version: the step it reached
            stage = CREATED if e.get("status") == "Specified" else e.get("step")
            if stage and stage != out[-1]:
                out.append(stage)
    left, at = [e for e in lines if e.get("was")], out[-1]
    while True:   # each move starts where the one before it ended
        nxt = next((e for e in left if e["was"] == at), None)
        if nxt is None:
            return out
        left.remove(nxt)
        out += passed(nxt["was"], nxt["stage"])
        at = nxt["stage"]
