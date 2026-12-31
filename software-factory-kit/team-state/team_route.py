"""The standard next move of a card, said by one function and made by one writer. `next_hop` reads the records and answers
with the move the table allows now, or with why a person must decide. It is asked by the command whose record makes a move
possible (schedule = auto), by any command for a card that waited too long, by team.py route, and by the duties of the
coordinator. It starts no card; a card that becomes Done asks the scheduler for the next ones with the event "schedule"."""
from collections import namedtuple

from team_cards import write_card
from team_check import blockers, card_index
from team_core import KEPT, HUB, ROOT, Refused, dump, emit, load, now, on, over, post, records
from team_inbox import assign
from team_evid import batch_fail, builder_of, merge_fail, same, thread, unread_tests, verdicts, verified, waits_for
from team_papers import docs_checked, docs_merge_lack, docs_missing
from team_depth import depth_of
from team_flow import is_fix, merge_text
from team_life import CLOSE, PICKUP, REFRESH, REPORT, SCHEDULER, SELECT, SETTLE, TABLE, VERIFY, check as life_check, in_work, missing, open_numbers, open_questions, stage_of
from team_roles import merge_role, settle_role
from team_rest import paused
from team_settings import auto, config, landed_form, setting


# move: the move of the table, "" when only the holder changes; card: the card after it; to: who gets it; matter: the for= of
# its assign, "" for none; source: the record the assign follows; text and body: what the assign says.
Hop = namedtuple("Hop", "move card to matter source text body")
# why: one sentence; command: what the coordinator types, "" when another role's record comes next.
Hand = namedtuple("Hand", "why command")
OWN = ("not pass", "fix", "merge fail")   # the moves whose actor in the table is the role that wrote the record: made in every mode
MADE = []   # every move the scheduler made in this run of the tool, as (from, to): a test compares it with the table


def write(role, old, card, given=None, record=False):
    """One move of the table, made by the scheduler inside the command of `role`. `record`: what `role` has just recorded is the move (see the gate, team_plan)."""
    was, to = stage_of(old), stage_of(card)
    if was != to and (was, to) not in TABLE:
        raise Refused(f"The scheduler may not move task {card['task']} from '{was}' to '{to}': the table of moves does not hold it")
    write_card(role, old, card, given=given, by=SCHEDULER, record=record)   # the same check and the same writer as every command
    if was != to:
        MADE.append((was, to))


def next_hop(card, given=None):
    """The standard next move of this card: a Hop, or a Hand with the reason why none is made. `given`: the hand-over that
    the running command is about to write."""
    below = emit("unjudged", card) if stage_of(card) == CLOSE and not KEPT.of("landed", card["task"]) and not merge_fail(card) else []   # a PASS on work that has none
    return stopped(card) or next((Hand(f"it has its PASS and is not merged yet: {why}", "") for kind, why in below if kind == "waits"), None) or standard(card, given)


def no_reviewer(card):
    """Why the reviewer named on a card in work can never do its part, or "": then no record of any role moves the card on."""
    who, task = card.get("reviewer"), card["task"]
    if not who or card.get("status") == "Specified" or over(card):
        return ""
    path = ROOT / f"docs/{task}.json"
    wrote = stage_of(card) == REFRESH and depth_of(card) != "light" and path.exists() and who in {e.get("by") for e in load(path).get("files", {}).values()}
    if wrote and not docs_checked(card):
        return ""
    return f"its reviewer {who} is its builder too" if who == builder_of(card) else f"its reviewer {who} wrote a document of it, and nobody checks its own document" if wrote else ""


def stopped(card):
    """What stops every standard move, whatever the records of the task say."""
    from team_owner import hold
    return next((Hand(why, do) for _, why, do in hold(card)), None)


