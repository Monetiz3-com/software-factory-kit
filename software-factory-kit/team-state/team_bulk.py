#!/usr/bin/env python3
"""Many records in one command: `team.py cards <role> --from <file>` changes fields of many cards that exist, and
`team.py requirement <role> --from <file>` records many requirements. Every line of the file is checked before the
first record is written; one wrong line refuses the whole file and is named. One journal line is written for the file."""
import csv
import json
from pathlib import Path

from team_core import HUB, ROOT, Refused, append, emit, journal, load, now, records
from team_cards import write_card
from team_life import PLANNER_FIELDS
from team_links import kept

TEXT = ("title", "goal", "reviewer", "lane", "size", "person_step", "issue", "pr", "branch", "next", "blocked", "kind")
LISTS = ("needs", "holds", "adds", "requirements", "components", "provides", "uses", "after", "needs_interface")
GATED = ("status", "step", "held_by", "builder")
PLANNER = tuple(f for f in LISTS if f in PLANNER_FIELDS)   # what the product manager sets, on a card that is Created
ID_NAMES = ("task", "id")


def norm(name):
    return "_".join(str(name).strip().lower().replace("-", " ").replace("_", " ").split())


def rows_of(path):
    """The rows of a CSV file (first line: the column names) or a JSON file (a list of objects, or an object with
    "cards", "tasks" or "requirements"), each as (where it stands, {column: value})."""
    file = Path(path)
    if not file.is_file():
        raise Refused(f"There is no file {path}. Nothing was written")
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    if file.suffix.lower() == ".json":
        try:
            data = json.loads(text)
        except ValueError as why:
            raise Refused(f"{file.name} is not valid JSON ({why}). Nothing was written")
        if isinstance(data, dict):
            data = next((data[k] for k in ("cards", "tasks", "requirements") if isinstance(data.get(k), list)), None)
        if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
            raise Refused(f"{file.name} must hold a list of objects, or an object with a list named cards, tasks or requirements. Nothing was written")
        return [(f"entry {n}", {norm(k): v for k, v in row.items()}) for n, row in enumerate(data, 1)]
    reader = csv.reader(text.splitlines())
    try:
        header = [norm(c) for c in next(reader)]
    except StopIteration:
        raise Refused(f"{file.name} is empty. Nothing was written")
    out = []
    for cells in reader:
        if not any(c.strip() for c in cells):
            continue
        if len(cells) > len(header):
            raise Refused(f"{file.name} line {reader.line_num}: {len(cells)} cells and {len(header)} column names "
                          "(a value that holds a comma is put in double quotes). Nothing was written")
        out.append((f"line {reader.line_num}", dict(zip(header, cells))))
    return out


def as_list(value):
    parts = value if isinstance(value, list) else str(value).replace(";", ",").split(",")
    return [str(p).strip() for p in parts if str(p).strip() and str(p).strip().lower() != "none"]


def given(value):
    return value is not None and (isinstance(value, list) or str(value).strip() != "")


def cmd_cards(a):
    """Change fields of many cards that exist, from a CSV or JSON file: one checked command, one journal line."""
    from team_arch import components
    from team_project import SECRET_TEXT
    from team_check import in_circle
    if a.role not in (HUB, "product-manager"):
        raise Refused("Only the coordinator changes many cards at once; the product manager sets needs, uses and provides of cards that are Specified")
    name, rows = Path(a.source).name, rows_of(a.source)
    cards = {c["task"]: c for c in records("card")}
    known, comps = {r["id"] for r in records("requirement")}, components()
    if not rows:
        raise Refused(f"{name} holds no row. Nothing was written")
    columns = {k for _, row in rows for k in row}
    key = next((k for k in ID_NAMES if k in columns), None)

    def stop(where, why):
        raise Refused(f"{name} {where}: {why}. Nothing was written: correct the line and run the command again")
    if key is None:
        stop("line 1", "no column named task (or id) says which card each line changes")
    for column in sorted(columns - {key}):
        if column in GATED:
            stop("line 1", f"the column {column} cannot be set for many cards: status, step and holder change one card at a time, with every check (team.py card)")
        if column not in TEXT + LISTS:
            stop("line 1", f"the column {column} is not a field of a card. The fields are: {', '.join(TEXT + LISTS)}")
    new, seen, fields = {}, set(), set()
    for where, row in rows:
        task = str(row.get(key) or "").strip()
        if task not in cards:
            stop(where, f"there is no card for task '{task}' (this command changes cards that exist; import_plan.py creates cards)")
        if task in seen:
            stop(where, f"task {task} is in the file twice")
        seen.add(task)
        card, old = dict(cards[task]), cards[task]
        for column, value in row.items():
            if column == key or not given(value):
                continue
            if a.role != HUB and (column not in PLANNER or old["status"] != "Specified"):
                stop(where, f"the product manager sets needs, uses and provides of a card that is Specified; {column} of task {task} ({old['status']}) is for the coordinator")
            if column in LISTS:
                card[column] = as_list(value)
            else:
                card[column] = str(value).strip()
                if SECRET_TEXT.search(card[column]):
                    stop(where, f"{column} looks like it holds a key or password")
        missing = [r for r in card.get("requirements", []) if known and r not in known] if "requirements" in row and given(row["requirements"]) else []
        if missing:
            stop(where, f"task {task} names requirement {missing[0]}, which is not recorded (team.py requirement)")
        wrong = [c for c in card.get("components") or [] if comps and c not in comps] if given(row.get("components")) else []
        if wrong:
            stop(where, f"task {task} names component {wrong[0]}, which is not recorded (team.py component)")
        if given(row.get("needs")):
            bad = [n for n in card["needs"] if n not in cards or n == task]
            if bad:
                stop(where, f"task {task} needs task {bad[0]}, which " + ("is the task itself" if bad[0] == task else "has no card"))
            try:
                kept(old, card, a.replace_needs)
            except Refused as why:
                stop(where, str(why).split(". One need goes")[0] + ". To replace the lists on purpose: add --replace-needs")
        if card.get("kind") not in (None, "", "code", "documents"):
            stop(where, f"kind is code or documents, not '{card['kind']}'")
        if card.get("reviewer") and card["reviewer"] in (card.get("held_by"), card.get("builder")) and card["reviewer"] != HUB:
            stop(where, f"the reviewer of task {task} is never its builder ({card['reviewer']})")
        changed = sorted(k for k in card if card.get(k) != old.get(k))
        if changed:
            new[task] = (where, card)
            fields.update(changed)
    after = {**cards, **{t: c for t, (_, c) in new.items()}}
    circle = in_circle(list(after.values())) - in_circle(list(cards.values()))
    for task, (where, _) in new.items():
        if task in circle:
            stop(where, f"task {task} would be in a circle of needs")
    stamp = now()
    for task, (_, card) in new.items():
        write_card(a.role, cards.get(task), {**card, "updated": stamp}, line=False)   # one journal line for all of them, below
    if new:
        journal(a.role, "cards", file=name, cards=len(rows), changed=len(new), fields=sorted(fields))
    print(f"{len(rows)} cards read from {name}: {len(new)} changed" + (f" ({', '.join(sorted(fields))})" if new else "")
          + f", {len(rows) - len(new)} were already as the file says. " + ("One journal line was written." if new else "Nothing was written."))


