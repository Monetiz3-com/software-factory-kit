#!/usr/bin/env python3
"""Reading the workspace: search across every record, the full history of one task, and whether the plan is aligned."""
import json

import subprocess

from team_arch import card_components, component_note, components
from team_core import HUB, ROOT, Refused, load, open_messages, records, finished, cancelled
from team_plan import focus, short
from team_gap import plan_problems
from team_brief import held_cards
from team_short import shorten

KINDS = ["status", "card", "acceptance", "doc", "message", "note", "reflection", "journal", "lesson", "decision", "requirement"]


def stamp(record):
    return record.get("time") or record.get("updated") or ""


def line(kind, r):
    """One short line for a record, so a search result is quick to read."""
    who = r.get("role") or r.get("from") or r.get("asked_by") or r.get("held_by") or ""
    text = r.get("subject") or r.get("text") or r.get("decision") or r.get("failed_approach") or r.get("lesson") \
        or r.get("went_wrong") or r.get("doing") \
        or r.get("title") or r.get("event") or ""
    extra = f" [{r['result']}]" if r.get("result") else ""
    return f"{stamp(r)} | {kind} | task {r.get('task', r.get('id', '-'))} | {who} | {shorten(str(text), 140)}{extra} | id {r.get('id', '-')}"


def cmd_search(a):
    """Find records that hold every given word. Newest first. --full prints whole records."""
    words = [w.lower() for w in a.word.split()]
    hits = []
    for kind in ([a.kind] if a.kind else KINDS):
        for n, r in enumerate(records(kind), 1):
            r = {"id": f"D{n}", **r} if kind == "decision" else r   # the place of the line is the number a command names
            text = json.dumps(r, ensure_ascii=False).lower()
            who = (r.get("role"), r.get("from"), r.get("to"), r.get("held_by"), r.get("asked_by"))
            if all(w in text for w in words) and (not a.task or str(r.get("task")) == a.task) \
                    and (not a.by or a.by in who) and (not a.since or stamp(r) >= a.since):
                hits.append((stamp(r), kind, r))
    hits.sort(key=lambda h: h[0], reverse=True)
    for _, kind, r in hits[:a.limit]:
        print(json.dumps({"kind": kind, **r}, ensure_ascii=False) if a.full else line(kind, r))
    print(f"{len(hits)} records found" + (f", newest {a.limit} shown. Narrow with --task, --role, --kind, --since." if len(hits) > a.limit else "."))


