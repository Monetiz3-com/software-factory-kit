"""Is this accepted task on this branch? One answer, read from git at the moment of asking, and every reader takes it from here: the
candidate and its last line, the cycle, the page, the doctor and what waits for the main branch. It is one of seven: on it; never joined;
taken back on that branch, which the files say and not the words of a commit; nobody can tell; joined, and a part of it was taken out by hand
since, which is a question and no lack; off it by a decision or by a later task; or decided off it and still there."""
import re

from team_core import HUB, KEPT as DISK, ROOT, Refused, emit, load, on, records
from team_depth import PROVEN
from team_effect import allowed, command, without
from team_content import BACK, REPLACED, THERE, UNKNOWN, UNSURE, at_hand, fates, owners
from team_land import git, repository

ON, NEVER, OFF, KEPT = "on", "never joined", "decided off", "decided off and still there"
KNOWN = {}   # what this run of the tool has worked out already, for the branch as this computer knows it


def branch_names():
    from team_settings import settings
    dev = (settings().get("merge") or {}).get("dev") or "dev"
    return dev, f"refs/heads/candidate/{dev}"


def waiting():
    """[(card, the commit of its PASS)] of every task that has a PASS and no merge, the oldest PASS first."""
    from team_evid import verdicts, verified
    from team_life import CLOSE, stage_of
    found = [(verdicts(c["task"]), c, verified(c["task"])) for c in records("card") if stage_of(c) == CLOSE and not DISK.of("landed", c["task"])]
    return [(c, commit) for said, c, commit in sorted((f for f in found if f[0] and f[2]), key=lambda f: (f[0][-1]["id"], f[1]["task"]))]


def not_ready(root, card, commit):
    """(why a task with a PASS cannot be merged now, True when it goes back to its builder): the rules of the merge record, asked before
    anything moves. ("", False) when it can. What the base has overtaken only its builder can bring up to date, as with a conflict."""
    from argparse import Namespace
    from team_evid import stale_pass
    from team_gate import close_problem
    from team_land import base_problem
    from team_owner import hold_text
    from team_settings import settings
    dev, _ = branch_names()
    why = hold_text(card) or close_problem(settings(), card["task"]) or stale_pass(card["task"], root)
    kind, below = ("", "") if why else next(iter(emit("unjudged", card, root, commit)), ("", ""))
    if kind in ("waits", "goes back"):   # one that only has to go after another one is put in order by the candidate
        return below, kind == "goes back"
    late = "" if why else base_problem(Namespace(task=card["task"], branch=dev, commit=commit, head=commit, root=root), commit) or ""
    return why or late, bool(late) and git(root, "rev-parse", "--verify", "-q", commit + "^{commit}") is not None


def decided_off(card):
    """[(the number of the decision, the branch, the ways on)] when accepted work that no merge has joined yet is to stay off the development branch."""
    from team_evid import verified
    from team_life import CLOSE, cancel_way, stage_of
    if stage_of(card) != CLOSE or not (ROOT / "decisions.jsonl").exists() or DISK.of("landed", card["task"]):
        return []
    dev, _ = branch_names()
    number = allowed("stays-off", [card["task"]], dev, verified(card["task"]))
    task = card["task"]
    return [(number, dev, f"When it may be joined after all: {command('stays-off', dev, task, f'does task {task} stay off {dev}?', 'no')}. When it is not wanted any more: {cancel_way(task)}")] if number else []


on("off", decided_off)


