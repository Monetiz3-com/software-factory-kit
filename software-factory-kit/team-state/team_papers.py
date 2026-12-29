"""The documents of a closed task as evidence: which are recorded, who checked them, and whether each commit of them is merged. Read here and never written
(team_docs writes docs/ and docchecks/). The order is: recorded, checked by a role that did not write them, merged."""
from team_core import ROOT, load, records
from team_depth import depth_of
from team_evid import same
from team_settings import config, landed_form

DOC_RULES = 2   # a documents record first written by this version: an updated document counts once its commit is merged


def said_of(files):
    """What a check of the documents looked at: each document with the commit it was recorded at."""
    return {name: e.get("commit") or e.get("state", "") for name, e in files.items()}


def docs_checked(card, given=None, messages=None):
    """A text when the documents of a closed task have no check by a role that did not write them."""
    task, reviewer = card["task"], card.get("reviewer")
    path = ROOT / f"docs/{task}.json"
    writers = {e.get("by") for e in (load(path).get("files", {}) if path.exists() else {}).values()}
    may = {reviewer} | ({"product-manager"} if depth_of(card) == "light" else set())
    seen = ROOT / f"docchecks/{task}.json"
    mark, files = load(seen) if seen.exists() else {}, load(path).get("files", {}) if path.exists() else {}
    found = [mark.get("by")] if mark and mark.get("files", said_of(files)) == said_of(files) else []   # a document that was recorded again after the check was not checked
    found += [m["from"] for m in list(records("message") if messages is None else messages) + ([given] if given and given.get("type") == "handover" else []) if m.get("task") == task and m["type"] == "handover" and m.get("result") == "done" and (m.get("refs") or {}).get("doc")]
    ok = [r for r in found if r in may and (r not in writers or r == "product-manager" and depth_of(card) == "light")]
    return "" if ok else (f"the documents of task {task} are not checked by a role that did not write them: team.py docs-check {reviewer or '<the reviewer>'} {task} "
                          "--evidence \"<every sentence that says something was run or works is backed by the verdict>\"")


def docs_unmerged(task):
    """Commits of documents recorded as updated that no merge record of the task shows: not the commit or the head of
    the code's merge (documents that went with the code), and not covered by a merge of the documents. Empty for a
    record of an earlier version."""
    path = ROOT / f"docs/{task}.json"
    record = load(path) if path.exists() else {}
    if record.get("rules", 0) < DOC_RULES:
        return []
    merged = [load(p) for p in sorted((ROOT / "landed").glob(f"{task}--*.json"))] if (ROOT / "landed").is_dir() else []
    have = [c for m in merged for c in [m.get("commit"), m.get("head"), *m.get("covers", [])] if c]
    return sorted({e["commit"] for e in record.get("files", {}).values() if e.get("state") == "updated" and e.get("commit") and not any(same(e["commit"], h) for h in have)})


def docs_merge_lack(task):
    """A text when a document of the task was updated at a commit that no merge record shows."""
    from team_roles import merge_role
    left = docs_unmerged(task)
    return "" if not left else (f"the documents of task {task} are not merged: commit {', '.join(left)} is in no merge record. The merge is recorded: "
                                + landed_form(merge_role(), task, documents=True))


def docs_missing(task):
    path = ROOT / f"docs/{task}.json"
    done = load(path)["files"] if path.exists() else {}
    return [name for name in config()["required_docs"] if name not in done]
