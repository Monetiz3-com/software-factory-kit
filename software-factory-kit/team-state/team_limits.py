"""The five limits of a plan and its model, computed from numbers alone: this module reads no record and writes none (team_deadline gives it the numbers).
A project cannot end sooner than the largest of five times: the lists that somebody has to write, the work divided by the hands, the longest row of tasks that need each other, the longest single
task near that row, and the runs that need a place on a computer. The model plays the rest of the project many times: each task draws its hours from what the finished tasks of this project took. The same
draw belongs to the same task in every variant, so two variants differ by what was changed and not by luck. The hours are a model and no promise.

A world is {"tasks": {id: task}, "hands": {(kind, lane): count}, "hours": {"list"|"build"|"review"|"close": [measured hours]}, "run": hours of runs for one task, "places": count}.
A task is {"phase": where it stands, "spent": hours there already, "listed": bool, "lane": text, "links": [(task, how)], "after": [tasks], "deep": bool}; how: done, review, build or face."""
import heapq
from random import Random

PHASES = ("list", "build", "review", "run", "close")
RUNS, HELD = 60, 80   # the runs of the model; in how many of 100 the time has to be met, or the project is behind
AIM = 90             # in how many of 100 a set of changes has to meet it
FACE = .2            # assumed: an interface stands after a fifth of the build of its task
HELP = {"build": 4, "review": 3}   # hours after which a task is shared, where the project names no others


def middle(xs, part=.5):
    """The value below which this part of the numbers lies."""
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(part * len(xs)))] if xs else 0.0


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def left(task, phase, hours):
    """The hours of this phase that are still to come, when the phase takes so many."""
    here = PHASES.index(task["phase"])
    at = PHASES.index(phase)
    if at < here or phase == "list" and task["listed"]:
        return 0.0
    return max(hours - task["spent"], hours * .1) if at == here else hours


def rows(world):
    """The longest row of tasks that need each other, by the middle hours: (its hours, its tasks, {task: the longest row that goes through it})."""
    tasks, usual = world["tasks"], {p: middle(world["hours"].get(p, [])) for p in PHASES}
    alone = {t: sum(left(x, p, usual[p]) for p in ("build", "review", "close")) + (0 if PHASES.index(x["phase"]) > 3 else world["run"]) for t, x in tasks.items()}
    gap = {"done": 1.0, "review": (usual["build"] + usual["review"]) / (sum(usual[p] for p in ("build", "review", "close")) or 1), "build": usual["build"] / (sum(usual[p] for p in ("build", "review", "close")) or 1)}
    lead = lambda n, how: alone[n] * gap.get(how, FACE * gap["build"])   # what of the lower task has to pass before the upper one starts
    before = {t: [(n, how) for n, how in x["links"] if n in tasks] for t, x in tasks.items()}
    after = {t: [] for t in tasks}
    for t, found in before.items():
        for n, how in found:
            after[n].append((t, how))
    waits, todo, order = {t: len(before[t]) for t in tasks}, sorted(t for t in tasks if not before[t]), []
    while todo:
        t = todo.pop()
        order.append(t)
        for u, _ in after[t]:
            waits[u] -= 1
            if not waits[u]:
                todo.append(u)
    start, from_ = {}, {}
    for t in order:
        start[t], from_[t] = max(((start[n] + lead(n, how), n) for n, how in before[t]), default=(0.0, None))
    rest = {}
    for t in reversed(order):
        rest[t] = max([alone[t], *(lead(t, how) + rest[u] for u, how in after[t] if u in rest)])
    through = {t: start[t] + rest[t] for t in order}
    if not order:
        return 0.0, [], {}
    end = max(order, key=lambda t: (start[t] + alone[t], t))
    path, t = [], end
    while t is not None:
        path.append(t)
        t = from_[t]
    return start[end] + alone[end], path[::-1], through


