#!/usr/bin/env python3
"""The cases of many saves at once, where the shared copy is a folder of this computer (sync.sh with the row of gate.sh): they go one after the other, none starts again, a save that
was killed gives its place back, and no record is lost. Usage: python3 test_saves.py [--faults | --time [<seconds of one look> [<other folder with sync.sh, gate.sh and limits.sh>]]]
Each look at the joined state is made slow on purpose, as it is on a busy computer; the short limits stand in for the long ones."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import test_outside

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="tmp.saves-")).resolve()
FAILED, RUN = [], [0]
ROLES = [f"builder-{n}" for n in range(1, 6)]


def case(name, good, seen=""):
    RUN[0] += 1
    print(f"{'ok   ' if good else 'FAIL '} {name}" + ("" if good else f": {str(seen)[-600:]}"), flush=True)
    if not good:
        FAILED.append(name)


def git(at, *args):
    done = subprocess.run(["git", *args], cwd=at, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"git {' '.join(args)}: {done.stderr}")
    return done.stdout


class Team:
    """A bare shared copy and one folder for each role. `slow`: seconds that each look at the joined state takes; `tool`: the folder whose sync.sh, gate.sh and limits.sh are tried."""

    def __init__(self, name, slow=1, tool=HERE, row=600, queue=2, faults=(), save=120):
        self.at, self.n = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=TMP)), 0
        seed = self.at / "seed"
        seed.mkdir()
        for file in [*HERE.glob("team*.py"), *(HERE / f for f in (".gitignore", ".gitattributes")), *(tool / f for f in ("sync.sh", "gate.sh", "limits.sh"))]:
            shutil.copy(file, seed)
        for file, old, new in faults:
            text = (seed / file).read_text()
            if old not in text:
                raise SystemExit(f"the fault has no place in {file}: {old}")
            (seed / file).write_text(text.replace(old, new, 1))
        limits = (seed / "limits.sh").read_text()
        for key, value in (("LIMIT_ROW", row), ("LIMIT_QUEUE", queue), ("LIMIT_SAVE", save)):
            limits = re.sub(rf"(?m)^{key}=\d+", f"{key}={value}", limits)
        (seed / "limits.sh").write_text(limits)
        git(self.at, "init", "-q", "--bare", "remote.git")
        git(seed, "init", "-q", "-b", "team-state")
        git(seed, "add", "-A")
        git(seed, "-c", "user.email=fixture.invalid", "-c", "user.name=t", "commit", "-qm", "seed")
        git(seed, "push", "-q", str(self.at / "remote.git"), "team-state")
        for role in ROLES:
            git(self.at, "clone", "-q", "-b", "team-state", str(self.at / "remote.git"), role)
            git(self.at / role, "config", "user.email", "fixture.invalid")
            git(self.at / role, "config", "user.name", role)
        self.log = self.at / "log"
        self.log.write_text("")
        shim = self.at / "bin"
        shim.mkdir()
        # each look at the joined state is written down and takes its time; a git that names another address stands in for a code host
        (shim / "python3").write_text(f'#!/bin/sh\ncase " $* " in *" --joined "*|*" after-join "*) echo "$2 $3 $$" >> "{self.log}"; sleep {slow};; esac\nexec {sys.executable} "$@"\n')
        (shim / "git").write_text(f'#!/bin/sh\n[ -z "${{FAR:-}}" ] || [ "$*" != "remote get-url origin" ] || {{ echo ssh://host.example/state; exit 0; }}\nexec {shutil.which("git")} "$@"\n')
        for file in shim.iterdir():
            file.chmod(0o755)
        self.env = {**{k: v for k, v in os.environ.items() if k not in ("TEAM_ROLE", "TEAM_STATE_DIR", "CLAUDE_PROJECT_DIR", "KIT_GATE_HELD")},
                    "PATH": f"{shim}:{os.environ['PATH']}", "KIT_GATE_DIR": str(self.at / "gate"), "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "gc.auto", "GIT_CONFIG_VALUE_0": "0"}

    def note(self, role):
        """One new record of this role, and one change of the record that it writes again and again. Returns the word that names both."""
        self.n += 1
        word = f"word{self.n}"
        subprocess.run([sys.executable, "team.py", "status", role, "--doing", word, "--next", "go on"], cwd=self.at / role, env=self.env, capture_output=True)
        out = subprocess.run([sys.executable, "team.py", "send", role, "--to", "coordinator", "--type", "info", "--subject", f"the record {word} of this role"], cwd=self.at / role, env=self.env, capture_output=True, text=True)
        if "written" not in out.stdout:
            raise SystemExit(out.stdout + out.stderr)
        return word

    def save(self, role, **env):
        began = time.time()
        p = subprocess.Popen(["bash", "sync.sh", role, "test"], cwd=self.at / role, env={**self.env, **env}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        p.began = began
        return p

    def shared(self):
        """{(folder, word)}: every word that the shared copy holds, in messages and in status records."""
        text = git(self.at / "remote.git", "grep", "-oE", r"word[0-9]+", "team-state", "--", "messages", "status")
        return {(line.split(":")[1].split("/")[0], line.split(":")[-1]) for line in text.splitlines()}

    def looks(self, what="after-join"):
        return [line.split()[1] for line in self.log.read_text().splitlines() if line.startswith(what)]


def until(true, most=60):
    end = time.time() + most
    while not true() and time.time() < end:
        time.sleep(0.1)
    return true()


def finish(savers):
    """[(output, seconds)] of these saves, waited for side by side."""
    def one(p):
        text, _ = p.communicate(timeout=1500)
        return text, time.time() - p.began
    with ThreadPoolExecutor(len(savers)) as side:   # each one's end is seen when it comes, not when the ones before it have ended
        return list(side.map(one, savers))


def together(t, roles):
    words = [t.note(r) for r in roles]
    said = finish([t.save(r) for r in roles])
    return words, said


def whole(t, words):
    """Is each word in its message and in the status of its role?"""
    return t.shared() >= {(where, w) for w in words for where in ("messages", "status")}


def at_once(count, **more):
    t = Team(f"many{count}", **more)
    words, said = together(t, ROLES[:count])
    text = "\n".join(s for s, _ in said)
    case(f"{count} saves at once: each one is shared", text.count("State saved.") == count and "NOT SHARED" not in text, text)
    case(f"{count} saves at once: every record is in the shared copy", whole(t, words), t.shared())
    case(f"{count} saves at once: none lost to another and started again", "saved first" not in text and sorted(t.looks()) == sorted(ROLES[:count]), f"{t.looks()} {text}")
    return t


def killed(**more):
    """The save that has the place is killed while it joins: once the shell alone, once with all it had started."""
    for how in ("alone", "with its programs"):
        t = Team("killed", slow=3, **more)
        words = [t.note(r) for r in ROLES]
        first = t.save(ROLES[0])
        case(f"killed {how}: the first save has the place", until(lambda: ROLES[0] in t.looks()), first)
        rest = [t.save(r) for r in ROLES[1:]]
        time.sleep(1)
        os.kill(first.pid, signal.SIGKILL) if how == "alone" else os.killpg(first.pid, signal.SIGKILL)
        said = finish(rest)
        text = "\n".join(s for s, _ in said)
        case(f"killed {how}: its place is free by itself, and the four others are shared", text.count("State saved.") == 4 and whole(t, words[1:]), text)
        first.wait()
        again = finish([t.save(ROLES[0])])[0][0]
        case(f"killed {how}: what it had written is still in its folder, and its next save shares it", "State saved." in again and whole(t, words), again)
        case(f"killed {how}: nothing of a save is left in the row", not [p.name for p in (t.at / "gate").glob("*save*")], list((t.at / "gate").iterdir()))


def in_order(**more):
    """They are served as they came, and one that waits too long says so and leaves nothing behind."""
    t = Team("order", slow=2, **more)
    for r in ROLES:
        t.note(r)
    savers = []
    for r in ROLES:
        savers.append(t.save(r))
        until(lambda: len(list((t.at / "gate").glob("who-*"))) >= len(savers) or r in t.looks())
    text = "\n".join(s for s, _ in finish(savers))
    case("the saves are served in the order they came", t.looks() == ROLES and "State saved." in text, t.looks())
    t = Team("late", slow=12, row=4, **more)
    words = [t.note(r) for r in ROLES[:2]]
    first = t.save(ROLES[0])
    until(lambda: ROLES[0] in t.looks())
    late = t.save(ROLES[1])
    text = finish([late])[0][0]
    case("a save that waits too long ends with a clear line: how long, who saves, and what to do", late.returncode == 1 and re.search(r"NOT SHARED: it waited 4 seconds, and saves go one after the other here; .* saves now, for \d+s, and \d+ wait.*Run this again", text, re.S), text)
    finish([first])
    text = finish([t.save(ROLES[1])])[0][0]
    case("... and the same save again shares its records", "State saved." in text and whole(t, words), text)


def far(**more):
    """The shared copy lies on a code host: nothing changes there. A waiting writer keeps its ticket."""
    t = Team("far", slow=8, queue=2, **more)
    words = [t.note(r) for r in ROLES[:2]]
    first = t.save(ROLES[0], FAR="1")
    until(lambda: ROLES[0] in t.looks())
    second = t.save(ROLES[1], FAR="1")
    beside = until(lambda: ROLES[1] in t.looks() and first.poll() is None, 7)
    text = "\n".join(s for s, _ in finish([first, second]))
    case("a hosted origin uses the same queue and both saves are shared", not beside and text.count("State saved.") == 2 and whole(t, words), text)


def everything(**more):
    at_once(2, **more)
    at_once(5, **more)
    killed(**more)
    in_order(**more)
    far(**more)


ROW = 'GATE_ROW="$LIMIT_ROW"'
FAULTS = [("the lock is taken away", lambda f: at_once(5, faults=f), [("sync.sh", 'gate_enter save ||', "true ||")]),
          ("a save goes on without its place after LIMIT_QUEUE", lambda f: at_once(5, faults=f), [("sync.sh", ROW, ":")]),
          ("the place of a killed save stays taken", lambda f: killed(faults=f, row=20), [("gate.sh", 'if gate_alive "$(readlink "$f")"; then n=$((n+1)); else rm -f "$f"; fi', "n=$((n+1))")]),
          ("nobody looks who came first", lambda f: in_order(faults=f), [("gate.sh", '[ "$(gate_first "$class")" = "$GATE_TICKET" ]; } &&', "true; } &&")]),
          ("the wait has no limit", lambda f: in_order(faults=f), [("gate.sh", '[ $((SECONDS - began)) -lt "$GATE_ROW" ] ||', "true ||")]),
          ("hosted saves lose their slot", lambda f: far(faults=f), [("sync.sh", ROW, '[ -d "$(git remote get-url origin)" ] && GATE_ROW="$LIMIT_ROW"')])]


def times(slow, tool):
    """How long five saves at once take when each look at the joined state takes long, with the limits as they are."""
    limit = lambda key: int((re.search(rf"(?m)^{key}=(\d+)", (tool / "limits.sh").read_text()) or [0, "600"])[1])
    t = Team("time", slow=slow, tool=tool, queue=limit("LIMIT_QUEUE"), row=limit("LIMIT_ROW"))
    words, said = together(t, ROLES)
    print(f"{tool}: seconds {' '.join(f'{s:.0f}' for s in sorted(s for _, s in said))}; not shared {sum('NOT SHARED' in x for x, _ in said)}; looks at a joined state {len(t.log.read_text().splitlines())}; "
          f"started again {sum(x.count('saved first; trying') for x, _ in said)}; records shared {len(t.shared())} of {2 * len(words)}")


if __name__ == "__main__":
    test_outside.block()
    try:
        if sys.argv[1:2] == ["--time"]:
            times(int(sys.argv[2]) if sys.argv[2:] else 15, Path(sys.argv[3]).resolve() if sys.argv[3:] else HERE)
        elif sys.argv[1:2] == ["--faults"]:
            for name, run, fault in FAULTS:
                before = len(FAILED)
                run(fault)
                print(f"{'CAUGHT' if len(FAILED) > before else 'MISSED'} {name}", flush=True)
        else:
            everything()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"{RUN[0]} cases, {len(FAILED)} failed")
    sys.exit(bool(FAILED))
