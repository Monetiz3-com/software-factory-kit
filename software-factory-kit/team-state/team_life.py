"""The lifecycle of a task: Created, the eight steps, and the one table of moves between them.

Created, then the eight steps. Every change of a card's stage, by any role, the coordinator and the scheduler included,
is one move of MOVES with its evidence, or it is made on the owner's word (--owner-said), which only the coordinator records.
The evidence of a move is a record of the role that owns that step (a hand-over of the builder, a verdict hand-over of the
reviewer, the merge record, a document record), never a line of a journal. The card rule, the save check, doctor, the
dashboard and the scheduler all read this table."""
from team_core import KEPT, ASSIGN, CLOSE, HUB, PICKUP, REFRESH, REPORT, ROOT, SELECT, SETTLE, STEPS, VERIFY, Refused, cancelled, emit, finished, load, now, over, records, replied, there, messages_of
from team_depth import ends_after
from team_load import builds, is_small

CREATED = "Created"
MARKS = ("rules", "frozen", "risk", "stands_on")   # what the tool sets on a card at its start and nobody changes after that
PLANNER_FIELDS = ("needs", "needs_why", "uses", "provides", "passes_after", "needs_interface", "after", "depth")   # what the product manager sets on a card that is Created: the commands and the save both read this
CANCELLED = "Cancelled"               # the tenth place, a last one: no move leads out of it. The step number stays: it says how far the card came
STAGES = [CREATED] + STEPS            # nine names; a card that is Specified is Created, whatever step word it carries
SCHEDULER = "scheduler"

# (from, to, name, what the tool checks before it accepts the move, who makes it, the command, what the scheduler does when schedule = auto)
# The one table: the rule of a move, the chart, FLOW.md and the dashboard all read these rows.
_START = ("the card is complete (goal, requirement, component, reviewer; an acceptance list that passed its check, is called final and was read by the reviewer) and every need is Done", "coordinator",
          "team.py card coordinator NN --status \"In progress\" --held-by <builder> (the card itself: team.py card coordinator NN --title ... ; team.py criterion product-manager NN --id A1 --text ...)",
          "starts the next ready card of each lane for a builder with room, with the assign")
