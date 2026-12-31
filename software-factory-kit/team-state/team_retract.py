"""What is taken back: a PASS that is not merged yet, and a proof that was made on the wrong commit. Each is one record of the role that takes it back (checked/, written by
team_checks), with the reason; what it takes back stays readable and counts for nothing. A merged PASS is not taken back: a new task repairs what is merged."""
from team_checks import RETRACT, proofs_of, write_run
from team_core import KEPT, HUB, ROOT, Refused, card_of, emit
from team_evid import retraction, same, verdicts
from team_life import CLOSE, VERIFY, stage_of
from team_even import assign_back

FORM = "team.py retract <role> NN --reason \"<what was found after the PASS>\", or --proof <id> --reason \"<why>\""


def cmd_retract(a):
    """Take back a PASS before its merge, or a proof of one's own that was made on the wrong commit."""
    card = card_of(a.task)
    if len((a.reason or "").split()) < 3:
        raise Refused(f"What is taken back says why, in three words or more: {FORM}")
    if a.proof:
        return take_proof(a, card)
    seen = verdicts(a.task)
    if KEPT.of("landed", a.task):
        raise Refused(f"Task {a.task} is merged, so its PASS stays. What is wrong with it is repaired by a new task: tell the coordinator (team.py send {a.role} --to {HUB} --type blocker --task {a.task} --subject \"...\" --need \"...\")")
    if not seen or seen[-1]["result"] != "PASS" or retraction(card):
        raise Refused(f"Task {a.task} has no PASS that counts, so there is nothing to take back. Its records: team.py history {a.task}")
    if a.role not in (card.get("reviewer"), HUB):
        raise Refused(f"The PASS of task {a.task} is taken back by its reviewer, {card.get('reviewer')}, or by the coordinator. A second look that found a defect is recorded so: "
                      f"team.py checked {a.role} {a.task} --commit {seen[-1]['refs'].get('commit', '<commit>')} --command review --result fail --minutes 0 --body \"<each defect>\"")
    write_run(a.role, [a.task], seen[-1]["refs"].get("commit") or "none", "", "void", RETRACT, 0, {}, a.reason)
    print(f"The PASS {seen[-1]['id']} of task {a.task} is taken back: it cannot be merged. Its builder may push and report again, and its reviewer gives a new verdict.")
    emit("fell", a.role, a.task, "lost its PASS")
    if stage_of(card) == CLOSE:
        assign_back(a.role, card, seen[-1], a.reason)
        print(f"Task {a.task} is back at '{VERIFY}' with {card['reviewer']}.")


def take_proof(a, card):
    mine = {p["id"]: p for p in proofs_of(a.task)}
    one = mine.get(a.proof)
    if not one or one["role"] != a.role:
        raise Refused(f"{a.proof} is no proof of {a.role} on task {a.task} that counts. Yours: {', '.join(p for p, r in mine.items() if r['role'] == a.role) or 'none'}")
    again = [p for p in mine.values() if p["id"] != one["id"] and p["digest"] == one["digest"] and p["role"] == a.role and p["at"] > one["at"] and not same(p["commit"], one["commit"])]
    if not again:   # a fault that survived is not made to go away: the same one was tried again on the right commit
        raise Refused(f"A proof is taken back when the same fault was tried again on another commit, and for {a.proof} there is no later one. Run it on the right commit first: "
                      f"team.py prove {a.role} {a.task} --commit <the right one> ..., then this again")
    write_run(a.role, [a.task], one["commit"], "", "void", RETRACT, 0, {"strikes": one["id"]}, a.reason)
    print(f"Proof {one['id']} is void: it was made on commit {one['commit'][:12]}, and {again[-1]['id']} on {again[-1]['commit'][:12]} counts.")
