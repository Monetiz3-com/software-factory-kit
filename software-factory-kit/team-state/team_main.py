"""The way to the main branch: what is owed to it now, what stops it, and the words for it. One answer (`way`), and everything that speaks
of that branch reads it here and nothing else: the cycle and what is due, the list of what waits for a person, the page, the brief of the
coordinator, "goal not met", the guard and the doctor. While something stops it, nobody prints a push. The printed push names the very commit
of the development branch that was judged, the newest one on which the full check passed, so what is joined later or was never checked does not slip in. Nothing here writes a record."""
from collections import namedtuple

from team_checks import checks_of, whole
from team_core import HUB, ROOT, emit, finished, load, records
from team_gate import READ, landed, not_known, record_it
from team_hist import baseline
from team_life import REFRESH, SELECT
from team_joined import BACK, KEPT, NEVER, UNKNOWN, UNSURE, branch_names, branch_tip, now_missing
from team_land import git, repository
from team_owner import hold, holds_of, owner_questions
from team_place import main_stops
from team_reach import unreachable
from team_roles import by_hand, main_reader, merge_role
from team_settings import landed_form, limit_tasks, main_name, settings

# tasks: finished work that is owed to the main branch now; doubt: finished work of which nobody can tell whether it is there; stops: [(kind, why)],
# the kind one of: off, run, ahead, and the kinds of team_owner.hold; free: the owner gave the word for every task at the start; hand: a person moves the branch;
# at: the judged commit; back: how many later commits of the development branch stay back, for no full check passed on them (-1: a pull request would bring such a commit)
Way = namedtuple("Way", "tasks doubt stops free hand at back")


def merges(dev):
    """The merge records, the folder read once for all tasks: the tasks whose merge into the development branch is recorded, and for each task the
    record that names the commit its full check ran on (team_effect.merged_as says the same of one task)."""
    joined, ran = set(), {}
    for path in sorted((ROOT / "landed").glob("*.json")) if (ROOT / "landed").is_dir() else []:
        r = load(path)
        if r.get("for", "code") == "code" and r.get("branch") == dev and not r.get("gone"):
            joined.add(r["task"])
        if r.get("run_on") and not path.name.endswith("--documents.json"):
            ran.setdefault(r["task"], r)
    return joined, ran


def way():
    """The one answer. Work that the development branch does not hold is owed nowhere, whoever took it out; work that is to stay off and is still
    there, a stop of any task that the branch would bring along, and a main branch that holds what the development branch lacks stop the way for all: the branch moves as a whole."""
    cards, dev, main, only = list(records("card")), branch_names()[0], main_name(), limit_tasks()
    free = settings().get("main_after", "release") == "task"
    if dev == main:
        return Way([], [], [], free, by_hand(), "", 0)
    states, (joined, ran), unsure = {c["task"]: state for c, _, state, *_ in now_missing()}, merges(dev), not_known(main)
    there = lambda task: states.get(task) in (None, UNSURE)
    bound = [c for c in cards if (c["task"] in joined or free and finished(c)) and not landed(c["task"], main)]   # free: also work that an earlier version closed without a merge record
    before = {t for t in (c["task"] for c in bound if c["task"] not in joined) if (baseline(t) or {}).get("stage") in (REFRESH, SELECT)}   # an earlier version merged them, and nobody can record that by the rules of today: they are settled in one command (team_earlier)
    tasks = [c["task"] for c in bound if finished(c) and there(c["task"]) and c["task"] not in unsure and c["task"] not in before and (not only or c["task"] in only)]
    doubt, root = sorted(c["task"] for c in bound if finished(c) and (c["task"] in unsure or c["task"] in before)), repository(None)
    at = root and git(root, "rev-parse", "--verify", "-q", branch_tip(root) + "^{commit}") or ""
    stops, memo, said = [("off", f"task {t} is to stay off {dev}, and {dev} still holds it. A task of its own takes it out first") for t in states if states[t] == KEPT and not landed(t, main)], {}, {}
    if not tasks and not stops:
        return Way([], doubt, [], free, by_hand(), at, 0)
    asked = {q["task"]: q["id"] for q in owner_questions() if holds_of(q) == "task"}   # the gate asks for work that is under way; here a finished task is on its last way
    for card in bound:
        if card["task"] in joined and there(card["task"]):
            for kind, why, _ in ([h for h in hold(card, memo) if h[0] != "limit"] or [("question", f"question {asked[card['task']]} on it waits for the owner's answer", "") for _ in [0] if card["task"] in asked])[:1]:
                said.setdefault(why, (kind, f"task {card['task']} does not move now: {why}"))   # what holds the whole team is one reason
    stops += said.values()
    stops += [("run", why) for why in main_stops({c["task"]: ran[c["task"]] for c in bound if c["task"] in ran and there(c["task"])}).values()]
    stops += ahead(root, at, dev, main)
    if stops or not at or not tasks:
        return Way(tasks, doubt, stops, free, by_hand(), at, 0)
    good, back = checked(root, at, main)
    if not by_hand():   # a pull request brings the newest commit, and the code host checks it: what is missing is said beside it
        return Way(tasks, doubt, stops, free, False, at, 0 if good == at else -1)
    held = [t for t in tasks if good and (not back or brings(root, good, t, dev))]
    if not held:   # asked for the newest commit, and once for all tasks
        stops = [("run", f"no commit of {dev} that holds {counted(tasks)} has a full check that passed, so none is offered for {main}. {merge_role()} runs it once on the newest one, {at[:12]}: "
                         f"team.py copy {merge_role()} {tasks[0]} --commit {at} --for check, there ../../state/checks.sh full --for merge, and its record: "
                         f"team.py checked {merge_role()} {','.join(tasks[:20])} --commit {at} --command full, with the facts it prints")]
    return Way(held or tasks, doubt, stops, free, True, good or at, back if good else 0)


