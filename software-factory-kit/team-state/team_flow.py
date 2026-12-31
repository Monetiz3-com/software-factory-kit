#!/usr/bin/env python3
"""Hand-overs that check and route themselves. A verdict counts its defects and its list is closed after round 1; a fix
answers every defect; a first report says whether its tests catch planted faults; a report on a pull request names
its head commit. A NOT PASS goes back to the card's builder and a fix goes to the card's reviewer without waiting for
the coordinator, a moved head sends the reviewer the difference to check, and a closed task sends the document owners
their assign. Also `--dry-run`: the command runs in a copy of the state, and only what it would write is printed."""
import re

import subprocess
import sys
import tempfile
from pathlib import Path

from team_core import HUB, ROOT, STEPS, Refused, emit, load, now
from team_kept import trial, written
from team_settings import settings
from team_evid import builder_of, verdicts, thread

REPORT, SETTLE = STEPS[2], STEPS[3]
FLAGS = ("defects", "severe", "followup", "fixed", "faults", "survivors", "defect", "attacked", "not_attacked", "open_question", "settled", "own_test", "probe", "gone")
FIXED = "--fixed \"1=<commit>,2=declined:<why>,...\""
SETTLED = "--settled \"1=<decision>,2=...\""
FAULTS = "--faults \"planted=<n> caught=<n> chosen-by=<role>\""


def is_fix(card, role, last):
    """True when this hand-over answers a NOT PASS: the builder reports again after the latest verdict failed."""
    return bool(last) and last["result"] == "NOT PASS" and card["step"] == REPORT and role != last["from"]


def repaired(card, last, commit):
    """An announced repair is in the announced commit: say which files of the task's own change are other ones than at the verdict; none is refused."""
    from team_content import at_hand, since_verdict
    from team_joined import branch_names, branch_tip
    from team_land import git, repository
    was, root = (last.get("refs") or {}).get("commit") or "", repository(None)
    full = at_hand(root, [x for x in (was, commit) if x]) if root else {}
    if not was or not commit or len(set(full)) < len({was, commit}):
        return   # without both commits at hand nothing can be compared; the join asks for the commit once more
    tip = git(root, "rev-parse", "--verify", "-q", branch_tip(root) + "^{commit}")
    files, why = since_verdict(root, full[was], full[commit], tip) if tip else ([], "no development branch is at hand")
    if why:
        return print(f"NOTE nobody compared commit {commit[:12]} with the one of the verdict: {why}.")
    asked = rf"(?i)\b(?:behind|rebase|conflicts?|up to date|out of date|{re.escape(branch_names()[0])})\b"   # the verdict itself speaks of the development branch
    old, new = (git(root, "merge-base", full[x], tip) for x in (was, commit))
    if not files and old != new and git(root, "merge-base", old, new) == old and any(re.search(asked, d["text"]) for d in last.get("defect_list") or []):
        return print(f"BROUGHT UP TO DATE since the verdict on {was[:12]}: nothing else changed, and the verdict asked for that.")
    if not files:
        raise Refused(f"This hand-over is not recorded: commit {commit[:12]} holds no repair. Without what came from the development branch, the work of task {card['task']} is the same as on {was[:12]}, "
                      f"which verdict {last['id']} judged. Is the repair committed, and is this its commit? A defect that needs none is declined: --fixed \"<n>=declined:<why>\"")
    print(f"CHANGED SINCE THE VERDICT on {was[:12]}: {', '.join(files[:8])}" + (f" and {len(files) - 8} more" if len(files) > 8 else ""))


def answers(text, form=FIXED):
    """--fixed as {defect number: commit or 'declined:<why>'}, --settled as {question number: decision}."""
    out = {}
    for entry in re.split(r",\s*(?=\d+\s*=)", (text or "").strip()):
        m = re.fullmatch(r"(\d+)\s*=\s*(\S.*)", entry.strip(), re.S)
        if not m or re.fullmatch(r"declined:?\s*", m.group(2)):
            raise Refused(("Each defect gets one answer, a commit or declined with the reason: " if form == FIXED else "Each question gets one decision: ") + form)
        out[int(m.group(1))] = m.group(2).strip()
    return out