def standard(card, given=None):
    """The move the records of this task allow. The save asks it too, so what stops a move now (stopped) is no part of it."""
    task, at, builder, reviewer = card["task"], stage_of(card), builder_of(card), card.get("reviewer")
    ways = {REPORT: from_report, SETTLE: from_settle, VERIFY: from_verify, CLOSE: from_close, REFRESH: from_refresh}
    if at not in ways:
        return Hand(f"no record moves a card on from '{at}': it is started, or its builder confirms the pickup", "")
    if not builder or builder == HUB:
        return Hand("no record names its builder", f"team.py card {HUB} {task} --status \"In progress\" --step \"3 Report\" --held-by <builder>")
    if not reviewer:
        return Hand("it names no reviewer", f"team.py card {HUB} {task} --reviewer <reviewer>")
    if no_reviewer(card):
        return Hand(no_reviewer(card), f"Name another one: team.py card {HUB} {task} --reviewer <another role>")
    said = thread(task) + ([{"id": "", "seq": 10 ** 9, "task": task, **given}] if given and given.get("type") == "handover" else [])
    hop = ways[at](card, task, builder, reviewer, said, given)
    if isinstance(hop, Hop):
        if not hop.move and card["held_by"] == hop.to:
            return Hand(f"it is with {hop.to}: {card.get('next', '')}", "")
        lacks = missing(card, hop.move, {**(given or {}), "_by": SCHEDULER}) if hop.move else []
        return Hand(lacks[0], f"Its records: team.py history {task}") if lacks else hop
    return hop


def report_of(said, builder):
    found = [m for m in said if m["type"] == "handover" and m["from"] == builder and m.get("result") in ("done", "")]
    return found[-1] if found else None


def last_verdict(said, reviewer):
    found = [m for m in said if m["type"] == "handover" and m["from"] == reviewer and m.get("result") in ("PASS", "NOT PASS")]
    return found[-1] if found else None


def later(one, two):
    """True when record `one` is there and was written after record `two`, or `two` is not there."""
    return bool(one) and (not two or one.get("seq", 0) > two.get("seq", 0))


def to_review(card, task, reviewer, report, fix):
    """The card goes to its reviewer: with a first report from Settle, with a fix from Report."""
    new = {**card, "status": "In review", "step": VERIFY, "held_by": reviewer,
           "next": "verify the fix: check every answer in --fixed; a new finding is a follow-up" if fix else "verify in a fresh copy and give one verdict"}
    if report.get("adds") == "not checked":   # no repository was at hand for the report: the reviewer has one
        new["next"] += f"; check yourself that it only adds lines to {', '.join(card.get('adds') or [])} (git diff --numstat against the development branch)"
    text = f"Verify the fix of task {task}" if fix else f"Verify task {task} in a fresh copy and give one verdict"
    move = "" if stage_of(card) == VERIFY else "fix" if stage_of(card) == REPORT else "settle"
    return Hop(move, new, reviewer, "verify" if fix else "review", report, f"{text}: {report['subject']}", "")


def from_report(card, task, builder, reviewer, said, given):
    report, verdict = report_of(said, builder), last_verdict(said, reviewer)
    if not later(report, verdict):
        return Hand(f"{builder}, its builder, has not reported" + (" since the verdict" if verdict else ""),
                    f"team.py card {HUB} {task} --held-by {builder} --next \"build and report\"")
    if verdict and verdict["result"] == "NOT PASS":
        return to_review(card, task, reviewer, report, True)
    return Hop("report", {**card, "step": SETTLE, "held_by": HUB, "next": "the report is in: settle its questions, then the review"}, HUB, "", report, "", "")


def from_settle(card, task, builder, reviewer, said, given):
    report, numbers, unanswered = report_of(said, builder), open_numbers(task, builder), open_questions(task, builder)
    if numbers:
        who, asked = settle_role(), report["open_questions"]
        done = f"team.py finish {who} --task {task} --result done --subject \"...\" --well \"...\" --settled \"" + ",".join(f"{n}=<decision>" for n in numbers) + "\""
        listed = "\n".join(f"{n}. {asked[n - 1]}" for n in numbers)
        if who == HUB:
            return Hand(f"its report has {len(numbers)} open questions: " + listed.replace("\n", " "), done)
        return Hop("", {**card, "held_by": who, "next": f"decide every open question, then: {done}"}, who, "settle", report,
                   f"Settle {len(numbers)} open question{'s' if len(numbers) != 1 else ''} of task {task}: {report['subject']}", listed)
    if unanswered:
        return Hand(f"question {unanswered[0]} of {builder} has no reply", f"team.py send {HUB} --to {builder} --type answer --task {task} --reply-to {unanswered[0]} --subject \"...\"")
    if not report:
        return Hand(f"no report of {builder}, its builder, is recorded", f"team.py card {HUB} {task} --step \"3 Report\" --held-by {builder} --owner-said \"...\"")
    return to_review(card, task, reviewer, report, False)


