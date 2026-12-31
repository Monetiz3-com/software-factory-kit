"""The documents of a task: the record of each required document, the duties sent when a task closes, and the check of
the documents by a role that did not write them. This module alone writes docs/ and docchecks/."""
from team_core import KEPT, HUB, ROOT, Refused, dump, emit, journal, load, now, on, records, card_of, finished
from team_inbox import assign
from team_depth import depth_of
from team_settings import config, settings
from team_gate import doc_problem
from team_evid import same
from team_papers import docs_missing, docs_unmerged
from team_land import git, repository, stamp, tip_of, whole


def batches():
    """{document: [batch]}: every commit recorded for each document, in the order of the records. A batch is {commit, task, at, merged}:
    `merged` is the commit of its merge record, or "" while no merge record shows it."""
    lines = {}
    for path in sorted((ROOT / "docs").glob("*.json")) if (ROOT / "docs").is_dir() else []:
        files = {f: e for f, e in load(path)["files"].items() if e.get("commit") and e.get("state") == "updated"}
        left = docs_unmerged(path.stem) if files else ()
        for file, entry in files.items():
            merged = "" if entry["commit"] in left else merge_of(path.stem, entry["commit"])
            if merged or entry["commit"] in left:   # merged, and no record says where: an older version's, on which nothing stands
                lines.setdefault(file, []).append({"commit": entry["commit"], "task": path.stem, "at": (entry["time"], entry.get("at", "")), "merged": merged})
    return {file: sorted(line, key=lambda b: b["at"]) for file, line in lines.items()}


def merge_of(task, commit):
    """The commit of the merge record of this task that covers a commit of its documents, or ""."""
    found = [load(f"{ROOT}/landed/{n}") for n in KEPT.of("landed", task)]
    return next((m["commit"] for m in found if m.get("commit") and any(same(commit, c) for c in (m["commit"], m.get("head"), *m.get("covers", [])) if c)), "")


def newest(line, task, root):
    """The batches of other tasks that no other batch holds: what a commit for this document stands on. Read from git, by descent:
    the order of the records says nothing. A merged batch counts as its merge commit. Without a repository, or for commits it
    does not know, the open batch that was recorded last."""
    others = [b for b in line if b["task"] != task]
    known = dict(zip([b["merged"] or b["commit"] for b in others], others))
    held = git(root, "rev-list", "--no-walk", "--ignore-missing", *known) if root and known else None
    full = {c: next((b for name, b in known.items() if same(name, c)), None) for c in (held or "").split()}
    if not root or any(b not in full.values() for b in others if not b["merged"]):
        return [b for b in others if not b["merged"]][-1:]
    return [full[c] for c in (git(root, "merge-base", "--independent", *full) or "").split() if full.get(c)] if full else []


def held_by_dev(root, batch):
    """True when the development branch, as this repository knows it, holds the batch although no record says so."""
    dev = settings().get("merge", {}).get("dev") or ""
    return bool(root and dev) and any(git(root, "merge-base", "--is-ancestor", batch["commit"], b) is not None for b in (f"origin/{dev}", dev))


def based_on(lines, files, task):
    """What a branch for these documents is cut from, said to their owner before the work. `lines` is batches(), read once."""
    dev, root = settings().get("merge", {}).get("dev") or "<development branch>", repository(None)
    found = {f: next((b for b in newest(lines.get(f, []), task, root) if not b["merged"] and not held_by_dev(root, b)), None) for f in files}
    parts = [f"{f}: cut from {b['commit']} (batch of task {b['task']}, not merged yet)" for f, b in sorted(found.items()) if b]
    return "; ".join(parts) + ("; the others from " + dev if len(parts) < len(files) else "") if parts else f"cut from {dev}"


