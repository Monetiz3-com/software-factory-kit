#!/usr/bin/env python3
"""The facts behind the health dashboard, each taken from the records and never guessed: the numbers of the project,
how every agent stands, what is in the way and who must act, and how the tasks hang together. Nothing here writes."""
from datetime import datetime, timedelta, timezone

from team_core import is_verdict, ROOT, TURN_LIMIT, open_by_role, records, replied, over, finished, cancelled
from team_page import parse
from team_settings import setting

IN_WORK = ("In progress", "In review", "Closed")
GROUPS = ["In work", "Ready", "Blocked", "Not started", "Done", "Cancelled"]
HEALTHY = ("ready", "working", "waiting")   # of the seven states of team_agent: the agent needs nothing from the coordinator
SHOWN = 30   # lines of one kind in the list of challenges; the rest are counted


def state_of(card, can_start):
    """One plain word for where a task stands. Every task has exactly one, so the numbers add up to the total."""
    if over(card):
        return card["status"]
    if card.get("blocked", "none") != "none":
        return "Blocked"
    if card["status"] in IN_WORK:
        return {"In progress": "In work", "In review": "In review", "Closed": "Documents open"}[card["status"]]
    return "Ready" if card["task"] in can_start else "Not started"


def group_of(state):
    return "In work" if state in ("In work", "In review", "Documents open") else state


def verdicts_by_task(messages, cards=None):
    """The review verdicts of each task, oldest first: the hand-overs of the task's reviewer with PASS or NOT PASS."""
    found, reviewer = {}, {c["task"]: c.get("reviewer") for c in (records("card") if cards is None else cards)}
    for m in sorted(messages, key=lambda m: (m.get("time", ""), m.get("seq", 0), m["id"])):
        if is_verdict(m, reviewer.get(m["task"])):   # the same rule as the evidence of a move: team_core.is_verdict
            found.setdefault(m["task"], []).append(m)
    return found


def times(messages, events):
    """When each task was first assigned and when it was first Done, from the messages and the journal."""
    started, done = {}, {}
    for m in messages:
        if m["type"] == "assign" and m.get("task", "none") != "none" and m.get("time", "") < started.get(m["task"], "9"):
            started[m["task"]] = m["time"]
    for e in events:
        if e.get("event") != "card" or not e.get("task"):
            continue
        if e.get("status") == "In progress" and e["task"] not in started:
            started[e["task"]] = e["time"]
        if finished(e) and e.get("time", "") < done.get(e["task"], "9"):
            done[e["task"]] = e["time"]
    return started, done


