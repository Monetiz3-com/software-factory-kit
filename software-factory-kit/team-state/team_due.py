"""The one answer to "does this role owe a step now?" (team.py due), which the stop hook and the runner ask. It keeps one promise, in
standing(): while a task is left, somebody owes something, a person is asked, or the coordinator owes the line that names what stands still."""
import sys
from types import SimpleNamespace

import re

from team_agent import agent_state, job_text, own_job, seen_now
from team_core import cancelled, emit, HUB, ROOT, load, on, open_by_role, over, records
from team_depth import depth_of
from team_design import design_step
from team_docs import based_on, batches
from team_papers import docs_checked, docs_merge_lack, docs_missing, old_drafts
from team_life import CREATED, REFRESH, REPORT, SETTLE, at, in_work
from team_loop import limit_note, owed
from team_owner import person_lines, person_list, hold, waiting
from team_owed import owed_lines
from team_place import place_due
from team_plan import summary
from team_roles import merge_role
from team_rest import paused, resting, rests
from team_short import shorten
from team_settings import config

NO_WORK = ("read the project goal", "copies ")   # nobody is woken for these alone: the first is read with the first task, the other is tidied in a turn


def work_in(lines, messages):
    """Of what a role owes, that which calls for a turn of it. An info that answers an info is read with the next turn and starts none."""
    quiet = {m["id"] for m in messages if m.get("answers_info")}
    return [x for x in lines if not x.startswith(NO_WORK) and not quiet & set(x.split(" ", 3))]


def job_waits(roles):
    """[(role, its job)] of the roles that wait for a job of their own which is not over: nobody else is asked meanwhile."""
    return [(r, job) for r, (job, over_) in ((r, own_job(r)) for r in sorted(roles)) if job and not over_]


def standing(cards, agents, messages, lists=None):
    """NOTHING STANDS STILL SILENTLY. Asked when the coordinator owes nothing: when a task is left, no other role owes work and no person
    is asked, then the coordinator owes this one line: the task, the reason, and the command that sets it going."""
    from team_queue import by_chain, lists_owed
    left = [] if paused() else [c for c in cards if not over(c)]
    if not left:
        return []
    waits, lists = waiting(cards, messages, agents), lists_owed(cards) if lists is None else lists
    asked, roles = person_list(cards, messages, agents), set(config().get("roles") or {}) | set(open_by_role(messages)) | {c["held_by"] for c in left} | set(lists)
    if any(work_in(due_lines(SimpleNamespace(role=r), cards, agents, messages, waits, lists, awake=True), messages) for r in sorted(roles - {HUB})):
        return []   # somebody works, or will when its rest is over: the brief and the cycle name who rests
    if job_waits(roles):
        return []   # and so does a role whose own job runs: it goes on when that ends
    found = [(c, why_still(c, cards, messages, agents)) for c in by_chain(cards, left)]
    card, why = next((f for f in found if f[1]), (None, ""))
    if not card and (resting() or any(e["kind"] != "start" and e.get("holds") != "none" for e in asked) or needed_chats(cards, asked)):
        return []   # what is left waits for a person, who is asked, for a role the owner put to rest, or for a chat a person starts
    if not card:
        card, why = left[0], (f"no rule of the tool says why. Say what holds it, and a person is asked: "
                              f"team.py card {HUB} {left[0]['task']} --blocked \"<what holds it>\" (its records: team.py history {left[0]['task']})")
    return [("standing", f"task {card['task']} stands still, and no role owes anything: {why}")]


def needed_chats(cards, asked):
    """The chats not started yet that a ready card or a card in work waits for."""
    from team_queue import next_up
    from team_roles import builders
    fresh = {r for e in asked if e["kind"] == "start" for r in e["roles"]}
    wanted = {c["held_by"] for c in cards if in_work(c)} | {b for lane, who, _, waits in next_up(cards) if waits and not who for b in builders(lane)}
    return fresh & wanted


