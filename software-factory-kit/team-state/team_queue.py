"""The order of work and what waits, read from the cards when it is asked and stored nowhere: how many tasks stand behind
each card, the order of a lane, the card that starts next, why each other one waits; the rows of unbegun work, the roles
that run dry and the cards that hold others back."""
from team_agent import able, seen_now
from team_check import card_index, holds_up, holds_up_text, open_needs
from team_core import HUB, STEPS, ago, emit, on, records, over, typed
from team_load import builds
from team_roles import builders, folder_command, kind_of, lanes, usual_model
from team_start import WHOLE_WORK, builder_lack, memo_of, wait_reason
from team_rest import ordered, paused, resting
from team_settings import config, limit
from team_short import shorten


def circles(cards):
    """{task: why} for every card that never starts because of a circle of needs: it needs itself, is in the circle, or waits behind it."""
    from team_check import order
    left, by_id = order(cards)[1], {c["task"]: c for c in cards}
    out = {t: "it needs itself: the product manager takes that need off the card" for t, c in by_id.items() if t in c.get("needs", [])}
    for t in left:
        ring = [n for n in by_id[t].get("needs", []) if n in left and n != t]
        out.setdefault(t, f"it is in a circle of needs, or waits behind one (it needs {', '.join(ring)}, which needs it back, directly or through others): "
                          "the product manager takes one need out of the circle")
    return out


def over_limit(cards=None):
    """[(builder, its cards in build of one kind, the limit of that kind)] for every builder that has more main cards in
    build than schedule_build allows, or more small cards than schedule_small."""
    cards = list(records("card")) if cards is None else cards
    who = sorted({b for lane in lanes(cards) for b in builders(lane)})
    return [(b, mine, limit(name)) for b in who for mine, name in zip(builds(b, cards), ("build", "small")) if len(mine) > limit(name)]


def lane_order(lane, cards, behind=None):
    """The cards of a lane in the order they start: the pinned order of the coordinator first (setting schedule_order.<lane>),
    then the card with the longest chain of open tasks behind it, then the plan."""
    from team_check import order
    pinned = [t.strip() for t in str((config().get("schedule_order") or {}).get(str(lane or ""), "")).split(",") if t.strip()]
    by_id = {c["task"]: c for c in cards}
    plan = [by_id[t] for t in order(cards)[0] + order(cards)[1] if t not in pinned and str(by_id[t].get("lane") or "") == str(lane or "")]   # the cards of a circle come last: they are shown with the reason
    return sorted([by_id[t] for t in pinned if t in by_id and str(by_id[t].get("lane") or "") == str(lane or "")] + by_chain(cards, plan, behind), key=lambda c: not c.get("urgent"))


def lane_words(lane):
    return f"the lane {lane}" if lane else "a place for tasks without a lane"


def builder_for(lane, cards):
    """The command that gives this lane a builder: the one that holds a card of it already (after an upgrade no lane is recorded yet), else one
    that holds no card of another lane and whose own lane has no task left, else a new one beside the others."""
    roles, at = config().get("roles") or {}, {}
    for c in cards:
        if not over(c):
            for r in {c.get("builder"), c.get("held_by")} - {None}:
                at.setdefault(r, set()).add(str(c.get("lane") or ""))
    have = [r for r in sorted({*roles, *at}) if kind_of(r) == "builder"]
    left = {str(c.get("lane") or "") for c in cards if not over(c)}
    idle = [r for r in have if str((roles.get(r) or {}).get("lane") or "") not in left and at.get(r, {lane}) == {lane}]
    free = next(iter(sorted(idle, key=lambda r: r not in at)), None)
    name = free or next(f"builder-{n}" for n in range(1, 1000) if f"builder-{n}" not in roles)
    from team_roles import codex_role
    model = (roles.get(free or (have or [""])[0]) or {}).get("model") or ((roles.get(HUB) or {}).get("model") if codex_role() else usual_model(name))
    arg = typed(model) if model else '"${CODEX_MODEL:?set an available model}"'
    return f"team.py role {HUB} --name {name} --model {arg} --lane {typed(lane)}" + ("" if free else f"; then its folder and its chat: {folder_command(name)}")


