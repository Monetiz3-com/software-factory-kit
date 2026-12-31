"""The state of an agent, worked out in one place from the records: every view, the stop hook and the scheduler ask here."""
from team_core import HUB, over, STALE_AFTER, TURN_LIMIT, Refused, read_time, ROOT, lines_of, load, records, repair, replied
from team_programs import computer, group_of
from team_rest import paused, rest_end, resting, word
from team_settings import limit_tasks
import json
from datetime import datetime
from datetime import timedelta
from datetime import timezone


REPEAT_LIMIT = 3   # the same status, or the same owed actions, this many times in a row: looping or stalled


FAIL_LIMIT = 2     # verdicts of NOT PASS on one task before the approach must change


SILENT_AFTER = timedelta(hours=6)   # a task holder with no record for this long must be recovered


def age(text):
    then = read_time(text)
    if then is None:
        raise Refused(f"'{str(text)[:40]}' is not a time of a record (YYYY-MM-DD HH:MM UTC). Write records with team.py, not by hand")
    return datetime.now(timezone.utc) - then


STATES = ("not started", "ready", "working", "waiting", "paused", "stalled", "replaced")
ACTIVE_STATES = ("ready", "working", "waiting")   # the states in which an agent needs nothing from the coordinator


def last_takeover(role):
    """The time of the last takeover line in the journal of a role, or an empty text. Only the end of the file is read."""
    path = ROOT / f"journal/{role}.jsonl"
    if not path.exists():
        return ""
    with open(path, "rb") as f:
        start = max(0, path.stat().st_size - 65536)
        f.seek(start)
        lines = f.read().decode("utf-8", "replace").splitlines()[bool(start):]   # the window begins somewhere in a line: that one is not whole
    for line in reversed(lines):
        if '"event": "takeover"' in line:
            try:
                return json.loads(line).get("time", "")
            except ValueError:
                raise Refused(f"A takeover line in journal/{role}.jsonl is not valid JSON, so it cannot be said whether {role} was replaced. "
                              f"A journal is written by team.py only. {repair()}")
    return ""


def seen_now(cards=None, messages=None, agents=None):
    """The records the state of every agent is read from, read once for all roles."""
    cards = list(records("card")) if cards is None else cards
    messages = list(records("message")) if messages is None else messages
    agents = list(records("status")) if agents is None else agents
    return {"cards": cards, "asking": {m["from"]: m for m in reversed(unanswered(messages))}, "status": {s["role"]: s for s in agents}, "paused": bool(paused()), "resting": resting()}


OWN = "its own job"   # the word by which every view knows this kind of waiting


def own_job(role):
    """(the job in the background this role named with its time, as its turn record says, or None; what became of it: "" while the role waits for it, else a text). On
    the computer of the job everybody sees that it ended; elsewhere twice its time is the end of the waiting, for a job that died wakes nobody."""
    path = ROOT / f"turns/{role}.json"
    job = load(path).get("job") if path.exists() else None
    if not job:
        return None, ""
    here = ROOT / ".role"
    if job.get("pid") and (job.get("computer") == computer() or here.exists() and here.read_text().strip() == role) and not group_of(job):
        return job, "it ended"
    return job, "twice that time is over" if age(job["at"]) > timedelta(minutes=2 * job["minutes"]) else ""


def job_text(job):
    return f"{OWN} since {job['at']}: '{job['what']}' ({job['minutes']} minutes named)"