MOVES = [
    (CREATED, PICKUP, "assign") + _START,
    (CREATED, ASSIGN, "assign") + _START,
    (ASSIGN, PICKUP, "assigned", "the card has a builder", "coordinator", "team.py card coordinator NN --status \"In progress\" --held-by <builder>", "the same start, with the assign"),
    (PICKUP, REPORT, "pickup", "a record of the builder itself on this task: its status, its note of the step or its acknowledged assign", "builder",
     "team.py start <builder> NN", "nothing: the pickup is the builder's own record"),
    (REPORT, SETTLE, "report", "the builder's hand-over with the head commit (or the text of the report), the results of the checks, what it attacked and did not attack (--attacked, --not-attacked), an answer to each question of the card (--probe) and, as its depth asks, faults that team.py prove planted and a test caught, and a design another role has read",
     "builder", "team.py finish <builder> --task NN --result done --ref commit=<head> --attacked ... --not-attacked ... --probe ...", "passes Settle and gives the card to its reviewer"),
    (SETTLE, VERIFY, "settle", "the report is there, the card names a reviewer and every numbered question of the report has a decision (--settled); the tool makes this move only when no question message of the builder on the task is unanswered",
     "product manager, coordinator", "team.py finish product-manager --task NN --result done --settled \"1=<decision>,2=...\" ...", "made with the report when it has no open question, else with the last decision"),
    (VERIFY, CLOSE, "pass", "a verdict PASS of the card's reviewer, with caught proofs of its own as the depth asks (team.py prove) and an answer to each question of the card (--probe); where the project names a full check, one recorded pass of it on the tree of that commit, by any role, once (team.py checked; with checks.full_at = train a pass of the quick check, and the full one on the joined commit)", "reviewer",
     "team.py verify <reviewer> NN --id A1 --passes yes|no ... ; team.py finish <reviewer> --task NN --result PASS ... , or --result \"NOT PASS\" --defect \"<class>: ...\" --follow-up ...",
     "a PASS gives the card to the merger; a NOT PASS gives it back to its builder"),
    (CLOSE, REFRESH, "close", "a PASS on one commit, the record of the merge of that task (team.py landed), every task of --passes-after Done, and tests the reviewer wrote itself read by the builder; where the base moved and the project names a full check, one recorded pass of it on the merged tree",
     "merger (the coordinator when the project has none)", "team.py landed <role> NN --branch <branch> --commit <id> --head <id>", "the merge record closes the card and sends each document owner its duty"),
    (REFRESH, SELECT, "done", "every required document is recorded, the documents are checked by a role that did not write them (team.py docs-check), and then each commit a document was updated at is merged (the code's merge, or team.py landed ... --for documents); the tool rebuilds the dashboard and runs the scheduler",
     "document owners, then the reviewer", "team.py doc <role> NN --file <document> --state updated|no-change ... ; team.py docs-check <reviewer> NN --evidence ...",
     "the last document record asks the reviewer to check them; its hand-over makes the card Done"),
    # the named returns
    (VERIFY, REPORT, "not pass", "a verdict NOT PASS of the card's reviewer", "reviewer", "team.py finish <reviewer> --task NN --result \"NOT PASS\" --defect \"<class>: ...\"", "gives the card back to its builder"),
    (REPORT, VERIFY, "fix", "the builder's hand-over after a NOT PASS, which answers every defect (--fixed); Settle is passed because the defect list is closed",
     "builder", "team.py finish <builder> --task NN --result done --ref commit=<head> --fixed ...", "gives the card to its reviewer again"),
    (CLOSE, VERIFY, "late push", "a report of the builder that names another commit than the one the PASS stands on, or the PASS taken back before its merge", "builder, or the reviewer", "team.py finish <builder> --task NN --result done --ref commit=<new head> ... ; team.py retract <reviewer> NN --reason \"...\"",
     "gives the card back to its reviewer"),
    (CLOSE, REPORT, "merge fail", "a failed check that the merge role recorded for this task alone, after the last PASS (team.py checked; a batch that failed is split first, a void run says nothing)", "merger (the coordinator when the project has none)",
     "team.py checked <role> NN --commit <id> --result fail --command ... --minutes N --body \"<its last lines>\"", "gives the card back to its builder with the command, the load, the minutes and the last lines of that run"),
    (PICKUP, CREATED, "withdrawn", "a start that the state does not allow once the records of the others are joined (a word of the owner, a need, a limit, a list that changed), before it is shared; or a limit that was lowered before the builder began",
     "scheduler", "no command: the tool makes it at a sync", "takes the later start back"),
]
# The one move that leaves from many places: from Created and from every step before the merge.
CANCEL = ("any place before the merge", CANCELLED, "cancel", "a recorded decision that names the task (D<n>), no merge record of it, no open card that needs it or passes after it; "
          "a requirement loses its last card only by a decision of the owner (--by owner)", "coordinator",
          "team.py decide coordinator --task NN ... ; team.py card coordinator NN --status Cancelled --decision D<n>", "nothing: it is a decision")
# What a stage sends upward: stage: (what goes to the coordinator, what goes to the owner). The last stage has no move out of it.
UPWARD = {
    CREATED: ("an incomplete card; a need that is not real", "the goal and the plan, once"),
    ASSIGN: ("a start a rule refuses (NOT SCHEDULED)", "nothing"),
    PICKUP: ("a question or a blocker of the builder", "nothing"),
    REPORT: ("a report whose builder has an open question", "nothing"),
    SETTLE: ("every open question", "a question only the owner can answer (team.py owner coordinator --ask ...)"),
    VERIFY: ("a copy of the verdict", "nothing"),
    CLOSE: ("a task that needs a person; a head that is not the verdict's commit", "the merge into the main branch"),
    REFRESH: ("documents that stay owed", "nothing"),
    SELECT: ("nothing", "the goal when every task is Done"),
}
LAST = ("nobody: the task is Done", "none", "names what the task unblocks, closes what waited for it, starts the next cards")
TABLE = {(m[0], m[1]): (m[2], m[3]) for m in MOVES}
TABLE.update({(stage, CANCELLED): CANCEL[2:4] for stage in STAGES[:STAGES.index(CLOSE) + 1]})
TABLE[(REPORT, CREATED)] = TABLE[(PICKUP, CREATED)]   # its builder may have begun in the same folder before the save
RETURNS = ("not pass", "fix", "late push", "merge fail", "withdrawn")
FITS = {"Specified": (ASSIGN,), "In progress": (ASSIGN, PICKUP, REPORT, SETTLE, VERIFY), "In review": (SETTLE, VERIFY, CLOSE), "Closed": (REFRESH,), "Done": (SELECT,), CANCELLED: tuple(STEPS[:STEPS.index(CLOSE) + 1])}


