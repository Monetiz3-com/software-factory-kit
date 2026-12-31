#!/usr/bin/env python3
"""The coordinator's loop: how far the goal is, how every agent stands, and every action that is owed now.
The coordinator runs `team.py cycle` at the start and the end of each turn. It is not finished while an action is owed."""
import hashlib
import sys
from datetime import datetime, timedelta, timezone

from team_life import SELECT, at, in_work, stage_of
from team_core import HUB, ROOT, STALE_AFTER, TURN_LIMIT, ago, emit, on, open_by_role, read_time, records, finished, cancelled, is_copy, quoted
from team_owner import hold, owner_questions, person_lines, person_list, person_waits, waiting
from team_rest import ended_lines, paused, rest_lines, rests, usage_stop
from team_main import acts as main_acts, goal_lacks, person_calls
from team_settings import auto, config, limit_split, limit_tasks, setting, wake_lack, wakes_chats
from team_short import shorten
from team_plan import clip, summary
from team_check import BIG_PLAN
from team_papers import docs_missing
from team_gap import agreement_lacks, plan_problems
from team_local import cycle_marks, save_cycle_marks, save_still, still_named
from team_agent import FAIL_LIMIT, REPEAT_LIMIT, age, agent_state, repeated_failures, seen_now, silent, unanswered
from team_reach import reach_lines

ORDER = ["escalation", "blocker", "question", "handover", "answer", "decision", "info", "assign"]
UNREAD_AFTER = timedelta(hours=1)   # a message from the coordinator not acknowledged for this long is followed up
STALL_GAP = timedelta(minutes=10)   # cycles within one turn count as one unless this long lies between them
TOLD_FOR = timedelta(hours=2)       # an assign for one owed matter of one task keeps that matter quiet for this long


def theirs(problem):
    """True when only the product manager can fix this plan problem: an acceptance list, or a requirement's text."""
    return "acceptance list" in problem or "which is not recorded" in problem