def limits(world):
    """The five times in hours, the largest first: [(name, hours, facts)]."""
    tasks, hours, hands = world["tasks"], world["hours"], world["hands"]
    bare = [t for t, x in tasks.items() if not x["listed"] and x["phase"] in ("list", "build")]
    lists = len(bare) * mean(hours["list"]) / max(1, hands.get(("writer", ""), 1))
    work, queue = {}, {}
    for x in tasks.values():
        for who, phase in ((lane_of(world, x), "build"), (("reviewer", ""), "review")):
            if PHASES.index(x["phase"]) <= PHASES.index(phase):
                queue.setdefault(who, []).append((x, phase))
    for who, found in queue.items():   # where nobody waits for a hand, one hand more shortens nothing: then a task takes its usual hours, and its long ones are the limit of the long tasks
        usual = mean if len(found) > hands.get(who, 0) else middle
        work[who] = sum(left(x, phase, usual(hours[phase])) for x, phase in found)
    worst = max(work, key=lambda k: (work[k] / max(1, hands.get(k, 0)), k), default=("builder", ""))
    row, path, through = rows(world)
    near = [t for t in through if through[t] >= .75 * row]
    longest = max((left(tasks[t], p, max(middle(hours[p], max(.9, 1 - 1 / (len(near) + 1))), tasks[t]["spent"] * 1.1 if tasks[t]["phase"] == p else 0)) + (tasks[t]["spent"] if tasks[t]["phase"] == p else 0), t, p) for t in near for p in ("build", "review")) if near else (0.0, "", "build")
    runs = sum(1 for x in tasks.values() if PHASES.index(x["phase"]) <= 3) * world["run"] / max(1, world["places"])
    out = [("lists", lists, {"bare": len(bare), "each": mean(hours["list"]), "writers": hands.get(("writer", ""), 1)}),
           ("hands", work.get(worst, 0) / max(1, hands.get(worst, 0)), {"who": worst, "work": work.get(worst, 0), "chats": hands.get(worst, 0)}),
           ("chain", row, {"path": path}), ("long tasks", longest[0], {"task": longest[1], "phase": longest[2], "near": len(near)}), ("computer", runs, {"each": world["run"], "places": world["places"]})]
    return sorted(out, key=lambda x: -x[1])


def lane_of(world, task):
    """The hands that build this task: those of its lane, or every builder where its lane has none."""
    own = ("builder", task["lane"])
    return own if world["hands"].get(own) else max((k for k in world["hands"] if k[0] == "builder"), key=lambda k: (world["hands"][k], k), default=own)


def changed(world, change):
    """The world after this set of changes: {"lists": writers more, "links": [(task, need)] that start on an interface, "proof": hours a review gets shorter for the tasks named, "hands": {(kind, lane): more}, "computer": places more}."""
    hands = dict(world["hands"])
    hands["writer", ""] = hands.get(("writer", ""), 1) + change.get("lists", 0)
    for who, more in (change.get("hands") or {}).items():
        hands[who] = hands.get(who, 0) + more
    loose = set(change.get("links") or [])
    tasks = {t: {**x, "links": [(n, "face" if (t, n) in loose else how) for n, how in x["links"]], "after": [*x["after"], *(n for n, _ in x["links"] if (t, n) in loose)]} for t, x in world["tasks"].items()} if loose else world["tasks"]
    return {**world, "hands": hands, "tasks": tasks, "places": world["places"] + change.get("computer", 0), "help": world.get("help") if change.get("long tasks") else None, "light": change.get("proof") or 0}


