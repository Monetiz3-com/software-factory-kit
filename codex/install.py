#!/usr/bin/env python3
"""Enable Codex in an installed Software Factory Kit development checkout."""
import argparse
import hashlib
import tempfile
import shutil
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def backup(root, paths, target):
    if target.exists():
        return
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        saved = Path(temp) / "before"
        saved.mkdir()
        names = []
        for path in sorted(paths):
            rel = path.relative_to(root)
            names.append(str(rel))
            if path.exists() or path.is_symlink():
                dest = saved / "files" / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest, follow_symlinks=False)
        (saved / "paths.json").write_text(json.dumps(names))
        saved.rename(target)


def restore(root, target):
    for name in json.loads((target / "paths.json").read_text()):
        path, saved = root / name, target / "files" / name
        if any(parent.is_symlink() for parent in path.parents if root in parent.parents):
            raise ValueError(f"Linked destination directory: {path}")
        if path.exists() or path.is_symlink():
            after = target.parent / "after" / name
            after.parent.mkdir(parents=True, exist_ok=True)
            path.rename(after)
        if saved.exists() or saved.is_symlink():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, path, follow_symlinks=False)


def install(root, rules, snapshot=None):
    root = root.resolve()
    kit = root / ".claude"
    if not (kit / "kit-version").is_file() or not (root / rules).is_file():
        raise ValueError("Run kit setup first and supply its installed rules file.")
    manifest = root / ".codex/factory-managed.json"
    previous = json.loads(manifest.read_text()) if manifest.exists() else {}
    files = {}
    links = {}
    for skill in sorted((kit / "skills").glob("*/SKILL.md")):
        dest = root / ".agents/skills" / skill.parent.name
        links[dest] = os.path.relpath(skill.parent, dest.parent)
    if not links:
        raise ValueError("No installed role skills found.")
    for checker in (kit / "agents").glob("*.md"):
        header, body = checker.read_text().split("---\n", 2)[1:]
        fields = dict(line.split(": ", 1) for line in header.splitlines() if ": " in line)
        values = {"name": fields["name"], "description": fields["description"],
                  "sandbox_mode": "read-only", "developer_instructions": body.strip()}
        files[root / ".codex/agents" / (checker.stem + ".toml")] = "".join(
            f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in values.items())
    files[root / ".codex/factory-hook.py"] = (HERE / "hook.py").read_text()
    files[root / ".codex/start-role"] = (HERE / "start-role").read_text()
    hooks_file = root / ".codex/hooks.json"
    old = hooks_file.read_text() if hooks_file.exists() else "{}"
    config = json.loads(old)
    hooks = config.setdefault("hooks", {})
    for event, timeout in [("SessionStart", 150), ("UserPromptSubmit", 60), ("PreToolUse", 90),
                           ("Stop", 3600), ("PreCompact", 30)]:
        group = {"hooks": [{"type": "command", "timeout": timeout,
                            "command": 'python3 "$(git rev-parse --show-toplevel)/.codex/factory-hook.py" ' + event}]}
        if event == "PreToolUse":
            group["matcher"] = "^(Bash|apply_patch)$"
            legacy = dict(group, matcher="^Bash$")
            hooks[event] = [g for g in hooks.get(event, []) if g != legacy]
        groups = hooks.setdefault(event, [])
        groups[:] = [g for g in groups if g != group] + [group]
    agents = root / "AGENTS.md"
    original = agents.read_text() if agents.exists() else ""
    marker = "<!-- software-factory-kit:codex -->"
    rule_line = ("Follow the project team rules above." if rules == "AGENTS.md" else
                 f"Read the project team rules in `{rules}` before acting.")
    section = f"""{marker}
## Software Factory Kit in Codex

{rule_line} Load your role skill and
`task-loop` from .agents/skills. Work from your assigned code checkout with its
sibling state folder. The kit hooks and state commands use the shared .claude
scripts. Review the project hooks in Codex before starting a role turn.
Use the role's Codex model selected at launch. Use a separate read-only
checker for independent spec or design reviews. For CLI dispatch, run the installed
launcher against the team folder with an explicit --max-turns limit.
"""
    legacy = section.replace("For CLI dispatch, run the installed\nlauncher against the team folder with an explicit --max-turns limit.", "In CLI sessions, report\nWAKE lines to the operator for dispatch to the named role.")
    if legacy in original and legacy != section:
        original = original.replace(legacy, section, 1)
        files[agents] = original
    if marker in original and section not in original:
        raise ValueError("Existing Codex team instructions differ. Reconcile AGENTS.md first.")
    digests = {str(p.relative_to(root)): hashlib.sha256(data.encode()).hexdigest()
               for p, data in files.items() if p != agents}
    files[manifest] = json.dumps(digests, indent=2, sort_keys=True) + "\n"
    # Check every managed path before writing any. Existing project settings survive.
    for path in [*files, *links, hooks_file, agents]:
        if any(parent.is_symlink() for parent in path.parents if parent != root and root in parent.parents):
            raise ValueError(f"Linked destination directory: {path}")
        if path in links and path.is_symlink() and os.readlink(path) == links[path]:
            continue
        if path.is_symlink() or (path.exists() and (not path.is_file() or path in links)):
            raise ValueError(f"Destination already in use: {path}")
        if path in files and path.exists() and path.read_text() != files[path]:
            if path in (manifest, agents):
                continue
            key = str(path.relative_to(root))
            prior = previous.get(key)
            if key == ".codex/factory-hook.py" and prior is None:
                prior = "90200ca136136003a7cc5335b697e31f0a90888cd4ee34a2c4c9a56c475ff04b"
            if hashlib.sha256(path.read_bytes()).hexdigest() != prior:
                raise ValueError(f"Existing file differs: {path}")
    files[hooks_file] = json.dumps(config, indent=2) + "\n"
    if marker not in original:
        files[agents] = original + ("\n\n" if original else "") + section
    if snapshot:
        backup(root, set(files) | set(links), snapshot)
    for path, data in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text() != data:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as tmp:
                try:
                    tmp.write(data)
                    tmp.flush()
                    os.chmod(tmp.name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
                    os.replace(tmp.name, path)
                finally:
                    if os.path.exists(tmp.name):
                        os.unlink(tmp.name)
    for path, target in links.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_symlink():
            path.symlink_to(target, target_is_directory=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--rules", default="CLAUDE.md")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--restore", type=Path)
    args = parser.parse_args()
    try:
        root = Path(subprocess.check_output(["git", "-C", args.repo, "rev-parse", "--show-toplevel"], text=True).strip())
        if args.restore:
            restore(root, args.restore)
        else:
            install(root, args.rules, args.snapshot)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Codex install stopped: {exc}\n")
    print(f"Codex files ready in {root}. Review and commit them on the development branch.")
