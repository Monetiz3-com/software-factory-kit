"""The records that are evidence, read and never written here: the verdicts and reports of a task, its verified points,
its documents and their check, the hash of its acceptance list and the amendments to it. The table of moves
(team_life.py) asks these functions; so do the save check and the views."""
from team_core import VERIFY, is_verdict, ROOT, lines_of, load, messages_of, over, records, replied, HUB, finished, cancelled, there
from team_depth import depth_of
import hashlib
import json
from team_settings import config, landed_form
from team_short import shorten


def waits_for(card, cards=None):
    """The tasks of --passes-after that are not Done yet: the card may start, and cannot be closed before them."""
    by = {c["task"]: c for c in (cards if cards is not None else records("card"))}
    early = [n for n in card.get("needs") or [] if n != "none"] if (config().get("work") or {}).get("needs_from") == "review" else []   # begun on reported code: closed after it
    return [t for t in [*(card.get("passes_after") or []), *early] if not finished(by.get(t, {}))]


def list_hash(task):
    path = ROOT / f"acceptance/{task}.json"
    points = sorted((c["id"], c["text"]) + ((f"moved to {c['moved']['to']}",) if c.get("moved") else ()) for c in (load(path)["criteria"] if path.exists() else []))   # a moved point is a change of the list
    return hashlib.sha256(json.dumps(points).encode()).hexdigest()[:16]


def amendments(task):
    """The amendments of one task's list: lines of the product manager's own journal, the only role that amends."""
    return [e for e in lines_of(ROOT / "journal/product-manager.jsonl") if e.get("event") == "amend" and e.get("task") == task and e.get("role") == "product-manager"]


def list_fault(card):
    """A text when the acceptance list of a started card is not the list it was frozen with, nor one an amendment gave it."""
    if not card.get("frozen") or card.get("status") == "Specified":
        return ""
    now_hash = list_hash(card["task"])
    if now_hash == card["frozen"] or any(e.get("hash") == now_hash for e in amendments(card["task"])):
        return ""
    return (f"the acceptance list of task {card['task']} is not the list it started with, and no amendment of the product manager gave it this text "
            f"(team.py criterion product-manager {card['task']} --id <point> --text \"...\" --amend --reason \"...\")")


def docs_checked(card, given=None, messages=None):
    """A text when the documents of a closed task have no check by a role that did not write them."""
    task, reviewer = card["task"], card.get("reviewer")
    path = ROOT / f"docs/{task}.json"
    writers = {e.get("by") for e in (load(path).get("files", {}) if path.exists() else {}).values()}
    may = {reviewer} | ({"product-manager"} if depth_of(card) == "light" else set())
    seen = ROOT / f"docchecks/{task}.json"
    found = [load(seen).get("by")] if seen.exists() else []
    found += [m["from"] for m in list(records("message") if messages is None else messages) + ([given] if given and given.get("type") == "handover" else []) if m.get("task") == task and m["type"] == "handover" and m.get("result") == "done" and (m.get("refs") or {}).get("doc")]
    ok = [r for r in found if r in may and (r not in writers or r == "product-manager" and depth_of(card) == "light")]
    return "" if ok else (f"the documents of task {task} are not checked by a role that did not write them: team.py docs-check {reviewer or '<the reviewer>'} {task} "
                          "--evidence \"<every sentence that says something was run or works is backed by the verdict>\"")


def own_review(old, new):
    """True when this change makes one role the builder and the reviewer of a card, whichever of the two it names, or gives the review to the builder."""
    if new["held_by"] != HUB and new.get("step") == VERIFY and new["held_by"] == builder_of(new) and (not old or (old["held_by"], old.get("step")) != (new["held_by"], VERIFY)):
        return True
    pair = lambda c: (c.get("reviewer"), c["held_by"] if c["held_by"] != HUB and str(c.get("step", ""))[:1] in ("1", "2", "3") else builder_of(c))
    return bool(new.get("reviewer")) and new.get("status") != "Specified" and not over(new) and len(set(pair(new))) == 1 and (not old or old.get("status") == "Specified" or pair(old) != pair(new))


