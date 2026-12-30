"""Does a joined commit hold the reported work of a task unchanged? Finished tasks are often joined on one commit before they are verified or merged.
Nobody has to confirm that a second time where git can show it: the commit descends from the reported one, everything else in it is
the reported work of other tasks, and every join is the one git makes by itself. A line that a hand added on the way, or a commit
that no report names, ends that: then the builder names the new commit, as before. The one answer, for the verdict and for the merge record."""
from team_content import at_hand
from team_core import ROOT, cancelled, load, on, records
from team_evid import builder_of, reported, same, verdicts, verified
from team_joined import branch_tip
from team_land import git, repository, tree_on
from team_life import CLOSE, stage_of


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
        if any((ROOT / "landed").glob(f"{other}--*.json")):
            continue
        on = verified(other) if path.exists() and stage_of(load(path)) == CLOSE and seen and seen[-1]["result"] == "PASS" else None
        if not on or not (same(on, commit) or same((seen[-1].get("joined") or {}).get("reported"), commit) or full(root, on) and full(root, commit) and inside(root, commit, on)):
            return (f"it was joined with task {other} ({commit[:12]}), which has no PASS that covers this. They go to the development branch together: task {other} gets its verdict first. "
                    f"When task {other} is not to come along: team.py retract <reviewer> {task} --reason \"<why>\", then its points are verified on {joined['reported'][:12]} alone")
    return ""


on("carried", carried)
on("joined-waits", alone)
