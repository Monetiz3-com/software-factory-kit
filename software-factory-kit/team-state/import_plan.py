#!/usr/bin/env python3
"""Turn a plan as the project keeps it into task cards, acceptance points and requirements.

Usage: python3 import_plan.py <role> <file or folder> [--dry-run]
A file: CSV, a markdown table, JSON, YAML, or markdown with a "# ID - title" heading for each task. A folder: one file
for each task. Field names are mapped by the table FIELDS; the setting import_fields adds the project's own names
(team.py setting coordinator --key import_fields.goal --value "purpose|why"). A field it does not know is kept on the
card under "extra". It never overwrites a card. Exit 0: all read. Exit 3: see the NOT MAPPED lines. Refused, exit 1, only when the plan cannot be read at all or holds no task id.
"""
import argparse
import csv
import glob
import json
import os
import re
import sys
sys.dont_write_bytecode = True   # a dry run writes nothing at all
from import_read import read_plan  # noqa: E402
from team_core import HUB, ROOT, STEPS, journal, load, records  # noqa: E402
from team_bulk import add_requirement, record_plan  # noqa: E402
from team_local import begin, keep_command  # noqa: E402
from team_cards import save_list, write_card  # noqa: E402
from team_check import PART, share_out  # noqa: E402
from team_settings import settings  # noqa: E402

FIELDS = {"task": "task|id|task id|ticket|key|number|#", "title": "title|name|summary", "goal": "goal|objective|outcome",
          "needs": "needs|depends|depends on|dependencies|blocked by", "holds": "holds|files|paths", "adds": "adds|adds to|only adds to", "lane": "lane|track",
          "requirements": "requirements|covers|requirement|reqs", "components": "components|component",
          "reviewer": "reviewer|reviewed by", "acceptance": "acceptance|acceptance criteria|acceptance points|criteria",
          "provides": "provides|gives", "uses": "uses|consumes", "after": "after|comes after|order after", "person_step": "person step|manual step|human step", "size": "size|estimate", "part_of": PART, "owes": "owes|owes points|points owed"}
NAMES = {name: field for field, names in FIELDS.items() for name in names.split("|")}
ID = re.compile(r"[^\W_](?:[^\W_]|[.-]){0,31}\Z")   # the one pattern of a task id: letters, digits, dot and dash, at most 32 characters
missed, count, UPDATE, PLAN_NEEDS = [], {"mapped": 0, "extra": 0}, False, {}
MOST = 10 ** 9 if "--all" in sys.argv else 40   # lines of one kind that are printed; the last line always gives the full counts

def miss(row, reason):
    missed.append(f"NOT MAPPED {row}: {reason}")

def norm(name):
    return " ".join(str(name).lower().replace("_", " ").replace("-", " ").split())

def show(value):
    return json.dumps(value, ensure_ascii=False)[:160]
def map_fields(label, pairs):
    """The known fields of one row, and under "extra" every field the table of names does not know: kept, never dropped."""
    row, extra = {}, {}
    for column, value in pairs:
        field = NAMES.get(norm(column))
        if value is None or value == [] or (isinstance(value, str) and not value.strip()):
            continue
        if field is None or field in row:
            extra[str(column)] = value
        else:
            row[field] = value
    count["mapped"] += len(row)
    count["extra"] += len(extra)
    return {**row, **({"extra": extra} if extra else {})}

def scalar(label, field, value):
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return str(value).strip()
    if value is not None:
        miss(label, f"{field} must be text, got {show(value)}")
    return ""

def items(label, field, value, split):
    """A list value, or text cut at the split pattern. Returns (id, text); objects may give the id."""
    if value is None:
        return []
    out = []
    for part in value if isinstance(value, list) else [value]:
        if isinstance(part, dict) and set(part) <= {"id", "text"} and part.get("text"):
            out.append((str(part.get("id", "")).strip(), str(part["text"]).strip()))
            continue
        text = scalar(label, field, part)
        for piece in [text] if isinstance(value, list) else re.split(split, text):
            piece = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", piece).strip()
            if piece:
                out.append(("", piece))
    return out

def names(label, field, value, is_id=True):
    out = []
    for key, text in items(label, field, value, r"[,;\n]"):
        if key or (is_id and not ID.match(text)):
            miss(label, f"{field} entry '{key or text}' is not a valid {'id' if is_id else 'name'}")
        else:
            out.append(text)
    return list(dict.fromkeys(out))

def requirements(label, value):
    """Return [(id, text or None)]. 'R1: text' defines a requirement; 'R1, R2' only names them."""
    out = []
    for key, text in items(label, "requirements", value, r"[;\n]"):
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*:\s+(.+)\Z", text, re.S)
        pairs = [(key, text)] if key else [match.groups()] if match else \
            [(name.strip(), None) for name in text.split(",") if name.strip()]
        for name, body in pairs:
            if ID.match(name):
                out.append((name, body))
            else:
                miss(label, f"requirement entry '{name}' is not a valid id")
    return out