DOC_RULES = 2   # a documents record first written by this version: an updated document counts once its commit is merged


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


def same(one, two):
    """True when two commit ids name one commit: one may be the short form of the other, when both are hexadecimal."""
    from team_roles import HEX
    return bool(one and two) and (one == two or bool(HEX.fullmatch(one) and HEX.fullmatch(two)) and (one.lower().startswith(two.lower()) or two.lower().startswith(one.lower())))


def verdicts(task, messages=None):
    """The verdicts of a task: the hand-overs of the card's reviewer with PASS or NOT PASS. A message of another type or
    of another role is no verdict, whatever result it names."""
    path = ROOT / f"tasks/{task}.json"
    reviewer = load(path).get("reviewer") if path.exists() else None
    return [m for m in thread(task, messages) if is_verdict(m, reviewer)]


def builder_of(card):
    """The builder of a card: stored when work starts. A card started before that was stored: the last role the
    coordinator gave it to for building, as the coordinator's own journal says."""
    if card.get("builder"):
        return card["builder"]
    return given_to().get(card["task"])


GIVEN = [None, {}]   # the lines of the coordinator's journal as they were read, and the index made of them


def given_to():
    """{task: the last role the coordinator gave it to for building}. Made once for the journal as it is, however many cards ask."""
    from team_core import lines_of
    lines = lines_of(ROOT / f"journal/{HUB}.jsonl")
    if GIVEN[0] is not lines:
        GIVEN[:] = [lines, {e.get("task"): e["held_by"] for e in lines if e["event"] == "card" and str(e.get("step", ""))[:1] in ("1", "2", "3")
                            and e.get("held_by") not in (None, HUB) and e.get("status") == "In progress"}]
    return GIVEN[1]


def moved_to(point):
    """The task where a point that left its list is checked now ("" for a point that did not leave, or whose new task is
    cancelled or no longer holds it: then it is an open item of its own list again)."""
    task = ""
    while point.get("moved"):
        task, there = point["moved"]["to"], ROOT / f"tasks/{point['moved']['to']}.json"
        point = next((p for p in list_of(task)["criteria"] if p["id"] == point["moved"]["id"]), None)
        if point is None or not there.exists() or cancelled(load(there)):
            return ""
    return task


def counted(task):
    """The points of a list that are checked in this task: all but those that moved to another one. Every question whether a list is passed asks here."""
    return [p for p in list_of(task)["criteria"] if not moved_to(p)]


def moved_points(task):
    """The points that left this list and are checked elsewhere, in words: "A2 moved to task 07"."""
    return [f"{p['id']} moved to task {moved_to(p)}" for p in list_of(task)["criteria"] if moved_to(p)]


def points_from(cards, task):
    """The points of other tasks that are checked in this one now: (task, point)."""
    held = {c["task"] for c in cards}
    return [(r["task"], p["id"]) for r in records("acceptance") if r["task"] in held and r["task"] != task for p in r["criteria"] if p.get("moved") and moved_to(p) == task]


def verified(task):
    """The one commit every acceptance point of the task passes on, or None."""
    points = counted(task)
    commits = {p.get("commit") for p in points}
    return next(iter(commits)) if points and all(p["passes"] for p in points) and len(commits) == 1 else None


def thread(task, messages=None):
    """The messages of one task in the order they were written."""
    found = messages_of(task) if messages is None else [m for m in messages if m["task"] == task]
    return sorted(found, key=lambda m: (m.get("seq", 0), m["id"]))


