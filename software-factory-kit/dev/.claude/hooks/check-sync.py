#!/usr/bin/env python3
"""Checks that the documents and the tool say the same, both ways.
From a document to the tool: every `team.py` command and its options, every setting, every stage and status of a task,
and every type of message that a document names exists in the tool.
From the tool to the guide: every command, setting, stage, type of message and state of an agent of the tool is named in the guide.
Usage: check-sync.py <folder of team.py> [--guide <file>] [<other documents>...]     Exit 1 when there is a difference.
Without documents it reads the project's own: the rules file, every skill file and every checker agent. Without
--guide only the first direction is checked, and the last line says so."""
import glob
import os
import re
import subprocess
import sys

args = sys.argv[1:]
guide = args.pop(args.index("--guide") + 1) if "--guide" in args and args.index("--guide") + 1 < len(args) else ""
args = [a for a in args if a != "--guide"]
tool, files = (args[0], args[1:]) if args else ("", [])
if not os.path.isfile(os.path.join(tool, "team.py")):
    print(f"Give the folder that holds team.py (the state tool): {os.path.basename(sys.argv[0])} <folder> [--guide <file>] [<documents>]   In a project that is ../state; in the kit, team-state.")
    sys.exit(2)
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.abspath(tool))
os.environ.setdefault("TEAM_STATE_DIR", os.path.abspath(tool))
import team   # noqa: E402  (the tool itself is the source of every name)
import team_agent   # noqa: E402
import team_chart   # noqa: E402
import team_core   # noqa: E402
import team_life   # noqa: E402
import team_settings   # noqa: E402