def why_still(card, cards, messages, agents):
    """Why this task stands still by itself, with the command that sets it going; "" when it waits for another task or a person who is asked."""
    from team_start import reasons
    task, by = card["task"], {c["task"]: c for c in cards}
    held = next(hold(card), None)
    if held:
        kind, why, do = held
        return f"{why}. {do}" if kind == "off" or kind == "blocked" and card["held_by"] != HUB else ""
    if card["held_by"] in resting():
        return ""   # it goes on when that role does
    if not at(card, CREATED):
        from team_route import next_hop
        hop = next_hop(card)
        return f"it is at '{card['step']}' with {card['held_by']}, which owes nothing for it: {getattr(hop, 'why', '') or 'its next move is not made'}. " + (
            getattr(hop, "command", "") or f"Say who goes on: team.py card {HUB} {task} --held-by <role> --next \"<what it does>\"")
    kind, why = next(iter(reasons(card, cards)), ("ready", "it is ready and no builder has it"))
    if kind == "need" and not any(t in by and not over(by[t]) for t in card.get("needs", [])):
        lost = next(t for t in card["needs"] if t not in by or cancelled(by[t]))
        return f"{why}. When it can go on without that: team.py card {HUB} {task} --need-drop {lost} --reason \"<why it is no need>\""
    if kind in ("need", "interface", "files", "open", "pile", "project", "question", "list", "usage"):
        return ""   # another task that is looked at by itself, or a person who is asked
    if kind in ("hand", "ready"):
        from team_queue import giving
        return next((f"{why}: {do}" for _, do in giving(card, cards, seen_now(cards, messages, agents))), "")   # else its builder has other cards, which are looked at by themselves, rests, or is a chat that a person is asked to start
    return f"{why}. Its records: team.py history {task}"


on("standing", standing)


BEFORE = ("exam: ", "expect: ")
GOES_ON = re.compile(r"(?i)(next: *)?(go(es)? on|going on|continue|carry on|(the )?next part|part \w+\b|then (I |the )?(do|write|build|part))\b")