def owed(cards, agents, messages, plan, opened, lists=None):
    """Every action the coordinator owes now, most urgent first. Each is (kind, text)."""
    acts, big, only = [], len(cards) > BIG_PLAN, limit_tasks()
    inside = lambda task: not only or task in only or task in (None, "none")   # the owner's limit: nothing is owed for another task
    cards_all, cards = cards, [c for c in cards if inside(c["task"])]
    for m in sorted(opened.get(HUB, []), key=lambda m: ORDER.index(m["type"])):
        if m["type"] == "handover" and auto():   # the tool made the standard move, or the card is owed below as "route" with the reason: a copy to read in the history
            continue
        if is_copy(m):   # a verdict or a fix the tool routed: the coordinator's copy
            acts.append(("info", f"{m['id']} from {m['from']}, task {m['task']}: {m['subject']}. The tool gave the card to {m['routed_to']} "
                         f"with its assign. Acknowledge; to override, give the card to another role"))
        else:
            acts.append((m["type"], f"{m['id']} from {m['from']}, task {m['task']}: {m['subject']}. Read it, act, acknowledge"))
    from team_project import project_problems
    if project_problems() and not any(q["task"] == "none" for q in owner_questions()):   # a recorded question waits for the owner
        acts.append(("project", "; ".join(project_problems()) + ". Ask the owner once, then record it with team.py project. "
                     f"While you wait for the answer, record the question (team.py owner {HUB} --ask ... --recommend ... --default \"work waits\"): it is then shown, not owed"))
    held_tasks, held_roles, held_ids = waiting()   # what waits for a person is on one list and is not owed
    acts = [x for x in acts if not any(i in x[1] for i in held_ids)]
    old = old_ids(messages)
    for m in unanswered(messages):
        if m["id"] not in old and m["id"] not in held_ids and m["task"] not in held_tasks and m["from"] not in held_roles:   # a question put to the owner waits for the owner
            acts.append(("reply", f"{m['type']} {m['id']} from {m['from']} has no reply. Answer with --reply-to {m['id']}"))
    for card in [c for found in emit("late", cards) for c in found]:
        acts.insert(0, ("urgent", f"task {card['task']} is urgent ({card['urgent']['why']}), and {card['held_by']} did not begin it for {setting('urgent_minutes')} minutes; no other role of its kind is free. "
                     f"Wake that chat, or give it to another role: team.py card {HUB} {card['task']} --held-by <role> --reason \"it is urgent\""))
    acts += [x for found in emit("limit", cards_all) for x in found]
    acts += [("upgrade", x) for found in emit("earlier", cards_all, messages) for x in found]
    from team_local import publish_owed
    acts += [("publish", publish_owed())] if publish_owed() else []
    from team_inbox import missed
    for number, tasks in missed()[:5]:
        acts.append(("upgrade", f"rule L{number} was missed {len(tasks)} time{'s' if len(tasks) > 1 else ''} since it is written (task {', '.join(tasks[:8])}): a sentence does not hold here. Make it a probe, a gate, a setting or a test: "
                     f"team.py lesson {HUB} --as probe --trait <trait> --text \"<the question>\" --instead-of L{number} (or --as gate|setting|test), or retire it: team.py lesson {HUB} --retire L{number} --reason \"<why>\""))
    for task in repeated_failures(messages, cards):   # cards: those inside the owner's limit
        acts.append(("approach", f"task {task} failed verification {FAIL_LIMIT} times or more. Change the approach and record it with team.py decide. "
                     "If its code reads a language or a format, ask first: is there a reference, is the list of exceptions closed, is the comparison exact?"))
    from team_joined import acts as join_acts
    acts += join_acts()
    asking = {m["from"] for m in unanswered(messages)}
    for s in agents:
        answered = any(m["from"] == HUB and m["time"] >= s["updated"] for m in opened.get(s["role"], []))   # the agent has the answer and must act
        if s["role"] != HUB and s.get("blocked", "none") != "none" and s["role"] not in asking | held_roles \
                and s.get("task") not in held_tasks and not answered and inside(s.get("task")):
            acts.append(("unblock", f"{s['role']} is blocked on task {s['task']}: {s['blocked']}. Clear it and tell the agent: team.py send {HUB} --to {s['role']} --type info --task {s['task']} --subject \"...\". "
                         f"If only the owner can clear it, record the question and ask it in this chat: team.py owner {HUB} --task {s['task']} --ask \"...\" --recommend \"...\" --default \"...\""))
    from team_route import Hop, next_hop, no_reviewer, with_hub
    moves, memo = [], {}   # what the coordinator holds: the standard move of all of them is one command, and what needs a decision is owed by name
    for card in with_hub(cards) + [c for c in cards if c["held_by"] != HUB and in_work(c) and no_reviewer(c)]:   # and a card that no record can move on, whoever holds it
        if card["task"] not in held_tasks and not any(hold(card, memo)):   # what the gate holds waits for a person, who is asked
            hop = next_hop(card)
            if isinstance(hop, Hop):
                moves.append(card["task"])
            elif hop.command:
                acts.append(("route", f"task {card['task']} is with you at '{stage_of(card)}': {hop.why}. {hop.command}"))
    if moves:
        acts.append(("route", f"{len(moves)} card{'s take' if len(moves) != 1 else ' takes'} the standard move: team.py route {HUB} --all"))
    acts += [(kind, do) for kind, _, do, *_ in silent_chats(cards, messages, agents, (held_tasks, held_roles))] if wakes_chats() else []   # with a way to wake a chat, waking it is the coordinator's own action
    for card, since in [one for found in emit("idle", cards, seen_now(cards_all, messages, agents)) for one in found]:
        role = card["held_by"]
        if card["task"] not in held_tasks and role not in held_roles and not any(m["from"] == HUB and m["to"] == role and m["task"] == card["task"] and read_time(m["time"]) >= read_time(since) for m in messages):
            acts.append(("idle", f"{role} holds task {card['task']} and is in no turn, and wrote nothing for {ago(since)}. Wake it: team.py send {HUB} --to {role} --type info --task {card['task']} "
                         f"--subject \"Go on with task {card['task']}, or say what blocks it\", then save: the save prints WAKE {role}"))
    from team_queue import lists_owed
    acts += [("list", text) for text in (lists_owed(cards_all) if lists is None else lists).get(HUB, [])]
    person = {c["task"] for c in person_waits(cards)}
    startable = [t for t in plan["ready_not_assigned"] if t not in person and t not in held_tasks]
    from team_project import start_stops
    from team_load import is_small, open_lack
    stops, full = start_stops(), startable and open_lack(cards_all)
    startable = [t for t in startable if not usage_stop() and (not full or is_small(next(c for c in cards_all if c["task"] == t)))]   # over the limit of started tasks nothing is owed for a new one
    if startable and not stops and auto():
        from team_queue import next_up   # the scheduler starts what can start; owed is only what it cannot start
        up = next_up(cards_all)
        if plan["free_builders"] and any(first for _, _, first, _ in up):
            acts.append(("schedule", "ready cards wait for a run of the scheduler: team.py schedule coordinator"))
        for waits in [[w for w in waits if w[1] == "lane"] for *_, waits in up]:
            if waits:
                acts.append(("lane", f"task {', '.join(c['task'] for c, *_ in waits[:8])}{' ...' if len(waits) > 8 else ''}: {waits[0][2]}"))
    elif startable and plan["free_builders"] and not stops:
        from team_project import has_read
        from team_queue import giving
        by, seen, given = {c["task"]: c for c in cards_all}, seen_now(cards_all, messages, agents), set(held_roles)   # a builder the owner is asked about gets no task until the answer
        for task in startable:
            for builder, do in giving(by[task], cards_all, seen, given):
                given.add(builder)
                if has_read(builder) or not opened.get(builder):   # told already to read the project: the follow-up covers it
                    acts.append(("assign", f"task {task} is ready for {builder}: {do}"))
    def told(roles, kind, task="none"):
        """True when the coordinator sent this very matter (the same task, marked --ref for=<kind>) to its owner a short
        time ago. Nothing else keeps an owed action quiet, and a merge into the main branch is never kept quiet."""
        return any(m["from"] == HUB and m["to"] in roles and m["type"] == "assign" and m.get("task", "none") in (task, "none")   # for this task, or for the matter as a whole
                   and m.get("refs", {}).get("for") == kind and age(m["time"]) < TOLD_FOR for m in messages)
    acts += [("ready", x) for found in emit("duties", HUB) for x in found]
    named = lambda p: p.split()[1] if p.startswith("task ") else "none"   # the task a plan problem is about
    from team_project import intake_open
    why = agreement_lacks(cards_all) if plan["ready_not_assigned"] and plan_waits() else []
    if why and not told(("product-manager",), "plan"):   # else it is on the list of what waits for a person
        acts.append(("plan", f"tasks are ready and the owner has not agreed the plan, which cannot be shown yet: {'; '.join(why[:5])}. Send it to the product manager: "
                     f"team.py send {HUB} --to product-manager --type assign --subject \"...\" --ref for=plan"))
    problems = [] if intake_open() else [p for p in limit_split(plan_problems(cards_all))[0] if not (theirs(p) and told(("product-manager",), "plan", named(p)))]
    for problem in problems[:20] if big else problems:
        task = "" if named(problem) == "none" else f" --task {named(problem)}"
        acts.append(("plan", problem + (f". Send it to the product manager: team.py send {HUB} --to product-manager --type assign{task} --subject \"...\" --ref for=plan" if theirs(problem) else
                                        ". You fix this on the card: team.py card coordinator <task> ... (--goal, --reviewer, --requirements, "
                                        "--components, --needs or --uses, with its value)")))
    if big and len(problems) > 20:
        acts.append(("plan", f"{len(problems) - 20} more plan problems. team.py plan lists them all"))
    from team_qa import qa_owed
    acts += main_acts()
    if qa_owed(cards_all, agents) and not told(("qa",), "qa"):
        acts.append(("qa", qa_owed(cards_all, agents) + " with --ref for=qa"))
    return acts or [x for found in emit("standing", cards_all, agents, messages, lists) for x in found]   # nothing owed, and work is left: what stands still is


