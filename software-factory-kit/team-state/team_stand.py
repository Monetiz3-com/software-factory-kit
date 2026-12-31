"""What a hand-over stands on, asked at the report and at the verdict: the design (team_design), the runs of the project's checks (team_evid.run_lack), the
faults its own role planted and a test caught (proofs/, made by team_prove), and an answer to each question the traits of the card
bring (team_probes). Nothing here writes a record; the hand-over keeps the fields."""
from team_checks import proofs_of
from team_core import Refused, emit, quoted
from team_depth import PROVEN, applies, depth_of
from team_design import design_lack
from team_evid import builder_of, list_of, list_records, run_lack, same, thread
from team_reach import reach_lack
from team_settings import setting, settings


def by_tool(card):
    """True when the faults of this card are planted by the tool: it started under that rule (mark `rules` 4 and up) or will, and the project names a check command.
    Where it names none, no test can be run for sure, so the number the builder types stays, and the record says `proof: not checked`."""
    checks, by_risk = settings().get("checks") or {}, setting("proof") == "risk"   # by risk every card of code is asked, whatever its depth
    return ((card.get("rules") or 0) >= PROVEN or card.get("status") == "Specified") and card.get("kind") != "documents" and (applies(card, "faults") or by_risk) and bool(checks.get("quick") or checks.get("full"))


def unchanged(proof, commit, root):
    """Does a proof of an earlier commit hold on this one? When the later commit holds the earlier one, and neither the files that the fault is in nor those that the command of its test names have changed."""
    from team_land import git
    if not root or git(root, "merge-base", "--is-ancestor", proof["commit"], commit) is None:
        return False
    named = {n for w in proof.get("command") or [] for n in (w.split("::")[0], w.replace(".", "/") + ".py")}   # tests/test_one.py::case, or tests.test_one
    tests = {n for n in named if git(root, "cat-file", "-t", f"{commit}:{n}") == "blob"}
    return bool(tests and proof.get("files")) and git(root, "diff", "--quiet", proof["commit"], commit, "--", *proof["files"], *sorted(tests)) is not None


def proofs(card, role, commit):
    """The last result of each fault this role planted on this commit, or on an earlier one that did not differ in what the proof is about: (caught, still surviving, caught but planted by the builder before)."""
    from team_land import repository
    root = repository(None)
    every, last = proofs_of(card["task"]), {}
    for p in every:
        if p["role"] == role and (same(p["commit"], commit) or unchanged(p, commit, root)):
            last[p["digest"]] = p
    theirs = {p["digest"] for p in every if p["role"] == builder_of(card)} if role != builder_of(card) else set()
    caught = [p for p in last.values() if p["result"] == "caught"]
    return [p for p in caught if p["digest"] not in theirs], [p for p in last.values() if p["result"] != "caught"], [p for p in caught if p["digest"] in theirs]


def chosen_faults(task):
    """{role: the faults it named} for this card: what its builder plants is chosen by a role that did not write the code, in a record of that role."""
    out = {}
    for r in list_records(task, "faults"):
        out.setdefault(r.get("by"), []).extend(r.get("faults") or [])
    listed = list_of(task)
    for c in listed["criteria"]:   # a fault that a point of the acceptance list names, by the role that wrote the list
        if c.get("fault") and listed.get("by"):
            out.setdefault(listed["by"], []).append(f"{c['fault']} (point {c['id']})")
    return out


def faults_lack(card):
    """What the reviewer of this card owes its builder: the faults that it plants before its report. "" when they are named, or not asked for."""
    if not by_tool(card) or chosen_faults(card["task"]):
        return ""
    return (f"faults of task {card['task']}: name what its builder breaks on purpose before the report, so that the author of the code does not choose it: "
            f"team.py list-read {card.get('reviewer') or '<reviewer>'} {card['task']} --fault \"<what is broken, and where>\"" + (" (three times)" if depth_of(card) == "deep" else ""))


