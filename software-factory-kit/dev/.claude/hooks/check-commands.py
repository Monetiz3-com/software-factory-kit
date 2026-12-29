#!/usr/bin/env python3
"""Checks that every `team.py ...` command named in the rules file and the skill files exists, is written with its
role, and uses only options the tool has (--dry-run belongs to every command). A script among the files (.py, .sh) is read for
what it prints: each command it advises is filled with example values and read by the tool itself, each setting it advises is
asked of the check that the tool makes, and a line that would show a {name} nobody filled in is named.
Usage: check-commands.py [<folder of team.py> [<rules file and skill files...>]]     Exit 1 when a command is wrong.
Without the folder it uses ../state beside the repository (in the kit: team-state) when that holds team.py.
Without files it reads the project's own: the rules file named in the settings (CLAUDE.md when none is), every
skill file and every checker agent."""
import argparse
import ast
import contextlib
import glob
import io
import json
import os
import re
import subprocess
import sys

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
tool, files = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else (next(
    (d for d in (os.path.join(root, "..", "state"), os.path.join(root, "..", "team-state")) if os.path.isfile(os.path.join(d, "team.py"))), ""), [])
if not os.path.isfile(os.path.join(tool, "team.py")):
    print(f"Give the folder that holds team.py (the state tool): {os.path.basename(sys.argv[0])} <folder> [<files>]   In a project that is ../state; in the kit, team-state.")
    sys.exit(2)
if not files:
    asked = subprocess.run([sys.executable, os.path.join(tool, "team.py"), "setting", "--get", "rules"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    rules = asked.stdout.strip() or "CLAUDE.md"   # the name of the rules file, from the one table of settings
    files = [os.path.join(root, rules)] + sorted(glob.glob(root + "/.claude/skills/**/*.md", recursive=True)) + sorted(glob.glob(root + "/.claude/agents/*.md"))
usage = {}
# What the tool asks beyond the usage line: with this option, and without that one, the command also needs these.
TOGETHER = [("lesson", "--text", ("--refuse", "--as probe", "--as gate", "--as setting"), ("--check", "--scope")), ("lesson", "--scope all", "", ("--cost",)), ("owner", "--ask", "", ("--recommend", "--default")),
            ("finish", "--ref pr=", "", ("--ref commit=",))]


def shape(cmd):
    if cmd not in usage:
        out = subprocess.run([sys.executable, f"{tool}/team.py", cmd, "-h"], capture_output=True, text=True)
        usage[cmd] = None if out.returncode else " ".join(re.split(r"\n(?:options|optional arguments):", out.stdout)[0].split())
    return usage[cmd]


HOLE = "<%s>"   # what stands in a printed line for a value that is known only when it is printed


def parts_of(node, second, pieces):
    """What an expression prints, with a <hole> for each value; of an "a if x else b" the one or the other. None: no text.
    `pieces`: the texts of this file that have a name and are put together with others."""
    if isinstance(node, ast.Name) and node.id in pieces:
        return parts_of(pieces[node.id], second, {k: v for k, v in pieces.items() if k != node.id})
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(parts_of(one, second, pieces) or "" for one in node.values)
    if isinstance(node, ast.FormattedValue):
        said = parts_of(node.value, second, pieces)
        name = node.value.attr if isinstance(node.value, ast.Attribute) else getattr(node.value, "id", "value")
        return said if said is not None else "coordinator" if name == "HUB" else HOLE % name
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = parts_of(node.left, second, pieces), parts_of(node.right, second, pieces)
        return None if left is None and right is None else (HOLE % "value" if left is None else left) + (HOLE % "value" if right is None else right)
    if isinstance(node, ast.IfExp):
        return parts_of(node.orelse if second else node.body, second, pieces)
    return None


def printed_py(text):
    """[(line, text, the {name} in it that nobody fills in)] of the texts in a Python source."""
    tree, out = ast.parse(text), []
    outer = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    filled = {word.arg for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "format" for word in n.keywords}   # {role} in a table that .format(role=...) fills in
    given = [pair for n in ast.walk(tree) if isinstance(n, ast.Assign) for t in n.targets
             for pair in (zip(t.elts, n.value.elts) if isinstance(t, ast.Tuple) and isinstance(n.value, ast.Tuple) else [(t, n.value)])]
    names = [n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)] + [n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)]
    pieces = {t.id: value for t, value in given if isinstance(t, ast.Name) and names.count(t.id) == 1 and isinstance(value, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.IfExp))}
    joined = {id(pieces[n.id]) for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in pieces and isinstance(n.ctx, ast.Load) and isinstance(outer.get(id(n)), (ast.FormattedValue, ast.BinOp))}

    def assigned(node):
        while node is not None and not isinstance(node, (ast.Assign, ast.Call, ast.FunctionDef)):
            node = outer.get(id(node))
        return isinstance(node, ast.Assign)
    for node in ast.walk(tree):
        above = outer.get(id(node))
        if isinstance(node, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.IfExp)) and not isinstance(above, (ast.JoinedStr, ast.FormattedValue, ast.BinOp, ast.IfExp)):
            for said in {parts_of(node, False, pieces), parts_of(node, True, pieces)} - {None} if not isinstance(above, ast.Expr) and id(node) not in joined else ():   # a text that stands alone describes the code and is not printed
                out.append((node.lineno, said, ""))
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and not isinstance(above, (ast.Expr, ast.JoinedStr)):
            form = isinstance(above, ast.Attribute) and above.attr in ("format", "format_map")
            hole = re.search(r"(?<![{$\\\\\w])\{[A-Za-z_][\w.]*(\[[^\]{}]*\])*\}(?!\})", node.value)
            if hole and not form and not (assigned(node) and hole.group(0)[1:-1] in filled) and " " in node.value:
                out.append((node.lineno, "", hole.group(0)))
    return out


