"""Never twice on the same inputs without end. A runner that starts turns by itself asks here first: the duties of a role are reduced to a mark of what they say, without times and ages. The same mark again means that
the last turn changed nothing: the third start waits, and the fourth does not come: the role is held and the coordinator owes a look. Any change of its duties is a new input and starts the count anew;
time alone, a restart or a new plan does not. The count is a record, so another runner on another computer goes by it too."""
import hashlib
import re
import sys
from datetime import datetime, timezone

from team_core import HUB, ROOT, Refused, dump, journal, load, now, on, read_time
from team_short import shorten

PAUSE, MOST = 5, 3   # minutes before the third start on the same inputs; the starts after which the role is held
PASSING = re.compile(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?( UTC)?|\b\d+([.,]\d+)?( |-)?(seconds?|minutes?|min|hours?|h|days?|%)\b|\(met in \d+ of 100[^)]*\)")


def mark_of(lines):
    """The inputs of a turn as one mark: the duties in their order of letters, without what changes by itself."""
    said = sorted({PASSING.sub("", line).strip() for line in lines if line.startswith("DUE ")})
    return hashlib.sha256("\n".join(said).encode("utf-8", "surrogateescape")).hexdigest()[:16] if said else ""


def most(record):
    """The starts this role has on its duties: three, and three more after the coordinator let it go on with the same ones."""
    path = ROOT / f"freed/{record['role']}.json"
    freed = load(path) if path.exists() else {}
    return MOST + (freed["count"] if freed.get("mark") == record["mark"] else 0)


def held():
    """The roles that are held now, each with its record."""
    return [r for r in (load(p) for p in sorted((ROOT / "repeats").glob("*.json"))) if r["count"] >= most(r)] if (ROOT / "repeats").is_dir() else []


def cmd_again(a):
    """Asked by a runner with the lines of team.py due on the standard input: exit 0, start the turn; exit 4, not now. Or (coordinator) --free <role>: it may start again."""
    if a.free:
        return free(a)
    lines = [] if sys.stdin.isatty() else sys.stdin.read().splitlines()
    path, mark = ROOT / f"repeats/{a.role}.json", mark_of(lines)
    was = load(path) if path.exists() else {}
    if not mark:
        return 0
    if was.get("mark") != mark:
        dump(f"repeats/{a.role}.json", {"role": a.role, "mark": mark, "count": 1, "time": now(), "first": shorten(next(x for x in lines if x.startswith("DUE "))[4:], 300)})
        return 0
    if was["count"] >= most(was):
        print(f"HELD {a.role}: {was['count']} turns on the same duties changed nothing. The coordinator looks at it: {was['first']}")
        return 4
    waited = (datetime.now(timezone.utc) - read_time(was["time"])).total_seconds() / 60
    if was["count"] % MOST > 1 and waited < PAUSE:
        print(f"WAITS {a.role}: its last turn changed nothing; the next one starts {PAUSE} minutes after it")
        return 4
    dump(f"repeats/{a.role}.json", {**was, "count": was["count"] + 1, "time": now()})
    if was["count"] + 1 >= most(was):
        journal(a.role, "repeats", count=was["count"] + 1)
    return 0


def free(a):
    path = ROOT / f"repeats/{a.free}.json"
    if a.role != HUB or not path.exists() or len((a.reason or "").split()) < 3:
        raise Refused(f"The coordinator lets a held role start again and says what is different now: team.py again {HUB} --free <role> --reason \"<three words or more>\". Held now: {', '.join(r['role'] for r in held()) or 'nobody'}")
    was = load(path)
    dump(f"freed/{a.free}.json", {"role": a.free, "mark": was["mark"], "count": was["count"], "reason": a.reason, "by": HUB, "time": now()})
    journal(HUB, "again", role_freed=a.free, reason=a.reason)
    print(f"{a.free} may start again on the same duties.")


def duties(role):
    return [f"REPEATS: {r['role']} was started {r['count']} times on the same duties and nothing changed, so no runner starts it again: {r['first']}. Look at that chat and change what it stands on; or let it go on: "
            f"team.py again {HUB} --free {r['role']} --reason \"<what is different now>\"" for r in held()] if role == HUB else []


on("duties", duties)


def in_hand():
    return [(f"{r['role']} turns in a circle", HUB, "look at its chat, change the cause, then --free") for r in held()]


on("in-hand", in_hand)