def from_verify(card, task, builder, reviewer, said, given):
    report, verdict = report_of(said, builder), last_verdict(said, reviewer)
    if later(verdict, report) and verdict["result"] == "NOT PASS":
        n = verdict.get("defects")
        return Hop("not pass", {**card, "status": "In progress", "step": REPORT, "held_by": builder, "next": f"fix defects 1..{n} of the verdict, then hand over with --fixed"},
                   builder, "fix", verdict, f"Fix defects 1..{n} of task {task}: {verdict['subject']}", "")
    if later(verdict, report) and not missing(card, "pass", given):
        return Hop("pass", {**card, "status": "In review", "step": CLOSE, "held_by": HUB, "next": "merge the verified commit"}, HUB, "", verdict, "", "")
    if not report:
        return Hand(f"no report of {builder}, its builder, is recorded", "")
    return to_review(card, task, reviewer, report, bool(verdict and verdict["result"] == "NOT PASS"))


def from_close(card, task, builder, reviewer, said, given):
    verdict, who = last_verdict(said, reviewer), merge_role()
    if KEPT.of("landed", task):
        if waits_for(card):
            return Hand(f"it is merged, and closes when task {', '.join(waits_for(card))} is Done (--passes-after)", "")
        if unread_tests(task):
            return Hand(f"it is merged, and closes when this is done: {unread_tests(task)}", "")
        return Hop("close", {**card, "status": "Closed", "step": REFRESH, "held_by": HUB, "next": "every required document is recorded, then the reviewer checks them"}, HUB, "", verdict, "", "")
    fail = merge_fail(card)
    if fail:
        from team_checks import load_text
        return Hop("merge fail", {**card, "status": "In progress", "step": REPORT, "held_by": builder, "next": ("a second review says no" if fail["command"] == "review" else "the merge check failed") + ": repair it, then report the new commit"}, builder, "merge-fix", verdict,
                   (f"{fail['by']} looked at commit {fail['commit']} of task {task} after its PASS and says no: repair it and report the new commit" if fail["command"] == "review" else
                    f"The merge check of task {task} failed: repair it and report the new commit. It ran {fail['command']}, {fail['minutes']} minutes{load_text(fail, ', ')}"), fail.get("body", ""))
    if missing(card, "pass", given):
        return Hand(missing(card, "pass", given)[0], f"team.py send {HUB} --to {reviewer} --type assign --task {task} --subject \"Verify the points of task {task} on one commit\"")
    commit = (verdict.get("refs") or {}).get("commit") or verified(task) or ""
    if who == HUB:
        dev, hosted = config().get("merge", {}).get("dev") or "dev", config().get("host", "unknown") != "local"
        return Hand(f"this project has no merger, so you merge {'its pull request' if hosted else 'its branch'} at commit {commit} into {dev}, with every other passed task on one checked commit: team.py candidate {HUB}. A merge made another way is recorded",
                    landed_form(HUB, task, head=commit))
    return Hop("", {**card, "held_by": who, "next": "merge the verified commit, then record it: team.py landed"}, who, "merge", verdict,
               f"{merge_text(card, commit)}: {verdict['subject']}", "")


def from_refresh(card, task, builder, reviewer, said, given):
    who, last = merge_role(), said[-1] if said else None
    if docs_missing(task):
        return Hand(f"documents are not recorded yet: {', '.join(docs_missing(task))}", "")
    if docs_checked(card, given):
        return Hop("", {**card, "held_by": reviewer, "next": "check the recorded documents (team.py docs-check): then they are merged, and the card becomes Done"}, reviewer, "documents-check", last,
                   f"Check the documents of task {task} against the verdict, then record it: team.py docs-check {reviewer} {task} --evidence \"<what you compared>\"", "")
    if docs_merge_lack(task):
        if who == HUB:
            return Hand(docs_merge_lack(task).split(". The merge")[0], docs_merge_lack(task).split("The merge is recorded: ")[-1])
        return Hop("", {**card, "held_by": who, "next": "merge the documents, then record it: team.py landed ... --for documents"}, who, "documents-merge", last,
                   f"Merge the documents of task {task}, then record it: " + docs_merge_lack(task).split("The merge is recorded: ")[-1], "")
    return Hop("done", {**card, "status": "Done", "step": SELECT, "held_by": HUB, "next": "none"}, HUB, "", last, "", "")