def printed_sh(text):
    """The same of a shell script: its lines without comments, a <hole> for each variable."""
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.lstrip().startswith("#"):
            line = re.sub(r"\$\([^()]*\)|\$\{[^{}]*\}|\$\w+", lambda m: HOLE % (re.sub(r"\W", "", m.group(0)).lower() or "value"), line.replace('\\"', '"').replace("\\`", "`"))
            out.append((number, line, ""))
    return out


class Unfit(Exception):
    """The tool does not take this command."""


def forms():
    """The parser of the tool itself, one for each command."""
    sys.path.insert(0, os.path.abspath(tool))
    sys.dont_write_bytecode = True
    import team
    return next(a for a in team.parser()._actions if isinstance(a, argparse._SubParsersAction)).choices


WORD = re.compile(r"""\s*("[^"]*"|'[^']*'|\{[^{}]*\}|[^\s`<>"']*(?:<[^<>]*>[^\s`<>"']*)+|[^\s`]+)""")


def example(word, action=None):
    """A value for what a printed command leaves open."""
    word = word.strip("\"'")
    if action is not None and action.choices:
        return next((w for w in re.split(r"[|, ]+", word) if w in action.choices), word if not re.search("[<>|]|[.][.][.]", word) else list(action.choices)[0])
    if action is not None and action.type is int:
        return word if word.isdigit() else "5" if re.search("[<>]|^N+$|[.][.][.]", word) else word
    return re.sub(r"<[^<>]*>", "example", word)


def read_command(form, text):
    """The words of one printed command, as far as they belong to it: (words, what follows, was it written out)."""
    flags = {flag: a for a in form._actions for flag in a.option_strings}
    places, words, at, given = [a for a in form._actions if not a.option_strings], [], 0, False
    while True:
        got = WORD.match(text, at)
        if not got or "\n" in got.group(0):
            break
        raw = got.group(1)
        word = raw if raw[0] in "\"'{" else raw.rstrip(",;:.)`")
        ends = word != raw
        if word.startswith("--"):
            flag, eq, value = word.partition("=")
            if flag == "--":   # a command of the project follows
                break
            if flag not in flags:
                raise Unfit(f"it has no option {flag}")
            given, action = True, flags[flag]
            words.append(flag)
            at = got.end()
            if action.nargs != 0 and not ends:
                got = WORD.match(text, at) if not eq else None
                if got is None and not eq:
                    raise Unfit(f"{flag} has no value")
                raw = value if eq else got.group(1)
                word = raw if raw[0] in "\"'{" else raw.rstrip(",;:.)`")
                ends, at = word != raw, at if eq else got.end()
                words.append(example(word, action))
        elif places and places[0].nargs != argparse.REMAINDER and (raw[0] == "<" or re.fullmatch(r"[A-Z]?\d+|NN|<.*>|[a-z]+-[a-z0-9]+|coordinator|reviewer|builder|merger|example", word) or places[0].choices and word in places[0].choices):
            words.append(example(word, places.pop(0)))
            at = got.end()
        else:
            break
        if ends:
            break
    return words, text[at:], given and "..." not in text[:at + 5]


def advised(form, text):
    """Every way the printed line gives: the command, and the same with what an "or --option value" beside it changes."""
    words, rest, whole = read_command(form, text)
    out = [(words, whole)]
    for other in re.finditer(r"\bor `?(?=(--[a-z].*))", rest.split("team.py")[0]):
        try:
            more = read_command(form, other.group(1))[0]
        except Unfit:   # the options of another program
            continue
        changed, kept, at = {w for w in more if w.startswith("--")}, [], 0
        while at < len(words):
            step = 2 if words[at].startswith("--") and at + 1 < len(words) and not words[at + 1].startswith("--") else 1
            kept += [] if words[at] in changed else words[at:at + step]
            at += step
        out.append((kept + more, whole))
    return out