def plan_waits():
    """True when the goal is recorded and agreed, and the owner's word on the plan is missing. The accounts are not asked for here: they hold the building, not the plan."""
    from team_project import intake_open, plan_open, project
    return project() is not None and not intake_open() and bool(plan_open())


def old_ids(messages):
    """The questions from before an upgrade: one line of the leftovers names them all (team_earlier), so none is owed by itself."""
    from team_earlier import old_questions
    return {m["id"] for m, _ in old_questions(messages)}


def team_silent(messages, agents):
    """Since when every role but the coordinator is silent, when that is longer than a day; else "". So a team stands that a person stopped."""
    last = [s["updated"] for s in agents if s["role"] != HUB] + [m["time"] for m in messages if m["from"] != HUB][-1:]
    return max(last) if len(last) > 1 and age(max(last)) > STALE_AFTER else ""


def silent_chats(cards, messages, agents, held):
    """The chats that need to be woken, as (kind, role, what to do, since when, task): a holder that recorded nothing for too
    long, and a role with a message that nobody acknowledged. Nothing is said for a role that has not started or that waits for a person."""
    only, opened, facts, (held_tasks, held_roles) = limit_tasks(), open_by_role(messages), seen_now(cards, messages, agents), held
    still = team_silent(messages, agents)
    if still:   # one question to the owner, not one line for each chat
        return [("recover", HUB, f"say whether the team is stopped: no role recorded anything for {ago(still)}. Stopped by the owner: team.py pause {HUB} --owner-said \"<the owner's words>\". "
                 "If it is to go on, open the chat of one role that holds a task; its save names who comes next", still, "none", "none")]
    out = [("recover", c["held_by"], f"open the chat of {c['held_by']}: it holds task {c['task']} and recorded nothing on it for {ago(c['updated'])}. If it does not answer, start a new chat "
            "for that role, which begins with team.py takeover <role>. Everything it needs is in the records", c["updated"], c["task"])
           for c in cards if (not only or c["task"] in only) and silent(c) and c["task"] not in held_tasks and c["held_by"] not in held_roles]
    for role in sorted(({s["role"] for s in agents} | set(opened)) - {HUB} - held_roles):
        late = [m for m in opened.get(role, []) if age(m["time"]) > UNREAD_AFTER] if agent_state(role, facts)[0] != "not started" else []
        if late:
            out.append(("follow-up", role, f"open the chat of {role}: it has not acknowledged {clip([m['id'] for m in late], 5)}", min(m["time"] for m in late), "none"))
    return out


