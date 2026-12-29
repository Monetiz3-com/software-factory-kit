#!/usr/bin/env python3
"""Rules of the team state: what may be saved by whom, and how the board is built."""
import json
import subprocess
from pathlib import Path

from team_core import CARD_KEYS, HUB, HUB_FILES, ROOT, STATUSES, STATUS_KEYS, STEPS, load, send_fault, there

from team_settings import config

def committed(paths, base="HEAD"):
    """The text of each file as last committed (None for a new file), read by one git process."""
    out = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, capture_output=True,
                         input="".join(f"{base}:{p}\n" for p in paths).encode()).stdout
    found, at = {}, 0
    for path in paths:
        end = out.index(b"\n", at)
        header, at = out[at:end].split(), end + 1
        if header[-1] == b"missing":
            found[path] = None
            continue
        size = int(header[-1])
        found[path], at = out[at:at + size].decode(), at + size + 1
    return found


def direct_duty(task, what):
    """An assign the tool writes for the role that acts: the documents of a task whose merge is recorded, and the
    check of the documents once every one of them is recorded."""
    from team_papers import docs_missing
    if what == "build":   # the start the scheduler made inside this role's command: the card it names has started
        card = ROOT / f"tasks/{task}.json"
        return card.exists() and load(card).get("status") != "Specified"
    if what == "design":   # the design of a task, or what its reader said of it
        return any(ROOT.glob(f"designs/{task}--*.json"))
    if what == "documents":
        return any(ROOT.glob(f"landed/{task}--*.json"))
    if what == "documents-merge":   # every document is recorded and one was updated at a commit no merge record holds
        from team_papers import docs_merge_lack
        return (ROOT / f"docs/{task}.json").exists() and not docs_missing(task) and bool(docs_merge_lack(task))
    return what == "documents-check" and (ROOT / f"docs/{task}.json").exists() and not docs_missing(task)


BASE = ["HEAD"]   # what the save is compared with: the commit it shares with the shared copy, or without a server the last commit the tool made


def saved_base(git):
    """Without a server: the last commit sync.sh made (it records the id), so a commit made by hand is still looked at."""
    mark = Path(git("rev-parse", "--git-path", "team-saved").strip() or "x")
    mark = mark if mark.is_absolute() else ROOT / mark
    kept = mark.read_text().strip() if mark.is_file() else ""
    return kept if kept and git("rev-parse", "--verify", "-q", kept + "^{commit}").strip() else "HEAD"


