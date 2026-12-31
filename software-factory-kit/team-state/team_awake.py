"""Who has to be woken, asked anew by every save on the state as it stands after the records of the others were joined.
One record for each role says whether its chat is in a turn: turns/<role>.json holds how many of its turns ended and
whether one is open. One pure function, sleepers(), compares it with what the role owes. No sender remembers what it wrote,
and no order of lines counts, so it does not matter which record arrived first or who saved it."""
import hashlib
import re
from types import SimpleNamespace

from team_core import emit, HUB, ROOT, WROTE, Refused, dump, is_copy, lines_of, load, now, on, open_by_role, post, put, read_time, records
from team_rest import rests
from team_roles import kind_of
from team_settings import auto, config
from team_short import shorten

AGAIN = 60   # minutes: after so long a turn that shows no sign of life counts no more
WOKEN = 10   # minutes a wake counts that started no turn: it was printed, and nobody can see whether it was sent. A record that asks for something and came in since makes it old at once
QUIET = 15   # minutes an open turn is believed without a new sign of life, once a record came in that the chat has not seen
OPEN = ROOT / ".turn-open"   # on this computer only: a turn of this chat began, and it has not ended yet
LET_END = "the stop hook let a turn"


def kept(kind):
    folder = ROOT / kind
    return {p.stem: load(p) for p in sorted(folder.glob("*.json"))} if folder.is_dir() else {}


def fresh(time, minutes=AGAIN):
    """True when this time is less than so many minutes ago."""
    from datetime import datetime, timezone
    then = read_time(time)
    return then is not None and (datetime.now(timezone.utc) - then).total_seconds() < minutes * 60


def sleepers(owes, turns, wakes, asks=None):
    """The roles that need a wake: each one that owes something it can do now and that is in no turn. `owes`: {role: its
    lines}. `turns`: {role: its record}; a role without one never began. `wakes`: {waker: {role: {"turn", "at", "named"}}}. A role that was
    woken since its last turn ended is on its way: it is not woken again until that turn has come and gone, WOKEN minutes passed, or a record came in that asks for something and that no wake
    named (`asks`: {role: the ids of those records}).
    A role that had its turn and wrote nothing (idle) is not woken for the very same again within the hour either: two such roles
    would else wake one another for ever with the saves that end their turns."""
    out = []
    for role in sorted(owes):
        turn = turns.get(role) or {}
        idle = turn.get("idle") == mark(owes[role]) and fresh(turn.get("at"))
        if owes[role] and not idle and not going(role, turns, wakes, asks):
            out.append(role)
    return out


def going(role, turns, wakes, asks=None):
    """True when a turn of this role is open, or on its way. A turn that ends reads what came in meanwhile; a wake is only a line somebody may have sent, so it covers the records it named and no later one.
    The record of an open turn is the word of the last save inside it. The end is shared by one more save, and when that one is cut off (the hook gives it LIMIT_HOOK_SAVE seconds), nobody
    hears of it. So after QUIET minutes it does not cover a record that came in since. Is the chat at work all the same, then it gets one line for that record and no second one within the hour."""
    turn = turns.get(role) or {}
    if turn.get("open") and fresh(turn.get("at")):
        named = {one for w in wakes.values() if role in w and w[role].get("turn") == turn.get("ended", 0) and fresh(w[role].get("at")) for one in w[role].get("named", ())}
        return fresh(turn.get("at"), QUIET) or not set((asks or {}).get(role, ())) - set(turn.get("saw", ())) - named
    mine = [w[role] for w in wakes.values() if role in w and w[role].get("turn") == turn.get("ended", 0) and fresh(w[role].get("at"), WOKEN)]
    return bool(mine) and not set((asks or {}).get(role, ())) - {one for w in mine for one in w.get("named", ())}


def reach(role, found, hub_goes):
    """Whom this role wakes itself, of those that need it. Chats of one kind, two builders say, do not write to each other: such a wake goes to the
    coordinator. The other chat gets no wake record here, so the save that ends the coordinator's turn names it."""
    own = [r for r in found if r == role or kind_of(r) not in {kind_of(role)} - {"other"}]
    return own if len(own) == len(found) or HUB in own or hub_goes else sorted([*own, HUB])


