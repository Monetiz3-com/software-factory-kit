"""The documents of a closed task as evidence: which are recorded, who checked them, and whether each commit of them is merged. Read here and never written
(team_docs writes docs/ and docchecks/). The order is: recorded, checked by a role that did not write them, merged."""
from team_core import KEPT, ROOT, load, records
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
    found = [mark.get("by")] if mark and mark.get("files", said_of(files)) == said_of(files) and not draft_old(task, mark) else []   # a document that was recorded again after the check was not checked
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
    merged = [load(f"{ROOT}/landed/{n}") for n in KEPT.of("landed", task)]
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
    return [name for name in config()["required_docs"] if name not in done or draft_old(task, done[name])]


def basis(task):
    """The commit that a text written during the review stands on: that of the PASS, or, before there is one, the reported one; with the commit that a joined PASS came from."""
    from team_evid import builder_of, reported, verdicts
    from team_core import card_of
    last = (verdicts(task) or [{}])[-1]
    if last.get("result") == "PASS":
        return [c for c in ((last.get("refs") or {}).get("commit"), (last.get("joined") or {}).get("reported")) if c]
    return [c for c in [reported(task, builder_of(card_of(task)))] if c]


def draft_old(task, entry):
    """DRAFT IS OLD, with what changed, for a record that was made during the review (`on`: the commit it was made from); "" when it still counts, and for every record made after the merge."""
    if not entry.get("on") or any(same(entry["on"], c) for c in basis(task)):
        return ""
    return f"DRAFT IS OLD: it was written from commit {entry['on'][:12]}, and the work stands on {(basis(task) or ['no commit'])[0][:12]} now"


def old_drafts(task):
    path = ROOT / f"docs/{task}.json"
    return [f"{name}: {draft_old(task, e)}" for name, e in (load(path)["files"] if path.exists() else {}).items() if draft_old(task, e)]
