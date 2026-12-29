"""What is only here: the one question before a working copy is deleted. It starts from "keep". only_here() names every reason
to keep the folder, and no reason means that each file and each commit of it was seen to exist elsewhere. git is asked with
the tool's own settings, never with those of the project or of the user, because they decide what git does not mention."""
import json
import os
import re
import shutil
import stat
import subprocess
from fnmatch import fnmatch
from pathlib import Path

from team_core import typed
from team_settings import setting

OWN = [w for one in ("status.showUntrackedFiles=all", "core.fsmonitor=false", "core.untrackedCache=false", "core.ignoreStat=false", "core.trustctime=true",
                     "core.checkStat=default", "core.fileMode=true", "core.quotePath=false", "diff.ignoreSubmodules=none") for w in ("-c", one)]
UNDER_WAY = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "MERGE_AUTOSTASH", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "sequencer")
REF = re.compile("[0-9a-f]{40,64}")
REPLACED = re.compile(r"commit \(amend\)|(pull .*)?rebase")   # the words of the reflog when git itself wrote a commit anew


OTHERS = "Programs of other users of this computer could not be asked whether they work in one."


class CannotTell(Exception):
    """A question that has no answer here: the folder is kept."""


def asked(path, *args, raw=False, given=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    said = subprocess.run(["git", "-C", str(path), *OWN, *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                          input=given, stdin=None if given is not None else subprocess.DEVNULL)
    if said.returncode:
        raise CannotTell(f"git cannot answer: git {' '.join(args[:2])}")
    return said.stdout if raw else [os.fsdecode(x) for x in said.stdout.split(b"\0" if b"\0" in said.stdout else b"\n") if x]


def counted(things, what):
    return f"{len(things)} file{'' if len(things) == 1 else 's'} {what} ({', '.join(things[:3])}{' ...' if len(things) > 3 else ''})"


def may_go(name):
    """A file that git ignores and that a tool fills again: it lies in a folder of the setting build_folders. The names are those
    of folders: a file that is called like one is a file. git ends the name of a folder with a slash."""
    parts = name.split("/")
    return any(fnmatch(part, folder) for part in parts[:-1] for folder in setting("build_folders"))


def holds_more(path, name):
    """True for a file, and for a folder with a file in it that lies in no folder a tool fills again."""
    if not name.endswith("/"):
        return True
    for here, folders, files in os.walk(path / name):
        if files:
            return True
        folders[:] = [f for f in folders if not may_go(f + "/")]
    return False


def left_over(path):
    """The files and folders in this copy that git ignores and that lie in no folder a tool fills again: what an earlier run left here and
    a check may read. A folder that git ignores as a whole is one name, so the look is quick; the kit's own folder is no left-over."""
    names = asked(path, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    return sorted("".join(c if c.isprintable() else "?" for c in n) for n in names if not may_go(n) and not n.startswith(".claude/") and holds_more(path, n))


def hidden(path):
    """Changed files that git status does not mention: marked in the index, or changed by a filter on the way into git."""
    marked = [line[2:] for line in asked(path, "ls-files", "-v", "-z") if (line[0].islower() or line[0] == "S") and os.path.lexists(str(path / line[2:]))]
    names = b"\0".join(os.fsencode(n) for n in asked(path, "ls-files", "-z"))
    parts = [os.fsdecode(x) for x in asked(path, "check-attr", "-z", "--stdin", "filter", raw=True, given=names + b"\0").split(b"\0")] if names else []
    filtered = [n for n, value in zip(parts[0::3], parts[2::3]) if value not in ("unspecified", "unset") and (path / n).is_file() and n not in marked]
    return marked, [n for n in filtered if asked(path, "cat-file", "--filters", f"HEAD:{n}", raw=True) != (path / n).read_bytes()]


def files_only_here(path):
    status = asked(path, "status", "--porcelain", "-z", "--ignored", "--untracked-files=all", "--ignore-submodules=none", "--no-renames")
    ignored = [x[3:] for x in status if x.startswith("!!") and not may_go(x[3:] + ("/" if (path / x[3:]).is_symlink() else ""))]   # a link holds nothing itself
    changed = [x[3:] for x in status if not x.startswith("!!")]
    marked, filtered = hidden(path) if not changed else ([], [])
    out = [counted(names, what) for names, what in (
        (changed, "not committed"), (marked, "that git was told not to compare (skip-worktree or assume-unchanged)"),
        (filtered, "that a filter of the project stores in another form"),
        (ignored, "that git ignores and that lies in no folder of the setting build_folders" if len(ignored) == 1 else "that git ignores and that lie in no folder of the setting build_folders")) if names]
    if ignored:   # the way on: the first folder of each, or the file itself where it lies in none
        made = sorted({n.split("/")[0] for n in ignored})
        out[-1] += (f". If a tool of the project makes {', '.join(made[:5])} again, the coordinator names {'it' if len(made) == 1 else 'them'} once, and such copies go by themselves: "
                    f"team.py setting coordinator --key build_folders --value {typed(json.dumps(setting('build_folders') + made[:5]))}")
    return out


def commits_only_here(path):
    """Every commit the copy ever stood on is held by a branch, a tag or the server. A commit that git wrote anew (an amend, a
    rebase) is not work of its own: it gets a name of its own under refs/kit/replaced when the copy goes. Returns (reasons, those commits)."""
    inside = Path(asked(path, "rev-parse", "--absolute-git-dir")[0])
    reasons = ["a rebase, a merge or another work of git is not finished in it"] if any((inside / n).exists() for n in UNDER_WAY) else []
    if (inside / "locked").exists():
        reasons.append("git holds it locked: " + ((inside / "locked").read_text().strip() or "no reason was given"))
    if (inside / "modules").exists():
        reasons.append("it holds a repository inside it (a submodule)")
    held = [line.split("\t", 1)[1] for line in asked(path, "ls-files", "-s", "-z") if line.startswith("160000 ")]   # taken in as a pointer: git keeps no file of it
    held = [n for n in held if (path / n).is_dir() and any((path / n).iterdir())]
    if held and not (inside / "modules").exists():
        reasons.append(f"it holds a repository inside it ({', '.join(held[:3])})")
    log = inside / "logs/HEAD"
    if not log.exists():
        return [*reasons, "git kept no list of the commits it stood on"], []
    entries = [line.split("\t", 1) for line in log.read_text(errors="replace").splitlines() if line.strip()]
    stood, replaced = {asked(path, "rev-parse", "HEAD")[0]}, set()
    for ids, why in ((e[0].split(), e[1] if len(e) > 1 else "") for e in entries):
        stood.add(ids[1])
        (replaced if REPLACED.match(why) else stood).add(ids[0])
    zero = "0" * len(next(iter(stood)))
    stood, replaced = [sorted(i for i in ids if i != zero) for ids in (stood - replaced, replaced)]
    held = ["--branches", "--tags", "--remotes"]
    lost = asked(path, "rev-list", *stood, "--not", *held, *replaced)
    server = bool(asked(path, "remote"))
    if not asked(path, "for-each-ref", "--count=1", "--contains", "HEAD", "refs/remotes" if server else "refs/heads"):
        reasons.append("its last commit is " + ("not pushed to the server" if server else "on no branch"))
    elif lost:
        reasons.append(f"{len(lost)} commit{'' if len(lost) == 1 else 's'} made in it {'is' if len(lost) == 1 else 'are'} on no branch ({', '.join(i[:12] for i in lost[:3])})")
    return reasons, asked(path, "rev-list", *replaced, "--not", *held) if replaced else []


def mounts():
    """Every place of this computer where another disk or folder is mounted."""
    listed = Path("/proc/self/mountinfo")
    if listed.exists():
        return [re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), line.split()[4]) for line in listed.read_text().splitlines()]
    said = subprocess.run(["mount"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    if said.returncode:
        raise CannotTell("the list of mounted folders cannot be read")
    return re.findall(r"(?m)^.*? on (/.*?)(?: \(| type )", said.stdout)


def inside(name, path):
    return name == str(path) or name.startswith(str(path) + "/")


def programs_in(path):
    """The programs that work in the folder: it is the working folder of one, or one holds a file of it open. Those of
    other users of this computer cannot be asked; when nothing can be asked the folder is kept."""
    if Path("/proc/self/cwd").exists():
        found = set()
        for one in Path("/proc").iterdir():
            if not one.name.isdigit() or int(one.name) == os.getpid():
                continue
            try:
                if inside(os.readlink(str(one / "cwd")), path) or any(inside(os.readlink(str(f)), path) for f in (one / "fd").iterdir()):
                    found.add(int(one.name))
            except OSError:   # it ended just now, or it belongs to another user
                continue
        return sorted(found)
    if not shutil.which("lsof"):
        raise CannotTell("nothing on this computer can say whether a program runs in it (neither /proc nor lsof)")
    said = subprocess.run(["lsof", "-t", "+D", str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    return sorted({int(p) for p in said.stdout.split()} - {os.getpid()})


def not_asked():
    """The line for a computer with programs of other users: whether one of those works in a folder cannot be seen from here."""
    if Path("/proc/self/cwd").exists():
        for one in Path("/proc").iterdir():
            try:
                one.name.isdigit() and os.readlink(str(one / "cwd"))
            except PermissionError:
                return OTHERS
            except OSError:   # it ended just now, or it is a part of the system without a folder
                continue
        return ""
    return OTHERS if os.getuid() else ""


def only_here(path):
    """(the reasons why this folder may not be deleted, the commits to give a name before it goes). No reason: nothing here is only here."""
    reasons, replaced = [], []
    try:
        files = files_only_here(path)
        commits, replaced = commits_only_here(path)
        reasons += files + commits
        over = [m for m in mounts() if inside(m, path)]
        reasons += [f"another folder is mounted in it ({over[0]})"] if over else []
        here = path in (Path.cwd().resolve(), *Path.cwd().resolve().parents)
        running = [] if here else programs_in(path)
        reasons += ["this command runs inside it"] if here else [f"a program runs in it (process {', '.join(map(str, running[:3]))})"] if running else []
    except CannotTell as why:
        reasons.append(str(why))
    except (OSError, ValueError) as why:
        reasons.append(f"it cannot be read ({why})")
    return reasons, replaced


def home_of(path):
    """The repository (its common folder) that a working copy belongs to."""
    common = Path(asked(path, "rev-parse", "--git-common-dir")[0])
    return (common if common.is_absolute() else path / common).resolve()


def forget(common, path):
    """git still knows a copy whose folder is gone: that entry goes, and no other one. Each commit that only its list names gets a
    name under refs/kit/replaced first."""
    for entry in Path(common).glob("worktrees/*"):
        there = entry / "gitdir"
        if not there.exists() or Path(there.read_text().strip()).parent.resolve() != Path(path).resolve() or Path(path).exists():
            continue
        log = entry / "logs/HEAD"
        stood = {i for line in (log.read_text(errors="replace").splitlines() if log.exists() else []) for i in line.split()[:2] if i.strip("0")}
        stood |= {i for i in (entry / "HEAD").read_text().split() if REF.fullmatch(i)}   # a copy that stands on no branch
        for commit in asked(common, "rev-list", "--no-walk", "--ignore-missing", *sorted(stood)) if stood else []:
            if not asked(common, "for-each-ref", "--count=1", "--contains", commit):
                asked(common, "update-ref", f"refs/kit/replaced/{commit}", commit)
        asked(common, "worktree", "remove", "--force", str(path))


def half_gone(path, since):
    """Why the rest of a copy may not go whose removal was stopped half way, or "": it was asked before the first file went, so
    only what came in after that counts."""
    try:
        late = [str(p.relative_to(path)) for p in path.rglob("*") if not p.is_dir() and os.lstat(str(p)).st_mtime > since]
        over = [m for m in mounts() if inside(m, path)]
        running = programs_in(path)
    except (CannotTell, OSError) as why:
        return str(why)
    return counted(late, "written after its removal had begun") if late else f"another folder is mounted in it ({over[0]})" if over else \
        f"a program runs in it (process {running[0]})" if running else ""


def take_away(path, replaced, common):
    """Delete a folder that only_here() gave no reason to keep, or the rest of one whose removal was stopped. Links are removed,
    never followed; a folder on another disk is never entered. Returns "" or what went wrong: the next run goes on with it."""
    for commit in replaced:
        asked(common, "update-ref", f"refs/kit/replaced/{commit}", commit)
    disk = os.lstat(str(path)).st_dev

    def empty(folder):
        os.chmod(folder, stat.S_IRWXU)   # a tool may have left folders in it that are read-only
        for one in list(os.scandir(folder)):
            if not one.is_dir(follow_symlinks=False):
                os.unlink(one.path)
            elif one.stat(follow_symlinks=False).st_dev != disk:
                raise OSError(f"{one.path} lies on another disk")
            else:
                empty(one.path)
                os.rmdir(one.path)
    try:
        empty(str(path))
        os.rmdir(str(path))
        forget(common, path)
    except (OSError, CannotTell) as why:
        return f"only a part of it could be removed ({why}); nothing in it was only there"
    return ""