def asking(messages=None):
    """{role: the ids of its open records that ask it for something}: every type but an info, and no copy of what the tool went on with itself."""
    return {role: [m["id"] for m in found if m["type"] != "info" and not is_copy(m) and not (role == HUB and m["type"] == "handover" and auto())] for role, found in open_by_role(messages).items()}


def idle_holders(cards, seen):
    """[(card, since when)] of the tasks in work whose holder is in no turn: its last one ended, or shows no sign of life any more, longer ago than
    the setting idle_minutes, and it wrote nothing since. A chat that said "I am on it" and stopped looks like one that works; its turn record does not."""
    from team_agent import age, agent_state, silent
    from team_settings import setting
    turns, wakes, out = kept("turns"), kept("wakes"), []
    limit = 60 * setting("idle_minutes")
    for card in cards:
        role = card["held_by"]
        if card["status"] not in ("In progress", "In review") or role == HUB or role not in turns or going(role, turns, wakes) or silent(card):
            continue
        said = [t for t in (card["updated"], turns[role].get("at"), (seen["status"].get(role) or {}).get("updated")) if read_time(t)]
        if said and min(age(t).total_seconds() for t in said) > limit and agent_state(role, seen)[0] in ("working", "ready", "stalled"):
            out.append((card, max(said, key=read_time)))
    return out


on("idle", idle_holders)


def mark(lines):
    """What a role owes, as one short mark: an age in it changes by itself and does not count."""
    text = re.sub(r"\b\d+ ?(seconds?|minutes?|min|hours?|h|days?)\b", "", "\n".join(sorted(lines)))
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def owing(cards, messages, agents, but=()):
    """{role: what it owes and can do now}, for every role the records name, without those in `but`."""
    from team_due import due_lines, work_in
    from team_owner import waiting
    from team_queue import lists_owed
    from team_agent import seen_now
    inbox, seen = open_by_role(messages), seen_now(cards, messages, agents)
    names = set(config().get("roles") or {}) | {s["role"] for s in agents} | set(inbox) | {c["held_by"] for c in cards}
    names, waits, lists = sorted(names - set(but)), waiting(cards, messages, agents), lists_owed(cards)
    owes = {r: work_in(due_lines(SimpleNamespace(role=r), cards, agents, messages, waits, lists, inbox=inbox, seen=seen), messages) for r in names}
    if HUB in owes:   # a person does it, and the coordinator is the one who tells the person: what came up since its last turn ended is news for it
        told, items = (kept("turns").get(HUB) or {}).get("told", []), person_items(cards, messages, agents)
        owes[HUB] += [f"tell the person: {do}" for key, do in items.items() if key not in told]
    return owes


def person_items(*state):
    """{key: what to do} of the list of what waits for a person, without the questions, which the coordinator asked itself."""
    from team_owner import person_list
    return {":".join([e["kind"], e["chat"], e["task"], e["id"]]): e["do"] for e in person_list(*state) if e["kind"] != "answer"}


def go_on(role):
    """What can go on now that the records of the others are here: the standard move of each card that waits with the
    coordinator, and the start of what is ready. The command that wrote the last missing record could not see the other one."""
    from team_route import Hop, advance, next_hop, with_hub
    from team_sched import run
    for card in with_hub(list(records("card"))) if auto() else []:
        try:
            if isinstance(next_hop(card), Hop):
                advance(role, card)
        except Refused as why:
            print(f"NO MOVE of task {card['task']}: {str(why).split('. ')[0]}")
    run(role)


