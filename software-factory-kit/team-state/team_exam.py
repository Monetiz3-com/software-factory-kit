"""The exam: a fixed set of questions with known answers, taken by a role when its model, its skill or its rules changed. A result worse than the one before means that the change is not used: the role starts no work
until the coordinator put it back or the role does as well as before. A result is a record of exams/, with what it was taken on; it says nothing about work that was accepted already."""
import hashlib
import re

from team_cases import CASES
from team_core import HUB, ROOT, Refused, dump, journal, load, new_id, now, on, records
from team_define import must, skill_of
from team_inbox import in_force
from team_roles import KIND_NAMES, code_folder, kind_of

LEAST, TRIES = .75, 3   # the part that has to be right in any case; the tries on one state before the coordinator looks


def key(case, answer):
    return hashlib.sha256(f"{case} {answer.strip().lower()}".encode()).hexdigest()[:16]


def cases(role):
    """The questions for this role: those of the kit and those of the project."""
    kind = kind_of(role)
    own = [(r["id"], r["kinds"], r["question"], r["options"], r["key"]) for r in asked_here()]
    return [c for c in [*CASES, *own] if kind in c[1]]


def asked_here():
    """The questions that this project added."""
    return sorted((load(p) for p in (ROOT / "questions").glob("P*.json")), key=lambda r: r["id"]) if (ROOT / "questions").is_dir() else []


def found_in(names):
    return sorted((load(p) for p in (ROOT / "exams").glob(f"{names}.json")), key=lambda r: (r["id"][:16], r.get("n", 0))) if (ROOT / "exams").is_dir() else []


def taken(role):
    return found_in(f"{role}--*")


def state_of(role, code=None):
    """What an exam is taken on: the model of the chat, the rules in force for this kind of role, the questions, and the skill where the folder of the code is known."""
    path, code = ROOT / f"models/{role}.json", code or code_folder(None)
    rules = [f"L{i + 1}" for i, l in enumerate(records("lesson")) if in_force(l) and (l.get("scope") or "all").split(":")[0] != "role" or in_force(l) and kind_of(role) in (l.get("scope") or "")]
    skill = skill_of(role, code) if code else None
    return {"model": load(path).get("model", "") if path.exists() else "", "rules": rules, "cases": [c[0] for c in cases(role)], **({"skill": hashlib.sha256(skill.read_bytes()).hexdigest()[:12]} if skill else {})}


def owed(role):
    """Why this role owes the exam, or "". The skill is compared only by the role itself: the folder of another one may hold another commit."""
    from team_roles import stored_role
    done, here = taken(role), state_of(role)
    if not done:
        return "it took no exam yet"
    last = done[-1]
    changed = [k for k in ("model", "rules", "cases", *(["skill"] if stored_role()[0] == role else [])) if k in here and k in last["on"] and last["on"][k] != here[k]]
    if changed:
        return f"its {' and '.join(changed)} changed since its last exam"
    return "" if last["passed"] else f"its last exam has {last['right']} of {last['of']} right" + (f", and {last['before']} were right before the change" if last.get("before") else "")


def cmd_exam(a):
    """Print the questions, take the answers, or (coordinator) add a question of the project."""
    if a.add:
        return add(a)
    asked = cases(a.role)
    if not a.answer:
        for case, _, question, options, _ in asked:
            print(f"{case} {question}")
            for letter, text in options.items():
                print(f"   {letter}) {text}")
        why = owed(a.role)
        return print(f"{len(asked)} questions. " + (f"{a.role} owes this exam: {why}. " if why else "Nothing is owed. ") + f"The answers: team.py exam {a.role} " + " ".join(f"--answer {c[0]}=<letter>" for c in asked))
    given = dict(x.split("=", 1) for x in a.answer if "=" in x)
    left = [c[0] for c in asked if c[0] not in given]
    if left or set(given) - {c[0] for c in asked}:
        raise Refused(f"One answer for each question, --answer K1=<letter>. Without one: {', '.join(left) or 'none'}; no question: {', '.join(sorted(set(given) - {c[0] for c in asked})) or 'none'}")
    here, done = state_of(a.role), taken(a.role)
    tries = [r for r in done if r["on"] == here]
    if len(tries) >= TRIES and not tries[-1]["passed"]:
        raise Refused(f"{a.role} tried {TRIES} times on the same model, skill and rules. The coordinator looks at it now: put back what changed last, or change the text that misled")
    wrong = [c[0] for c in asked if key(c[0], given[c[0]]) != c[4]]
    best = max((r["right"] for r in done if r["on"]["cases"] == here["cases"]), default=None)
    right = len(asked) - len(wrong)
    passed = right >= LEAST * len(asked) and (best is None or right >= best)
    rid = new_id(a.role)
    dump(f"exams/{a.role}--{rid}.json", {"id": rid, "role": a.role, "on": here, "right": right, "of": len(asked), "before": best, "wrong": wrong, "passed": passed, "n": len(done) + 1, "time": now()})
    journal(a.role, "exam", right=right, of=len(asked), passed=passed)
    print(f"EXAM of {a.role}: {right} of {len(asked)} right" + ("" if best is None else f", {best} before") + (". Passed." if passed else f". NOT PASSED: read your skill and the rules again; wrong were {', '.join(wrong)}. Until then {a.role} starts no work"))


def add(a):
    if a.role != HUB:
        raise Refused("The coordinator adds a question of the project")
    options = {k.strip().lower(): v.strip() for k, _, v in (x.partition("=") for x in (a.options or "").split(";")) if v.strip()}
    kinds = [k.strip() for k in (a.kinds or "").split(",") if k.strip()]
    if len(a.add.split()) < 5 or len(options) < 2 or (a.right or "").strip().lower() not in options or not kinds or set(kinds) - set(KIND_NAMES) or not all(re.fullmatch("[a-z]", k) for k in options):
        raise Refused(f"A question has its text, two or more answers, the right one and who is asked: --add \"<question>\" --options \"a=<...>;b=<...>\" --right a --for {'|'.join(KIND_NAMES)}")
    name = f"P{len(asked_here()) + 1}"
    dump(f"questions/{name}.json", {"id": name, "by": a.role, "kinds": kinds, "question": a.add, "options": options, "key": key(name, a.right), "role": a.role, "time": now()})
    journal(a.role, "exam-case", id=name)
    print(f"Question {name} is part of the exam of {', '.join(kinds)} from now on: each of them takes it again.")


def lacks(role):
    why = owed(role)
    return [("Learning", f"{why}: team.py exam {role}")] if why else []


on("agent-lacks", lacks)
on("duties", lambda role: [f"exam: {owed(role)}. Answer it before you start work: team.py exam {role}"] if must() and owed(role) else [])
