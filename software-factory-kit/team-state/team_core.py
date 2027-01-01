#!/usr/bin/env python3
"""Shared parts of the team state tool: the fixed words, and reading and writing records."""
import json
import functools
import marshal
import os
import re
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path
from team_kept import Kept
from team_undo import Undo, add, mark_of, replace

ROOT = Path(__file__).parent
KEPT = Kept(ROOT)   # the records that this computer has read already
UNDO = Undo(str(ROOT))   # what this run of the tool changed so far, until it ends
STEPS = ["1 Assign", "2 Confirm pickup", "3 Report", "4 Settle",
         "5 Independently verify", "6 Close", "7 Refresh dashboard", "8 Select next work"]
ASSIGN, PICKUP, REPORT, SETTLE, VERIFY, CLOSE, REFRESH, SELECT = STEPS
STATUSES = ["Specified", "In progress", "In review", "Closed", "Done", "Cancelled"]


def finished(card):
    """Was it delivered? The one test for Done."""
    return card.get("status") == "Done"


def over(card):
    """Is there no work left on it? Done, or cancelled by a recorded decision: the two last places of a card."""
    return card.get("status") in ("Done", "Cancelled")


def cancelled(card):
    return over(card) and not finished(card)

# The protocol: every type of message in one table. The command (team.py send), the check at every save and the views
# read this table; no other place names a type's rules.
# type: (who may send it, the fields it must carry, whether it waits for a reply, what it asks of the receiver)
PROTOCOL = {
    "handover":   ("any role", (), False, "the next move of the card: the tool routes a report and a verdict, the coordinator the rest"),
    "question":   ("any role", ("need",), True, "an answer"),
    "answer":     ("any role", ("reply_to",), False, "nothing: it closes the message it replies to"),
    "blocker":    ("any role", ("need",), True, "an answer, or the thing that is missing"),
    "escalation": ("any role", ("need",), True, "a decision"),
    "decision":   ("coordinator", (), False, "to follow it"),
    "assign":     ("coordinator", (), False, "the work it names; the tool writes one for the role that acts, and that one cites the record that caused it"),
    "info":       ("any role", (), False, "nothing"),
}
TYPES, RESULTS = list(PROTOCOL), ["done", "PASS", "NOT PASS"]
HUB = "coordinator"
HUB_FILES = {"test_mainword.py", "team_access.py", "team_ready.py", "team_needs.py", "team_meter.py", "team_links.py", "team_release.py", "team_face.py", "team_interface.py", "team_help.py", "team_early.py", "team_weight.py", "team_author.py", "team_define.py", "team_sure.py", "team_exam.py", "team_cases.py", "team_limits.py", "team_fence.py", "team_qa.py", "team_repeat.py", "team_except.py", "team_impact.py", "team_input.py", "team_bug.py", "team_known.py", "team_proven.py", "team_trouble.py", "test_borrowed.py", "test_agents.py", "team_deadline.py", "test_finish.py", "test_ready.py", "test_waits.py", "test_dependencies.py", "test_role_access.py", "check_arch.py", "check_safe.py", "team_checks.py", "team_local.py", "team_copies.py", "team_only.py", "team_shell.py", "project.md", "VERSION", "team_intake.py", "lessons.jsonl", "lessons-refused.jsonl", "decisions.jsonl", "config.json", "team.py", "team_core.py", "team_rules.py", "team_cards.py", "team_life.py", "team_sched.py", "team_land.py", "team_proof.py", "team_inbox.py", "team_depth.py", "team_speed.py", "team_chart.py", "team_plan.py", "team_flow.py", "team_loop.py", "team_view.py", "team_hist.py", "team_load.py", "team_queue.py", "team_rest.py", "team_start.py", "team_undo.py", "team_programs.py", "team_prove.py", "team_probes.py", "team_stand.py", "team_design.py", "team_place.py", "team_journey.py", "team_batch.py", "team_owed.py", "team_content.py", "test_outside.py", "test_busy.sh", "team_joined.py", "team_carry.py", "team_main.py", "team_ran.py", "team_retract.py", "team_ci.py", "team_pace.py", "team_lists.py", "team_slots.py", "team_host.py", "team_fresh.py", "team_papers.py", "team_short.py", "team_tests.py", "team_still.py", "team_effect.py", "team_permit.py", "team_top.py", "test_top.py", "test_size.py", "test_prove.py", "team_train.py", "team_route.py", "team_even.py", "team_due.py", "team_awake.py", "team_stack.py", "team_shared.py", "team_runway.py", "test_saves.py", "team_brief.py", "team_send.py", "team_arch.py", "team_owner.py", "team_gate.py", "team_dash.py", "team_facts.py", "team_page.py", "team_check.py", "team_merge.py", "team_bulk.py", "team_doctor.py", "speed.sh", "CHECKSUMS", "import_plan.py", "import_read.py", "checks.sh", "gate.sh", "limits.sh", "test_tools.sh", "e2e.sh", "selftest.sh", "attack.sh", "states.py", "sync.sh", "run.sh", ".gitattributes", ".gitignore", "README.md", "team_agent.py", "team_board.py", "team_docs.py", "team_evid.py", "team_gap.py", "team_kept.py", "team_earlier.py", "team_ahead.py", "team_reach.py", "team_room.py", "team_project.py", "team_roles.py", "team_settings.py"}
STATUS_KEYS = ["role", "task", "step", "doing", "next", "blocked", "needs_coordinator", "updated"]
CARD_KEYS = ["task", "title", "status", "step", "held_by", "next", "blocked", "updated"]
STALE_AFTER = timedelta(hours=24)
TURN_LIMIT = 12   # turns on one step before the board flags the agent as possibly stuck


