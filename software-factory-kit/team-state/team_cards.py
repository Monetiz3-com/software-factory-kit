"""The card of a task, its acceptance list and the reviewer's result for each point."""
from pathlib import Path
from team_core import emit, finished, on, over, HUB, ROOT, STATUSES, STEPS, Refused, card_of, dump, journal, load, new_id, now, post, records, quoted
from team_inbox import worked_on
from team_ahead import say_report, say_start
from team_arch import component_note
from team_life import ASSIGN, CLOSE, CREATED, PICKUP, PLANNER_FIELDS, REFRESH, REPORT, SELECT, SETTLE, VERIFY, decision_of, check as life_check, stage_of, step_of
from team_hist import moved
from team_land import stamp
from team_plan import gate
from team_reach import fields
from team_check import ACTIVE, held_by, path_form, same_place
from team_short import shorten


def cmd_card(a):
    path = ROOT / f"tasks/{a.task}.json"
    if not path.exists() and a.role != HUB:
        raise Refused("Only the coordinator creates a task card")
    card = load(path) if path.exists() else {"task": a.task, "title": "", "status": "Specified", "step": STEPS[0],
                                             "held_by": HUB, "next": "", "blocked": "none", "goal": "",
                                             "needs": [], "holds": [], "requirements": [], "uses": None}
    planner = a.role == "product-manager" and card["status"] == "Specified"
    if path.exists() and a.role not in (HUB, card["held_by"]) and not planner:
        raise Refused(f"Task {a.task} is held by {card['held_by']}, not by {a.role}. Ask the coordinator")
    old = dict(card) if path.exists() else None
    if a.role != HUB and (a.reviewer is not None or a.held_by is not None and a.held_by != HUB):
        raise Refused("Only the coordinator names the reviewer of a task or gives the card to a role")
    asked = vars(a)   # the status the command names, asked with the same words as the status of a card
    if a.role != HUB and (a.status == "Closed" or over(asked)):
        raise Refused("Only the coordinator closes a task, marks it done or cancels it. Hand it over: team.py finish")
    if a.decision and (finished(asked) or not over(asked)):
        if a.status != "In progress" or not decision_of(card, a.decision):
            raise Refused("--decision names the recorded decision on this task that cancels it (--status Cancelled --decision D<n>) or that starts it over the limit of started tasks "
                          "(--status \"In progress\" --held-by <builder> --decision D<n>): team.py decide coordinator --task NN ... prints its number")
        card["started_on"] = a.decision
    for key in ("title", "status", "step", "held_by", "reviewer", "lane", "issue", "pr", "branch", "next", "blocked",
                "goal", "budget_turns", "person_step", "size", "kind"):
        if getattr(a, key) is not None:
            if a.role != card["held_by"] and a.role != HUB or key == "kind" and a.role != HUB:
                raise Refused(f"On a card it does not hold, the product manager sets --needs, --uses and --provides only; --{key.replace('_', '-')} is for the coordinator"
                              if key != "kind" else "Only the coordinator marks a card as documents only (--kind)")
            card[key] = getattr(a, key)
    card = fields(a, card)
    if a.depth is not None:
        if a.role != HUB and not planner:
            raise Refused("The product manager sets the depth of a card while it is Created; after that the coordinator does")
        card["depth"] = a.depth
    for key in ("needs", "holds", "adds", "requirements", "components", "provides", "uses", "passes_after", "after"):
        if getattr(a, key) is not None:
            if a.role != HUB and not (planner and key in PLANNER_FIELDS):
                raise Refused(f"Only the coordinator changes {key}" + (
                    "; the product manager sets it while the card is Created" if key in PLANNER_FIELDS else ""))
            card[key] = [item.strip() for item in getattr(a, key).split(",") if item.strip() and item.strip() != "none"]   # the word none is the empty list, for every list of a card
    if card["status"] not in STATUSES or card["step"] not in STEPS:
        raise Refused(f"status is one of {STATUSES}; step is one of {STEPS}")
    from team_roles import role_name, task_id
    if a.needs is not None and card.get("needs_why"):   # a need that was taken off takes its reason with it
        card["needs_why"] = {n: why for n, why in card["needs_why"].items() if n in card["needs"]}
    for pair in a.needs_why or []:
        need, _, why = (x.strip() for x in pair.partition("="))
        if a.role != HUB and not planner:
            raise Refused("The coordinator, or the product manager while the card is Created, says why a card has a need")
        if need not in card["needs"] or not why:
            raise Refused(f"--needs-why \"<a need of this card>=<the file, contract or symbol it waits for>\"; the needs of task {a.task} are {card['needs'] or 'none'}")
        card["needs_why"] = {**(card.get("needs_why") or {}), need: why}
    if a.needs is not None:
        if a.task in card["needs"]:
            raise Refused(f"Task {a.task} cannot need itself")
        [task_id(n, "task id in --needs") for n in card["needs"]]
    if a.passes_after is not None:
        if a.task in card["passes_after"] or set(card["passes_after"]) & set(card["needs"]):
            raise Refused(f"--passes-after names other tasks than the card itself and than its --needs: a need holds the start, a passes-after only the close")
        [task_id(n, "task id in --passes-after") for n in card["passes_after"]]
    both = sorted(set(same_place(card.get("holds") or [])) & set(same_place(card.get("adds") or [])))
    if both:
        raise Refused(f"{both[0]} is in --holds and in --adds. A card holds a file it changes, or it only adds lines to it: one of the two")
    for who, what in ((a.held_by, "given a card"), (a.reviewer, "the reviewer of a card")):
        if who is not None:
            role_name(who, what)
    if card["status"] == "Specified" and card["held_by"] != HUB and (a.held_by is not None or a.status is not None):
        raise Refused(f"A card that is Created is held by the coordinator. To start task {a.task} for {card['held_by']}: --status \"In progress\" --held-by {card['held_by']}")
    if a.step is None:
        card["step"] = step_of(card, old, a.role, asked)
    if a.role == HUB and card["status"] == "In progress" and card["step"][0] in "123" and card["held_by"] != HUB:
        card["builder"] = card["held_by"]   # a NOT PASS comes back to this role without waiting for the coordinator
    if over(asked) and not finished(asked):   # the step number stays: it says how far the task came
        card.update(cancelled={"decision": a.decision or "", "was": stage_of(old or card)}, held_by=HUB, next="none", blocked="none")
    entry = write_card(a.role, old, card, given={"from": a.role}, owner_said=a.owner_said, reason=a.reason,
                       before=lambda e: e.get("move") == "pickup" and a.role == card.get("builder") and worked_on(a.role, a.task, card["step"]))
    at = f" at {card['step']}" if over(card) and not finished(card) else ""   # how far it came
    print(f"Card of task {a.task} written: {stage_of(card)}{at}, held by {card['held_by']}."
          + (f" Recorded as a move on the owner's word: \"{a.owner_said}\"." if entry.get("owner_said") else ""))
    if entry.get("move") == "pickup" and a.role == card.get("builder"):
        print(f"NOTE this form is read for one version: the pickup is team.py start {a.role} {a.task}")
    if entry.get("reason"):
        text = f"Task {a.task} went from {entry['from']} to {card['held_by']} at '{card['step']}', though it was begun: {entry['reason']}"
        for who in [r for r in (entry["from"], card["held_by"]) if r != HUB]:
            post(a.role, who, "info", a.task, text)
    say_start(card)
    if card["status"] == "In progress" and (old or {}).get("status", "Specified") == "Specified" and component_note(card):
        print(f"WARNING task {a.task} {component_note(card)}.")
    if (a.holds is not None or a.adds is not None) and old and card["status"] in ACTIVE:   # a card in work took a file: the two builders have to know
        found = held_by(card, [c for c in records("card") if c["status"] in ACTIVE])
        if found:
            print(f"WARNING task {a.task} and task {', '.join(found)} are both in work and share a file that one of them changes. Decide which one goes first, and tell both builders.")
    if card["status"] == "Closed" and (old or {}).get("status") != "Closed":
        emit("closed", a.role, a.task)   # the owner of the document records sends each duty
    if finished(card) and not finished(old or {}):
        emit("done", a.role, card)       # the scheduler names what this unblocks and starts the next cards
    if over(asked) and not finished(asked) and not over(old or {}):
        if old and old["held_by"] != HUB:
            post(a.role, old["held_by"], "info", a.task, f"Task {a.task} is cancelled by decision {a.decision}: your work on it ends. Keep the branch, push nothing more to it")
        emit("schedule", a.role)         # its files are free now


