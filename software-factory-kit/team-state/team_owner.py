#!/usr/bin/env python3
"""What goes to the owner, and what the owner limits. Agents never ask the owner in their own chat: a question,
a blocker or a refused command goes to the coordinator as a record. The coordinator settles it, or records one
question for the owner here and asks it in the coordinator's chat. The owner's answer is stored in the owner's words."""
from datetime import datetime, timezone

from team_agent import agent_state, seen_now
from team_core import ago, emit, HUB, ROOT, Refused, dump, journal, lines_of, load, new_id, now, open_by_role, read_time, records, over, STALE_AFTER, STEPS, replied
from team_settings import settings, save as save_settings, config, limit_tasks
from team_permit import asked as permission, border, lines as permit_lines, owner_questions, question, taken_back, used
from team_rest import ordered, paused, resting
from team_short import shorten


def holds_of(question):
    """What a question holds until its answer: its task, the roles named as waiting, all work, or nothing. A question of version 3.0 does not say it: its
    default applied until the answer, so it holds nothing (the upgrade writes that down once: old_questions)."""
    return question.get("holds") or "none"


def holding(task=None):
    """The open questions that hold work; with a task, those that hold it. What a question does not hold goes on under its default.
    The limit on open questions, the start of a card, the next move of a card and the list of what waits for a person all ask here."""
    live = lambda t: (ROOT / f"tasks/{t}.json").exists() and not over(load(ROOT / f"tasks/{t}.json"))
    return [q for q in owner_questions() if holds_of(q) in ("all", "roles") and task is None or holds_of(q) == "task" and task in (None, q["task"]) and live(q["task"])]


def old_questions():
    """Asked once by an upgrade: the open questions of version 3.0 say from now on what they hold, which is what they meant: the
    default applies until the answer. One line for each, for the owner."""
    found = [q for q in owner_questions() if not load(ROOT / f"owner/{q['id']}.json").get("holds")]
    for q in found:
        dump(f"owner/{q['id']}.json", {**load(ROOT / f"owner/{q['id']}.json"), "holds": "none"})
    return [f"  {q['id']}{', task ' + q['task'] if q['task'] != 'none' else ''}: {shorten(q['question'], 160)} Until the answer: {shorten(q['default'], 120)}" for q in found]


def frees(question, cards, behind=None):
    """How many tasks wait for the answer: none, those behind its task, those of the roles it names, or every open one."""
    kind = holds_of(question)
    if kind == "roles":
        return sum(c["held_by"] in question.get("roles", []) and not over(c) for c in cards)
    behind = (emit("impact", cards) or [{}])[0] if behind is None and kind == "task" else behind
    return {"none": 0, "all": sum(not over(c) for c in cards)}.get(kind) if kind != "task" else behind.get(question["task"], 0)


def limit_reason():
    """Why the questions to the owner let no card start now, as (reason, what to do), or None."""
    held, most = holding(), settings().get("owner_items_max", 5)
    every = [q for q in held if holds_of(q) == "all"]
    if not every and len(held) < most:
        return None
    cards = list(records("card"))
    behind = (emit("impact", cards) or [{}])[0]
    first = max(every or held, key=lambda q: frees(q, cards, behind))
    if every:
        return f"question {first['id']} to the owner holds all work: {shorten(first['question'], 160)}", "Ask the owner for this answer first"
    return (f"{len(held)} questions wait for the owner and hold work (limit {most})",
            f"Starting more work would add to the pile. Ask the owner for the answers first; the answer to {first['id']}{', task ' + first['task'] if first['task'] != 'none' else ''}, frees the most: {frees(first, cards, behind)} tasks behind it")


def question_line():
    """The wall before the team stands at it: from two below the limit on."""
    held, most = len(holding()), settings().get("owner_items_max", 5)
    return f"OWNER QUESTIONS {held} of {most} that hold work: at {most} no new card starts" if held >= max(most - 2, 1) else ""