def cmd_history(a):
    """Everything that happened on one task, oldest first: the card, each message, reflection, decision, result and document."""
    card_path = ROOT / f"tasks/{a.task}.json"
    if not card_path.exists() and not any((ROOT / d / f"{a.task}.json").exists() for d in ("acceptance", "docs", "approvals")):
        raise Refused(f"There is no card for task {a.task}, and no record of it. team.py plan --all lists the tasks")
    if card_path.exists():
        c = load(card_path)
        print(f"TASK {c['task']} '{c['title']}': {c['status']}, step {c['step']}, held by {c['held_by']}. Goal: {c.get('goal', '')}. "
              f"Needs {c.get('needs', [])}. Next: {c['next']}. Blocked: {c['blocked']}.")
        from team_life import stage_of
        from team_hist import stages_passed
        print(f"STEPS: {' > '.join(stages_passed(a.task))}. Now: {stage_of(c)}.")
        from team_hist import owner_moves
        for m in owner_moves(a.task):   # read from the coordinator's journal: a card cannot drop one
            print(f"MOVED ON THE OWNER'S WORD: from '{m['from']}' to '{m['to']}' by {m['by']}, {m['time']}: \"{m['words']}\"")
        for name, value in (c.get("extra") or {}).items():   # fields of the project's own plan that the tool does not use
            print(f"EXTRA {name}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}")
    points = ROOT / f"acceptance/{a.task}.json"
    if points.exists():
        from team_evid import counted, moved_points
        crit = counted(a.task)
        print(f"ACCEPTANCE: {sum(p['passes'] for p in crit)} of {len(crit)} passed. Open: {[p['id'] for p in crit if not p['passes']]}. "
              f"Verified on commit: {sorted({p.get('commit') or 'none' for p in crit})}" + (f". Checked elsewhere: {', '.join(moved_points(a.task))}" if moved_points(a.task) else ""))
    approval, arch = ROOT / f"approvals/{a.task}.json", ROOT / f"arch/{a.task}.json"
    if approval.exists():
        r = load(approval)
        print(f"APPROVAL: request {r['pr']}, author {r['author']}, approved by {r['approver']} on commit {r['commit']}, "
              f"{'read from the code host' if r.get('verified_on_host') else 'a record only, not checked on the code host'}")
    else:
        print("APPROVAL: none recorded")
    if arch.exists():
        r = load(arch)
        print(f"ARCHITECTURE CHECK: {'clean' if r.get('clean') else 'not clean'} on commit {r.get('commit', '?')}")
    for path in sorted((ROOT / "landed").glob(f"{a.task}--*.json")) if (ROOT / "landed").exists() else []:
        r = load(path)
        if r.get("for") == "delivery":
            from team_gate import not_known, record_it
            if a.task in not_known(r["branch"]):
                print(f"DELIVERY NOT KNOWN: git cannot tell whether {r['branch']} holds it. {record_it()}")
            continue
        print(f"MERGED{' (documents)' if r.get('for') == 'documents' else ''}: into {r['branch']} at {r['commit']}" + (f" (request {r['pr']})" if r.get("pr") else "") + f" by {r['by']}"
              + (f". The proofs of its deep tasks were not repeated on the joined commit: {r['proofs_left_out']}" if r.get("proofs_left_out") else ""))
    docs = ROOT / f"docs/{a.task}.json"
    if docs.exists():
        print("DOCUMENTS: " + ", ".join(f"{name} {d['state']}" for name, d in load(docs)["files"].items()))
    events = [(stamp(r), kind, r) for kind in ("message", "note", "reflection", "decision", "lesson", "journal")
              for r in records(kind) if str(r.get("task")) == a.task and (kind != "journal" or r.get("event") == "status")]
    for _, kind, r in sorted(events, key=lambda e: e[0]):
        print(line(kind, r))
        if kind in ("message", "note") and (r.get("body") or (kind == "note" and len(str(r.get("text", ""))) > 140)):
            print("    " + str(r.get("body") or r.get("text")).rstrip().replace("\n", "\n    "))   # the whole report, verdict or note


GROUP = 5   # more equal findings than this are one line: the count, what is wrong, the first three, and how many more


def plan_groups(cards):
    """Every finding of the plan, equal ones together: (severity, noun, text, [ids]). What blocks a start comes first.
    A blocker stops the agreement of the plan or the start of its card; a warning stops nothing. The noun of a finding
    that the plan check itself makes (not a check of one card) ends with a space: it is printed without the severity."""
    import re
    from team_gap import needs_gap, whole_lacks
    from team_check import findings
    same, comps = {}, components()
    for p in plan_problems(cards):
        found = re.match(r"(task|requirement|component) (\S+) (.*)", p, re.S)
        noun, ident, text = found.groups() if found else ("", "", p)
        same.setdefault(("blocker", noun + " ", text), []).append(ident)
    checks = findings(cards) + [("warning", c["task"], component_note(c, comps)) for c in cards if c["status"] == "Specified" and component_note(c, comps)]
    for severity, task, text in checks:
        if task not in same.get((severity, "task ", text), []):   # a circle of needs is found by both
            same.setdefault((severity, "task", text), []).append(task)
    for ident, text in whole_lacks(cards):
        same.setdefault(("warning", "requirement", text), []).append(ident)
    gap, source = needs_gap(cards)
    if gap:   # one finding for all of them, however many
        same[("warning", "needs", f"fewer needs on the card than in the plan file {source}")] = [f"{t} (the plan also names {', '.join(n)})" for t, n in gap]
    return sorted(((sev, noun, text, ids) for (sev, noun, text), ids in same.items()), key=lambda g: g[0] != "blocker")