def shape(card):
    """Why this status and this step are not one place of a card. Empty when they fit."""
    if card.get("step") in FITS.get(card.get("status"), ()):
        return ""
    fit = [k for k, v in FITS.items() if card.get("step") in v]
    return (f"Task {card['task']} cannot be {card.get('status')} at '{card.get('step')}': status and step are one place. At that step a card is "
            f"{' or '.join(fit)}; a card that is {card.get('status')} is at {' or '.join(repr(x) for x in FITS.get(card.get('status'), ()))}")


def stage_of(card):
    """The stage of a card. An earlier version left the step number of a Closed or Done card at 6: its status says where it is."""
    status = card.get("status", "Specified")
    if status == "Specified":
        return CREATED
    if over(card):
        return SELECT if finished(card) else CANCELLED
    return REFRESH if status == "Closed" and card.get("step") == CLOSE else card["step"]


def step_of(card, old, role, asked):
    """The step a card stands at after a command that names its status and no step. A card that has its builder is at the builder's own step: nobody says that in a second command."""
    if role == HUB and card["status"] == "In progress" and card["step"] == ASSIGN and card["held_by"] != HUB:
        return PICKUP
    if asked.get("status") == "Closed" and card["step"] == CLOSE:
        return REFRESH
    return SELECT if finished(asked) and old and stage_of(old) == REFRESH else card["step"]


def passed(old, new):
    """The stage names a move passes, in order: an assign passes "1 Assign" on its way to the pickup."""
    return [ASSIGN, new] if (old, new) == (CREATED, PICKUP) else [new]


def _messages(task):
    return messages_of(task)


def missing_to_start(card, soft=None):
    """Everything a card lacks before it can leave Created, as one list."""
    lacks = [] if card.get("goal") else ["a goal (--goal)"]
    if not there(f"acceptance/{card['task']}.json"):
        lacks.append("an acceptance list (team.py criterion)")
    if not card.get("requirements") and any(True for _ in records("requirement")):
        lacks.append("a requirement (--requirements)")
    if there("plan/components.json") and load(ROOT / "plan/components.json").get("components") and card.get("kind") != "documents":   # a task of documents only touches no component
        from team_arch import card_components
        if not card_components(card):
            lacks.append("a component (--components, or --holds with paths of one)")
    if not card.get("reviewer"):
        lacks.append("a reviewer (--reviewer)")
    from team_evid import list_lacks
    return lacks + (list_lacks(card) if soft is None else soft)


def own_record(task, builder, said=None):
    """A record of the builder itself on this task, in a file that only its own save writes: its status, a reflection,
    a message, or its acknowledgement of the assign. `said`: the messages, when the caller has read them for many cards."""
    status = ROOT / f"status/{builder}.json"
    seen, mine = load(status) if status.exists() else {}, _messages(task) if said is None else [m for m in said if m["task"] == task]
    return bool(builder) and (seen.get("task") == task or task in seen.get("worked_on", [])
                              or any(m["from"] == builder for m in mine)
                              or any(m["type"] == "assign" and m["to"] == builder and there(f"acks/{m['id']}--{builder}.json") for m in mine)
                              or any(r["role"] == builder and r["task"] == task for r in records("reflection")))