def lanes_without(cards):
    """[(lane, its tasks that have not started, the command that helps)] for every lane that no builder has. Said by the import, by
    doctor and, once a task waits for nothing else, as a duty of the coordinator."""
    found = [(lane, [c["task"] for c in cards if c["status"] == "Specified" and str(c.get("lane") or "") == lane]) for lane in lanes(cards) if not builders(lane)]
    return [(lane, tasks, builder_for(lane, cards)) for lane, tasks in found if tasks]


def lane_notes(cards):
    return [f"no builder has {lane_words(lane)} (task {', '.join(tasks[:8])}{' ...' if len(tasks) > 8 else ''}): none of its tasks ever starts. {do}" for lane, tasks, do in lanes_without(cards)]


def next_up(cards=None):
    """For each lane: (lane, builders, the card that starts next and for whom, [(card, kind, why it waits)])."""
    cards = list(records("card")) if cards is None else cards
    index, out, ring, memo = card_index(cards), [], circles(cards), memo_of(cards)
    seen = seen_now(cards, [])
    behind = chain_behind(cards)[0]
    for lane in lanes(cards):
        named, first, waits = builders(lane), None, []
        who = [b for b in named if able(b, seen)]   # one that rests is none either, and a role whose chat never wrote a record is no free builder
        for card in lane_order(lane, cards, behind):
            if card["status"] != "Specified":
                continue
            why = ("circle", ring[card["task"]]) if card["task"] in ring and not paused() else wait_reason(card, cards, index, memo)
            if why:
                waits.append((card, *why))
            elif first is None and [b for b in who if not builder_lack(b, card, cards)]:
                first = (card, next(b for b in who if not builder_lack(b, card, cards)))
            elif set(named) & set(resting()) and not who:
                at_rest = {r: v for r, v in resting().items() if r in named}
                waits.append((card, "rest", f"the {HUB if all(map(ordered, at_rest.values())) else 'owner'} put {', '.join(sorted(at_rest))} to rest, and nobody else has {lane_words(lane)}"))
            elif named and not who:
                waits.append((card, "limit", f"{named[0]} has not started: its chat has recorded no status yet ({folder_command(named[0])} makes its folder)"))
            elif not who:
                waits.append((card, "lane", f"no builder has {lane_words(lane)}, so no task of it ever starts. {builder_for(lane, cards)}"))
            elif first is None:
                waits.append((card, *builder_lack(who[0], card, cards)))
            else:
                waits.append((card, "limit", f"task {first[0]['task']} starts first in this lane"))
        out.append((lane, who, first, waits))
    return out


def giving(card, cards, seen, but=()):
    """[(builder, the command)] that gives this ready card to somebody now, or nothing when nobody can take it. The start itself is refused by
    the same function (builder_lack), so no line asks for a start that the tool then refuses: a builder that has to read the project first is
    sent there. Asked by what the coordinator owes and by the line for work that stands still. `but`: builders that got another card already."""
    fit = [b for b in builders(card.get("lane")) or sorted(r for r in {*(config().get("roles") or {}), *seen["status"]} if kind_of(r) == "builder") if able(b, seen) and b not in but]
    lacks = {b: builder_lack(b, card, cards) for b in fit}
    free = next((b for b in fit if not lacks[b]), None)
    if free:
        return [(free, f"team.py card {HUB} {card['task']} --status \"In progress\" --step \"2 Confirm pickup\" --held-by {free}")]
    return [(b, lacks[b][1]) for b in fit if lacks[b][0] == "read"][:1]