def unread_tests(task):
    """A text when the tests that the reviewer wrote for its last PASS were not read by the builder yet, or a question of the builder about them is open."""
    given = [m for m in thread(task) if m.get("own_tests")]
    seen = verdicts(task)
    if not given or not seen or seen[-1]["id"] != given[-1]["id"]:
        return ""
    asked = next((m for m in thread(task) if m["type"] == "assign" and m["refs"].get("for") == "read-tests" and m["refs"].get("cites") == given[-1]["id"]), None)
    if not asked or not there(f"acks/{asked['id']}--{asked['to']}.json"):
        return f"its builder has not read the tests the reviewer wrote: team.py ack {asked['to'] if asked else '<the builder>'} {asked['id'] if asked else '<the assign>'}"
    replies = replied(thread(task))
    left = [m["id"] for m in thread(task) if m["from"] == asked["to"] and m.get("needs_reply") and m.get("seq", 0) > asked.get("seq", 0) and m["id"] not in replies]
    return f"question {left[0]} of its builder on those tests has no answer" if left else ""


def reported(task, builder):
    """The commit the builder named last on this task, or a later one of a PASS that adds the reviewer's own tests to it; or None."""
    named = [m for m in thread(task) if (m["from"] == builder or m.get("own_tests")) and m.get("refs", {}).get("commit")]
    return named[-1]["refs"]["commit"] if named else None


def head_of(pr, messages):
    """The head commit of a pull request as the newest report or verdict names it, or None."""
    named = [m for m in messages if str(m.get("refs", {}).get("pr")) == str(pr) and m["refs"].get("commit")]
    return max(named, key=lambda m: (m["id"][:16], m.get("seq", 0), m["id"]))["refs"]["commit"] if named else None


def merge_runs(card):
    """The runs of a check that the merge role recorded for this task after its last PASS and before the merge, in order, and the NO of a second review of the
    same commit. A run that was no result is none; a record of an earlier version does not say after which message it was made, and is no evidence."""
    from team_checks import REVIEW, checks_of
    from team_roles import merge_role
    seen = verdicts(card["task"])
    if not seen or seen[-1]["result"] != "PASS" or any((ROOT / "landed").glob(f"{card['task']}--*.json")):
        return []
    on = seen[-1].get("refs", {}).get("commit") or verified(card["task"])
    runs = [r for r in checks_of(card["task"]) if (same(r["commit"], on) if r.get("command") == REVIEW else r["by"] == merge_role()) and r["result"] != "void" and "seq" in r and r["seq"] >= seen[-1].get("seq", 0)]
    return sorted(runs, key=lambda r: (r["seq"], r["at"]))


def merge_fails(card):
    """The failed runs among them for this task alone: a run for several tasks does not say which of them failed."""
    return [r for r in merge_runs(card) if r["result"] == "fail" and not r.get("tasks")]


def merge_fail(card):
    """The run that failed, when no run of the merge role passed after it, or the NO of a second review, which no run takes back. None otherwise."""
    runs = [r for r in merge_runs(card) if r["result"] == "pass" or not r.get("tasks")]
    return next((r for r in runs if r["command"] == "review"), None) or (runs[-1] if runs and runs[-1]["result"] == "fail" else None)


def batch_fail(card):
    """The newest run of the merge role, when it failed for several tasks together: it is split before anything returns."""
    runs = merge_runs(card)
    return runs[-1] if runs and runs[-1]["result"] == "fail" and runs[-1].get("tasks") else None


