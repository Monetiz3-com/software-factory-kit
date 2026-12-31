"""The small records every role writes for itself: its status, a reflection, its inbox and acknowledgements;
and the coordinator's lessons and decisions."""
import json
from pathlib import Path

from team_core import HUB, ROOT, Refused, append, card_of, dump, emit, journal, lines_of, load, messages_of, new_id, now, on, open_messages, over, post, read_time, records, second, twice, there
from team_short import shorten


def cmd_status(a):
    old = load(ROOT / f"status/{a.role}.json") if (ROOT / f"status/{a.role}.json").exists() else {}
    need = a.needs_coordinator if a.needs_coordinator is not None else old.get("needs_coordinator", "no")
    record = {"role": a.role, "task": a.task or old.get("task", "none"), "step": a.step or old.get("step", "none"),
              "doing": a.doing or old.get("doing", ""), "next": a.next or old.get("next", ""),
              "blocked": a.blocked or old.get("blocked", "none"), "needs_coordinator": need,
              "notes": a.notes or old.get("notes", ""), "model": a.model or old.get("model", ""), "updated": now()}
    if not record["doing"] or not record["next"]:
        raise Refused("Give --doing and --next: what you are doing now and your next action")
    if record["task"] != "none" and a.role != HUB and card_of(record["task"])["held_by"] != a.role:
        raise Refused(f"You do not hold task {record['task']}. Work only on a task the coordinator gave you")
    same = (record["task"], record["step"]) == (old.get("task"), old.get("step"))
    if same and record["task"] == "none":   # work without a task of its own: the count starts again with another subject, or once the role wrote another record
        last = (ROOT / f"journal/{a.role}.jsonl").read_text().splitlines()[-1:] if (ROOT / f"journal/{a.role}.jsonl").exists() else []
        same = record["doing"] == old.get("doing") and bool(last) and json.loads(last[0]).get("event") == "status"
    if record["task"] != "none" or old.get("worked_on"):   # the tasks this role recorded work on: its own record of a pickup
        record["worked_on"] = ([t for t in old.get("worked_on", []) if t != record["task"]] + [record["task"]] * (record["task"] != "none"))[-50:]
    record["turns_on_step"] = old.get("turns_on_step", 0) + 1 if same else 1
    again = same and (record["doing"], record["next"]) == (old.get("doing"), old.get("next"))
    record["repeats"] = old.get("repeats", 0) + 1 if again else 0
    put_status(a.role, record)
    journal(a.role, "status", task=record["task"], step=record["step"], doing=record["doing"], model=record["model"])
    if a.task and a.task != "none":
        emit("began", a.role, a.task)   # a status on a task that the role holds says that it works on it
    print(f"Status of {a.role} written.")


def put_status(role, record):
    """The one place that writes a status record."""
    dump(f"status/{role}.json", record)


def worked_on(role, task, step):
    """The builder's own move from the pickup is its own record, kept in its status."""
    mine = ROOT / f"status/{role}.json"
    seen = load(mine) if mine.exists() else {"role": role, "task": task, "step": step, "doing": f"building task {task}", "next": "report with team.py finish",
                                             "blocked": "none", "needs_coordinator": "no", "updated": now()}
    put_status(role, {**seen, "worked_on": ([t for t in seen.get("worked_on", []) if t != task] + [task])[-50:]})


def put_ack(message, role, by):
    """The one place that writes an acknowledgement."""
    dump(f"acks/{message}--{role}.json", {"message": message, "role": role, "time": now(), "by": by})


def cmd_reflect(a):
    record = {"id": new_id(a.role), "time": now(), "role": a.role, "task": a.task, "step": a.step,
              "went_well": a.well, "went_wrong": a.wrong, "weakest_point": a.weakest, "lesson": a.lesson or "",
              "failed_approach": a.failed or "", "unverified": a.unverified or ""}
    told = getattr(a, "knows", None) or {}
    record.update({"expected": told["expected"], "happened": told["happened"]} if told else {})
    if record["lesson"]:
        record["settle"] = "owed"   # the coordinator says what becomes of it; a proposal of an earlier version does not carry this and is owed by nobody
        record["class"] = class_of(getattr(a, "class_", None), refuse=False)
    dump(f"reflections/{record['id']}.json", record)
    journal(a.role, "reflection", task=a.task, step=a.step, id=record["id"])
    print(f"Reflection {record['id']} written.")


def cmd_inbox(a):
    for m in open_messages(a.role):
        print(json.dumps(m, ensure_ascii=False))
    if not open_messages(a.role):
        print("Inbox empty.")


