"""The brief at the start of a turn: what a role holds, its next action, who waits for it, the rules of the project."""
from team_arch import vision
from team_core import HUB, ROOT, aged, now, open_by_role, records
from team_inbox import in_force, prepared
from team_plan import clip, focus, short, status_counts
from team_project import has_read, project_problems
from team_rest import ended_lines, rest_lines, rests, usage_stop
from team_short import shorten


SHOWN = 8   # of each kind (cards held, messages, rows of the board) the first ones are shown, and a count of the rest


def held_cards(role, limit=SHOWN, cards=None):
    """The cards a role holds; when there are many, the first ones in work, blocked or ready, and a note on the rest."""
    cards = list(records("card")) if cards is None else cards
    held = [c for c in cards if c["held_by"] == role]
    if len(held) <= limit:
        return held, held, None
    wanted = focus(cards, held)
    shown = wanted[:limit]
    listed = {c["task"] for c in shown}
    rest = status_counts(c for c in held if c["task"] not in listed)
    return held, shown, {"by_status": rest, "of_them_in_work_blocked_or_ready": len(wanted) - len(shown)}


def project_rules(most=8):
    """Decisions and lessons recorded for the whole project (without a task): one line each, the newest last. Every role reads them."""
    rules = [(d.get("time", ""), f"PROJECT RULE (decided by {d.get('decided_by', HUB)}, {d.get('time', '')}): {short(d.get('question', ''), 120)} -> {short(d.get('decision', ''), 220)}")
             for d in records("decision") if d.get("task", "none") in ("none", "", None)]
    rules += [(l.get("time", ""), f"PROJECT RULE (lesson, {l.get('time', '')}): {short(l.get('text', ''), 300)}") for l in records("lesson") if l.get("task", "none") in ("none", "", None) and in_force(l)]
    rules.sort(key=lambda r: r[0])
    return ([f"PROJECT RULES: {len(rules) - most} older ones are not shown (team.py search <word> --kind decision, or --kind lesson)"] if len(rules) > most else []) \
        + [text for _, text in rules[-most:]]


RULES_MOST = 3000   # characters of rules in one brief: a product shows a chat about 8 KB of it, and the task and the messages come first


def rules_last(lines, role):
    """The rules stand at the end, as many as there is room for; what is left out is counted, with the command that prints all."""
    room = RULES_MOST
    for n, line in enumerate(lines):
        if len(line) > room and n:
            return print(f"... and {len(lines) - n} more lines of rules: team.py brief {role} --rules")
        room -= len(line)
        print(shorten(line, max(room + len(line), 200)))


def cmd_brief(a):
    """A few lines for the start of every turn: what you hold, your next action, who waits for you."""
    from team_local import dashboard_line, not_saved
    if getattr(a, "rules", None):
        from team_inbox import rule_lines
        return print("\n".join(rule_lines(a.role, [c["task"] for c in held_cards(a.role)[0]]) + project_rules()) or "No rule is in force for the work of this role.")
    for line in not_saved():
        print(line)
    if rests(a.role):
        print(rests(a.role))
    elif usage_stop():
        print(usage_stop()[:1].upper() + usage_stop()[1:])
    for line in ended_lines() + rest_lines() if a.role == HUB else []:
        print(line)
    from team_roles import preflight_of
    if not (ROOT / f"status/{a.role}.json").exists() and not preflight_of(a.role):   # the first session: a person is there now
        print(f"PREFLIGHT NOT DONE: before anything else run python3 ../state/team.py preflight {a.role} and what it prints, while a person sits at this chat.")
    cards = list(records("card"))
    messages = list(records("message"))
    agents = list(records("status")) if a.role == HUB else None
    if a.role == HUB:
        from team_owner import person_lines, person_list, question_line
        for line in person_lines(person_list(cards, messages, agents)):
            print(line)
        if question_line():
            print(question_line())
    from team_owner import limit_line
    if limit_line():
        print(limit_line())
    held, shown, rest = held_cards(a.role, cards=cards)
    inbox = open_by_role(messages).get(a.role, [])
    from team_board import build_board
    board = build_board(write=False, cards=cards, messages=messages, agents=agents) if a.role == HUB else {}   # the board files are local and may be old: read the records
    big = bool(rest or "cards_not_listed" in board)
    cut = (lambda text: short(text, 60)) if big else str
    print(f"Team state for {a.role}, {aged(now())}." + (f" Vision: {shorten(vision(), 200)}" if vision() else ""))
    if project_problems() and a.role == HUB:
        print("PROJECT NOT COMPLETE: " + "; ".join(project_problems()) + ". Ask the owner, then team.py project.")
    elif not has_read(a.role):
        print(f"READ FIRST: python3 ../state/team.py read {a.role} (the project goal and details; no task starts before it).")
    from team_queue import chain_behind
    behind = chain_behind(cards)[0] if shown else {}
    for card in shown:
        print(f"Holds task {card['task']} '{cut(card['title'])}', step {card['step']}. Goal: {cut(card.get('goal', ''))}. "
              f"Next action: {cut(card['next'])}. Blocked: {cut(card['blocked'])}." + (f" [chain {behind[card['task']]} behind]" if behind.get(card["task"]) else ""))
        if card.get("stands_on"):
            from team_stack import branch_text
            print("  Base: " + branch_text(card))
        for m in prepared(card["task"])[-5:]:
            print(f"  PREPARED before the start ({m['time']}, {m['from']}): {cut(m['subject'])}. The whole note: team.py history {card['task']}")
    from team_roles import kind_of
    if len(shown) > 1 and kind_of(a.role) == "builder":   # a main card and small cards beside it: each has its own limit, report and verdict
        from team_load import builds
        from team_settings import limit
        main, small = builds(a.role, cards)
        print(f"In build: {len(main)} main ({', '.join(main) or 'none'}; limit {limit('build')}) and {len(small)} small beside ({', '.join(small) or 'none'}; limit {limit('small')}). "
              "Each card has its own report and its own verdict.")
    if rest:
        print(f"Holds {len(held) - len(shown)} more tasks, by status {rest['by_status']}; "
              f"{rest['of_them_in_work_blocked_or_ready']} of them are in work, blocked or ready.")
    if not held:
        print("Holds no task.")
    print(f"Open messages: {len(inbox)}" + "".join(f"\n  {m['id']} {m['type']} from {m['from']}: {cut(m['subject'])}" for m in inbox[:SHOWN])
          + (f"\n  and {len(inbox) - SHOWN} more: team.py inbox {a.role}" if len(inbox) > SHOWN else ""))
    from team_agent import agent_state
    print("State: {}: {}.".format(*agent_state(a.role)))
    from team_checks import disk_lines
    from team_slots import queue_lines
    for line in disk_lines() + queue_lines():
        print(line)
    if a.role == HUB:
        from team_main import delivery_line
        print("Delivery: " + delivery_line(cards))
        print(dashboard_line())
        from team_gate import main_moved
        if main_moved():
            print(main_moved())
        from team_queue import outlook
        for line in outlook(cards):
            print(line)
    if a.role == HUB:
        for key in ("waiting_for_coordinator", "ready_not_assigned", "free_builders", "possibly_stuck",
                    "over_turn_budget", "closed_without_document_records", "status_older_than_24h"):
            if board.get(key):
                print(f"{key.replace('_', ' ').capitalize()}: {clip(board[key], SHOWN)}")
    print("Details: team.py show " + a.role)
    from team_inbox import rule_lines
    rules_last(rule_lines(a.role, [c["task"] for c in shown]) + project_rules(), a.role)   # of the tasks it holds, and of each task that asks something of this role