def faults_of(a, card):
    """The planted faults of a first report: read from the proofs the tool ran, or the typed count, checked; None when this hand-over needs none."""
    from team_depth import applies, depth_of
    from team_roles import known_role
    from team_stand import by_tool, proof_fields
    if card.get("builder") != a.role or card.get("kind") == "documents" or card["step"] != REPORT \
            or any(m.get("faults") for m in thread(a.task)) or not applies(card, "faults"):
        return None
    if by_tool(card):
        return proof_fields(card, a.role, commit_of(a))["faults"]
    m = re.fullmatch(r"planted=(\d+)\s+caught=(\d+)\s+chosen-by=(\S+)", (getattr(a, "faults", None) or "").strip())
    least = 3 if depth_of(card) == "deep" else 1
    if m and int(m.group(1)) < least and least > 1:
        raise Refused(f"Task {a.task} has depth deep: its first report plants at least three faults ({FAULTS})")
    if not m or not 1 <= int(m.group(1)) or int(m.group(2)) > int(m.group(1)):
        raise Refused(f"The first report of a code task says whether its tests catch planted faults: add {FAULTS} with at least one "
                      f"planted. A task that changes documents only is marked by the coordinator: team.py card {HUB} {a.task} --kind documents")
    planted, caught, chosen = int(m.group(1)), int(m.group(2)), m.group(3)
    if chosen == a.role or not known_role(chosen):
        raise Refused(f"The faults were chosen by {chosen}, which is " + ("the author of the code" if chosen == a.role else "no role of this team") + ". Another role chooses them: chosen-by=<role>")
    if caught < planted and not getattr(a, "survivors", None):
        raise Refused(f"{planted - caught} planted faults were not caught. Name them: add --survivors \"<the faults the tests missed>\"")
    return {"planted": planted, "caught": caught, "chosen_by": chosen, "proof": "not checked"}


def commit_of(a):
    return dict(p.split("=", 1) for p in a.ref or [] if "=" in p).get("commit", "")


def subject_check(a):
    if len(a.subject.split()) < 3:
        raise Refused("A subject says what this is in three words or more: --subject \"<what is ready, asked or decided>\"")
    if a.type in ("handover", "info") and any(p.startswith("pr=") for p in a.ref) and not any(p.startswith("commit=") for p in a.ref):
        raise Refused("A report or verdict on a pull request names the head commit it is about: add --ref commit=<sha>")


def list_moved(task, card):
    """A text when a verdict cannot stand because the list is not the one the builder reported on: the last report names
    another text and no amendment gave the present one, or (for a list of this version) the report names no list at all."""
    from team_evid import POINT_RULES, amendments, builder_of, list_hash, list_of
    reports = [m for m in thread(task) if m.get("type") == "handover" and m.get("from") == builder_of(card) and m.get("result") == "done"]
    if not reports or list_of(task).get("rules", 0) < POINT_RULES:
        return ""
    last, now_hash = reports[-1], list_hash(task)
    if not last.get("list_hash"):
        return (f"The report {last['id']} of task {task} does not name the acceptance list it was built to (list_revision, list_hash), so a verdict cannot say "
                f"that it is on the same list. {builder_of(card)} reports again: team.py finish records both")
    if last["list_hash"] != now_hash and not any(e.get("hash") == now_hash for e in amendments(task)):
        return (f"The acceptance list of task {task} is not the one that report {last['id']} was built to (revision {last.get('list_revision')}), and no amendment "
                "of the product manager gave the present text. A list changes after the start only by team.py criterion product-manager ... --amend --reason")
    return ""


def question_fields(a, card, got, last):
    """The open questions a report carries (--open-question), and the answers of the settling role, one to each number (--settled)."""
    first = a.result == "done" and a.role == builder_of(card) and card["step"] == REPORT and not is_fix(card, a.role, last)
    if got["open_question"] and not first:
        raise Refused("--open-question belongs to the report of the builder, which goes to Settle. Ask anything else with team.py send ... --type question")
    if first:
        return {"open_questions": got["open_question"] or []}
    from team_life import open_numbers
    asked = open_numbers(a.task, builder_of(card)) if card["step"] == SETTLE else []
    if not got["settled"] and not asked:
        return {}
    if not asked:
        raise Refused(f"--settled answers the numbered questions of a report at '{SETTLE}', and task {a.task} has none open. A question that came as a message is answered with team.py send ... --type answer --reply-to <id>")
    given = answers(got["settled"], SETTLED) if got["settled"] else {}
    left = [n for n in asked if n not in given]
    if left:
        raise Refused(f"The report of task {a.task} has open questions, and {left} have no decision. Add {SETTLED} with one entry for each question")
    return {"settled": {str(n): given[n] for n in sorted(given)}}