def goal_call():
    """On the first day everything waits for one word of the owner: the goal, then the yes to what the coordinator understood."""
    from team_project import project
    p = project()
    if p is None or p.get("goal", "").strip() and p.get("agreed", "").strip():
        return []
    if not p.get("goal", "").strip():
        return [("goal", HUB, "say what is to be built, for whom, and what will be seen when it is done. No goal is recorded yet, and all work waits for it", "", "none")]
    return [("goal", HUB, f"say yes to the goal, or correct it: \"{shorten(p['goal'], 200)}\"" + (f", done when: {shorten(p['done_when'], 200)}" if p.get("done_when", "").strip() else "")
             + ". The coordinator says first what it understood. All work waits for this yes", "", "none")]


def calls(cards, messages, agents, held):
    """What a person has to do in a chat and no agent can: wake a silent one (where the project named no way to wake it), switch
    its model, name and agree the goal, agree the plan, choose what wakes a role, say when finished work goes to the main branch. The last two hold nothing. Heard by the list of what waits for a person (team_owner.person_list)."""
    from team_project import plan_open
    from team_roles import model_gaps
    out = [] if wakes_chats() else silent_chats(cards, messages, agents, held[:2])
    out += [("model", name, f"switch the chat of {name} to {want}: it runs on {seen} (recorded at its next session start). When the owner chose {seen}, the coordinator records it instead: "
             f"team.py role {HUB} --name {name} --model {quoted(seen)}, or --model any", "", "none") for name, seen, want in model_gaps(config()) if name not in held[1]]
    out += goal_call()
    if plan_waits() and not agreement_lacks(cards) and summary(cards, agents)["ready_not_assigned"]:
        out.append(("plan-agreed", HUB, f"agree the plan: tasks are ready, and {plan_open().split(' (team.py')[0]}. The coordinator shows the plan once, then records: "
                    f"team.py project {HUB} --plan-agreed \"<the owner's words>\"", "", "none"))
    lack = wake_lack(config()) if not paused() and any(in_work(c) and c["held_by"] != HUB for c in cards) else ""
    if lack:
        out.append(("wake", HUB, f"choose what wakes a role, because {lack}: the chats wait for work by themselves, the runner starts them, or you start every turn", "", "none", "none"))
    return out + person_calls()