def agent_state(role, seen=None):
    """Where an agent stands: (one of STATES, the reason in words). The one place that works it out: the brief, the cycle,
    the dashboard, the stop hook (team.py agent-state) and the scheduler all ask here. The order of the rules is the
    order of this function: the owner's pause first, then what the records of the role say."""
    seen = seen or seen_now()
    status = seen["status"].get(role)
    if seen["paused"]:
        return "paused", "the owner has paused the team"
    if role in seen["resting"]:
        rest = seen["resting"][role]
        return "paused", f"it rests until {rest_end(rest)}: \"{word(rest)[1]}\""
    taken = last_takeover(role)
    if status is None and not taken and any(e["event"] != "model" for e in lines_of(ROOT / f"journal/{role}.jsonl")):
        status = {}   # it has recorded something, only no status yet
    if status is None and not taken:   # a model record is who the role is, written when its folder is made; only a status says that a chat lives
        return "not started", "no chat of this role has recorded anything"
    if taken and (status is None or taken > status.get("updated", "")):
        return "replaced", f"a new chat took the role over on {taken} and has not recorded a status yet"
    status = status or {}
    held = [c for c in seen["cards"] if c["held_by"] == role and c["status"] in ("In progress", "In review")]
    task = status.get("task", "none")
    only = limit_tasks()
    if status.get("blocked", "none") != "none" and (not only or task in only or task == "none"):   # a block on a task that the owner left out for now keeps nobody from the others
        return "waiting", f"blocked: {status['blocked']}"
    if role in seen["asking"]:
        m = seen["asking"][role]
        return "waiting", f"for {m['to']} to answer its {m['type']} {m['id']}"
    job, over_ = own_job(role)
    if job and not over_:
        return "waiting", f"for {job_text(job)}"
    moving = [c for c in held if (not only or c["task"] in only) and c.get("blocked", "none") == "none"]   # what the owner left out for now, and what is blocked, stands still by order
    if any(silent(c) for c in moving):
        return "stalled", f"it holds task {moving[0]['task']} and recorded nothing for {int(SILENT_AFTER.total_seconds() // 3600)} hours"
    if held and not moving:
        return "waiting", f"its task {held[0]['task']} " + (f"is blocked: {held[0]['blocked']}" if held[0].get("blocked", "none") != "none" else "is outside what the owner limited the work to")
    if task != "none" and (not only or task in only) and status.get("updated") and age(status["updated"]) > STALE_AFTER:
        return "stalled", f"its last status is older than {int(STALE_AFTER.total_seconds() // 3600)} hours"
    if status.get("turns_on_step", 0) > TURN_LIMIT:
        return "stalled", f"{status['turns_on_step']} turns on one step"
    if status.get("repeats", 0) >= REPEAT_LIMIT - 1:
        return "stalled", f"the same status {status['repeats'] + 1} times in a row"
    if held:
        return "working", f"task {held[0]['task']}, step {held[0]['step']}"
    named = next((c for c in seen["cards"] if c["task"] == task and c["status"] != "Specified" and not over(c)), None) if task != "none" else None
    if named:   # work on a card another role holds: the documents of a closed task, a second reading
        return "working", f"task {task}, step {status.get('step', 'none')}"
    return "ready", "it holds no task in work"


def able(role, seen):
    """May this role be given work? Its chat was started once, and nobody put it to rest."""
    return role not in seen["resting"] and agent_state(role, seen)[0] != "not started"


def cmd_agent_state(a):
    """Print the state of a role in one line: the state, then the reason. The hooks ask here."""
    state, why = agent_state(a.name or a.role)
    print(f"{state}: {why}")


def silent(card):
    """True when the holder of a task in work has written nothing on the card for too long."""
    if card["status"] not in ("In progress", "In review") or card["held_by"] == HUB:
        return False
    path = ROOT / f"status/{card['held_by']}.json"
    return min(age(card["updated"]), age(load(path)["updated"]) if path.exists() else age(card["updated"])) > SILENT_AFTER


def unanswered(messages):
    """Questions, blockers and escalations sent to the coordinator that no message replies to yet. One about a task that ended since asks for nothing any more."""
    done = replied(messages)
    open_ones = [m for m in messages if m["to"] == HUB and m.get("needs_reply") and m["id"] not in done]
    ended = {}
    for task in {m["task"] for m in open_ones} - {"none"}:
        card = load(ROOT / f"tasks/{task}.json") if (ROOT / f"tasks/{task}.json").exists() else {}
        ended[task] = card.get("updated", "") if card and over(card) else ""
    return [m for m in open_ones if m["time"] > ended.get(m["task"], "")]


def repeated_failures(messages, cards):
    """Open tasks with two or more NOT PASS verdicts and no decision recorded after the latest one. A card that started from mark 4 on asks its builder
    for a new design instead (team_design.rethink)."""
    found, failed, decisions = [], {}, {}
    for m in messages:
        if m.get("result") == "NOT PASS":
            failed.setdefault(m["task"], []).append(m)
    for d in records("decision"):
        decisions.setdefault(d["task"], []).append(d["time"])
    for card in cards:
        fails, decided = failed.get(card["task"], []), decisions.get(card["task"], [])
        if (card.get("rules") or 0) < 4 and card["status"] != "Closed" and not over(card) and len(fails) >= FAIL_LIMIT and not any(t >= fails[-1]["time"] for t in decided):
            found.append(card["task"])
    return found
