"""Working copies with an owner and an end. A role asks for a clean copy of a commit (team.py copy); the copy is a worktree of
the project's repository in the folder copies/ of the role, and the mark .copies/<name>.json, which is never saved, says whose
it is and for what. The hand-over of the task is its end: a copy that holds nothing of its own is taken away with
the one question and the one removal of team_only, every other one is kept and named with the reasons. A folder without a mark is never touched."""
import json
import subprocess
import time
from pathlib import Path

from team_core import ROOT, Refused, card_of, dump, load, now, over, records, typed
from team_land import git, repository
from team_only import CannotTell, forget, half_gone, home_of, not_asked, only_here, take_away
from team_settings import setting, settings

PURPOSES = ("build", "review", "check", "helper")


def folder():
    return ROOT.parent / "copies"


def marked(role=None):
    """The marks of the copies on this computer: [mark]."""
    return [m for m in ({**load(p), "name": p.stem} for p in sorted((ROOT / ".copies").glob("*.json"))) if role in (None, m.get("role"))]


def base():
    """The branch new work starts from, as the server has it, or the local one."""
    dev = (setting("merge") or {}).get("dev") or "HEAD"
    return [f"origin/{dev}", dev]


def cmd_copy(a):
    """Make a clean working copy of one commit for a task, in this role's own folder: a review, a build, a check or a helper works there."""
    if a.task != "none":   # work without a card: a test of the whole product, a document
        card_of(a.task)
    code = repository(a.root)
    if not code:
        raise Refused("There is no code folder at hand to take the copy from: run this in the code folder, or name it with --root")
    git(code, "fetch", "-q", "origin")   # without a server the commits here are all there are
    handed = [m["refs"]["commit"] for m in records("message") if m["task"] == a.task and m["type"] == "handover" and m.get("refs", {}).get("commit")]
    known = a.branch and git(code, "rev-parse", "--verify", "-q", f"refs/heads/{a.branch}")
    # a name of a branch means the branch as the server has it, which was asked just now
    wanted = [f"origin/{a.commit}", a.commit] if a.commit else ([a.branch] if known else [f"origin/{a.branch}"] if a.branch and git(code, "rev-parse", "--verify", "-q", f"refs/remotes/origin/{a.branch}") else []) or handed[-1:] or base()
    commit = next((c for c in (git(code, "rev-parse", "--verify", "-q", w + "^{commit}") for w in wanted) if c), None)
    if not commit:
        raise Refused(f"The commit {a.commit or wanted[0]} is not in {code}. Name one that is there: --commit <sha>")
    if known and a.commit and known != commit:
        raise Refused(f"The branch {a.branch} exists and is at {known[:12]}, not at {commit[:12]}: leave out --commit, or name a new branch")
    n = 1
    while (folder() / f"{a.task}-{n}").exists() or (ROOT / f".copies/{a.task}-{n}.json").exists():
        n += 1
    path = folder() / f"{a.task}-{n}"
    try:
        forget(home_of(code), path)   # a copy that was deleted by hand: git would refuse its place for ever
    except CannotTell as why:
        raise Refused(f"git still knows a copy at {path}, whose folder is gone, and does not let it go ({why}). Is it locked? git worktree unlock {typed(path)}")
    path.parent.mkdir(exist_ok=True)
    how = [str(path), a.branch] if known else ["-b", a.branch, str(path), commit] if a.branch else ["--detach", str(path), commit]
    done = subprocess.run(["git", "-C", code, "worktree", "add", "-q", *how], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if done.returncode:
        raise Refused("git made no copy: " + (done.stdout.strip().splitlines() or ["no reason was given"])[-1])
    mark = {"role": a.role, "task": a.task, "path": str(path), "purpose": a.purpose, "commit": commit, "branch": a.branch or "",
            "made": now(), "repository": str(home_of(code))}
    dump(f".copies/{path.name}.json", mark)
    print(f"COPY {path}\nCommit {commit[:12]}{', branch ' + a.branch if a.branch else ''}, for {a.purpose} on task {a.task}. It ends with your hand-over of the task: commit and push what is to stay.")
    ready = str((settings().get("checks") or {}).get("prepare") or "").strip()
    if ready:
        print(f"READY it once, in its folder, for git holds no installed packages: {ready}")
    else:
        found = [n for n in ("package.json", "requirements.txt", "pyproject.toml", "Gemfile", "go.mod", "pom.xml", "build.gradle", "composer.json") if (path / n).exists()]
        if found:
            print(f"It holds no installed packages ({', '.join(found)} names them). Install them there as in your own folder. So that every copy says how: team.py setting coordinator --key checks.prepare --value \"<the command>\"")


def why_kept(mark):
    """(why this copy may not be taken away, the commits that get a name when it goes). An empty text: nothing in it is only there."""
    named = Path(mark["path"])
    path = named.resolve()
    if path.parent != folder().resolve() or named.is_symlink():
        return f"its mark names a path outside {folder()}, so nothing there is touched", []
    if mark.get("going"):
        return half_gone(path, mark["going"]), []
    if Path(git(str(path), "rev-parse", "--show-toplevel") or "/").resolve() != path:
        return "it is no working copy of git", []
    if not (path / ".git").is_file():
        return "it is a repository of its own, not a copy the tool made", []
    reasons, replaced = only_here(path)
    return "; ".join(reasons), replaced


def size(path):
    """In MB."""
    said = subprocess.run(["du", "-sk", str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout.split()
    return int(said[0]) // 1024 if said and said[0].isdigit() else 0


def end_copies(role, tasks):
    """The one way a copy ends. Returns (taken away, their size in MB, [(mark, why it is kept)])."""
    gone, freed, kept = 0, 0, []
    for mark in [m for m in marked(role) if m["task"] in tasks]:
        path, there = Path(mark["path"]), Path(mark["path"]).exists()
        why, replaced = why_kept(mark) if there else ("", [])
        if there and not why:
            mb = size(path)
            home = mark["repository"] if mark.get("going") else str(home_of(path))
            if not mark.get("going"):   # first the mark, then the first file: a removal that is killed goes on at the next run
                dump(f".copies/{mark['name']}.json", {**mark, "going": time.time(), "repository": home})
            why = take_away(path.resolve(), replaced, home)
            gone, freed = gone + (not why), freed + (0 if why else mb)
        elif not there:
            home = mark.get("repository") or repository(None)
            try:
                forget(home_of(home), path) if home else None
            except CannotTell as reason:
                kept.append((mark, f"its folder is gone, and {reason}"))
                continue
        if why:
            kept.append((mark, why))
        else:
            (ROOT / f".copies/{mark['name']}.json").unlink()
    return gone, freed, kept


def say_end(role, tasks):
    gone, freed, kept = end_copies(role, tasks)
    for mark, why in kept:
        print(f"COPY KEPT {mark['path']}: {why}")
    if gone or kept:
        print(f"Copies: {gone} removed ({freed} MB), {len(kept)} kept." + (f" {not_asked()}" if gone and not_asked() else ""))


def left(role):
    """The tasks of this role's copies that are no longer with it."""
    return sorted({m["task"] for m in marked(role) if not (ROOT / f"tasks/{m['task']}.json").exists() or over(card_of(m["task"])) or card_of(m["task"])["held_by"] != role})


def copies_due(role):
    """The line of team.py due: only when the disk is short, for removing is no work of its own."""
    from team_checks import disk_room
    free, floor = disk_room()
    n = sum(m["task"] in left(role) for m in marked(role))
    return [f"copies of tasks that left you: {n}. The disk gets short: {free // 1024} GB are free, and under {floor // 1024} GB no check starts: team.py copies {role} --remove-ended"] if n and free < 2 * floor else []


def cmd_copies(a):
    """The working copies of this role, with size, task and purpose. --remove NN and --remove-ended take away what may go."""
    tasks = [a.remove] if a.remove else left(a.role) if a.remove_ended else None
    if tasks is not None:
        if not [m for m in marked(a.role) if m["task"] in tasks]:
            return print("No copy to remove.")
        return say_end(a.role, tasks)
    mine, ended = marked(a.role), left(a.role)
    for m in mine:
        print(f"COPY {m['path']}: {size(m['path'])} MB, task {m['task']}, for {m['purpose']}, commit {m['commit'][:12]}, made {m['made']}"
              + ("; the task has left you" if m["task"] in ended else ""))
    print(f"{len(mine)} copies of {a.role}, {sum(m['task'] in ended for m in mine)} of a task that left it.")


def copy_notes(code):
    """For the doctor: what the marks know, and the copies of a repository in this role's folder that have no mark."""
    known, notes = {Path(m["path"]).resolve() for m in marked()}, []
    if known:
        notes.append(f"{len(known)} working copies are marked in {folder()}: team.py copies <role> lists them")
    shared = lambda where: (Path(where) / (git(str(where), "rev-parse", "--git-common-dir") or ".")).resolve()
    home, url = shared(code) if code else ROOT, git(str(code), "remote", "get-url", "origin") if code else None
    ours = known | {ROOT.resolve(), Path(code or ROOT).resolve(), home.parent}
    for p in [p for p in [*ROOT.parent.glob("*"), *folder().glob("*")] if code and (p / ".git").exists() and p.resolve() not in ours]:
        if shared(p) != home and (not url or git(str(p), "remote", "get-url", "origin") != url):
            continue   # another project beside this one
        linked = (p / ".git").is_file()
        notes.append(f"{p} is a {'worktree' if linked else 'repository'} without a mark, {size(p)} MB: the kit touches it never. When nothing in it is needed: "
                     + (f"git worktree remove {p}" if linked else "whoever made it deletes the folder"))
    return notes


def cmd_helper(a):
    """The paragraph a role puts unchanged at the top of the brief of every helper it starts for a task: where the helper
    works and reads, what it runs, what it never does. Made from the settings, so there is one text for every role."""
    card_of(a.task)
    mine = [m for m in marked(a.role) if m["task"] == a.task and m["purpose"] == "helper" and Path(m["path"]).is_dir()]
    if not mine:
        raise Refused(f"A helper works in a copy of its own, and there is none for task {a.task}. Make one first: team.py copy {a.role} {a.task} --for helper --branch <name>")
    private = setting("private")
    print(f"You are a helper of {a.role} for task {a.task}. You work in {mine[-1]['path']} and change files only there. "
          f"You read and search only in {ROOT.parent} and in a temporary folder you made yourself; you never start a search above them"
          + (f", and you never read {', '.join(private)}" if private else "") + ". "
          "You run the one test your brief names; you start no full check, no quick check and no install unless your brief says so. "
          "You commit and never publish: no push, no pull request. You write no record of the team, you send no message, and you ask your questions in your answer. "
          "You remove nothing that you did not make. Your last answer names your commit, what you ran with its real output, and what you did not check.")


def private_lines(out, code):
    """For the doctor: whether this folder's own settings deny each private folder, and whether one lies beside the team."""
    private = setting("private")
    if not private or code is None:
        return
    denied = []
    for name in ("settings.json", "settings.local.json"):
        there = Path(code) / ".claude" / name
        denied += ((json.loads(there.read_text()).get("permissions") or {}).get("deny") or []) if there.exists() else []
    missing = [p for p in private if deny_rule(p) not in denied]
    if missing:
        out("FAULT", f"no deny rule for the private folder{'s' if len(missing) > 1 else ''} {', '.join(missing)} in {code}/.claude/settings.local.json: the owner runs the installer with --role <role> again, which adds it")
    else:
        out("ok", f"each of {len(private)} private folders has a deny rule in this folder")
    if (Path(code).parent / ".codex-role").is_file():
        out("NOTE", "Codex native reads and child programs also need sandbox denials. Verify private folders "
                    "with the active role profile before work; the shared shell guard alone cannot attest to them.")
    team = ROOT.parent.parent
    beside = [p for p in private if Path(p).resolve().parent == team.resolve() or Path(p).resolve().parent == team.parent.resolve()]
    if beside:
        out("NOTE", f"{', '.join(beside)} lies beside the folders of the team ({team}): moved to another place it cannot be met by a search that starts too high")


def deny_rule(folder):
    """The rule of the product that denies reading an absolute folder; setup.sh --role writes the same."""
    return f"Read(/{folder.rstrip('/')}/**)"
