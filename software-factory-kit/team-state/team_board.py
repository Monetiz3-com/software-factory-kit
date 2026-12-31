"""The board: BOARD.md and board.json, built from the records at every save, and with them the dashboard. Generated files, never a source."""
from team_core import emit, read_time, on, STALE_AFTER, STATUS_KEYS, TURN_LIMIT, dump, now, open_by_role, put, records
from team_check import BIG_PLAN
from team_dash import build_dashboard
from team_rest import resting
from team_plan import clip, focus, summary as plan_summary, short, status_counts
from datetime import datetime
import json
from datetime import timezone


def stale(value):
    when = read_time(value)
    return when is None or datetime.now(timezone.utc) - when > STALE_AFTER   # a status without a readable time counts as old


def table(cols, rows):
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    return out + ["| " + " | ".join(str(r.get(c, "")).replace("|", "/") for c in cols) + " |" for r in rows]


SHOWN_CARDS = 200   # rows of a large board: keeps BOARD.md under 100 KB


def build_board(write=True, *, cards=None, messages=None, agents=None):
    """Build the board from the records. The board files are local: only the dashboard is saved, when the project changed."""
    cards = list(records("card")) if cards is None else cards
    agents = list(records("status")) if agents is None else agents
    count = status_counts(cards)
    waiting = [s["role"] for s in agents if str(s["needs_coordinator"]).lower().startswith("yes")]
    unread = sorted(open_by_role(messages))
    old = [s["role"] for s in agents if s["task"] != "none" and stale(s["updated"]) and s["role"] not in resting()]
    turns = {}
    for event in records("journal"):
        if event["event"] == "status" and event.get("task", "none") != "none":
            per = turns.setdefault(event["task"], {})
            per[event["role"]] = per.get(event["role"], 0) + 1
    over = [c["task"] for c in cards if c.get("budget_turns") and sum(turns.get(c["task"], {}).values()) > c["budget_turns"]]
    summary = {"tasks": count, "waiting_for_coordinator": waiting, "open_messages_for": unread,
               "blocked_tasks": [c["task"] for c in cards if c["blocked"] != "none"], "status_older_than_24h": old,
               "possibly_stuck": [s["role"] for s in agents if s.get("turns_on_step", 0) > TURN_LIMIT and s["role"] not in resting()],
               "over_turn_budget": over, **plan_summary(cards, agents), "turns_by_task": turns}
    summary["ready"] = (emit("ready-line", cards) or ["not counted"])[0]   # "ready: N (with a final list: M)": said by the scheduler, which decides what may start
    shown, extra, note, whole = cards, {}, [], summary   # the dashboard lists every task, so it gets the lists uncut
    if len(cards) > BIG_PLAN:
        wanted = focus(cards, can_start=set(summary["ready_not_assigned"]))
        shown = wanted[:SHOWN_CARDS]
        listed = {c["task"] for c in shown}
        rest = status_counts(c for c in cards if c["task"] not in listed)
        extra = {"cards_not_listed": rest}
        note = [f"In work, blocked and ready tasks: {len(shown)} of {len(wanted)} listed. Not listed: {json.dumps(rest)}. "
                "One task: team.py history <task>.", ""]
        summary["turns_by_task"] = {t: turns[t] for t in turns if t in listed}
        summary = {key: value if key == "tasks" else clip(value, 40) for key, value in summary.items()}
    if extra:   # long texts stay in the card files
        shown = [{key: short(value, 200) if isinstance(value, str) else value for key, value in c.items()} for c in shown]
    board = {"built": now(), **summary, **extra, "cards": shown, "agents": agents}
    if not write:
        return board
    dump("board.json", board)
    if extra:
        shown = [{key: short(value) for key, value in c.items()} for c in shown]
    out = ["# Board", "", "Built by `team.py board` from the records. Do not edit by hand.", ""]
    out += [f"**{key.replace('_', ' ').capitalize()}:** {json.dumps(value, ensure_ascii=False)}\n" for key, value in summary.items()]
    out += ["## Tasks", ""] + note + table(["task", "title", "status", "step", "held_by", "pr", "next", "blocked", "updated"], shown)
    out += ["", "## Agents", ""] + table(STATUS_KEYS, agents)
    put("BOARD.md", "\n".join(out) + "\n")
    build_dashboard(whole, cards, agents)
    return board


on("board", build_board)