def write_card(role, old, new, given=None, owner_said=None, by=None, entries=None, before=None, line=True, reason=None, record=False):
    """The one place that writes a task card. Every change passes the table of moves (team_life.check) and the plan gate first;
    the journal line of the move is written with it. `entries`: moves already checked one by one, for a hand-over that passes
    more than one stage. `line=False`: many cards changed by one command, which writes one journal line for all of them."""
    for key in ("holds", "adds"):   # a path has one form, whoever wrote it: the command, a file of cards, an imported plan
        if new.get(key) and new[key] != (old or {}).get(key):
            try:
                new[key] = list(dict.fromkeys(p for p in map(path_form, new[key]) if p))
            except ValueError as why:
                raise Refused(f"Task {new['task']}, --{key}: {why}")
    if entries is None:
        gate(old, new, owner_word=bool(owner_said and owner_said.strip()) and role == HUB, record=record)
        entries = [(life_check(old, new, role, given=given, owner_said=owner_said, by=by, reason=reason), new)]
    else:
        gate(old, new, record=stage_of(old) != PICKUP)
    if before:
        before(entries[-1][0])
    if old and old["status"] == "Specified" and new["status"] in ACTIVE:
        for told in emit("starts", new):   # what the start holds up, said by the part that knows the order of work
            print(told, end="")
    if any(entry.get("move") == "pickup" for entry, _ in entries) and role == new["held_by"]:
        new["begun"] = {"by": role, "at": now()}
    elif old and new["held_by"] != old["held_by"]:   # whoever makes the change: the next holder has not begun
        new["begun"] = {}
    new["updated"] = now()
    dump(f"tasks/{new['task']}.json", new)
    for entry, at in entries if line else []:
        moved(role, {**at, "held_by": new["held_by"] if at is entries[-1][1] else at["held_by"]}, entry)
    return entries[-1][0]


