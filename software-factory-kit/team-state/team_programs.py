"""The programs a role started in the background with run-bg (.programs/, on this computer only): found again with all they
started themselves, counted, and stopped before the report."""
from pathlib import Path
import contextlib
import hashlib
import os
import signal
import subprocess
import time

from team_core import ROOT, Refused, dump, emit, load, now


def born(pid):
    """What tells this program from a later one with the same number: when it began. "" when none runs under it: one that ended
    and that nobody collected yet (state Z) runs no more."""
    stat = Path(f"/proc/{pid}/stat")
    if Path("/proc/self/stat").exists():
        try:
            state, *rest = stat.read_text().rpartition(")")[2].split()
        except OSError:   # there is no such program
            state, rest = "Z", []
        return "" if state in "ZX" else rest[18]
    said = subprocess.run(["ps", "-o", "stat=,lstart=", "-p", str(pid)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout.split(None, 1)
    return "" if len(said) < 2 or said[0].startswith("Z") else said[1].strip()


def group_of(mark):
    """The programs of one start that still run (in_group). None is said only after a second look: a program that starts another and ends while
    the list is read hides both, and a mark that is taken away for that leaves a program nobody finds again."""
    return in_group(mark) or in_group(mark)


def in_group(mark):
    """The programs of one start that still run: the first one and all it started, which share its group. The first may have
    ended long ago. A number is given to another program only when its group is empty, so a first program with another birth is
    a stranger's; where the first is gone, a program of the group counts when it carries the word of this start."""
    first, found = mark["pid"], []
    if Path("/proc/self/stat").exists():
        for p in Path("/proc").iterdir():
            try:
                state, _, group = (p / "stat").read_text().rpartition(")")[2].split()[:3] if p.name.isdigit() else ("Z", 0, 0)
            except OSError:   # it ended while this was read
                continue
            if state not in "ZX" and int(group) == first:
                found.append(int(p.name))
    else:
        said = subprocess.run(["ps", "-axo", "pid=,pgid=,stat="], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout
        found = [int(pid) for pid, group, state in (x.split()[:3] for x in said.splitlines() if len(x.split()) >= 3) if int(group) == first and state[0] != "Z"]
    since = born(first)
    if since:
        return found if mark.get("born", since) == since else []
    return [pid for pid in found if carries(pid, mark.get("word"))]


def carries(pid, word):
    """True when this program was started with this word in its surroundings (KIT_RUN); a computer that does not tell is believed."""
    path = Path(f"/proc/{pid}/environ")
    try:
        return bool(word) and f"KIT_RUN={word}".encode() in path.read_bytes().split(b"\0") if path.parent.exists() else not Path("/proc/self").exists()
    except OSError:
        return False


def marks(role=None):
    """What was started through run-bg on this computer and still runs, with everything it started itself: (mark, minutes)."""
    folder, out = ROOT / ".programs", []
    for p in sorted(folder.glob("*.json")) if folder.exists() else []:
        mark = load(p)
        if not mark.get("pid") or not group_of(mark):   # every program of it has ended, or the number is another one's now: the mark goes, which is what the mark is for
            p.unlink()
            continue
        if role in (None, mark.get("role")):
            out.append((mark, max(0, int((time.time() - mark.get("started", time.time())) // 60))))
    return out


def allowed(minutes):
    """The minutes a job may name: a whole number, at most ten hours."""
    if not str(minutes).isdigit() or not 1 <= int(minutes) <= 600:
        raise Refused(f"--minutes says how long the job takes, 1 to 600; '{str(minutes)[:20]}' is not that. A server that runs until you stop it has no --minutes")
    return int(minutes)


def computer():
    """A mark of this computer since it was started: the number of a program says something only here."""
    parts = [os.uname().nodename]
    with contextlib.suppress(OSError):
        parts += [Path("/proc/sys/kernel/random/boot_id").read_text(), os.readlink("/proc/self/ns/pid")]
    return hashlib.sha256("".join(parts).encode()).hexdigest()[:12]


def job_of(role):
    """The job this role waits for: of its programs that run and named their time, the one whose double time is over first. None without one."""
    jobs = [{"what": mark["command"][:80], "at": mark["time"], "minutes": mark["minutes"], "end": mark["started"] + 120 * mark["minutes"], "computer": computer(),
             "pid": mark["pid"], "born": mark.get("born"), "word": mark.get("word")} for mark, _ in marks(role) if mark.get("minutes")]
    return min(jobs, key=lambda job: job["end"]) if jobs else None


def cmd_run_bg(a):
    """Start a long program in the background and keep a mark of it, so it can be found and stopped later."""
    words = list(a.words or [])
    while words[:1] in (["--cwd"], ["--minutes"]):   # everything after the role arrives as one list
        setattr(a, words[0][2:], words[1] if words[1:] else "")
        words = words[2:]
    a.words = words[words[:1] == ["--"]:]
    if not a.words:
        raise Refused("Name the program: team.py run-bg <role> [--minutes <how long it takes>] -- <command and its arguments>")
    job = {} if a.minutes is None else {"minutes": allowed(a.minutes)}
    (ROOT / ".programs").mkdir(exist_ok=True)
    word = f"{int(time.time())}-{os.urandom(4).hex()}"   # of this start alone: its log and its programs carry it
    log = ROOT / ".programs" / f"{word}.log"
    with open(log, "x") as out:
        p = subprocess.Popen(a.words, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True, cwd=a.cwd or os.getcwd(), env={**os.environ, "KIT_RUN": word})
    dump(f".programs/{word}.json", {"pid": p.pid, "word": word, "role": a.role, "command": " ".join(a.words)[:200], "started": time.time(), "born": born(p.pid), "time": now(), "log": str(log), **job})
    if job:
        emit("job", a.role)
    print(f"Started in the background as program {p.pid}; its output goes to {log}. " + (f"It is a job of {job['minutes']} minutes: until twice that time you count as waiting for it, then you are woken. " if job else "") + f"Stop it, with all it started, before the report: team.py programs {a.role} --stop-mine. "
          "A program that leaves the group of its starter (a service, setsid) is not known here: stop that one yourself")


def end_group(mark):
    """Ask every program of one start to end, wait five seconds, then end them; what still runs after that is given back."""
    for word, waits in ((signal.SIGTERM, 50), (signal.SIGKILL, 20)):
        left = group_of(mark)
        if not left:
            break
        try:
            os.killpg(mark["pid"], word)
        except ProcessLookupError:
            pass
        for _ in range(waits):
            if not group_of(mark):
                return []
            time.sleep(0.1)
    return group_of(mark)


def cmd_programs(a):
    """The programs this role started with run-bg that still run; --stop-mine stops them with all they started, and only them."""
    mine, stopped = marks(a.role), 0
    for mark, age in mine:
        if a.stop_mine:
            try:
                left, why = end_group(mark), "they do not end"
            except OSError as fault:
                left, why = group_of(mark), fault.strerror or str(fault)
            if left:
                print(f"NOT STOPPED program {mark['pid']} of {a.role} ({why}: {', '.join(map(str, left))}): {mark['command']}. Its mark stays; stop it by hand")
                continue
            for name in (mark.get("word"), mark["pid"]):   # an earlier version named the mark by the number
                if name and (ROOT / f".programs/{name}.json").exists():
                    (ROOT / f".programs/{name}.json").unlink()
            stopped += 1
            print(f"STOPPED program {mark['pid']} of {a.role}: {mark['command']}")
        else:
            first = "" if born(mark["pid"]) else f" (it ended; {len(group_of(mark))} it started run on)"
            print(f"RUNNING program {mark['pid']} of {a.role}, {age} minutes: {mark['command']}{first}")
        if a.minutes is not None and mark.get("minutes") and not a.stop_mine:   # it needs so many minutes more
            dump(f".programs/{mark['word']}.json", {**mark, "minutes": allowed(a.minutes) + age})
    emit("job", a.role)
    others = [m for m, _ in marks() if m.get("role") != a.role]
    print(f"{stopped if a.stop_mine else len(mine)} programs of {a.role} " + ("stopped." if a.stop_mine else "run.") + (f" {len(others)} of other roles run; only the role that started one stops it." if others else ""))


def program_note(role=None, over=0):
    old = [(m, age) for m, age in marks(role) if age >= over]
    return (f"{len(old)} programs started with run-bg still run, the oldest for {max(age for _, age in old)} minutes "
            f"({old[0][0]['command'][:60]}): team.py programs <role> --stop-mine") if old else ""


class Stopped(BaseException):
    """The command was asked to end (Ctrl-C, a closed terminal, kill)."""


class Stop:
    """While `held` is set, a request to end waits; else it is raised at once. So no copy is made or taken away by half."""
    def __enter__(self):   # a run that was started to outlive its terminal (nohup) stays one
        self.held, self.came = True, False
        self.old = {one: signal.signal(one, self.take) for one in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if signal.getsignal(one) != signal.SIG_IGN}

    def __exit__(self, *_):
        for one, before in self.old.items():
            signal.signal(one, before)

    def take(self, *_):
        self.came, held, self.held = True, self.held, True
        if not held:
            raise Stopped()

    def let(self):
        self.held = False
        if self.came:
            self.take()


STOP = Stop()


def asks(group, word):
    """Send a signal to a group of programs. False when none of it runs any more."""
    with contextlib.suppress(ProcessLookupError, PermissionError):   # the second: macOS says so when only ended programs are left in it
        os.killpg(group, word)
        return True
    return False


def session_of(pid):
    with contextlib.suppress(ProcessLookupError):   # it ended just now
        return os.getsid(pid)
    return 0


INDEXERS = ("mds", "mds_stores", "mdworker", "mdworker_shared", "fseventsd", "updatedb", "tracker-miner-fs", "tracker-miner-fs-3", "tracker-extract-3", "localsearch-3", "baloo_file", "baloo_file_extractor")


def indexes(pid):
    """Is this the search program of the computer, which looks into every new folder and leaves by itself? Nobody has to stop it."""
    try:
        said = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5, universal_newlines=True).stdout
    except (OSError, subprocess.TimeoutExpired) as why:
        return print(f"NOTE ps gave no answer ({type(why).__name__})")
    return said.strip().rsplit("/", 1)[-1] in INDEXERS