def begun(card, said=None):
    """True when the role that holds the card has started the work of its present step (the field `begun`, which goes with every
    change of holder). A card of an earlier version has no such field: from Report on it counts as begun, at the pickup by a record of its builder."""
    if "begun" in card:
        return bool(card["begun"])
    return stage_of(card) not in (CREATED, ASSIGN, PICKUP) or own_record(card["task"], card["held_by"], said)


def reports(task, builder, given=None):
    """The hand-overs of the card's builder with their evidence."""
    found = [m for m in _messages(task) + ([given] if given and given.get("type") == "handover" else [])
             if m["type"] == "handover" and m["from"] == builder and m.get("result") in ("done", "") and (m.get("refs") or m.get("body"))]
    from team_depth import applies, strict
    path = ROOT / f"tasks/{task}.json"
    card = load(path) if path.exists() else {}
    if strict(card) and applies(card, "attacked") and card.get("kind") != "documents" and not any(m.get("attacked") for m in found):
        return []   # a report says what its builder attacked (--attacked): without that line it is no report
    return found


def late_push(task, builder, given=None):
    """A message of the builder (or the coordinator) after a PASS that names another commit than that PASS."""
    from team_evid import same, verdicts
    said = [m for m in _messages(task) + ([given] if given and given.get("from") else []) if m.get("refs", {}).get("commit") and m["from"] in (builder, HUB)]
    for v in [v for v in verdicts(task) if v["result"] == "PASS"]:
        on = v.get("refs", {}).get("commit")
        if on and any(m.get("seq", 10 ** 9) > v.get("seq", 0) and not same(m["refs"]["commit"], on) for m in said):
            return True
    return False


def open_questions(task, builder):
    """Questions and blockers of the builder on this task that nobody answered."""
    said = _messages(task)
    asked = [m["id"] for m in said if m.get("needs_reply") and m["from"] == builder]
    return [i for i in asked if i not in replied(said)] if asked else []


def open_numbers(task, builder):
    """The numbers of the questions in the builder's last report (--open-question) that no later hand-over settled."""
    from team_evid import thread
    said = [m for m in thread(task) if m["type"] == "handover"]
    at = max((i for i, m in enumerate(said) if m["from"] == builder and m.get("result") in ("done", "")), default=None)
    if at is None:
        return []
    done = {n for m in said[at + 1:] for n in m.get("settled") or {}}
    return [n for n in range(1, len(said[at].get("open_questions") or []) + 1) if str(n) not in done]


def decision_of(card, name=None):
    """The decision that cancelled this card, or the one named D<n>: the line of the decisions, when it names the task and a role that may decide it made it."""
    name = str((card.get("cancelled") or {}).get("decision") or "") if name is None else name
    lines = list(records("decision"))
    found = lines[int(name[1:]) - 1] if name[:1] == "D" and name[1:].isdigit() and 0 < int(name[1:]) <= len(lines) else {}
    return found if found.get("task") == card["task"] and not found.get("effect") and found.get("decided_by", HUB) in (HUB, "product-manager", "owner") else None


def cut(cards):
    """The requirements the owner took out of the scope: a task of theirs was cancelled by the owner's decision, and no other covers them."""
    left = {r for c in cards if not cancelled(c) for r in c.get("requirements", [])}
    return {r for c in cards if cancelled(c) and (decision_of(c) or {}).get("decided_by") == "owner" for r in c.get("requirements", [])} - left


def cancel_way(task):
    """The two commands that cancel a task, as text: the decision, whose number the first one prints, and the card that names it."""
    return (f"team.py decide {HUB} --task {task} --asked-by {HUB} --question \"is task {task} still wanted?\" --decision \"no\" --reason \"<why>\" --by <{HUB}|owner|product-manager>, "
            f"then with the number it prints: team.py card {HUB} {task} --status Cancelled --decision D<n>")


