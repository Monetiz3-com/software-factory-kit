"""What lives on this computer only and is never saved: the mark of the dashboard this computer published last (.published), and the commands whose records are not
shared yet (.unsaved), from which a save that lost against another agent is made again. This module alone writes them."""
from team_core import HUB, MADE, ROOT, UNDO, WROTE, Refused, emit, journal, put, typed
from team_undo import cut_off, replace
import atexit
import os
import subprocess


def cycle_marks():
    """The marks of the last cycles of this chat: [[mark, time, turn]]. Local, never saved."""
    path = ROOT / ".cycle-marks"
    return [l.split() for l in (path.read_text().splitlines() if path.exists() else []) if len(l.split()) == 3]


def save_cycle_marks(marks):
    put(".cycle-marks", "".join(" ".join(m) + "\n" for m in marks))


def still_named():
    """The last closing after which this chat was told that the project stands still. Local, never saved."""
    path = ROOT / ".still-named"
    return path.read_text() if path.exists() else None


def save_still(key):
    put(".still-named", key)


def cmd_turn_text(a):
    """Asked by the hook at the start of a turn, with the text of the turn on standard input: it prints the whole text; or one
    line when this chat was shown exactly this text at the start of its last turn and that turn came to its end; or, when a part of it changed, that part. What the
    lines call aged (times, ages, free space) does not count, everything else does. .brief-shown holds the fingerprint of the
    text shown now and how many messages of each type the role had then; --ended, asked by the hook at the end of a turn,
    makes it the mark .brief-mark. After a turn that was broken off there is no such mark, so the whole text comes again. The
    hooks of a new or shortened chat remove both."""
    import hashlib
    import re
    import sys
    from collections import Counter
    from team_core import records
    shown, path = ROOT / ".brief-shown", ROOT / ".brief-mark"
    if a.ended:
        if shown.exists():
            shown.replace(path)
        return
    text = sys.stdin.read()
    bare = lambda one: hashlib.sha256(re.sub("\x0e[^\x0e\x0f\n]*\x0f", "", one).encode()).hexdigest()[:16]
    digest, lines = bare(text), text.splitlines()
    have = Counter(m["type"] for m in records("message") if m["to"] == a.role)   # counted, because a record can arrive later than one that is newer
    was = [] if shown.exists() or not path.exists() else path.read_text().split()
    put(shown.name, " ".join([digest] + [f"{kind}={n}" for kind, n in sorted(have.items())] + [f"line:{bare(one)}" for one in lines]) + "\n")
    before = {w[5:] for w in was if w.startswith("line:")}
    if digest not in was[:1] and not before:   # the first text of this chat, or one after a turn that was broken off
        return print(re.sub("[\x0e\x0f]", "", text), end="")
    new = have - Counter({kind: int(n) for kind, _, n in (w.partition("=") for w in was if "=" in w)})
    total = sum(new.values())
    said = f"{total} new record{'' if total == 1 else 's'} since" + (": " + ", ".join(f"{n} {kind}" for kind, n in sorted(new.items())) if new else "") + f" (team.py inbox {a.role})"
    if digest in was[:1]:
        return print(f"BRIEF as before; {said}")
    fresh = [bare(one) not in before for one in lines]
    for i, one in enumerate(lines):   # a line that belongs to the one above it comes with that one
        if one.startswith("  ") and fresh[i]:
            head = next((j for j in range(i, -1, -1) if not lines[j].startswith("  ")), i)
            fresh[head] = True
    gone = len(before - {bare(one) for one in lines})
    print(f"BRIEF: what is new or changed since your last turn; {said}. The other {fresh.count(False)} lines are as before"
          + (f", and {gone} of before do not hold any more" if gone else "") + f" (all of it: team.py brief {a.role})")
    print("\n".join(re.sub("[\x0e\x0f]", "", one) for one, yes in zip(lines, fresh) if yes))


