"""A permission has a border. A question to the owner that asks for one names the action, what exactly it is for and, if it ends, when; the
answer covers these and nothing else. Work that stands on it names the question (--permit on a message or a hand-over), and the tool refuses
one that belongs to another task, that ended, that was taken back or that the owner did not give. What it was used for is read from those
messages. What a command really does no tool here can see: nothing in these records says that a border was kept."""
from datetime import datetime, timezone

from team_core import HUB, ROOT, Refused, load, read_time, records, quoted


def owner_questions(open_only=True):
    """Questions recorded for the owner, oldest first. With open_only, those without an answer."""
    out = []
    for path in sorted((ROOT / "owner").glob("*.json")):
        if path.name.endswith(("--answer.json", "--withdrawn.json")):
            continue
        q = load(path)
        answer = path.with_name(path.stem + "--answer.json")
        said = load(answer) if answer.exists() else {}
        q["answer"], q["stands"] = said.get("text"), bool(said.get("default_stands"))
        q.update({"given": said["given"]} if said.get("given") else {})   # closed by its default: no word of the owner
        if said.get("delegate_to"):
            q["delegate_to"] = said["delegate_to"]
        if not (open_only and q["answer"] is not None):
            out.append(q)
    return out


def asked(a):
    """The fields that a question for a permission carries, or {}; refused when one of them is missing."""
    if not a.permit and not a.what and not a.until:
        return {}
    if len((a.permit or "").split()) < 1 or len((a.what or "").split()) < 2:
        raise Refused(f"A question for a permission names the action and what exactly it is for: team.py owner {HUB} --ask \"...\" --permit \"<the action>\" --for \"<what exactly, in two words or more>\" "
                      "[--until \"YYYY-MM-DD HH:MM\"] [--task NN]. The answer covers these and nothing else")
    until = read_time(a.until) if a.until else None
    if a.until and (until is None or until <= datetime.now(timezone.utc)):
        raise Refused("--until is the time the permission ends, YYYY-MM-DD HH:MM in UTC, later than now. Nothing was written")
    return {"permit": " ".join(a.permit.split()), "for": " ".join(a.what.split()), "until": a.until or ""}


def border(q):
    """The border of a permission, in words."""
    return f"{q['permit']}, for {q['for']}" + (f", task {q['task']} alone" if q["task"] != "none" else "") + (f", until {q['until']} UTC" if q.get("until") else "")


def question(one):
    """The question of a permission, or a refusal that says what to do."""
    q = next((q for q in owner_questions(open_only=False) if q["id"] == one and q.get("permit")), None)
    if not q:
        raise Refused(f"{one} is no question for a permission. team.py owner {HUB} lists them; a new one is asked by the coordinator with --permit and --for")
    return q


def taken_back(one):
    path = ROOT / f"owner/{one}--withdrawn.json"
    return load(path) if path.exists() else None


def use(one, task):
    """Asked before a message that names a permission is written."""
    q, new = question(one), ""
    said, back, until = f"{border(q)} (question {one})", taken_back(one), read_time(q["until"]) if q.get("until") else None
    if q["answer"] is None:
        why = "the owner has not answered yet"
    elif q.get("given") != "yes":
        why = "the owner did not give it"
    elif back:
        why = f"it was taken back on {back['time']}: {back['text']}"
    elif until and until <= datetime.now(timezone.utc):
        why = "it has ended"
    elif q["task"] not in ("none", task):
        why, new = f"it was given for task {q['task']}", f" --task {task}"
    else:
        return
    raise Refused(f"This permission does not hold here: {said}: {why}. " + ("Nothing is done on it before the answer" if q["answer"] is None else
                  f"What would have to be asked, by the coordinator: team.py owner {HUB} --ask {quoted('May we ' + q['permit'] + ', for <what exactly>?')} --permit {quoted(q['permit'])} --for \"<what exactly>\"{new} "
                  "--recommend \"<...>\" --default \"it is not done\""))


def used(one):
    """[(time, role, task, subject, what went too far)] of every message that names this permission."""
    return [(m["time"], m["from"], m["task"], m["subject"], m.get("overstepped") or "") for m in records("message") if (m.get("refs") or {}).get("permit") == one]


def lines(q):
    """The state of a permission and each use of it, for the list of the owner's questions."""
    if not q.get("permit"):
        return []
    back = taken_back(q["id"])
    state = "asked" if q["answer"] is None else "given" if q.get("given") == "yes" else "not given"
    return [f"  permission {state}: {border(q)}" + (f"; taken back {back['time']}: {back['text']}" if back else "")] + \
           [f"  used {when} by {role}, task {task}: {subject}" + (f" | WENT TOO FAR: {far}" if far else "") for when, role, task, subject, far in used(q["id"])]


def overstep(a):
    """The fields of a message that says at once that more was done than allowed: what, and the proof or run made with it, which then counts for nothing."""
    if not a.overstepped:
        if a.strike:
            raise Refused("--strike goes with --overstepped \"<what went too far>\"")
        return {}
    if not (a.permit or any(r.startswith("permit=") for r in a.ref or [])) or getattr(a, "to", HUB) != HUB:
        raise Refused(f"Say it to the coordinator and name the permission: team.py send {a.role} --to {HUB} --type info --task NN --subject \"...\" --permit <question id> --overstepped \"<what went too far>\" [--strike <id of the proof or run>]")
    if a.strike and not (ROOT / f"proofs/{a.strike}.json").exists() and not (ROOT / f"checked/{a.strike}.json").exists():
        raise Refused(f"{a.strike} is no proof (proofs/) and no run (checked/) of this project: --strike takes the name of its record without .json")
    return {"overstepped": " ".join(a.overstepped.split()), **({"strikes": a.strike} if a.strike else {})}