def numbers(cards, state, messages, events, verdicts):
    """Every number of the tiles. A value that the records do not hold is None, which the page shows as not recorded."""
    count = {}
    for word in state.values():
        count[word] = count.get(word, 0) + 1
    done_ids = {c["task"] for c in cards if finished(c)}
    from team_life import cut
    gone = cut(cards)   # the owner took them out of the scope
    wanted = [r["id"] for r in records("requirement") if r["id"] not in gone]
    covered = {r for c in cards if finished(c) for r in c.get("requirements", [])}
    judged = [v for v in verdicts.values() if v]
    rounds = [verdicts[t] for t in done_ids if verdicts.get(t)]
    started, done_at = times(messages, events)
    spans = sorted((parse(done_at[t]) - parse(started[t])).total_seconds() for t in done_ids
                   if t in done_at and t in started and parse(done_at[t]) and parse(started[t]))
    week = datetime.now(timezone.utc) - timedelta(days=7)
    flat = [v["result"] for per in verdicts.values() for v in per]
    from team_speed import speed_numbers
    return {**speed_numbers(cards, messages), "total": sum(not cancelled(c) for c in cards), "cancelled": sum(cancelled(c) for c in cards), "count": count, "done": len(done_ids),
            "requirements": len(set(wanted)), "covered": len(set(wanted) & covered),
            "pass": flat.count("PASS"), "not_pass": flat.count("NOT PASS"),
            "judged": len(judged), "first_pass": sum(v[0]["result"] == "PASS" for v in judged),
            "rounds": round(sum(len(v) for v in rounds) / len(rounds), 1) if rounds else None,
            "median_seconds": spans[len(spans) // 2] if len(spans) >= 3 else None, "timed": len(spans),
            "done_week": sum(1 for t in done_ids if t in done_at and parse(done_at[t]) and parse(done_at[t]) >= week)
            if any(t in done_at for t in done_ids) or not done_ids else None}


def agent_health(agents, cards, messages, cfg):
    """One line of facts for every role of the team, with its state. The state is asked from team_agent; nothing is worked out here."""
    from team_roles import models, same_model
    from team_agent import agent_state, seen_now
    opened, seen, facts = open_by_role(messages), models(), seen_now(cards, messages, agents)
    known = {s["role"]: s for s in agents}
    out, verdicts, builder = [], verdicts_by_task(messages, cards), {c["task"]: c.get("builder") for c in cards}
    for role in sorted(set(known) | set(cfg.get("roles") or {})):
        s = known.get(role, {})
        state, why = agent_state(role, facts)
        unread = opened.get(role, [])
        want = (cfg.get("roles") or {}).get(role, {}).get("model", "")
        have = seen.get(role) or s.get("model") or ""
        judged = [v for t, v in verdicts.items() if builder.get(t) == role]   # the tasks this role built that have a verdict
        out.append({"role": role, "health": state.capitalize(), "state": state, "why": why, "task": s.get("task", "none"), "step": s.get("step", "none"),
                    "doing": s.get("doing", ""), "next": s.get("next", ""), "blocked": s.get("blocked", "none"), "updated": s.get("updated", ""),
                    "turns": s.get("turns_on_step"), "repeats": s.get("repeats"), "unread": len(unread),
                    "oldest_unread": min((m["time"] for m in unread), default=""), "waits": str(s.get("needs_coordinator", "no")).lower().startswith("yes"),
                    "written": sum(m["from"] == role for m in messages), "verdicts": sum(m["from"] == role for v in verdicts.values() for m in v),
                    "first_pass": sum(v[0]["result"] == "PASS" for v in judged), "judged": len(judged), "model": have, "expected": want, "model_differs": bool(have and want and not same_model(want, have))})
    return out


def challenges(summary, cards, agents, messages, verdicts, circle):
    """Everything in the way, as lines: kind, task, from, to, what, what is needed and from whom, since when, and
    whether the line comes from an agent's own status line (such a line never counts as a change of the project)."""
    from team_agent import FAIL_LIMIT, REPEAT_LIMIT, repeated_failures
    from team_papers import docs_missing
    by_id, out = {c["task"]: c for c in cards}, []
    add = lambda kind, task, what, need, since="", sender="", to="", moving=False: out.append(
        {"kind": kind, "task": task, "from": sender, "to": to, "what": what, "need": need, "since": since, "moving": moving})
    done = replied(messages)
    for m in messages:
        if m.get("needs_reply") and m["id"] not in done and not (m["task"] in by_id and over(by_id[m["task"]]) and m["time"] <= by_id[m["task"]]["updated"]):
            add(m["type"].capitalize() + " without a reply", m.get("task", "none"), m.get("subject", ""),
                f"A reply from {m['to']}" + (f". Needed: {m['need']}" if m.get("need") else ""), m.get("time", ""), m["from"], m["to"])
    open_ = lambda task: task in by_id and by_id[task]["status"] != "Closed" and not over(by_id[task])
    again = set(repeated_failures(messages, cards))
    for task, seen in sorted(verdicts.items()):
        fails = [v for v in seen if v["result"] == "NOT PASS"]
        if open_(task) and len(fails) >= FAIL_LIMIT:
            add("Failed review more than once", task, f"{len(fails)} review rounds did not pass ({len(seen)} rounds in all)",
                "The coordinator changes the approach and records the decision" if task in again else
                f"After {setting('rethink_after')} verdicts NOT PASS its builder writes the design anew, with the one cause, and another role reads it" if (by_id[task].get("rules") or 0) >= 4 else
                "A changed approach is recorded. The builder finishes it and the reviewer verifies again", fails[-1].get("time", ""))
        if open_(task) and seen[-1]["result"] == "NOT PASS":
            n, card = seen[-1].get("defects"), by_id[task]
            add("Review not passed", task, f"The latest verdict is not pass, with {n if n else 'a number of defects that is not recorded'}"
                + (" defects" if n else ""), f"{card.get('builder') or 'The builder'} fixes the defects, then "
                f"{card.get('reviewer') or 'the reviewer'} verifies again", seen[-1].get("time", ""))
    for c in cards:
        if not over(c) and c.get("blocked", "none") != "none":
            add("Task blocked", c["task"], f"Blocked by: {c['blocked']}", "The coordinator clears it, or asks the owner when only the owner can",
                c.get("updated", ""))
    for s in agents:
        if s.get("blocked", "none") != "none":
            add("Agent blocked", s.get("task", "none"), f"{s['role']} is blocked: {s['blocked']}", "The coordinator clears it and tells the agent",
                s.get("updated", ""), moving=True)
        if s.get("turns_on_step", 0) > TURN_LIMIT or s.get("repeats", 0) >= REPEAT_LIMIT - 1:
            add("Possibly stuck", s.get("task", "none"), f"{s['role']} has spent {s.get('turns_on_step', 0)} turns on one step"
                + (f" and recorded the same status {s['repeats'] + 1} times in a row" if s.get("repeats", 0) >= REPEAT_LIMIT - 1 else ""),
                "The coordinator looks at the task and changes the approach or gives it to another agent", s.get("updated", ""), moving=True)
    for task in summary.get("over_turn_budget", []):
        add("Over the turn budget", task, f"The task has used more turns than its budget of {by_id.get(task, {}).get('budget_turns', '?')}",
            "The coordinator decides: a larger budget, a smaller task or another approach")
    if summary.get("builder_free_while_task_ready"):
        ready, free = summary.get("ready_not_assigned", []), summary.get("free_builders", [])
        add("Ready while a builder is free", "none", f"{len(ready)} tasks are ready and {', '.join(free)} {'is' if len(free) == 1 else 'are'} free",
            "The coordinator assigns a ready task to a free builder")
    for task in summary.get("closed_without_document_records", []):
        add("Finished without documents", task, "No record yet for: " + ", ".join(docs_missing(task)),
            "The owner of each document records it as updated or as needing no change")
    for req in summary.get("requirements_without_task", []):
        add("Requirement without a task", "none", f"Requirement {req} is covered by no task", "The product manager asks the coordinator for a task that covers it")
    for line in summary.get("wrong_model", []):
        add("Agent on another model", "none", line, "The owner restarts that chat on the model that is set, or the coordinator changes the setting")
    if circle:
        add("Tasks need each other in a circle", "none", "Tasks " + ", ".join(circle[:20]) + (f" and {len(circle) - 20} more" if len(circle) > 20 else ""),
            "The product manager takes one need out of the circle")
    from team_proof import audit
    broken, _, said = audit(cards)
    for line in broken[:SHOWN]:
        add("Lifecycle broken", line.split()[1], line, "The coordinator puts the card back one step at a time (team.py moves), or records the owner's word for the move")
    for m in said[-SHOWN:]:
        add("Move made on the owner's word", m["task"], f"from {m['from']} to {m['to']}: \"{m['words']}\"", f"Nothing; recorded by {m['by']}", m.get("time", ""))
    kept, seen_kinds = [], {}
    for line in out:
        seen_kinds[line["kind"]] = seen_kinds.get(line["kind"], 0) + 1
        if seen_kinds[line["kind"]] <= SHOWN:
            kept.append(line)
    kept += [{"kind": kind, "task": "none", "from": "", "to": "", "what": f"{n - SHOWN} more of this kind are not listed", "need": "", "since": "",
              "moving": kind in ("Agent blocked", "Possibly stuck")} for kind, n in seen_kinds.items() if n > SHOWN]
    return kept


def links(cards, state):
    """How the tasks hang together: what each task unblocks, the longest chain of tasks not Done, the tasks that
    become ready when the tasks now in work are Done, and the tasks left in a circle of needs."""
    from team_check import order
    by_id = {c["task"]: c for c in cards}
    _, circle, after, _ = order(cards)
    todo = [c for c in cards if not over(c)]
    seq, _, _, waits = order(todo)
    depth, before = {}, {}
    for t in seq:
        best = max(waits[t], key=lambda n: depth[n], default=None)
        depth[t], before[t] = 1 + (depth[best] if best else 0), best
    chain, at = [], max(depth, key=lambda t: depth[t], default=None)
    while at:
        chain.insert(0, at)
        at = before[at]
    moving = {t for t, word in state.items() if group_of(word) == "In work"}
    next_up = []
    for c in todo:
        unmet = [n for n in c.get("needs", []) if n not in by_id or not finished(by_id[n])]
        if c["status"] == "Specified" and c.get("blocked", "none") == "none" and unmet and all(n in moving for n in unmet):
            next_up.append(c["task"])
    return {"after": after, "chain": chain, "next_up": next_up, "circle": circle}


def gather(summary, cards, agents, messages=None):
    """All the facts of the page in one read of the records."""
    from team_settings import config
    messages = list(records("message")) if messages is None else messages
    events, cfg = list(records("journal")), config()
    can_start = set(summary.get("ready_not_assigned", []))
    state = {c["task"]: state_of(c, can_start) for c in cards}
    verdicts = verdicts_by_task(messages, cards)
    web = links(cards, state)
    landed = delivered(cfg)[1]
    from team_gate import not_known
    from team_main import delivery_line
    from team_speed import speed_challenges
    from team_queue import depth_line, held_back, rows
    held = held_back(cards)
    holds = [{"kind": "Holds back other tasks", "task": t, "from": "", "to": "", "what": f"{n} task{'' if n == 1 else 's'} stand{'s' if n == 1 else ''} behind it. It waits for {what}",
              "need": NEEDED[kind], "since": since, "moving": False} for n, t, kind, what, since in held[:SHOWN]]
    figures = numbers(cards, state, messages, events, verdicts)
    extra = [{"kind": k, "task": t, "from": "", "to": "", "what": what, "need": need, "since": "", "moving": k == "Waits for the coordinator"}
             for k, t, what, need in speed_challenges(cards, messages, figures)]
    from team_core import load
    from team_joined import now_missing
    from team_joined import branch_names
    from team_joined import UNSURE, said_of
    extra += [{"kind": "Joined, and changed by hand" if state == UNSURE else "Accepted, not joined", "task": c["task"], "from": "", "to": "", "what": said_of(c, commit, state, why, branch_names()[0]),
               "need": "somebody looks, and the coordinator records what is seen" if state == UNSURE else "the coordinator decides or it is put there again" if do else "the next candidate", "since": "", "moving": not do}
              for c, commit, state, why, do in now_missing()[:SHOWN]]
    extra += [{"kind": "Proofs not repeated", "task": r["task"], "from": "", "to": "", "what": f"it was joined at {r['commit'][:12]} without planting the faults of the deep tasks again: {r['proofs_left_out']}",
               "need": "nothing, or a new proof on the branch as it is now", "since": "", "moving": True} for r in map(load, sorted((ROOT / "landed").glob("*.json"))) if r.get("proofs_left_out")][-SHOWN:]
    return {"cfg": cfg, "state": state, "numbers": figures, "links": web, "on_main": landed, "not_known": not_known(main_branch(cfg)), "merged_dev": delivered(cfg)[0], "delivery": delivery_line(cards, page=True), "depth": depth_line(cards), "chain": longest_chain(cards), "events": events,
            "agents": agent_health(agents, cards, messages, cfg), "verdicts": verdicts,
            "rows": rows(cards), "challenges": holds + challenges(summary, cards, agents, messages, verdicts, web["circle"]) + extra}


NEEDED = {"list": "The product manager writes the list first and has it checked and read", "owner": "The owner's answer", "person": "The person does the step", "files": "The card in work ends first, or the shared file is split",
          "blocked": "The coordinator clears it, or asks the owner when only the owner can"}   # what a card that holds others back waits for


def main_branch(cfg):
    return cfg.get("merge", {}).get("main", "main")


def longest_chain(cards):
    """The longest chain of needs among the open tasks, counted in tasks."""
    from team_queue import chain_behind
    return max(chain_behind(cards)[1].values(), default=0)


def dev_branch(cfg):
    return cfg.get("merge", {}).get("dev") or "dev"


def delivered(cfg):
    """(tasks merged into the development branch, tasks on the main branch), by the merge records of the code."""
    from team_core import load
    from team_joined import gone
    main, dev, on = main_branch(cfg), dev_branch(cfg), {"dev": set(), "main": set()}
    for path in sorted((ROOT / "landed").glob("*.json")) if (ROOT / "landed").is_dir() else []:
        r = load(path)
        if r.get("for", "code") == "code" and r.get("branch") in (main, dev) and not r.get("gone"):
            on["main" if r["branch"] == main else "dev"].add(r["task"])
    return on["dev"] - gone(), on["main"]


PART = {"2": "build", "3": "build", "4": "build", "5": "review", "6": "accept", "7": "docs"}   # the group of a task in work, by the number of its step
OWN = ("status", "ack", "reflection", "note", "model", "read")   # an agent's own lines: they change no task, and the page is not built again at once for them


def upper(f, cards, waits, sentence, said):
    """The facts of the upper part of the page, as team_top.top reads them. Done, in work and not started add up to the plan; what was cancelled is not in it.
    `waits`: what waits for the owner, in sentences (team_owner.owner_texts); `said`: an event of the journal in words."""
    from team_life import in_work, stage_of
    from team_queue import persons_text
    from team_rest import pauses, resting
    from team_agent import OWN as OWN_JOB
    n, by, rest = f["numbers"], {c["task"]: c for c in cards}, resting()
    whole = (pauses().get("") or {}).get("until", "")
    utc = lambda text: text if not text or str(text).endswith("UTC") else f"{text} UTC"
    done = [t for t in f["state"] if finished(by[t])]
    doing = [by[t] for t, word in f["state"].items() if group_of(word) == "In work" or word == "Blocked" and in_work(by[t])]
    ended = times([], f["events"])[1]
    news = sorted((e for e in f["events"] if e.get("event") not in OWN), key=lambda e: (e.get("at") or e.get("time", ""), e.get("time", "")))[-12:][::-1]
    own = lambda a: a["why"].startswith(f"for {OWN_JOB}")   # a job that runs is work
    team = [{"role": a["role"], "updated": utc(a["updated"]), "until": utc((rest.get(a["role"]) or {}).get("until") or whole), "state": "blocked" if a["blocked"] != "none" else "working" if own(a) else {"paused": "resting", "waiting": "blocked"}.get(a["state"], a["state"]),
             "doing": a["blocked"] if a["blocked"] != "none" else f"waiting {a['why']}" if own(a) else a["why"] if a["state"] in ("paused", "waiting", "stalled", "replaced", "not started") else a["doing"]} for a in f["agents"]]
    return {"done": len(done), "total": n["total"], "percent": round(100 * len(done) / n["total"]) if n["total"] else 0, "in_work": len(doing), "not_started": n["total"] - len(done) - len(doing),
            "on_main": None if f["not_known"] else len(f["on_main"] & set(f["state"])), "records_time": utc(max((e.get("time", "") for e in f["events"]), default="")), "sentence": " ".join(x for x in (sentence, persons_text(cards)) if x),
            "done_dates": [utc(ended.get(t, "")) for t in done], "team": team,
            "questions": waits,
            "tasks": [{"id": c["task"], "title": c.get("title") or c.get("goal", ""), "step": "Blocked: " + c["blocked"] if c.get("blocked", "none") != "none" else stage_of(c), "group": PART.get(stage_of(c)[:1], ""),
                       "role": c["held_by"], "updated": utc(c.get("updated", ""))} for c in doing],
            "latest": [{"role": e.get("role", ""), "text": (f"Task {e['task']}: " if e.get("task") not in (None, "none", "") else "") + said(e), "updated": utc(e.get("time", ""))} for e in news]}