def handover_rules(a, card):
    """Refuse a verdict without its defect count, a longer list after round 1, a fix that skips a defect and a first
    report without its fault count. Returns the fields the hand-over record carries."""
    got = {k: getattr(a, k, None) for k in FLAGS}
    seen = verdicts(a.task)
    last = seen[-1] if seen else None
    out = {k: got[k] for k in ("severe", "followup", "survivors") if got[k]}
    from team_depth import attack_lines, defect_list
    from team_stand import by_tool, own_words, probe_answers, proof_fields, stands_on
    probed = probe_answers(a, card, a.result == "PASS" or a.result == "done" and builder_of(card) == a.role and card["step"] == REPORT and not any(m.get("attacked") for m in thread(a.task)))
    if a.role != builder_of(card):   # who reviews answers from an own try, not with the words of the report
        theirs = next((m["probes"] for m in reversed(thread(a.task)) if m.get("probes") and m["from"] == builder_of(card)), {})
        said = lambda found: {one: v.get("tried") or "" for one, v in found.items() if v.get("tried")}
        own_words(said(probed.get("probes") or {}), said(theirs), "--probe")
    if probed:   # the answers are attack lines too: what was tried, and what was not
        out["probes"] = probed["probes"]
        for k in ("attacked", "not_attacked"):
            got[k] = "; ".join(x for x in (got[k], probed[k]) if x)
            setattr(a, k, got[k] or None)
    if a.result == "NOT PASS":
        first = next((v for v in seen if v["result"] == "NOT PASS" and v.get("defects")), None)
        named = defect_list(a, first)
        if not named:
            raise Refused("A NOT PASS names each defect with its class: --defect \"<acceptance|data|safety|users|input>: <text>\", once for each, numbered 1..N in that order. "
                          "A finding of no class does not return the task: --follow-up \"<text>\"")
        out.update(defects=len(named), defect_list=named)
    elif got["defects"] or got["severe"] or got["defect"]:
        raise Refused("--defect and --severe belong to a verdict of NOT PASS. Leave them out, or record --result \"NOT PASS\"")
    out.update(question_fields(a, card, got, last))
    if got["own_test"]:
        from team_land import own_tests
        out.update(own_tests(a, card, got["own_test"]))
    from team_joined import newer_commit
    from team_land import shared_lack
    lack = shared_lack(commit_of(a)) if a.result in ("PASS", "NOT PASS") or a.role == builder_of(card) else ""
    lack = lack or (newer_commit(card, commit_of(a)) if a.result in ("PASS", "NOT PASS") else "")
    if lack:
        raise Refused(f"This hand-over is not recorded: {lack}")
    if a.result in ("PASS", "NOT PASS"):
        out.update(attack_lines(a, card, verdict=True))
        problem = list_moved(a.task, card)
        if problem:
            raise Refused(problem)
    if a.result == "done" and is_fix(card, a.role, last):
        if last.get("defects"):
            given = answers(got["fixed"]) if got["fixed"] else {}
            missing = [n for n in range(1, last["defects"] + 1) if n not in given]
            if missing:
                raise Refused(f"Verdict {last['id']} lists defects 1..{last['defects']}, and defects {missing} have no answer. Add {FIXED} "
                              "with one entry for each defect")
            out["fixed"] = {str(n): given[n] for n in sorted(given)}
        if not last.get("defects") or any(not v.startswith("declined:") for v in given.values()):
            if not getattr(a, "compared", False):   # the hand-over is checked before its reflection is written and once more with it: said once
                repaired(card, last, commit_of(a))
            a.compared = True
    elif a.result == "done" and card.get("builder") == a.role and card["step"] == REPORT and card.get("kind") != "documents":
        if faults_of(a, card):
            out["faults"] = faults_of(a, card)
        if not any(m.get("attacked") for m in thread(a.task)):   # the first report says what its builder attacked
            out.update(attack_lines(a, card))
        else:
            out.update({k: v for k, v in (("attacked", got["attacked"]), ("not_attacked", got["not_attacked"])) if v})
    if (a.result == "done" and card.get("builder") == a.role or a.result == "PASS" and card.get("reviewer") == a.role) and card.get("kind") != "documents":
        lack = stands_on(card, "report" if a.result == "done" else "pass", {"from": a.role, "refs": {"commit": commit_of(a)}, "survivors": got["survivors"], "cause": getattr(a, "cause", None)})
        if lack:
            raise Refused(f"This hand-over is not recorded: {lack}")
        from team_tests import handed_over, said_by
        before = said_by(a.task, builder_of(card))[-1:] if a.result == "PASS" else []
        out.update(handed_over(a, card, commit_of(a), before[0]["tests_gone"] if before else {}))
        if a.result == "PASS" and by_tool(card):
            out.update(proof_fields(card, a.role, commit_of(a)))
        if a.result == "PASS" and commit_of(a):
            from team_place import nowhere, skipped_lines
            for line in skipped_lines([a.task], commit_of(a)) if not hasattr(a, "said_places") else []:   # a finish asks twice
                print(line)
            a.said_places = True
            lost = nowhere([a.task], commit_of(a))
            out.update({"ran_nowhere": lost} if lost else {})
    if (a.result == "done" and card.get("builder") == a.role or a.result == "PASS" and card.get("reviewer") == a.role) and (card.get("adds") or settings().get("counters")):
        from team_land import added_only
        out["adds"] = added_only(card, getattr(a, "reported_as", None) or commit_of(a))   # of a joined commit the task's own part: the others may change the file
    if a.result == "done" and builder_of(card) == a.role and card.get("kind") != "documents":
        from team_evid import list_hash, list_of   # a report names the list it was built to: its revision and the hash of its text
        out.update(list_revision=list_of(a.task).get("revision", 0), list_hash=list_hash(a.task))
    if getattr(a, "cause", None):
        out["cause"] = a.cause
    for k in ("attacked", "not_attacked"):   # attack lines given on any other hand-over are kept with it
        if got[k] and a.result == "done":
            out.setdefault(k, got[k])
    return out