def returned(card):
    """What brought the card back after its last verdict: (the number of the message it came after, the reason in words), or None.
    A NOT PASS, a failed check of the merge role, or a report that names another commit than the PASS."""
    task, seen = card["task"], verdicts(card["task"])
    if not seen or any((ROOT / "landed").glob(f"{task}--*.json")):
        return None
    last, fail = seen[-1], merge_fail(card)
    if last["result"] == "NOT PASS":
        return last["seq"], f"{last['id']} says NOT PASS"
    if fail:
        return fail["seq"], (f"{fail['by']} looked at the same commit {fail['commit']} after the PASS and says no" if fail["command"] == "review" else f"the merge check failed for this task after the PASS ({fail['command']}, commit {fail['commit']})")
    on = last.get("refs", {}).get("commit") or verified(task)
    moved = [m for m in thread(task) if m["type"] in ("handover", "info") and m["from"] in (builder_of(card), HUB) and m.get("seq", 0) > last.get("seq", 0)
             and m.get("refs", {}).get("commit") and on and not same(m["refs"]["commit"], on)]
    return (moved[0]["seq"] - 1, f"{moved[0]['id']} names commit {moved[0]['refs']['commit']} and the PASS stands on {on}") if moved else None


def stale_pass(task):
    """Why the PASS of a task no longer counts: its pull request moved to another commit afterwards. None when it counts."""
    if any((ROOT / "landed").glob(f"{task}--*.json")):   # merged once: what is reported later belongs to another pull request
        return None
    messages = list(records("message"))
    seen = verdicts(task, messages)
    card = load(ROOT / f"tasks/{task}.json")
    if merge_fail(card):
        return f"Task {task} cannot be merged: {returned(card)[1]}. It goes back to its builder; a new commit is reported and reviewed first"
    pr = (seen[-1]["refs"].get("pr") if seen else None) or card.get("pr")
    head, commit = head_of(pr, messages) if pr else reported(task, builder_of(card)), verified(task)
    if head and commit and not same(head, commit):
        return (f"Task {task} cannot be merged: {'pull request ' + str(pr) if pr else 'its builder'} moved to commit {head} after the PASS on {commit}. The reviewer "
                f"checks the difference and verifies the points on {head}")
    return None


LIST_RULES = 3   # a list that carries this mark is checked, called final and read before the assign; a list of an earlier version is taken as it reads
POINT_RULES = 4  # a list first written by this version carries this mark: each point names its check, and a report names the list it was built to


def needs_check(point):
    """The one place that says which points name a check and what is expected: every point that is not a step of a person."""
    return point.get("level") != "person"


def list_of(task):
    path = ROOT / f"acceptance/{task}.json"
    return load(path) if path.exists() else {"task": task, "criteria": []}


def points_lack(task):
    """A text when a point of the list cannot be checked as it is written: the first such point and the command that completes it."""
    record = list_of(task)
    for c in record["criteria"] if record.get("rules", 0) >= POINT_RULES else []:
        lack = [w for w, k in (("what to run or look at (--check)", "check"), ("what that shows when the point holds (--expect)", "expect")) if not c.get(k)]
        if needs_check(c) and lack:
            return (f"point {c['id']} does not say {' nor '.join(lack)}: team.py criterion product-manager {task} --id {c['id']} --text \"...\" "
                    "--check \"<what to run or look at>\" --expect \"<what it shows>\" (a step that only a person can do: --level person)")
    return ""


def checker_for(card):
    """A role that may check the list of this card: not the one that wrote its last change."""
    from team_core import HUB
    by = list_of(card["task"]).get("by")
    return HUB if by != HUB else card.get("reviewer") or "<reviewer>"


def list_records(task, kind=None):
    """The records of the checks, of the word "final" and of the reviewer's reading of one task's acceptance list, oldest first."""
    folder = ROOT / "listchecks"
    found = [load(p) for p in sorted(folder.glob(f"{task}--*.json"))] if folder.is_dir() else []
    return sorted((r for r in found if r.get("task") == task and kind in (None, r.get("kind"))), key=lambda r: r.get("time", ""))


def start_rules(card):
    """The mark a card gets when it starts: 5 when the check, the final word and the reading of its list are evidence of that start, else 4.
    A card of an earlier version has 3 or 2 for the same. From 4 on faults are planted by the tool and probes are answered (team_depth.PROVEN)."""
    from team_depth import applies
    path = f"acceptance/{card['task']}.json"
    return 5 if there(path) and load(f"{ROOT}/{path}").get("rules", 0) >= LIST_RULES and applies(card, "list") else 4


