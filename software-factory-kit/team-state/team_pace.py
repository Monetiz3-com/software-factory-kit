"""How fast the team is, from the records alone: tasks finished today and in the last days, the middle time of each of the eight steps, the time that runs waited for a place, and the
step where most cards stand now. One line on the page and in the cycle of the coordinator, and team.py pace. Nothing here writes a record."""
from datetime import datetime, timedelta, timezone
from statistics import median

from team_checks import checks_of, waited
from team_core import STEPS, aged, finished, read_time, records
from team_hist import events, in_order
from team_life import stage_of

DAYS = 7


def when(line):
    return read_time(line.get("time", ""))


def stays(lines):
    """[(the step, the minutes a card stood there, when it left)] from the journal lines of one card."""
    out, here, since = [], None, None
    for line in in_order(lines):
        at, step = when(line), line.get("step")
        if at is None or step not in STEPS:
            continue
        if step != here:
            if here is not None:
                out.append((here, max(0, (at - since).total_seconds() / 60), at))
            here, since = step, at
    return out


def pace(cards=None):
    """The numbers: done today, hours of today so far, done in each of the last days, {step: middle minutes}, minutes waited for a place in the last day, (step, cards) where most stand."""
    cards, clock = list(records("card")) if cards is None else cards, datetime.now(timezone.utc)
    since, done, times = clock - timedelta(days=DAYS), {}, {}
    ended = {c["task"] for c in cards if finished(c)}
    for task, lines in events().items():
        for step, minutes, left in stays(lines):
            if left >= since:
                times.setdefault(step, []).append(minutes)
        last = next((when(x) for x in in_order(lines) if finished(x)), None)
        if task in ended and last and last >= since:
            done[last.date()] = done.get(last.date(), 0) + 1
    runs = {(r.get("by"), r.get("run") or r.get("time")): waited(r) or 0 for r in checks_of() if r.get("at", 0) > clock.timestamp() - 86400}
    now_at = {}
    for c in cards:
        if c["status"] in ("In progress", "In review", "Closed"):
            now_at[stage_of(c)] = now_at.get(stage_of(c), 0) + 1
    most = max(now_at.items(), key=lambda s: (s[1], s[0])) if now_at else None
    return {"today": done.get(clock.date(), 0), "hours": max(1, clock.hour + clock.minute / 60), "days": [done.get((clock - timedelta(days=n)).date(), 0) for n in range(DAYS)],
            "steps": {s: median(times[s]) for s in STEPS if times.get(s)}, "waited": sum(runs.values()) / 60, "most": most}


def pace_line(cards=None):
    """One line; "" while nothing is finished and nothing is in work."""
    p = pace(cards)
    if not p["steps"] and not p["most"]:
        return ""
    steps = ", ".join(f"{s.split()[0]}: {aged(round(m))}" for s, m in p["steps"].items())
    return (f"SPEED: {p['today']} tasks done today ({p['today'] / p['hours']:.1f} an hour), {sum(p['days'])} in the last {DAYS} days ({sum(p['days']) / DAYS / 24:.2f} an hour)"
            + (f". Middle minutes of each step: {steps}" if steps else "") + f". Runs waited {aged(round(p['waited']))} minutes for a place in the last day"
            + (f". Most open tasks stand at '{p['most'][0]}' now ({p['most'][1]})" if p["most"] else ""))


def cmd_pace(a):
    """How fast the team is: tasks done, the middle time of each step, and where the cards wait now."""
    p = pace()
    print(pace_line() or "SPEED: nothing is finished and nothing is in work yet.")
    print("DONE on each day, today first: " + ", ".join(map(str, p["days"])))
    for step, minutes in p["steps"].items():
        print(f"STEP {step}: {aged(round(minutes))} minutes in the middle")