def play(world, number, behind):
    """One run of the model: the hours until the last task is done."""
    tasks, hours, free, drawn = world["tasks"], world["hours"], {**world["hands"], ("place", ""): max(1, world["places"])}, {}
    for t in tasks:
        luck = Random(f"{number} {t}")
        drawn[t] = {p: luck.choice(hours[p]) if hours.get(p) else 0.0 for p in ("list", "build", "review", "close")}
        drawn[t]["run"] = world["run"]
        if world.get("light") and tasks[t].get("deep"):
            drawn[t]["review"] = max(drawn[t]["review"] - world["light"], drawn[t]["review"] * .2)
    who = {t: {"list": ("writer", ""), "build": lane_of(world, x), "review": ("reviewer", ""), "run": ("place", "")} for t, x in tasks.items()}
    for kind in {k for x in who.values() for k in x.values()}:
        free[kind] = max(1, free.get(kind, 0))
    waiting, events, seq, past, at, last = {k: [] for k in free}, [], 0, {t: set() for t in tasks}, {}, 0.0
    upper, closes = {}, {}
    for t, x in tasks.items():
        for n, _ in x["links"]:
            upper.setdefault(n, []).append(t)
        for n in x["after"]:
            closes.setdefault(n, []).append(t)

    def push(time, what, t, phase):
        nonlocal seq
        seq += 1
        heapq.heappush(events, (time, seq, what, t, phase))

    def reached(n, how):
        return n not in tasks or how in past[n]

    def offer(t, now):
        """The next phase of this task, when nothing keeps it."""
        nonlocal seq
        x = tasks[t]
        phase = next((p for p in PHASES if p not in past[t]), None)
        if phase is None or (t, phase) in at or phase == "build" and not all(reached(n, how) for n, how in x["links"]) or phase == "close" and not all(reached(n, "done") for n in x["after"]):
            return
        at[t, phase] = now
        if phase == "close":
            return push(now + left(x, phase, drawn[t][phase]), "end", t, phase)
        seq += 1
        heapq.heappush(waiting[who[t][phase]], (0 if x["phase"] == phase and x["spent"] else 1, -behind.get(t, 0), seq, t, phase))

    def give(kind, now):
        while free[kind] > 0 and waiting[kind]:
            *_, t, phase = heapq.heappop(waiting[kind])
            free[kind] -= 1
            takes, limit = left(tasks[t], phase, drawn[t][phase]), (world.get("help") or {}).get(phase)
            if phase == "build":
                push(now + FACE * takes, "face", t, phase)
            if limit and takes > limit:
                push(now + limit, "long", t, (phase, takes - limit))
            else:
                push(now + takes, "end", t, phase)

    for t, x in tasks.items():
        past[t] |= set(PHASES[:PHASES.index(x["phase"])]) | ({"list"} if x["listed"] else set())
        if PHASES.index(x["phase"]) > 1:
            past[t].add("face")
    for t in sorted(tasks):
        offer(t, 0.0)
    for kind in waiting:
        give(kind, 0.0)
    while events:
        now, _, what, t, phase = heapq.heappop(events)
        if what == "face":
            past[t].add("face")
            for u in upper.get(t, []):
                offer(u, now)
        elif what == "long":
            phase, rest = phase
            kind = next((k for k in sorted(free) if k[0] == who[t][phase][0] and free[k] > 0), None)
            if kind:   # another pair of hands of the same kind takes half of what is left, whatever its lane
                free[kind] -= 1
                push(now + rest / 2, "back", t, kind)
                push(now + rest / 2, "end", t, phase)
            elif rest > 1:
                push(now + 1, "long", t, (phase, rest - 1))
            else:
                push(now + rest, "end", t, phase)
        elif what == "back":
            free[phase] += 1
        else:
            past[t].add(phase)
            if phase == "close":
                past[t].add("done")
                last = max(last, now)
            for u in [t, *upper.get(t, []), *(closes.get(t, []) if phase == "close" else [])]:
                offer(u, now)
            if phase != "close":
                free[who[t][phase]] += 1
        for kind in waiting:
            give(kind, now)
    return last


def weight(world):
    """{task: how many wait behind it}: the order in which hands take the work, as the tool gives it."""
    after = {}
    for t, x in world["tasks"].items():
        for n, _ in x["links"]:
            after.setdefault(n, []).append(t)
    out = {}
    for t in world["tasks"]:
        seen, todo = set(), list(after.get(t, []))
        while todo:
            u = todo.pop()
            if u not in seen:
                seen.add(u)
                todo += after.get(u, [])
        out[t] = len(seen)
    return out