def waiting(cards=None, messages=None, agents=None):
    """The tasks, the roles and the messages that wait for a person: the entries of the list below. Nothing is owed for them until their record is there."""
    return held_by_person(person_list(cards, messages, agents, calls=False))


def held_by_person(entries):
    items = [e for e in entries if e["kind"] != "start"]   # a role that never started owes nothing anyway, and its first turn is its own
    return {e["task"] for e in items if e.get("holds") != "none"} - {"none"}, set(resting()) | {r for e in items if e.get("holds") != "none" for r in e["roles"]}, {e["id"] for e in items if e["id"]}


def pressed(message):
    """True once the sender of a blocker for a person went on: it recorded a status without a blocker, or a hand-over, on that task after it."""
    seen, role = False, message["from"]
    for e in lines_of(ROOT / f"journal/{role}.jsonl"):
        if seen and e.get("task") == message["task"] and (e["event"] == "sent" and e.get("type") == "handover" or e["event"] == "status"):
            return load(ROOT / f"status/{role}.json").get("blocked", "none") == "none"
        seen = seen or e["event"] == "sent" and e.get("id") == message["id"]
    return False


def person_list(cards=None, messages=None, agents=None, calls=True):
    """The one list of what waits for a person: what to do, in which chat, since when and how many tasks stand behind it, the
    word on the goal first, for all work waits for it, then the largest number, the oldest first among equals. An entry goes by a record: the owner's answer, a reply, or the next
    record of the role that waited. `calls`: also what the parts above know (event "calls"): a chat that a person has to wake or change, a word that is wanted and holds nothing."""
    from team_check import blockers
    cards, messages, agents = [list(records(kind)) if given is None else given for kind, given in (("card", cards), ("message", messages), ("status", agents))]
    behind, by, out = (emit("impact", cards) or [{}])[0], {c["task"]: c for c in cards}, []

    def add(kind, do, since="", task="none", chat=HUB, roles=(), one="", **more):
        held = [behind.get(c["task"], 0) + 1 for c in cards if c["held_by"] in roles and not over(c)] if task == "none" else []
        out.append({"kind": kind, "do": do, "chat": chat, "since": since, "task": task, "roles": list(roles), "id": one, "behind": behind.get(task, 0) if task != "none" else max(held, default=0), **more})
    questions = owner_questions()
    for q in questions:
        add("answer", f"answer {q['id']}" + (f", task {q['task']}" if q["task"] != "none" else "") + f": {q['question']} Recommended: {q['recommend']}. Until then: {q['default']}",
            q.get("time", ""), q["task"], roles=q.get("roles", []), holds=holds_of(q), question=q["id"])
        out[-1]["behind"] = frees(q, cards, behind) if holds_of(q) != "none" or q["task"] != "none" else out[-1]["behind"]
    asked = {q["task"] for q in questions if holds_of(q) == "task"}
    for c in person_waits(cards):
        if c["task"] not in asked and c.get("blocked", "none") == "none" and not blockers(c, cards):
            add("step", f"do the step of task {c['task']} that only a person can do: {c['person_step']}. Say it there when it is done", c.get("updated", ""), c["task"])
    for c in cards:
        if c["held_by"] == HUB and c.get("blocked", "none") != "none" and c["task"] not in asked and not over(c):
            add("clear", f"clear what blocks task {c['task']}: {c['blocked']}", c.get("updated", ""), c["task"])
    ended = replied(messages)
    for m in messages:
        if m.get("person") and m["from"] not in resting() and m["id"] not in ended and not pressed(m):
            add("press", f"open the chat of {m['from']} and {m['person']}", m["time"], m["task"] if m["task"] in by else "none", m["from"], [m["from"]], m["id"])
    from team_roles import folder_command
    seen, rules = seen_now(cards, messages, agents), config().get("rules") or "CLAUDE.md"
    for role in sorted(set(config().get("roles") or {}) | set(open_by_role(messages))):
        if role != HUB and agent_state(role, seen)[0] == "not started":
            from team_roles import codex_role
            how = (f"run {folder_command(role)} and start the installed role with the command it prints" if codex_role() else
                   f"start the chat of {role} ({folder_command(role)} makes its folder) with: You are {role}. Read {rules} and begin")
            add("start", how, "", chat=role, roles=[role])
    for kind, role, do, since, task, *holds in [x for found in emit("calls", cards, messages, agents, held_by_person(out)) for x in found] if calls else []:
        add(kind, do, since, task, role, [role], **({"holds": holds[0]} if holds else {}))
    return sorted(out, key=lambda e: (e["kind"] != "goal", -e["behind"], e["since"] or "9", e["do"]))