def base_of(a):
    """One line of descent for each document: a commit recorded for it holds the newest batch of the others, merged or not.
    Returns (what the record says about it, the open batches it holds); the second is None when it could not be checked."""
    dev = settings().get("merge", {}).get("dev") or "development branch"
    line = batches().get(a.file, [])
    if not [b for b in line if b["task"] != a.task]:
        return dev, []
    root = repository(a.root)
    opened = [b for b in line if b["task"] != a.task and not b["merged"]]
    there = lambda: root and all(git(root, "rev-parse", "--verify", "-q", c + "^{commit}") for c in (a.commit, *(b["commit"] for b in opened)))
    if root and not there():
        git(root, "fetch", "-q", "origin")   # another role may have pushed its batch a moment ago
    if not there():
        if opened:
            print(f"NOTE {a.file} has a batch that is not merged yet (task {opened[-1]['task']}, commit {opened[-1]['commit']}), and no repository at hand holds both commits: whether yours stands on it was not checked.")
        return "not checked", None
    holds = lambda c: git(root, "merge-base", "--is-ancestor", c, a.commit) is not None
    tips = newest(line, a.task, root)
    for b in tips:
        if holds(b["commit"]) or b["merged"] and holds(b["merged"]):
            continue
        if b["merged"] or held_by_dev(root, b):
            raise Refused(f"{a.file} was updated for task {b['task']} at {b['commit']}, which {dev} holds by now, and {a.commit} does not hold it. "
                          f"Bring your branch up to date with {dev} (git fetch, then git rebase or git merge), then record the new commit")
        raise Refused(f"{a.file} was updated for task {b['task']} at {b['commit']}, which is not merged yet, and {a.commit} does not hold {b['commit']}: two open lines of one document. "
                      f"Cut the branch from {b['commit']} (git rebase {b['commit']}, or git merge {b['commit']}), then record the new commit")
    base = next((b["commit"] for b in tips if not b["merged"] and not held_by_dev(root, b)), dev)
    return base, [b["commit"] for b in opened if holds(b["commit"])]


def two_lines(task, file, entry):
    """Asked by every save, on the joined records too: why this entry and an open one of another task are two open lines of the
    document, or "". Each entry names the open batches its commit holds; one that could not be checked names none and is left alone."""
    if entry.get("holds") is None or entry["commit"] not in docs_unmerged(task):
        return ""
    for b in batches().get(file, []):
        other = {} if b["task"] == task or b["merged"] or same(b["commit"], entry["commit"]) else load(ROOT / f"docs/{b['task']}.json")["files"][file]
        if other.get("holds") is not None and not any(same(b["commit"], c) for c in entry["holds"]) and not any(same(entry["commit"], c) for c in other["holds"]):
            return (f"{file} was recorded for task {b['task']} at {b['commit']} by {other['by']} at the same time, and neither commit holds the other: two open lines of one document. "
                    f"Cut the branch from {b['commit']}, then record the new commit")
    return ""


def absent(names, look=False):
    """Those of these documents that the development branch does not hold, read from git; none where git here cannot tell. `look`: ask
    the server first. The command that records "no change", doctor and the page all ask here."""
    dev = settings().get("merge", {}).get("dev") or "dev"
    if look:
        tip_of(dev)
    ref = next((r for r in (f"refs/remotes/origin/{dev}", f"refs/heads/{dev}") if git(str(ROOT), "rev-parse", "--verify", "-q", r + "^{commit}")), None)
    held = whole(str(ROOT), "ls-tree", "-r", "-z", "--name-only", ref, "--", *names) if ref and names else None
    return [] if held is None else [n for n in names if n not in held.split("\0")]


def cmd_doc(a):
    """Record that a document was updated for a task, or needs no change."""
    owner = config()["required_docs"].get(a.file)
    if owner is None:
        raise Refused(f"{a.file} is not in the list of required documents: {list(config()['required_docs'])}")
    if a.role not in (owner, HUB):
        raise Refused(f"{a.file} is recorded by {owner}")
    if a.state == "updated" and not a.commit or a.state == "no-change" and not a.reason:
        raise Refused("Give --commit for an updated document, or --reason when no change is needed")
    from team_life import CLOSE, REFRESH, SELECT, VERIFY, stage_of
    from team_papers import DOC_RULES, basis
    card, early = card_of(a.task), basis(a.task)
    early = early[0] if early and stage_of(card) in (VERIFY, CLOSE) else ""   # written from the report while the card is reviewed: it counts after the merge, when the commit is still that one
    if not early and stage_of(card) not in (REFRESH, SELECT):
        raise Refused(f"Task {a.task} is at '{stage_of(card)}'. Its documents are written from its report while it is reviewed, or after it is Closed, and it has no report yet")
    if a.state == "updated" and doc_problem(config(), a.file, a.root):
        raise Refused(doc_problem(config(), a.file, a.root))
    if a.state == "no-change" and not batches().get(a.file) and absent([a.file], look=True):
        raise Refused(f"{a.file} does not exist on the development branch, so it cannot need no change. Write it and record it (--state updated --commit <sha>); a document this project "
                      f"does not want is taken off the list by the coordinator: team.py setting {HUB} --key required_docs.{a.file} --value none")
    path = ROOT / f"docs/{a.task}.json"
    record = load(path) if path.exists() else {"task": a.task, "files": {}, "rules": DOC_RULES}
    entry = {"state": a.state, "by": a.role, "commit": a.commit or "", "reason": a.reason or "", "time": now(), "at": stamp(), **({"on": early} if early else {})}
    if a.state == "updated":
        entry["base"], holds = base_of(a)
        if holds is not None:
            entry["holds"] = holds
    record["files"][a.file] = entry
    dump(f"docs/{a.task}.json", record)
    journal(a.role, "doc", task=a.task, file=a.file, state=a.state)
    print(f"{a.file} recorded as {a.state} for task {a.task}. Still open: {docs_missing(a.task) or 'none'}")
    emit("docs-recorded", a.role, a.task)   # the scheduler gives the check to the card's reviewer


