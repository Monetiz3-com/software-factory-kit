"""A card that stands on reported code (setting work.needs_from = review). It starts when the tasks it needs are reported, not when they are merged. So three
things have to be said that a start on merged code does not need: the commit to branch from (stands_on, kept on the card), how many unfinished cards may
stand on each other (work.stack_max), and that a card below went on. The order of the ends is kept elsewhere: a card closes after those it needs (team_evid.waits_for)."""
from team_core import HUB, Refused, finished, on, over, records
from team_depth import needs_face
from team_evid import builder_of, reported, same
from team_settings import setting, work


def early():
    return setting("work").get("needs_from") in ("review", "pass")


def merged(task):
    from team_gate import landed
    from team_joined import branch_names
    return bool(landed(task, branch_names()[0]))


def below(card, by_id):
    """The tasks this card needs whose code is reported and not on the development branch yet: it stands on them."""
    from team_check import in_review, needs_of
    return [n for n in needs_of(card) if n in by_id and not over(by_id[n]) and in_review(by_id[n]) and not merged(n)]


def stack_lack(card, by_id):
    """Stop at the configured depth, including on malformed old dependency cycles."""
    if not early():
        return ""
    most = work("stack_max", 3)
    high, frontier = 1, {card["task"]}
    while frontier and high <= most:
        frontier = {n for task in frontier for n in below(by_id.get(task, card), by_id)}
        if frontier:
            high += 1
    return (f"it would be the {high}th unfinished card on each other (it stands on {', '.join(below(card, by_id))}), and work.stack_max is {most}: it starts when the lowest one is merged" if high > most else "")


def stands_on(card):
    """{task: the commit its builder reported} for a card that starts now; empty when all it needs is merged."""
    by_id = {c["task"]: c for c in records("card")} if early() else {}
    found = {n: reported(n, builder_of(by_id[n])) for n in below(card, by_id)}
    for task, commit in found.items():
        if not commit:
            raise Refused(f"Task {task} has no reported commit for the next builder to use")
    if found:
        from team_land import repository, git
        root = repository(None)
        if root:
            for task, commit in list(found.items()):
                resolved = git(root, "rev-parse", "--verify", commit + "^{commit}")
                if not resolved:
                    raise Refused(f"Fetch the reported commit {commit} of task {task} before starting")
                found[task] = resolved
    return found


def branch_text(card):
    """What the builder has to know of it, for the card's next action and for the start; empty for a card that stands on nothing."""
    on_it = card.get("stands_on") or {}
    return "" if not on_it else "branch from " + ", then join ".join(f"{commit} (task {n}, {'its interface' if n in needs_face(card) else 'reported and not merged'})" for n, commit in on_it.items())


def replacement(record):
    """Deliver a corrected lower head once to each builder that pinned its predecessor."""
    head = (record.get("refs") or {}).get("commit")
    task = record["task"]
    if record.get("type") != "handover" or record.get("result") != "done" or not head:
        return
    for card in records("card"):
        pinned = card.get("stands_on", {}).get(task)
        who = builder_of(card)
        if task not in (card.get("needs") or []) or not who or not pinned or same(pinned, head) or over(card):
            continue
        refs = {"for": "stacked", "below": task, "commit": head}
        if any(m["task"] == card["task"] and all(m.get("refs", {}).get(k) == v for k, v in refs.items()) for m in records("message")):
            continue
        from team_inbox import assign
        assign(record["from"], who, card["task"], f"Task {task} was reported again. Join {head} and check your changes",
               {**refs, "cites": record["id"]})


on("replacement-head", replacement)


def could_start(cards):
    """The Created cards that wait only for tasks whose code is reported already: what the setting would free."""
    from team_check import needs_of
    by_id = {c["task"]: c for c in cards}
    near = lambda c: finished(c) or c["status"] != "Specified" and not over(c) and c["step"][0] in "5678"
    return [c["task"] for c in cards if c["status"] == "Specified" and any(not finished(by_id[n]) for n in needs_of(c) if n in by_id) and all(n in by_id and near(by_id[n]) for n in needs_of(c))]


def advice(cards):
    """The line of the doctor for a project that waits for the merge of each need."""
    found = [] if early() else could_start(cards)
    return (f"{len(found)} Created card{'s wait' if len(found) > 1 else ' waits'} only for code that is reported already and not merged ({', '.join(found[:5])}{' ...' if len(found) > 5 else ''}). "
            f"To start on reported code: team.py setting {HUB} --key work.needs_from --value review. Each card still closes after the tasks it needs") if found else ""


on("stands-on", stands_on)
on("branch-text", branch_text)