def on_card(a, text):
    """--follow-up "<card>: <text>": the finding is a point on the list of that card, when it has not started. True when it was put there."""
    task, _, said = text.partition(": ")
    path = ROOT / f"tasks/{task.strip()}.json"
    if not said.strip() or re.search(r"\s", task.strip()) or not path.exists():
        return False
    other = load(path)
    if other["status"] != "Specified" or task.strip() == a.task:
        print(f"Task {other['task']} is {other['status']}, so its list takes no new point: the finding becomes a card of its own.")
        return False
    listed = load(ROOT / f"acceptance/{other['task']}.json") if (ROOT / f"acceptance/{other['task']}.json").exists() else {"task": other["task"], "criteria": []}
    n = 1 + sum(str(c["id"]).startswith("F") for c in listed["criteria"])
    for _ in emit("add-point", a, other["task"], {"id": f"F{n}", "text": said.strip(), "passes": False, "evidence": "", "checked_by": "", "commit": "", "from_review": a.task}, listed):
        print(f"Point F{n} written on the list of task {other['task']}: {said.strip()} Its writer says how it is checked: team.py criterion product-manager {other['task']} --id F{n} --text \"...\" --check \"...\" --expect \"...\"")
    return True


def followup(a, record):
    """A finding outside the closed list becomes a card of its own, which the plan then owes a reviewer and an acceptance list."""
    parent, n, own = load(ROOT / f"tasks/{a.task}.json"), 1, []
    for text in record.get("followup") or []:
        if not on_card(a, text):
            own.append(text)
    for text in ["; ".join(f"({i}) {t}" for i, t in enumerate(own, 1)) if len(own) > 1 else own[0]] if own else []:   # several small ones of one verdict are one card
        while (ROOT / f"tasks/{a.task}-f{n}.json").exists():
            n += 1
        card = {"task": f"{a.task}-f{n}", "title": f"Follow-up of task {a.task}", "status": "Specified", "step": STEPS[0], "held_by": HUB,
                "next": "", "blocked": "none", "goal": text, "needs": [], "holds": [], "uses": None,
                "requirements": parent.get("requirements", []), "components": parent.get("components", []),
                "followup_of": record["id"], "updated": now()}
        from team_cards import write_card
        write_card(a.role, None, card)   # a new card passes the same check as one the coordinator writes
        print(f"Follow-up card {card['task']} written for the coordinator: it does not return task {a.task}.")


def dry_run(argv):
    """Run the command in a copy of the state and print what it would write. Nothing is written here."""
    with trial(ROOT) as (copy, env):
        done = subprocess.run([sys.executable, "-B", f"{copy}/team.py", *argv], env=env)
        would = [f"{rel} ({what})" for rel, what in written(ROOT, copy)]
        print("DRY RUN: nothing was written. " + ("It would write: " + ", ".join(would) if would else "It would write nothing."))
        return done.returncode


def merge_text(card, commit):
    from team_roles import merge_role
    from team_settings import host, landed_form, settings
    cfg = settings()
    person = " A second account approves the request before the merge (team.py approval); a request is merged by the push of the candidate or on the code host." if host(cfg) != "local" else ""
    if card.get("person_step"):   # the merge waits for the person; the duty says for what
        person = f" This task needs a person first ({card['person_step']}): the merge waits for that." + person
    return f"Merge task {card['task']}: PASS on commit {commit}.{person} All passed work goes on one commit, which is checked before the branch moves: team.py candidate {merge_role()}. A merge made another way is recorded: {landed_form(merge_role(), card['task'], head=commit)}"