def begin(role, task):
    """The role that holds a card has started the work of its present step. Written by team.py start, and by every record that
    proves work anyway (a status on the task, a verified point, a check run)."""
    path = ROOT / f"tasks/{task}.json"
    card = load(path) if path.exists() else {}
    if card.get("held_by") != role or role == HUB or card.get("begun") or card["status"] == "Specified" or over(card):
        return False
    write_card(role, card, {**card, "begun": {"by": role, "at": now()}}, line=False)
    journal(role, "begin", task=task, step=card["step"])
    return True


on("began", begin)


def cmd_start(a):
    """Say that you start the work of the present step of a card you hold; for its builder at the pickup it is also the move to Report."""
    card = card_of(a.task)
    if card["held_by"] != a.role:
        raise Refused(f"Task {a.task} is held by {card['held_by']} at '{stage_of(card)}', not by {a.role}: only the role that holds a card starts it")
    if a.role == HUB:
        raise Refused(f"The coordinator starts no card: it routes the ones it holds (team.py route {HUB} --all) and gives a Created one to a builder")
    if stage_of(card) == ASSIGN:
        raise Refused(f"Task {a.task} is still at '{ASSIGN}'. The coordinator gives it to you first: team.py card {HUB} {a.task} --step \"{PICKUP}\" --held-by {a.role}")
    if stage_of(card) == PICKUP:
        write_card(a.role, card, {**card, "step": REPORT, "next": "build, then report with team.py finish"}, given={"from": a.role}, before=lambda e: worked_on(a.role, a.task, REPORT))
    elif not begin(a.role, a.task):
        return print(f"Task {a.task} was begun by {a.role} already ({(card.get('begun') or {}).get('at', '')}).")
    print(f"Task {a.task} is begun by {a.role}, at '{load(ROOT / f'tasks/{a.task}.json')['step']}'. It changes hands now only with a reason.")
    say_report(card)


def save_list(task, criteria, **more):
    """The one place that writes an acceptance list."""
    from team_evid import POINT_RULES
    new = not (ROOT / f"acceptance/{task}.json").exists()   # a list first written by this version is checked, called final and read before the assign
    dump(f"acceptance/{task}.json", {"task": task, "criteria": criteria, **({"rules": POINT_RULES} if new else {}), **more})


