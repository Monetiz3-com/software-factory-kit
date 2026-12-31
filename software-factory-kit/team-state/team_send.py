"""The commands that write a hand-over or a message: every check before anything is written, the move the hand-over makes, and
the record."""
from pathlib import Path

from team_ahead import rest_of
from team_arch import pass_problem
from team_core import HUB, ROOT, Refused, card_of, emit, load, now, post, records, send_fault, twice, there
from team_evid import builder_of, counted, reported, retraction, same
from team_flow import followup, handover_rules, subject_check
from team_inbox import assign, cmd_reflect, put_ack, put_status, refs_of
from team_intake import connection_record
from team_life import PICKUP, VERIFY, stage_of
from team_roles import kind_of, role_name
from team_route import advance, goes, handed_over, moved_head
from team_sched import run
from team_settings import tracker


NO_CARD = ("Work that has no task card (the plan, a test plan, a test run, documents of a task you do not hold) is not handed over. "
           "Report it: team.py send <role> --to coordinator --type info --subject \"<what is ready>\" --ref doc=<path> (or --ref pr=<number> --ref commit=<sha>)")
EVIDENCE = {"issues": "A hand-over points to the evidence: add --ref issue_comment=<link> or --ref pr=<number>",
            "none": "A hand-over carries its evidence: add --body-file <file with the filled template>, "
                    "or add --ref note=<id of your note on the task> or --ref pr=<number>"}


def evidence():
    """What a hand-over without evidence is told to add. Without a code host no pull request is named."""
    from team_settings import config
    text = EVIDENCE[tracker()]
    return text.replace("--ref pr=<number>", "--ref commit=<head sha>") if config().get("host") == "local" else text


def handover_check(a, card):
    """Refuse a hand-over that cannot stand, before anything is written."""
    again = a.role == builder_of(card) and a.result == "done" and stage_of(card) == VERIFY and retraction(card)   # its PASS was taken back: the builder may answer that with a new commit
    if card["held_by"] != a.role and not again:
        raise Refused(f"Task {a.task} is held by {card['held_by']}, so {a.role} cannot hand it over. To report other work on it: "
                      f"team.py send {a.role} --to coordinator --type info --task {a.task} --subject \"<what is ready>\" --ref doc=<path> (or --ref pr=<number> --ref commit=<sha>)"
                      + (f". A second reader that found a defect gives the verdict itself, once the coordinator names it the reviewer of the card: team.py card {HUB} {a.task} --reviewer {a.role} --held-by {a.role}" if a.result == "NOT PASS" and stage_of(card) == VERIFY else ""))
    if not a.ref and not getattr(a, "body", None) and not a.settled:   # the decisions are the evidence of a settle
        raise Refused(evidence())
    if a.result in ("PASS", "NOT PASS") and (a.role != card.get("reviewer") or stage_of(card) != VERIFY):
        raise Refused(f"A verdict is the hand-over of the card's reviewer ({card.get('reviewer')}) while the card is at '{VERIFY}'. Task {a.task} is at "
                      f"'{stage_of(card)}', and {a.role} is not asked for a verdict on it. A report is --result done")
    points = counted(a.task)
    failing = [c["id"] for c in points if not c["passes"]]
    if a.result == "PASS" and (failing or not points):
        raise Refused(f"PASS needs every acceptance point verified as passing. Open: {failing or 'no list yet'}")
    commits = {c.get("commit") for c in points}
    if a.result == "PASS" and len(commits) != 1:
        raise Refused(f"PASS needs every point verified on the same commit; the records name {sorted(map(str, commits))}. "
                      "Verify the points again on the last commit")
    if a.result == "PASS" and pass_problem(a.task, next(iter(commits))):
        raise Refused(pass_problem(a.task, next(iter(commits))))
    told = reported(a.task, builder_of(card)) if a.result == "PASS" and not getattr(a, "own_test", None) else None   # with tests of its own the reviewer names a later commit, which own_tests checks
    joined = {}
    if told and not same(told, next(iter(commits))):
        from team_land import repository
        joined, why = next(iter(emit("carried", a.task, told, next(iter(commits)), repository(None))), (None, "nothing here can compare them"))
        if not joined:
            raise Refused(f"PASS is for the commit the builder reported. {builder_of(card)} reported {told}, and the points are verified on {next(iter(commits))}: {why}. "
                          f"Verify the points on {told}, or the builder names the other commit first: team.py send {builder_of(card)} --to {HUB} --type info --task {a.task} "
                          f"--subject \"the branch goes on\" --ref replaces={told[:12]} --ref commit={next(iter(commits))[:12]}")
        a.reported_as = joined["reported"]
    return {**handover_rules(a, card), **({"joined": joined} if joined else {})}


def cmd_finish(a):
    """Finish a step in one command: the reflection and the hand-over together. A refusal names everything that is missing, not only what came first."""
    if a.task == "none":
        raise Refused(NO_CARD)
    card = card_of(a.task)
    try:
        finish(a, card)
    except Refused as why:
        raise Refused(rest_of(a, card, str(why)))