def check_one(path, role, before):
    """Return why this changed file may not be saved by this role, or None."""
    full = ROOT / path
    if path in ("BOARD.md", "board.json", "DASHBOARD.html"):
        return None
    if not full.exists():   # a tool file of an older version, taken away by an upgrade
        return None if role == HUB and "/" not in path and path.endswith((".py", ".sh")) else "records are never deleted"
    if path.startswith("archive/"):   # tool files the project had changed, kept by an upgrade
        return None if role == HUB else "only the coordinator saves the archive of an upgrade"
    if path.endswith(".jsonl"):
        if before and not full.read_text().startswith(before):
            return "old lines were changed; this file only grows"
        if path.startswith("journal/"):
            from team_proof import journal_lines
            try:
                fresh = [json.loads(x) for x in full.read_text()[len(before or ""):].splitlines() if x.strip()]
            except ValueError:
                return "a line is not valid JSON; write it with team.py, not by hand"
            card = lambda task: json.loads(committed([f"tasks/{task}.json"], BASE[0])[f"tasks/{task}.json"] or "null")
            wrong = journal_lines(path[8:-6], path, fresh, card)
            if wrong:
                return wrong
        mine = path == f"journal/{role}.jsonl" or (role == HUB and path in HUB_FILES) \
            or (path == "requirements.jsonl" and role in (HUB, "product-manager"))
        if mine and path in ("decisions.jsonl", "lessons.jsonl", "lessons-refused.jsonl"):   # each line names the role that wrote it; an old line names none and is the coordinator's
            try:
                new = [json.loads(x) for x in full.read_text()[len(before or ""):].splitlines() if x.strip()]
            except ValueError:
                return "a line is not valid JSON; write it with team.py, not by hand"
            if any(not isinstance(x, dict) or x.get("role", HUB) != role for x in new):
                return f"a new line names another role than {role} as its writer; a record names the role that writes it"
        return None if mine else f"{role} does not own this file"
    if role == HUB and path in HUB_FILES:
        return None
    if "/" not in path:
        return f"{role} does not own this file; only the coordinator changes the tool"
    try:
        record = load(full)
    except ValueError:
        return "not valid JSON; write it with team.py, not by hand"
    folder = path.split("/")[0]
    if folder == "status":
        missing = [k for k in STATUS_KEYS if k not in record]
        return f"missing {missing}" if missing else (None if record["role"] == role and path == f"status/{role}.json"
                                                     or role == HUB else f"{role} does not own this file")
    if folder in ("messages", "reflections", "acks", "notes"):
        if before is not None:
            return "a sent record is never changed; send a new one"
        owner = record.get("from") or record.get("role")
        if owner != role:
            return f"written as {owner}, saved as {role}"
        name = path.split("/", 1)[1][:-5]
        if folder == "acks" and name != f"{record.get('message')}--{role}" or folder in ("messages", "reflections") and (name != record.get("id") or f"-{role}-" not in name):
            return f"the name of the file and the record in it do not agree: a record is written by team.py, under the name of its author ({role})"
        refs = record.get("refs", {})
        direct = record.get("type") == "assign" and (there(f"messages/{refs.get('cites')}.json") or direct_duty(record.get("task"), refs.get("for")))
        if folder == "messages" and send_fault(role, record["to"], record["type"], direct=direct):
            return "wrong type, or sent past the coordinator"   # the table of types; only the tool's own assign, which cites a record, goes direct
        return None
    if folder == "approvals":
        card = load(ROOT / f"tasks/{record.get('task')}.json") if (ROOT / f"tasks/{record.get('task')}.json").exists() else {}
        return None if role in (HUB, "product-manager", card.get("reviewer")) and record.get("by") == role else "only the task's reviewer records an approval, with team.py approval"
    if folder == "models":   # the model a chat runs on, written by its own session-start hook
        return None if role == HUB or (record.get("role") == role and path == f"models/{role}.json") else f"{role} records only its own model"
    if folder == "ciruns":   # a run on the CI machine: written by the role that started it, and ended once
        was = json.loads(before) if before else {}
        return None if record.get("by") == role and path == f"ciruns/{record.get('run')}.json" and (not was or not was.get("result") and all(was[k] == record.get(k) for k in ("run", "commit", "branch", "by"))) else "a run on the CI machine is written by checks.sh for the role that started it, and its result is never changed"
    if folder in ("turns", "wakes"):   # whether the chat of a role is in a turn, and whom its saves woke: written by its own save
        return None if path == f"{folder}/{role}.json" else f"{role} records only its own turns and wakes"
    if folder == "connections":
        return None if role == HUB else "only the coordinator records a connection"
    if folder == "landed":
        if role not in ("merger", HUB):
            return "only the merger records a merge; without a merger, the coordinator"
        tail = {"documents": "--documents", "delivery": "--delivery"}.get(record.get("for"), "")   # the merge of the documents, and "not known", have records of their own
        return None if record.get("by") == role and path == f"landed/{record.get('task')}--{str(record.get('branch')).replace('/', '_')}{tail}.json" else \
            f"the merge record names {record.get('by')} as its author and is saved by {role}: a record names the role that writes it"
    if folder in ("docchecks", "checked", "listchecks"):
        mine = record.get("by") == role and (folder == "docchecks" and path == f"docchecks/{record.get('task')}.json" or folder != "docchecks" and f"--{role}--" in path)
        anew = before is not None and folder == "docchecks" and json.loads(before).get("files") != record.get("files")   # the documents were recorded again after it
        return None if mine and (before is None or anew or folder != "docchecks") else f"the record names {record.get('by')} as its author and is saved by {role}, or a check of documents was changed"
    if folder == "designs":
        name = f"{record.get('design')}--{role}" if "design" in record else f"{record.get('task')}--{record.get('number')}"
        return None if before is None and record.get("by") == role and path == f"designs/{name}.json" else "a design and its reading are written once, by team.py, for the role that names itself in them"
    if folder == "proofs":   # what a run said, written by the tool for the role that ran it
        from team_project import SECRET_TEXT
        if before is not None or record.get("role") != role or path != f"proofs/{record.get('id')}.json" or f"-{role}-" not in str(record.get("id")):
            return f"a proof is written by team.py prove for the role that ran it ({record.get('role')}), saved by that role and never changed"
        return "it looks like it holds a key or a password: every role gets this record. Take the file away and prove it again without the secret" if SECRET_TEXT.search(full.read_text()) else None
    if folder == "qa":
        return None if role == "qa" and before is None else "only the role qa records a test of the whole product, and a record is never changed"
    if folder == "owner":
        return None if role == HUB else "only the coordinator records questions for the owner and the owner's answers"
    if folder == "plan":
        return None if role in (HUB, "product-manager") else "the product manager records the vision and the components"
    if folder == "arch":
        card = load(ROOT / f"tasks/{record['task']}.json")
        return None if role in (HUB, card.get("reviewer")) else "only the task's reviewer records the architecture check"
    if folder == "docs":
        from team_docs import two_lines
        old = json.loads(before)["files"] if before else {}
        owners = config()["required_docs"]
        changed = [name for name, entry in record["files"].items() if old.get(name) != entry]
        wrong = [name for name in changed if role not in (HUB, owners.get(name))]
        if wrong:
            return f"{wrong} are recorded by their owner, not by {role}"
        other = [name for name in changed if record["files"][name].get("by") != role]
        return f"the record of {other} names another author than {role}: a record names the role that writes it" if other else next(filter(None, (two_lines(record["task"], n, record["files"][n]) for n in changed)), None)
    if folder == "acceptance":
        old = {c["id"]: c for c in json.loads(before)["criteria"]} if before else {}
        card = load(ROOT / f"tasks/{record['task']}.json") if (ROOT / f"tasks/{record['task']}.json").exists() else {}
        if before and any(json.loads(before).get(k) != record.get(k) for k in ("traits", "traits_none", "probes")) and role not in (HUB, "product-manager", card.get("reviewer")):
            return "only the product manager and the reviewer of the task name its traits"
        for point in record["criteria"]:
            was = old.get(point["id"], {"text": None, "passes": False})
            reworded = point["text"] != was["text"] and not point["passes"]   # a reworded point must be verified again
            if point["passes"] != was["passes"] and role != card.get("reviewer") and not reworded:
                return f"only the task's reviewer changes whether point {point['id']} passes"
            if point["passes"] and not was["passes"] and point.get("checked_by") != role:
                return f"the result of point {point['id']} names {point.get('checked_by')} and is saved by {role}: a record names the role that writes it"
            if point.get("moved") != was.get("moved"):
                from team_check import words
                from team_evid import list_of
                to = point.get("moved") or {}
                if role not in (HUB, "product-manager"):
                    return f"only the role that owns the acceptance list moves point {point['id']} to another task"
                if to and (point["passes"] or not any(p["id"] == to.get("id") and words(p["text"]) == words(point["text"]) for p in list_of(to.get("to"))["criteria"])):
                    return f"point {point['id']} says that it moved to task {to.get('to')}, and that list does not hold it: team.py criterion ... --moved-to writes both"
            if was["text"] is None and point.get("from_review") and card.get("status") == "Specified" and not point["passes"]:
                continue   # a finding of a review, put on a list that has not started (team_flow.on_card)
            if point["text"] != was["text"] and role not in (HUB, "product-manager"):
                return f"only the product manager changes the text of point {point['id']}"
        return None if set(old) <= {c["id"] for c in record["criteria"]} else "an acceptance point is never removed"
    if folder == "tasks":
        missing = [k for k in CARD_KEYS if k not in record]
        if missing or record["status"] not in STATUSES or record["step"] not in STEPS:
            return f"card is not valid (missing {missing}, or wrong status or step word)"
        from team_proof import save_card
        hub = f"journal/{HUB}.jsonl"
        shared = committed([hub], BASE[0])[hub] or ""
        text = (ROOT / hub).read_text() if (ROOT / hub).exists() else ""
        fresh = [json.loads(x) for x in text[len(shared):].splitlines() if x.strip()] if text.startswith(shared) else []
        return save_card(role, json.loads(before) if before is not None else None, record, fresh)
    if folder == "unblocked":   # written by the tool when a card becomes Done
        if before is not None and role != HUB:
            return "a record of what a done task unblocks is never changed"
        return None if record.get("by") in (None, role) else f"the record names {record.get('by')} as its author and is saved by {role}"
    return f"{role} does not own this file"


