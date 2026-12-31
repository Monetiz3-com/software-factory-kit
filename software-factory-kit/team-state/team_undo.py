"""All records of a command or none. Before a command changes a record it keeps the old one in a folder of its own (.undo/<run>);
when the command ends, the folder goes and the change stands. A command that is refused half way, runs into a full disk or is
killed is taken back: by itself, or by the next command of this folder, which says so. What another command wrote meanwhile stays."""
import contextlib
import json
import os
import time


class Printed:
    """The output of a command. A reader (head, grep -q) that has what it wanted and closes ends nothing: what is still printed goes nowhere,
    and the command goes on to its end, with every record it writes."""
    def __init__(self, stream):
        self.stream = stream

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def quiet(self, step, *given):
        try:
            return step(*given)
        except BrokenPipeError:
            os.dup2(os.open(os.devnull, os.O_WRONLY), self.stream.fileno())

    def write(self, text):
        return self.quiet(self.stream.write, text)

    def flush(self):
        return self.quiet(self.stream.flush)


class Undo:
    def __init__(self, root):
        self.root, self.place, self.list, self.count, self.about, self.on, self.name = root, None, None, 0, {}, False, ""   # on: a program that ends with done() or back() switches it on

    def open(self):
        """The folder of this run, made with its first write. Its list is locked while the run lives, so nobody takes it back meanwhile."""
        import fcntl
        import secrets
        self.name = f"{os.getpid()}-{secrets.token_hex(4)}"
        self.place = f"{self.root}/.undo/{self.name}"
        os.makedirs(self.place)
        self.list = open(f"{self.place}/list", "a", encoding="utf-8")
        fcntl.flock(self.list, fcntl.LOCK_EX)
        self.note(self.about)

    def note(self, line):
        self.list.write(json.dumps(line, ensure_ascii=False) + "\n")
        self.list.flush()

    def keep(self, path, mark):
        """Before a file gets a new text: the old one is kept by a second name, which needs no room on the disk."""
        if not self.on:
            return
        if not self.place:
            self.open()
        self.count += 1
        kept = ""
        if os.path.exists(path):
            kept = f"{self.place}/{self.count}"
            try:
                os.link(path, kept)
            except OSError:   # a disk without second names: a copy
                import shutil
                shutil.copy2(path, kept)
        self.note({"path": os.path.relpath(path, self.root), "kept": kept and os.path.basename(kept), "mark": mark})

    def line(self, path, text):
        """Before a line is added to a file of lines."""
        if not self.on:
            return
        if not self.place:
            self.open()
        self.note({"path": os.path.relpath(path, self.root), "line": text})

    def done(self):
        if self.place:
            clear(self.place)
            with contextlib.suppress(OSError):   # a full disk: what did not reach the list belongs to a write that did not begin
                self.list.close()
            self.place = None

    def back(self):
        """Take back what this run wrote."""
        if self.place:
            with contextlib.suppress(OSError):
                self.list.flush()
            restore(self.root, self.place)
            self.done()


def mark_of(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def clear(place):
    """The list goes first: without it nothing is taken back, so the change stands from this moment on."""
    for name in ["list"] + sorted(n for n in os.listdir(place) if n != "list"):
        if os.path.exists(f"{place}/{name}"):
            os.unlink(f"{place}/{name}")
    os.rmdir(place)


def noted(place):
    out = []
    with open(f"{place}/list", encoding="utf-8") as f:
        for text in f:
            if text.endswith("\n"):   # a line cut off belongs to a write that did not begin
                out.append(json.loads(text))
    return out


def restore(root, place):
    for entry in reversed(noted(place)):
        path = os.path.join(root, entry.get("path", ""))
        if "line" in entry and os.path.exists(path):
            drop_line(path, entry["line"].encode("utf-8", "surrogateescape"))
        elif "mark" in entry and os.path.exists(path):
            with open(path, "rb") as f:
                ours = mark_of(f.read()) == entry["mark"]
            if ours and entry["kept"]:
                os.replace(f"{place}/{entry['kept']}", path)
            elif ours:
                os.unlink(path)


def drop_line(path, text):
    """Take one line out of a file of lines, or the beginning of it that a write cut off."""
    with open(path, "rb") as f:
        lines = f.read().splitlines(True)
    for i in range(len(lines) - 1, -1, -1):
        if lines[i] == text or i == len(lines) - 1 and not lines[i].endswith(b"\n") and text.startswith(lines[i]):
            replace(path, b"".join(lines[:i] + lines[i + 1:]))
            return


def replace(path, data, mode=None):
    """The one way to write a file whole: a second file beside it, then its name. A reader sees the old text or the new one, never a part."""
    second = os.path.join(os.path.dirname(path), f".{os.path.basename(path)}.{os.getpid()}.new")
    try:
        with open(second, "wb") as f:
            f.write(data)
        os.chmod(second, mode if mode is not None else os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o666 & ~umask())
        os.replace(second, path)
    finally:
        if os.path.exists(second):
            os.unlink(second)


def umask():
    old = os.umask(0)
    os.umask(old)
    return old


def add(path, data):
    """Add one line to a file of lines, whole or not at all."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o666)
    try:
        size = os.fstat(fd).st_size
        try:
            if os.write(fd, data) != len(data):
                raise OSError(28, "No space left on device")
        except OSError:
            if os.fstat(fd).st_size <= size + len(data):   # nobody added a line after this part of one
                os.ftruncate(fd, size)
            raise
    finally:
        os.close(fd)


def cut_off(root, shared):
    """Take back every command of this folder that was cut off. `shared`: the runs whose words are in the log already: they had ended.
    Gives what was noted about each one that was taken back."""
    import fcntl
    folder, out = f"{root}/.undo", []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        place = f"{folder}/{name}"
        try:
            with open(f"{place}/list", "r+", encoding="utf-8") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                entries = noted(place)
                if not entries and time.time() - os.stat(place).st_mtime < 60:   # a run that begins just now
                    continue
                if name not in shared:
                    restore(root, place)
                    out += entries[:1] if len(entries) > 1 else []
                clear(place)
        except BlockingIOError:   # that run lives
            continue
        except FileNotFoundError:   # it ended meanwhile, or it ended and was cut off while it tidied
            if os.path.isdir(place) and not os.path.exists(f"{place}/list") and time.time() - os.stat(place).st_mtime > 60:
                clear(place)
    return out