class Refused(Exception):
    """A rule was broken. The message says what to do."""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def aged(text):
    """A part of a line that changes by itself while nothing happens: a time, an age, the free space. In the text of a turn it
    stands between two marks, so that the tool can tell a brief that changed from one that only grew older."""
    return f"\x0e{text}\x0f" if os.environ.get("KIT_TURN_TEXT") and text else str(text)


def ago(text):
    """How long a recorded time lies back, in words; empty when it is not a time."""
    then = read_time(text)
    if then is None:
        return ""
    minutes = max(0, int((datetime.now(timezone.utc) - then).total_seconds() // 60))
    return aged(f"{minutes} minutes" if minutes < 120 else f"{minutes // 60} hours" if minutes < 48 * 60 else f"{minutes // 1440} days")


def new_id(role):
    import secrets
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"-{role}-{secrets.token_hex(2)}"

# What a record of each folder has at least, whatever version wrote it: what `load` asks before any part of the tool reads it. More fields are never a fault: a later version may add them.
FORM = {"tasks": ("task", "title", "status", "step", "held_by"), "status": ("role", "doing"), "acceptance": ("task", "criteria"), "messages": ("id", "from", "to", "type"), "landed": ("task", "branch", "commit"),
        "checked": ("task", "result"), "proofs": ("id", "task", "role", "at", "result", "commit", "digest"), "designs": ("task", "by"), "docs": ("task", "files"), "qa": ("id", "time"),
        "approvals": ("task", "author", "approver", "commit"), "connections": ("name",), "models": ("role",), "acks": ("message", "role"), "reflections": ("id",), "notes": ("id",), "listchecks": ("task", "kind"),
        "owner": ("id",), "arch": ("task",), "docchecks": ("task",), "ciruns": ("run", "commit", "time", "result"), "ready": ("key", "topic", "by"), "usage": ("role", "places"), "releases": ("name", "targets", "time"), "deadlines": ("name", "until"), "expected": ("task", "role", "text"), "exams": ("id",), "questions": ("id", "key"), "repeats": ("role", "mark", "count"), "freed": ("role", "mark", "count"), "impacts": ("id", "ref", "tasks", "settled"), "inputs": ("id", "points", "receipts"), "known": ("id", "commit", "sources"), "asked": ("id", "question", "by"), "causes": ("task", "number", "found"), "trouble": ("role", "seen"), "settled": ("id", "at"), "interfaces": ("task", "by"), "parts": ("task", "by")}


def misshaped(where, record):
    """Why this is no record of its folder, or ""."""
    folder, _, name = where.partition("/")
    asked = FORM.get(folder, ()) + (("question",) if folder == "owner" and "--" not in name else ())
    lack = [k for k in asked if k not in record] if isinstance(record, dict) else []
    return "it is no record: a list or a bare value stands in it" if not isinstance(record, dict) else f"it lacks {', '.join(lack)}" if lack else ""


LAST = []   # the record files read last, for the one line that says where the tool could not go on


def load(path):
    """One record file, a new copy for each caller. A command asks for the same card many times; the disk is asked for its text once."""
    path = os.fspath(path)
    seen = os.stat(KEPT.place(path))
    mark = (seen.st_ino, seen.st_mtime_ns, seen.st_size)
    kept = KEPT.get(path, mark)   # in the form that python copies fastest: a command asks for one card a dozen times
    if kept is None:
        with open(KEPT.place(path)) as file:
            text = file.read()
        where = path[len(str(ROOT)) + 1:] if path.startswith(f"{ROOT}/") else os.path.relpath(path, str(ROOT))   # thousands of times in one command
        LAST[:] = [where] + LAST[:2]
        try:
            record = json.loads(text)
        except ValueError:
            raise Refused(f"{where} cannot be read: it was changed by hand, or a failed merge left marks in it. {repair()}")
        if misshaped(where, record):
            raise Refused(f"{where} cannot be used: {misshaped(where, record)}. It was changed by hand, or a later version of the tool wrote it. {repair()}")
        kept = KEPT.add(path, mark, marshal.dumps(record))
    return marshal.loads(kept)


def typed(path):
    """A path as it is typed in a shell: every command the tool prints holds its paths this way, so that it can be copied as it stands."""
    return re.sub(r"^=.*", r"'\g<0>'", shlex.quote(str(path)))   # zsh takes a word that begins with = for the name of a program


def quoted(text):
    """A value of a record inside a printed command: in double quotes, as the commands are written everywhere, and as `typed` where it holds a sign that means something there."""
    return typed(text) if re.search(r'[$`"\\!]', str(text)) else f'"{text}"'


def there(rel):
    """True when this file of the state folder exists. Asked thousands of times by one command, so by its name and not by a path object."""
    return os.path.exists(KEPT.place(f"{ROOT}/{rel}"))


def repair():
    """What to run when a record is not what the tool wrote. Nothing that is not shared yet is given up by it."""
    stored = ROOT / ".role"
    role = stored.read_text().strip() if stored.exists() else ""
    return (f"Run ../state/sync.sh {role or os.environ.get('TEAM_ROLE') or '<role>'} --remake: it takes the shared copy and makes every record of yours that is not shared yet again, by its own command")


def no_write(rel, why):
    return Refused(f"{rel} cannot be written in {ROOT}: {why.strerror or why}. The state folder must be writable for this user and the disk have room; this command changed nothing")


WROTE, MADE = [], []   # the records this run of the tool wrote, and [kind, id] of each new one: the log of what is not shared yet keeps both


def wrote(rel, record=None):
    """Note a write of a record."""
    if private(rel):
        return
    WROTE.append(rel)
    if isinstance(record, dict) and record.get("id"):
        MADE.append(["|".join(str(x) for x in (rel.split("/")[0], record.get("type", ""), record.get("to", ""), record.get("task", ""))), str(record["id"])])


def private(rel):
    """What lives on this computer only (a name that begins with a dot) and the generated pages: no records."""
    return rel.startswith(".") or rel in ("BOARD.md", "board.json", "DASHBOARD.html")


def put(rel, text, record=None):
    """The one way to write a file of the state folder whole: the old text or the new one is there, never a part of one."""
    path, data = ROOT / rel, text.encode("utf-8", "surrogateescape")
    try:
        path.parent.mkdir(exist_ok=True)
        if not private(rel):
            UNDO.keep(str(path), mark_of(data))
        replace(str(path), data)
    except OSError as why:
        raise no_write(rel, why)
    READ.pop(str(path), None)
    KEPT.forget(str(path))
    ANSWERED.clear()
    wrote(rel, record)


def dump(rel, record):
    put(rel, json.dumps(record, indent=2, ensure_ascii=False) + "\n", record)
    KEPT.after_dump(rel, load, Refused)


def append(rel, record):
    path = ROOT / rel
    try:
        path.parent.mkdir(exist_ok=True)
        text = json.dumps(record, ensure_ascii=False) + "\n"
        UNDO.line(str(path), text)
        add(str(path), text.encode("utf-8", "surrogateescape"))
    except OSError as why:
        raise no_write(rel, why)
    wrote(rel, record)


READ = {}   # the lines of a journal or list file, kept while its time and size are the same


def records(kind):
    """Yield every record of one kind: status, card, acceptance, message, ack, reflection, journal, lesson, decision."""
    folders = {"status": "status", "card": "tasks", "message": "messages", "ack": "acks",
               "reflection": "reflections", "acceptance": "acceptance", "doc": "docs", "note": "notes"}
    if kind in folders:
        folder = f"{ROOT}/{folders[kind]}"
        once = kind in ("message", "ack")   # written once and never changed: each file is read once for a command
        for name in KEPT.names(folders[kind]):   # names, not paths: a large project has thousands
            path = f"{folder}/{name}"
            if once and path not in READ:
                READ[path] = load(path)
            yield dict(READ[path]) if once else load(path)
        return
    lines = {"journal": "journal/*.jsonl", "lesson": "lessons.jsonl", "decision": "decisions.jsonl",
             "requirement": "requirements.jsonl"}
    for path in sorted(ROOT.glob(lines[kind])):
        for record in (rules_of(lines_of(path)) if kind == "lesson" else lines_of(path)):
            yield dict(record)


def rules_of(lines):
    """The rules of the lessons file, each with its retirement. The file only grows: a rule is retired by a later line
    that names it by its time and text, so a retire in one copy and a new rule in another both survive a merge."""
    gone = {l["retires"]: l for l in lines if l.get("retires")}
    key = lambda l: f"{l.get('time', '')}|{l.get('text', '')}"
    return [dict(l, retired=gone[key(l)]["time"], retired_reason=gone[key(l)].get("reason", "")) if key(l) in gone else l
            for l in lines if not l.get("retires")]


def lines_of(path):
    """The lines of one journal or list file. Read once for each command; a line added since is read again."""
    path = os.fspath(path)
    if not os.path.exists(path):
        return []
    seen = os.stat(path)
    kept = READ.get(path)
    if not kept or kept[0] != (seen.st_mtime_ns, seen.st_size):
        found = []
        for line in Path(path).read_text().splitlines():
            if line.strip():
                try:
                    found.append(json.loads(line))
                except json.JSONDecodeError:
                    raise Refused(f"{os.path.relpath(path, str(ROOT))} has a line that cannot be read: it was changed by hand, or a failed merge left marks in it. {repair()}")
        kept = READ[path] = ((seen.st_mtime_ns, seen.st_size), found)
    return kept[1]


def replied(messages):
    """The ids of the messages that have their answer: a reply names them, or the coordinator settled them (team_earlier)."""
    return {m["reply_to"] for m in messages if m.get("reply_to")} | {i for e in lines_of(ROOT / f"journal/{HUB}.jsonl") if e.get("event") == "settled" for i in e["messages"]}


second = lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
_parse_time = functools.lru_cache(maxsize=2048)(datetime.strptime)

def read_time(text):
    """A recorded time as a time, or None when the text is not one. The one place that reads a time: a caller shows
    None as "not recorded" and never takes it for now."""
    try:
        return _parse_time(str(text).replace(" UTC", "").strip()[:16], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def journal(role, event, **data):
    who = next(iter(emit("origin", role, data["owner_said"])), None) if data.get("owner_said") else None   # who wrote the owner's words down, and whether they were typed (team_author)
    append(f"journal/{role}.jsonl", {"time": now(), "at": second(), "role": role, "event": event, **data, **({"origin": who} if who else {})})


def send_fault(sender, to, kind, fields=None, direct=False):
    """Why a message of this type may not go from this sender to this receiver, or an empty text. `fields`: the fields the
    message carries, when the command asks; `direct`: the tool wrote it for the role that acts, and it cites its cause."""
    if kind not in PROTOCOL:
        return f"{kind} is not a type of message. The types: {', '.join(PROTOCOL)}"
    if sender != HUB and to != HUB and not direct:
        return "Send to the coordinator. Agents do not message each other; the tool routes a verdict and a fix, the coordinator the rest"
    if PROTOCOL[kind][0] == "coordinator" and sender != HUB and not direct:
        return (f"Only the coordinator sends a message of type {kind}. Tell the coordinator what you need with a question, a blocker or an info"
                if kind != "assign" else "Only the coordinator assigns work. Tell the coordinator what you need with a question, a blocker or an info")
    lacking = [f for f in PROTOCOL[kind][1] if fields is not None and not fields.get(f)]
    if lacking:
        return {"need": f"A {kind} says what you need: add --need \"<the answer or action you need>\" (and --tried \"<what you tried>\" for a blocker or escalation)",
                "reply_to": f"An {kind} replies to a message: add --reply-to <id of the message it answers> (team.py inbox prints the ids)",
                "task": f"A {kind} names its task: add --task <id>"}[lacking[0]]
    return ""


def is_verdict(message, reviewer):
    """A verdict is a hand-over of the card's reviewer with PASS or NOT PASS. A message of another type or of another role is none, whatever result it names."""
    return message.get("type") == "handover" and message.get("result") in ("PASS", "NOT PASS") and message.get("from") == reviewer


SAME = 60   # seconds in which the same record again is taken for a slip


def twice(kind, record):
    """The name of the record that says the very same and was written a moment ago, or an empty text. A command asks it before it writes anything."""
    if kind == "decision":
        lines = list(records("decision"))
        found = [f"D{n}" for n, d in enumerate(lines, 1) if all(d.get(k) == record.get(k) for k in ("task", "question", "decision", "decided_by", "effect")) and young(d.get("at"))
                 and not any(later.get("task") == d.get("task") for later in lines[n:])]   # said again after another word on the task it is a new decision
    else:
        keys = ("from", "to", "type", "task", "subject", "body", "refs", "result", "reply_to")
        found = [m["id"] for m in records("message") if not m.get("counts_as") and all((m.get(k) or "") == (record.get(k) or "") for k in keys) and young(m["id"][:16])]
        moves = [e for e in records("journal") if e["event"] == "card" and e.get("task") == record.get("task") and e.get("role") != record["from"]] if found and record["type"] == "handover" else []
        if any(re.sub(r"\D", "", e.get("at", ""))[:14] >= re.sub(r"\D", "", found[-1][:16]) for e in moves):   # another role gave the card back since: the same words are a new hand-over
            return ""
    return found[-1] if found else ""


def young(text):
    """True when this time (of an id or of a line, to the second) is less than a minute ago."""
    digits = re.sub(r"\D", "", str(text or ""))[:14]
    return len(digits) == 14 and 0 <= (datetime.now(timezone.utc) - datetime.strptime(digits, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)).total_seconds() < SAME


def post(sender, to, kind, task, subject, refs=None, **more):
    """Write one message record. Every record of a task carries its place in the order of that task (seq)."""
    seq = 1 + max((m.get("seq", 0) for m in messages_of(task)), default=0) if task != "none" else 0
    record = {"id": new_id(sender), "time": now(), "from": sender, "to": to, "type": kind, "task": task, "step": "", "result": "",
              "subject": subject, "body": "", "refs": refs or {}, "reply_to": "", "need": "", "tried": "",
              "needs_reply": PROTOCOL[kind][2], "seq": seq, **more}
    dump(f"messages/{record['id']}.json", record)
    journal(sender, "sent", id=record["id"], to=to, type=kind, task=task, subject=subject)
    return record


def card_of(task):
    path = ROOT / f"tasks/{task}.json"
    if not path.exists():
        raise Refused(f"There is no card for task {task}. Only the coordinator creates one")
    return load(path)


def is_copy(m):
    """A hand-over the tool went on with by itself: the role that acts has its own assign, and this record is only to read."""
    return bool(m.get("routed_to")) and m["routed_to"] != m["to"]


ANSWERED = []   # the acknowledgements as answered() read them, with the time of their folder; a write of this run empties it


def open_messages(role):
    return open_by_role().get(role, [])


def open_by_role(messages=None):
    """Open messages of every role, reading the messages and acknowledgements once."""
    done, messages = answered(), list(records("message")) if messages is None else messages
    found, ended = {}, {m["refs"].get("cites") for m in messages if (m.get("refs") or {}).get("for") in ("withdrawn", "evened")}   # an assign that a later one takes back is closed by it
    for m in messages:
        if (m["id"], m["to"]) not in done and m["id"] not in ended and not (m["type"] == "assign" and over_with(m["task"])):
            found.setdefault(m["to"], []).append(m)
    return found


def answered():
    """Each (message, role) that is acknowledged. Every view asks for it, so it is kept until an acknowledgement is added."""
    mark = (str(ROOT), os.stat(f"{ROOT}/acks").st_mtime_ns if there("acks") else 0)
    if not ANSWERED or ANSWERED[0] != mark:
        ANSWERED[:] = [mark, {(r["message"], r["role"]) for r in records("ack")}]
    return ANSWERED[1]


SORTED = []   # the messages of each task, with the time of their folder and the count of this run's writes


def messages_of(task):
    """The messages of one task, a new copy for each caller. A view asks for those of every card, so they are sorted by task once and kept until a message is added."""
    mark = (str(ROOT), os.stat(f"{ROOT}/messages").st_mtime_ns if there("messages") else 0, len(WROTE))
    if not SORTED or SORTED[0] != mark:
        by_task = {}
        for m in records("message"):
            by_task.setdefault(m["task"], []).append(m)
        SORTED[:] = [mark, by_task]
    return [dict(m) for m in SORTED[1].get(task, ())]


def over_with(task):
    """True when the card of this task is Done or Cancelled: what was assigned for it is not owed any more, and its command would be refused."""
    card = load(f"{ROOT}/tasks/{task}.json") if there(f"tasks/{task}.json") else {}
    return bool(card) and (finished(card) or cancelled(card))


HANDLERS = {}   # what a higher part does when a lower part has written a record: the lower part never imports the higher one


def on(event, fn):
    HANDLERS.setdefault(event, []).append(fn)


def emit(event, *args, **more):
    """Tell every part that registered for this event. Returns their answers; an empty list when nobody listens."""
    return [fn(*args, **more) for fn in HANDLERS.get(event, [])]