def owner_texts(items, most=8):
    """The same list in whole sentences, for the first part of the owner's page: the questions, then what else a person has to do."""
    asked = {q["id"]: q for q in owner_questions()}
    whole = lambda text: text if text[-1:] in tuple("?.!]") else text + "."
    out = [(f"Task {q['task']}: " if q["task"] != "none" else "") + f"{whole(q['question'])} Recommended: {q['recommend']}. Until your answer: {q['default']}. Answer in the chat of the coordinator."
           for q in (asked[e["question"]] for e in items if e["kind"] == "answer")]
    rest = [e for e in items if e["kind"] != "answer"]
    out += [whole(e["do"][:1].upper() + e["do"][1:] + ("" if e["chat"] in e["do"] else f" (in the chat of {e['chat']})")) for e in rest[:most]]
    return out + ([f"{len(rest) - most} more stand in the table \"Waits for a person\" below."] if len(rest) > most else [])


def person_lines(items, most=8):
    """The list in words, for the brief, the cycle and team.py due."""
    if not items:
        return []
    out = [f"WAITS FOR A PERSON {len(items)}"]
    for e in items[:most]:
        one = e["behind"] == 1
        n = f"{e['behind']} task{'' if one else 's'} "
        facts = ["" if e["chat"] in e["do"] else f"in the chat of {e['chat']}", f"for {ago(e['since'])}" if ago(e["since"]) else "",
                 (n + (f"wait{'s' if one else ''} for this answer" if e["kind"] == "answer" else "behind it")) if e["behind"] else "", f"{', '.join(e['roles'])} waits for it" if e["kind"] == "answer" and e["roles"] else ""]
        if e.get("holds") == "none" and e.get("question") and (read_time(e["since"]) or datetime.now(timezone.utc)) < datetime.now(timezone.utc) - STALE_AFTER:
            facts.append(f"under its default since {e['since']}; ask once more, or record that it stands: team.py owner {HUB} --default-stands {e['question']}")
        text = [f for f in facts if f]
        out.append("  " + shorten(e["do"], 420) + (f" ({'; '.join(text)})" if text else ""))
    return out + ([f"  and {len(items) - most} more: the page lists them all"] if len(items) > most else [])


def person_waits(cards):
    """Open cards that hold a step only a person can do, while no answer of the owner on that task is recorded.
    A builder cannot do the step, so such a card is not offered for assignment and does not move on: the owner is asked first."""
    asked = [c for c in cards if c.get("person_step") and not over(c)]
    questions = owner_questions(open_only=False) if asked else []
    answered = {q["task"] for q in questions if q["answer"] is not None and not q["stands"]}
    waiting = []
    for card in asked:
        step = card["person_step"]
        explicit = step.startswith("permission: ")
        if explicit:
            from team_permit import use
            try:
                use(step[len("permission: "):].strip(), card["task"])
            except Refused:
                waiting.append(card)
        elif card["task"] not in answered:
            waiting.append(card)
    return waiting