def before(role, day):
    """Every open message of before that day is acknowledged at once. What somebody still waits for stays open: a question, and the assign of a task the role holds."""
    import re
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
        raise Refused(f"--before takes a day, YYYY-MM-DD, not {day}")
    old = [m for m in open_messages(role) if m["time"] < day]
    asks = lambda m: m["type"] in ("question", "blocker", "escalation") or m["type"] == "assign" and there(f"tasks/{m['task']}.json") and card_of(m["task"])["held_by"] == role
    kept, gone = [m for m in old if asks(m)], [m for m in old if not asks(m)]
    for m in gone:
        put_ack(m["id"], role, "ack")
    if gone:
        journal(role, "ack", id=gone[-1]["id"], before=day, count=len(gone))
    print(f"{len(gone)} messages of before {day} acknowledged." + (f" {len(kept)} stay open, because somebody waits for them: {', '.join(m['id'] for m in kept[:8])}" if kept else ""))


def cmd_ack(a):
    if bool(a.id) == bool(a.before):
        raise Refused(f"Name one message (team.py ack {a.role} <id>), or a day: team.py ack {a.role} --before YYYY-MM-DD acknowledges every message of before it")
    if a.before:
        return before(a.role, a.before)
    if there(f"acks/{a.id}--{a.role}.json"):
        print(f"Message {a.id} was already acknowledged.")
        return
    if a.id not in {m["id"] for m in open_messages(a.role)}:
        raise Refused(f"{a.id} is not an open message for {a.role}")
    put_ack(a.id, a.role, "ack")
    journal(a.role, "ack", id=a.id)
    message = load(ROOT / f"messages/{a.id}.json")
    if message["refs"].get("for") == "read-tests":
        emit("tests-read", a.role, message["task"])   # a merged task waited for this reading
    print(f"Message {a.id} acknowledged.")


def cmd_clear(a):
    """The coordinator marks an agent as answered."""
    if not (ROOT / f"status/{a.agent}.json").exists():
        raise Refused(f"{a.agent} has recorded no status yet; there is nothing to clear")
    status = load(ROOT / f"status/{a.agent}.json")
    status["needs_coordinator"] = "no"
    put_status(a.agent, status)
    journal(HUB, "cleared", agent=a.agent)
    print(f"{a.agent} no longer waits for the coordinator.")


def prepared(task):
    """What a builder recorded about a task before it started: its info messages marked --ref for=prepare, oldest first."""
    return sorted((m for m in messages_of(task) if m.get("refs", {}).get("for") == "prepare"), key=lambda m: m["id"])


def assign(role, to, task, subject, refs, **more):
    """The one writer of an assign: it carries the ids of the rules in force for the role that gets it and for the task, so nobody
    types them and nobody forgets them. The brief of the receiver prints their text from the rule records."""
    card = load(ROOT / f"tasks/{task}.json") if (ROOT / f"tasks/{task}.json").exists() else None
    rules = [f"L{i + 1}" for i, l in enumerate(records("lesson")) if card and rule_applies(l, card, to)]
    return post(role, to, "assign", task, subject, refs, **more, **({"rules": rules} if rules else {}))


def rule_lines(role, tasks):
    """For each of these tasks, and each other one that asks something of this role now (an assign it has not acknowledged, or
    documents to record or check), the rules its newest assign to this role carries, with their text as the rule records hold it now."""
    lessons, newest = list(records("lesson")), {}
    for m in records("message"):
        if m["type"] == "assign" and m["to"] == role:
            newest[m["task"]] = m
    path = lambda t: ROOT / f"tasks/{t}.json"
    unread = {m["task"] for m in open_messages(role) if m["type"] == "assign"}
    tasks = list(tasks) + sorted(t for t in newest if t not in tasks and path(t).exists() and (t in unread or load(path(t)).get("step", "")[:1] == "7" and not over(load(path(t)))))
    text = lambda i: f"{i} (retired)" if lessons[int(i[1:]) - 1].get("retired") else f"{i}: {shorten(str(lessons[int(i[1:]) - 1].get('text', '')), 300)}"
    return [f"RULES of task {t}: " + "; ".join(text(i) for i in newest[t]["rules"] if int(i[1:]) <= len(lessons)) for t in tasks if newest.get(t, {}).get("rules")]