def model(world, change=None, runs=RUNS):
    """The hours until the end in each run, the shortest first."""
    there = changed(world, change or {})
    behind = world.get("behind") or weight(world)
    return sorted(play(there, n, behind) for n in range(runs))


def met(ends, within):
    """In how many of 100 runs the work ends within so many hours."""
    return round(100 * sum(1 for e in ends if e <= within) / len(ends)) if ends else 0


def steps(world, change, lever):
    """The next larger change by this lever, or None when it has no more to give."""
    now = changed(world, change)
    if lever == "lists":
        bare = any(not x["listed"] for x in world["tasks"].values())
        return {**change, "lists": change.get("lists", 0) + 1} if bare and change.get("lists", 0) < 6 else None
    if lever == "long tasks":
        return {**change, lever: True} if world.get("help") and not change.get(lever) else None
    if lever == "links":
        had, path = list(change.get("links") or []), rows(now)[1]
        on = [(u, t) for t, u in zip(path, path[1:]) if (u, t) not in had and ("done" in dict(now["tasks"][u]["links"]).get(t, ""))]
        first = sorted(on, key=lambda x: (x not in world.get("order_only", ()), x))[:max(1, len(had))]   # those that nobody gave a reason for come first
        return {**change, "links": had + first} if first else None
    if lever == "proof":
        return {**change, "proof": world["lighter"]} if world.get("lighter") and not change.get("proof") and any(x.get("deep") for x in world["tasks"].values()) else None
    if lever == "hands":
        had, who = dict(change.get("hands") or {}), next(facts["who"] for name, _, facts in limits(now) if name == "hands")
        if sum(had.values()) >= 12:
            return None
        had[who] = had.get(who, 0) + 1
        return {**change, "hands": had}
    return {**change, "computer": change.get("computer", 0) + 1} if world["run"] and change.get("computer", 0) < 6 else None


LEVERS = ("lists", "long tasks", "links", "proof", "hands", "computer")   # the order in which they are tried: the ones that cost least first
PATIENCE = 3   # a lever is left when so many steps in a row shorten nothing


def smaller(change, lever):
    """The same set with one step less of this lever, or None."""
    had = change.get(lever)
    if not had:
        return None
    if lever == "hands":
        who = max(had, key=lambda k: (had[k], k))
        had = {k: n - (k == who) for k, n in had.items() if n - (k == who)}
    elif lever == "links":
        had = had[:-1]
    else:
        had = had - 1 if type(had) is int else None
    return {k: v for k, v in {**change, lever: had}.items() if v}


def search(world, within, runs=RUNS):
    """The smallest set of changes that meets the time in AIM of 100 runs, the levers in their order: (the set, its runs, whether it is met). Scope is no lever: only the owner moves it."""
    best, ends = {}, model(world, {}, runs)
    score = lambda found: (met(found, within), -sum(found))
    for lever in LEVERS:
        trial, idle = best, 0
        while met(ends, within) < AIM and idle < PATIENCE:
            trial = steps(world, trial, lever)
            if trial is None:
                break
            got = model(world, trial, runs)
            if score(got) > score(ends) and (met(got, within) > met(ends, within) or sum(got) < .995 * sum(ends)):
                best, ends, idle = trial, got, 0
            else:
                idle += 1
    if met(ends, within) >= AIM:   # what was taken on the way and is not needed at the end goes again, the dearest first
        for lever in reversed(LEVERS):
            while less := smaller(best, lever):
                got = model(world, less, runs)
                if met(got, within) < AIM:
                    break
                best, ends = less, got
            else:
                if best.get(lever):
                    got = model(world, {k: v for k, v in best.items() if k != lever}, runs)
                    if met(got, within) >= AIM:
                        best, ends = {k: v for k, v in best.items() if k != lever}, got
    return best, ends, met(ends, within) >= AIM
