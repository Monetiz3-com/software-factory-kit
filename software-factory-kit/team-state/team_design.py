"""Ways to fail, written before the code and read by a second role (designs/, written by this module alone). A design is a table, one row for
each moment: `<moment> x <what goes away or happens twice there> -> <what then>`. A deep card is not reported without one whose reading passed.
And after so many verdicts NOT PASS (setting rethink_after) a card of any depth needs a new one that names the one rule all its open defects break.
A card that touches what the project calls a risk (setting risk) is deep, whatever was typed."""
import re
from pathlib import Path

from team_core import HUB, ROOT, Refused, card_of, dump, load, now, records
from team_depth import PROVEN, applies, risk_of
from team_evid import builder_of, verdicts
from team_inbox import assign
from team_project import SECRET_TEXT
from team_rest import resting
from team_roles import kind_of
from team_settings import setting
from team_short import shorten

FORM = "<moment> x <what goes away or happens twice there> -> <what then>"
ROWS, MOST = 3, 20000   # the least rows, and the most characters of the whole text


def designs(task):
    """The designs of a task, the newest last, each with its reading under `read` (None while nobody read it)."""
    found = [load(p) for p in (ROOT / "designs").glob(f"{task}--*.json")] if (ROOT / "designs").is_dir() else []
    read = {r["design"]: r for r in sorted((r for r in found if r["task"] == task and "design" in r), key=lambda r: r["time"])}
    return sorted(({**r, "read": read.get(r["id"])} for r in found if r["task"] == task and "design" not in r), key=lambda r: r["number"])


def not_passed(task):
    return sum(v["result"] == "NOT PASS" for v in verdicts(task))


def rethink(card):
    """How many verdicts NOT PASS ask for a new design now, or 0. A decision on the task that is newer than the last of them stands in its place."""
    last = [v for v in verdicts(card["task"]) if v["result"] == "NOT PASS"]
    if (card.get("rules") or 0) < PROVEN or card.get("kind") == "documents" or len(last) < setting("rethink_after"):
        return 0
    return 0 if any(d.get("task") == card["task"] and d["time"] >= last[-1]["time"] for d in records("decision")) else len(last)


def design_step(card):
    """(role, what it does) for the next step of the design of this card, or None when none is owed: its builder writes it, another role reads it."""
    fails = rethink(card)
    if not fails and ((card.get("rules") or 0) < PROVEN or card.get("kind") == "documents" or not applies(card, "design")):
        return None
    task, builder, last = card["task"], builder_of(card), (designs(card["task"]) or [None])[-1]
    write = f"one row for each moment, of the form {FORM.replace('<', '(').replace('>', ')')}. The command: team.py design {builder} {task} --file <file>"
    if fails and (not last or last["fails"] < fails):
        return builder, (f"task {task} did not pass {fails} times. Before it is reported again its design is written anew, with the one rule that all open defects break. If its code reads a language or a format, ask first: is there a reference, is the list of exceptions closed, is the comparison exact? "
                         f"{write} --cause \"<the one rule>\"")
    if not last:
        return builder, f"task {task} is deep{risk_text(card)}: before the code its ways to fail are written down, and another role reads them: {write}"
    if not last["read"]:
        reader = reader_now(card, last)
        return reader, f"read design {last['number']} of task {task}, which {builder} waits for: team.py design-read {reader} {task} --result pass|gaps --text \"<what you looked for, or what is missing>\""
    if last["read"]["result"] != "pass":
        return builder, f"design {last['number']} of task {task} has gaps ({last['read']['by']}: {shorten(last['read']['text'], 300)}). Write it anew: {write}" + (" --cause \"<the one rule>\"" if last["cause"] else "")
    return None


def risk_text(card):
    risk = risk_of(card)
    return f" (it touches {risk})" if risk else ""


def design_lack(card, move, given):
    """Why this report cannot stand before the design of its card is there and read; "" when nothing is owed."""
    step = design_step(card) if move == "report" else None
    return step[1] if step else ""


def reader_for(card):
    """Who reads the design: of the reviewers whose chat runs, the one with the least before it (cards it holds, and designs it has still to read), and of equals not the reviewer of the card, which reads the work itself.
    Never the builder."""
    cards = [c for c in records("card") if c["status"] in ("In progress", "In review")]
    load_of = {}
    for r in [c["held_by"] for c in cards] + [d["reader"] for c in cards for d in designs(c["task"])[-1:] if not d["read"] and c["task"] != card["task"]]:
        load_of[r] = load_of.get(r, 0) + 1
    roles = [r for r in sorted(p.stem for p in (ROOT / "status").glob("*.json")) if kind_of(r) == "reviewer" and r != builder_of(card) and r not in resting()]
    return min(roles, key=lambda r: (load_of.get(r, 0), r == card.get("reviewer"), r), default=card.get("reviewer") or HUB)


