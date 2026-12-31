"""How much a builder has: its cards in build and in review, the small cards beside the main one, and whether there is room
for one more. The limits are settings (schedule_build, schedule_small, schedule_review)."""
import os

from team_check import ACTIVE
from team_core import emit, HUB, PICKUP, REPORT, ROOT, SETTLE, WROTE, records, there


READ = []   # the cards of this moment, with the time of their folder and the count of this run's writes


def cards_now():
    """Every card, read once for all who only look at them, until one is written. Who changes a card takes it from card_of."""
    mark = (str(ROOT), os.stat(f"{ROOT}/tasks").st_mtime_ns if there("tasks") else 0, len(WROTE))
    if not READ or READ[0] != mark:
        READ[:] = [mark, list(records("card"))]
    return READ[1]



def load_of(builder, cards):
    """Its cards in build and in review. A card outside the owner's limit takes no place in either: the owner wants other work now, and nobody goes on with that one."""
    from team_evid import builder_of
    from team_settings import limit_tasks
    only = limit_tasks(cards)
    mine = [c for c in cards if c["status"] in ACTIVE and (builder_of(c) or c["held_by"]) == builder and (not only or c["task"] in only)]
    build = [c["task"] for c in mine if c["step"] in (PICKUP, REPORT, SETTLE) or c["step"].startswith("1")]
    return build, [c["task"] for c in mine if c["task"] not in build]


def is_small(card):
    """A small card: depth light and a size, in lines, under the setting small_size. It is counted beside the main card."""
    import re
    from team_depth import depth_of
    from team_settings import setting
    lines = re.match(r"\s*(\d+)", str(card.get("size") or ""))
    return depth_of(card) == "light" and bool(lines) and int(lines.group(1)) < setting("small_size")


def builds(builder, cards):
    """What a builder has in build, as (main cards, small cards): each kind has its own limit (schedule_build, schedule_small)."""
    by, build = {c["task"]: c for c in cards}, load_of(builder, cards)[0]
    return [t for t in build if not is_small(by[t])], [t for t in build if is_small(by[t])]


def under_way(cards):
    """The started tasks that count against the limit: work that is not Done and that the team can go on with. One that the owner's word
    or a block holds (team_owner.hold), or whose close waits for another task (--passes-after), takes no place; nor does a small
    card, which has its own limit (schedule_small)."""
    from team_core import over
    from team_evid import waits_for
    from team_owner import hold, waiting
    memo = {}
    begun = [c for c in cards if c["status"] != "Specified" and not over(c) and not is_small(c)]
    tasks, roles, _ = waiting(cards) if begun else ((), (), ())
    return [c for c in begun if not any(hold(c, memo)) and c["task"] not in tasks and c["held_by"] not in roles and not waits_for(c, cards)]


def open_lack(cards):
    """Why no new task starts at all now, or "": as many are under way as the setting work.open_max allows, two for each builder where
    it names no number. A team that starts more than it finishes has much work open and nothing done."""
    from team_roles import builders, lanes
    from team_settings import work
    now = under_way(cards)
    most = work("open_max", 2 * len({b for lane in lanes(cards) for b in builders(lane)} | {c["builder"] for c in now if c.get("builder")}))   # a builder at work counts, recorded as a role or not
    return "" if not now or len(now) < most else (f"{len(now)} tasks are started and not Done, and the limit is {most} (work.open_max): finish these first: {', '.join(c['task'] for c in now[:8])}"
                                                   f"{' ...' if len(now) > 8 else ''}. To start it all the same: team.py decide {HUB} --task NN ..., then add --decision D<n> to the start")


def room_lack(builder, card, cards):
    """Why this builder cannot take this card now, or "": its main cards against schedule_build, its small cards against
    schedule_small, its cards in review against schedule_review."""
    from team_settings import limit
    main, small = builds(builder, cards)
    review = load_of(builder, cards)[1]
    mine, name = (small, "small") if is_small(card) else (main, "build")
    fewer = [n for n in emit("at-most", builder) if n]   # a role that is often certain and wrong gets less to do (team_sure)
    if len(mine) >= min([limit(name), *fewer]) or len(review) >= limit("review"):
        return (f"{builder} has {len(main)} in build, {len(small)} small beside and {len(review)} in review "
                f"(limits: schedule_build {limit('build')}, schedule_small {limit('small')}, schedule_review {limit('review')}{'; it is often certain and wrong, so it gets ' + str(min(fewer)) + ' at a time' if fewer else ''})")
    return ""