def rule_applies(rule, card, role=None):
    """True when this rule (an accepted lesson) holds for this card, and for this role when one is named: its scope names a component,
    a kind of card, depths, or kinds of role; "all" is every card but depth light."""
    from team_depth import depth_of
    from team_roles import kind_of
    if not in_force(rule):
        return False
    kind, _, names = (rule.get("scope") or "all").partition(":")
    names = [n.strip() for n in names.split(",") if n.strip()]
    if rule.get("retired"):
        return False
    if kind == "all":
        return depth_of(card) != "light"
    return {"component": bool(set(names) & set(card.get("components") or [])), "kind": (card.get("kind") or "code") in names, "depth": depth_of(card) in names,
            "role": role is None or kind_of(role) in names}.get(kind, False)


FORMS = ("The strongest form first: --as probe --trait <trait> (a question every card of that trait answers), --as gate --thing <duty of the depth table>, --as setting --thing <key>, "
         "--as test --check \"<path>\", --as text --why-text \"<why no machine can check it>\"")


def classes():
    """The closed list a proposal is sorted by: the traits of a card and the duties of the depth table."""
    from team_depth import DUTIES
    from team_probes import rows
    return [name for name, *_ in rows()] + [d for d in DUTIES if d not in ("probes",)]


def class_of(name, refuse=True):
    """The class that was named; "not sorted" when none was, or, at a hand-over, when it is not in the list: a report does not fail on a remark about it."""
    if name and name not in classes():
        text = f"{name} is no class of a lesson. The classes: {', '.join(classes())}"
        if refuse:
            raise Refused(text)
        print(f"NOTE {text}. The proposal is kept as not sorted")
    return name if name and name in classes() else "not sorted"


def in_force(rule):
    """True for a rule that the roles read: a lesson that became a probe, a gate or a setting is kept by the tool and read by nobody."""
    return not rule.get("retired") and rule.get("as") not in ("probe", "gate", "setting")


def replaced(a, lines):
    """The place of the rule that --instead-of names, or None."""
    n = int(a.instead[1:]) if a.instead and a.instead[:1] == "L" and a.instead[1:].isdigit() else 0
    if a.instead and not (1 <= n <= len(lines) and in_force(lines[n - 1])):
        raise Refused(f"{a.instead} is no rule in force. The rules: " + ", ".join(f"L{i + 1}" for i, l in enumerate(lines) if in_force(l)))
    return n - 1 if a.instead else None


def retire(a, lines, place, reason):
    if place is not None:
        append("lessons.jsonl", {"time": now(), "retires": f"{lines[place].get('time', '')}|{lines[place].get('text', '')}", "id": f"L{place + 1}", "reason": reason, "role": a.role})
        journal(HUB, "lesson-retired", id=f"L{place + 1}")


def become(a, lines):
    """A lesson that becomes a part of the tool: a question of a trait, a duty of the depth table, or a setting. The tool looks whether the thing is there."""
    from team_depth import DUTIES
    from team_settings import SETTINGS, config
    gone = replaced(a, lines)
    if a.form == "probe":
        from team_probes import add_row
        thing = add_row(a.trait, a.text, a.replaces)
    else:
        thing, names = (a.thing or "").strip(), DUTIES if a.form == "gate" else SETTINGS
        if thing.split(".")[0] not in names:
            raise Refused(f"{thing or '(nothing named)'} is no {'duty of the depth table' if a.form == 'gate' else 'setting of the tool'}. Name it with --thing: {', '.join(names)}")
        if a.form == "setting" and config().get(thing.split(".")[0]) in (None, {}, [], ""):
            raise Refused(f"The setting {thing} holds nothing yet. Set it first: team.py setting {HUB} --key {thing} --value ...")
    append("lessons.jsonl", {"role": a.role, "time": now(), "task": a.task or "none", "text": a.text, "from_owner": a.owner, "source": a.source or "", "check": f"{a.form} {thing}",
                             "scope": "", "cost": "", "as": a.form, "thing": thing, "class": class_of(a.class_ or (a.trait if a.form == "probe" else None))})
    journal(HUB, "lesson", task=a.task or "none")
    retire(a, lines, gone, f"L{len(lines) + 1} takes its place: {a.form} {thing}")
    print(f"Lesson L{len(lines) + 1} is a {a.form} now: {thing}. " + ("The next cards of this trait ask it; a card whose list is final keeps the questions it has." if a.form == "probe" else "Nobody has to remember it."))


def proposals():
    """The lessons that were proposed and that nobody accepted or refused, the oldest first. One accepted or refused lesson settles one proposal: the one with its text, else the oldest of its task."""
    left = [r for r in records("reflection") if r.get("settle")]
    for line in [*records("lesson"), *lines_of(ROOT / "lessons-refused.jsonl")] if left else []:
        mine = next((r for r in left if r["lesson"] == line.get("text")), None) or next((r for r in left if r["task"] == line.get("task") and r["time"] <= line.get("time", "")), None)
        left = [r for r in left if r is not mine]
    return left