def git(*args):
    return subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=ROOT, capture_output=True, text=True).stdout


def fork_point():
    """(the commit this copy shares with the shared copy, the shared copy): what others shared since is no change of this copy, and a copy taken back by hand is still seen."""
    shared = git("rev-parse", "--verify", "-q", "origin/team-state").strip()
    return ((git("merge-base", "HEAD", shared).strip() or shared) if shared else saved_base(git)), shared


def shared_text(paths):
    """The text of these files as they were shared last; {} where there is no git at all."""
    base = fork_point()[0]
    return {p: t or "" for p, t in committed(paths, base).items()} if git("rev-parse", "--verify", "-q", base).strip() else {}


def check(role):
    base, shared = fork_point()
    BASE[0] = base
    changed = sorted({line[3:].strip().strip('"') for line in git("status", "--porcelain", "-uall").splitlines()}
                     | set(git("diff", "--name-only", "--no-renames", base).splitlines()))
    before = committed(changed, base)
    now_shared = committed(changed, shared) if shared and base != shared else {}   # a file with the text of the shared copy is no change either
    errors = [(p, why) for p in changed if not (now_shared.get(p) is not None and (ROOT / p).is_file() and (ROOT / p).read_text() == now_shared[p])
              and (why := check_one(p, role, before[p]))]
    for path, why in errors:
        print(f"REFUSED {path}: {why}")
    return 1 if errors else 0
