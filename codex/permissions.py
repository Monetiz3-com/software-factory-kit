"""Print an operator-reviewable local-origin permission profile for one installed role."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


# What another account of this computer, or another role, must not read through a tool of this role.
PRIVATE = ("auth.json", "history.jsonl", "sessions", "archived_sessions")


def own_file(origin, branch):
    """A branch that Git packed away has no file of its own, and only a file can be closed. Write it, as Git itself
    would, with the value the branch has. Nothing moves."""
    ref = origin / "refs/heads" / branch
    found = subprocess.run(["git", "-C", origin, "rev-parse", "-q", "--verify", f"refs/heads/{branch}"],
                           capture_output=True, text=True).stdout.strip()
    if not found or ref.exists():
        return
    ref.parent.mkdir(parents=True, exist_ok=True)
    lock = ref.with_name(ref.name + ".lock")
    with lock.open("x") as file:
        file.write(found + "\n")
    lock.rename(ref)


def profile(folder, private=()):
    """Folders are writable and single files in them are closed. The sandbox of Linux mounts each path by itself: it
    cannot open a file that does not exist yet, such as a lock of Git, and Git cannot replace a file that is mounted alone."""
    folder = folder.resolve()
    state, code = folder / "state", folder / "code"
    role = (state / ".role").read_text().strip()
    if role != folder.name or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", role):
        raise ValueError("Select the installed role's folder")
    git = lambda *words: subprocess.check_output(["git", "-C", code, *words], text=True).strip()
    common = (code / git("rev-parse", "--git-common-dir")).resolve()
    if common != code / ".git":
        raise ValueError(f"The code folder shares its Git data with {common}. Give each role a copy of its own: setup --role")
    # Codex closes the Git data of each writable folder unless a rule names that place itself: the records are a linked worktree.
    records = Path(subprocess.check_output(["git", "-C", state, "rev-parse", "--absolute-git-dir"], text=True).strip()).resolve()
    if common not in records.parents:
        raise ValueError(f"The state folder is no worktree of {code}")
    origin = Path(git("remote", "get-url", "origin"))
    if not origin.is_absolute() or not (origin / "objects").is_dir():
        raise ValueError("This profile is for a local bare origin. Configure hosted access with your operator.")
    origin = origin.resolve()
    shared = subprocess.run(["git", "-C", origin, "show", "team-state:config.json"], capture_output=True, text=True)
    config = json.loads(shared.stdout if shared.returncode == 0 else (state / "config.json").read_text())   # this folder may be behind
    main = (config.get("merge") or {}).get("main") or "main"
    queue = Path(os.environ.get("KIT_GATE_DIR", f"/tmp/kit-gate-{os.getuid()}")).resolve()
    for path in (folder / "copies", folder / "tmp", queue):   # only a folder that exists can be opened
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    own_file(origin, main)
    rules = {path: "write" for path in (state, folder / "copies", folder / "tmp", queue, common, records, origin / "objects", origin / "refs/heads")}
    joins = "merger" if "merger" in (config.get("roles") or {}) else "coordinator"
    if role == joins:
        # Git locks HEAD beside the branch it points at, so who moves the development branch needs the folder itself.
        rules[origin] = "write"
        rules.update({origin / name: "read" for name in ("config", "HEAD", "hooks", "info")})
    # Settings and hooks of Git start programs, also outside this sandbox. The merged branch belongs to the owner.
    rules.update({common / "config": "read", common / "hooks": "read", code / ".claude/hooks": "read",
                  origin / "refs/heads" / main.split("/")[0]: "read"})
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()
    closed = [home / name for name in PRIVATE] + [Path(p).expanduser().resolve() for p in [*(config.get("private") or []), *private]]
    rules.update(dict.fromkeys(closed, "deny"))
    name = "factory-" + role
    lines = [f"[permissions.{name}.filesystem]", '":root" = "read"', '":workspace_roots" = "write"']
    lines += [f"{json.dumps(str(path))} = {json.dumps(right)}" for path, right in rules.items()]
    return "\n".join([*lines, f"[permissions.{name}.network]", "enabled = false"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--private", action="append", default=[], metavar="DIR")
    args = parser.parse_args()
    try:
        print(profile(args.folder, args.private))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
