"""A task that repairs something seen wrong, and the agent that finds out why: the investigator. The card says what was seen (--bug). The investigator writes a test that fails there, runs it with the tool and records the
cause (causes/); it never repairs, so whoever finds the cause is not whoever removes it, and the reviewer judges both. The task starts with that cause, and its report stands on the same test, untouched, red where it was
wrong and green on the repair. In a team without an investigator the builder does this part and names the cause in its report. The eight steps are those of every task."""
import argparse
import re

from team_checks import proofs_of
from team_core import HUB, ROOT, Refused, card_of, dump, journal, load, now, on, over, records
from team_define import must
from team_evid import builder_of, same, verdicts
from team_known import investigators, sources_of
from team_land import git, repository, shared_lack
from team_prove import AGAIN, STOP, Stopped, make_copy
from team_ran import FAILED, names_in, proved
from team_roles import code_folder, commit_id, kind_of
from team_settings import no_tests
from team_short import shorten
from team_tests import names_of


def causes(task):
    found = [load(p) for p in (ROOT / "causes").glob(f"{task}--*.json")] if (ROOT / "causes").is_dir() else []
    return sorted((r for r in found if r["task"] == task), key=lambda r: r["number"])


def cause_of(card):
    """The last word of an investigator on what this card says was seen; None when it said nothing yet, or when the card says something else by now."""
    return next((r for r in reversed(causes(card["task"])) if r["seen"] == card.get("bug")), None)


def tests_between(root, old, new):
    """The files that a commit adds to where it was wrong. Refused when one of them is no test: whoever finds the cause repairs nothing."""
    if git(root, "merge-base", "--is-ancestor", old, new) is None or old == new:
        raise Refused(f"The commit with the test stands on the one where it was wrong, {old[:12]}: begin a branch there, add the test, commit it")
    files = [f for f in (git(root, "diff", "--name-only", "--no-renames", "-z", old, new) or "").split("\0") if f]
    product = no_tests(files)
    if product or not files:
        raise Refused(f"{'It changes ' + product[0] + ', which is no test' if product else 'It adds no test'}. An investigator writes the test that fails and the cause, and repairs nothing: the builder does")
    return files


def red_run(a, commit, code, tests):
    """The run of the test where it was wrong, in a copy that ends with it: (the names of the tests that failed, its last lines). Refused when none fails."""
    with STOP:
        copy, lock = make_copy(argparse.Namespace(role=a.role, task=a.task, root=a.root), commit, code)
        try:
            STOP.let()
            copy.back_to(copy.commit)
            mine = {n.split("::")[-1] for t in tests for n in names_of(t, (copy.path / t).read_text(encoding="utf-8", errors="replace") if (copy.path / t).is_file() else "")}
            one = copy.run(a.words)
        except Stopped:
            raise Refused(f"The run was stopped. {AGAIN}Run it again")
        finally:
            STOP.held = True
            copy.end()
            lock.close()
    if one["void"]:
        raise Refused(f"NOT A RESULT: {one['void']}. {AGAIN}Then run it again")
    named = one["failed"] if one["failed"] is not None else names_in(one["text"])   # there is no green run to compare with yet: a name counts when it stands in the files that the commit adds
    said, failed, why = proved(one["code"], one["text"], one["failed"], [n for n in named if any(re.search(rf"(?<!\w){re.escape(m)}(?!\w)", n) for m in mine)])
    if said != FAILED:
        raise Refused(f"No test failed on commit {commit[:12]} ({why or 'it is green'}), so what was seen is not shown yet. Write one that is red there; or say that you could not see it: --not-seen \"<what you tried, and what is missing>\". "
                      f"Its last lines:\n{one['last']}")
    return failed, one["last"]


def cmd_cause(a):
    """The investigator's word on what a card says was seen: a test that fails there and why it does, or that it could not be seen (--not-seen)."""
    card, code = card_of(a.task), code_folder(a.root)
    if kind_of(a.role) != "investigator" or a.role in (builder_of(card), card.get("reviewer")):
        raise Refused("The cause is recorded by an investigator that neither builds nor reviews this task. In a team without one the builder names it in its report (--cause)")
    if not card.get("bug") or over(card):
        raise Refused(f"Task {a.task} repairs nothing: its card says no --bug, or it is over")
    base = {"task": a.task, "number": len(causes(a.task)) + 1, "by": a.role, "seen": card["bug"], "time": now()}
    base["id"] = f"{a.task}--{base['number']}"
    if a.not_seen:
        if len(a.not_seen.split()) < 5:
            raise Refused("--not-seen says what you tried and what is missing, in five words or more")
        dump(f"causes/{base['id']}.json", {**base, "found": False, "text": a.not_seen})
        journal(a.role, "cause", task=a.task, found=False)
        return print(f"Recorded: what task {a.task} says could not be seen. The coordinator decides what becomes of it.")
    if not a.seen_on or not a.commit or not a.words or len((a.text or "").split()) < 5 or not a.sure:
        raise Refused(f"team.py cause {a.role} {a.task} --seen-on <commit where it is wrong> --commit <the same with a test that fails> --text \"<why it comes, not where it shows>\" --sources <file>,<file> --sure certain|likely|unsure -- <test command>")
    root = repository(a.root)
    old, new = (git(root, "rev-parse", "-q", "--verify", commit_id(c, flag) + "^{commit}") if root else None for c, flag in ((a.seen_on, "--seen-on"), (a.commit, "--commit")))
    if not old or not new or shared_lack(new, a.root):
        raise Refused(shared_lack(new, a.root) if old and new else "One of the two commits is not in this repository. Fetch it, or name one that is there")
    tests, sources = tests_between(root, old, new), sources_of(root, old, a.sources)
    failed, _ = red_run(a, new, code, tests)
    dump(f"causes/{base['id']}.json", {**base, "found": True, "on": old, "commit": new, "tests": tests, "failed": failed[:20], "command": a.words, "text": a.text, "sources": sources, "sure": a.sure})
    journal(a.role, "cause", task=a.task, found=True)
    print(f"CAUSE of task {a.task} recorded: {shorten(a.text, 200)} Red on {new[:12]}: {', '.join(failed[:3])}. The task can go to its builder.")