# --- the commands since the last shared save (.unsaved): one JSON line each, readable by this user only ---
FILES = ("body_file", "source", "details", "table")          # the arguments that name a file: its text is kept, the file may be gone
SAME = ("task", "to", "type", "id", "name", "key", "agent", "file")   # what a command is about, beside its name and its role
DECIDED = ("held_by", "step", "status", "blocked", "reviewer")   # the fields of a card that a hand-over, a verdict or a decision sets
KEPT = {"program", "words", "files", "cwd", "about", "made", "wrote", "state"}
DAMAGED = ("NOTE the list of the commands that are not shared yet (.unsaved) was damaged and a command in it cannot be read. The others are kept, the damaged list is in .unsaved-damaged. "
           "Its records are still here: save as always. After sync.sh <role> --remake, compare with team.py history <task> and repeat the command that is missing.")
TOOL = ("check", "unsaved")                         # their records follow from the state or name this log: never repeated


def read_log(log):
    """The commands of the log, and the lines of it that cannot be read (a full disk, a computer that went down)."""
    import json
    entries, bad = [], []
    for line in log.read_bytes().decode("utf-8", "surrogateescape").split("\n") if log.exists() else []:
        try:
            entry = json.loads(line) if line.strip() else None
        except ValueError:
            bad.append(line)
            continue
        if isinstance(entry, dict) and KEPT <= set(entry):
            entries.append(entry)
        elif entry is not None:
            bad.append(line)
    return entries, bad


