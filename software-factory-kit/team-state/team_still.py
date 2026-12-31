"""Why does nothing move? One answer, with a kind that a program can read, for everybody who asks: the cycle, the page, the doctor and the
runner (run.sh). A rest and a usage limit end at a time, and then the work goes on by itself; for the other kinds a person is needed, and
the text says what that person does."""
from datetime import datetime, timezone
from types import SimpleNamespace

from team_agent import agent_state, job_text, seen_now
from team_core import HUB, on, open_by_role, over, read_time, records
from team_due import due_lines, job_waits, needed_chats, work_in
from team_owner import holding, person_list, waiting
from team_rest import go_on, ordered, pauses, over_now, resting, usage
from team_settings import config, limit_tasks, setting
from team_short import shorten

LIMIT, REST, USAGE, OWNER, NOTHING, JOB = "limit reached", "rest", "usage limit", "waits for the owner", "nothing left", "own job"


def named():
    only = config().get("only") or []
    return f"task{'s' if len(only) > 1 else ''} {', '.join(only[:8])}" + (" and more" if len(only) > 8 else "")


def used_up(cards):
    """The open tasks that the owner's limit leaves out, when everything it names and needs is done; else []."""
    by, only = {c["task"]: c for c in cards}, limit_tasks()
    left = [c for c in cards if not over(c) and c["task"] not in only] if only else []
    return left if all(over(by[t]) for t in only if t in by) else []


def limit_asked(left):
    """The open question to the owner about one of the tasks that the limit leaves out, or None."""
    return next((q for q in holding() if q["task"] in {c["task"] for c in left}), None)


def limit_acts(cards):
    """What the coordinator owes when the limit is used up and nobody has asked the owner yet."""
    left = used_up(cards)
    if not left or limit_asked(left):
        return []
    return [("limit", f"what the owner limited the work to ({named()}) is done, and {len(left)} other task{'s wait' if len(left) > 1 else ' waits'} for the owner's word. Ask: team.py owner {HUB} --task {left[0]['task']} "
                      f"--ask \"The work you limited us to is done. Shall the other tasks go on?\" --recommend \"lift the limit\" --default \"the other tasks wait\"")]


on("limit", limit_acts)


def limit_call(cards, messages, agents, held):
    """The same for the list of what waits for a person, until the coordinator has asked it as a question."""
    left = used_up(cards)
    return [("limit", HUB, f"say whether the other tasks go on: what you limited the work to ({named()}) is done, and {len(left)} other task{'s wait' if len(left) > 1 else ' waits'} for your word", "", "none", "none")] if left and not limit_asked(left) else []


on("calls", limit_call)


def why(cards=None, agents=None, messages=None, asked=None):
    """(the kind, the time at which it ends by itself or "", what to say), or None: something can move, or somebody owes a step."""
    cards, agents, messages = [list(records(kind)) if given is None else given for kind, given in (("card", cards), ("status", agents), ("message", messages))]
    whole, used = pauses().get("") or {}, usage()
    if whole and not over_now(whole):
        return (REST, whole["until"], f"the owner paused the team until {whole['until']}. Then it goes on by itself") if whole.get("until") else \
            (OWNER, "", f"the owner paused the team, and no end is recorded. When the owner says go on: team.py resume {HUB} --owner-said \"<the owner's words>\"")
    if used and used["percent"] >= setting("usage_save_at"):
        return USAGE, used["reset"], f"the usage limit is almost reached ({used['percent']}% used)" + (f". It starts anew at {used['reset']}" if used["reset"] else ", and the project's command names no time at which it starts anew")
    left = [c for c in cards if not over(c)]
    if not left:
        return NOTHING, "", "every task is done or cancelled" if cards else "there is no task yet"
    beyond = used_up(cards)
    if beyond:
        q = limit_asked(beyond)
        return LIMIT, "", f"the owner limited the work to {named()}, and that is done; {len(beyond)} other task{'s wait' if len(beyond) > 1 else ' waits'} for the owner's word. Shall the work go on? " + (
            f"Question {q['id']} waits for the answer" if q else "Say it in the chat of the coordinator")
    waits = waiting(cards, messages, agents)
    seen = seen_now(cards, messages, agents)
    roles = sorted(set(config().get("roles") or {}) | set(open_by_role(messages)) | {c["held_by"] for c in left} | {HUB})
    owes = lambda role, awake: work_in(due_lines(SimpleNamespace(role=role), cards, agents, messages, waits, awake=awake), messages)
    if any(owes(r, False) for r in roles if r == HUB or agent_state(r, seen)[0] != "not started"):
        return None
    jobs = job_waits(roles)
    if jobs:
        first, job = min(jobs, key=lambda one: one[1]["end"])
        return JOB, datetime.fromtimestamp(job["end"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), f"{first} waits for {job_text(job)}, and goes on when it ends"
    rest = {r: v for r, v in resting().items() if owes(r, True)}
    if rest:
        ends, who = sorted(v["until"] for v in rest.values() if v.get("until")), f"{', '.join(sorted(rest))} rest{'s' if len(rest) == 1 else ''}"
        ours = {r: v for r, v in rest.items() if ordered(v)}   # the coordinator's own order needs no word of the owner to end
        whose = f"by the {HUB}'s order" if len(ours) == len(rest) else "by the owner's word"
        return (REST, ends[0], f"{who} {whose}, and only they have work. The first goes on by itself at {ends[0]}") if ends else \
            (OWNER, "", f"{who} {whose} without an end, and only they have work: {go_on('<role>', list(ours.values()) or list(rest.values()))}")
    if asked is None:
        asked = person_list(cards, messages, agents)
    holds = [e for e in asked if e["kind"] != "start" and e.get("holds") != "none"] + [e for e in asked if e["kind"] == "start" and e["roles"][0] in needed_chats(cards, asked)]
    return (OWNER, "", f"{len(holds)} thing{'s wait' if len(holds) > 1 else ' waits'} for you, the first: {shorten(holds[0]['do'], 300)}") if holds else None


on("still", why)


def cmd_still(a):
    """For a program: the kind and the end as seconds since 1970 (0: none) on the first line, the words on the second."""
    found = why()
    end = read_time(found[1]) if found and found[1] else None
    print(f"{found[0] if found else 'no reason found'}|{int(end.timestamp()) if end else 0}\n"
          + (found[2] if found else "work is owed and two rounds moved nothing: open the chat of the coordinator and read its cycle"))