def criteria_of(task):
    path = ROOT / f"acceptance/{task}.json"
    return load(path) if path.exists() else {"task": task, "criteria": []}


def save_change(a, task, record, started, event, **more):
    """A changed list of one task with its journal line: before the start a new draft, after it a numbered amendment."""
    from team_evid import list_hash
    record["revision"], record["by"] = record.get("revision", 0) + 1, a.role   # by: the writer of the last change, who does not check it
    record["criteria"].sort(key=lambda c: c["id"])
    if started:
        record["amendments"] = record.get("amendments", 0) + 1
    save_list(task, record["criteria"], **{k: v for k, v in record.items() if k not in ("task", "criteria")})
    if started:
        journal(a.role, "amend", task=task, id=a.id, reason=a.reason, hash=list_hash(task), number=record["amendments"])
        print(f"Amendment {record['amendments']} of task {task} written: point {a.id}. It is counted and shown on the dashboard.")
    if event != "criterion" or not started:
        journal(a.role, event, task=task, id=a.id, **more)


def move_point(a):
    """An acceptance point is checked in another task from now on: this command alone writes both lists. The point stays here with
    the name of its new place, never as passed; there it is an open point like any other."""
    from team_check import words
    from team_evid import moved_to
    from team_roles import task_id
    task, to, mine = a.task, task_id(a.moved_to, "task id in --moved-to"), criteria_of(a.task)
    point = next((c for c in mine["criteria"] if c["id"] == a.id), None)
    if point is None:
        raise Refused(f"Task {task} has no acceptance point {a.id}")
    if len((a.reason or "").split()) < 3:
        raise Refused(f"A point moves with its reason: team.py criterion product-manager {task} --id {a.id} --moved-to {to} --reason \"<why it is checked there>\"")
    if a.text or a.check or a.expect or a.fault or a.level:
        raise Refused("A point moves as it reads. Change its text before or after the move, in a command of its own")
    if to == task or not (ROOT / f"tasks/{to}.json").exists():
        raise Refused(f"A point moves to another task that has a card, and {'this is the same task' if to == task else f'there is no card for task {to}'}")
    here, there = card_of(task), card_of(to)
    theirs = criteria_of(to)
    proven = next((c["id"] for c in theirs["criteria"] if c["passes"] and not c.get("moved") and words(c["text"]) == words(point["text"])), None)   # it was proven there already: nothing is built or checked a second time
    if not proven and (over(there) or stage_of(there) not in (CREATED, ASSIGN, PICKUP, REPORT, SETTLE, VERIFY)):
        raise Refused(f"Task {to} is at '{stage_of(there)}': its review is over, so no point can be checked there any more. Name a task that is not reviewed yet")
    if moved_to(point):
        raise Refused(f"Point {a.id} of task {task} is checked in task {moved_to(point)} now. Move it on from there")
    if point["passes"]:
        raise Refused(f"Point {a.id} of task {task} passed here, on commit {point.get('commit')}: there is nothing left to check elsewhere")
    if not over(here) and not [c for c in mine["criteria"] if c["id"] != a.id and not moved_to(c)]:
        raise Refused(f"Point {a.id} is the last one that task {task} is checked by. A task with nothing to check is not needed: cancel it (team.py card {HUB} {task} --status Cancelled --decision D<n>)")
    if a.role != "product-manager" and (here["status"] != "Specified" or there["status"] != "Specified" and not proven):
        raise Refused(f"The acceptance list of a started task is frozen, and only the product manager amends it: team.py criterion product-manager {task} --id {a.id} --moved-to {to} --reason \"...\"")
    back = next((c for c in theirs["criteria"] if (c.get("moved") or {}).get("to") == task and c["moved"]["id"] == a.id), None)
    if back:   # it came from there: it is open there again
        back.pop("moved")
        new = back["id"]
    elif proven:
        new = proven
    elif any(not c.get("moved") and not c["passes"] and words(c["text"]) == words(point["text"]) for c in theirs["criteria"]):   # it stands there too, word for word: one point, checked once
        new = next(c["id"] for c in theirs["criteria"] if not c.get("moved") and not c["passes"] and words(c["text"]) == words(point["text"]))
    else:
        ids = {c["id"] for c in theirs["criteria"]}
        new = a.id if a.id not in ids else next(f"A{n}" for n in range(1, len(ids) + 2) if f"A{n}" not in ids)
        theirs["criteria"].append({**{k: v for k, v in point.items() if k not in ("moved", "at")}, "id": new, "passes": False, "evidence": "", "checked_by": "", "commit": ""})
    point["moved"] = {"to": to, "id": new, "reason": a.reason, "by": a.role, "time": now()}
    if not proven:
        save_change(a, to, theirs, there["status"] != "Specified", "point-taken", source=task)
    save_change(a, task, mine, here["status"] != "Specified", "point-moved", to=to, reason=a.reason)
    print(f"Point {a.id} of task {task} is checked in task {to} from now on, as point {new}. Task {task} is not held by it, and task {to} " + ("has proven it already." if proven else "is not passed before it is verified there."))
    for name, card in ((task, here), *([] if proven else [(to, there)])):
        if card["status"] == "Specified":
            print(f"The list of task {name} changed, so it is a draft: it is checked, called final and read again before the start.")