on("calls", calls)


def limit_note(cards):
    """One line for the plan faults in tasks outside the owner's limit. They are shown, never owed."""
    from team_project import intake_open
    outside = 0 if intake_open() or not config().get("only") else limit_split(plan_problems(cards))[1]
    return [f"PLAN {outside} findings outside the owner's limit (team.py plan --all); not owed now"] if outside else []


def watch(agents):
    """Things to look at that do not block the end of a turn."""
    return [f"{s['role']} has spent {s.get('turns_on_step', 0)} turns on one step of task {s['task']}"
            for s in agents if s.get("turns_on_step", 0) > TURN_LIMIT] + \
           [f"{s['role']} recorded the same status {s['repeats'] + 1} times in a row: it may be looping without progress"
            for s in agents if s.get("repeats", 0) >= REPEAT_LIMIT - 1]


def stalled(mark):
    """Say STALLED when the same actions were owed in three cycles. A cycle counts only when a turn ended since the one
    before (the stop hook counts the turns in .turn-count) or ten minutes passed: reading the cycle three times within
    one turn is not a stall. The marks are local to this chat and never saved."""
    turns, at = ROOT / ".turn-count", int(datetime.now(timezone.utc).timestamp())
    turn = turns.read_text().strip() if turns.exists() else "0"
    seen = cycle_marks()[-(REPEAT_LIMIT - 1):]
    if seen and seen[-1][2] == turn and at - int(seen[-1][1]) < STALL_GAP.total_seconds():
        return
    if len(seen) == REPEAT_LIMIT - 1 and all(m[0] == mark for m in seen):
        print(f"STALLED: the same actions were owed in the last {REPEAT_LIMIT} cycles. Do not repeat what you tried. "
              "Change the approach and record the decision, or put the question to the owner")
    save_cycle_marks(seen + [[mark, str(at), turn]])