def checked(root, at, main):
    """(the newest commit of the development branch on whose files the full check passed, how many commits came after it); ("", 0) where there is none.
    A project that names no full check stands on its quick one, and one that names no check is asked for nothing. The last run on the same files counts."""
    names = settings().get("checks") or {}
    if not names.get("full") and not names.get("quick"):
        return at, 0
    last = {}
    for r in sorted((r for r in checks_of() if r["result"] != "void" and (whole(r) or not names.get("full"))), key=lambda r: r.get("at") or 0):
        last.update({key: r["result"] for key in (r.get("tree"), r["commit"][:12]) if key})
    there = git(root, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{main}^{{commit}}")
    commits = [line.split() for line in (git(root, "log", "--first-parent", "--format=%H %T", at, *(["--not", there] if there else [])) or "").splitlines()]
    n, good = next(((i, c) for i, (c, tree) in enumerate(commits) if last.get(tree, last.get(c[:12])) == "pass"), (0, ""))
    return (good, n) if good and (not there or git(root, "merge-base", "--is-ancestor", there, good) is not None) else ("", 0)


def brings(root, commit, task, dev):
    """True when this commit holds the merge of the task."""
    path = ROOT / f"landed/{task}--{dev.replace('/', '_')}.json"
    return path.exists() and git(root, "merge-base", "--is-ancestor", load(path)["commit"], commit) is not None


def ahead(root, at, dev, main):
    """Where a person pushes: what the main branch holds and the judged commit lacks. Git refuses such a push."""
    tip = git(root, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{main}^{{commit}}") if by_hand() and at else None
    more = (git(root, "log", "--format=%h %s", tip, "--not", at) or "").splitlines() if tip else []
    return [("ahead", f"{main} holds {len(more)} commit{'' if len(more) == 1 else 's'} that {dev} lacks (the newest: {more[0][:60]}), so git would refuse the push. "
             f"A task of its own brings {main} into {dev} first: its builder merges origin/{main} into its branch, and it is checked and joined as every task")] if more else []


def push(at):
    dev, main = branch_names()[0], main_name()
    return f"git fetch origin && git push origin {at[:12] or 'origin/' + dev}:refs/heads/{main}"


def recorded():
    """How the move gets its record. The tool reads the main branch from git by itself; only where it cannot (no server, or
    a state folder that is a clone of something else), somebody types the record."""
    server = lambda folder: git(folder, "remote", "get-url", "origin")
    return f"(the next save of the {main_reader()} records it)" if server(str(ROOT)) and server(str(ROOT)) == server(repository(None) or str(ROOT)) else \
        f". Then record each task in the chat of the {HUB}: {landed_form(HUB, branch=main_name())}"


def first(stops):
    return stops[0][1] + (f" (and {len(stops) - 1} more reason{'s' if len(stops) > 2 else ''})" if len(stops) > 1 else "")


def text(found, owner=False):
    """What to do for the work that is owed now, or what it waits for. `owner`: said to the owner, else to an agent."""
    dev, main = branch_names()[0], main_name()
    if found.stops:
        return f"not now, wait: {first(found.stops)}"
    if found.hand and not found.tasks:
        return "the owner does it by hand, and nothing waits for it now"
    if found.hand:
        return f"{'type' if owner else 'the owner does it by hand and types'} in the code folder: {push(found.at)} {recorded()}" + (
            f". The full check passed on that commit; {found.back} later one{'' if found.back == 1 else 's'} of {dev} stay{'s' if found.back == 1 else ''} back until it passed there too" if found.back else "")
    return (f"{merge_role()} opens the pull request from {dev} into {main} on the code host and merges it there" + ("" if found.free else ", when the owner has said yes")
            + ("" if not found.back else f". No full check passed on its newest commit {found.at[:12]}: the checks of the code host are green first")
            + f". Then {merge_role()} records each task: {landed_form(merge_role(), branch=main)}")


def counted(tasks):
    return f"{len(tasks)} task{'' if len(tasks) == 1 else 's'} ({', '.join(tasks[:8])}{' and more' if len(tasks) > 8 else ''})"


def person_calls():
    """What the owner has to do for it, for the list of what waits for a person; [] where the merge role does it by the word given at the start."""
    found, main = way(), main_name()
    if not found.tasks and not found.stops or found.free and not found.hand:
        return []
    say = f"wait with the branch {main}: {first(found.stops)}" if found.stops else \
        f"bring the finished work to the branch {main}, which only you change, {counted(found.tasks)}: {text(found, True)}" if found.hand else \
        f"say when the finished work goes to the branch {main}, which changes only with your word: {counted(found.tasks)} {'is' if len(found.tasks) == 1 else 'are'} not there yet"
    return [("release", HUB, say, "", "none", "none")]


def acts():
    """What the coordinator owes for it where every done task goes there: a doubt that git leaves, a run that is missing, and the merge itself where no person has to make it."""
    found, main = way(), main_name()
    if not found.free:
        return []
    unsure = sorted(set(found.doubt) & not_known(main))
    out = [f"for the done tasks {unsure[:8]} git cannot tell whether {main} holds them. {record_it()}"] if unsure else []
    out += [why for kind, why in found.stops if kind == "run"][:8]
    if found.tasks and not found.stops and not found.hand:
        out.append(f"tasks {found.tasks[:8]} are done but not on {main}, and this project sends every done task there: {text(found)}. "
                   f"If the code host wants the owner's approval first, record the question (team.py owner {HUB} --ask ... --task NN) and ask here")
    return [("main", one) for one in out]


def goal_lacks(cards, clip):
    """What the finished work of the project lacks on its two branches, in words, for the goal."""
    found, states, done = way(), {c["task"]: state for c, _, state, *_ in now_missing()}, {c["task"] for c in cards if finished(c)}
    dev, main = branch_names()[0], main_name()
    lost = [t for t in states if t in done and states[t] in (NEVER, BACK, UNKNOWN)]
    kept = [t for t in states if t in done and states[t] == KEPT]
    far = [part for part, _ in unreachable(cards)]
    return [text for found_ in emit("goal-lacks", cards) for text in found_] + ([f"no user can reach what tasks {clip(far, 8)} built"] if far else []) + ([f"tasks {clip(found.tasks, 8)} are not on {main}"] if found.free and found.tasks else []) + ([f"git cannot tell whether {main} holds tasks {clip(found.doubt, 8)}"] if found.free and found.doubt else []) + \
        ([f"{dev} does not hold tasks {clip(lost, 8)}, and nobody decided that"] if lost else []) + ([f"{dev} still holds tasks {clip(kept, 8)}, which are to stay off it"] if kept else [])


def read_line(there):
    """How many tasks of the main branch were found there by the tool, and when."""
    found = [r["time"] for r in there if r.get("checked") == READ]
    return f" {len(found)} of them read from git, last at {max(found)}." if found else ""


def delivery_line(cards, page=False):
    """One sentence that says what the three numbers of delivery mean for this project: done, merged, on the main branch."""
    found, name = way(), main_name()
    there = [r for r in (landed(c["task"], name) for c in cards) if r]
    unsure, n = sorted(not_known(name)), len(found.tasks)
    seen = f" On {name}: {len(there)}.{read_line(there)}" if read_line(there) else ""
    if unsure:
        seen += f" The delivery of {len(unsure)} task{'' if len(unsure) == 1 else 's'} is not known ({', '.join(unsure[:8])}{' and more' if len(unsure) > 8 else ''}): git cannot tell. " + (f"The {HUB} records it." if page else f"{record_it()}.")
    how = "" if not n and not found.stops else " What to do stands in the list of what waits for a person." if page and (found.hand or not found.free) else "" if page else f" {text(found)[:1].upper()}{text(found)[1:]}."
    return (f"Every done task goes to {name}: {n} task{' is' if n == 1 else 's are'} owed a merge into {name}." if found.free else
            f"The branch {name} changes only with the owner's approval: {n} task{' waits' if n == 1 else 's wait'} for it.") + how + seen


def guard_text():
    """What the guard says to a role that tries to push to the main branch."""
    return f"How finished work gets there: {text(way())}"


def doctor_lines(out):
    found = way()
    if found.tasks or found.stops:
        out("NOTE", f"the branch {main_name()}" + (f", for which {counted(found.tasks)} {'waits' if len(found.tasks) == 1 else 'wait'}" if found.tasks else "") + f": {text(found)}")
