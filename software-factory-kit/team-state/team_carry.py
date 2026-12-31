"""Does a joined commit hold the reported work of a task unchanged? Finished tasks are often joined on one commit before they are verified or merged.
Nobody has to confirm that a second time where git can show it: the commit descends from the reported one, everything else in it is
the reported work of other tasks, and every join is the one git makes by itself. A line that a hand added on the way, or a commit
that no report names, ends that: then the builder names the new commit, as before. The one answer, for the verdict and for the merge record.
Also here: what a task brings along that no reviewer accepted. A task may start on the reported code of another one, so its own PASS can stand on work that was sent back."""
import os

from team_content import at_hand
from team_core import KEPT, ROOT, cancelled, finished, load, on, over, records
from team_depth import ends_after
from team_evid import builder_of, reported, returned, same, stale_pass, thread, verdicts, verified
from team_inbox import assign
from team_joined import branch_tip, branch_names
from team_land import git, repository, tree_on
from team_life import CLOSE, PICKUP, REPORT, SETTLE, VERIFY, stage_of


def full(root, name):
    return root and name and git(root, "rev-parse", "--verify", "-q", name + "^{commit}")


def inside(root, one, two):
    """Is the commit `one` part of `two`?"""
    return git(root, "merge-base", "--is-ancestor", one, two) is not None


def known(root, but):
    """{the commit a builder reported last: its task} of every other task that is wanted and that git here has."""
    said = {c["task"]: reported(c["task"], builder_of(c)) for c in records("card") if c["task"] != but and not cancelled(c)}
    have = at_hand(root, sorted({x for x in said.values() if x}))
    return {have[x]: t for t, x in said.items() if x in have}


def start_of(root, made, work):
    """The commit that a merged commit was put on: its first parent, and further down as long as each step joined the reported work of one task (a joined branch that the development branch moved forward to)."""
    at = git(root, "rev-parse", "--verify", "-q", made + "^1")
    while at:
        own = (git(root, "rev-list", "--parents", "-n", "1", at) or "").split()[1:]
        if len(own) != 2 or own[1] not in work:
            break
        at = own[0]
    return at


def carried(task, was, now, root, merged=False):
    """({"reported": the commit of the report, "with": {task: its commit}}, "") when `now` holds the reported work `was` of this task unchanged, else (None, why not).
    `merged`: `now` is on the development branch already, so what it was put on is read from its parents."""
    one, two = full(root, was), full(root, now)
    if not one or not two or not inside(root, one, two):
        return None, f"{now[:12]} does not descend from {was[:12]}"
    work = known(root, task)
    base = start_of(root, two, work) if merged else full(root, branch_tip(root))
    if not base or inside(root, one, base):
        return None, f"nobody can tell what {now[:12]} was put on"
    listed = git(root, "rev-list", "--parents", two, f"^{one}", f"^{base}")
    along = {c: t for c, t in work.items() if inside(root, c, two) and not inside(root, c, one) and not inside(root, c, base)}
    theirs = set((git(root, "rev-list", *along, f"^{base}") or "").split()) if along else set()
    if listed is None:
        return None, "git here cannot list what came with it"
    for commit, *parents in map(str.split, listed.splitlines()):
        if commit in theirs:
            continue
        if len(parents) != 2:
            return None, f"commit {commit[:12]} came with it, and no report names it"
        if tree_on(root, *parents) != git(root, "rev-parse", commit + "^{tree}"):
            return None, f"the join {commit[:12]} is not the one git makes by itself, so lines were written there that no report names"
    return {"reported": one, "with": {t: c for c, t in sorted(along.items(), key=lambda e: e[1])}}, ""


def alone(task, joined, root=None):
    """Why work that was judged on a joined commit cannot be merged yet: the commit brings the work of other tasks along, and each of them needs its own PASS. "" when they have it."""
    root = root or repository(None)
    for other, commit in (joined.get("with") or {}).items():
        path, seen = ROOT / f"tasks/{other}.json", verdicts(other)
        if KEPT.of("landed", other):
            continue
        on = verified(other) if path.exists() and stage_of(load(path)) == CLOSE and seen and seen[-1]["result"] == "PASS" else None
        if not on or not (same(on, commit) or same((seen[-1].get("joined") or {}).get("reported"), commit) or full(root, on) and full(root, commit) and inside(root, commit, on)):
            return (f"it was joined with task {other} ({commit[:12]}), which has no PASS that covers this. They go to the development branch together: task {other} gets its verdict first. "
                    f"When task {other} is not to come along: team.py retract <reviewer> {task} --reason \"<why>\", then its points are verified on {joined['reported'][:12]} alone")
    return ""


FIRST, WAIT, BACK = "goes first", "waits", "goes back"   # what a task does whose commit brings the work of another one along


SAID = [None, {}]   # how many messages there were when it was made, and {the first seven signs of a commit: the tasks whose messages name it}


def who_names(commits):
    """The tasks of which some message names one of these commits: all records are read once, however many tasks wait."""
    many = sum(1 for _ in os.scandir(ROOT / "messages")) if (ROOT / "messages").is_dir() else 0
    if SAID[0] != many:
        SAID[:] = [many, {}]
        for m in records("message"):
            if (m.get("refs") or {}).get("commit"):
                SAID[1].setdefault(m["refs"]["commit"][:7].lower(), set()).add(m["task"])
    return {t for c in commits for t in SAID[1].get(c[:7], ())}