def cmd_criterion(a):
    """The product manager adds or rewords one point of a task's acceptance list."""
    if a.role not in (HUB, "product-manager"):
        raise Refused("Only the product manager writes acceptance points")
    if a.moved_to:
        return move_point(a)
    if not a.text:
        raise Refused(f"An acceptance point has a text: team.py criterion {a.role} {a.task} --id {a.id} --text \"...\"")
    record = criteria_of(a.task)
    from team_depth import HARD, LIST_MAX
    from team_evid import list_hash, list_records
    was_final = any(r.get("hash") == list_hash(a.task) for r in list_records(a.task, "final"))
    if len(a.text) > LIST_MAX:
        raise Refused(f"An acceptance point is at most {LIST_MAX} characters, and this one has {len(a.text)}: cut it into points")
    path = ROOT / f"tasks/{a.task}.json"
    card = load(path) if path.exists() else None
    started = bool(card) and card["status"] != "Specified"
    if started:   # the list froze at the assign: from here only a numbered amendment of the product manager changes it
        if a.role != "product-manager" or not a.amend or len((a.reason or "").split()) < 3:
            raise Refused(f"Task {a.task} has started, so its acceptance list is frozen. Only the product manager changes a point, as an amendment with its reason: "
                          f"team.py criterion product-manager {a.task} --id {a.id} --text \"...\" --amend --reason \"<why the list was wrong>\"")
        if not any(c["id"] == a.id for c in record["criteria"]) and (a.hard or "") not in HARD:
            raise Refused(f"A new point after the start is a follow-up card, not a longer list: team.py card coordinator <new id> --title ... (it can name --passes-after {a.task}). "
                          f"Only a point about lost data, safety or harm to a running user joins a started list: add --hard <{'|'.join(HARD)}>")
    from team_evid import moved_to
    was = next((c for c in record["criteria"] if c["id"] == a.id), {})
    if moved_to(was):
        raise Refused(f"Point {a.id} of task {a.task} is checked in task {moved_to(was)}: change its text there, or move it back first (team.py criterion {a.role} {moved_to(was)} --id {was['moved']['id']} --moved-to {a.task} --reason \"...\")")
    record["criteria"] = [c for c in record["criteria"] if c["id"] != a.id]
    extra = {k: getattr(a, k) for k in ("check", "expect", "fault", "level") if getattr(a, k)}
    record["criteria"].append({"id": a.id, "text": a.text, "passes": False, "evidence": "", "checked_by": "", "commit": "", **extra})
    save_change(a, a.task, record, started, "criterion")
    print(f"Point {a.id} of task {a.task} written. It is not passed until the reviewer verifies it.")
    if was_final and not started and not any(r.get("hash") == list_hash(a.task) for r in list_records(a.task, "final")):
        from team_evid import checker_for
        print(f"The list of task {a.task} was final and its text changed, so it is a draft again and the task is not ready. Check it: "
              f"team.py list-check {checker_for(card or {'task': a.task})} {a.task} --result pass|fail --evidence \"...\", then team.py list-final {a.role} {a.task}")


