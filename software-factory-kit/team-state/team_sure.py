"""What a role expected, how sure it was, and whether it was right. The expectation is written down before the work; the hand-over says what happened, how sure the role is, on which facts, what it could not look at,
and which one fact would change its mind. Being sure proves nothing: the verdict of the other role decides. The tool compares the two, and a role that is often sure and wrong gets one task at a time."""
import re
from datetime import datetime, timezone

from team_core import HUB, ROOT, Refused, dump, journal, lines_of, load, new_id, now, on, read_time, records
from team_define import must
from team_evid import builder_of, list_of, thread
from team_land import git, repository
from team_checks import taken_back
from team_load import cards_now
from team_roles import kind_of

SURE = ("certain", "likely", "unsure", "unknown")
LAST, WRONG = 10, 3   # of the last ten hand-overs that said certain, three wrong ones and at least a third
FORM = "--sure certain|likely|unsure|unknown --facts <commit, point, record or file>,<...> --not-seen \"<what you could not look at, or nothing>\" --would-change \"<the one fact that would change your mind>\" --happened \"as expected|<what was different, and why>\""


def expected(role, task):
    """The newest expectation of a role for a task that no hand-over has used yet, or None."""
    found = sorted((load(p) for p in (ROOT / "expected").glob(f"{task}--{role}--*.json")), key=lambda r: r["id"]) if (ROOT / "expected").is_dir() else []
    last = max((m["id"] for m in thread(task) if m["from"] == role and m.get("knows")), default="")
    return next((r for r in reversed(found) if r["id"] > last), None)


def cmd_expect(a):
    """Write down what will come out, and how it will be seen, before the work begins."""
    from team_core import card_of
    card = card_of(a.task)
    if card["held_by"] != a.role:
        raise Refused(f"Task {a.task} is held by {card['held_by']}: who does the work writes down what it expects")
    if len(a.text.split()) < 4:
        raise Refused("Say what will come out and how it will be seen, in four words or more: --text \"<...>\"")
    rid = new_id(a.role)
    dump(f"expected/{a.task}--{a.role}--{rid}.json", {"id": rid, "task": a.task, "role": a.role, "step": card["step"], "text": a.text, "time": now()})
    journal(a.role, "expect", task=a.task, id=rid)
    print(f"Written down before the work on task {a.task}. At its end: team.py finish ... --happened \"as expected\" or what was different")


def stands(fact, task, commit):
    """True when this fact exists: a point of the list, a record, a commit, or a file of the commit."""
    fact = fact.strip()
    if fact in {p["id"] for p in list_of(task).get("criteria") or []} or fact == commit and fact:
        return True
    if re.fullmatch(r"[\w.-]{6,}", fact) and any((ROOT / d).is_dir() and any((ROOT / d).glob(f"{fact}*.json")) for d in ("proofs", "messages", "checked", "reflections", "designs", "interfaces", "owner", "parts")):
        return True
    root = repository(None)
    return bool(root) and (re.fullmatch(r"[0-9a-f]{7,40}", fact) and git(root, "rev-parse", "--verify", "-q", fact + "^{commit}") is not None or bool(commit) and git(root, "cat-file", "-e", f"{commit}:{fact}") is not None)


def knows(a, card):
    """The fields of a hand-over that say what the role knows about its own answer. Refused when they contradict themselves or name what does not exist."""
    given = {k: (getattr(a, k, None) or "").strip() for k in ("sure", "facts", "not_seen", "would_change", "happened")}
    if a.role == HUB or not any(given.values()) and not must():
        return {}
    settles = card["step"].startswith("4")   # a decision on an open question: nothing was built, so nothing was expected
    if settles:
        given["happened"] = given["happened"] or "a decision"
    was, commit = expected(a.role, a.task), dict(p.split("=", 1) for p in a.ref or [] if "=" in p).get("commit", "")
    lack = [f"--{k.replace('_', '-')}" for k, v in given.items() if not v] if must() else []
    if lack or must() and not was and not settles:
        raise Refused("A hand-over says how sure you are, on which facts, and what came of what you expected. " + (f"It lacks {', '.join(lack)}: {FORM}. " if lack else "")
                      + ("" if was or settles else f"Nothing was written down before the work: team.py expect {a.role} {a.task} --text \"<what will come out, and how it is seen>\" (at the begin of the work from now on)"))
    facts = [f.strip() for f in given["facts"].split(",") if f.strip()]
    unknown = [f for f in facts if not stands(f, a.task, commit)]
    if unknown:
        raise Refused(f"A claim names a fact that is there, and nothing here is called {', '.join(unknown)}. A fact is a point of the list (A1), a commit, a file of that commit, or the id of a record")
    if a.result == "PASS" and given["sure"] in ("unsure", "unknown"):
        raise Refused(f"A PASS of a role that is {given['sure']} is no PASS. Look at what is open ({given['not_seen'] or 'nothing named'}), or give NOT PASS, or send a question: unknown is a good answer")
    if too_late(was, card, commit) and not given["happened"].lower().startswith("late:"):
        raise Refused(f"What you expected was written down at {was['time']}, after the first commit of this work, so it proves nothing. Say it as it is: --happened \"late: <what came out>\"")
    return {**given, "facts": facts, "expected": was["text"] if was else "", **({"expected_id": was["id"]} if was else {})}