def send_on(role, card, hop):
    """The assign that goes with a hop to a role."""
    source = hop.source or {}
    refs = source.get("refs") or {} if hop.matter in ("review", "verify", "fix", "merge", "merge-fix", "settle") else {}
    assign(role, hop.to, card["task"], hop.text, {**refs, "for": hop.matter, **({"cites": source["id"]} if source else {})}, **({"body": hop.body} if hop.body else {}))
    print(f"Task {card['task']} went to {hop.to} with its assign; the coordinator has a copy." if role != HUB else f"Task {card['task']} went to {hop.to} with its assign.")


def advance(role, card):
    """Make the standard moves of one card, one after the other, until a role holds it or a decision is needed: each is
    written with its assign. Returns (moves made, the Hand that ended it or None)."""
    from team_docs import close_documents
    made = 0
    while True:
        hop = next_hop(card)
        if isinstance(hop, Hand):
            return made, hop
        write(role, card, hop.card)
        card, made, source = hop.card, made + 1, hop.source or {}
        if hop.matter:
            send_on(role, card, hop)
        if hop.move == "close":
            print(f"Task {card['task']} is Closed.")
            close_documents(role, card["task"])
        if hop.move == "done":
            after_done(role, card, source.get("id"))
        if hop.to != HUB or hop.move == "done":
            return made, None


def handed_over(role, card, given):
    """The part of a hand-over that is the role's own: the move its record makes, and the card back with the coordinator (at the
    pickup the builder keeps it and builds). Returns the card as it was written."""
    at, steps, keeps = stage_of(card), [], False
    last = (verdicts(card["task"]) or [None])[-1]
    if at == PICKUP:
        steps, keeps = [REPORT], True
    elif at == REPORT and not is_fix(card, role, last):
        steps = [SETTLE]
    elif at == VERIFY and given["result"] != "NOT PASS" and role != builder_of(card):
        steps = [CLOSE]
    new = {**card, "held_by": role if keeps else HUB, "next": "build, then report with team.py finish" if keeps else f"the standard move after '{card['step']}': team.py route {HUB} {card['task']}"}
    new.update({"step": steps[0]} if steps else {}, **({"status": "In review"} if steps == [CLOSE] else {}))
    write_card(role, card, new, entries=[(life_check(card, new, role, given=given), new)])
    return new


def goes(card, given):
    """Where the tool sends this card once the hand-over is written: its Hop, or None when the coordinator keeps it."""
    hop = next_hop(card, given)
    return hop if isinstance(hop, Hop) and (auto() or hop.move in OWN) else None


def recorded(role, task, *_):
    """A record that is no hand-over (a merge, a document, a check) may end the step of the card: its standard move follows,
    or with schedule = coordinator the card goes back to the coordinator. True when a move was made."""
    path = ROOT / f"tasks/{task}.json"
    card = load(path) if path.exists() else None
    if card is None or not (in_work(card) or stage_of(card) == REFRESH):
        return False
    hop = standard(card)
    if isinstance(hop, Hop) and (auto() or hop.move in OWN) and isinstance(next_hop(card), Hop):
        return advance(role, card)[0] > 0
    merged = stage_of(card) == CLOSE and KEPT.of("landed", task)
    if card["held_by"] != HUB and (isinstance(hop, Hop) or merged):
        write(role, card, {**card, "held_by": HUB, "next": f"the standard move: team.py route {HUB} {task}" if isinstance(hop, Hop) else hop.why})
    if isinstance(hop, Hop) or merged:
        print(f"Task {task} is with the coordinator: " + (f"team.py route {HUB} {task}." if isinstance(hop, Hop) else hop.why + "."))
    return False