def cancel_lacks(card):
    """What keeps a task from being cancelled now. Empty when nothing does."""
    from team_check import needs_of
    task, said, cards = card["task"], decision_of(card), list(records("card"))
    if said is None:
        return f"no decision on task {task} is named that says so in words alone (one with an effect says something else): {cancel_way(task)}"
    if KEPT.of("landed", task):
        return "it is merged: what is delivered is taken back by a new task, not by a word on this one"
    tied = [c["task"] for c in cards if not over(c) and c["task"] != task and task in needs_of(c) + ends_after(c)]
    if tied:
        return f"open tasks need it or pass after it: {', '.join(tied[:20])}. Take it off them first (--need-drop, --passes-after), or cancel them first"
    from team_evid import points_from
    here = points_from([c for c in cards if not over(c)], task)
    if here:
        return (f"acceptance points of open tasks were moved to it: {', '.join(f'{p} of task {t}' for t, p in here[:20])}. Move them on first: "
                f"team.py criterion product-manager {task} --id <its id here> --moved-to <another task> --reason \"...\"")
    left = {r for c in cards if c["task"] != task and not cancelled(c) for r in c.get("requirements", [])}
    bare = [r["id"] for r in records("requirement") if r["id"] in card.get("requirements", []) and r["id"] not in left]
    if bare and said.get("decided_by") != "owner":
        return f"requirement {', '.join(bare)} would lose its last task, and the scope is cut by the owner only: the decision is recorded with --by owner"
    return ""