def points(label, value):
    found = []
    for key, text in items(label, "acceptance", value, r"[;\n]"):
        match = None if key else re.match(r"(A\d+)\s*:\s*(.+)\Z", text, re.S)
        found.append(match.groups() if match else (key, text))
    taken, out, n = {key for key, _ in found if key}, {}, 1
    for key, text in found:
        if not key:
            while f"A{n}" in taken:
                n += 1
            key = f"A{n}"
            taken.add(key)
        if key in out:
            miss(label, f"second acceptance point {key}: {text[:80]}")
        else:
            out[key] = {"id": key, "text": text, "passes": False, "evidence": "", "checked_by": "", "commit": ""}
    return sorted(out.values(), key=lambda c: c["id"])

def build(rows):
    cards = {c["task"]: c for c in records("card")}
    same = lambda goal: " ".join(goal.split()).casefold()
    goals = {same(c.get("goal", "")): c["task"] for c in cards.values() if c.get("goal")}
    known = {r["id"]: r["text"] for r in records("requirement")}
    new_reqs, named, plan, notes, seen = {}, [], [], [], set()
    for label, pairs in rows:
        row = map_fields(label, pairs)
        reqs = requirements(label, row.get("requirements"))
        for name, text in reqs:   # requirements are records of their own, so a skipped card does not lose them
            if text is None:
                named.append((label, name, scalar(label, "title", row.get("title"))))
            elif known.get(name, new_reqs.get(name, text)) != text:
                miss(label, f"requirement {name} already has another text; not recorded: {text[:80]}")
            elif name not in known:
                new_reqs[name] = text
        task = scalar(label, "task", row.get("task"))
        if not ID.match(task) or task in seen:
            miss(label, (f"task {task} is in the file twice" if task in seen else f"no valid task id ('{task}')") + f"; no card from this row: {show(dict(pairs))}")
            continue
        seen.add(task)
        need = row.get("needs")   # as the plan says it, also for a card that is skipped
        PLAN_NEEDS[task] = [n for n in re.split(r"[,;\s]+", " ".join(map(str, need)) if isinstance(need, list) else str(need or "")) if ID.match(n)]
        if (ROOT / f"tasks/{task}.json").exists() and not UPDATE:
            notes.append(f"SKIPPED task {task} ({label}): its card exists; card and acceptance list left as they are (--update changes the fields the file names)")
            continue
        card = {"task": task, "title": scalar(label, "title", row.get("title")), "status": "Specified",
                "step": STEPS[0], "held_by": HUB, "next": "", "blocked": "none",
                "goal": scalar(label, "goal", row.get("goal")), "needs": names(label, "needs", row.get("needs")),
                "holds": names(label, "holds", row.get("holds"), is_id=False),
                "requirements": list(dict.fromkeys(name for name, _ in reqs)), "uses": None,
                **({"extra": row["extra"]} if "extra" in row else {})}
        card.update({key: [n for n in names(label, key, row[key], is_id=key in ("components", "after")) if (key, n) != ("uses", "none")] for key in ("adds", "components", "provides", "uses", "after", "owes") if key in row})
        card.update({key: scalar(label, key, row[key]) for key in ("lane", "reviewer", "person_step", "size", "part_of") if key in row})
        if task in cards and cards[task]["status"] != "Specified":   # a card that has left Created is never changed by an import
            notes.append(f"SKIPPED task {task} ({label}): its card has left Created ({cards[task]['status']}, {cards[task]['step']}); an import changes only cards that have not started")
            continue
        if task in cards:   # --update: only the fields this row names change; status, step and holder stay
            given = {key: value for key, value in card.items() if key in row or (key == "requirements" and reqs)}
            given.update({"extra": {**cards[task].get("extra", {}), **row["extra"]}} if "extra" in row else {})
            plan.append(({**cards[task], **given, "changed": sorted(given)}, []))
            continue
        accept = points(label, row.get("acceptance"))
        if accept and (ROOT / f"acceptance/{task}.json").exists():
            miss(label, f"task {task} already has an acceptance list without a card; its points were not imported")
            accept = []
        if card["goal"] and goals.setdefault(same(card["goal"]), task) != task:
            notes.append(f"DUPLICATE GOAL task {task}: same goal as task {goals[same(card['goal'])]}")
        plan.append((card, accept))
    plan = share_out(plan, miss)
    for label, name, title in named:   # a requirement a task names and nobody recorded: kept, with the task's title, for the product manager
        if name not in known and name not in new_reqs:
            new_reqs[name] = f"{title or name} (text taken from a task's title at the import; the product manager writes it)"
    notes += [f"ORDER ONLY {n} rows name the tasks they come after (field after): an order, not a need, and nothing waits for it. A real need has a column of its own (setting import_fields.needs)" for n in [sum(bool(c.get("after")) for c, _ in plan)] if n]
    notes += [f"WARNING task {card['task']} needs task {need}, which has no card and is not in the file"
              for card, _ in plan for need in card["needs"] if need not in cards and need not in seen]
    return new_reqs, plan, notes