def cmd_after_join(a):
    """Asked by every save once the records of the others are joined, before they are shared: the moves that are possible now,
    then one line WAKE <role> for each role that has to be woken. --ended: asked by the stop hook, whose turn is over;
    --nothing-due: and nothing waited for it a moment ago, so what waits now came in meanwhile and it is named itself."""
    asks = asking()
    turn(a.role, not a.ended and OPEN.exists(), saw=asks.get(a.role))   # shared whatever follows; a chat without hooks says nothing of its turns: each save of it counts as the end of one
    if rests(a.role):
        return
    wrote = len(WROTE)
    emit("saving", a.role)
    go_on(a.role)
    wakes, turns, asks = kept("wakes"), kept("turns"), asks if len(WROTE) == wrote else asking()
    cards, messages, agents = list(records("card")), list(records("message")), list(records("status"))
    owes = owing(cards, messages, agents, {r for r in turns if r != a.role and going(r, turns, wakes, asks)} | (set() if a.ended else {a.role}))
    mine = owes.pop(a.role, [])
    if a.ended:
        turn(a.role, False, mine)
    if a.role == HUB and not (kept("turns").get(HUB) or {}).get("open"):   # its turn is over: it had the list
        dump(f"turns/{HUB}.json", {**kept("turns")[HUB], "told": sorted(person_items(cards, messages, agents))})
    found = reach(a.role, sleepers(owes, turns, wakes, asks), going(HUB, turns, wakes, asks))
    if found:
        own = {r: w for r, w in wakes.get(a.role, {}).items() if fresh(w.get("at"))}
        own.update({r: {"turn": (turns.get(r) or {}).get("ended", 0), "at": now(), "named": asks.get(r, [])} for r in found})
        dump(f"wakes/{a.role}.json", own)
    for r in found + [a.role] * bool(mine and a.nothing_due):
        print(f"WAKE {r}")


def with_job(role):
    """The part of the turn record that names the job in the background this role waits for: a program is a fact of one computer, and only what the record says is seen by the others."""
    from team_programs import job_of
    job = job_of(role)
    return {"job": job} if job else {}


def note_job(role):
    """A job began, got more time or was stopped: the record says so at once, so the end of this turn knows it."""
    was = kept("turns").get(role) or {}
    if was.get("job") != with_job(role).get("job"):
        dump(f"turns/{role}.json", {**{k: v for k, v in was.items() if k != "job"}, "role": role, **with_job(role)})


on("job", note_job)


def turn(role, is_open, owes=None, saw=None):
    """Write the record of this role. `owes`: what still waits for it, known a moment after its end was written. `saw`: the open records that ask it for something and were here at this save."""
    was = kept("turns").get(role) or {}
    was.pop("job", None)
    new = {**was, **with_job(role), "role": role, "open": bool(is_open), "at": now()}
    if owes is None:
        new.update(saw=saw or [], ended=was.get("ended", 0) + (not is_open), idle="")
    else:   # what the role itself wrote so far: when neither this nor what it owes changed since its last end, the turn was idle
        wrote = sum(not str(e.get("subject", "")).startswith(LET_END) for e in lines_of(ROOT / f"journal/{role}.jsonl"))
        new.update(owes=mark(owes), wrote=wrote, idle=mark(owes) if owes and (was.get("owes"), was.get("wrote")) == (mark(owes), wrote) else "")
    dump(f"turns/{role}.json", new)


def cmd_turn(a):
    """Asked by the hooks. --start: a turn of this chat begins (a mark on this computer, which its next save shares).
    --end: it is over, whatever still waits: the save that follows (after-join --ended) shares it, and the next save of any role wakes the role for it. --holds and --reason: the stop hook held it as often
    as hold_limit allows, and one record tells the coordinator why."""
    if a.start:
        put(".turn-open", now() + "\n")
        return
    subject = f"{LET_END} of {a.role} end after {a.holds} holds"
    told = not a.holds or a.role == HUB or any(m["from"] == a.role and m["subject"] == subject for m in open_by_role().get(HUB, []))
    if not told:
        post(a.role, HUB, "info", "none", subject, {}, body="The reason it held the turn: " + shorten(" ".join((a.reason or "no reason kept").split()), 300))
    if told and not OPEN.exists() and not (kept("turns").get(a.role) or {}).get("open"):
        return print("This turn ended already.")
    if OPEN.exists():
        OPEN.unlink()
    print(f"A turn of {a.role} ended" + (f" after {a.holds} holds" if a.holds else "") + ": the save that follows says so to the others.")