FAULT = re.compile(r"(?i)\b(fix(es|ed|ing)?|bugs?|crash(es|ed|ing)?|broken|regressions?|defects?|repairs?|hotfix|wrongly|fails? to)\b")


def start_stops(card, by):
    """A repair waits for its cause, in a team that has an investigator. A card that reads like a repair says whether it is one: nobody has to think of it."""
    if "bug" not in card and investigators() and must() and FAULT.search(f"{card.get('title', '')} {card.get('goal', '')}"):
        return "cause", (f"it reads like a repair (\"{FAULT.search(card.get('title', '') + ' ' + card.get('goal', '')).group(0)}\") and does not say whether it is one: team.py card {HUB} {card['task']} --bug \"<what was seen, and where>\", or --bug none")
    if not card.get("bug") or not investigators():
        return None
    found = cause_of(card)
    return None if found and found["found"] else ("cause", f"it repairs what was seen, and {found['by'] + ' could not see it: ' + shorten(found['text'], 160) if found else its_investigator(card) + ' has not found the cause yet'}")


def report_stops(card, move, given):
    seen = card.get("bug")
    if not seen or move not in ("report", "pass"):
        return ""
    commit, task, builder, found = (given.get("refs") or {}).get("commit") or "", card["task"], builder_of(card), cause_of(card)
    root = repository(None)
    if found and found["found"] and root and commit and git(root, "diff", "--quiet", found["commit"], commit, "--", *found["tests"]) is None:
        return f"the test of {found['by']} that showed the fault ({', '.join(found['tests'][:3])}) is not on {commit[:12]} as it was written. Take it from commit {found['commit'][:12]}; when it is wrong, say so to the coordinator"
    red = [p for p in proofs_of(task) if p["kind"] == "repair" and p["result"] == "caught" and same(p["commit"], commit) and (not found or not found["found"] or same(p["red_on"], found["on"]))]
    if not red:
        return (f"task {task} repairs what was seen (\"{shorten(seen, 160)}\"), and no test is recorded that is red where it was wrong and green on {commit[:12] or 'the repair'}: "
                f"team.py prove {builder} {task} --point <id> --red-on {found['on'][:12] if found and found['found'] else '<the commit where it was wrong>'} --commit <the repair> -- <the command of its test>")
    if move == "report" and not found and not verdicts(task) and len(str(given.get("cause") or "").split()) < 5:
        return f"the report of a repair says the cause: why it came, not where it showed: --cause \"<five words or more>\". Seen was: \"{shorten(seen, 160)}\""
    return ""


def told(card):
    """What was seen and why, for the role that holds the card."""
    found = cause_of(card) if card.get("bug") else None
    if found and found["found"]:
        return [f"this task repairs what was seen: {card['bug']}. The cause, as {found['by']} found it ({found['sure']}): {found['text']} Its test is on commit {found['commit'][:12]} ({', '.join(found['tests'])}): take it over as it is. "
                f"The reviewer judges the cause too: does the repair remove it, or only what showed?"]
    return [f"this task repairs what was seen: {card['bug']}. Make it fail first with a test, then: team.py prove {builder_of(card)} {card['task']} --point <id> --red-on <the commit where it was wrong> --commit <the repair> -- <test command>"] if card.get("bug") else []


def its_investigator(card):
    team = investigators()
    return team[sum(map(ord, card["task"])) % len(team)]


def open_ones():
    """The cards that wait for a cause: [(card, the last word on it or None)]."""
    return [(c, cause_of(c)) for c in records("card") if c.get("bug") and c["status"] == "Specified" and not (cause_of(c) or {}).get("found")] if investigators() else []


def duties(role):
    out = [f"cause: task {c['task']} says: \"{shorten(c['bug'], 200)}\". Make it fail with a test on a branch, find why, repair nothing: team.py cause {role} {c['task']} --seen-on <commit> --commit <with the test> --text \"...\" --sources ... --sure ... -- <test command>"
           for c, said in open_ones() if not said and its_investigator(c) == role]
    return out + [f"cause: {said['by']} could not see what task {c['task']} says: {shorten(said['text'], 200)}. Ask who saw it and write the card anew (--bug), or cancel the task" for c, said in open_ones() if said and role == HUB]


def in_hand():
    return [(f"the cause of task {c['task']}", its_investigator(c) if not said else HUB, "a test that fails and why" if not said else "it could not be seen: ask again or cancel") for c, said in open_ones()]


on("report-stops", report_stops)
on("start-stops", start_stops)
on("proof-told", told)
on("duties", duties)
on("in-hand", in_hand)