def cmd_verify(a):
    """The task's reviewer records whether one acceptance point passes, with evidence."""
    if card_of(a.task).get("reviewer") != a.role:
        raise Refused(f"Only the reviewer named on the card of task {a.task} records a result")
    card = card_of(a.task)
    if card["status"] == "Specified":
        raise Refused(f"Task {a.task} has not started. There is nothing to verify yet")
    from team_life import VERIFY
    if stage_of(card) != VERIFY or card["held_by"] != a.role:
        raise Refused(f"Task {a.task} is at '{stage_of(card)}', held by {card['held_by']}. A point is verified when the card is at '{VERIFY}' and its reviewer holds it: "
                      "after the builder's report, not before")
    if any(e.get("task") == a.task and str(e.get("step", "")).startswith(("2", "3", "4"))
           and (e["event"] == "status" and e["role"] == a.role or e["event"] == "card" and e.get("held_by") == a.role)
           for e in records("journal")):
        raise Refused("You built this task. A builder never verifies its own work")
    record = criteria_of(a.task)
    point = next((c for c in record["criteria"] if c["id"] == a.id), None)
    if point is None:
        raise Refused(f"Task {a.task} has no acceptance point {a.id}")
    from team_evid import moved_to
    if moved_to(point):
        raise Refused(f"Point {a.id} of task {a.task} is checked in task {moved_to(point)}: its result is recorded there, and here it is neither passed nor open")
    point.update(passes=a.passes == "yes", evidence=a.evidence, checked_by=a.role, commit=a.commit, at=stamp())
    save_list(a.task, record["criteria"], **{k: v for k, v in record.items() if k not in ("task", "criteria")})
    journal(a.role, "verify", task=a.task, id=a.id, passes=point["passes"])
    begin(a.role, a.task)
    print(f"Point {a.id} of task {a.task}: {'passes' if point['passes'] else 'does not pass'}.")


