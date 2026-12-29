"""The queue of this computer, as the tool reads it (gate.sh keeps it): who runs, who waits, how much of the hour it was in use, and how many heavy runs at once this computer can carry.
Nothing here writes a record; checks.sh asks here for the numbers of the settings, at its start and again while a run waits."""
import os
import subprocess
import sys
import time
from statistics import median

from team_checks import checks_of
from team_core import HUB, ROOT, aged
from team_fresh import SHARED, git
from team_settings import CHECK_SECONDS, numbers, settings


def computer():
    """(processors, memory in GB, the load of the last minute) of this computer; 0 for what it does not tell. KIT_GATE_PROCS, KIT_MEMORY_GB and KIT_CHECKS_LOAD stand in for them in a test."""
    count = int(os.environ.get("KIT_GATE_PROCS") or os.cpu_count() or 0)
    names = getattr(os, "sysconf_names", {})
    memory = float(os.environ.get("KIT_MEMORY_GB") or (os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30 if "SC_PHYS_PAGES" in names and "SC_PAGE_SIZE" in names else 0))
    load = os.environ.get("KIT_CHECKS_LOAD") or (os.getloadavg()[0] if hasattr(os, "getloadavg") else 0)
    return count, memory, float(load)


def carries():
    """How many heavy runs at once this computer can carry: six processors and six GB of memory for each, never less than one."""
    count, memory, _ = computer()
    return max(1, min(count // 6, int(memory // 6) if memory else count // 6))


def suggestion():
    """One line when the settings name no number and this computer carries more than the one heavy run at a time that then counts; else ""."""
    if (settings().get("checks") or {}).get("parallel") or carries() < 2:
        return ""
    count, memory, _ = computer()
    return f"QUEUE: one heavy run at a time is allowed, and this computer ({count} processors, {memory:.0f} GB) carries {carries()}: team.py setting {HUB} --key checks.parallel --value {carries()}"


def room_line(rows):
    """Runs wait although the computer has room: say it to the coordinator, with the command."""
    waits = [r for r in rows if r[0] == "wait" and r[1] in ("heavy", "data") and r[4] >= 300]
    count, _, load = computer()
    if not waits or not count or load > count / 2:
        return []
    key = "checks.parallel" if any(r[1] == "heavy" for r in waits) else "checks.database_parallel"
    now = (settings().get("checks") or {}).get(key.split(".")[1]) or 1
    return [f"QUEUE: {len(waits)} heavy run(s) wait, the longest for {aged(max(r[4] for r in waits) // 60)} min, and the computer has room (load {load:g} of {count} processors): team.py setting {HUB} --key {key} --value {now + 1}, then save. The runs that wait read it by themselves"]


def queue_state():
    """What the gate of this computer knows of the runs on it: [(place or wait, class, role, what, seconds)]. The gate alone reads its folder."""
    gate = ROOT / "checks.sh"
    if not gate.exists():
        return []
    try:
        got = subprocess.run(["bash", str(gate), "queue", "--lines"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as why:
        print(f"NOTE who has a place in the queue of this computer cannot be read ({type(why).__name__}): ../state/checks.sh queue")
        return []
    rows = [line.split("|") for line in got.stdout.splitlines() if line.count("|") == 4]
    return [(*r[:4], int(r[4])) for r in rows]


def queue_lines():
    """One line for a run that has its place for more than twice as long as such a run usually takes (the median of the recorded
    runs of that command; where there is none, the time limit). Silent otherwise."""
    rows, out = queue_state(), []
    waits = sum(r[0] == "wait" for r in rows)
    for kind, _, role, what, seconds in rows:
        if kind != "place":
            continue
        took = [r["minutes"] * 60 for r in checks_of() if r.get("command") == what and r["result"] != "void" and r.get("minutes")]
        usual = median(took) if took else (settings().get("checks") or {}).get("time_limit_seconds", CHECK_SECONDS)
        if seconds > 2 * usual:
            out.append(f"QUEUE: {role} has the place for {aged(seconds // 60)} min ({what}), usual {max(1, round(usual / 60))}; {waits} wait. Look at that run: it may hang. ../state/checks.sh queue shows all")
    return out + room_line(rows)


def queue_used(minutes=60):
    """How many of the last minutes the queue was in use, from the records of the full runs: a run recorded for several tasks counts
    once, and runs side by side count as one. The number of the busiest computer. (minutes, its name)"""
    end, spans = time.time(), {}
    for r in checks_of():
        if r.get("command") != "quick" and r.get("minutes") and r.get("at", 0) > end - minutes * 60:
            spans.setdefault(r.get("host") or "", {})[r.get("run") or r["at"]] = (max(r["at"] - r["minutes"] * 60, end - minutes * 60), r["at"])
    best = (0, "")
    for host, runs in spans.items():
        used, till = 0, 0
        for start, stop in sorted(runs.values()):
            used, till = used + max(0, stop - max(start, till)), max(till, stop)
        best = max(best, (round(used / 60), host))
    return best


def used_line():
    """The use of the queue for the cycle and the page; "" where no full run was recorded in the last hour."""
    used, host = queue_used()
    return "" if not used else (f"QUEUE used {aged(used)} of the last 60 minutes" + (f" on {host}" if host else "")
                                + (": more work in progress brings nothing until this falls" if used >= 50 else ""))


def shared_settings():
    """The text of the settings in the shared copy when another folder changed them since this one saved, else ""."""
    if not (ROOT / ".git").exists() or not git("remote", "get-url", "origin") or git("fetch", "-q", "origin", f"+refs/heads/team-state:{SHARED}") is None:
        return ""
    shared = git("show", f"{SHARED}:config.json")
    return shared if shared and shared != git("show", "HEAD:config.json") else ""


if __name__ == "__main__":   # asked by checks.sh while a run waits: numbers <config.json> [own]
    print(numbers(sys.argv[2], shared_settings() if sys.argv[3:] == ["own"] else ""))
