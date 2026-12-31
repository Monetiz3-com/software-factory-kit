"""The tool watches its own trouble. Each refusal of a command is counted on this computer by what it says, without names and numbers; a save shares the sums. When the same one comes again and again, for more than one
task or role, the coordinator gets one proposal: change the text that misled, the setting or the card. Nothing is changed by itself, and the kit sends nothing to anyone. The same module cleans what the kit wrote for
itself on this computer: the output of programs that ended long ago."""
import json
import re
import shutil
import time

from team_core import HUB, ROOT, dump, load, on, put, there
from team_short import shorten

OFTEN, ROLES = 10, 2   # times one refusal comes before it is a proposal; from so many roles, or OFTEN times two from one
KEEP_DAYS, URGENT_DAYS, FULL = 14, 3, .9
HERE, MOST = ".trouble", 200   # the counts of this computer, and how many different refusals are kept
NAMES = re.compile(r"\"[^\"]*\"|'[^']*'|\b[\w./-]*\d[\w./-]*\b|<[^>]*>")


def form_of(text):
    """What a refusal says, without what differs from case to case."""
    return shorten(" ".join(NAMES.sub("~", text.split(". ")[0]).split()), 160)


def seen():
    path = ROOT / HERE
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except ValueError:
        return {}


def count(command, text):
    """Called where the tool prints a refusal."""
    if not there("config.json"):
        return
    all_, key = seen(), f"{command}: {form_of(text)}"
    all_[key] = all_.get(key, 0) + 1
    put(HERE, json.dumps(dict(sorted(all_.items(), key=lambda x: -x[1])[:MOST])))


def share(role):
    """Asked by a save: the sums of this folder, written only when one of them became a reason to look."""
    mine = {k: n for k, n in seen().items() if n >= OFTEN / 2}
    path = ROOT / f"trouble/{role}.json"
    old = load(path)["seen"] if path.exists() else {}
    if mine and any(n >= 1.5 * old.get(k, 0) for k, n in mine.items()):   # each half more is news, not each time
        dump(f"trouble/{role}.json", {"role": role, "seen": mine})
    clean()


def often():
    """[(times, roles, what)] of the refusals that came too often and that nobody settled at this height."""
    sums = {}
    for p in sorted((ROOT / "trouble").glob("*.json")) if (ROOT / "trouble").is_dir() else []:
        r = load(p)
        for k, n in (r.get("seen") or {}).items():
            sums.setdefault(k, {})[r["role"]] = n
    done = load(ROOT / "settled/refusals.json")["at"] if (ROOT / "settled/refusals.json").exists() else {}
    return sorted(((sum(by.values()), sorted(by), k) for k, by in sums.items() if sum(by.values()) >= OFTEN * (1 if len(by) >= ROLES else 2) and sum(by.values()) >= 2 * done.get(k, 0)), reverse=True)


def cmd_trouble(a):
    """The refusals that come most, and (--settled) that something was changed about one."""
    found = often()
    if a.settled:
        from team_core import Refused, journal
        if a.role != HUB or not a.settled.isdigit() or not 0 < int(a.settled) <= len(found) or len((a.reason or "").split()) < 3:
            raise Refused(f"The coordinator says what was changed: team.py trouble {HUB} --settled <number of the list> --reason \"<three words or more>\"")
        n, _, key = found[int(a.settled) - 1]
        path = ROOT / "settled/refusals.json"
        dump("settled/refusals.json", {"id": "refusals", "by": HUB, "at": {**(load(path)["at"] if path.exists() else {}), key: n}})
        journal(HUB, "trouble-settled", what=key, reason=a.reason)
        return print("Settled. It is named again when it came as often once more.")
    for i, (n, roles, key) in enumerate(found, 1):
        print(f"{i}. {n} times, {', '.join(roles)}: {key}")
    return print(f"{len(found)} refusals came too often." if found else "No refusal came too often.")


def clean():
    """Remove the output of the kit's own programs that ended long ago, sooner where the disk is nearly full. Nothing else is touched, and nothing of a program that still runs."""
    folder = ROOT / ".programs"
    if not folder.is_dir():
        return
    disk = shutil.disk_usage(ROOT)
    days = URGENT_DAYS if disk.used / max(1, disk.total) >= FULL else KEEP_DAYS
    for log in folder.glob("*.log"):
        if not (folder / f"{log.stem}.json").exists() and time.time() - log.stat().st_mtime > days * 86400:
            log.unlink()


def duties(role):
    found = often() if role == HUB else []
    return [f"trouble: {found[0][0]} times {', '.join(found[0][1])} got the same refusal ({found[0][2]}). Look at one case and change what leads there: the card, a skill, a setting; or tell whoever keeps the kit. Then: "
            f"team.py trouble {HUB} --settled 1 --reason \"<what was changed>\""] if found else []


on("refused", count)
on("saving", share)
on("duties", duties)