def cmd_list(a):
    """The life of an acceptance list before the assign: its check (list-check), the word that it is final (list-final), the
    reading by the card's reviewer (list-read). Each record names the text it is about by its hash, so any change of the text clears it."""
    from team_evid import checker_for, counted, list_hash, list_records, points_lack
    from team_roles import kind_of
    kind, card = a.command[5:], card_of(a.task)
    if not criteria_of(a.task)["criteria"]:
        raise Refused(f"Task {a.task} has no acceptance list yet (team.py criterion)")
    named = [" ".join(f.split()) for f in getattr(a, "fault", None) or []]
    if named:
        if a.role == card.get("builder") or min(len(f.split()) for f in named) < 3:
            raise Refused(f"The faults that the builder of task {a.task} plants are named by another role, each in three words or more: what is broken, and where")
        dump(f"listchecks/{a.task}--{a.role}--faults-{new_id(a.role)}.json", {"task": a.task, "kind": "faults", "by": a.role, "faults": named, "time": now()})
        journal(a.role, "list-faults", task=a.task)
        print(f"Recorded: {a.role} chose {len(named)} fault{'s' if len(named) > 1 else ''} for the builder of task {a.task} to plant (team.py prove ... --chosen-by {a.role}).")
        if card["status"] != "Specified" or a.role != card.get("reviewer"):
            return None   # the reading was before the start, or is another role's
    text, begun = list_hash(a.task), card["status"] != "Specified"
    if begun and (kind != "read" or a.traits_add):
        raise Refused(f"Task {a.task} has started: its list is frozen, and a change is an amendment (team.py criterion product-manager {a.task} ... --amend --reason ...)")
    record = {"task": a.task, "kind": kind, "hash": text, "by": a.role, "time": now()}
    if kind == "read":
        if a.role != card.get("reviewer"):
            raise Refused(f"The reviewer named on the card of task {a.task} ({card.get('reviewer') or 'none yet'}) reads its list before the assign; another role's reading does not count. When {a.role} is to review it, the coordinator names it first: team.py card {HUB} {a.task} --reviewer {a.role}")
        listed = criteria_of(a.task)
        if a.traits_add:
            from team_depth import final_traits
            save_list(a.task, listed["criteria"], **{**{k: v for k, v in listed.items() if k not in ("task", "criteria")},
                                                     **final_traits(card, listed, ",".join(dict.fromkeys([*(listed.get("traits") or []), *[t.strip() for t in a.traits_add.split(",")]])))})
        for one, question in criteria_of(a.task).get("probes") or []:
            print(f"PROBE {one}: {question}")
        print(f"Recorded: {a.role} has read the acceptance list of task {a.task} as it reads now." + (" The task has started, so the list stays as it is." if begun else " A change of the text needs a new reading."))
        dump(f"listchecks/{a.task}--{a.role}--{kind}-{text}.json", record)
        journal(a.role, "list-" + kind, task=a.task, hash=text)
        return emit("schedule", a.role) and None   # the last evidence of the start: the scheduler, when it is on, starts what can start
    elif a.role not in (HUB, "product-manager") and not (kind == "check" and kind_of(a.role) == "reviewer"):
        raise Refused("The product manager calls an acceptance list final (the coordinator where the project has no product manager); "
                      "its check is recorded by the coordinator, a reviewer or the product manager, never by the role that wrote the list")
    elif kind == "check":
        if criteria_of(a.task).get("by") == a.role:
            raise Refused(f"{a.role} wrote the last change of the acceptance list of task {a.task}, and a list is checked by a role that did not write it: "
                          f"team.py list-check {checker_for(card)} {a.task} --result pass|fail --evidence \"...\"")
        if a.result not in ("pass", "fail") or len((a.evidence or "").split()) < 3:
            raise Refused(f"A check names its result and what was checked: team.py list-check {a.role} {a.task} --result pass|fail --evidence \"<who checked it, and what was found>\"")
        record.update(result=a.result, evidence=a.evidence)
        print(f"Check of the acceptance list of task {a.task} recorded: {a.result}." + ("" if a.result == "pass" else " The list is not final and the task is not assigned until a check of the corrected text passes."))
    else:
        if points_lack(a.task):
            raise Refused(f"The acceptance list of task {a.task} is not final: {points_lack(a.task)}")
        last = [r for r in list_records(a.task, "check") if r.get("hash") == text][-1:]
        if not last or last[0].get("result") != "pass":
            raise Refused(f"The acceptance list of task {a.task} is not final: " + (f"its last check failed on {last[0].get('time')} ({last[0].get('by')}: {shorten(str(last[0].get('evidence')), 160)}). "
                          "Correct the list and check it again" if last else "the text as it reads now has no check (a change of the text clears an earlier pass). "
                          f"Check it: team.py list-check {checker_for(card)} {a.task} --result pass|fail --evidence \"...\""))
        from team_depth import final_traits
        listed = criteria_of(a.task)
        found = final_traits(card, listed, a.traits)
        if found:
            save_list(a.task, listed["criteria"], **{**{k: v for k, v in listed.items() if k not in ("task", "criteria")}, **found})
            print(f"Traits: {', '.join(found['traits']) or 'none, ' + found['traits_none']}." + "".join(f"\nPROBE {one}: {question}" for one, question in found["probes"]))
        from team_check import proved_elsewhere, unnamed
        for point, other, its, commit in proved_elsewhere(a.task, counted(a.task)):
            print(f"NOTE point {point} is proven already: task {other}, point {its}, on commit {commit}. When it asks nothing new, it is checked there and not built again: "
                  f"team.py criterion product-manager {a.task} --id {point} --moved-to {other} --reason \"proven there\"")
        from team_land import repository
        root = repository(None)
        for path, point in unnamed(card, counted(a.task), {c["task"]: c for c in records("card")}, lambda p: bool(root) and (Path(root) / p).exists()):
            print(f"NOTE point {point} names {path}, and the card of task {a.task} neither holds it nor adds to it. When the task changes it: team.py card {HUB} {a.task} "
                  f"--holds {quoted(','.join([*(card.get('holds') or []), path]))} (--adds where it only adds lines). When it only reads it, nothing is to do")
        print(f"The acceptance list of task {a.task} is final. Its reviewer reads it before the assign: team.py list-read {card.get('reviewer') or '<reviewer>'} {a.task}")
    dump(f"listchecks/{a.task}--{a.role}--{kind}-{text}.json", record)
    journal(a.role, "list-" + kind, task=a.task, hash=text, **({"result": a.result} if kind == "check" else {}))
    emit("schedule", a.role)   # any of the three records can be the last evidence of the start