def named_in(card):
    """The commits on which this task was reported or judged. Of a merged task only those up to its PASS: what came later belongs to another request."""
    said, task = thread(card["task"]), card["task"]
    end = verdicts(task)[-1:] if KEPT.of("landed", task) else []
    judged = lambda m: m["type"] == "handover" and (m.get("result") in ("PASS", "NOT PASS") or m["from"] == builder_of(card))
    return {m["refs"]["commit"] for m in said if (m.get("refs") or {}).get("commit") and (judged(m) or m["refs"].get("replaces")) and (not end or m.get("seq", 0) <= end[0].get("seq", 0))}


def accepted_on(card):
    """The commits on which the work of this task was accepted: those of a PASS that still counts, or of its merge. Empty when no PASS counts."""
    task, seen = card["task"], verdicts(card["task"])
    merges = KEPT.of("landed", task)
    if not seen or seen[-1]["result"] != "PASS" or not merges and (stage_of(card) != CLOSE or returned(card) or stale_pass(task)):
        return set()
    return {x for x in (verified(task), seen[-1]["refs"].get("commit"), (seen[-1].get("joined") or {}).get("reported")) if x}


def early(card):
    """The needs that this task was built on before they were Done (work.needs_from = review)."""
    from team_settings import setting
    return [n for n in card.get("needs") or [] if n != "none"] if setting("work").get("needs_from") in ("review", "pass") else list(card.get("stands_on", {}))


def unjudged(card, root=None, head=None, base=None, merged=False):
    """(what this task does, why) when merging `head` into `base` would bring work of another task that no reviewer accepted; ("", "") when it brings none.
    FIRST: the other task passed and is merged before it. WAIT: the other task has no PASS that counts. BACK: the commit holds a version of the other
    task that is not part of what was accepted, and only its builder takes that out. `merged`: it is on the branch already, so a merged other task is enough."""
    cards = {c["task"]: c for c in records("card") if c["task"] != card["task"] and not cancelled(c)}
    for path, agreement in card.get("shared_files", {}).items():
        lower = agreement["after"]
        from team_gate import landed
        receipt = landed(lower, branch_names()[0])
        if not receipt:
            return WAIT, f"the shared file {path} is merged for task {lower} first"
        accepted = full(root or repository(None), head or verified(card["task"]))
        if not accepted or not inside(root or repository(None), receipt["commit"], accepted):
            return BACK, f"verify the shared file {path} on the merged work of task {lower}"
    for n in card.get("stands_on", {}):
        if n not in cards:
            return BACK, f"its pinned base task {n} was removed or cancelled. Reconcile the upper work before merging"
    for n in early(card):
        if n in cards and not finished(cards[n]) and not KEPT.of("landed", n) and not accepted_on(cards[n]):
            return WAIT, f"it was built on the reported code of task {n}, which has no PASS that counts. Task {n} gets its PASS first"
    root = root or repository(None)
    one, two = full(root, head or verified(card["task"])), full(root, base or (root and branch_tip(root)))
    if not one or not two:
        if card.get("stands_on") and root:
            return WAIT, "the pinned build base cannot be checked against the candidate and development heads"
        return "", ""
    brought = {c[:7]: c for c in (git(root, "rev-list", one, f"^{two}") or "").split()}
    along = set(brought.values())   # git answered for all of them in one call: only a commit outside of it is asked for by itself
    found, first = [], ("", "")
    for task in sorted(who_names(brought) & set(cards)):
        other = cards[task]
        ids = {brought[x[:7].lower()] for x in named_in(other) if x[:7].lower() in brought and same(x, brought[x[:7].lower()])}
        if ids and not (merged and KEPT.of("landed", task)):
            found.append((task, other, ids))
    for task, other, ids in found:
        good = [g for g in (x if x in along else full(root, x) for x in sorted(accepted_on(other))) if g]
        left = sorted(c for c in ids if not any(c == g or inside(root, c, g) for g in good))
        if not good:
            return WAIT, f"its commit {one[:12]} holds commit {min(ids)[:12]} of task {task}, which has no PASS that counts. Task {task} gets its PASS first"
        if left:
            return BACK, (f"its commit {one[:12]} holds commit {left[0][:12]} of task {task}, and task {task} was accepted on {good[0][:12]}, which is not built on that one. "
                          f"Its builder puts its own commits on the accepted work, without {left[0][:12]}, and reports the new commit")
        if not KEPT.of("landed", task) and not any(g in along or inside(root, g, one) for g in good):
            first = FIRST, f"it was built on task {task}, which passed on {good[0][:12]} and is merged before it or with it"
    return first


def tell_above(role, task, why):
    """The work of this task was sent back, or its PASS was taken back: every builder whose open task was built on it hears so at once."""
    last = verdicts(task)[-1]
    for card in records("card"):
        who = builder_of(card)
        if task not in [*early(card), *ends_after(card)] or over(card) or stage_of(card) not in (PICKUP, REPORT, SETTLE, VERIFY, CLOSE) or KEPT.of("landed", card["task"]) or who in (None, role):
            continue
        assign(role, who, card["task"], f"Task {task}, on which task {card['task']} was built, {why}: read what follows, then acknowledge this message", {"for": "below", "cites": last["id"]},
               body=f"Task {card['task']} is not merged before task {task} has a PASS. Go on with your own part. Join the next commit that the builder of task {task} reports, and look whether your part still fits it.")
        print(f"{who} was told: task {card['task']} was built on task {task}, which {why}.")


on("passed-head", accepted_on)
on("carried", carried)
on("joined-waits", alone)
on("unjudged", unjudged)
on("fell", tell_above)