def cmd_plan(a):
    if getattr(a, "chain", False):
        from team_speed import cmd_chain
        return cmd_chain(list(records("card")))
    """Print every way the plan is out of line, equal findings as one line, what blocks a start first; or say it is aligned."""
    from team_check import shape_lines
    cards = list(records("card"))
    if getattr(a, "next_up", False):
        from team_speed import next_lines
        print("\n".join(next_lines(cards)))
        return
    from team_project import project
    groups, bare = plan_groups(cards), project() is not None and not list(records("requirement"))
    blocking = sum(len(ids) for sev, _, _, ids in groups if sev == "blocker")
    if a.json:
        print(json.dumps({"aligned": not blocking and not bare, "blockers": blocking, "warnings": sum(len(g[3]) for g in groups) - blocking,
                          "findings": [{"severity": sev, "about": noun.strip() or "plan", "text": text, "count": len(ids), "ids": ids} for sev, noun, text, ids in groups],
                          "shape": shape_lines(cards)}, indent=2, ensure_ascii=False))
        return
    lines = []
    for sev in ("blocker", "warning"):
        mine = [g for g in groups if g[0] == sev]
        if mine:
            lines.append(f"PLAN {'BLOCKS A START' if sev == 'blocker' else 'WARNINGS, which block nothing'}: {sum(len(g[3]) for g in mine)} findings of {len(mine)} kind{'s' if len(mine) > 1 else ''}")
        for _, noun, text, ids in mine:
            if noun == "needs":
                lines.append(f"PLAN warning {len(ids)} {'task has' if len(ids) == 1 else 'tasks have'} {text}: " + ", ".join(ids if a.all else ids[:3])
                             + (f" and {len(ids) - 3} more" if len(ids) > 3 and not a.all else "")
                             + ". Set them: team.py card coordinator <task> --needs <every need>, or many at once: team.py cards coordinator --from <file>")
            elif len(ids) > GROUP:
                lines.append(f"PLAN {sev} {len(ids)} {noun.strip()}s, each {text}: " + ", ".join(ids if a.all else ids[:3]) + ("" if a.all else f" and {len(ids) - 3} more"))
            else:
                lines += [f"PLAN {'' if noun.endswith(' ') else sev + ' '}{noun.strip()} {i} {text}".replace("PLAN  ", "PLAN ") for i in ids]
    for line in lines if a.all else lines[:40]:
        print(line)
    if len(lines) > 40 and not a.all:
        print(f"PLAN ... and {len(lines) - 40} more lines; team.py plan --all prints every one")
    for line in shape_lines(cards):
        print(line)
    from team_gap import forced_rows, suspicious_needs
    for line in forced_rows(cards):
        print(line)
    from team_queue import depth_line
    odd, most = suspicious_needs(cards)
    if odd:
        print(f"PLAN SUSPICIOUS NEEDS: {len(odd)} needs join two tasks that share no file and no interface (provides, uses) and give no reason. That proves nothing: it is where to look first, the first ones first. "
              f"At most {most} cards could start if none of them were real: a bound, not a result. "
              "The product manager gives a real one its reason (team.py card product-manager <task> --needs-why \"<needed task>=<the file, contract or symbol>\"), or turns it into an order (--needs <the real needs, or none> --after <task>)")
        if a.all or len(odd) <= 3:
            for task, need in odd:
                print(f"  task {task} needs task {need}")
        else:   # the plan stays short: the first three, and the count of the others
            print("  " + "; ".join(f"task {task} needs task {need}" for task, need in odd[:3]) + f"; and {len(odd) - 3} more (team.py plan --all lists each)")
    print(depth_line(cards) + ". The longest chain, not the count of tasks, says how far the end is.")
    print(f"{blocking} plan problems block a start. team.py plan --all names every task; --json gives the list." if blocking
          else "No finding, and nobody can say that the plan is aligned: no requirement is recorded, so no task is compared with one (team.py requirement product-manager --id R1 --text \"...\")." if bare
          else "The plan is aligned: every requirement has a task, every need exists, the next tasks are ready to start.")