def finish(a, card):
    a.step = card["step"]
    from team_programs import marks   # a guard of this computer, like a forbidden command: no evidence of a move, and not looked at again at the save
    running = marks(a.role)
    if running:
        raise Refused(f"Task {a.task} is not handed over while a program you started with run-bg still runs: "
                      + "; ".join(f"program {m['pid']}, {age} minutes: {m['command']}" for m, age in running)
                      + f". Stop what you started: team.py programs {a.role} --stop-mine. Then hand over again")
    permitted(a)
    if a.body_file:   # the text of the report or the verdict travels with the hand-over; team.py history prints it
        if a.body or not Path(a.body_file).is_file():
            raise Refused(f"Give the text once, as --body or as --body-file, and the file must exist: {a.body_file}")
        a.body = Path(a.body_file).read_text(encoding="utf-8", errors="replace")
    a.type = "handover"
    subject_check(a)
    first = twice("message", {"from": a.role, "to": HUB, "type": "handover", "task": a.task, "subject": a.subject, "body": a.body, "refs": refs_of(a.ref), "result": a.result})
    if first:
        raise Refused(f"This hand-over is recorded already, a moment ago: {first}. It is not written twice")
    if a.role != HUB or a.settled:
        handover_check(a, card)   # every check first: a refused hand-over leaves no reflection behind
    elif not a.ref and not a.body:
        raise Refused(evidence())
    a.knows = next((x for x in emit("knows", a, card) if x), {})   # how sure, on which facts, and what came of what was expected (team_sure)
    cmd_reflect(a)
    a.to, a.type, a.reply_to, a.need, a.tried = HUB, "handover", None, None, None
    cmd_send(a)
    if card_of(a.task)["held_by"] != a.role:   # the task has left this role: its working copies end with it
        from team_copies import say_end
        say_end(a.role, [a.task])


def cmd_connect(a):
    """The coordinator records a connection the owner gave and passes it to its role as a structured message."""
    record = connection_record(a)
    print(f"Connection {record['name']} recorded for {record['for']}.")
    a.type, a.task, a.body, a.step, a.need, a.tried, a.result, a.reply_to = "info", "none", "", None, None, None, None, None
    a.subject = f"Connection {record['name']} ({record['kind']}) is available: where: {record['where']}; allowed: {record['scope']}"
    a.ref, a.tool, a.settled = [f"connection={record['name']}"], True, None
    cmd_send(a)


def still_open():
    from team_core import open_by_role
    return {(m["id"], m["to"]) for found in open_by_role().values() for m in found}


def after_info(a):
    """The info of the receiver that this info answers, when that one answered an info of the sender already, on the same task and within the
    hour; else an empty text. The first answer is news, and so is an info that points to something (--ref): it is a report. Any other third one starts no
    turn: two roles that answer each other would else keep each other awake for ever."""
    from team_awake import fresh
    if a.ref:
        return ""
    talk = [m for m in records("message") if m["type"] == "info" and {m["from"], m["to"]} == {a.role, a.to} and m["task"] == a.task and fresh(m["time"])]
    theirs = next((m["id"] for m in reversed(talk) if m["from"] == a.to), "")
    return theirs if any(m["from"] == a.role and m["id"][:16] <= theirs[:16] for m in talk) else ""   # an id begins with its second: of two in one second nobody knows the first, and this one is a third either way


def permitted(a):
    """The references of a message with the permission it stands on, checked, and the fields that say that more was done than allowed."""
    from team_permit import overstep, use
    refs = {**refs_of(a.ref), **({"permit": a.permit} if getattr(a, "permit", None) else {})}
    more = overstep(a) if hasattr(a, "overstepped") else {}
    if refs.get("permit") and not more:   # what went too far is said also when the permission is over
        use(refs["permit"], a.task)
    return refs, more


