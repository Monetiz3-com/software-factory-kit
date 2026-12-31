#!/usr/bin/env python3
"""Three rules the owner does not negotiate: a merge is approved by a second account, never by the author's;
documents for people are written in plain business language; and what is merged where is recorded (the health dashboard is team_dash.py)."""
import re
import subprocess
import sys
from pathlib import Path

from team_core import KEPT, emit, HUB, ROOT, Refused, card_of, dump, journal, load, now, over, finished
from team_settings import host, landed_form, main_name, setting, settings

LONG, SHARE, AVERAGE = 30, 0.10, 22   # words in a long sentence, allowed share of long sentences, allowed average


def plain_findings(text):
    """Why a document is not in plain business language. Empty when it is."""
    body = re.sub(r"```.*?```", " ", text, flags=re.S)
    head = "\n".join(body.splitlines()[:25]).lower()
    prose = "\n".join(l for l in body.splitlines() if l.strip() and not l.lstrip().startswith(("|", "#", "-", "*", ">")) and not re.match(r"\s*\d+\.", l))
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", re.sub(r"`[^`]*`|\[([^\]]*)\]\([^)]*\)", r"\1", prose)) if len(s.split()) > 2]
    out = []
    if not re.search(r"^#+\s*(summary|in short|overview|what this is)", head, re.M):
        out.append("no short summary near the top (a section named Summary, In short or Overview)")
    if sentences:
        lengths = [len(s.split()) for s in sentences]
        long = [s for s in sentences if len(s.split()) > LONG]
        if len(long) / len(sentences) > SHARE:
            out.append(f"{len(long)} of {len(sentences)} sentences have more than {LONG} words; first: '{long[0][:90]}...'")
        if sum(lengths) / len(lengths) > AVERAGE:
            out.append(f"sentences average {sum(lengths) / len(lengths):.0f} words; keep the average at {AVERAGE} or below")
    return out


def cmd_plain(a):
    """Check that a document is written for a business reader: a summary first, short sentences. Exit 3 when not."""
    if not Path(a.file).is_file():
        raise Refused(f"There is no file {a.file}")
    found = plain_findings(Path(a.file).read_text(errors="replace"))
    for line in found:
        print("PLAIN " + line)
    print(f"{len(found)} findings." if found else "The document reads as plain business language.")
    if found:
        sys.exit(3)


def doc_problem(cfg, file, root):
    """Why an updated document may not be recorded yet, or None."""
    if file not in cfg.get("business_docs", []):
        return None
    if not root or not (Path(root) / file).exists():
        return f"{file} is a document for people. Give --root <folder of the code> so it can be checked for plain language"
    found = plain_findings((Path(root) / file).read_text())
    return f"{file} is not in plain business language: " + "; ".join(found) if found else None


def cmd_approval(a):
    """Record that the task's merge request was approved by a second account. The author's account never approves."""
    card, cfg = card_of(a.task), settings()
    if a.role not in (card.get("reviewer"), HUB, "product-manager"):
        raise Refused("The task's reviewer, the product manager or the coordinator records the approval")
    if host(cfg) == "local":
        raise Refused("An approval is not needed without a code host: the reviewer's PASS is the record. Nothing was written")
    if a.author.lower() == a.approver.lower():
        raise Refused("The approving account is the author's account. A second account approves: the reviewer's")
    accounts = cfg.get("accounts", {})
    if accounts.get("reviewers") and a.approver not in accounts["reviewers"]:
        raise Refused(f"{a.approver} is not one of the reviewing accounts {accounts['reviewers']} (config.json, accounts)")
    if accounts.get("builders") and a.author not in accounts["builders"]:
        raise Refused(f"{a.author} is not one of the writing accounts {accounts['builders']} (config.json, accounts). "
                      "Give the login that opened the request")
    if a.verify:
        import shutil
        if not shutil.which("gh"):
            raise Refused("--verify needs the gh command, which is not installed here. Record the approval without --verify")
        out = subprocess.run(["gh", "api", f"repos/{a.verify}/pulls/{a.pr}/reviews", "--jq",
                              '[.[]|select(.state=="APPROVED")|.user.login+" "+.commit_id]|join("\\n")'], capture_output=True, text=True)
        if out.returncode or not any(l.split()[0] == a.approver and l.split()[1].startswith(a.commit) for l in out.stdout.splitlines() if l.strip()):
            raise Refused(f"The code host shows no approval by {a.approver} on commit {a.commit} of request {a.pr}")
    dump(f"approvals/{a.task}.json", {"task": a.task, "pr": a.pr, "author": a.author, "approver": a.approver, "commit": a.commit,
                                      "verified_on_host": bool(a.verify), "by": a.role, "time": now()})
    journal(a.role, "approval", task=a.task, pr=a.pr)
    print(f"Approval of task {a.task} recorded: request {a.pr}, author {a.author}, approved by {a.approver} on {a.commit}.")
    if not a.verify and host(cfg) != "local":
        print("NOT CHECKED ON THE CODE HOST: this is a record of two names. It was not compared with the approval on the host. "
              "On GitHub, record it again with --verify <owner>/<repository> so the tool reads the approval from the host.")


def close_problem(cfg, task):
    """Why a task may not close under the two-account rule, or None."""
    if host(cfg) == "local":
        return None
    from team_evid import counted
    path = ROOT / f"approvals/{task}.json"
    if path.exists():
        approved = load(path)["commit"]
        verified = {c.get("commit") or "" for c in counted(task)}
        if all(v.startswith(approved) or approved.startswith(v) for v in verified if v):
            return None
        return (f"Task {task} cannot close: the approval is for commit {approved}, the verdict for {sorted(verified)}. "
                "The reviewer's account approves the verified commit, then records the approval again")
    return (f"Task {task} cannot close: no approval by a second account is recorded. The reviewer's account approves the "
            "merge request, then: team.py approval <role> " + task + " --pr N --author <login> --approver <login> --commit <sha>")


def qa_records():
    return sorted((load(p) for p in (ROOT / "qa").glob("*.json")), key=lambda r: r["time"]) if (ROOT / "qa").exists() else []


def qa_owed(cards, agents):
    """Why a test of the whole product is owed now, or None. Only when a role named qa exists."""
    cfg = settings()
    every = setting("qa_every")
    if not every or not any(s["role"] == "qa" for s in agents) and "qa" not in cfg.get("roles", {}):
        return None
    runs = qa_records()
    done = sorted(c["task"] for c in cards if finished(c))
    covered = set(runs[-1]["tasks"]) if runs else set()
    fresh = [t for t in done if t not in covered]
    if runs and runs[-1]["result"] == "fail" and not fresh:
        return None   # the defects are with the coordinator as messages; nothing new to test
    if len(fresh) >= every or (done and all(over(c) for c in cards) and fresh):
        return f"{len(fresh)} tasks are done since the last test of the whole product ({fresh[:8]}). Send qa an assign to test the development branch"
    return None


def cmd_qa(a):
    """The qa role records one test of the whole product on one commit: what was run, what was not, and the result."""
    from team_core import journal, new_id, now, records
    if a.role != "qa":
        raise Refused("Only the role qa records a test of the whole product")
    if a.result == "pass" and a.defects:
        raise Refused("A pass has no open defects. Record fail, or leave --defects out")
    if a.result == "fail" and not a.defects:
        raise Refused("A fail names its defects: --defects \"<what fails, how to see it>; ...\"")
    done = sorted(c["task"] for c in records("card") if finished(c))
    record = {"id": new_id(a.role), "time": now(), "commit": a.commit, "result": a.result, "ran": a.ran, "not_run": a.not_run or "",
              "defects": [d.strip() for d in (a.defects or "").split(";") if d.strip()], "tasks": done}
    dump(f"qa/{record['id']}.json", record)
    journal(a.role, "qa", commit=a.commit, result=a.result)
    print(f"Test of the whole product recorded: {a.result} on {a.commit}, covering {len(done)} done tasks."
          + (" Send the coordinator a blocker that lists the defects; it makes a fix task for each." if a.result == "fail" else ""))


def landed(task, branch):
    """The merge record of a task on a branch, or None: none was written, or the branch does not hold the work any more."""
    path = ROOT / f"landed/{task}--{branch.replace('/', '_')}.json"
    record = load(path) if path.exists() else {}
    return record if record and not record.get("gone") else None


def cmd_landed(a):
    """Record that a task's verified work was merged into a branch. Only verified and approved work can land."""
    if a.from_git:
        return landed_from_git(a)
    if a.seen:
        return main_seen(a)
    if not (a.task and a.branch and a.commit):
        raise Refused("A merge record names its task, --branch and --commit")
    if a.role not in ("merger", HUB):
        raise Refused("The merger merges and records the merge. In a project without a merger the coordinator does. Nobody else merges")
    if getattr(a, "what", None) == "documents":
        held_back(a)
        return landed_documents(a)
    write_landed(a, landed_ready(a))


def held_back(a):
    """Refuse a merge that the owner's word holds: the code of a task moves only when the task may. A candidate the development branch
    holds already (`there`) has moved, and only its records are missing; the owner's own words for the main branch are the later word."""
    from team_owner import hold_text
    if not getattr(a, "there", False) and not (a.branch == main_name() and a.owner_said) and hold_text(card_of(a.task)):
        raise Refused(f"Task {a.task} does not move now, so no merge of it is recorded: {hold_text(card_of(a.task))}")


def landed_ready(a):
    """Every rule of a merge record, asked before one is written, and before the development branch moves. Returns what the record says of its proof."""
    from team_evid import counted
    held_back(a)
    crit = counted(a.task)
    if not crit or not all(c["passes"] for c in crit) or len({c.get("commit") for c in crit}) != 1:
        raise Refused(f"Task {a.task} has no PASS on one commit. Only verified work is merged")
    cfg = settings()
    from team_evid import stale_pass, verdicts
    why = close_problem(cfg, a.task) or stale_pass(a.task, a.root)
    if why:
        raise Refused(why.replace("cannot close", "cannot be merged"))
    from team_life import CLOSE, REFRESH, SELECT, stage_of
    card, seen = load(ROOT / f"tasks/{a.task}.json"), verdicts(a.task)
    first = not KEPT.of("landed", a.task)
    if stage_of(card) != CLOSE and (first or stage_of(card) not in (REFRESH, SELECT)) or not seen or seen[-1]["result"] != "PASS":
        raise Refused(f"Task {a.task} is at '{stage_of(card)}'" + ("" if seen and seen[-1]["result"] == "PASS" else f" and the last verdict of its reviewer {card.get('reviewer')} is not a PASS")
                      + f". A merge is recorded when the card is at '{CLOSE}': after the PASS hand-over of the card's reviewer, not before")
    if not a.pr and host(cfg) != "local":
        raise Refused(f"With a code host the merge record names its request, and nothing names the one of task {a.task}: team.py card coordinator {a.task} --pr <number>, or --pr <number> with team.py landed")
    from team_land import git, merge_problems, repository
    from team_tests import join_lack
    dev, held = cfg.get("merge", {}).get("dev") or "dev", getattr(a, "held", None) or [(a.task, a.commit, crit[0].get("commit") or "")]
    tasks = [t for t, _, _ in held]
    before = landed(a.task, dev) if a.branch == main_name() != dev else None
    proof = merge_problems(a, crit[0].get("commit") or "", before)   # the verdict's commit is what is merged, on the present base
    root = repository(a.root)
    there = root and git(root, "rev-parse", "--verify", "-q", a.commit + "^{commit}")
    sides = (git(root, "rev-list", "--parents", "-n", "1", there) or "").split()[1:] if there else []
    below = "" if before or not first else next((why for kind, why in emit("unjudged", card, root, proof["head"], a.base or next(iter(sides), None), merged=not getattr(a, "held", None)) if kind), "")
    if below:
        raise Refused(f"Task {a.task} cannot be recorded as merged: {below}")
    sides += [proof["head"]] if len(sides) == 1 and not before and git(root, "rev-parse", "--verify", "-q", (proof.get("head") or "-") + "^{commit}") else []   # a squash names one side only
    lack = join_lack(root, there, None if before else [*tasks, *(proof.get("joined") or {}).get("with", {})], sides, a.task) if sides else ""
    if lack:
        raise Refused(f"Task {a.task} cannot be recorded as merged: {lack}")
    from team_evid import run_lack
    lack = "" if before else run_lack(card, "close", {"refs": {"commit": getattr(a, "checked", None) or a.commit}, "verdict": crit[0].get("commit") or "", "root": a.root})   # the merge before was judged by it
    if lack:
        raise Refused(f"Task {a.task} cannot be recorded as merged: {lack}")
    standing = cfg.get("main_after", "release") == "task"   # the owner agreed at the start that every done task goes to the main branch
    if a.branch == main_name() and not a.owner_said and not standing:
        raise Refused(f"A merge into {a.branch} is the owner's decision: add --owner-said \"<the owner's words, or the approval on the host>\". "
                      "Only the setting main_after = task, which the owner agrees at the start, allows it without")
    run_on = (getattr(a, "checked", None) or a.commit) if not before else before.get("run_on") or ""
    if run_on:
        from team_checks import tree_of
        from team_owed import gate
        from team_place import nowhere
        tasks = before.get("with") or [a.task] if before else tasks
        lost = nowhere(tasks, run_on, a.root)
        made = getattr(a, "checked", None)
        if a.branch == dev:   # what has to be known about the joined commit: one gate, whoever merged it, and where
            proof = {**proof, **gate(a.role, root, a.base_of if made else git(root, "rev-parse", "--verify", "-q", f"{a.commit}^1") if root else None, made or there or run_on, held, not made or a.there, getattr(a, "without_proofs", ""))}
        proof = {**proof, "run_on": run_on, "run_tree": (before or {}).get("run_tree") or tree_of(run_on, a.root), **({"with": tasks} if len(tasks) > 1 else {}), **({"ran_nowhere": lost} if lost else {})}
    return proof


def write_landed(a, proof):
    """Write the record of a merge, and let the scheduler close the card."""
    from team_core import journal, now
    from team_land import stamp
    said = a.owner_said or ("setting main_after = task, agreed by the owner at the start" if a.branch == main_name() else "")
    dump(f"landed/{a.task}--{a.branch.replace('/', '_')}.json", {"task": a.task, "branch": a.branch, "pr": a.pr, "commit": a.commit,
                                                                 "owner_said": said, "by": a.role, "time": now(), "at": stamp(), **proof})
    journal(a.role, "landed", task=a.task, branch=a.branch, commit=a.commit)
    print(f"Task {a.task} recorded as merged into {a.branch} at {a.commit}" + (f" (request {a.pr})." if a.pr else "."))
    emit("landed", a.role, a.task, a.branch)   # the scheduler closes the card and the documents duties go out


def write_earlier(role, task, why):
    """Write that the main branch holds a task which an earlier version of the kit finished (team_earlier): it has no verdict and no merge that the rules of today would accept, so the record says whose word it stands on."""
    from team_core import journal, now
    from team_land import stamp, tip_of
    main = main_name()
    commit = tip_of(main) or ""
    dump(f"landed/{task}--{main.replace('/', '_')}.json", {"task": task, "branch": main, "pr": None, "commit": commit, "owner_said": "", "checked": "finished by an earlier version", "why": why, "by": role, "time": now(), "at": stamp()})
    journal(role, "landed", task=task, branch=main, commit=commit, earlier=why)


READ = "read from git"


def landed_from_git(a):
    """Asked by each save of one role (team_roles.main_reader): which merges into the development branch the main branch holds as it is now, however
    they got there (a merge, a squash, a rebase). What it holds gets its record on the main branch; a record whose work was taken
    back (a revert, a branch set back) is marked as gone; where git cannot tell, that is recorded too, for the page. The record says
    that a merge has happened and claims no permission for it, so it carries no words of the owner and moves no card."""
    from team_core import journal, now
    from team_content import BACK, still_on
    from team_land import reached, stamp, tip_of
    from team_roles import main_reader
    dev, main = settings().get("merge", {}).get("dev") or "dev", main_name()
    if a.role != main_reader() or dev == main:
        return
    on_dev = {r["task"]: r for r in (load(p) for p in sorted((ROOT / "landed").glob("*.json"))) if r.get("branch") == dev and r.get("for", "code") == "code"} if (ROOT / "landed").is_dir() else {}
    on_main = {t: landed(t, main) for t in on_dev if landed(t, main)}
    tip, there, unsure, back = reached(main, dev, on_dev, {t: r["commit"] for t, r in on_main.items()})
    if not tip:
        return
    for task, (fate, why) in still_on(tip, tip_of(dev), on_dev, there).items():   # its commit is part of the branch, and its files say otherwise
        there.pop(task)
        if fate == BACK:
            back[task] = why
        else:
            unsure[task] = why
    name = lambda task: f"landed/{task}--{main.replace('/', '_')}.json"
    new = [t for t in there if t not in on_main]
    for task in new:
        dump(name(task), {"task": task, "branch": main, "pr": None, "commit": on_dev[task]["commit"], "tip": tip, "checked": READ, "shown_by": there[task],
                          "owner_said": "", "by": a.role, "time": now(), "at": stamp()})
        journal(a.role, "landed", task=task, branch=main, commit=on_dev[task]["commit"], checked=READ)
    if new:
        print(f"READ FROM GIT the branch {main} holds {len(new)} more tasks at {tip[:12]}: {', '.join(sorted(new))}. Their merge records are written.")
    lost = {}
    for task, record in on_main.items():
        if task in there or record.get("checked") != READ and not in_git(record["commit"]):   # a commit that git here does not know contradicts nobody
            continue
        lost[task] = f"taken back by {back[task][:12]}" if task in back else "git cannot tell any more" if task in unsure else "the branch does not hold it any more"
        dump(name(task), {**record, "by": a.role, "written_by": record.get("written_by") or record.get("by"), "gone": {"tip": tip, "why": lost[task], "time": now()}, "at": stamp()})
        journal(a.role, "landed", task=task, branch=main, commit=record["commit"], checked=READ, gone=lost[task])
    if lost:
        print(f"READ FROM GIT the branch {main} holds {len(lost)} tasks less at {tip[:12]}: " + "; ".join(f"{t} ({why})" for t, why in sorted(lost.items())) + ".")
    doubts = not_known(main)
    for task in doubts - set(unsure):   # git can tell again: the doubt is settled, and the record says since which tip
        dump(delivery_file(task, main), {**load(ROOT / delivery_file(task, main)), "settled": tip, "by": a.role})
    fresh = [t for t in sorted(unsure) if t not in doubts]
    for task in fresh:
        dump(delivery_file(task, main), {"task": task, "branch": main, "commit": on_dev[task]["commit"], "for": "delivery", "tip": tip, "checked": "not known", "why": unsure[task], "by": a.role, "time": now(), "at": stamp()})
    if fresh:
        for why in sorted({unsure[t] for t in fresh}):
            print(f"DELIVERY NOT KNOWN {', '.join(sorted(t for t in fresh if unsure[t] == why))}: {why}. {record_it(a.role)}")


def in_git(commit):
    from team_land import git
    return bool(git(str(ROOT), "rev-parse", "--verify", "-q", f"{commit}^{{commit}}"))


def delivery_file(task, main):
    return f"landed/{task}--{main.replace('/', '_')}--delivery.json"


def record_it(role=HUB):
    """The one command that settles a delivery git cannot show, for the chat of this role."""
    return "Look at the branch; when it holds the task, record it: " + landed_form(role, branch=main_name(), commit="<the commit there>")


def not_known(main):
    """The tasks for which neither git nor a record can tell whether the main branch holds them."""
    end = f"--{main.replace('/', '_')}--delivery.json"
    return {p.name[:-len(end)] for p in (ROOT / "landed").glob("*" + end) if not landed(p.name[:-len(end)], main) and not load(p).get("settled")} if (ROOT / "landed").is_dir() else set()


def moves_of_main():
    """[(the tip of the main branch that a record names, the time of the record, the record)] for what git showed and no word of the owner covers."""
    found = [load(p) for p in sorted((ROOT / "landed").glob("*.json"))] if (ROOT / "landed").is_dir() else []
    free = settings().get("main_after", "release") == "task"
    return [((r.get("gone") or r)["tip"], r.get("at", ""), r) for r in found if r.get("gone") or r.get("checked") == READ and not r.get("owner_said") and not free]


def main_moved():
    """One line for the coordinator when the main branch gained or lost tasks and no word of the owner is recorded for it. It
    is shown until the coordinator says which tip it has read (landed --seen), whatever it writes in between."""
    from team_core import lines_of
    seen = {tip for e in lines_of(ROOT / f"journal/{HUB}.jsonl") if e["event"] == "main-seen" for tip in e["tips"]}
    new = sorted((m for m in moves_of_main() if m[0] not in seen), key=lambda m: m[1])
    if not new:
        return ""
    came, went = [r for _, _, r in new if not r.get("gone")], [r for _, _, r in new if r.get("gone")]
    text = [f"it holds task{'s' if len(came) > 1 else ''} {', '.join(sorted(r['task'] for r in came))} since {came[-1]['time']}"] if came else []
    text += ["it holds no more " + ", ".join(f"task {r['task']} ({r['gone']['why']})" for r in went)] if went else []
    return (f"THE BRANCH {main_name()} MOVED: {'; '.join(text)} (read from git), and no word of the owner is recorded for it. When the owner did it, nothing is to do; when nobody knows, "
            f"ask the owner. Then: team.py landed {HUB} --seen {new[-1][0][:12]}")


def main_seen(a):
    """The coordinator has read that the main branch moved, up to this tip: a record that comes in later is still said."""
    from team_core import journal
    if a.role != HUB:
        raise Refused("The coordinator says that it has read a move of the main branch")
    moves = moves_of_main()
    known = [at for tip, at, _ in moves if tip.startswith(a.seen.lower())]
    if len(a.seen) < 7 or not known:
        raise Refused(f"No record says that {main_name()} was at {a.seen}. team.py brief {HUB} names the tip")
    journal(HUB, "main-seen", tips=sorted({tip for tip, at, _ in moves if at <= max(known)}))
    print(f"Read: {main_name()} at {a.seen}.")


def landed_documents(a):
    """Record that the documents of a closed task were merged: every commit a document was recorded at is covered by it."""
    from team_core import journal, now
    from team_papers import docs_missing, docs_unmerged
    from team_life import REFRESH, stage_of
    from team_land import git, stamp
    card = card_of(a.task)
    if stage_of(card) != REFRESH or docs_missing(a.task):
        raise Refused(f"Task {a.task} is at '{stage_of(card)}'" + (f" and has no record for {docs_missing(a.task)}" if docs_missing(a.task) else "")
                      + f". The merge of its documents is recorded when the card is at '{REFRESH}' and every required document is recorded")
    left = docs_unmerged(a.task)
    if not left:
        raise Refused(f"Task {a.task} has no document that was updated at a commit outside its merge records: there is nothing to merge. Its reviewer checks the documents next")
    if not a.pr and host(settings()) != "local":
        raise Refused(f"With a code host the merge record names its request, and nothing names the one of task {a.task}: team.py card coordinator {a.task} --pr <number>, or --pr <number> with team.py landed")
    outside = [c for c in left if a.root and git(a.root, "merge-base", "--is-ancestor", c, a.commit) is None]
    if outside:
        raise Refused(f"Commit {', '.join(outside)}, at which a document of task {a.task} was recorded, is not part of {a.commit}. Merge the documents first, then record the merge commit")
    dump(f"landed/{a.task}--{a.branch.replace('/', '_')}--documents.json", {"task": a.task, "branch": a.branch, "pr": a.pr, "commit": a.commit, "for": "documents",
                                                                           "covers": left, "by": a.role, "time": now(), "at": stamp()})
    journal(a.role, "landed", task=a.task, branch=a.branch, commit=a.commit, what="documents")
    print(f"The documents of task {a.task} are recorded as merged into {a.branch} at {a.commit}" + (f" (request {a.pr})." if a.pr else "."))
    emit("docs-recorded", a.role, a.task)   # the scheduler gives the check of the documents to the card's reviewer
