"""The owner decides only what needs a decision. What an earlier decision or a record answers already is closed by naming it (--covered-by). A small thing goes by its default on a day that is named, unless the owner
objects (--object-by). Questions that belong together are one proposal (--group), and one word settles them: approve, changes or return. None of this touches money, a permission or the main branch: these are asked
one by one, and only the owner's own answer closes them. A question closed here is never counted as the owner's word."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as Namespace

from team_core import HUB, ROOT, Refused, emit, journal, load, on, read_time, records
from team_owner import close, cmd_owner, holds_of, owner_questions
from team_short import shorten

DAY = timedelta(hours=24)


def of(qid):
    path = ROOT / f"owner/{qid}.json"
    if not path.exists():
        raise Refused(f"There is no question {qid}")
    return load(path)


def grave(q):
    """What of the owner's own this question is about: money, a permission or the main branch; else ""."""
    return next(iter(emit("sensitive", q)), "")


def fields(a):
    """The fields that a new question carries for this, checked before it is written."""
    if a.object_by:
        until = read_time(a.object_by)
        if not until or until < datetime.now(timezone.utc) + DAY - timedelta(minutes=1):
            raise Refused("--object-by is the time at which the default is taken, YYYY-MM-DD HH:MM in UTC, a day from now or later: the owner gets the time to object")
        if grave({"question": a.ask, "options": a.options, "permit": a.permit, "about": a.about}) or a.holds not in (None, "none"):
            raise Refused("Money, a permission, the main branch and whatever holds work wait for the owner's own answer: they have no default that is taken by itself")
    return {**({"object_by": a.object_by} if a.object_by else {}), **({"group": a.group} if a.group else {}), **({"holds": "none"} if a.object_by else {})}


def cover(a):
    """An open question that a recorded decision, an answer or a file of the project settles already."""
    q, by = of(a.answer), a.covered_by.strip()
    if a.role != HUB or (ROOT / f"owner/{q['id']}--answer.json").exists():
        raise Refused("The coordinator closes an open question by naming what answers it already")
    if grave(q):
        raise Refused(f"This question is about {grave(q)}: an earlier word does not cover it. The owner answers it")
    decided = list(records("decision"))
    text = decided[int(by[1:]) - 1]["decision"] if by[:1] == "D" and by[1:].isdigit() and 0 < int(by[1:]) <= len(decided) else \
        next((x["answer"] for x in owner_questions(open_only=False) if x["id"] == by and x["answer"] is not None and not x["stands"]), None)
    if not text:
        raise Refused(f"{by} is no recorded decision (D<n>) and no question that the owner answered (Q...), so it covers nothing")
    close(q["id"], f"covered by {by}: {text}", "owner-covered", covered_by=by)
    print(f"Question {q['id']} is closed: {by} answers it already ({shorten(text, 200)}). This is your record, not a new word of the owner.")


def group(name):
    return [q for q in owner_questions() if of(q["id"]).get("group") == name]


def settle(a):
    """One word of the owner for a group of questions."""
    mine = group(a.answer_group)
    if a.role != HUB or not mine or not a.verdict or not (a.text or "").strip():
        raise Refused(f"One answer for a group: team.py owner {HUB} --answer-group <name> --verdict approve|changes|return --text \"<the owner's words>\". Open in it: {', '.join(q['id'] for q in mine) or 'none'}")
    but = dict(x.split("=", 1) for x in a.but or [] if "=" in x)
    if set(but) - {q["id"] for q in mine} or (a.verdict == "changes") != bool(but):
        raise Refused("With changes, each question that is answered in another way than recommended is named: --but <question>=\"<the answer>\"; the other two verdicts carry none")
    if a.verdict == "return":
        journal(HUB, "group-returned", group=a.answer_group, owner_said=a.text)
        return print(f"The proposal {a.answer_group} goes back: {len(mine)} questions stay open. Work it over, then ask again with what changed.")
    alone = [q for q in mine if grave(of(q["id"]))]
    for q in [q for q in mine if q not in alone]:
        cmd_owner(Namespace(**{**vars(a), "answer": q["id"], "answer_group": None, "text": but.get(q["id"]) or f"{a.text} (as recommended: {q['recommend']})"}))
    if alone:
        each = "; ".join(f"{q['id']} ({grave(of(q['id']))})" for q in alone)   # not nested in the line below: Python before 3.12 cannot read the same quote inside an f-string
        print(f"Not settled with the group, because each needs an answer of its own: {each}")


def after_save(role):
    """The defaults whose day has come: nobody objected."""
    for q in owner_questions() if role == HUB else []:
        until = read_time(of(q["id"]).get("object_by"))
        if until and until <= datetime.now(timezone.utc) and holds_of(q) == "none":
            close(q["id"], f"nobody objected until {of(q['id'])['object_by']}: {q['default']}")
            print(f"Question {q['id']} goes by its default: {q['default']}. Nobody objected.")


def handled(a):
    """The three words of this module; False when the command is one of team_owner."""
    if a.covered_by and a.answer:
        cover(a)
    elif a.answer_group:
        settle(a)
    else:
        return False
    return True


on("saving", after_save)
on("owner-fields", fields)
on("owner-word", handled)


def in_hand():
    asked = [of(q["id"]) for q in owner_questions()]
    names = sorted({q["group"] for q in asked if q.get("group")})
    return [(f"the default of {q['id']} is taken at {q['object_by']}", "the owner", "nothing, or an objection") for q in asked if q.get("object_by")] + \
        [(f"the proposal {n}: {sum(q.get('group') == n for q in asked)} questions", "the owner", "one word: approve, changes or return") for n in names]


on("in-hand", in_hand)
