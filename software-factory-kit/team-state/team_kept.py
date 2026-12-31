"""What this computer has read already. A command asks for thousands of record files, and to open a file is what costs the time, most of all on a computer
that looks at each file it opens. So the records of a folder are kept in one file of this computer (.kept/<folder>), each with the mark of the file it came
from (its number, time and size); a file whose mark is the same is not opened again. It is never the truth: a mark that differs, a file cut off, another
version of the tool or of python, and the record is read from its own file. The check of a save does not use it.
Also the trial of a command (--dry-run): a folder beside this one with a second name for each record, where messages and their receipts are read from here."""
import atexit
import contextlib
import marshal
import os
import sys
import time
import zlib

from team_undo import replace

ONCE = ("messages", "acks")   # written once and never changed: most of all files. A trial reads them where they are
FRESH = 2_000_000_000   # a file that is younger may change once more within the same tick of the clock: it is read again next time
LEAST = 40   # so many new ones make it worth to write the file again
MANY = 1000   # so many of the facts that never change are kept
LINKED = (".json", ".py", ".pyc", ".sh")   # replaced whole or not at all
LEFT_OUT = (".git", ".trials", ".cycle-marks", ".still-named", ".unsaved", ".copies", ".undo", ".kept", "kit-guide")


class Kept:
    def __init__(self, root):
        self.root, self.on, self.seen, self.have, self.new = str(root), True, {}, {}, {}   # seen: what this command read, of any folder
        self.tasks, self.lists, self.asked, self.wrote = {}, {}, {}, 0
        self.written = {}
        under = f"{self.root}/.under"
        self.under = open(under, encoding="utf-8").read() if os.path.exists(under) else ""   # this folder is a trial: the real one

    def head(self):
        about = os.stat(f"{self.root}/team_core.py")
        return f"{sys.version}|{marshal.version}|{about.st_mtime_ns}|{about.st_size}"

    def folder(self, name):
        """{file: (mark, record)} of one folder, as an earlier command left it."""
        if name not in self.have:
            self.have[name], home = {}, self.under or self.root
            with contextlib.suppress(OSError, ValueError, EOFError, TypeError):   # none yet, or one that was cut off: the records are read from their files
                with open(f"{home}/.kept/{name}", "rb") as f:
                    head, whole, body = marshal.load(f)
                if head == self.head() and zlib.crc32(body) == whole:
                    self.have[name] = marshal.loads(body)
        return self.have[name]

    def split(self, path):
        folder, _, name = path[len(self.root) + 1:].partition("/") if path.startswith(self.root + "/") else ("", "", "")
        return (folder, name) if self.on and name and "/" not in name and not folder.startswith(".") else ("", "")

    def get(self, path, mark):
        kept = self.seen.get(path)
        if not kept or kept[0] != mark:
            folder, name = self.split(path)
            kept = self.folder(folder).get(name) if folder else None
        if not kept or kept[0] != mark:
            return None
        self.seen[path] = kept
        return kept[1]

    def add(self, path, mark, record):
        self.seen[path] = (mark, record)
        folder, name = self.split(path)
        if folder and not self.under and time.time_ns() - mark[1] > FRESH:
            self.folder(folder)[name] = (mark, record)
            self.new[folder] = self.new.get(folder, 0) + 1
            if len(self.new) == 1 and self.new[folder] == 1:
                atexit.register(self.save)
        return record

    def save(self):
        """Written whole when it is worth it; a computer that cannot write it reads the files."""
        for name in [n for n, count in self.new.items() if count >= max(LEAST, len(self.have[n]) // 50)]:
            with contextlib.suppress(OSError):
                there = set(os.listdir(f"{self.root}/{name}"))
                body = marshal.dumps({n: r for n, r in self.have[name].items() if n in there})
                os.makedirs(f"{self.root}/.kept", exist_ok=True)
                replace(f"{self.root}/.kept/{name}", marshal.dumps((self.head(), zlib.crc32(body), body)))

    def after_dump(self, rel, load, invalid):
        """Index bulk imports for the next process. Small writes keep the ordinary read path."""
        folder, _, name = rel.partition("/")
        if not self.on or self.under or "/" in name or not name.endswith(".json") or folder.startswith("."):
            return
        files = self.written.setdefault(folder, set())
        if name in files:
            return
        files.add(name)
        if sum(len(group) for group in self.written.values()) == LEAST:
            atexit.register(self.index_written, load, invalid)

    def index_written(self, load, invalid):
        """Use the same validation, age and file identity checks as every ordinary read."""
        for folder, names in self.written.items():
            if len(names) < LEAST:
                continue
            for name in names:
                try:
                    load(f"{self.root}/{folder}/{name}")
                except (OSError, invalid):
                    self.folder(folder).pop(name, None)   # a missing or malformed record cannot supply a cached value
        self.save()

    def fact(self, name, make):
        """What can never change and is dear to find out (the tests a commit holds, as a command of the project lists them): found once on this computer. The newest ones stay."""
        path = f"{self.under or self.root}/.kept/facts/{name}"
        with contextlib.suppress(OSError, ValueError, EOFError, TypeError, zlib.error):
            with open(path, "rb") as f:
                return marshal.loads(zlib.decompress(f.read()))
        found = make()
        if found is not None:
            with contextlib.suppress(OSError):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                replace(path, zlib.compress(marshal.dumps(found)))
                for old in sorted(os.scandir(os.path.dirname(path)), key=lambda e: e.stat().st_mtime)[:-MANY]:
                    os.remove(old.path)
        return found

    def names(self, folder):
        """The record files of a folder, by name. Views ask for every task: the folder is listed once, until it changes. The list belongs to all who ask."""
        places = [p for p in [f"{self.root}/{folder}"] + [f"{self.under}/{folder}"] * bool(self.under and folder in ONCE) if os.path.isdir(p)]
        mark = (*(os.stat(p).st_mtime_ns for p in places), self.wrote)
        if self.lists.get(folder, (None,))[0] != mark:
            self.lists[folder] = (mark, sorted(n for n in set().union(*map(os.listdir, places)) if n.endswith(".json")))
        return self.lists[folder][1]

    def of(self, folder, task):
        """The records of one task in a folder that names them <task>--<what>.json. Views ask for every task: the folder is listed once, until it changes."""
        place = f"{self.root}/{folder}"
        mark = os.stat(place).st_mtime_ns if os.path.isdir(place) else 0
        if self.tasks.get(folder, (None,))[0] != (mark, self.wrote):
            by = {}
            for name in self.names(folder):
                parts = name.split("--")
                for i in range(1, len(parts)):   # the id of a task may hold the two signs itself
                    by.setdefault("--".join(parts[:i]), []).append(name)
            self.tasks[folder] = ((mark, self.wrote), by)
        return self.tasks[folder][1].get(task, [])

    def lately(self, what, seconds=10):
        """Was this asked of the server a moment ago, by this very command? A view that asks for each of many tasks asks it once."""
        if what in self.asked and time.monotonic() - self.asked[what] < seconds:
            return True
        self.asked[what] = time.monotonic()
        return False

    def forget(self, path):
        """This command wrote the file."""
        self.seen.pop(path, None)
        self.wrote += 1

    def place(self, path):
        """Where a file is: in a trial the messages are in the real folder, and only what the trial wrote is here."""
        if self.under and path[len(self.root) + 1:].startswith(tuple(f"{f}/" for f in ONCE)) and not os.path.exists(path):
            return self.under + path[len(self.root):]
        return path


@contextlib.contextmanager
def trial(root):
    """A folder in which a command can be tried, and what the command needs to run there. It is on the disk of the records, so each of them gets a second
    name there, which opens nothing: a record is only ever replaced whole. What a program adds lines to, and what is no record, is copied."""
    import shutil
    import tempfile
    root, home = os.path.realpath(root), None
    try:
        os.makedirs(f"{root}/.trials", exist_ok=True)
        for one in os.scandir(f"{root}/.trials"):   # one that was stopped before it could tidy: its records have their own names here
            if time.time() - one.stat(follow_symlinks=False).st_mtime > 3600:
                shutil.rmtree(one.path, ignore_errors=True)
        home = tempfile.mkdtemp(dir=f"{root}/.trials")
    except OSError:   # a folder that cannot be written
        home = os.path.realpath(tempfile.mkdtemp())
    try:
        fill(root, f"{home}/state")
        yield f"{home}/state", dict(os.environ, GIT_CEILING_DIRECTORIES=home)   # git does not find the real folder from there
    finally:
        shutil.rmtree(home, ignore_errors=True)


def fill(root, copy):
    import shutil
    os.makedirs(copy)
    for one in sorted(os.scandir(root), key=lambda e: e.name):
        if one.name in LEFT_OUT or one.name.endswith(".new"):
            continue
        if one.name in ONCE:
            os.mkdir(f"{copy}/{one.name}")
        elif one.is_dir(follow_symlinks=False):
            shutil.copytree(one.path, f"{copy}/{one.name}", symlinks=True, copy_function=second_name)
        else:
            second_name(one.path, f"{copy}/{one.name}", follow_symlinks=False)
    with open(f"{copy}/.under", "w", encoding="utf-8") as f:
        f.write(str(root))


def second_name(old, new, follow_symlinks=True):
    import shutil
    if old.endswith(LINKED):
        try:
            return os.link(old, new)
        except OSError:   # another disk, or one without second names
            return shutil.copy2(old, new, follow_symlinks=follow_symlinks)
    return shutil.copy2(old, new, follow_symlinks=follow_symlinks)


def written(root, copy):
    """What the trial wrote: [(name, "new" | "changed" | "+N lines")]. A file that still has the number of the real one was not written."""
    out = []
    for folder, _, names in os.walk(copy):
        for name in names:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, copy)
            real = os.path.join(root, rel)
            if "__pycache__" in rel or name in (".under", "BOARD.md", "board.json", "DASHBOARD.html", ".cycle-marks", ".still-named", ".trouble", ".unsaved") or rel.startswith((".undo", ".kept")) or not os.path.isfile(path):
                continue
            if not os.path.exists(real):
                out.append((rel, "new"))
            elif not os.path.samefile(real, path):
                with open(real, "rb") as one, open(path, "rb") as two:
                    before, after = one.read(), two.read()
                if before != after:
                    out.append((rel, "+%d lines" % (len(after.splitlines()) - len(before.splitlines())) if rel.endswith(".jsonl") else "changed"))
    return sorted(out)