def hold(card, memo=None):
    """The gate: may this task move now? Every word of the owner, block or step of a person that holds it, as (kind, why, what to do);
    nothing when it may. Everything that moves a task or its code asks here: its start (team_start), the scheduler and route
    (team_route), the candidate and the development branch (team_train), the merge record (team_gate), a card moved by hand (team_plan);
    and what is owed (team_due) and counted as started (team_load) goes by the same answer. `memo`: what a caller that asks for many cards lets this function keep."""
    task, memo = card["task"], {} if memo is None else memo
    if "paused" not in memo:
        memo.update(paused=paused(), only=limit_tasks(), held={**{"every task" if q["holds"] == "all" else q["task"]: q for q in holding() if q["holds"] != "roles"}, "roles": [q for q in holding() if q["holds"] == "roles"]})
    if memo["paused"]:
        yield "pause", "the team is paused by the owner: no card starts, no code is merged and the tool makes no routine move", ""
    if card.get("blocked", "none") != "none":
        yield "blocked", f"it is blocked: {card['blocked']}", f"Clear it first: team.py card {HUB} {task} --blocked none"
    if memo["only"] and task not in memo["only"]:
        said = (config().get("only_said") or {}).get("owner_said")
        yield "limit", (f"the owner limited the work to tasks {config().get('only')}" + (f' ("{said}")' if said else "")
                        + f"; task {task} is not one of them and none of them needs it: it waits until the owner lifts the limit"), ""
    joins = [q for q in memo["held"].get("roles", []) if card["held_by"] in q.get("roles", [])] if card.get("step") == STEPS[5] else []   # the join is the work of the role that is asked to wait
    for q in [q for q in (memo["held"].get("every task"), memo["held"].get(task), *joins) if q][:1]:
        yield "question", (f"question {q['id']} to the owner holds all work: {shorten(q['question'], 160)}" if q["holds"] == "all" else f"question {q['id']} to the owner holds what {card['held_by']} does: {shorten(q['question'], 160)}" if q in joins else f"question {q['id']} on it waits for the owner's answer"), (
            f"The answer is recorded with team.py owner {HUB} --answer {q['id']} --text \"<the owner's words>\"; a question that should not hold the task is asked with --holds none")
    for number, dev, do in (x for found in emit("off", card) for x in found):
        yield "off", f"decision D{number} says that its work stays off {dev}", do
    if person_waits([card]):
        yield "person", f"it needs a person ({card['person_step']})", f"The coordinator asks the owner first: team.py owner {HUB} --ask \"...\" --recommend \"...\" --default \"...\" --task {task}"


def hold_text(card, memo=None):
    """The first of them in one text, with what to do; "" when the task may move."""
    return next((why + (f". {do}" if do else "") for _, why, do in hold(card, memo)), "")


def close(qid, text, event="owner-default", **more):
    """The one record that closes a question without a word of the owner: it says so itself, and it is never counted as the owner's answer."""
    dump(f"owner/{qid}--answer.json", {"id": qid, "text": text, "default_stands": True, **more, "by": HUB, "time": now()})
    journal(HUB, event, id=qid)