def cmd_code(a):
    """Search the code itself: lines that hold every given word, in files tracked by git."""
    words = a.word.split()
    args = ["git", "-C", a.root, "grep", "-n", "-I", "-i", "--all-match"] + [x for w in words for x in ("-e", w)]
    hits = subprocess.run(args, capture_output=True, text=True).stdout.splitlines()
    for hit in hits[:a.limit]:
        print(shorten(hit, 220))
    print(f"{len(hits)} lines found in files that hold every word" + (f", first {a.limit} shown." if len(hits) > a.limit else "."))


def cmd_metrics(a):
    """How the work is going, from the records: per task the rounds and turns, and the totals."""
    cards, messages = list(records("card")), list(records("message"))
    turns = {}
    for e in records("journal"):
        if e.get("event") == "status" and e.get("task") not in (None, "none"):
            turns[e["task"]] = turns.get(e["task"], 0) + 1
    started = sorted((c for c in cards if c["status"] != "Specified"), key=lambda c: c["updated"])
    if len(started) > 40:   # a long run: the 40 tasks touched last, and the totals
        print(f"{len(started) - 40} earlier tasks are not listed; one task: team.py history <task>.")
    for c in started[-40:]:
        mine = [m for m in messages if m["task"] == c["task"]]
        fails = sum(m.get("result") == "NOT PASS" for m in mine)
        asks = sum(m["type"] in ("question", "blocker", "escalation") for m in mine)
        print(f"TASK {c['task']}: {c['status']}, step {c['step']}, verification rounds failed {fails}, turns {turns.get(c['task'], 0)}, "
              f"questions and blockers {asks}, hand-overs {sum(m['type'] == 'handover' for m in mine)}")
    done = [c for c in cards if finished(c)]
    fails = sum(m.get("result") == "NOT PASS" for m in messages)
    passes = sum(m.get("result") == "PASS" for m in messages)
    print(f"TOTAL: {len(done)} of {sum(not cancelled(c) for c in cards)} tasks done; verdicts {passes} PASS, {fails} NOT PASS; "
          f"first-time pass rate {round(100 * sum(1 for c in done if not any(m['task'] == c['task'] and m.get('result') == 'NOT PASS' for m in messages)) / len(done)) if done else 0}%; "
          f"lessons {len(list(records('lesson')))}, decisions {len(list(records('decision')))}.")


def cmd_takeover(a):
    """Everything a new chat needs to take over a role whose chat died: nothing is in the old chat that is not here."""
    from team_core import ROOT, journal, load, open_messages
    cards = list(records("card"))
    held = shown = [c for c in cards if c["held_by"] == a.role]
    if len(held) > 12:   # a role with many cards reads the ones in work, blocked or ready; the rest are one command away
        shown = focus(cards, held)[:12]
    print(f"You take over the role {a.role}. The chat before you is gone; the records below are complete.")
    if len(held) > len(shown):
        print(f"This role holds {len(held)} cards. Shown: the first {len(shown)} in work, blocked or ready. The others: team.py show {a.role}; one task: team.py history <task>.")
    for c in shown:
        print(f"\nCARD {c['task']}: branch {c.get('branch') or 'not recorded'}, files {c.get('holds', [])}, only adds to {c.get('adds') or 'none'}, components "
              f"{card_components(c)}, reviewer {c.get('reviewer')}, requirements {c.get('requirements', [])}")
        print(f"  step {c['step']}, next on the card: {c['next']}; goal: {c.get('goal', '')}")
        points = ROOT / f"acceptance/{c['task']}.json"
        from team_evid import moved_to
        for p in (load(points)["criteria"] if points.exists() else []):
            print(f"  POINT {p['id']} ({'moved to task ' + moved_to(p) if moved_to(p) else 'passes' if p['passes'] else 'open'}): {shorten(p['text'], 300)}")
        a.task = c["task"]
        cmd_history(a)
    if not held:
        print("This role holds no task now. Record your status and wait for the coordinator.")
    status = ROOT / f"status/{a.role}.json"
    if status.exists():
        s = load(status)
        print(f"\nTHE CHAT BEFORE YOU last recorded ({s['updated']}): doing: {s.get('doing', '')}; next: {s.get('next', '')}; blocked: {s.get('blocked', 'none')}")
    inbox = open_messages(a.role)
    print(f"\nOPEN MESSAGES ({len(inbox)}): " + "; ".join(f"{m['id']} {m['type']}: {m['subject']}" for m in inbox))
    mine = [r for r in records("reflection") if r["role"] == a.role][-3:]
    for r in mine:
        print(f"LAST HAND-OVER NOTE, task {r['task']} {r['step']}: well: {r['went_well']}; wrong: {r['went_wrong']}; "
              f"unverified: {r.get('unverified', '')}; failed approach: {r.get('failed_approach', '')}")
    for l in list(records("lesson"))[-10:]:
        print(f"LESSON: {l['text']}")
    print("\nNext: acknowledge the open messages, record your status (team.py status), continue at the step on the card.")
    journal(a.role, "takeover")