def evidence(name, card, given=None):
    """What is missing for this move of this card. An empty text means the evidence is there. It is read from the records
    of the role that owns the step. `given` holds the record that the running command is about to write."""
    from team_evid import builder_of, verdicts, verified
    task, given = card["task"], given or {}
    builder = builder_of(card)
    if name == "cancel":
        return cancel_lacks(card)
    if name == "assign":
        return "; ".join(missing(card, "assign"))
    if name == "assigned":
        return "" if builder and builder != HUB else "the card names no builder (--held-by)"
    if name == "withdrawn" and given.get("refused"):   # by the save alone: the start is not shared yet, and the state it is shared with does not allow it
        return ""
    if name == "withdrawn":
        from team_settings import limit
        main, small = builds(given.get("builder") or builder, list(records("card")))
        mine, name = (small, "small") if is_small(card) else (main, "build")
        return "" if len([t for t in mine if t != task]) >= limit(name) else "its builder is not over the limit"
    if not builder or builder == HUB:
        return "the card names no builder: the coordinator gives it to one (--status \"In progress\" --held-by <builder>)"
    if name == "pickup":
        return "" if given.get("from") == builder or own_record(task, builder) else \
            f"no record of {builder} on task {task} yet: the builder acknowledges the assign and records its status (team.py status {builder} --task {task} ...)"
    found = reports(task, builder, given)
    if name == "report":
        from team_stand import stands_on
        if found and given.get("type") == "handover" and given.get("from") == builder and stands_on(card, "report", given):
            return stands_on(card, "report", given)
        from team_evid import returned
        back = returned(card)
        if found and back and not (given.get("type") == "handover" and given.get("from") == builder) and not any(m.get("seq", 0) > back[0] for m in found):
            return f"no hand-over of {builder}, the builder, since the card came back to it: {back[1]}"
        return "" if found else f"no hand-over of {builder}, the builder, with its evidence: team.py finish {builder} --task {task} --result done --ref commit=<head> ..."
    if name == "settle":
        if not card.get("reviewer"):
            return "the card names no reviewer"
        numbers = open_numbers(task, builder)
        if numbers:   # numbered questions of the report: whoever settles them says so, the coordinator too
            return f"the questions {numbers} of the report are not settled: team.py finish <the role that holds the card> --task {task} --result done --settled \"1=<decision>,...\""
        open_q = open_questions(task, builder) if given.get("_by") == SCHEDULER else []   # the coordinator's own move is its answer
        return "" if found and not open_q else (f"no report of {builder}, the builder, is recorded" if not found else f"a question of the builder is not answered: {open_q}")
    mine = given.get("result") in ("PASS", "NOT PASS") and given.get("type") == "handover" and given.get("from") == card.get("reviewer")
    seen = verdicts(task) + ([given] if mine else [])
    last = seen[-1]["result"] if seen else None
    who = f"of {card.get('reviewer') or 'the reviewer'}, the card's reviewer (a verdict is its hand-over: team.py finish ... --result)"
    if name == "pass":
        from team_evid import returned
        if last == "PASS" and not mine and returned(card):   # a verdict counts until the card comes back from the merge
            return f"the review is open again: {returned(card)[1]}. It needs a new verdict"
        if last == "PASS" and not mine and not verified(task):
            return "the PASS no longer stands on every acceptance point: not every point passes on one commit"
        from team_stand import stands_on
        if last == "PASS" and mine and stands_on(card, "pass", given):
            return stands_on(card, "pass", given)
        return "" if last == "PASS" else f"the last verdict {who} is not a PASS"
    if name == "not pass":
        return "" if last == "NOT PASS" else f"the last verdict {who} is not a NOT PASS"
    if name == "fix":
        ok = last == "NOT PASS" and (given.get("type") == "handover" and given.get("from") == builder and given.get("result") == "done"
                                     or any(m.get("seq", 0) > seen[-1].get("seq", 0) for m in found))
        return "" if ok else "no hand-over of the builder that answers the defects of a NOT PASS (--fixed)"
    if name == "late push":
        from team_evid import retraction
        return "" if retraction(card) or late_push(task, builder, given if given.get("refs") or given.get("commit") else None) or given.get("commit") else "no report of the builder that names another commit than the PASS"
    if name == "merge fail":
        from team_evid import batch_fail, merge_fails
        return "" if merge_fails(card) else ("no failed check of the merge role for this task alone" + (
            f": the run {batch_fail(card)['run']} covered {', '.join(batch_fail(card)['tasks'])}. Split it and check each task alone, the small ones first; the ones that pass go on" if batch_fail(card) else " after its PASS"))
    if name == "close":
        merged = [p for p in sorted((ROOT / "landed").glob(f"{task}--*.json"))] if (ROOT / "landed").exists() else []
        if not verified(task):
            return "not every acceptance point passes on one commit"
        if last != "PASS":
            return f"the last verdict {who} is not a PASS"
        from team_evid import unread_tests, waits_for
        from team_roles import merge_role
        from team_settings import landed_form
        if waits_for(card):
            return f"it passes after task {', '.join(waits_for(card))} (--passes-after), which is not Done yet: it may be built and reviewed, and is closed after that"
        if merged and unread_tests(task):
            return unread_tests(task)
        return "" if merged else "no record of the merge: " + landed_form(merge_role(), task)
    if name == "done":
        from team_papers import docs_missing, docs_checked, docs_merge_lack
        return f"no document record for {docs_missing(task)}" if docs_missing(task) else docs_checked(card, given) or docs_merge_lack(task)
    return ""


def missing(card, move, given=None, cards=None, index=None, memo=None):
    """What this move of this card still lacks, as a list of texts; empty when the move would be accepted. One answer
    for the check of a write, for a duty that a view prints and for "ready": no view decides it by a test of its own.
    For the start it asks the one function that knows (team_start), which registers for "start-lacks"."""
    if move != "assign":
        text = evidence(move, card, given)
        return [text] if text else []
    return [text for found in emit("start-lacks", card, cards, index, memo) for text in found]


def at(card, *stages):
    """True when the card is at one of these stages of the table."""
    return stage_of(card) in stages


def can(card, move, **more):
    """True when the card is at a stage this move leaves and nothing is missing for it."""
    return any(stage_of(card) == a for a, _b, name, *_ in MOVES if name == move) and not missing(card, move, **more)


def in_work(card):
    """True from the pickup to the merge: a role holds the card at a step of its own."""
    return stage_of(card) in (ASSIGN, PICKUP, REPORT, SETTLE, VERIFY, CLOSE)