def write(role, new_reqs, plan, notes, dry):
    verb = "WOULD CREATE" if dry else "CREATED"
    for name, text in new_reqs.items():
        dry or add_requirement(role, name, text)
        print(f"{verb} requirement {name}: {text}")
    for card, accept in plan:
        task, changed = card["task"], card.pop("changed", None)
        if changed is not None:
            notes.append(f"{'WOULD UPDATE' if dry else 'UPDATED'} card {task}: {', '.join(changed) or 'nothing named'} (status {card['status']} kept)")
        if not dry:
            old = ROOT / f"tasks/{task}.json"
            write_card(role, load(old) if old.exists() else None, dict(card))   # the journal line names the holder and the stage the card has
            if accept:
                save_list(task, accept)
                for point in accept:
                    journal(role, "criterion", task=task, id=point["id"])
    more = [f"... and {len(x) - MOST} more {what}; --all prints every line" for x, what in ((plan, "cards"), (notes, "notes")) if len(x) > MOST]
    made = [f"{verb} card {c['task']}: {c['title']} ({len(points)} acceptance points"
            + (f"; kept as extra: {', '.join(c['extra'])}" if c.get("extra") else "") + ")" for c, points in plan[:MOST] if "updated" not in c]
    print(*made, *notes[:MOST], *more, sep="\n", end="\n" if made or notes else "")
    if role != HUB and plan and not dry:
        print(f"NOTE sync.sh lets only the {HUB} save a new card; {role} cannot save these cards")
    print(f"{'Dry run, nothing written. ' if dry else ''}{len(plan)} cards, {len(new_reqs)} requirements, {len(missed)} not mapped.")

def field_names():
    """Add the project's own names for the known fields, from the setting import_fields."""
    more = settings().get("import_fields", {})
    for field, names_ in sorted(more.items(), key=lambda pair: pair[0] == "after") if isinstance(more, dict) else []:   # a column named for both a need and an order is an order
        for name in names_ if isinstance(names_, list) else str(names_).split("|"):
            if field in FIELDS and name.strip():
                NAMES[norm(name)] = field

def main():
    parser = argparse.ArgumentParser(description="Import an existing plan")
    parser.add_argument("role")
    parser.add_argument("file", nargs="+")
    for name in ("--dry-run", "--all", "--strict", "--update"):
        parser.add_argument(name, action="store_true")
    args = parser.parse_args()
    global UPDATE
    UPDATE = args.update
    if args.role not in (HUB, "product-manager"):
        sys.exit("REFUSED Only the coordinator or the product manager imports a plan")
    field_names()
    try:   # several files, folders or patterns with * are read one after the other
        paths = [p for given in args.file for p in ([given] if os.path.exists(given) else sorted(glob.glob(given, recursive=True)) or [given])]
        rows = [row for path in paths for row in read_plan(path, miss)]
    except (OSError, ValueError, csv.Error) as why:
        sys.exit(f"REFUSED cannot read the plan, nothing was written: {why}")
    ids = [str(v).strip() for _, pairs in rows for k, v in pairs if NAMES.get(norm(k)) == "task"]
    if not any(ID.match(i) for i in ids):
        print(*[" ".join(line.split()) for line in missed[:MOST]], sep="\n", end="\n" if missed else "")
        sys.exit(f"REFUSED no task id was found in {' '.join(args.file)}, nothing was written. A task is a row, an item or a file with "
                 "an id (a column or field named id or task, or a heading \"# ID - title\")")
    begin(args, sys.argv[1:], program="import_plan.py")   # all cards of the plan or none
    built = build(rows)
    if args.strict and count["extra"]:
        unknown = sorted({name for card, _ in built[1] for name in card.get("extra", {})})
        sys.exit(f"REFUSED --strict: {count['extra']} fields are not known and nothing was written: {', '.join(unknown)}. Name them in the setting import_fields, or import without --strict")
    write(args.role, *built, args.dry_run)
    if not args.dry_run:   # team.py plan compares each card's needs with its row of these files
        record_plan(paths, PLAN_NEEDS)
    keep_command(args, sys.argv[1:], program="import_plan.py")
    for line in missed[:MOST] + ([f"NOT MAPPED ... and {len(missed) - MOST} more; --all prints every line"] if len(missed) > MOST else []):
        print(" ".join(line.split()))
    print(f"{len(rows)} tasks read, {count['mapped']} fields mapped, {count['extra']} fields kept as extra, {len(missed)} lines not read.")
    return 3 if missed else 0
if __name__ == "__main__":
    sys.exit(main())
