"""The passed work goes to the development branch as one checked commit. The merge role puts the commits of every task with a PASS
on one candidate, a branch from the development branch; the full check runs on it; and the development branch moves forward to exactly that
commit, or not at all. What a candidate holds is read from its merge commits, so no record of its own is needed: the same tasks on
the same base give the same commit again, and a command that was cut off is run again. Also here: when one run for all passed work pays."""
import os
import re
import subprocess

from team_core import HUB, ROOT, Refused, card_of, emit, journal, lines_of, load, post
from team_batch import CLOSED, GREEN, HELD, MOVED, full_run, lack_of_run, next_of, red_on, refusal, state_of, steps_on
from team_depth import of_train
from team_joined import OFF, branch_names, branch_tip, last_line, lines, missing, not_ready, waiting
from team_owed import AGAIN, deep_proofs, open_in, owed_on
from team_roles import merge_role
from team_settings import LIMITS, work
from team_tests import join_lack
from team_land import git, repository, same, tree_on

TASK = re.compile(r"(?m)^Task: (\S+)$")


def tip(root, dev):
    """(where the development branch stands now, True when a server holds it)."""
    if git(root, "remote", "get-url", "origin") is not None:
        if git(root, "fetch", "-q", "origin", f"+refs/heads/{dev}:refs/remotes/origin/{dev}") is None:
            raise Refused(f"The branch {dev} cannot be read from the server now, so nothing is put on it. Run the same command again when the server answers")
        return git(root, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{dev}^{{commit}}"), True
    return git(root, "rev-parse", "--verify", "-q", f"refs/heads/{dev}^{{commit}}"), False


def join(root, base, picked, judged=True):
    """Put these commits on the base, one merge commit for each, without touching a folder. Returns (the last commit, [(card, why it is
    left out, True when it goes back to its builder)]). `judged`: whose work it brings along is asked; not while nothing moves. The dates are those of the commits joined, so the same work gives the same commit."""
    from team_arch import card_components
    at, inside, out, picked, turned = base, [], [], list(picked), 0
    while picked:
        card, commit = picked.pop(0)
        task = card["task"]
        head = git(root, "rev-parse", "--verify", "-q", commit + "^{commit}")
        if not head:
            out.append((card, f"commit {commit} is not in {root}: git fetch there, or the builder pushes it", False))
            continue
        after = next((why for kind, why in emit("unjudged", card, root, head, at) if kind), "") if judged else ""
        if after and turned < len(picked):   # what it was built on may still come: it goes behind the others
            picked.append((card, commit))
            turned += 1
            continue
        if after:
            out.append((card, after, False))
            continue
        both = next((t for t, parts, theirs in inside if parts & set(card_components(card) or []) and git(root, "merge-base", "--is-ancestor", theirs, head) is None), None)   # verified on a commit that holds the other one: nothing is overtaken
        if both:
            out.append((card, f"it changes the same component as task {both}, which goes first: then its branch is brought up to date and its points are verified again", False))
            continue
        tree = tree_on(root, at, head)
        if not tree:
            alone = tree_on(root, base, head)
            out.append((card, "it conflicts with the development branch" if not alone else f"it conflicts with task {', '.join(t for t, *_ in inside)}, which goes first", not alone))
            continue
        when = max(int(git(root, "show", "-s", "--format=%ct", c)) for c in (at, head))
        env = {**os.environ, "GIT_AUTHOR_DATE": f"{when} +0000", "GIT_COMMITTER_DATE": f"{when} +0000"}
        text = f"Merge task {task}: {' '.join(card.get('title', '').split())}\n\nTask: {task}\nCommit: {head}\n"
        done = subprocess.run(["git", "-C", root, "commit-tree", tree, "-p", at, "-p", head, "-m", text], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)
        if done.returncode:
            raise Refused(f"git made no merge commit for task {task}: {done.stderr.strip()}")
        lack = join_lack(root, done.stdout.strip(), [task])
        if lack:
            out.append((card, lack, True))
            continue
        at = done.stdout.strip()
        inside.append((task, set(card_components(card) or []), head))
        turned = 0
    return at, out


def parts_of(root, dev_tip, candidate):
    """([(task, its merge commit, the commit of its PASS)] of a candidate, the first one first, and the commit it starts from), read from
    its merge commits down to what the development branch holds. Of a candidate that the branch holds as a whole: those without a merge record."""
    from team_gate import landed
    dev, _ = branch_names()
    moved, out, at = git(root, "merge-base", "--is-ancestor", candidate, dev_tip) is not None, [], candidate
    while True:
        parents, text = (git(root, "rev-list", "--parents", "-n", "1", at) or "").split()[1:], git(root, "show", "-s", "--format=%B", at) or ""
        named = TASK.search(text)
        if not named or len(parents) != 2 or (landed(named.group(1), dev) if moved else git(root, "merge-base", "--is-ancestor", at, dev_tip) is not None):
            return out[::-1], at
        out.append((named.group(1), at, parents[1]))
        at = parents[0]


def send_back(role, card, commit, why):
    """A task whose branch no longer fits the development branch: the failed check of the merge role gives it to its builder, as every other one does."""
    from team_checks import write_run
    dev, _ = branch_names()
    write_run(role, [card["task"]], commit, "", "fail", f"merge into {dev}", 0, {}, why)


def conflict(root, commit, dev, dev_tip):
    said = subprocess.run(["git", "-C", root, "merge-tree", "--write-tree", "--name-only", "--no-messages", dev_tip, commit], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout
    files = ", ".join(said.splitlines()[1:9]) or "see git merge"
    return f"It conflicts with {dev} at {dev_tip[:12]}: {files}. Bring the branch up to {dev}, then report the new commit."


def cmd_candidate(a):
    """The merge role joins the passed work on one commit (candidate), and moves the development branch to it once it is checked (--move)."""
    if a.role != merge_role():
        raise Refused(f"{merge_role()} joins the passed work and moves the development branch. Nobody else merges")
    root = repository(a.root)
    if not root:
        raise Refused("There is no code folder at hand: run this in the code folder, or name it with --root")
    dev, ref = branch_names()
    if git(root, "merge-tree", "--write-tree", "HEAD", "HEAD") is None:
        raise Refused("This git cannot join two commits without a folder (it needs version 2.38 or later). Merge in a copy (team.py copy), run the full check there, push, and record each task with team.py landed")
    git(root, "fetch", "-q", "origin")
    now_at, served = tip(root, dev)
    if not now_at:
        raise Refused(f"There is no branch {dev} in {root}. The setting merge.dev names the development branch")
    made = git(root, "rev-parse", "--verify", "-q", ref + "^{commit}")
    if getattr(a, "ahead", False):
        return next(iter(emit("train-ahead", a, root, now_at, served)), None)
    if getattr(a, "again", False):
        return prove_joined(a, root, now_at, made)
    held, base = parts_of(root, now_at, made) if made else ([], None)
    state, why = state_of(a.role, root, now_at, made, held, base)
    way = next_of(state, a.role, root, made, held, base)
    try:
        return move(a, root, dev, now_at, served, made, held, base, state, why, way) if a.move else put_together(a, root, dev, ref, now_at, made, held, state, why)
    except Refused as said:
        raise Refused(refusal(str(said), way))


def prove_joined(a, root, now_at, made):
    """Plant the caught faults of the deep tasks again on the joined commit: the candidate, or with --on a merge that was made already and is recorded
    (team.py landed). One that survives there says that the joining switched a part off: the task goes back to its builder, or the coordinator hears it."""
    from team_prove import once_more
    if a.on:
        made, names = git(root, "rev-parse", "--verify", "-q", a.on + "^{commit}"), [t.strip() for t in (a.task or "").split(",") if t.strip()]
        records = [load(p) for p in sorted((ROOT / "landed").glob("*.json"))]
        held = [(r["task"], r["commit"], r.get("head") or "") for r in records if r["task"] in names and r["branch"] == branch_names()[0] and r.get("for", "code") == "code" and made and same(r.get("run_on") or r["commit"], made)]
        if not held:
            raise Refused(f"No merge record of task {a.task or '(none named)'} names the commit {a.on}, or this folder does not have it (git fetch). Name both as the record does: team.py history {a.role} <task>")
    else:
        held, _ = parts_of(root, now_at, made) if made else ([], None)
        if not held or git(root, "merge-base", "--is-ancestor", made, now_at) is not None:
            raise Refused(f"There is no candidate that waits. Next: team.py candidate {a.role}")
    lost, said_of, tasks = {}, {}, ",".join(t for t, _, _ in held)
    for p in deep_proofs(held):
        said_of[p["id"]], said = once_more(a.role, p, made, root)
        print(f"{said_of[p['id']].upper()} {p['id']} of task {p['task']}, point {p['point']}, on the {'merged commit' if a.on else 'candidate'} {made[:12]}" + ("" if said_of[p["id"]] == "caught" else f": {said}"))
        if said_of[p["id"]] != "caught" and (a.on or said_of[p["id"]] in ("survived", "not run")):
            lost.setdefault(p["task"], []).append(p)
    unknown = [] if a.on or lost else open_in(said_of)
    journal(a.role, AGAIN, commit=made, proofs=said_of, **({"told": True} if a.on else {}))   # the receipt: --move asks for it, for this very commit
    if a.on:
        for task, faults in lost.items():
            post(a.role, HUB, "blocker", task, f"after its merge {len(faults)} planted faults of task {task} are not caught any more", {"commit": made},
                 body=f"On the merged commit {made[:12]}: {'; '.join(p['id'] + ' ' + said_of[p['id']] for p in faults)}. Joining switched a part off, or its test, or changed the lines of the fault.",
                 need="a task of its own that repairs it, or that plants the fault anew where its lines changed")
        print(f"Task {', '.join(lost)}: the coordinator has a blocker for each, and a new task repairs it" if lost else "Every fault is caught on the merged commit. Nothing is left out any more.")
        return int(bool(lost))
    for task, faults in lost.items():
        send_back(a.role, card_of(task), next(head for t, _, head in held if t == task),
                  f"On the joined commit {made[:12]} (task {', '.join(t for t, _, _ in held)}) the test no longer sees {len(faults)} of its planted faults: {', '.join(p['id'] + ' ' + said_of[p['id']] for p in faults)}. "
                  "Joined with the others a part of it is switched off, or its test is. Bring the branch up to date, look why, then report the new commit.")
    print(f"Task {', '.join(lost)} goes back to its builder. The next candidate: team.py candidate {a.role}" if lost else
          f"NOT KNOWN: {len(unknown)} of {len(said_of)} proofs gave no result on the candidate, so {branch_names()[0]} does not move to it. Read the reason beside each. When it is this computer (time, memory, a program that is missing), repair that and "
          f"run it again: team.py candidate {a.role} --prove. When it is the joining, give the work back: team.py checked {a.role} {tasks} --commit {made} --command proofs --minutes 0 --run commit={made} --result fail --body \"<the reason>\"" if unknown else
          f"Every fault is caught on the candidate. Next: its full run, then team.py candidate {a.role} --move")
    return int(bool(lost or unknown))


def picked_for(a, ready):
    """The tasks of the next candidate: the named ones, else all; after a red run of several tasks one at a time, the smallest change first."""
    from team_evid import batch_fail
    if a.task:
        names = [t.strip() for t in a.task.split(",") if t.strip()]
        lost = [t for t in names if t not in {c["task"] for c, _ in ready}]
        if lost:
            raise Refused(f"Task {', '.join(lost)} has no PASS that waits for its merge. These have: {', '.join(c['task'] for c, _ in ready) or 'none'}")
        return [p for p in ready if p[0]["task"] in names], ""
    split = [p for p in ready if batch_fail(p[0])]
    if not split:
        return ready, ""
    root = repository(a.root)
    lines = lambda p: sum(int(n) for n in re.findall(r"(\d+) (?:insertion|deletion)", git(root, "diff", "--shortstat", f"{branch_tip(root)}...{p[1]}") or ""))
    first = min(split, key=lines)
    return [first], f"The run on several tasks was red ({', '.join(p[0]['task'] for p in split)}), so they go one at a time, the smallest change first: each one that is green alone moves {branch_names()[0]} before the next."


def put_together(a, root, dev, ref, now_at, made, held, state, why_state):
    if state == MOVED or state == GREEN and not a.task:
        raise Refused(why_state[0].upper() + why_state[1:] + (". What passed since then goes into the next one" if state == GREEN else ""))
    waits = {c["task"]: commit for c, commit in waiting()}
    shut = why_state if state == CLOSED and not a.task else ""
    left = [(c, why, back) for c, commit in waiting() for why, back in [not_ready(root, c, commit)] if why]
    out = {c["task"] for c, _, _ in left}
    ready, split = picked_for(a, [p for p in waiting() if p[0]["task"] not in out])
    ready, later = (ready, []) if shut else (ready[:work("batch_most", 8)], ready[work("batch_most", 8):]) if not a.task else (ready, [])
    at, dropped = (made, []) if shut else join(root, now_at, ready)
    later = later or [p for p in ready if shut and p[0]["task"] not in {t for t, _, _ in held}]
    if shut or later:
        print(f"CLOSED: {shut or 'it is full'}." + (f" Task {', '.join(c['task'] for c, _ in later)} goes into the next one." if later else ""))
    for card, text, _ in left + dropped:
        print(f"LEFT OUT task {card['task']}: {text}")
    named = [t.strip() for t in (a.task or "").split(",") if t.strip()]
    seen = {c["task"] for c, *_ in left + dropped + ready}
    for line in lines([f if f[4] or not a.task or f[2] == OFF else (*f[:3], "this command does not name it", "") for f in missing(root, now_at, dev) if f[0]["task"] not in seen], dev):
        print(line)
    for card, why, back in left + dropped:
        if back and (not named or card["task"] in named):
            send_back(a.role, card, waits[card["task"]], why if card["task"] in out or "nobody named" in why else conflict(root, waits[card["task"]], dev, now_at))
    held, _ = parts_of(root, now_at, at)
    if not held:
        return print(f"No candidate: no task with a PASS can be merged into {dev} now. Next: team.py candidate {a.role}, once " + ("what a line above names is settled" if left + dropped else "a task has a PASS")
                     + (f". The joined commit {made[:12]} is kept" if state == HELD and at != made else ""))
    if red_on(at, [t for t, _, _ in held]):
        if len(held) > 1:
            raise Refused(f"The run on {at[:12]} (task {', '.join(t for t, _, _ in held)}) was red, and the same commit gives the same result. Next: team.py candidate {a.role}, which takes its tasks one at a time")
        task, _, head = held[0]   # the branch holds the others by now: the commit that was red is this task on top of them
        send_back(a.role, card_of(task), head, f"The full run on {at[:12]} was red, and that commit is {dev} at {now_at[:12]}, which was green, with this task and nothing else. Its last lines stand in the check record of the task.")
        return print(f"Task {task} goes back to its builder: the run on {at[:12]} was red, and without it {dev} is green. Next: team.py candidate {a.role}")
    if git(root, "update-ref", "-m", "the passed work on one commit", ref, at) is None:
        raise Refused(f"git could not write the branch {ref.split('/', 2)[2]} in {root}")
    tasks = ",".join(t for t, _, _ in held)
    print((split + "\n" if split else "") + f"CANDIDATE {at}\nIt is {dev} at {now_at[:12]} with task {tasks}, one merge commit for each, in the order of their PASS. {dev} has not moved.")
    from team_place import places_left, skipped_lines
    for line in skipped_lines([t for t, _, _ in held], at, root):
        print(line)
    if places_left([t for t, _, _ in held], at, root):
        print(f"PLACES: before the main branch it is checked on {', '.join(places_left([t for t, _, _ in held], at, root))}. The first is the rarest: where you have the choice, run there first, now, beside the reviews")
    for text in [text for kind, _, text in owed_on(a.role, root, now_at, at, held) if kind == "journey"]:
        print(text)
    if deep_proofs(held):
        print(f"The faults of its deep tasks are planted again on it: team.py candidate {a.role} --prove")
    after = steps_on(a.role, root, now_at, at, held)
    if any(lack_of_run(p, at, root) for p in held):
        print("\n".join(f"{n}. {step}" for n, step in enumerate(full_run(a.role, at, held) + [f"When it passed: {after}. When it failed: team.py candidate {a.role}"], 1)))
    else:
        print(f"No run is owed for it: the same files have their run already, or the project names no full check. Next: {after}")


def held_there(here, ref, tasks):
    """What holds one of these tasks by the shared records as they are on the server: the one function that decides it (team_owner.hold), asked in a copy of them."""
    import sys
    import tempfile
    with tempfile.TemporaryDirectory() as place:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(place, ".index")}
        for part in (["read-tree", ref], ["checkout-index", "-a", f"--prefix={place}/"]):
            if subprocess.run(["git", "-C", here, *part], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                return "git cannot read the shared records"
        asked = "import sys, team_joined, team_owner\nfrom team_core import card_of\nfor t in sys.argv[1:]:\n    why = team_owner.hold_text(card_of(t))\n    if why:\n        sys.exit(print('task', t, 'may not move:', why))"
        done = subprocess.run([sys.executable, "-B", "-c", asked, *tasks], cwd=place, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    return done.stdout.strip().rstrip(".") if not done.returncode else "nobody can tell what the shared records hold: they cannot be read by this version of the tool"


def said_meanwhile(tasks, command):
    """Why the branch does not move yet: the shared records say something about these tasks (a NO, a hold, a new report) that this folder has not read, or
    they cannot be read now. "" when this folder knows all of it, or shares its records with nobody."""
    here, ref = str(ROOT), "refs/remotes/origin/team-state"
    if git(here, "remote", "get-url", "origin") is None:
        return ""
    if git(here, "fetch", "-q", "origin", f"+refs/heads/team-state:{ref}", limit=LIMITS["LIMIT_GIT"]) is None:
        return f"the server with the shared records gives no answer, so nobody can tell whether somebody said no meanwhile. When it answers: {command}"
    new = git(here, "diff", "--unified=0", "--no-color", "--no-renames", f"HEAD...{ref}")
    if new is None:
        return f"git cannot compare this folder with the shared records. Save first: ../state/sync.sh {merge_role()} \"before the move\", then {command}"
    files = [part for part in ("\n" + new).split("\ndiff --git ")[1:] if not part.startswith(("a/journal/", "a/status/"))]   # what a role notes about itself decides nothing
    related = set(tasks)
    pending = list(tasks)
    while pending:
        card = card_of(pending.pop())
        below = set(card.get("needs") or []) | set(card.get("stands_on") or {}) | {r["after"] for r in card.get("shared_files", {}).values()}
        new_ids = {n for n in below - related if n != "none" and (ROOT / f"tasks/{n}.json").is_file()}
        related.update(new_ids)
        pending.extend(new_ids)
    told = [t for t in sorted(related) if any(re.search(rf'(?m)^\+.*"task": "{re.escape(t)}"|^\+\+\+ .*[/]{re.escape(t)}(--|\.)', part) for part in files)]
    if not told and not any(part.startswith("a/config.json ") for part in files):
        why = held_there(here, ref, tasks) if any(part.startswith("a/owner/") for part in files) else ""
        return f"{why}. Save, which reads that: ../state/sync.sh {merge_role()} \"before the move\", then {command}" if why else ""
    return (f"the shared records say something about {'task ' + ', '.join(told) if told else 'the settings'} that this folder has not read yet. Save, which reads them: "
            f"../state/sync.sh {merge_role()} \"before the move\", then {command}")


def request_of(card):
    """The number of the request of a task, from its approval, its verdict or its card."""
    from team_evid import verdicts
    path = ROOT / f"approvals/{card['task']}.json"
    return (load(path).get("pr") if path.exists() else None) or next((m["refs"]["pr"] for m in reversed(verdicts(card["task"])) if m.get("refs", {}).get("pr")), None) or card.get("pr")


def move(a, root, dev, now_at, served, made, held, base, state, why, way):
    """Development forward to the checked candidate, and one merge record for each of its tasks. What was cut off is finished by the same command."""
    from argparse import Namespace
    from team_gate import landed_ready, write_landed
    if state not in (GREEN, MOVED):
        raise Refused(f"{dev} was not moved: {why.rstrip('. ')}. Next: {way}")
    late = "" if state == MOVED else said_meanwhile([t for t, _, _ in held], f"team.py candidate {a.role} --move")
    if late:
        raise Refused(f"{dev} was not moved: {late}")
    there, ready = state == MOVED, []   # moved already, and only the records are missing
    for task, own, head in held:
        try:
            one = Namespace(role=a.role, task=task, branch=dev, pr=request_of(card_of(task)), commit=own, head=head, base=None, root=root, owner_said=a.owner_said, checked=made, there=there, held=held, base_of=base, without_proofs=a.without_proofs)
            ready.append((one, landed_ready(one)))
        except Refused as lack:
            if not there:
                raise
            print(f"NOT RECORDED task {task}: {lack}")   # the others of a commit that is on the branch get their records all the same
    if not there:
        said = forward(root, dev, now_at, made, served)
        if said:
            raise Refused(f"{dev} was not moved: {said}")
    print(f"{dev} {'stood' if there else 'is now'} at {made[:12]}, the commit that was checked.")
    for one, proof in ready:
        write_landed(one, proof)
    fresh = git(root, "rev-parse", "--verify", "-q", made)
    for card, commit in waiting():   # what does not fit any more because of a task that is on the branch now
        why, back = not_ready(root, card, commit) if card["task"] not in {t for t, _, _ in held} and git(root, "rev-parse", "--verify", "-q", commit + "^{commit}") else ("-", False)
        if back or not why and not tree_on(root, fresh, commit):
            print(f"Task {card['task']} goes back to its builder: " + (why if back else f"it conflicts with what {dev} holds now") + ".")
            send_back(a.role, card, commit, why if back else conflict(root, commit, dev, fresh))
    print(last_line(missing(root, fresh, dev), dev, a.role))


def forward(root, dev, now_at, made, served):
    """Move the branch forward to this commit; a text when it was refused. Never by force: the server takes a push only when the
    commit descends from what it holds at that moment, and a branch of this computer only when it stands where it was seen."""
    if served:
        done = subprocess.run(["git", "-C", root, "push", "-q", "origin", f"{made}:refs/heads/{dev}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, stdin=subprocess.DEVNULL)
        said = " / ".join(line for line in done.stdout.splitlines() if line.strip() and not line.startswith(("To ", "hint:")))[-600:]
        return "" if done.returncode == 0 else (f"the server said: {said}. When another merge came first, make the next candidate. When the branch takes no push (it is protected), "
                                                 "merge each request on the code host, whose own check of the merged result counts, and record each one: team.py landed")
    place = next((block.splitlines()[0][9:] for block in (git(root, "worktree", "list", "--porcelain") or "").split("\n\n") if f"\nbranch refs/heads/{dev}" in block), None)
    if place:   # the folder that shows this branch moves with it, and git refuses when a file there would be lost
        done = subprocess.run(["git", "-C", place, "merge", "-q", "--ff-only", made], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        return "" if done.returncode == 0 else f"the folder {place} shows this branch, and git said: {' '.join(done.stdout.split())[-400:]}"
    return "" if git(root, "update-ref", "-m", "the checked candidate", f"refs/heads/{dev}", made, now_at) is not None else "it moved in this moment. Run the same command again"


def decided():
    """The time to the second since when the place of the full check is as it is, or "" when nobody has decided it."""
    at = [e.get("at") or e.get("time", "") for e in lines_of(ROOT / f"journal/{HUB}.jsonl") if e.get("event") == "setting" and e.get("key") == "checks.full_at"]
    return at[-1] if at else ""


def pays_line(cards):
    """One line for the coordinator when the other place of the full check would save time, with the numbers and the command; "" otherwise.
    Nothing is changed by itself, and after a decision only what happened since then counts."""
    from statistics import median
    from team_checks import checks_of, whole
    from team_evid import reported, builder_of, run_lack
    from team_life import VERIFY, stage_of
    from team_settings import settings
    checks = settings().get("checks") or {}
    runs = [r for r in checks_of() if whole(r) and r["result"] != "void" and r.get("minutes")] if checks.get("full") else []
    if not runs:
        return ""
    one, form = median(r["minutes"] for r in runs), "team.py setting coordinator --key checks.full_at --value "
    if of_train():
        joined = {r.get("run"): r["result"] for r in runs if r.get("tasks") and (r.get("time") or "") >= decided()[:16]}
        red = sum(v == "fail" for v in joined.values())
        return "" if red < 3 or red * 2 < len(joined) else (f"FULL CHECK: {red} of {len(joined)} runs on joined work were red, and each one costs a run more for every task of it (about {one:g} minutes each). "
                                                             f"One run at each review may be quicker: {form}review")
    if decided() or "full_at" in checks:
        return ""
    wait = [c["task"] for c in cards if stage_of(c) == VERIFY and reported(c["task"], builder_of(c)) and run_lack(c, "pass", {"refs": {"commit": reported(c["task"], builder_of(c))}})]
    wait += [c["task"] for c, _ in waiting()]
    limit = checks.get("full_wait_minutes", 30)
    return "" if len(wait) < 2 or len(wait) * one <= limit else (f"FULL CHECK: {len(wait)} full runs wait (task {', '.join(wait[:8])}), about {round(len(wait) * one)} minutes one after another. One run can check all passed work "
                                                                 f"together before it is merged: {form}train. To leave it as it is, and hear no more of it: {form}review")