def ready_line(cards=None):
    """ "ready: N (with a final list: M)": the Created cards that nothing keeps from starting but, for N - M of them, the
    acceptance list (its check, the word final, its reading by the reviewer). The difference is the product manager's queue."""
    cards = list(records("card")) if cards is None else cards
    why = reasons(cards).values()
    final, draft = sum(w is None for w in why), sum(bool(w) and w[0] == "list" for w in why)
    return f"ready: {final + draft} (with a final list: {final})" + (f"; {draft} wait only for their acceptance list: its check, the word final, its reading" if draft else "")


def chain_behind(cards):
    """For every open task: how many open tasks need it, directly or through others (behind), and the length of the
    longest chain of needs that starts at it (depth). The order of work follows behind: the plan cannot end sooner than
    its longest chain. Returns (behind, depth, the tasks in the order of their needs). A task in a circle is left out."""
    from team_check import behind, needs_of
    by = {c["task"]: c for c in cards}
    open_ = {t for t, c in by.items() if not over(c)}
    after, waits = {t: [] for t in open_}, {t: 0 for t in open_}
    for c in cards:
        for need in needs_of(c):
            if need in open_ and c["task"] in open_ and need != c["task"]:
                after[need].append(c["task"])
                waits[c["task"]] += 1
    order, todo = [], [t for t in sorted(open_) if not waits[t]]
    while todo:
        t = todo.pop()
        order.append(t)
        for n in after[t]:
            waits[n] -= 1
            if not waits[n]:
                todo.append(n)
    depth, placed = {}, set(order)
    for t in reversed(order):
        depth[t] = 1 + max((depth[n] for n in after[t] if n in placed), default=0)
    return behind(order, after), depth, order


NEAR = 5   # a card with at most so many open tasks before it, one after another, lies near


def with_room(cards):
    """The builders of every lane that can take one more main card."""
    from team_load import builds
    from team_settings import limit
    return sorted({b for lane in lanes(cards) for b in builders(lane) if len(builds(b, cards)[0]) < limit("build")})


def depth_line(cards):
    """How deep the plan is, in three numbers: one line for the plan, the cycle and the page. The longest chain, not the count
    of tasks, says how far the end is; where nothing can start, a further builder changes nothing."""
    from team_check import needs_of
    _, depth, order = chain_behind(cards)
    by, before, placed = {c["task"]: c for c in cards}, {}, set(order)
    for t in order:   # how many open tasks stand before it, one after another
        before[t] = max((before[n] + 1 for n in needs_of(by[t]) if n in placed), default=0)
    created = [t for t in order if by[t]["status"] == "Specified"]
    can, near = sum(not before[t] and not open_needs(by[t], by) for t in created), sum(before[t] <= NEAR for t in created)
    return (f"PLAN ORDER: longest chain {max(depth.values(), default=0)}, {can} can start (no open need), {near} within five steps"
            + ("; builders have room and nothing can start: more builders change nothing" if created and not can and with_room(cards) else ""))


def by_chain(cards, pool, behind=None):
    """The pool in the order of work: what is urgent first; then what is started before what is not, the card with the fewest steps left to Done first; then
    the card with the most open tasks behind it; then the card whose order-only line (--after) is met; then as the plan lists them."""
    behind = chain_behind(cards)[0] if behind is None else behind
    done = {c["task"] for c in cards if over(c)}   # an order, not a need: a cancelled task holds nobody up
    return sorted(pool, key=lambda c: (not c.get("urgent"), -int(c["step"][0]), -behind.get(c["task"], 0), sum(t not in done for t in c.get("after") or [])))


ROW = dict(zip(STEPS, ("assign", "pickup", "report", "settle", "verify", "close", "documents")))   # the short name of the row at each step


def reasons(cards):
    """{task: why it does not start now} for every Created card: asked once for the lines below."""
    memo = memo_of(cards)
    if "why" not in memo:
        index = card_index(cards)
        memo["why"] = {c["task"]: wait_reason(c, cards, index, memo, WHOLE_WORK) for c in cards if c["status"] == "Specified"}
    return dict(memo["why"])