def cmd_owner(a):
    """The coordinator records a question for the owner (--ask), or the owner's answer in the owner's words (--answer)."""
    if a.role != HUB:
        raise Refused("Only the coordinator records questions for the owner. Send yours to the coordinator: "
                      "team.py send <role> --to coordinator --type question --subject ... --need ...")
    delegate = getattr(a, "delegate_to", None)
    if delegate and (not a.answer or a.ask or delegate not in (settings().get("roles") or {})):
        raise Refused("--delegate-to requires an owner answer and a registered role")
    if any(emit("owner-word", a)):   # closed by an earlier decision, or one word for a group (team_except)
        return
    if a.ask:
        if not a.recommend or not a.default:
            raise Refused("Give --recommend (what you would do and why) and --default (what happens safely until the owner answers)")
        if a.holds == "roles" and not a.waiting:
            raise Refused("A question that holds roles names them: --waiting <role>,<role>")
        if a.holds == "task" and not a.task:
            raise Refused("A question that holds a task names it: --task NN")
        limits, more = permission(a), next(iter(emit("owner-fields", a)), {})
        qid = "Q" + new_id(HUB)
        asked = {"id": qid, "task": a.task or "none", "question": a.ask, "options": a.options or "",
                                   "recommend": a.recommend, "default": a.default, "time": now(),
                                   "roles": [r.strip() for r in (a.waiting or "").split(",") if r.strip()]}
        asked.update(limits, **more, **({"about": a.about} if a.about else {}))
        if limits:
            asked["question"] += f" [Permission: {border(asked)}]"   # wherever the question is shown, its border is
        asked["holds"] = a.holds or more.get("holds") or ("task" if a.task else "roles" if asked["roles"] else "none")
        dump(f"owner/{qid}.json", asked)
        journal(HUB, "owner-ask", id=qid, task=a.task or "none")
        behind = frees(asked, list(records("card")))   # computed, never written into the question
        print(f"Question {qid} recorded. " + (f"{behind} tasks wait for this answer. " if behind else "") + "Ask the owner in this chat, in one short message: the question, the options, "
              "your recommendation. Until the answer, the default applies.\n"
              + {"none": "It holds nothing: work goes on under the default", "all": "It holds all work: no card starts before the answer", "task": f"It holds task {a.task}", "roles": f"It holds what {a.waiting} owes"}[asked["holds"]]
              + ("" if a.holds else " (say otherwise with --holds none, task, roles or all)") + ".")
    elif a.answer:
        if not (ROOT / f"owner/{a.answer}.json").exists() or not a.text:
            raise Refused("Give the id of a recorded question and --text with the owner's own words")
        if (ROOT / f"owner/{a.answer}--answer.json").exists():
            raise Refused(f"Question {a.answer} already has an answer. A new question gets a new record")
        asked = load(ROOT / f"owner/{a.answer}.json")
        permit = asked.get("permit") or asked.get("about") == "main"   # what opens something is a fixed yes or no: the owner's words are kept beside it and never read for it
        if bool(permit) != bool(a.given):
            raise Refused(f"Question {a.answer} asks for {'a permission' if asked.get('permit') else 'the main branch'}: say whether the owner gave it, --given yes|no, beside the owner's words" if permit else
                          f"--given belongs to a question for a permission or about the main branch, and {a.answer} is none")
        what = next(iter(emit("sensitive", asked)), "") if a.given != "no" else ""   # a no needs no proof: it opens nothing
        who = next(iter(emit("typed", HUB, a.text, what, asked.get("time", "")) if what else emit("origin", HUB, a.text, asked.get("time", ""))), None)
        answer = {"id": a.answer, "text": a.text, "time": now(), **({"given": a.given} if permit else {}), **({"origin": who} if who else {})}
        if delegate:
            answer["delegate_to"] = delegate
        dump(f"owner/{a.answer}--answer.json", answer)
        journal(HUB, "owner-answer", id=a.answer)
        print(f"Answer to {a.answer} recorded{', ' + who['kind'] if who else ''}. Apply it no wider than the question, then tell the roles that waited.")
    elif a.withdraw:
        withdraw(a)
    elif a.default_stands:
        q = next((q for q in owner_questions() if q["id"] == a.default_stands), None)
        if not q:
            raise Refused(f"{a.default_stands} is no open question")
        if holds_of(q) != "none":
            raise Refused(f"Question {q['id']} holds work, so only the owner's answer closes it")
        if (read_time(q["time"]) or datetime.now(timezone.utc)) > datetime.now(timezone.utc) - STALE_AFTER:
            raise Refused(f"Question {q['id']} was asked less than a day ago: leave the owner the time to answer. The work goes on under its default")
        close(q["id"], "checked: default stands")
        print(f"Question {q['id']} closed: its default stands ({q['default']}). This is your record, not the owner's word.")
    else:
        for q in owner_questions(open_only=False):
            print(f"{q['id']} task {q['task']}: {q['question']} | recommend: {q['recommend']} | default: {q['default']} | "
                  f"answer: {q['answer'] if q['answer'] is not None else 'open'}")
            for line in permit_lines(q):
                print(line)