def branch_tip(root):
    dev, _ = branch_names()
    return git(root, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{dev}^{{commit}}") or f"refs/heads/{dev}"


def one_commit(task, code, commit):
    """Refuse to guess: the folder `code` stands on newer work of this task than its report, so a fault could be planted in either."""
    stands, full = git(code, "rev-parse", "--verify", "-q", "HEAD^{commit}"), git(code, "rev-parse", "--verify", "-q", commit + "^{commit}")
    if stands and full and stands != full and git(code, "merge-base", "--is-ancestor", full, stands) is not None and git(code, "merge-base", "--is-ancestor", stands, branch_tip(code)) is None:
        raise Refused(f"{code} stands on commit {stands[:12]}, and task {task} was reported at {full[:12]}, an older one. Say which one the fault is planted in: --commit {stands[:12]} or --commit {full[:12]}")


def newer_commit(card, commit):
    """Why a verdict on this commit speaks of old work: the branch that holds it goes on after it. "" when it is the end of a branch, when the
    development branch holds it already, and where nothing can be asked (shared_lack says so)."""
    from team_evid import builder_of
    from team_settings import LIMITS
    root = repository(None)
    full = root and commit and git(root, "rev-parse", "--verify", "-q", commit + "^{commit}")
    if not full or git(root, "remote", "get-url", "origin") is None or git(root, "fetch", "-q", "--prune", "origin", limit=LIMITS["LIMIT_GIT"]) is None:
        return ""
    if git(root, "merge-base", "--is-ancestor", full, branch_tip(root)) is not None:
        return ""
    ends = [line.split(" ", 1) for line in (git(root, "for-each-ref", "--contains", full, "--format=%(objectname) %(refname:lstrip=3)", "refs/remotes/origin") or "").splitlines()]
    ends = [(tip, name) for tip, name in ends if name not in ("HEAD", branch_names()[0])]
    if not ends or full in {tip for tip, _ in ends}:
        return ""
    after = lambda tip: int(git(root, "rev-list", "--count", f"{full}..{tip}") or 0)
    head, name = min(ends, key=lambda e: (after(e[0]), e[1]))
    if any(joined for joined, _ in emit("carried", card["task"], full, head, root)):
        return (f"the branch {name} is at {head[:12]}, where this work was joined with other reported work, unchanged. Judge it there: verify each point on {head[:12]} and give the verdict with "
                f"--ref commit={head[:12]}. Nobody has to name that commit first")
    return (f"a newer commit exists: the branch {name} is at {head[:12]}, {after(head)} after {full[:12]}. Judge the change instead: read git diff {full[:12]} {head[:12]} and verify each point on {head[:12]}, once its builder "
            f"named it. Ask for that: team.py send {card['held_by']} --to {HUB} --type question --task {card['task']} --subject \"the branch went on after the report\" --need \"{builder_of(card)} names {head[:12]}: "
            f"team.py send {builder_of(card)} --to {HUB} --type info --task {card['task']} --subject 'the branch goes on' --ref replaces={full[:12]} --ref commit={head[:12]}\"")


def accepted(dev):
    """[(card, the commit of its PASS, the commit its merge record names or "")] of every accepted task, and how many were closed by
    a version that asked for no merge record: git has nothing to look for there."""
    from team_evid import verdicts, verified
    from team_life import CLOSE, REFRESH, SELECT, stage_of
    found, old = [], 0
    for c in records("card"):
        if stage_of(c) not in (CLOSE, REFRESH, SELECT):
            continue
        path, said, commit = ROOT / f"landed/{c['task']}--{dev.replace('/', '_')}.json", verdicts(c["task"]), verified(c["task"])
        merged = load(path)["commit"] if path.exists() else ""
        if not said or said[-1]["result"] != "PASS" or not (merged or commit):
            continue
        if merged or stage_of(c) == CLOSE or (c.get("rules") or 0) >= PROVEN:
            found.append((c, commit, merged))
        else:
            old += 1
    return found, old


def answers(root, at, dev, fetch=False):
    """[(card, the commit of its PASS, one of the seven, why, the command that is owed or "")] for every accepted task."""
    found, _ = accepted(dev)
    ids = sorted({x for _, *both in found for x in both if x})
    full = at_hand(root, ids)
    lost = [x for x in ids if x not in full]
    if lost and fetch and git(root, "remote", "get-url", "origin") is not None:   # once, and what the server does not have either stays unknown
        whole = [x for x in lost if re.fullmatch(r"[0-9a-f]{40,64}", x)]
        git(root, "fetch", "-q", "origin")
        for x in whole[:8]:
            git(root, "fetch", "-q", "origin", x)
        full.update(at_hand(root, lost))
    asked = git(root, "rev-list", *sorted(set(full.values())), "--not", at) if full else ""
    if asked is None:   # a git that failed has said nothing: no task counts as held
        return [(card, commit, UNKNOWN, f"git could not compare it with {dev}", "Look at the branch") for card, commit, _ in found]
    out = set(asked.split())
    in_it = {c["task"]: (next(full[x] for x in (merged, commit) if x in full and full[x] not in out), full.get(commit, "")) for c, commit, merged in found if any(x in full and full[x] not in out for x in (merged, commit) if x)}
    stands = fates(root, at, in_it, owners(root)) if in_it else {}
    said = []
    for card, commit, merged in found:
        task, names = card["task"], [x for x in (merged, commit) if x]
        word = allowed("stays-off", [task], dev, commit)
        on = any(x in full and full[x] not in out for x in names)
        seen = allowed("still-on", [task], dev, commit)
        do = "Put it on {} again, or decide: {}".format(dev, command("stays-off", dev, task, f"does task {task} stay off {dev}?"))
        look = "Look at the files. When it stands there: " + command("still-on", dev, task, f"does task {task} still stand on {dev}?", "yes") + ". When it is to stay off: " + \
            command("stays-off", dev, task, f"does task {task} stay off {dev}?", "yes") + ". When it is wanted and broken: a task of its own repairs it"
        fate, by = stands.get(task, (THERE, ""))
        if on and word > seen and fate in (THERE, UNSURE):
            said.append((card, commit, KEPT, f"decision D{word} says that it stays off {dev}, and {dev} still holds it. A task of its own takes it out: the product manager writes its card, a builder does it. "
                                             f"When it may stay: {command('stays-off', dev, task, f'does task {task} stay off {dev}?', 'no')}", ""))
        elif on and (fate == THERE or fate in (UNSURE, UNKNOWN) and seen):
            said.append((card, commit, ON, "", ""))
        elif on and fate == REPLACED:
            said.append((card, commit, OFF, by, ""))
        elif word:
            said.append((card, commit, OFF, f"decision D{word} says so", ""))
        elif on and fate == BACK:
            said.append((card, commit, BACK, f"{dev} took it back with {by[:12]}: what it changed in the files is not there any more", f"To have it again, a task of its own brings it back. {do}"))
        elif on:
            said.append((card, commit, fate, by, look))
        elif any(x not in full for x in names) and seen:
            said.append((card, commit, ON, "", ""))
        elif any(x not in full for x in names):
            said.append((card, commit, UNKNOWN, f"nobody can tell whether {dev} holds it: neither this folder nor the server has commit {next(x for x in names if x not in full)[:12]}",
                         look))
        else:
            why, duty = not_yet(root, card, commit, merged, dev)
            said.append((card, commit, NEVER, why, do if duty else ""))
    return said


def not_yet(root, card, commit, merged, dev):
    """Why accepted work was never joined, and whether somebody has to decide: what waits for the next candidate is a duty of the merge role already."""
    if merged:
        return f"its merge record names {merged[:12]}, which {dev} does not hold", True
    if card["task"] in [c["task"] for c, _ in waiting()]:
        return not_ready(root, card, commit)[0] or "it waits for the next candidate", False
    return "it was closed without a merge record", True


def missing(root, at, dev, fetch=False):
    """The accepted tasks that are not on this commit, decided or not."""
    return [one for one in answers(root, at, dev, fetch) if one[2] != ON]


def now_missing(fetch=False):
    """The same for the development branch as this computer knows it; empty where no code folder is at hand."""
    root = repository(None)
    at = root and git(root, "rev-parse", "--verify", "-q", branch_tip(root) + "^{commit}")
    key = (root, at)
    if key not in KNOWN:
        KNOWN[key] = missing(root, at, branch_names()[0], fetch) if at else []
    return KNOWN[key]


def gone():
    """The tasks a merge record calls merged and the development branch does not hold."""
    return {c["task"] for c, _, state, *_ in now_missing() if state not in (UNSURE, KEPT)}


def kept():
    """The tasks that are to stay off the development branch and that it still holds."""
    return [c["task"] for c, _, state, *_ in now_missing() if state == KEPT]


def say_kept(task):
    """The same for one task, at the moment it is decided."""
    for line in lines([one for one in now_missing() if one[2] == KEPT and one[0]["task"] == task], branch_names()[0]):
        print(line)


on("decided", say_kept)


def said_of(card, commit, state, why, dev):
    """The one sentence on accepted work that is not simply there: what is known, and no more."""
    return f"task {card['task']} was accepted on {(commit or 'a commit nobody named')[:12]} and joined, and nobody can tell whether it still stands on {dev}: {why}" if state == UNSURE else \
        f"task {card['task']} is accepted on {(commit or 'a commit nobody named')[:12]} and its branch does not hold it: {why}" if state != UNKNOWN else \
        f"task {card['task']} is accepted on {(commit or 'a commit nobody named')[:12]}: {why}"


def lines(found, dev):
    """One line for each accepted task that the branch does not hold or may not hold, the oldest PASS first."""
    from team_core import ago
    from team_evid import verdicts
    old = lambda card: ago(verdicts(card["task"])[-1]["time"])
    return [f"TO BE TAKEN OUT task {c['task']}: {why}" if state == KEPT else f"NOT KNOWN {said_of(c, commit, state, why, dev)}" + (f". {do}" if do else "") if state in (UNSURE, UNKNOWN) else f"NOT JOINED task {c['task']}: it passed on {(commit or 'a commit nobody named')[:12]}" + (f", {old(c)} ago" if old(c) else "") + f", and {dev} does not hold it: {why}" + (f". {do}" if do else "")
            for c, commit, state, why, do in sorted(found, key=lambda f: verdicts(f[0]["task"])[-1]["id"])]


def last_line(found, dev, role):
    """COMPLETE only when every accepted task is on the branch or decided off it."""
    left, off, open_ = [f for f in found if f[2] not in (OFF, UNSURE, KEPT)], [f for f in found if f[2] in (OFF, KEPT)], [f for f in found if f[2] == UNSURE]
    old = accepted(dev)[1]
    if left:
        return "\n".join(lines(found, dev)) + f"\nNOT COMPLETE: {dev} lacks {len(left)} accepted task{'s' if len(left) > 1 else ''}, named above. The next candidate: team.py candidate {role}"
    return "".join(x + "\n" for x in lines(open_, dev)) + (f"COMPLETE: {dev} holds every accepted task" if not open_ else f"COMPLETE but for {len(open_)} question{'s' if len(open_) > 1 else ''}, named above: every accepted task was joined into {dev}") + "".join(f", but for task {c['task']}, which it still holds and which is to stay off it" if state == KEPT else f", but for task {c['task']}: {why}" for c, _, state, why, _ in off) + \
        (f". Not looked at: {old} tasks closed by an earlier version, which wrote no merge record" if old else "")


def acts():
    """What the coordinator owes: work that no candidate will bring."""
    dev, owed = branch_names()[0], [one for one in now_missing(fetch=True) if one[4]]
    asked = [one for one in owed if one[2] == UNSURE]   # many of them are one question at a time: a project with a long history has work beside them
    return [("join", f"{said_of(c, commit, state, why, dev)}. {do}" + (f". The same question waits for {len(asked) - 1} more: task {', '.join(x[0]['task'] for x in asked[1:9])}" if state == UNSURE and len(asked) > 1 else ""))
            for c, commit, state, why, do in [one for one in owed if one[2] != UNSURE] + asked[:1]]


def doctor_lines(out):
    """The same for the doctor, and the decisions beside such work that no program can read."""
    from team_effect import merged_as
    from team_place import main_stops
    lost = [one for one in now_missing() if one[4]]
    for line in lines([one for one in now_missing() if one[2] == KEPT], branch_names()[0])[:8]:
        out("NOTE", line)
    for card, commit, state, why, _ in lost[:8]:
        out("NOTE" if state == UNSURE else "FAULT", (said_of(card, commit, state, why, branch_names()[0]) if state in (UNSURE, UNKNOWN) else f"accepted task {card['task']} is not on {branch_names()[0]}: {why}") + ". The coordinator's cycle names the way on")
    stands = {c["task"] for c, _, state, *_ in lost if state != UNSURE} | set(main_stops({c["task"]: merged_as(c["task"]) for c in records("card")}))
    for number, task in without(stands)[:8]:
        out("FAULT", f"decision D{number} on task {task} has no effect: this work stands still, and no program reads its words. If it was meant to let it pass, "
                     f"the {HUB} decides once more with --effect and --answer (team.py decide -h)")