def rows(cards, why=None):
    """The rows of work: [(name, {role: (begun, not begun)})]. The first one is of the cards that wait for their list."""
    from team_life import begun, stage_of
    why, said = reasons(cards) if why is None else why, list(records("message"))
    out = {name: {} for name in ("lists", *ROW.values())}
    out["lists"] = {"": (0, sum(bool(w) and w[0] == "list" for w in why.values()))}
    for c in cards:
        if c["status"] != "Specified" and not over(c) and stage_of(c) in ROW:
            row, on_it = out[ROW[stage_of(c)]], c["held_by"] != HUB and begun(c, said)
            done, left = row.get(c["held_by"], (0, 0))
            row[c["held_by"]] = (done + on_it, left + (not on_it))
    return [(name, per) for name, per in out.items() if sum(map(sum, per.values()))]


def dry(cards, seen=None):
    """The builders and reviewers whose chat has started and that hold no card they have not begun: they stand still after the present one."""
    from team_life import begun, in_work
    seen, said = seen or seen_now(cards, []), list(records("message"))
    full = {c["held_by"] for c in cards if in_work(c) and not begun(c, said)}
    return sorted(r for r in seen["status"] if kind_of(r) in ("builder", "reviewer") and r not in full and able(r, seen))


def held_back(cards, why=None, behind=None):
    """[(tasks behind it, task, kind, what it waits for, since when)] for every open card that cannot go on by itself and
    has cards behind it: it waits for its list, for the owner's answer, for a person, or it is blocked. The largest number first."""
    from team_owner import holding
    why, behind = reasons(cards) if why is None else why, chain_behind(cards)[0] if behind is None else behind
    asked, out = {q["task"]: q for q in holding()}, []
    for c in cards:
        n, reason = behind.get(c["task"], 0), why.get(c["task"]) or ("", "")
        if not n:
            continue
        if c["task"] in asked:
            out.append((n, c["task"], "owner", "the owner's answer", asked[c["task"]].get("time", "")))
        elif c.get("blocked", "none") != "none" and reason[0] in ("", "blocked"):
            out.append((n, c["task"], "blocked", f"what blocks it: {c['blocked']}", c.get("updated", "")))
        elif reason[0] == "files":
            out.append((n, c["task"], "files", f"its files: {reason[1]}", c.get("updated", "")))
        elif reason[0] in ("list", "person"):
            out.append((n, c["task"], reason[0], "its acceptance list" if reason[0] == "list" else f"a person: {c.get('person_step')}", c.get("updated", "")))
    return sorted(out, key=lambda x: (-x[0], x[4], x[1]))


def steps_of(card, cards):
    """The steps that the list of this card still needs, worked out once for all the views of one page."""
    from team_evid import list_steps
    from team_start import memo_of
    memo, key = memo_of(cards), ("steps", card["task"])
    return memo[key] if key in memo else memo.setdefault(key, list_steps(card))


def lists_owed(cards, most=5):
    """{role: its lines} for the acceptance lists that can be brought on now: who writes, corrects, checks, calls final or reads
    the next one (team_evid.list_steps). The most tasks behind first."""
    from team_ahead import fault_hint
    behind, why, late, out = chain_behind(cards)[0], reasons(cards), {}, {}
    for c in by_chain(cards, cards, behind):
        if (why.get(c["task"]) or ("",))[0] == "list" and steps_of(c, cards):
            role, what = steps_of(c, cards)[0]
            what += fault_hint(c) if what.startswith("the reading") else ""
            late.setdefault(role, []).append(f"list of task {c['task']}: it lacks {shorten(what, 400)}" + (f" [chain {behind[c['task']]} behind]" if behind.get(c["task"]) else ""))
    from team_evid import thread
    from team_owner import hold
    from team_stand import faults_lack
    memo = {}
    for c in by_chain(cards, [c for c in cards if c["status"] == "In progress" and c.get("reviewer")], behind):
        if faults_lack(c) and not any(hold(c, memo)) and not any(m.get("attacked") for m in thread(c["task"])):   # what the gate holds, nobody owes
            late.setdefault(c["reviewer"], []).insert(0, faults_lack(c))
    early = {role: lines for found in emit("runway", cards) for role, lines in found.items()}   # the lists of the cards that start soon (team_runway): after those a free card waits for
    for role in [*late, *(r for r in early if r not in late)]:
        lines = late.get(role, [])
        out[role] = lines[:most] + ([f"lists: and {len(lines) - most} more cards wait for theirs (team.py plan --next)"] if len(lines) > most else []) + early.get(role, [])
    return out