def log_change(change=None):
    """Read the log, and write what `change` makes of it. One command at a time holds the file."""
    import fcntl
    import json
    if change is None and not (ROOT / ".unsaved").exists():
        return []
    log = ROOT / ".unsaved"
    with os.fdopen(os.open(str(ROOT / ".unsaved-lock"), os.O_RDWR | os.O_CREAT, 0o600), "r+") as lock:   # a file of its own: the log itself is replaced whole
        fcntl.flock(lock, fcntl.LOCK_EX)
        entries, bad = read_log(log)
        if bad:   # what can be read goes on, and the damaged file is kept beside it: so this is said once
            replace(str(ROOT / ".unsaved-damaged"), log.read_bytes(), 0o600)
            print(DAMAGED)
        if change is not None or bad:
            entries = change(entries) if change else entries
            replace(str(log), "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries).encode("utf-8", "surrogateescape"), 0o600)
    return entries


def about_of(args, program="team.py"):
    """What a command is about: its name, its role, and the things it names."""
    return [args.command if program == "team.py" else program, getattr(args, "role", None)] + [str(getattr(args, k, None)) for k in SAME]


def begin(args, words, program="team.py"):
    """Before a command: what an earlier one of this folder left half done is taken back and stands in the log as refused, so the
    brief and every save say to repeat it. From here on what this command writes is taken back too, unless it ends well."""
    if (ROOT / ".undo").is_dir():
        found = [e for e in cut_off(str(ROOT), {e.get("run") for e in log_change()}) if e["about"][0] not in ("after-join", *TOOL)]
        if found:
            log_change(lambda old: old + [{**e, "files": {}, "made": [], "wrote": [], "state": "refused", "why": "it was cut off half way (stopped, or the computer went down), and what it had written was taken back"} for e in found])
    atexit.register(UNDO.back)   # however this program ends without keep_command: all of its records go, so that none is half of a move
    UNDO.on, UNDO.about = True, {"program": program, "words": words, "about": about_of(args, program), "cwd": os.getcwd()}


def keep_command(args, words, program="team.py"):
    """A command ended well: when it wrote records they are not shared yet, so its words, the text of its files and the
    ids it made are kept until a save shares them. It takes the place of a refused one that was about the same thing."""
    if not WROTE or getattr(args, "command", "") == "after-join":   # the save makes those anew on the state of its moment
        return UNDO.done()
    from pathlib import Path
    about = UNDO.about["about"]   # as it was before the command: one may change its own arguments
    files = {p: Path(p).read_text(encoding="utf-8", errors="replace") for p in (getattr(args, k, None) for k in FILES) if p and Path(p).is_file()}
    entry = {"program": program, "words": words, "files": files, "cwd": os.getcwd(), "about": about, "made": MADE, "wrote": sorted(set(WROTE)), "state": "done", "run": UNDO.name,
             "sets": {k: getattr(args, k) for k in DECIDED if getattr(args, k, None) is not None} if about[0] == "card" else {}}
    log_change(lambda old: [e for e in old if not (e["state"] == "refused" and e["about"] == about)] + [entry])
    UNDO.done()   # from here on the command stands


def command_text(entry, most=200):
    text = " ".join(typed(w) for w in entry["words"])
    text = " ".join(f"{entry['program']} {text}".split())
    return text if len(text) <= most else text[:most] + "..."


def not_saved():
    """One line for each command whose records are not in the shared state, because the state another agent saved first refuses it."""
    left = [e for e in log_change() if e["state"] == "refused"]
    return [f"NOT SAVED {n}: {command_text(e)}: {e['why']}. Repeat it in a form that is allowed now, or drop it: "
            f"team.py unsaved {e['about'][1]} --drop {n} --reason \"...\"" for n, e in enumerate(left, 1)]


def cmd_unsaved(a):
    """The commands whose records are not shared: the refused ones by number. --drop <n> gives one up, with the reason."""
    if a.saved is not None:   # asked by the save: the first lines of the log are shared now; a command that came later stays
        log_change(lambda old: [e for i, e in enumerate(old) if i >= a.saved or e["state"] != "done"])
        if a.board:
            emit("board")
        return
    if a.drop is None:
        for line in not_saved():
            print(line)
        return print(f"{sum(e['state'] != 'refused' for e in log_change())} commands wait for the next save.")
    left = [e for e in log_change() if e["state"] == "refused"]
    if not 1 <= a.drop <= len(left):
        raise Refused(f"There is no refused command {a.drop}: team.py unsaved {a.role} lists them")
    if not (a.reason or "").strip():
        raise Refused("Say why the records of this command are given up: --reason \"...\"")
    gone = left[a.drop - 1]
    log_change(lambda old: [e for e in old if e != gone])
    journal(a.role, "dropped", command=command_text(gone, 400), reason=a.reason)
    print(f"Dropped: {command_text(gone)}")


def again(entry, ids):
    """Run one command of the log once more, through the same tool and its rules, with the ids of today. Returns why it was refused, or ''."""
    import re
    import sys
    import tempfile
    from pathlib import Path
    new = (lambda text: re.sub(r"(?<![\w-])(?:" + "|".join(map(re.escape, ids)) + r")(?![\w-])", lambda m: ids[m.group(0)], text)) if ids else str
    with tempfile.TemporaryDirectory() as folder:
        words = [new(w) for w in entry["words"]]
        for n, (path, text) in enumerate(entry["files"].items()):
            kept = Path(folder) / f"{n}-{Path(path).name}"
            with os.fdopen(os.open(str(kept), os.O_WRONLY | os.O_CREAT, 0o600), "w", encoding="utf-8") as f:
                f.write(new(text))
            words = [str(kept) if w == path else w[:-len(path)] + str(kept) if w.startswith("--") and w.endswith("=" + path) else w for w in words]
        done = subprocess.run([sys.executable, str(ROOT / "team.py"), *words], cwd=entry["cwd"] if os.path.isdir(entry["cwd"]) else str(ROOT),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, stdin=subprocess.DEVNULL)
    if done.returncode in (0, 3):   # 3: the command wrote its records and says that something is owed
        return ""
    lines = [x for x in done.stdout.splitlines() if x.strip()] or [f"exit code {done.returncode}"]
    return shorten(next((x for x in lines if x.startswith("REFUSED")), lines[-1]).replace("REFUSED ", "", 1).rstrip(". "), 600)


def new_ids(old, new):
    """{id of before: id of today}: the first of its kind (record, type, receiver, task) for the first, the second for the second."""
    places = {}
    for kind, one in new:
        places.setdefault(kind, []).append(one)
    pairs = [(one, places[kind].pop(0)) for kind, one in old if places.get(kind)]
    return {was: now_is for was, now_is in pairs if was != now_is}


def strays(kept, written):
    """The records of the kept commit that the state does not hold now and that no command of the log wrote."""
    git = lambda *args: set(subprocess.run(["git", "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames", *args], cwd=ROOT, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, universal_newlines=True).stdout.splitlines())
    return sorted(p for p in (git(f"origin/team-state...{kept}") & git(kept)) - written - {"BOARD.md", "board.json", "DASHBOARD.html"} if not p.startswith(("turns/", "wakes/")))


def undoes(entry, base):
    """Why a command that is run again would undo what another agent recorded meanwhile: a field of a card that a hand-over, a
    verdict or a decision sets, or the text a point was verified on. The table of moves cannot know that: it sees one legal change after another."""
    import json
    if not base or entry["program"] != "team.py" or entry["about"][0] not in ("card", "verify"):
        return ""
    command, task, point = entry["about"][0], entry["about"][2], entry["about"][5]
    path = f"{'tasks' if command == 'card' else 'acceptance'}/{task}.json"

    def shown(commit):
        out = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
        return json.loads(out.stdout) if out.returncode == 0 else {}
    was, theirs = shown(base), shown("HEAD")   # HEAD is the state of the others: nothing made again is committed yet
    if command == "verify":
        one, two = [next((c.get("text") for c in r.get("criteria", []) if c["id"] == point), None) for r in (was, theirs)]
        return "" if one == two else f"the text of point {point} of task {task} was changed by another agent meanwhile. Read it (team.py history {task}), then verify it again"
    for key, value in (entry.get("sets") or {}).items():
        if was.get(key) != theirs.get(key) and theirs.get(key) != value:
            return (f"{key} of task {task} was set by another agent to '{theirs.get(key)}' meanwhile (it was '{was.get(key)}'), and this command would undo that. "
                    "Look at the card, then decide again")
    return ""


def cmd_replay(a):
    """Asked by a save that lost: the state of the others is here, so every command since the last shared save runs again
    in its order, by the rules of that state. A refused one is named and stays in the log. --kept: the commit of before."""
    # a run again that was stopped begins anew: what it had made again already stands behind the rest in the log, and goes first
    log = log_change(lambda old: [dict(e, state="pending") if e["state"] == "done" else e for e in sorted(old, key=lambda e: e["state"] == "pending")])
    ids, count, refused, written = {}, 0, [], {p for e in log for p in e["wrote"]}
    git = lambda *args: subprocess.run(["git", *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout.split()
    kept = [a.kept] if a.kept else git("for-each-ref", "--format=%(refname)", "refs/kit/kept")[-1:]   # none named: a run again that was stopped half way goes on
    base = (git("merge-base", kept[0], "HEAD") or [""])[0] if kept else ""   # the last state both sides knew
    for entry in [e for e in log if e["state"] == "pending"]:
        why, last = "", log_change()[-1]
        if entry["program"] != "team.py":
            why = f"{entry['program']} is not repeated by the tool: run it again yourself"
        elif entry["about"][0] not in TOOL:
            if entry["about"][0] == "prove" and kept:   # its runs were made, so its records are taken over: a test is not run again because another role saved first
                entry_now = {**entry, "words": ["prove", *entry["about"][1:3], "--kept", kept[0], *[p for p in entry["wrote"] if p.startswith("proofs/")]]}
            else:
                entry_now = entry
            why = undoes(entry, base) or again(entry_now, ids)
            now_last = log_change()[-1]
            if not why:
                count += 1
                ids.update(new_ids(entry["made"], now_last["made"] if now_last != last else []))
        if why:
            refused.append(f"{command_text(entry)}: {why}")
        log_change(lambda old: [dict(e, state="refused", why=why) if e == entry else e for e in old if why or e != entry])
    lost = strays(a.kept, written) if a.kept else []
    if "README.md" in lost and not subprocess.run(["git", "checkout", "-q", a.kept, "--", "README.md"], cwd=ROOT, stderr=subprocess.DEVNULL).returncode:
        lost.remove("README.md")   # the text of the kit itself on this branch: no record, and an upgrade wrote it
    if lost:   # changed by hand, or by a tool that keeps no log: nothing can repeat it, so it is named
        why = f"written by no command of the log, so the tool cannot repeat it. Its text: git -C ../state show {a.kept}:<file>"
        log_change(lambda old: old + [{"program": "files", "words": lost, "files": {}, "cwd": "", "about": ["files", a.role], "made": [], "wrote": [], "state": "refused", "why": why}])
        refused.append(f"files {' '.join(lost)}: {why}")
    print(f"REPLAYED {count}, REFUSED {len(refused)}" + (": " + "; ".join(refused) if refused else "."))


PUBLISH = ("publish has two settings: publish.command (a shell command; it gets the path of DASHBOARD.html as its last argument and as $KIT_PAGE) "
           "and publish.url (the address people open)")


def publish_check(parts, value):
    """The check of a value of the group publish: a command the never list refuses, or one that holds a key, is not set."""
    import re
    from team_settings import NEVER, settings
    if len(parts) != 2 or parts[1] not in ("command", "url") or not isinstance(value, str):
        raise Refused(PUBLISH)
    if parts[1] == "command":
        hit = next((p for p in settings().get("never", NEVER) if re.search(p, value)), "")
        if hit:
            raise Refused(f"publish.command matches the never list of the team ({hit}): no role runs such a command, so the save does not either. If the owner wants the page there, the owner copies it")
        from team_project import SECRET_TEXT
        if SECRET_TEXT.search(value):
            raise Refused("publish.command looks like it holds a key or a password. Nothing was written. The owner keeps the secret in the environment of the computer, and the command reads it there")


def publish_lines():
    from team_settings import settings
    cfg = settings().get("publish") or {}
    return [f"  publish.command = {cfg.get('command') or 'not set'}", f"  publish.url = {cfg.get('url') or 'not set'}", "  " + PUBLISH,
            "  A hosted page may cost money: the owner sets the command, and that is the owner's word on it."]


def dashboard_line():
    """Where people open the health page, for the coordinator's brief and the doctor."""
    from team_settings import settings
    cfg = settings().get("publish") or {}
    return f"DASHBOARD: {cfg['url']}" if cfg.get("url") else "DASHBOARD: not published; set publish.command and publish.url, or send ../state/DASHBOARD.html to the owner"


def publish_owed():
    """Why the page that people open is older than the records, or "": the last send from this folder failed, or the page has changed for more than ten minutes and
    was not sent. A send of another role from its own folder is not seen here; one more send of the same page costs nothing."""
    import re
    from team_settings import settings
    from team_speed import minutes
    page, done, failed = ROOT / "DASHBOARD.html", ROOT / ".published", ROOT / ".not-published"
    if not (settings().get("publish") or {}).get("command") or not page.exists():
        return ""
    text = page.read_bytes()
    if done.exists() and done.read_text().strip() == page_mark(text):
        return ""
    when = re.search(rb"<!-- lines \w+ at ([^>]*) -->\s*$", text)
    why = failed.read_text().strip() if failed.exists() else ""
    if not why and (not when or minutes(when[1].decode()) < 10):
        return ""
    return ("the health page that people open is older than the records: " + (f"its last send failed ({why})" if why else "it changed and was not sent from here")
            + f". Send it: team.py publish {HUB}. When the command cannot work, change it (team.py setting {HUB} --key publish.command --value \"<command>\") or take it away (--value \"\")")


def page_mark(content):
    import hashlib
    return hashlib.sha256(content).hexdigest()[:16]


def cmd_publish(a):
    """Asked by the save after "State saved.": when the page changed since this computer published it, run the owner's
    command on it. It prints PUBLISHED <url> or NOT PUBLISHED: <why>, and never stops a save."""
    from team_settings import settings
    cfg = settings().get("publish") or {}
    page = ROOT / "DASHBOARD.html"
    done = ROOT / ".published"
    if not cfg.get("command") or not page.exists():
        return
    mark = page_mark(page.read_bytes())   # the page is rewritten only when a record it shows changed
    if done.exists() and done.read_text().strip() == mark:
        return
    try:
        got = subprocess.run(["bash", "-c", cfg["command"] + ' "$1"', "publish", str(page)], capture_output=True, text=True, timeout=120,
                             env={**os.environ, "KIT_PAGE": str(page)}, stdin=subprocess.DEVNULL)
        why = "" if got.returncode == 0 else ((got.stderr or got.stdout).strip().splitlines() or [f"the command ended with exit code {got.returncode}"])[0]
    except (OSError, subprocess.TimeoutExpired) as error:
        why = f"the command did not end in 120 seconds, or could not start ({type(error).__name__})"
    if why:
        put(".not-published", shorten(why, 200) + "\n")
        print(f"NOT PUBLISHED: {shorten(why, 200)}")
        return
    if (ROOT / ".not-published").exists():
        (ROOT / ".not-published").unlink()
    put(".published", mark + "\n")
    print(f"PUBLISHED {cfg.get('url') or '(no address is set: team.py setting coordinator --key publish.url --value <address>)'}")


from team_settings import GROUPS  # noqa: E402
from team_short import shorten
GROUPS["publish"] = (publish_check, publish_lines)