def second_of(rid):
    """The second in which a record was made: its id begins with it (new_id)."""
    return datetime.strptime(rid[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()


def too_late(was, card, commit):
    """True when the expectation was written after the first commit of this work, to the second. Of a start that an older version wrote only the minute is known:
    a commit of that minute may be older than the start, and proves nothing."""
    root, begun = repository(None), card.get("begun") or {}
    at = read_time(begun.get("at") or "")
    if not was or not root or not commit or not at or builder_of(card) != was["role"]:
        return False
    since = max([begun.get("second") or at.timestamp() + 59, *(second_of(m["id"]) for m in thread(card["task"]) if m["type"] == "handover" and m["from"] == was["role"])])
    made = [int(t) for t in (git(root, "log", "--format=%ct", "-n", "50", f"--since={int(since) - 1}", commit) or "").split() if int(t) > since]   # in the same second nobody can tell which came first
    return bool(made) and second_of(was["id"]) > min(made)


def outcomes():
    """{role: [(time, how sure, was it right, task)]}: a report is right when the next verdict is a PASS; a PASS is right while nobody took it back and no NOT PASS came after it on the same task."""
    out = {}
    for task in sorted({m["task"] for m in records("message") if m.get("knows")}):
        talk = [m for m in thread(task) if m["type"] == "handover"]
        from team_core import card_of
        builder, back = builder_of(card_of(task)), taken_back(task)
        for i, m in enumerate(talk):
            sure = (m.get("knows") or {}).get("sure")
            if not sure:
                continue
            verdict = next((x["result"] for x in talk[i + 1:] if x["from"] != m["from"] and x.get("result") in ("PASS", "NOT PASS")), None)
            right = verdict and verdict == "PASS" if m["from"] == builder else not any(not r.get("strikes") and r.get("seq", 0) >= m.get("seq", 0) for r in back) and verdict != "NOT PASS" if m.get("result") == "PASS" else None
            if right is not None:
                out.setdefault(m["from"], []).append((m["time"], sure, bool(right), task))
    return {r: sorted(found) for r, found in out.items()}


def too_sure(role, seen=None):
    """(wrong, of how many, tasks) when a role was certain and wrong too often among its last ones, else None."""
    mine = [x for x in (outcomes() if seen is None else seen).get(role, []) if x[1] == "certain"][-LAST:]
    wrong = [x[3] for x in mine if not x[2]]
    return (len(wrong), len(mine), wrong) if len(wrong) >= WRONG and 3 * len(wrong) >= len(mine) else None


def at_most(role):
    """A role that is sure and wrong is given less to do: one task at a time."""
    return 1 if any(True for _ in lines_of(ROOT / f"journal/{role}.jsonl")) and (ROOT / "expected").is_dir() and too_sure(role) else None


def duties(role):
    if role == HUB:
        seen = outcomes() if (ROOT / "expected").is_dir() else {}
        return [f"SURE AND WRONG: {r} said certain and was wrong in {f[0]} of its last {f[1]} (task {', '.join(f[2][:6])}). It gets one task at a time. Tell the owner, and ask what it does not look at"
                for r in seen for f in [too_sure(r, seen)] if f]
    from team_life import in_work
    return [f"expect: write down what will come out of task {c['task']} before you begin: team.py expect {role} {c['task']} --text \"<the result, and how it is seen>\""
            for c in (cards_now() if must() else ()) if c["held_by"] == role and in_work(c) and not expected(role, c["task"]) and kind_of(role) in ("builder", "reviewer", "infra")]


def score_lines(role=None):
    """For the page and team.py definition: how often each role was right, by how sure it was."""
    out = []
    for r, found in sorted(outcomes().items()):
        if role in (None, r):
            out.append(f"{r}: " + ", ".join(f"{s} and right {sum(x[2] for x in found if x[1] == s)} of {n}" for s in SURE for n in [sum(x[1] == s for x in found)] if n))
    return out


on("settle-form", lambda: " " + FORM.partition(" --happened")[0] if must() else None)
on("knows", knows)
on("at-most", at_most)
on("duties", duties)
on("agent-score", score_lines)