def check_failed(role, tasks):
    """A failed check of the merge role: a task that was checked alone goes back to its builder; a run for several says to split it."""
    from team_checks import checks_of
    cards = [load(ROOT / f"tasks/{t}.json") for t in tasks]
    if any(batch_fail(c) for c in cards):
        print(f"This run does not say which task failed, so no card goes back. Split it now: check each of {', '.join(tasks)} alone, the small ones first. The ones that pass are merged; one that fails goes back to its builder.")
    elif len(cards) == 1 and merge_fail(cards[0]):
        recorded(role, tasks[0])
        return
    seen = [r for r in checks_of(tasks[0]) if r.get("command") == "review" and r["by"] == role] if len(cards) == 1 else []
    if seen and KEPT.of("landed", tasks[0]):   # merged: no PASS is left to take away, and the defect stands on the branch
        post(role, HUB, "blocker", tasks[0], f"a second review of task {tasks[0]} says no after its merge", {"commit": seen[-1]["commit"]}, body=seen[-1].get("body", ""),
             need="a task of its own that repairs it, or a decision that it stays as it is")
        print(f"Task {tasks[0]} is merged, so its PASS stays. The coordinator has the defects as a blocker, and a new task repairs them.")
    elif seen:
        print(f"It takes no PASS away: task {tasks[0]} has none that waits for its merge on this commit. Tell the coordinator: team.py send {role} --to {HUB} --type info --task {tasks[0]} --subject \"a second review says no\"")


def with_hub(cards):
    """The cards whose standard move is the coordinator's to make: those it holds, and a closed card whoever holds it."""
    return [c for c in cards if in_work(c) and c["held_by"] == HUB or stage_of(c) == REFRESH]


def late_hops(role):
    """The standard moves of cards that waited with the coordinator longer than the setting wait_limit_minutes: any role's
    run makes them. With schedule = coordinator the tool moves no card by itself: the coordinator is woken for what it owes.
    What needs a decision stays with the coordinator too."""
    from team_speed import minutes
    if not auto():
        return []
    made = []
    for card in [c for c in with_hub(records("card")) if c["held_by"] == HUB and minutes(c.get("updated", "")) > setting("wait_limit_minutes")]:
        try:
            if advance(role, card)[0]:
                made.append(card["task"])
                print(f"LATE HOP task {card['task']}: it waited with the coordinator for more than {setting('wait_limit_minutes')} minutes, so the tool made the routine move from '{stage_of(card)}'.")
        except Refused as why:   # the plan gate holds the card: say so, never hide it
            print(f"NO LATE HOP for task {card['task']}: {str(why).split('. ')[0]}")
    return made


def cmd_route(a):
    """The coordinator makes the standard move of one card, or of every card that waits for it (--all). It starts no card."""
    if a.role != HUB:
        raise Refused("Only the coordinator routes the cards it holds; a hand-over is team.py finish")
    if bool(a.all) + bool(a.task) + bool(a.even) != 1:
        raise Refused(f"Name one task, or --all, or --even: team.py route {HUB} NN | --all | --even [--dry-run]")
    if a.even:
        if paused():
            raise Refused(f"Nothing is moved. {paused()}")
        return print(f"EVENED {len(emit('even', a.role)[0])}")
    cards = [c for c in records("card") if a.all or c["task"] == a.task]
    if a.task and not cards:
        raise Refused(f"There is no card for task {a.task}")
    if a.task and not with_hub(cards):
        raise Refused(f"Task {a.task} is at '{stage_of(cards[0])}' with {cards[0]['held_by']}: route moves the cards that you hold")
    routed, left = 0, []
    for card in with_hub(cards):
        try:
            made, hand = advance(a.role, card)
        except Refused as why:
            made, hand = 0, Hand(str(why).split(". ")[0], f"team.py history {card['task']}")
        routed += made > 0
        left += [f"LEFT {card['task']}: {hand.why}. {hand.command}"] if hand and hand.command else [f"WAITS {card['task']}: {hand.why}."] if hand and not made else []
    print("\n".join([f"ROUTED {routed}"] + left))