def cmd_cycle(a):
    """Print the goal, every agent, and every owed action. With --strict, exit 3 while an action is owed."""
    if rests(HUB):   # the owner said stop, or the usage limit is almost reached: nothing is owed, and a turn may end
        return print(rests(HUB))
    cards, agents, messages = list(records("card")), list(records("status")), list(records("message"))
    done, gone = sum(at(c, SELECT) for c in cards), sum(cancelled(c) for c in cards)
    plan, opened = summary(cards, agents), open_by_role(messages)
    acts = owed(cards, agents, messages, plan, opened)
    if not a.quiet:
        for line in ended_lines() + rest_lines() + [text for text in [usage_stop()] if text]:
            print(line)
        for line in person_lines(person_list(cards, messages, agents)):
            print(line)
        from team_speed import stands_still, still_lines
        still = stands_still(cards)
        if still and still_named() != still[0]:   # said once, and again only after a task has closed
            print("\n".join(still_lines(still)))
            save_still(still[0])
        cut = clip if len(cards) > BIG_PLAN else list
        print(f"GOAL: {done} of {len(cards) - gone} tasks done{f' ({gone} cancelled)' if gone else ''}. In work: {cut([c['task'] for c in cards if c['status'] in ('In progress', 'In review')])}. "
              f"Ready: {cut(plan['ready_not_assigned'])}. Requirements without a task: {cut(plan['requirements_without_task']) or 'none'}.")
        from team_queue import depth_line, outlook, persons_text
        if persons_text(cards):
            print("PERSONS: " + persons_text(cards))
        from team_load import open_lack
        if any(c["status"] == "Specified" for c in cards):
            print(depth_line(cards))
        if plan["ready_not_assigned"] and open_lack(cards):
            print("PLAN HOLDS: no new task starts now: " + open_lack(cards))
        for line in outlook(cards):
            print(line)
        from team_speed import wait_line
        from team_pace import pace_line
        from team_slots import queue_lines, suggestion, used_line
        from team_place import place_note
        from team_joined import lines as joined_lines, now_missing
        from team_joined import branch_names
        from team_train import pays_line
        for line in queue_lines() + [line for line in (pace_line(cards), suggestion(), used_line(), pays_line(cards), place_note()) if line] + joined_lines(now_missing(), branch_names()[0])[:8]:
            print(line)
        for line in reach_lines(cards):
            print(line)
        for what, who, comes in (x for found in emit("in-hand") for x in found):   # what other agents and the owner have in hand beside the tasks: the coordinator sees who has it and what comes back
            print(f"IN HAND {who}: {what}. Comes back: {comes}")
        if wait_line(cards, messages):
            print(wait_line(cards, messages))
        all_done = bool(done) and done == len(cards) - gone
        no_docs = [c["task"] for c in cards if finished(c) and docs_missing(c["task"])] if all_done else []
        lacks = goal_lacks(cards, clip) + ([f"tasks {clip(no_docs, 8)} lack a document record"] if no_docs else []) if all_done else []
        if all_done:
            print("GOAL MET: every task is done. Tell the owner." if not lacks else "GOAL NOT MET YET: every task is done, but " + "; ".join(lacks) + ".")
        seen = seen_now(cards, messages, agents)
        for s in sorted(agents, key=lambda s: s["role"]):
            print(f"AGENT {s['role']}: {agent_state(s['role'], seen)[0]}, task {s['task']}, step {s['step']}, open messages {len(opened.get(s['role'], []))}, "
                  f"blocked {s.get('blocked', 'none')}, updated {s['updated']}")
        for role in sorted(set(config().get("roles") or {}) | set(opened)):
            if role != HUB and agent_state(role, seen)[0] == "not started":
                print(f"AGENT {role}: not started, {len(opened.get(role, []))} messages wait for it. It is no free builder and owes nothing")
        for line in watch(agents):
            print("WATCH " + line)
        if config().get("only"):
            print(f"OWNER LIMIT: work only on tasks {config()['only']}. Nothing is owed for another task.")
            for line in limit_note(cards):
                print(line)
    shown = {}
    for kind, text in acts:
        shown[kind] = shown.get(kind, 0) + 1
        if shown[kind] <= 8 or a.strict:
            print(f"OWED {kind}: {text}")
    for kind, count in shown.items():
        if count > 8 and not a.strict:
            print(f"OWED {kind}: {count - 8} more. Do the ones above first; the next cycle shows the next ones")
    if acts and not a.quiet and not a.strict:
        mark = "|".join(sorted(text for _, text in acts))
        stalled(hashlib.sha256(mark.encode()).hexdigest()[:16])
    if not acts and not a.quiet:
        still = next(iter(emit("still")), None)   # team_still.why
        print((f"NOTHING MOVES ({still[0]}): {still[2]}.\n" if still else "") + "Nothing is owed. End the turn; the next message or the hourly wake-up starts the next cycle.")
    if a.strict and acts:
        sys.exit(3)
