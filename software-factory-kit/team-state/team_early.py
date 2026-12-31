"""What is prepared while a card is reviewed, so that nothing waits for the verdict that does not need it. The merge role joins the reported work with the passed work on a commit of its own
(candidate --ahead) and tests it; the owners of the documents write from the report, and the reviewer reads the code and the text in one visit. Nothing of it counts as a step: the joined commit
goes to the development branch only when each card in it has a PASS on exactly the commit that was joined and the branch has not moved, and then through the same gate as every other candidate."""
from team_batch import OVERTAKEN, full_run, lack_of_run, next_of, refusal, state_of
from team_core import Refused, journal, lines_of, on, records, ROOT
from team_evid import builder_of, reported, same
from team_joined import branch_names, waiting
from team_land import git, shared_lack
from team_life import VERIFY, at
from team_owner import hold
from team_papers import docs_missing
from team_roles import merge_role
from team_settings import config, setting, work
from team_train import join, move, parts_of


def wanted():
    return setting("work").get("ahead") == "yes"


def under_review():
    """[(card, the commit its builder reported)] of the cards whose reviewer is at work, in the order of their reports."""
    memo, out = {}, []
    for c in records("card"):
        commit = reported(c["task"], builder_of(c)) if at(c, VERIFY) and not any(hold(c, memo)) else None
        out += [(c, commit)] if commit else []
    return out


def tried(pool):
    """The mark of what stood ready when it was joined: what was left out then is asked for again when something else stands ready."""
    return sorted(f"{c['task']}@{commit[:12]}" for c, commit in pool)


def no_pass(held):
    """[text] for each task of a joined commit whose PASS is not on exactly the commit that was joined."""
    waits = {c["task"]: commit for c, commit in waiting()}
    return [f"NOT LANDED: {t} has no PASS on {head[:12]}" for t, _, head in held if t not in waits or not same(waits[t], head)]


def ahead(a, root, now_at, served):
    """The two halves of candidate --ahead: join and name the run, or, with --move, land what was tested."""
    dev, ref = branch_names()
    ref = f"{ref}-ahead"
    made = git(root, "rev-parse", "--verify", "-q", ref + "^{commit}")
    held, base = parts_of(root, now_at, made) if made else ([], None)
    if a.move:
        return land(a, root, dev, now_at, served, made, held, base)
    names = [t.strip() for t in (a.task or "").split(",") if t.strip()]
    pool = waiting() + under_review()
    lost = [t for t in names if t not in {c["task"] for c, _ in pool}]
    if lost:
        raise Refused(f"Task {', '.join(lost)} is neither reported and under review nor passed, so there is nothing to join ahead")
    pool = [(c, commit) for c, commit in pool if not names or c["task"] in names][:work("batch_most", 8)]
    away = [(c, shared_lack(commit, root)) for c, commit in pool]
    ready, out = [p for p, (_, lack) in zip(pool, away) if not lack], [(c, lack, False) for c, lack in away if lack]
    at_, dropped = join(root, now_at, ready, judged=False)
    for card, why, _ in out + dropped:
        print(f"LEFT OUT task {card['task']}: {why}")
    held, _ = parts_of(root, now_at, at_)
    if not held:
        journal(a.role, "ahead", commit=at_, tasks={}, tried=tried(pool))
        return print("Nothing to join ahead: no card is under review with a report, and none waits with a PASS.")
    if git(root, "update-ref", "-m", "the reported work on one commit, ahead of the verdicts", ref, at_) is None:
        raise Refused(f"git could not write the branch {ref.split('/', 2)[2]} in {root}")
    journal(a.role, "ahead", commit=at_, tasks={t: head for t, _, head in held}, tried=tried(pool))
    print(f"AHEAD {at_}\nIt is {dev} at {now_at[:12]} with task {', '.join(t for t, _, _ in held)}. {dev} has not moved, and no verdict is asked for here.")
    if any(lack_of_run(p, at_, root) for p in held):
        print("\n".join(f"{n}. {step}" for n, step in enumerate(full_run(a.role, at_, held), 1)))
    else:
        print("Its run is recorded already.")
    print(f"When each of them has its PASS on that commit: team.py candidate {a.role} --ahead --move. When the run is red, join them one at a time to see which one it is: team.py candidate {a.role} <task> --ahead")


def land(a, root, dev, now_at, served, made, held, base):
    if not held:
        raise Refused(f"NOT LANDED: nothing was joined ahead. Next: team.py candidate {a.role} --ahead")
    state, why = state_of(a.role, root, now_at, made, held, base)
    way = f"team.py candidate {a.role}, which joins those that have a PASS; what the new commit shares with the tested one is not run again"
    if state == OVERTAKEN:
        raise Refused(f"NOT LANDED: {why}. Next: {way}")
    lacks = no_pass(held)
    if lacks and git(root, "merge-base", "--is-ancestor", made, now_at) is None:
        raise Refused("\n".join(lacks) + f"\nNext: wait for it, or take it out: {way}")
    way = next_of(state, a.role, root, made, held, base).replace(" --move", " --ahead --move")
    try:
        return move(a, root, dev, now_at, served, made, held, base, state, why, way)
    except Refused as said:
        raise Refused(refusal(str(said), way))


def duties(role):
    """With the setting work.ahead: what the merge role joins while others review, and what the owners of the documents write from the report."""
    if not wanted():
        return []
    out, open_ones = [], under_review()
    if role == merge_role():
        last = next((e for e in reversed(lines_of(ROOT / f"journal/{role}.jsonl")) if e.get("event") == "ahead"), {"tasks": {}})
        again = last.get("tried") == tried(waiting() + open_ones)   # the same work as then: what was left out is left out once more
        new = [c["task"] for c, commit in open_ones if not again and not same(last["tasks"].get(c["task"]), commit)]
        out += [f"task {', '.join(new)} {'is' if len(new) == 1 else 'are'} reported and under review: join and test {'it' if len(new) == 1 else 'them'} meanwhile: team.py candidate {role} --ahead"] if new else []
    mine = [name for name, owner in config()["required_docs"].items() if owner == role]
    for c, commit in open_ones if mine else []:
        left = [n for n in docs_missing(c["task"]) if n in mine]
        out += [f"documents of task {c['task']}, from its report on {commit[:12]}, while it is reviewed: {', '.join(left)}. Its reviewer reads them in the same visit: team.py doc {role} {c['task']} --file <document> --state updated --commit <sha> (or no-change with --reason)"] if left else []
    return out


on("train-ahead", ahead)
on("duties", duties)