def due_lines(a, cards, agents, messages, waits=None, lists=None, awake=False, inbox=None, seen=None):
    """What this role owes now, one line each. `waits` and `lists`: waiting() and lists_owed(), for a caller that asks for many roles. An agent that is blocked, or that waits for an answer, owes nothing but the reading of its messages."""
    from team_queue import lists_owed
    if a.role in resting() and not awake:   # `awake`: what it would owe if it did not rest
        return []
    if inbox is None:
        inbox = open_by_role(messages)
    if a.role == HUB:   # owed, and able to do it now: what waits for a person is shown and holds no turn
        lines = [f"{kind}: {text}" for kind, text in owed(cards, agents, messages, summary(cards, agents), inbox, lists)]
    else:
        path = ROOT / f"status/{a.role}.json"
        status = load(path) if path.exists() else {}
        held_tasks, held_roles, _ = waits or waiting()
        if agent_state(a.role, seen or seen_now(cards, messages, agents))[0] == "waiting" or a.role in held_roles and not awake:   # nothing is due from a role that waits
            lines = [f"message {m['id']} {m['type']} from {m['from']}: {m['subject']}" for m in inbox.get(a.role, [])]
        else:
            from team_project import has_read
            from team_queue import by_chain, chain_behind
            behind = chain_behind(cards)[0]   # the duties of a role in the order of work: the task with the longest chain of open tasks behind it first
            memo = {}
            active = [c for c in cards if (in_work(c) and c["held_by"] == a.role) or at(c, REPORT) or at(c, REFRESH)]
            ordered = by_chain(cards, [c for c in active if not any(hold(c, memo))], behind)   # what the gate holds, nobody owes
            ordered.sort(key=lambda c: not (at(c, SETTLE) and c["held_by"] == a.role))   # a settle keeps another role waiting: it comes before every other task
            lines = [] if has_read(a.role) else [f"read the project goal and details: team.py read {a.role}"]
            lines += [f"message {m['id']} {m['type']} from {m['from']}: {m['subject']}" for m in inbox.get(a.role, [])]
            fields = next((x for x in emit("settle-form") if x), "")   # what this hand-over says of itself, where the project asks for it
            lines += [f"task {c['task']} at step {c['step']}: {c['next']}" + fields * (at(c, SETTLE) and "team.py finish" in c["next"]) + (f" [urgent: {c['urgent']['why']}]" if c.get("urgent") else "") + (f" [chain {behind[c['task']]} behind]" if behind.get(c["task"]) else "") for c in ordered
                      if c["held_by"] == a.role and in_work(c) and c["task"] not in held_tasks and not (at(c, REPORT) and design_step(c))]
            lines += [f"design: {step[1]}" for c in ordered if at(c, REPORT) for step in [design_step(c)] if step and step[0] == a.role]
            lines += (lists_owed(cards) if lists is None else lists).get(a.role, []) + [x for found in emit("duties", a.role) for x in found]
            go = status.get("next", "").strip()   # a role that ended its turn in the middle of its own work: nobody else knows of the next part
            lines += [f"you said that you go on with your own work ({shorten(go, 160)}): do it now, or say what you wait for (team.py status {a.role} --doing waiting --blocked \"<what>\" --next \"<what you do then>\")"] * bool(GOES_ON.match(go) and not lines)
            mine = {name for name, owner in config()["required_docs"].items() if owner == a.role}
            owed_docs = [(c["task"], mine & set(docs_missing(c["task"]))) for c in ordered if at(c, REFRESH)] if mine else []
            lines += [f"documents of task {t}: {text}. Read it against the new work, then: team.py doc {a.role} {t} --file {text.split(': ')[0]} --state updated --commit <sha> (or no-change with --reason \"<why>\")" for t, names in owed_docs for text in old_drafts(t) if text.split(": ")[0] in names]
            bases = batches() if any(names for _, names in owed_docs) else {}
            lines += [f"documents of task {task}: record {sorted(names)} with team.py doc; {based_on(bases, names, task)}" for task, names in owed_docs if names]
            merges = a.role == merge_role()
            lines += place_due(a.role) + owed_lines(a.role) if merges else []
            lines += [docs_merge_lack(c["task"]) for c in ordered if merges and at(c, REFRESH) and not docs_missing(c["task"]) and docs_merge_lack(c["task"]) and not docs_checked(c, None, messages)]
            lines += [f"documents of task {c['task']}: every one is recorded. Check them against the verdict, then: team.py docs-check {a.role} {c['task']} --evidence \"...\""
                      for c in ordered if at(c, REFRESH) and not docs_missing(c["task"]) and docs_checked(c, None, messages)
                      and (c.get("reviewer") == a.role or a.role == "product-manager" and depth_of(c) == "light") and f"team.py docs-check {a.role} " in docs_checked(c, None, messages) + f" team.py docs-check {a.role} "]
    lines.sort(key=lambda x: next((n for n, first in enumerate(BEFORE) if x.startswith((first, "ready: " + first))), len(BEFORE)))   # without these two the rest of the list is refused
    from team_copies import copies_due
    job, over_ = own_job(a.role)
    log = f" Its log is ../state/.programs/{job['word']}.log." if job and job.get("word") else ""
    more = "" if over_ == "it ended" else f" Go on without it, stop it (team.py programs {a.role} --stop-mine) or give it more time (team.py programs {a.role} --minutes <N>)."
    return ([f"job: {job_text(job)}: {over_}.{log}{more} Then save"] if over_ else []) + lines + copies_due(a.role)


def cmd_due(a):
    """The one answer to "does this role owe a step now?". Prints what is owed; exit 3 when something is. While the owner's
    pause stands, or the usage limit is almost reached, a role that rests owes nothing."""
    if rests(a.role):
        return print(rests(a.role))
    cards, agents, messages = list(records("card")), list(records("status")), list(records("message"))
    lines = due_lines(a, cards, agents, messages)
    for line in lines:
        print("DUE " + line)
    for line in person_lines(person_list(cards, messages, agents)) if a.role == HUB else []:
        print(line)
    for line in limit_note(cards) if a.role == HUB else []:
        print(line)
    if lines:
        sys.exit(3)