def check(old, new, role, given=None, owner_said=None, by=None, reason=None):
    """Refuse a change of stage that is not a move of the table, or lacks its evidence. Returns the fields for the journal."""
    was, to = stage_of(old) if old else CREATED, stage_of(new)
    if owner_said is not None and (role != HUB or not owner_said.strip()):
        raise Refused("The owner's word is recorded by the coordinator only, with the owner's own words: --owner-said \"<what the owner said>\". "
                      "The owner talks to the coordinator; a blank text is no word")
    if old is None and (to != CREATED or new["step"] != ASSIGN):
        raise Refused(f"A new card is always Created. Write the card of task {new['task']} first, without --status and --step; then it moves one step at a time (team.py moves)")
    if (old is None or (old["step"], old.get("status")) != (new["step"], new.get("status"))) and shape(new):
        raise Refused(shape(new))
    if old and was == to and new["step"] not in (old["step"], to):   # the status says the stage; the step number does not move without it
        raise Refused(f"Task {new['task']} is at '{to}' (status {new.get('status')}): its step cannot be set to '{new['step']}'. "
                      "From there the card goes only where the table of moves leads (team.py moves)")
    if old and was != CREATED and old.get("rules") and [old.get(k) for k in MARKS] != [new.get(k) for k in MARKS]:
        raise Refused(f"The marks 'rules', 'frozen' and 'risk' of task {new['task']} are set by the tool when the card starts and are not changed after that")
    if old is None or was == to:
        taken = old and old["held_by"] not in (new["held_by"], role, HUB) and begun(old)   # work that is begun changes hands with a reason, or by its holder
        if taken and by != SCHEDULER and len((reason or owner_said or "").split()) < 3:
            raise Refused(f"Task {new['task']} is begun by {old['held_by']}. To give it to another role, say why: --reason \"<three words or more>\"; both roles get a record. "
                          "Work that is not begun changes hands freely")
        return {"stage": to, **({"by": by} if by else {}), **({"reason": reason.strip(), "from": old["held_by"]} if taken and reason else {})}
    entry = {"stage": to, "was": was, "move": TABLE.get((was, to), ("owner's word", ""))[0]}
    if was == CREATED:   # the card starts: from here the rules of this version hold for it, and its acceptance list is frozen
        from team_evid import list_hash
        from team_evid import start_rules
        from team_depth import risk_of
        risk = risk_of({**new, "status": "Specified"})
        new.update({"risk": risk} if risk else {})   # first: it decides the depth, and with it what the start is asked for
        new.update(rules=start_rules(new), frozen=list_hash(new["task"]))
    if by:
        entry["by"] = by
    if owner_said:
        entry.update(move=entry["move"] if (was, to) in TABLE else "owner's word", owner_said=owner_said.strip())
        new["owner_moves"] = list(new.get("owner_moves", [])) + [{"from": was, "to": to, "words": owner_said.strip(), "time": now(), "by": role}]
        return entry
    way = "the only way around is the owner's word, which the coordinator records with --owner-said and the dashboard shows"
    if (was, to) not in TABLE or entry["move"] == "withdrawn" and by != SCHEDULER:
        nxt = [f"'{b}' ({n})" for (a, b), (n, _) in TABLE.items() if a == was and b != ASSIGN and n != "withdrawn"]
        raise Refused(f"Task {new['task']} cannot go from '{was}' to '{to}': no step is skipped and none is taken back. From '{was}' the card goes to "
                      + (" or ".join(nxt) if nxt else "no other step") + f"; {way}")
    lacks = evidence(entry["move"], new if entry["move"] != "withdrawn" else old, {**(given or {}), "_by": by})
    if lacks:
        forward = next((b for (a, b), (n, _) in TABLE.items() if a == was and n not in RETURNS and b != to), None)
        raise Refused(f"Task {new['task']} cannot go from '{was}' to '{to}' ({entry['move']}): {lacks}. This move needs: {TABLE[(was, to)][1]}"
                      + (f". Without it the card goes to '{forward}' next" if entry["move"] in RETURNS and forward else "") + f"; {way}")
    if entry["move"] == "fix":
        entry["why"] = "Settle is passed: the reviewer checks the answers to its own closed defect list"
    return entry