def requirements_from(a):
    """Record many requirements from a CSV or JSON file with the columns id and text."""
    name, rows = Path(a.source).name, rows_of(a.source)
    known = {r["id"]: r["text"] for r in records("requirement")}
    new = {}
    for where, row in rows:
        rid, text = str(row.get("id") or "").strip(), str(row.get("text") or "").strip()
        why = "" if rid and text else "a requirement has an id and a text (columns id, text)"
        why = why or (f"requirement {rid} is in the file twice" if rid in new else "")
        why = why or (f"requirement {rid} is recorded with another text; a requirement is never reworded in bulk" if known.get(rid, text) != text else "")
        if why:
            raise Refused(f"{name} {where}: {why}. Nothing was written: correct the line and run the command again")
        if rid not in known:
            new[rid] = text
    if not rows:
        raise Refused(f"{name} holds no row. Nothing was written")
    for rid, text in new.items():
        append("requirements.jsonl", {"id": rid, "text": text, "time": now()})   # many at once: one journal line for all, below
    if new:
        journal(a.role, "requirements", file=name, count=len(new))
    print(f"{len(rows)} requirements read from {name}: {len(new)} recorded, {len(rows) - len(new)} were recorded before. "
          + ("One journal line was written." if new else "Nothing was written."))


def add_requirement(role, rid, text):
    """The one place that writes a requirement."""
    was = next((r["text"] for r in reversed(list(records("requirement"))) if r["id"] == rid), None)
    append("requirements.jsonl", {"id": rid, "text": text, "time": now()})
    journal(role, "requirement", id=rid)
    if was is not None and " ".join(was.split()) != " ".join(text.split()):
        emit("requirement-changed", role, rid, was, text)


def record_plan(paths, needs):
    """Remember the plan files the cards came from and the needs each row named: team.py plan compares the cards with them.
    A lane of the plan that no builder has is said here, once there are builders: none of its tasks would ever start."""
    from team_queue import lane_notes
    from team_roles import kind_of
    from team_settings import settings
    path = ROOT / "plan/imported.json"
    old = load(path) if path.exists() else {"files": [], "needs": {}}
    files = old["files"] + [p for p in dict.fromkeys(str(Path(p).resolve()) for p in paths) if p not in old["files"]]
    new = {"files": files, "needs": {**old["needs"], **needs}}
    if (new["files"], new["needs"]) != (old["files"], old["needs"]):
        from team_arch import save_plan
        save_plan("imported", {**new, "time": now()})
    if any(kind_of(r) == "builder" for r in settings().get("roles") or {}):
        print(*(f"WARNING {line}\n" for line in lane_notes(list(records("card")))), sep="", end="")


def cmd_requirement(a):
    """The product manager records one requirement of the PRD, so the board can show if a task covers it."""
    if a.role not in (HUB, "product-manager"):
        raise Refused("Only the product manager records requirements")
    if a.source:   # many at once: every line is checked first, and one journal line is written
        return requirements_from(a)
    if not a.id or not a.text:
        raise Refused("Give --id and --text for one requirement, or --from <a CSV or JSON file with the columns id and text> for many")
    add_requirement(a.role, a.id, a.text)
    print(f"Requirement {a.id} recorded.")