SHOW_MOST = 3600   # characters of the cards that show prints


def cmd_show(a):
    """Where am I: status, cards held, open messages, lessons, what others reflected on my tasks."""
    status_path = ROOT / f"status/{a.role}.json"
    held, shown, rest = held_cards(a.role, 12)
    tasks = {c["task"] for c in held}
    inbox = open_messages(a.role)
    from team_life import stage_of
    from team_depth import depth_of, duties
    from team_stand import probe_lines
    from team_evid import list_of, waits_for
    from team_inbox import rule_applies
    said = {}   # what was noted on the tasks it holds: the packet of a turn carries it, so that no agent has to know that there is more to ask for
    for note in records("note"):
        if note.get("task") in tasks:
            said.setdefault(note["task"], []).append(f"{note['role']}: {short(note['text'], 300)}")
    some = lambda lines: lines[:6] + [f"... and {len(lines) - 6} more rules: team.py brief {a.role} --rules"] * (len(lines) > 6)
    point = lambda p: f"{p['id']}{' (passed)' if p.get('passes') else ''}: {short(p['text'], 300)}" + (f" Check: {short(p['check'], 200)}. Expect: {short(p.get('expect') or '', 200)}" if p.get("check") else "")
    extra = lambda c: {"step": stage_of(c), "points": [point(p) for p in list_of(c["task"]).get("criteria") or [] if not p.get("moved")], **({"notes": said[c["task"]][-5:]} if c["task"] in said else {}), "depth": depth_of(c), "duties": duties(c) + probe_lines(c) + some([f"rule L{i + 1}: {short(l.get('text', ''), 120)}" for i, l in enumerate(records("lesson")) if rule_applies(l, c)]),
                       **({"closes_after": waits_for(c)} if waits_for(c) else {})}
    shown = [{**c, **extra(c)} if isinstance(c, dict) and "status" in c else c for c in shown]   # Created, or the step in work; the depth and its duties
    most = next((n for n in range(1, len(shown)) if len(json.dumps(shown[:n + 1])) > SHOW_MOST), len(shown))   # what a chat can read at one look: the first card always, the others while there is room
    if most < len(shown):
        shown, rest = shown[:most], held_cards(a.role, most)[2]
    out = {"role": a.role, "status": load(status_path) if status_path.exists() else None, "cards_held": shown,
           **({"cards_held_not_shown": rest} if rest else {}),
           "inbox": [{**m, **({"body": short(m["body"], 600)} if len(m.get("body") or "") > 600 else {})} for m in inbox[:5]],   # a message in full: team.py inbox
           **({"inbox_not_shown": f"{len(inbox) - 5} more: team.py inbox {a.role}"} if len(inbox) > 5 else {}),
           "last_events": [{k: short(v, 200) for k, v in e.items()} for e in records("journal") if e["role"] == a.role][-5:],
           "newest_lessons": [{**l, "text": short(l.get("text", ""), 200)} for l in list(records("lesson"))[-5:]],
           "reflections_on_my_tasks": [r for r in records("reflection") if r["task"] in tasks or a.role == HUB and r.get("lesson")][-5:]}
    print(json.dumps(out, indent=2, ensure_ascii=False))