def after_done(role, card, cites=None):
    """A card became Done: the dashboard is rebuilt, the cards it unblocks are named in one record, and free builders get their next card."""
    cards = list(records("card"))
    index = card_index(cards)
    freed = [c["task"] for c in cards if c["status"] == "Specified" and card["task"] in c.get("needs", []) and not blockers(c, cards, index)]
    still = [c["task"] for c in cards if c["status"] == "Specified" and card["task"] in c.get("needs", []) and c["task"] not in freed]
    record = {"task": card["task"], "unblocks": freed, "still_waiting": still, "by": role, "time": now()}
    dump(f"unblocked/{card['task']}.json", record)
    print(f"Task {card['task']} is Done. It unblocks: {', '.join(freed) or 'no task'}" + (f"; still waiting for another need: {', '.join(still)}" if still else "") + ".")
    for c in cards:   # a card that was merged and waited for this one (--passes-after) is closed now
        if card["task"] in (c.get("passes_after") or []) and stage_of(c) == CLOSE and KEPT.of("landed", c["task"]):
            recorded(role, c["task"])
    started = [t for tasks in emit("schedule", role, cites) for t in tasks]
    emit("board")
    return freed, started


def moved_head(role, record):
    """A report names another commit than the one a PASS stands on, for the pull request of the card or, with no pull
    request named, for the task itself: the card goes back to its reviewer, who is sent the difference to check."""
    pr, commit = record["refs"].get("pr"), record["refs"].get("commit")
    if not commit or record["type"] not in ("handover", "info"):
        return
    messages = list(records("message"))
    for card in records("card"):
        seen = verdicts(card["task"], messages)
        if not seen or seen[-1]["result"] != "PASS" or seen[-1]["id"] == record["id"] or over(card) \
                or KEPT.of("landed", card["task"]):
            continue
        old = verified(card["task"]) or seen[-1]["refs"].get("commit")
        named = str(seen[-1]["refs"].get("pr") or card.get("pr")) == str(pr) if pr else \
            record["task"] == card["task"] and record["from"] in (builder_of(card), HUB)   # no request named: the builder's own report on the task
        if not named or not old or same(old, commit):
            continue
        if any(m["type"] == "assign" and m["refs"].get("for") == "difference" and m["task"] == card["task"]
               and same(m["refs"].get("commit", ""), commit) for m in messages):
            continue
        what, held = f"Pull request {pr}" if pr else f"Task {card['task']}", stopped(card)
        back = {**card, "step": VERIFY, "held_by": HUB if held else card.get("reviewer"), "next": f"check the difference to {commit} only, verify the points on it, give the verdict"}
        if held:   # the owner's word holds the task: its review opens again with the coordinator, who routes it when the word is gone
            if stage_of(card) == CLOSE:
                write(role, card, back, given={"commit": commit}, record=True)
            print(f"The PASS of task {card['task']} stands on {old}, not on {commit}: it cannot be merged. The new commit goes to its reviewer later: {held.why}.")
            continue
        assign(role, seen[-1]["from"], card["task"],
             f"{what} moved to commit {commit} after your PASS on {old}: check the difference only, and verify the points on {commit}",
             {"for": "difference", "cites": seen[-1]["id"], "commit": commit, **({"pr": str(pr)} if pr else {})})
        print(f"The PASS of task {card['task']} stands on {old}; {seen[-1]['from']} was sent the difference to check. Until then it cannot be merged.")
        if stage_of(card) == CLOSE and card.get("reviewer"):   # the review of that commit is open again: the named return of the table, whoever schedules
            write(role, card, back, given={"commit": commit}, record=True)
            print(f"Task {card['task']} is back at '{VERIFY}' with {card['reviewer']}.")


def fits(old, new):
    """Asked by the save: may the tool have changed only the holder of this card inside the command of a role that does not hold it?
    Yes when that is the standard move from the saved card, or when the card went back to the coordinator with a standard move before it."""
    hop = standard(old)
    return new.get("reviewer") == old.get("reviewer") and (isinstance(hop, Hop) and not hop.move and hop.to == new["held_by"] or new["held_by"] == HUB and isinstance(standard(new), Hop))


on("landed", recorded)
on("tests-read", recorded)
on("docs-recorded", recorded)
on("docs-checked", recorded)
on("check-failed", check_failed)
on("holder-fits", fits)
