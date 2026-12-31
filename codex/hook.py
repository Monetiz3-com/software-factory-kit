"""Translate Codex hook events to the installed kit scripts."""
import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPTS = {"SessionStart": "session-start", "UserPromptSubmit": "turn-start",
           "PreToolUse": "guard", "Stop": "stop-check", "PreCompact": "pre-compact"}


def main():
    event = sys.argv[1]
    payload = json.load(sys.stdin)
    root = Path(__file__).resolve().parents[1]
    env = {k: v for k, v in os.environ.items() if k not in ("TEAM_ROLE", "TEAM_STATE_DIR")}
    env["CLAUDE_PROJECT_DIR"] = str(root)
    if event == "PreToolUse" and payload.get("tool_name") == "apply_patch":
        patch = payload.get("tool_input", {}).get("command")
        if not isinstance(patch, str):
            print("Factory guard could not read the patch.", file=sys.stderr)
            return 2
        prefixes = ("*** Add File: ", "*** Update File: ", "*** Delete File: ", "*** Move to: ")
        paths = [line.split(": ", 1)[1] for line in patch.splitlines() if line.startswith(prefixes)]
        if not paths:
            print("Factory guard could not identify the patch destinations.", file=sys.stderr)
            return 2
        for path in paths:
            probe = dict(payload, tool_name="Write", tool_input={"file_path": path})
            result = subprocess.run(["bash", root / ".claude/hooks/guard.sh"], cwd=root,
                                    env=env, input=json.dumps(probe), text=True)
            if result.returncode:
                return 2
        return 0
    if event == "PreToolUse":
        args = payload.get("tool_input", {})
        command = args.get("command", args.get("cmd"))
        if not isinstance(command, str):
            print("Factory guard could not read the shell command.", file=sys.stderr)
            return 2
        payload.update(tool_name="Bash", tool_input={"command": command})
        if args.get("workdir"):
            payload["cwd"] = str(Path(payload.get("cwd", root)) / args["workdir"])
    result = subprocess.run(["bash", root / ".claude/hooks" / (SCRIPTS[event] + ".sh")],
                            input=json.dumps(payload), capture_output=True, text=True,
                            cwd=root, env=env)
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr)
    if result.returncode:
        return 2
    if event in ("SessionStart", "UserPromptSubmit") and result.stdout.strip():
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event,
                                                "additionalContext": result.stdout.strip()}}))
    elif result.stdout.strip():
        print(result.stdout.rstrip(), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