def cmd_send(a):
    fault = send_fault(a.role, a.to, a.type, {"need": a.need, "reply_to": a.reply_to, "task": a.task if a.task != "none" else ""}, direct=getattr(a, "tool", False))
    if fault:   # the one table of types (team_core.PROTOCOL): who may send it, and what it must carry
        raise Refused(fault)
    refs, more = permitted(a)
    subject_check(a)
    if a.result and a.type != "handover":
        raise Refused(f"--result belongs to a hand-over (team.py finish): a report of the builder, a verdict of the reviewer. A message of type {a.type} carries none")
    if getattr(a, "person", None) and a.type != "blocker":
        raise Refused(f"--person belongs to a blocker: the one thing a person has to press or to answer in the chat of the sender. A message of type {a.type} carries none")
    if not getattr(a, "tool", False):
        role_name(a.to, "sent a message")
    if a.type == "assign" and a.task != "none":
        card_of(a.task)   # an assign names a task that has a card
    if a.reply_to and not there(f"messages/{a.reply_to}.json"):
        raise Refused(f"There is no message {a.reply_to} to reply to. Copy the id from team.py inbox")
    if a.role == HUB and a.type == "assign":
        from team_project import account_problems, goal_problems
        if kind_of(a.to) == "builder" and not goal_problems() and account_problems():
            raise Refused("No work is handed to a builder yet: " + "; ".join(account_problems()) + ". Planning goes on meanwhile. Ask the owner, then record it with team.py project")
        if goal_problems():
            raise Refused("No work is handed over yet: " + "; ".join(goal_problems()) + ". Finish the intake with the owner first (team.py project)")
    first = twice("message", {"from": a.role, "to": a.to, "type": a.type, "task": a.task, "subject": a.subject, "body": a.body, "refs": refs, "result": a.result, "reply_to": a.reply_to})
    if first:
        raise Refused(f"This {a.type} is recorded already, a moment ago: {first}. It is not written twice")
    hop, picked = None, False
    info = after_info(a) if a.type == "info" and not getattr(a, "tool", False) else ""
    if a.type == "handover" and (a.role != HUB or a.settled):
        if a.task == "none":
            raise Refused(NO_CARD)
        card, a.result = card_of(a.task), a.result or "done"   # a hand-over with no result is a report: the same rules
        more.update(handover_check(a, card))
        if not any(r["role"] == a.role and r["task"] == a.task and r["step"] == card["step"]
                   for r in records("reflection")):
            raise Refused(f"Reflect first: team.py reflect {a.role} --task {a.task} --step \"{card['step']}\" ...")
        given = {"type": "handover", "from": a.role, "to": a.to, "task": a.task, "result": a.result, "refs": refs, "subject": a.subject, "body": a.body or "", **more}
        picked = stage_of(card) == PICKUP
        card = handed_over(a.role, card, given)   # the move this record makes itself; the standard move after it is made below, once the record is there
        hop = None if picked else goes(card, given)
        more.update({"routed_to": hop.to} if hop else {})   # the tool goes on with the card: the coordinator's message is a copy
    fields = dict(step=a.step or "", result=a.result or "", body=a.body or "", reply_to=a.reply_to or "", need=a.need or "", tried=a.tried or "",
                  **({"person": a.person} if getattr(a, "person", None) else {}), **({"counts_as": "pickup"} if picked else {}), **({"knows": a.knows} if getattr(a, "knows", None) else {}), **({"answers_info": info} if info else {}), **more)
    record = assign(a.role, a.to, a.task, a.subject, refs, **fields) if a.type == "assign" else post(a.role, a.to, a.type, a.task, a.subject, refs, **fields)
    emit("replacement-head", record)
    if a.reply_to:
        if not there(f"acks/{a.reply_to}--{a.role}.json"):
            put_ack(a.reply_to, a.role, "reply")
    if a.role != HUB:
        status_path = ROOT / f"status/{a.role}.json"
        if status_path.exists():
            status = load(status_path)
            status.update(updated=now(), **({} if hop or picked else {"needs_coordinator": f"yes, {a.type}: {a.subject}"}))
            if picked:
                status.update(step=card["step"], next="build, then report")
            elif a.type == "handover":
                status.update(task="none", step="none", doing=f"handed over task {a.task}",
                              next="wait for the next card" if hop else "wait for the coordinator")
            put_status(a.role, status)
    print(f"Message {record['id']} written for {a.to}.")
    if picked:
        print(f"Task {a.task} had no word of its pickup yet, so this hand-over counts as that and as nothing more: the report is still owed. "
              f"Run the same command again when the work is reported (a build begins with team.py start {a.role} {a.task})")
    if a.type == "assign" and refs.get("pr"):
        for m in [m for m in records("message") if m["type"] == "assign" and m["to"] != a.to and (m.get("refs") or {}).get("pr") == refs["pr"] and (m["id"], m["to"]) in still_open()][:3]:
            print(f"NOTE {m['to']} has an open assign on the same pull request ({refs['pr']}): {m['subject']} ({m['id']}). When this one takes its place, say so to {m['to']}")
    if info:
        print(f"You two answered each other already, so this info starts no turn of {a.to}: it is read with the next one. A report names what is ready (--ref doc=<path> or commit=<sha>) and starts one; for something {a.to} must act on, send a question")
    if more.get("own_tests"):
        from team_evid import builder_of
        assign(a.role, builder_of(card), a.task, f"Read the {len(more['own_tests'])} tests the reviewer wrote for task {a.task}, then acknowledge this message; what is wrong in them is a question", {"for": "read-tests", "cites": record["id"]},
               body="\n".join(f"- {name}: fails without {rule}" for name, rule in more["own_tests"].items()))
    if "open_questions" in more:
        print(f"Open questions: {len(more['open_questions']) or 'none'}.")
    if a.type == "handover" and a.result == "NOT PASS":
        emit("fell", a.role, a.task, "got a NOT PASS")
    if hop:
        advance(a.role, card)
    if a.type == "handover" and a.role != HUB:
        run(a.role, record["id"])   # the builders with room get the next ready card of their lane
    if more:
        followup(a, record)
    moved_head(a.role, record)