subs = next(a for a in team.parser()._actions if getattr(a, "choices", None) and isinstance(a.choices, dict)).choices
COMMANDS = {name: set(p._option_string_actions) | {"--dry-run"} for name, p in subs.items()}
SETTINGS, STEPS, STATUSES = set(team_settings.SETTINGS), list(team_core.STEPS), set(team_core.STATUSES)
TYPES, STATES = set(team_core.PROTOCOL), list(team_agent.STATES)
if not files and not guide:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    asked = subprocess.run([sys.executable, os.path.join(tool, "team.py"), "setting", "--get", "rules"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    files = [os.path.join(root, asked.stdout.strip() or "CLAUDE.md")] + sorted(glob.glob(root + "/.claude/skills/**/*.md", recursive=True)) + sorted(glob.glob(root + "/.claude/agents/*.md"))
files = ([guide] if guide else []) + [f for f in files if os.path.abspath(f) != os.path.abspath(guide or "-")]
diffs = []


def differ(path, number, text):
    diffs.append(f"DIFF  {path}:{number}: {text}")


def prose(path):
    """The numbered lines of a document without the files it carries whole: a fenced block of more than 30 lines is a file of the kit, not a sentence about the tool."""
    lines, out, block = open(path, encoding="utf-8", errors="replace").read().splitlines(), [], None
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            if block is None:
                block = []
            else:
                out += block if len(block) <= 30 else []
                block = None
        elif block is not None:
            block.append((number, line))
        else:
            out.append((number, line))
    return out + (block or [])


WORDS = "one two three four five six seven eight nine ten".split()
TABLE = {row.split("|")[1].strip(): row for row in team_chart.steps_table()[2:]}
# Words a document of the kit no longer uses, and what it says instead: one word for one thing. Looked for only with --guide, so a project's own words are free.
RETIRED = [(r"\b[Ss]tages?\b", "a card is at a 'step', the word of the tool"), (r"--verified\b", "nobody confirms a model: the session start records it"),
           (r"(?:BOARD\.md|board\.json)[^.|]*\b(?:becomes the source|(?:built|written|saved|shared) (?:on|at|with) every save)|Nobody; built on every save", "each computer builds the board, and it is not saved"),
           (r"\bWAITS FOR OWNER\b|\bOWED (?:model|person|plan-agreed)\b", "the list is 'WAITS FOR A PERSON'")]
FIRST = {s.split(" ", 1)[1].split()[0]: s for s in STEPS}   # the first word of a step name: the whole name
for path in files:
    if not os.path.isfile(path):
        differ(path, 0, "the file is not there")
        continue
    for number, line in prose(path):
        for found in re.finditer(r"team\.py (?:--dry-run )?([a-z]+(?:-[a-z]+)*)((?: +[^ `|)]+)*)", line):
            cmd, rest = found.group(1), found.group(2).split()
            stop = next((i for i, word in enumerate(rest) if word in ("&&", "||", ";", ">", "2>&1") or word.startswith((">", "2>", "$("))), len(rest))
            rest = rest[:stop + 1] if stop < len(rest) and rest[stop].endswith(";") else rest[:stop]   # what follows belongs to another command
            if cmd not in COMMANDS:
                differ(path, number, f"team.py {cmd}: the tool has no such command")
                continue
            for flag in [r.split("=")[0].rstrip(".,;:") for r in rest if r.startswith("--")]:
                if flag not in COMMANDS[cmd] and re.fullmatch(r"--[a-z][a-z-]*", flag):
                    differ(path, number, f"team.py {cmd}: the tool has no option {flag} for it")
        for found in re.finditer(r"(?:--key |setting --get |\bsettings? `)([a-z][a-z_]*)", line):
            if found.group(1) not in SETTINGS:
                differ(path, number, f"the setting {found.group(1)}: the tool has no such setting")
        for found in re.finditer(r"\b([1-8]) (" + "|".join(FIRST) + r")\b", line):
            want = STEPS[int(found.group(1)) - 1]
            if not line[found.start():].startswith(want):
                differ(path, number, f"the step '{line[found.start():found.start() + 30].strip()}': step {found.group(1)} of the tool is '{want}'")
        for found in re.finditer(r"\b(" + "|".join(WORDS[len(STEPS) - 3:]) + r") (?:numbered |ordered )?steps\b", line, re.I):
            if guide and found.group(1).lower() != WORDS[len(STEPS) - 1]:
                differ(path, number, f"'{found.group(0)}': a task has {len(STEPS)} steps in the tool")
        row = re.match(r"\| *([1-8]) *\| *(.+?) *\|", line)
        if row and f"{row.group(1)} {row.group(2)}" in STEPS and line.count("|") == 5 and line.strip() != TABLE[row.group(1)]:
            differ(path, number, f"the row of step {row.group(1)} is not the one of the tool, which says: {TABLE[row.group(1)]}")
        for pattern, say in RETIRED if guide and "UPGRADE" not in os.path.basename(path).upper() else []:   # what an upgrade replaces is named there by its old name
            for found in re.finditer(pattern, line):
                differ(path, number, f"'{found.group(0)[:60]}': {say}")
        for found in re.finditer(r"--step \"([^\"<$.]+)\"", line):
            if found.group(1) not in STEPS:
                differ(path, number, f"--step \"{found.group(1)}\": the tool has no such step")
        for found in re.finditer(r"--status (?:\"([^\"<]+)\"|([A-Z][a-z]+)\b)", line):
            if (found.group(1) or found.group(2)) not in STATUSES:
                differ(path, number, f"--status {found.group(1) or found.group(2)}: the tool has no such status")
        for found in re.finditer(r"--type ([a-z|]+)", line):
            for kind in [k for k in found.group(1).split("|") if k and k not in TYPES]:
                differ(path, number, f"--type {kind}: the tool has no such type of message")
if guide and os.path.isfile(guide):
    text = "\n".join(line for _, line in prose(guide))   # the guide's own sentences, not the files it carries
    for name in sorted(COMMANDS):
        if not re.search(r"team\.py (?:--dry-run )?" + re.escape(name) + r"(?![a-z-])", text):
            differ(guide, 0, f"the command team.py {name} of the tool is not named in the guide")
    for name in sorted(SETTINGS):
        if not re.search(r"(?<![a-z_])" + re.escape(name) + r"(?![a-z_])", text):
            differ(guide, 0, f"the setting {name} of the tool is not named in the guide")
    for name in STEPS + sorted(STATUSES):
        if name not in text:
            differ(guide, 0, f"the step or status '{name}' of the tool is not named in the guide")
    for name in sorted(TYPES):
        if not re.search(r"(?<![a-z-])" + re.escape(name) + r"(?![a-z-])", text):
            differ(guide, 0, f"the type of message {name} of the tool is not named in the guide")
    for name in STATES:
        if not re.search(r"(?<![a-z])" + re.escape(name) + r"(?![a-z])", text):
            differ(guide, 0, f"the state of an agent '{name}' of the tool is not named in the guide")
for line in diffs:
    print(line)
print(f"{len(diffs)} differences in {len(files)} files, " + ("both ways: every document against the tool, and the tool against the guide."
      if guide else "one way: every document against the tool (no guide was given, so the tool was not compared with it)."))
sys.exit(1 if diffs else 0)