def lessons_owed(role):
    """What was learned waits for nobody's memory: three open proposals, or one of yesterday, are owed by the coordinator."""
    from datetime import datetime, timezone
    left = proposals() if role == HUB else []
    if not left or len(left) < 3 and (datetime.now(timezone.utc) - read_time(left[0]["time"])).total_seconds() < 86400:
        return []
    return [f"lesson: {len(left)} proposed and not settled; the oldest is of {left[0]['role']} on task {left[0]['task']}: \"{shorten(left[0]['lesson'], 200)}\". Accept it (team.py lesson {HUB} --task {left[0]['task']} --text \"<the rule>\" --as probe|gate|setting|test|text ...) "
            f"or refuse it (team.py lesson {HUB} --refuse --task {left[0]['task']} --text \"<its text>\" --reason \"<why>\")"]


on("duties", lessons_owed)


def missed():
    """[(number of a text rule, tasks)] for each rule whose class was proposed again after it was written: as a sentence it did not hold."""
    asked, out = [r for r in records("reflection") if r.get("lesson") and r.get("class") not in (None, "not sorted")], []
    for i, l in enumerate(records("lesson") if asked else []):
        if in_force(l) and l.get("as") == "text":
            tasks = sorted({r["task"] for r in asked if r["class"] == l.get("class") and r["time"] > l["time"]})
            out += [(i + 1, tasks)] if tasks else []
    return sorted(out, key=lambda m: -len(m[1]))


def numbers(given, live, flag):
    """The places of the rules that --retire or --keep names: L3, several (L3,L9), a row (L3-L40) or all. Each has to be in force; in a row, those that are retired already are passed over."""
    import re
    out, names = [], [x.strip() for x in given.split(",") if x.strip()]
    for name in names:
        m = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", name)
        found = live if name == "all" else [i for i in live if int(m[1]) <= i + 1 <= int(m[2] or m[1])] if m else []
        if not found:
            raise Refused(f"{name} is no rule in force. The rules: " + ", ".join(f"L{i + 1}" for i in live[:40]) + (f" and {len(live) - 40} more" if len(live) > 40 else "") + ". Several: L3,L9 or L3-L40 or all")
        out += [i for i in found if i not in out]
    return sorted(out)