def proof_lack(card, move, given):
    """What the first report (move `report`) or a PASS (move `pass`) still lacks of its own caught faults; "" when nothing does."""
    role, commit = given.get("from"), (given.get("refs") or {}).get("commit")
    if not commit or not by_tool(card):
        return ""
    owed = next(filter(None, emit("proof-by-risk", card, move, given, lambda who, on: proofs(card, who, on)[0])), "")
    if move == "report" and any(m.get("faults") for m in thread(card["task"])):   # its count is asked once; what failed since, and what the change touches now, each time
        return owed
    caught, left, again = proofs(card, role, commit)
    form = f"team.py prove {role} {card['task']} --point <A1> --fault <patch file>" + (" --chosen-by <the role that named it>" if move == "report" else "") + " -- <the command of its test>"
    if left and not given.get("survivors"):
        return (f"{len(left)} planted faults were not caught on commit {commit} ({', '.join(p['id'] for p in left[:5])}). Write a test that sees them and prove the same patches again, "
                "or say why they may stay: --survivors \"<which, and why>\"")
    need = 3 if depth_of(card) == "deep" else int(applies(card, "faults"))
    if len(caught) < need:
        return (f"it stands on {need} fault{'s' if need > 1 else ''} that {role} planted on commit {commit} and a test caught, and {len(caught)} are recorded" +
                (f" ({len(again)} more were planted by the builder before, and count for the builder alone)" if again else "") +
                f". A patch makes the product wrong in one place (git diff > <file>); the tool runs the test without and with it: {form}. The proof of a repair names the older commit in place of a patch: --red-on <commit>")
    return owed


def proof_fields(card, role, commit):
    """What the record of a hand-over keeps of its proofs."""
    caught, left, _ = proofs(card, role, commit)
    return {"faults": {"planted": len(caught) + len(left), "caught": len(caught), "chosen_by": ", ".join(sorted({p["chosen_by"] or p["role"] for p in caught + left})), "proofs": [p["id"] for p in caught + left]}}


def probe_answers(a, card, must):
    """The answers to the questions of the card (--probe), as fields of the hand-over. `must`: all of them are asked now. A question of the table that is not on
    the list may be answered too: the work showed that it belongs to this card."""
    from team_probes import answers, rows
    kept, typed = [tuple(p) for p in list_of(a.task).get("probes") or []] if (card.get("rules") or 0) >= PROVEN else [], getattr(a, "probe", None) or []
    named = {t.partition("=")[0].strip() for t in typed}
    more = [p for _, _, found in rows() for p in found if p[0] in named and p[0] not in dict(kept)] if named else []
    return answers(typed, (kept if must and applies(card, "probes") else [p for p in kept if p[0] in named]) + more)


def probe_lines(card):
    """The faults that another role named and the questions of a card, for the role that holds it."""
    told = [f"fault named by {role}: {text} (the patch is yours: team.py prove ... --chosen-by {role})" for role, all in chosen_faults(card["task"]).items() for text in all] if by_tool(card) else []
    return [text for found in emit("proof-told", card) for text in found] + told + [f"probe {one}: {question} (the answer: --probe {quoted(one + '=<what you tried, and what happened>')} or --probe {quoted(one + '=not here: <why>')})" for one, question in list_of(card["task"]).get("probes") or []]


def own_words(mine, theirs, flag):
    """Refuse an answer that is the other role's, word for word: `mine` and `theirs` are {what is answered: the text}."""
    plain = lambda text: " ".join(str(text).lower().split()).strip(" .")
    for one, text in mine.items():
        if one in theirs and plain(text) == plain(theirs[one]):
            raise Refused(f"The answer to '{one}' is the builder's, word for word. Say it in your own words, with what you ran and what you saw: {flag} {quoted(one + '=<...>')}")


def stands_on(card, move, given):
    """What a hand-over still lacks of what it stands on: a design that was read, the checks of the project, and the planted faults that its own role proved."""
    return design_lack(card, move, given) or run_lack(card, move, given) or proof_lack(card, move, given) or reach_lack(card, move) or next(filter(None, emit("report-stops", card, move, given)), "")