def cmd_docs_check(a):
    """A role that did not write the documents of a closed task records that it checked them."""
    path = ROOT / f"tasks/{a.task}.json"
    if not path.exists():
        raise Refused(f"There is no card of task {a.task}")
    card = load(path)
    from team_life import CLOSE, REFRESH, VERIFY, stage_of
    from team_papers import basis, docs_missing, old_drafts, said_of
    early = (basis(a.task) or [""])[0] if stage_of(card) in (VERIFY, CLOSE) else ""   # read in the visit of the review; it counts after the merge when text, commit and verdict are unchanged
    if not early and stage_of(card) != REFRESH:
        raise Refused(f"Task {a.task} is at '{stage_of(card)}'. The documents are checked with the review, or when the card is Closed, at '{REFRESH}'")
    if docs_missing(a.task):
        raise Refused(f"The documents of task {a.task} are not all recorded yet: {docs_missing(a.task)}" + "".join(f". {text}" for text in old_drafts(a.task)))
    docs = load(ROOT / f"docs/{a.task}.json").get("files", {}) if (ROOT / f"docs/{a.task}.json").exists() else {}
    light = depth_of(card) == "light"
    if a.role != card.get("reviewer") and not (light and a.role == "product-manager"):
        raise Refused(f"The documents of task {a.task} are checked by its reviewer, {card.get('reviewer')}" + (" or by the product manager (depth light)" if light else ""))
    if a.role in {e.get("by") for e in docs.values()} and not (light and a.role == "product-manager"):
        raise Refused(f"{a.role} recorded a document of task {a.task}: a role that did not write the documents checks them")
    if len((a.evidence or "").split()) < 3:
        raise Refused("Say what you checked: --evidence \"<every sentence that says something was run or works is backed by the verdict>\"")
    from team_core import dump, journal, now
    dump(f"docchecks/{a.task}.json", {"task": a.task, "by": a.role, "evidence": a.evidence, "time": now(), "files": said_of(docs), **({"on": early} if early else {})})
    journal(a.role, "docs-check", task=a.task)
    print(f"The documents of task {a.task} are recorded as checked by {a.role}.")
    emit("docs-checked", a.role, a.task)   # with the scheduler on, the card is Done by this record


def close_documents(role, task):
    """A task that closes sends every document owner its assign."""
    from team_checks import checks_of
    from team_effect import merged_as
    from team_evid import verdicts
    from team_papers import docs_missing
    from team_settings import config
    record, passed = merged_as(task) or {}, next((m for m in reversed(verdicts(task)) if m.get("result") == "PASS"), {})
    runs = [f"{r.get('command') or 'check'} {r['result']} on {r['commit'][:12]} by {r['by']}" for r in checks_of(task) if r["result"] != "void"][-4:]
    body = (f"What is true of task {task}, so that no sentence is a guess. Merged as: {record.get('commit') or 'no merge record'}{' into ' + record['branch'] if record.get('branch') else ''}. "
            f"Check runs: {'; '.join(runs) or 'none recorded'}. Verdict: {'PASS by ' + passed['from'] + ' on ' + str(passed.get('refs', {}).get('commit', ''))[:12] + ', ' + passed['id'] if passed else 'none'}. "
            f"All of it: team.py history {task}")
    owners = {}
    for name in docs_missing(task):
        owners.setdefault(config()["required_docs"][name], []).append(name)
    for owner, names in sorted(owners.items()):
        if owner != role:
            assign(role, owner, task, f"Documents for task {task}: record {names} with team.py doc", {"for": "documents"}, body=body)
    if owners:
        print(f"Documents assign written for {sorted(o for o in owners if o != role)}.")


def docs_setting(role, parts):
    """A document required from now on is not owed for a task that was done before."""
    if parts[0] != "required_docs" or len(parts) < 2 or parts[-1] not in config()["required_docs"]:
        return
    for card in records("card"):
        path = ROOT / f"docs/{card['task']}.json"
        record = load(path) if path.exists() else {"task": card["task"], "files": {}}
        if finished(card) and parts[-1] not in record["files"]:
            record["files"][parts[-1]] = {"state": "no-change", "by": HUB, "commit": "", "time": now(), "reason": "not a required document when this task was done"}
            dump(f"docs/{card['task']}.json", record)


on("closed", close_documents)
on("setting", docs_setting)
