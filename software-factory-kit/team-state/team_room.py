"""The free disk while a program runs. A test may print the words of a full disk because it tests that very case, so what a program says is no
measure: the free space is. It is looked at five times a second, because a disk can be full for a moment and have room again when the run has ended."""
import os
import shutil
import tempfile
import threading

LOW = 64   # MB: with less than this somewhere a run says nothing


class Room:
    """with Room(folder) as room: ...; room.full says whether the free disk under it, or under the temporary folder, was as good as gone."""
    def __init__(self, *folders):
        self.folders, self.least, self.ended = [str(f) for f in (*folders, tempfile.gettempdir())], None, threading.Event()

    def look(self):
        given = os.environ.get("KIT_ROOM_MB", "")   # the tests give the measure
        for folder in self.folders:
            if not os.path.isdir(folder):   # the run took it with it
                continue
            free = int(given) if given.isdigit() else shutil.disk_usage(folder).free // 1048576
            self.least = free if self.least is None else min(self.least, free)

    def watch(self):
        while not self.ended.wait(0.2):
            self.look()

    def __enter__(self):
        self.look()
        self.eye = threading.Thread(target=self.watch, daemon=True)
        self.eye.start()
        return self

    def __exit__(self, *_):
        self.ended.set()
        self.eye.join()
        self.look()

    @property
    def full(self):
        return self.least is not None and self.least < LOW