def unfit(cmd, words, whole):
    """Why the tool does not take this command, or "". A command that is only named ("record it with team.py decide") is asked for its name alone."""
    if not whole:
        return ""
    said = io.StringIO()
    try:
        with contextlib.redirect_stderr(said):
            FORMS[cmd].parse_args(words)
    except SystemExit:
        return said.getvalue().strip().splitlines()[-1].split("error: ")[-1]
    if cmd != "setting" or "--key" not in words or "example" in words[words.index("--key") + 1]:
        return ""
    if "--value" not in words[:-1]:
        return "--key and --value belong together"
    from team_core import Refused
    from team_settings import setting_check
    key, value = (words[words.index(flag) + 1] for flag in ("--key", "--value"))
    with contextlib.suppress(ValueError):
        value = json.loads(value)
    try:
        setting_check(key, value)   # the check that the command itself makes; it writes nothing
    except Refused as why:   # a value that is known only when the line is printed is not judged; its key is
        return "" if value == "example" and "is not a setting this version reads" not in str(why) else f"REFUSED {why}"
    return ""


FORMS = {}
sources = [f for f in files if f.endswith((".py", ".sh"))]
faults, named = 0, set()
if files:
    FORMS = forms()
    from team_short import shorten
for path in files:
    text = open(path, encoding="utf-8").read()
    lines = printed_py(text) if path.endswith(".py") else printed_sh(text) if path.endswith(".sh") else [(n, line, "") for n, line in enumerate(text.splitlines(), 1)]
    for number, line, hole in lines:
        whys = [f"the line shows {hole}: nothing is filled in there (an f is missing before that piece of the text)"] if hole else []
        for found in re.finditer(r"team\.py (?:--dry-run )?([a-z]+(?:-[a-z]+)*)(?=[^\w=-]|$)", line):
            cmd = found.group(1)
            if cmd not in FORMS:
                whys += [f"team.py {cmd}: there is no such command"] if path in sources and re.match(r" +(--|<|coordinator\b)", line[found.end():]) else []   # of a document the check below says it
                continue
            try:
                ways = advised(FORMS[cmd], line[found.end():].split("\n")[0])
            except Unfit as why:
                ways, whys = [], whys + ([f"team.py {cmd}: {why}"] if path in sources else [])
            short = shorten("word " * 60 + line, 90) if path in sources else line   # however little room there is, a command stays whole
            for words, whole in ways[:1]:
                gone = [w for w in words if w in line and w not in short]
                whys += [f"team.py {cmd}: a shortened text loses {gone[0]} of this command (team_short.py)"] if gone else []
            for words, whole in ways:
                why = unfit(cmd, words, whole) if path in sources or cmd == "setting" else ""
                whys += [f"team.py {cmd} {' '.join(words)}: {why}"] if why else []
        for why in whys:
            if (path, number, why) not in named:
                named.add((path, number, why))
                faults += 1
                print(f"FAIL  {path}:{number}: {why}")
for path in [f for f in files if f not in sources]:
    for number, line in enumerate(open(path).read().splitlines(), 1):
        for found in re.finditer(r"team\.py (?:--dry-run )?([a-z]+(?:-[a-z]+)*)((?: +[^ `|]+)*)", line):
            cmd, rest = found.group(1), found.group(2).split()
            text = shape(cmd)
            if text is None:
                why = "there is no such command"
            elif "[writer]" in text and rest and (rest[0].startswith("--") or rest[0] == "..." or cmd == "clear" and len([r for r in rest if not r.startswith("--")]) < 2):
                why = f"the role that writes comes first: team.py {cmd} coordinator ... (the form without it is read until 3.2)"
            elif "[role]" not in text and re.search(r" role( task)?$", text.rstrip()):   # a command whose role may be left out says [role]
                why = "" if not rest or not rest[0].startswith("--") else "the role is missing after the command"
            else:
                why = ""
            said = " ".join(rest)
            for name, given, but, needs in TOGETHER:   # "..." alone says that something is left out
                lacks = [n for n in needs if n not in said] if name == cmd and given in said and not any(b in said for b in ([but] if isinstance(but, str) else but) if b) and "..." not in rest else []
                if lacks and not why:
                    why = f"it is refused without {' and '.join(lacks)}"
            for flag in [r for r in rest if r.startswith("--") and r != "--dry-run"]:
                if text and flag.split("=")[0] not in text and not why:
                    why = f"it has no option {flag}"
            if why:
                faults += 1
                print(f"FAIL  {path}:{number}: team.py {cmd}: {why}")
print(f"{faults} wrong commands in {len(files)} files.")
sys.exit(1 if faults else 0)