def for_persons(cards):
    """(open tasks, those that only a person can bring on: one the owner's word, an answer or a step of a person holds, and all that needs it)."""
    from team_check import needs_of
    from team_owner import hold
    memo, todo = {}, [c for c in cards if not over(c)]
    kept = {c["task"] for c in todo if any(kind in ("limit", "question", "person") for kind, _, _ in hold(c, memo))}
    more = True
    while more:
        more = {c["task"] for c in todo if c["task"] not in kept and kept & set(needs_of(c))}
        kept |= more
    return len(todo), sorted(kept)


def persons_text(cards, most=8):
    open_ones, kept = for_persons(cards)
    return f"Of the {open_ones} open {'one' if open_ones == 1 else 'ones'} the team itself can finish {open_ones - len(kept)}; {len(kept)} wait{'s' if len(kept) == 1 else ''} for a person: {', '.join(kept[:most])}{' ...' if len(kept) > most else ''}." if kept else ""


def row_text(per):
    """builder-1 2+1: two begun and one not begun."""
    who = ", ".join(f"{r} {a}+{b}" for r, (a, b) in sorted(per.items()) if r)
    return f"{sum(map(sum, per.values()))}" + (f" ({who})" if who else "")


def outlook(cards, most=5):
    """The lines ROWS, DRY and HOLDS BACK of the coordinator's brief and cycle."""
    why = reasons(cards)
    lines = rows(cards, why)
    unbegun = {name: sum(b for _, b in per.values()) for name, per in lines}
    longest = max(unbegun, key=lambda n: unbegun[n], default=None)
    out = ["ROWS " + "; ".join(f"{name} {row_text(per)}" + (" <- longest" if name == longest and unbegun[name] else "") for name, per in lines)
           + " (with a role: begun + not begun)"] if lines else []
    idle, ready, draft = dry(cards), sum(w is None for w in why.values()), sum(bool(w) and w[0] == "list" for w in why.values())
    if idle:
        out.append(f"DRY {', '.join(idle)}: nothing waits for them; {ready} cards are ready, {draft} cards lack only a final list")
    out += filter(None, emit("runway-line", cards))
    behind, by_id = chain_behind(cards)[0], {c["task"]: c for c in cards}
    waiting_ones = [c for c in cards if c["status"] == "Specified" and behind.get(c["task"])]   # only a card with tasks behind it can be held up by another
    ups = [(c["task"], holds_up(c, waiting_ones, behind, by_id)) for c in cards if c["task"] in why and why[c["task"]] is None]
    out += [f"IF STARTED, task {t} {holds_up_text(found)}. Start the larger one first" for t, found in sorted((u for u in ups if u[1]), key=lambda u: -u[1][0][0])[:most]]
    held = held_back(cards, why)
    out += [f"HOLDS BACK {n}: task {t} waits for {shorten(what, 160)}" + (f", for {ago(since)}" if ago(since) else "") for n, t, _, what, since in held[:most]]
    return out + ([f"HOLDS BACK: and {len(held) - most} more cards with others behind them (the page lists them)"] if len(held) > most else [])


def starts(card):
    """Said at the start of a card: what waits for its files from now on, where more stands behind that than behind this card."""
    cards = list(records("card"))
    text = holds_up_text(holds_up(card, cards, chain_behind(cards)[0], {c["task"]: c for c in cards}))
    return text and text + "\n"


on("starts", starts)
on("impact", lambda cards: chain_behind(cards)[0])   # asked by the parts below: how many open tasks stand behind each one