def withdraw(a):
    """The owner takes a permission back."""
    q = question(a.withdraw)
    if not (a.text or "").strip():
        raise Refused(f"A permission is taken back in the owner's own words: team.py owner {HUB} --withdraw {q['id']} --text \"<the owner's words>\"")
    if taken_back(q["id"]):
        raise Refused(f"The permission of {q['id']} was taken back already")
    dump(f"owner/{q['id']}--withdrawn.json", {"id": q["id"], "text": a.text, "time": now()})
    journal(HUB, "owner-withdraw", id=q["id"])
    print(f"The permission of {q['id']} is taken back: {border(q)}. " + (f"It was used {len(used(q['id']))} times; tell those roles." if used(q["id"]) else "Nobody used it."))


def cmd_only(a):
    """Store the owner's limit (--tasks 01,02: work only on these tasks and on what they need) or lift it (--lift).
    Both carry --owner-said with the owner's words, which every role then reads in its brief."""
    if a.role != HUB or not (a.owner_said or "").strip():
        raise Refused("Only the coordinator stores the limit, with --owner-said \"<the owner's words>\"; a blank text is no word")
    tasks = [t.strip() for t in (a.tasks or "").split(",") if t.strip()]
    lift = f'team.py only {HUB} --lift --owner-said "<the owner\'s words>"'
    if a.lift and tasks:
        raise Refused("Give --tasks to set the limit or --lift to lift it, not both")
    if any(t.lower() == "none" for t in tasks):
        raise Refused(f"none is not a task. The limit is lifted with: {lift}")
    if not a.lift and not tasks:
        raise Refused(f'Name the tasks of the limit: team.py only {HUB} --tasks 01,02 --owner-said "<the owner\'s words>". The limit is lifted with: {lift}')
    missing = [t for t in tasks if not (ROOT / f"tasks/{t}.json").exists()]
    if missing:
        raise Refused(f"There is no task {', '.join(missing)}: a limit names tasks that have a card. Nothing was written")
    cfg = config()
    cfg["only"] = tasks
    cfg["only_said"] = {"owner_said": a.owner_said, "time": now(), "tasks": tasks}   # kept after a lifting: every role reads it in its brief
    save_settings(cfg)
    journal(HUB, "only", tasks=tasks, owner_said=a.owner_said)
    print((f"Limit stored: only tasks {tasks}, and what they need." if tasks else "Limit lifted: every ready task may start.")
          + " Save, so that every role sees it.")
    emit("schedule", a.role)


def limit_line():
    """The one line every role reads about the owner's limit or its lifting, with the owner's words and the time. Empty when none was ever set."""
    cfg = config()
    said, only = cfg.get("only_said") or {}, cfg.get("only") or []
    if only:
        return f"OWNER LIMIT ({said.get('time', 'time not recorded')}): only tasks {only}" + (f": \"{said['owner_said']}\"" if said.get("owner_said") else "") \
            + ". This record is the owner's word for every role."
    return (f"OWNER LIMIT LIFTED ({said.get('time', '')}): \"{said.get('owner_said', '')}\". This record is the owner's word for every role: "
            "a limit the owner gave earlier, in this chat or any other, no longer holds.") if said else ""


def answer_origin(qid):
    """Who wrote the answer to this question, or None."""
    path = ROOT / f"owner/{qid}--answer.json"
    return load(path).get("origin") if path.exists() else None


def word_of(text):
    """The owner's words as they are recorded: the text itself, or, where it is the id of a recorded question, the owner's answer to it."""
    text = (text or "").strip()
    asked = next((q for q in owner_questions(open_only=False) if q["id"] == text), None)
    if asked and (asked["answer"] is None or asked["stands"]):
        raise Refused(f"Question {text} has no answer of the owner yet, so it is no word of the owner")
    return f"{asked['answer']} (question {text})" if asked else text


