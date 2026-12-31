"""Print an operator-reviewable local-origin permission profile for one installed role."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def profile(folder, private=()):
    folder = folder.resolve()
    state, code = folder / "state", folder / "code"
    role = (state / ".role").read_text().strip()
    if role != folder.name or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", role):
        raise ValueError("Select the installed role's folder")
    git = lambda *words: subprocess.check_output(["git", "-C", code, *words], text=True).strip()
    common = (code / git("rev-parse", "--git-common-dir")).resolve()
    origin = Path(git("remote", "get-url", "origin"))
    if not origin.is_absolute() or not (origin / "objects").is_dir():
        raise ValueError("This profile is for a local bare origin. Configure hosted access with your operator.")
    config = json.loads((state / "config.json").read_text())
    main = (config.get("merge") or {}).get("main") or "main"
    queue = Path(os.environ.get("KIT_GATE_DIR", f"/tmp/kit-gate-{os.getuid()}")).resolve()
    roots = [state, folder / "copies", folder / "tmp", queue, origin / "objects", origin / "refs/heads"]
    # receive-pack locks HEAD too when updating the branch HEAD points at.
    roots.append(origin / "HEAD.lock")
    roots += [common / n for n in ["objects", "worktrees", "refs/heads", "refs/remotes", "logs/refs/heads",
                                   "logs/refs/remotes", "logs/HEAD", "index", "HEAD", "config", "FETCH_HEAD",
                                   "ORIG_HEAD", "COMMIT_EDITMSG", "MERGE_HEAD", "MERGE_MSG", "MERGE_MODE", "AUTO_MERGE"]]
    roots += [common / (n + ".lock") for n in ["index", "HEAD", "config", "packed-refs", "FETCH_HEAD",
                                               "ORIG_HEAD", "AUTO_MERGE", "shallow"]]
    name = "factory-" + role
    lines = [f"[permissions.{name}.filesystem]", '":root" = "read"', '":workspace_roots" = "write"']
    for path in roots:
        lines.append(f'{json.dumps(str(path))} = "write"')
    deny = [origin / "refs/heads" / main, origin / "refs/heads" / (main + ".lock")]
    deny.extend(Path(p).resolve() for p in [*(config.get("private") or []), *private])
    lines.extend(f'{json.dumps(str(path))} = "deny"' for path in dict.fromkeys(deny))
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