def listed(mark):
    """True when the list was evidence of the start of a card with this mark."""
    return mark in (3, 5)


def ask_traits(card):
    """What the command that calls a list final carries beside the task: the traits, while they are asked for and not named yet."""
    from team_depth import applies
    return "" if list_of(card["task"]).get("traits") is not None or card.get("kind") == "documents" or not applies(card, "probes") else " --traits \"<the traits, or none: why>\""


def list_lacks(card, text=None):
    """What the acceptance list of a card lacks before the assign: a check that passed, the word "final" and the reading
    by the card's reviewer, each for the text as it reads now (`text`: the hash of another text, for a card that has started).
    Any change of the text changes its hash, so it clears all three. Empty for a depth without this duty and for a list of an earlier version."""
    task = card["task"]
    if text is None and not listed(start_rules(card)):
        return []
    if text is None and points_lack(task):
        return ["a list whose every point can be checked: " + points_lack(task)]
    now_hash, checks = text or list_hash(task), list_records(task, "check")
    mine = [r for r in checks if r.get("hash") == now_hash]
    said = lambda r: f"{r.get('result')} on {r.get('time')}, by {r.get('by')}: {shorten(str(r.get('evidence', '')), 160)}"
    lacks = [] if mine else ["a check of its acceptance list as it reads now (" + (f"the last check, {said(checks[-1])}, was of an earlier text; " if checks else "")
                             + f"team.py list-check {checker_for(card)} {task} --result pass|fail --evidence \"...\")"]
    if mine and mine[-1].get("result") != "pass":
        lacks = [f"a check of its acceptance list that passed (the last check of the present text: {said(mine[-1])}; correct the list, then check it again)"]
    lacks += [] if any(r.get("hash") == now_hash for r in list_records(task, "final")) else [f"the word that its acceptance list is final (team.py list-final product-manager {task}{ask_traits(card)})"]
    reviewer = card.get("reviewer")
    from team_roles import kind_of   # a started card may have gone to another reviewer since: what counts is that a reviewer read the list before the start
    read = {r.get("by") for r in list_records(task, "read") if r.get("hash") == now_hash}
    if reviewer and not (reviewer in read or text is not None and any(kind_of(r) == "reviewer" and r != builder_of(card) for r in read)):
        lacks.append(f"the reading of its acceptance list by its reviewer (team.py list-read {reviewer} {task})")
    return lacks


def list_steps(card):
    """[(role, what it lacks)] for every step that the list of a card still needs before the start, in their order: to write, to correct and to call
    it final is the product manager's, the check is of a role that did not write it, the reading is the reviewer's."""
    from team_roles import settle_role
    if not (ROOT / f"acceptance/{card['task']}.json").exists():
        return [(settle_role(), f"an acceptance list (team.py criterion {settle_role()} {card['task']} --id A1 --text ... --check ... --expect ...); then it is checked by another role, called final, and read by the reviewer")]
    return [(checker_for(card) if x.startswith("a check of its acceptance list as it reads now") else card["reviewer"] if x.startswith("the reading") else settle_role(), x) for x in list_lacks(card)]