def cmd_pause(a):
    """Store the owner's word to stop, for the whole team or for some roles (--roles), until team.py resume or until a time (--until):
    nothing is due from who rests, and it gets no work. The coordinator lets a role rest by its own order too (--roles with --reason): that is
    recorded as its order, and it ends no rest that the owner ordered."""
    names, why = [r.strip() for r in (a.roles or "").split(",") if r.strip()], " ".join((a.reason or "").split())
    if a.role != HUB or not (a.owner_said or "").strip() and not why:
        raise Refused("Only the coordinator pauses or resumes the team, with --owner-said \"<the owner's words>\"; a blank text is no word. "
                      f"A role rests by the {HUB}'s own order with --roles <role> --reason \"<why>\"")
    if why and (a.owner_said or not a.roles or len(why.split()) < 3):
        raise Refused(f"--reason \"<three words or more>\" is the {HUB}'s own order for the roles it names (--roles), without --owner-said. The whole team rests by the owner's word alone")
    cfg, resume, said = settings() or config(), a.command == "resume", word_of(a.owner_said)
    known = set(config().get("roles") or {}) | {s["role"] for s in records("status")}
    strange = [r for r in names if r not in known]
    if a.roles is not None and (strange or not names):
        raise Refused(f"--roles names roles of this team, one of {', '.join(sorted(known - {HUB}))}. Nothing was written")
    if HUB in names:
        raise Refused(f"The {HUB} hears the owner's next word, so it does not rest alone: pause the whole team (without --roles), or the other roles")
    until, rest = read_time(a.until) if a.until else None, {"reason": why, "time": now()} if why else {"owner_said": said, "time": now()}
    if a.until and (resume or until is None or until <= datetime.now(timezone.utc)):
        raise Refused("--until is the time a pause ends, YYYY-MM-DD HH:MM in UTC, later than now. Nothing was written")
    if a.until:
        rest["until"] = until.strftime("%Y-%m-%d %H:%M UTC")
    kept = cfg.get("paused") or {}
    if resume and names and set(names) - set(resting()):
        raise Refused(f"{', '.join(sorted(set(names) - set(resting())))} does not rest by itself{': the whole team is paused, and team.py resume without --roles ends that' if paused() else ''}. Nothing was written")
    if resume and not names and not paused():
        raise Refused("The team is not paused. Nothing was written" + (f". These roles rest: {', '.join(sorted(resting()))}; name who goes on: team.py resume {HUB} --roles <role>,<role> --owner-said \"...\"" if resting() else ""))
    owners = sorted(r for r in names if why and r in resting() and not ordered(resting()[r]))
    if owners:
        raise Refused(f"{', '.join(owners)} rests by the owner's word, and only the owner's word changes that: --owner-said \"<the owner's words>\". Nothing was written")
    if resume:
        kept = {**{k: v for k, v in kept.items() if names or k == "roles"}, "roles": {r: v for r, v in (kept.get("roles") or {}).items() if r not in names}}
    elif names:
        kept = {**kept, "roles": {**(kept.get("roles") or {}), **{r: rest for r in names}}}
    else:
        kept = {**rest, "roles": kept.get("roles") or {}}
    cfg["paused"] = {k: v for k, v in kept.items() if k != "roles" or v}
    if not cfg["paused"]:
        del cfg["paused"]
    save_settings(cfg)
    journal(HUB, a.command, **({"reason": why} if why else {"owner_said": said}), **({"roles": names} if names else {}), **({"until": rest["until"]} if a.until else {}))
    who = ", ".join(names)
    print((f"Resumed{': ' + who if names else ''}: what is due is due again." if resume else "\n".join(paused(r) for r in names) if names and not paused() else paused() or f"{who} rests.") + " Save, so that every role sees it.")
    if resume and not names and resting():
        print(f"Still at rest: {', '.join(sorted(resting()))}.")
    if resume and not paused():
        from team_settings import auto
        held = [c for c in records("card") if c["status"] in ("In progress", "In review", "Closed") and c["held_by"] == HUB] if auto() and not names else []
        if held:   # records that came in during the pause moved no card further than to the coordinator
            print("These cards waited with the coordinator while the team was paused; route each one step on (team.py card): "
                  + "; ".join(f"task {c['task']} at '{c['step']}'" for c in held[:20]) + ".")
        emit("schedule", a.role)