def reader_now(card, design):
    """The role that owes the reading now: the one that was named, or, when that one was put to rest since, the next one."""
    return reader_for(card) if design["reader"] in resting() else design["reader"]


def rows_of(text):
    """The rows of the table: (moment and what happens there, what then)."""
    found = [re.match(r"[\s|*\d.-]*(.+?\S\s+x\s+\S.+?)\s*(?:->|→)\s*(\S.*)", line) for line in text.splitlines()]
    return [(m[1], m[2]) for m in found if m and len(m[1].split()) >= 4 and len(m[2].strip(" |").split()) >= 2]


def cmd_design(a):
    """The builder writes down the ways its task can fail, before the code: one row for each moment. Another role reads it."""
    card = card_of(a.task)
    if a.role != builder_of(card):
        raise Refused(f"The design of task {a.task} is written by its builder ({builder_of(card) or 'none yet: the card is not started'})")
    if card["status"] not in ("In progress", "In review"):
        raise Refused(f"Task {a.task} is {card['status']}: a design belongs to a task in work")
    if not a.table or not Path(a.table).is_file() or Path(a.table).stat().st_size > 4 * MOST:
        raise Refused(f"Give the table as a file: team.py design {a.role} {a.task} --file <file>, with rows of the form \"{FORM}\"")
    text = Path(a.table).read_text(encoding="utf-8", errors="replace").strip()
    if len(text) > MOST or len(rows_of(text)) < ROWS:
        raise Refused(f"A design has {ROWS} rows or more of the form \"{FORM}\", one on each line, and at most {MOST} characters; this one has {len(rows_of(text))} rows and {len(text)} characters. "
                      "For example: the request is sent x the connection drops before the answer -> the next run asks for the state first and sends nothing twice")
    if SECRET_TEXT.search(text):
        raise Refused("The table looks like it holds a key or a password. Nothing was written")
    fails, cause, had = not_passed(a.task), " ".join((a.cause or "").split()), designs(a.task)
    if rethink(card) and len(cause.split()) < 4:
        raise Refused(f"Task {a.task} did not pass {fails} times: a new design names the one rule all open defects break: --cause \"<that rule, in four words or more>\"")
    if had and had[-1]["text"] == text:
        raise Refused(f"This is design {had[-1]['number']} word for word. A new design says what is different now")
    number, reader = len(had) + 1, reader_for(card)
    dump(f"designs/{a.task}--{number}.json", {"id": f"{a.task}--{number}", "task": a.task, "number": number, "by": a.role, "text": text, "cause": cause, "fails": fails, "reader": reader, "time": now()})
    assign(a.role, reader, a.task, f"Read design {number} of task {a.task}: which way to fail is missing?", {"for": "design"}, body=text + (f"\n\nCause of the {fails} verdicts NOT PASS: {cause}" if cause else ""))
    print(f"Design {number} of task {a.task} written, {len(rows_of(text))} rows. {reader} reads it: team.py design-read {reader} {a.task} --result pass|gaps --text \"...\"")


def cmd_design_read(a):
    """Another role than the builder reads the design of a task, before the code is built on it."""
    card, last = card_of(a.task), (designs(a.task) or [None])[-1]
    if not last:
        raise Refused(f"Task {a.task} has no design yet: its builder writes it (team.py design)")
    if a.role in (last["by"], builder_of(card)):
        raise Refused(f"A design is read by another role than the builder of the task: {last['reader']} reads this one")
    if last["read"]:
        raise Refused(f"Design {last['number']} of task {a.task} was read by {last['read']['by']} already: {last['read']['result']}. A new design is read anew")
    if a.result not in ("pass", "gaps") or len((a.text or "").split()) < 4:
        raise Refused(f"A reading says what was looked for or what is missing, in four words or more: team.py design-read {a.role} {a.task} --result pass|gaps --text \"<...>\"")
    dump(f"designs/{last['id']}--{a.role}.json", {"task": a.task, "design": last["id"], "by": a.role, "result": a.result, "text": " ".join(a.text.split()), "time": now()})
    assign(a.role, last["by"], a.task, f"Design {last['number']} of task {a.task}: " + ("read, go on with the task" if a.result == "pass" else "it has gaps, write it anew"), {"for": "design"}, body=a.text)
    print(f"Reading of design {last['number']} of task {a.task} recorded: {a.result}.")