def cmd_lesson(a):
    """The coordinator accepts a lesson as a rule (with its scope), refuses a proposal, or retires a rule."""
    import re
    from team_settings import DEPTHS, setting
    lines = list(records("lesson"))   # the rules, each with its retirement; a rule keeps its number for good
    words = lambda t: set(re.findall(r"[a-z0-9]+", (t or "").lower()))
    if a.retire or a.refuse:
        if len((a.reason or "").split()) < 3:
            raise Refused("Say why: --reason \"<three words or more>\"")
    if a.retire:
        live = [i for i, l in enumerate(lines) if not l.get("retired")]
        out, kept = numbers(a.retire, live, "--retire"), numbers(a.keep, live, "--keep") if a.keep else []
        out = [i for i in out if i not in kept]
        for i in out:
            retire(a, lines, i, a.reason)
        if len(out) == 1:
            return print(f"Rule L{out[0] + 1} is retired: {shorten(lines[out[0]].get('text', ''), 120)}")
        return print(f"{len(out)} rules are retired; each keeps its number and its text in the records. {len(live) - len(out)} stay: " + (", ".join(f"L{i + 1}" for i in live if i not in out) or "none") + ".")
    if not a.text:
        raise Refused("Name the lesson: --text \"...\"")
    if a.refuse:
        append("lessons-refused.jsonl", {"time": now(), "task": a.task or "none", "text": a.text, "reason": a.reason})
        journal(HUB, "lesson-refused", task=a.task or "none")
        return print("The proposal is recorded as refused: it is no rule.")
    if a.form in ("probe", "gate", "setting"):
        return become(a, lines)
    if a.instead and not a.form:
        raise Refused(f"--instead-of names the rule that this replaces, and --as what it becomes: {FORMS}")
    if a.form == "text" and (a.why_text or "").strip():
        a.check = f"none: {a.why_text}"
    if not a.check or a.check.split(":")[0].strip().lower() == "none" and len(a.check.split(":", 1)[-1].split()) < 2:
        raise Refused(f"What does this lesson become? {FORMS}. A lesson names the check that now enforces it: add --check \"<path of the script or test>\", "
                      "or --check \"none: <why a machine cannot check it>\"")
    text_only = a.check.split(":")[0].strip().lower() == "none"
    if a.form and (a.form == "text") != text_only:
        raise Refused("A test is named with its path: --as test --check \"<path>\". A sentence says why a machine cannot check it: --as text --why-text \"<why>\"")
    from team_roles import code_folder
    if not text_only and code_folder(None) and not (Path(code_folder(None)) / a.check.split()[0]).exists():
        print(f"NOTE {a.check.split()[0]} is not in the code folder here: a rule that names a check which does not exist is a sentence")
    kind, _, names = (a.scope or "").partition(":")
    from team_roles import KIND_NAMES
    if kind == "role" and not set(n.strip() for n in names.split(",")) <= set(KIND_NAMES):
        raise Refused(f"A rule for a role names its kind: --scope role:<{'|'.join(KIND_NAMES)}>")
    if kind not in ("all", "component", "kind", "depth", "role") or kind != "all" and not names.strip() or kind == "depth" and not set(n.strip() for n in names.split(",")) <= set(DEPTHS):
        raise Refused("A rule says where it holds: --scope component:<name> | kind:<code|documents> | depth:<light|standard|deep> | role:<kind of role> | all. "
                      "A rule for every task costs every task: --scope all needs --cost \"<minutes per task>\", and does not hold for cards of depth light")
    if kind == "all" and not (a.cost or "").strip():
        raise Refused("A rule for every task says what it costs each task: add --cost \"<minutes per task>\", or give it a narrower --scope")
    gone = replaced(a, lines)
    live = [(i, l) for i, l in enumerate(lines) if in_force(l) and i != gone]
    for i, l in live:
        both = words(a.text) & words(l.get("text"))
        if words(a.text) and len(both) >= 0.8 * min(len(words(a.text)), len(words(l.get("text")) or {1})):
            raise Refused(f"This only says again what rule L{i + 1} says: \"{shorten(l.get('text', ''), 200)}\". Refuse the proposal (team.py lesson coordinator --refuse --text ... --reason ...) or retire L{i + 1} first")
    if len(live) >= setting("rules_max"):
        raise Refused(f"{len(live)} rules are in force and the limit is {setting('rules_max')} (setting rules_max): a new rule needs one retired first: team.py lesson coordinator --retire L<n> --reason \"...\" (many at once: --retire L3-L40, or --retire all --keep L<n>,L<n>)")
    append("lessons.jsonl", {"role": a.role, "time": now(), "task": a.task or "none", "text": a.text, "from_owner": a.owner, "source": a.source or "", "check": a.check,
                             "scope": a.scope, "cost": a.cost or "", "as": "text" if text_only else "test", "class": class_of(a.class_)})
    retire(a, lines, gone, f"L{len(lines) + 1} takes its place")
    journal(HUB, "lesson", task=a.task or "none")
    print(f"Rule L{len(lines) + 1} written" + (f" for {a.scope}." if kind != "all" else " for every task but those of depth light: every role reads it in its brief."))


def cmd_decide(a):
    from team_effect import fields
    effect = fields(a)
    first = twice("decision", {"task": a.task or "none", "question": a.question, "decision": a.decision, "decided_by": a.by, **effect})
    if first:
        raise Refused(f"This decision is recorded already, a moment ago: {first}. It is not written twice")
    append("decisions.jsonl", {"time": now(), "at": second(), "task": a.task or "none", "asked_by": a.asked_by, "question": a.question,
                               "decision": a.decision, "reason": a.reason, "decided_by": a.by, "role": a.role, **effect})   # role: the writer of the record; --by: whose decision it is
    journal(HUB, "decision", task=a.task or "none")
    n = len(list(records("decision")))
    print(f"Decision D{n} written." if a.task else f"Decision D{n} written for the whole project: every role reads it in its brief.")
    if a.task and effect:
        emit("decided", a.task)   # what still has to be done for it is said at once


def refs_of(pairs):
    bad = [p for p in pairs if "=" not in p]
    if bad:
        raise Refused(f"--ref is written as name=value, for example --ref pr=12; got {bad}")
    return dict(p.split("=", 1) for p in pairs)


def cmd_note(a):
    """A note any agent leaves on a task for whoever works on it next. It asks nothing of anyone."""
    if a.task != "none":
        card_of(a.task)
    elif not a.kind:
        raise Refused("Give a project planning note a --kind, such as question or proposal")
    record = {"id": new_id(a.role), "time": now(), "role": a.role, "task": a.task, "text": a.text,
              "refs": refs_of(a.ref)}
    if a.kind:
        record["kind"] = a.kind
    dump(f"notes/{record['id']}.json", record)
    journal(a.role, "note", task=a.task, id=record["id"])
    print(f"Note {record['id']} written on task {a.task}.")