def run_lack(card, move, given=None):
    """The run of the project's checks a hand-over stands on, where the project names the command (checks.quick, checks.full):
    the builder's report on a commit needs the quick check of that commit, recorded by the builder; a PASS needs one
    recorded pass of the full check on the tree of its commit, by any role, once. A text when it is missing; a project
    that names no command is asked for nothing. Where the full check is made once for all passed work (checks.full_at = train), a PASS stands
    on the quick check, and the merge on a full run of the merged tree; a card with a run of its own (own_full) keeps both."""
    from team_checks import checks_of, tree_of, whole
    from team_depth import applies, own_full
    checks = config().get("checks") or {}
    if not applies(card, "full_check"):   # the depth table of the project takes the duty away (depth.<depth>.full_check = no)
        return ""
    task, commit = card["task"], ((given or {}).get("refs") or {}).get("commit")
    runs = [r for r in checks_of(task) if r["result"] == "pass"]
    if move == "report" and checks.get("quick") and commit:
        who = card.get("builder") or (given or {}).get("from")
        if not any(r["by"] == who and r.get("command") == "quick" and same(r["commit"], commit) for r in runs):
            return (f"the quick check of task {task} on commit {commit} is not recorded. Run it (../state/checks.sh quick), then: "
                    f"team.py checked {who} {task} --commit {commit} --result pass --command quick --minutes <N> --run \"<the facts it printed>\"")
    if move == "pass" and not own_full(card):
        commit = commit or verified(task)
        if checks.get("quick") and commit and not any(tree_of(commit) and r.get("tree") == tree_of(commit) or same(r["commit"], commit) for r in runs):
            return (f"no pass of a check is recorded for task {task} on commit {commit}. The full check comes at the merge (setting checks.full_at = train); the PASS stands on the quick one: "
                    f"../../state/checks.sh quick in a copy of that commit, then: team.py checked <role> {task} --commit {commit} --result pass --command quick --minutes <N> --run \"<the facts it printed>\"")
    elif move == "pass" and checks.get("full") and (commit or verified(task)):
        commit = commit or verified(task)
        tree = tree_of(commit)
        if not any(whole(r) and (tree and r.get("tree") == tree or same(r["commit"], commit)) for r in runs):
            return (f"no pass of the full check is recorded for task {task} on commit {commit}. One run for each tree, by one role: team.py checked --show {task} says whether "
                    f"it ran; if not, run it in a copy of that commit (team.py copy <role> {task} --commit {commit}, there ../../state/checks.sh full) and record it: team.py checked <role> {task} --commit {commit} --result pass --command full --minutes <N> --run \"<the facts it printed>\""
                    + (". One full run for all joined work in its place: setting checks.full_at = train" + (f", and depth.{depth_of(card)}.own_full = no" if applies(card, "own_full") else "") + ", the coordinator's to set"))
    if move == "close" and not checks.get("full") and checks.get("quick") and (given or {}).get("root") and commit:   # no full check: the joined commit stands on the quick one
        tree = tree_of(commit, given["root"])
        if not any(tree and r.get("tree") == tree or same(r["commit"], commit) for r in runs):
            return (f"no pass of the quick check is recorded on what was merged, {commit}. The project names no full check, so the quick one says whether the joined work holds: ../../state/checks.sh quick in a copy of it, "
                    f"then: team.py checked <merger> {task}[,<the other tasks>] --commit {commit} --result pass --command quick --minutes <N> --run \"<the facts it printed>\"")
    if move == "close" and checks.get("full") and commit and (given or {}).get("verdict"):
        root = (given or {}).get("root")
        merged, verdict = tree_of(commit, root), tree_of(given["verdict"], root)
        full = lambda name, tree: any(whole(r) and (tree and r.get("tree") == tree or same(r["commit"], name)) for r in runs)
        stood = full(given["verdict"], verdict)   # what the PASS stands on is read from the records, never from where the setting puts the full check at this moment
        if not full(commit, merged) and not (stood and (merged == verdict or not (merged and verdict))):
            return (f"no pass of the full check is recorded on what was merged, {commit}" + (". " if not stood else f": it holds another tree than the commit of the PASS ({given['verdict']}), because the base moved. ") +
                    f"It is run before the branch moves (team.py candidate <merger>). Run it once for every task of this merge (../state/checks.sh full --for merge) and record it: team.py checked <merger> {task}[,<the other tasks>] --commit {commit} "
                    "--result pass --command full --minutes <N> --run \"<the facts it printed>\"")
    return ""
