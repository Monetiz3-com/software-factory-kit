#!/usr/bin/env python3
"""check_safe.py <script or folder>...: the removal rules of the kit's shell scripts.
  A script sets `set -u`, so an unset name stops it and never becomes an empty name.
  A folder is removed only by the function clean(), which removes a folder that mktemp made and refuses every other name.
  A script with pipefail pipes nothing into head.
  A script uses only what bash 3.2 can read, the bash of macOS.
  A temporary file or folder is made in ${TMPDIR:-/tmp}, or inside a folder the script made: a fixed /tmp is blocked on some computers.
  A suite puts the stand-ins for outside programs (test_outside.py) first on its PATH, right after its own folder is made.
  An error of git is never read as "nothing there": no script tests the output of git in the call itself (its failure prints nothing either), and none
  asks for FETCH_HEAD, which each folder has for itself: a fetch and a comparison name the branch in full.
  No line is cut at a number of signs (cut -c1-300): a command in it would be cut too. team_short.py <most> takes the words away and keeps it whole.
  No exit trap removes by itself, and no line outside clean() removes a folder named by a variable.
check_safe.py --try <script> <folder>...: what the script's clean() would do with each folder; nothing is removed.
Ends with "N scripts, M faults"."""
import glob, os, re, subprocess, sys

HEAD = "clean() { "


NEWER = ((r"\b(declare|local|typeset) -[a-zA-Z]*[An]\b", "a named array or a name reference"), (r"\b(mapfile|readarray|coproc)\b", "mapfile, readarray, coproc"),
         (r"\$\{\w+(,,?|\^\^?)\}", "${x,,} and ${x^^}"), (r"&>>|\|&", "&>> and |&"), (r"\bwait -n\b", "wait -n"), (r"\$\{?(BASHPID|EPOCHSECONDS|EPOCHREALTIME)\b", "a variable of a later bash"),
         (r"\$\{\w+\[-\d+\]\}", "a negative index"), (r"\[\[ -v\b", "[[ -v"), (r"(?<!\\)\$\\\|", "$ before \\| in a plain grep, which macOS does not take for the end of the line: grep -E and |"), (r"\bsed -i(?![.\w])", "sed -i without a suffix, which macOS reads otherwise"), (r";;?&[ \t]*$", ";& and ;;&"))


def code_of(text):
    """The lines of a script; a comment and a line of a here-document, which is data, are empty."""
    code, end = [], None
    for line in text.splitlines():
        if end is not None:
            end = None if line.strip() == end else end
            code.append("")
            continue
        code.append("" if line.lstrip().startswith("#") else line)
        begins = re.search(r"(?<![<\\])<<-?\s*[\"'\\]?([A-Za-z_]\w*)[\"']?(?!.*\$\{NL\})", line)
        end = begins.group(1) if begins and code[-1] else None
    return code


def too_new(text):
    """[(line, why)]: what bash 3.2, the bash of macOS, cannot read. A here-document or a case with a lone ) inside $( ) are the two it reads
    wrong without a word, and the script ends far from the place."""
    whole, found = "\n".join(code_of(text)), []
    place = lambda at: whole.count("\n", 0, at) + 1
    inside = r"(?<!\\)\$\((?!\()(?:[^()]|\([^()]*\))*?"
    found += [(place(m.end()), "a here-document inside $( ): put the program in a function and call it there") for m in re.finditer(inside + r"(?<!<)<<-?\s*[\"'\\]?[A-Za-z_]", whole)]
    found += [(place(m.end()), "a case inside $( ) with a lone ): write (word) in it, or a function") for m in re.finditer(inside + r"\bcase\s[^()\n]*\sin\s+[^()\s][^()\n]*\)", whole)]
    return found + [(place(m.start()), why) for form, why in NEWER for m in re.finditer(form, whole, re.M)]


def faults(path):
    name, text, out = os.path.basename(path), open(path).read(), []
    code = code_of(text)
    if name not in ("lib.sh", "limits.sh") and not re.search(r"^set -[a-z]*u", text, re.M):   # both are read by scripts that set the option
        out.append(f"BAD {name}: no set -u")
    if name != "check_safe.py":
        out += [f"BAD {name}:{n}: {why}" for n, why in too_new(text)]
    if HEAD in text and name not in ("setup.sh", "checks.sh", "run.sh") and not re.search(r"made\)\"[^\n]*\n(#[^\n]*\n)*PATH=\"\$\(python3 [^\n]*test_outside\.py\" [^\n]*\|\| exit", text):
        out.append(f"BAD {name}: the stand-ins of test_outside.py are not first on its PATH, so a test could reach a real service")
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith(HEAD) or line.lstrip().startswith("#") or line.startswith("printf '#!"):   # the last: a script that a test writes, as text
            continue
        if re.search(r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+[^|;&]*\$", line) and "git rm" not in line:
            out.append(f"BAD {name}:{n}: removes a folder named by a variable outside the cleanup function")
        if re.search(r"\(mktemp(?! (-d )?[\"']\$)|(>|\bmkdir( -p)?) *\"?/tmp\b", code[n - 1]):
            out.append(f"BAD {name}:{n}: a temporary file outside ${{TMPDIR:-/tmp}}")
        if "FETCH_HEAD" in code[n - 1]:
            out.append(f"BAD {name}:{n}: FETCH_HEAD belongs to one folder and one fetch: fetch into refs/remotes/origin/<branch> and name that")
        if HEAD not in text and not name.startswith("test-") or name in ("setup.sh", "checks.sh"):
            for call in re.finditer(r"\[ -[zn] \"\$\(git (?!(?:-C \S+ )?config )[^)]*", code[n - 1]):
                out.append(f"BAD {name}:{n}: a git that fails prints nothing, and this test reads that as an answer: {call.group(0)[:80]}")
        if re.search(r"\bcut -c ?-?(1-)?\d{3,}|:0:\d{3,}\}", code[n - 1]) and not name.startswith("test-") and name not in ("attack.sh", "selftest.sh", "test_tools.sh", "e2e.sh"):
            out.append(f"BAD {name}:{n}: a line is cut at a number of signs, which goes through a command that somebody types: team_short.py <most> keeps it whole")
        if re.search(r"\btrap\s+'[^']*\brm ", line):
            out.append(f"BAD {name}:{n}: an exit trap that removes by itself")
        if re.search(r"^set -[a-z]*o pipefail|^set -o pipefail", text, re.M) and re.search(r"\|\s*head\b", line):
            out.append(f"BAD {name}:{n}: head closes the pipe early, and with pipefail that ends the script without a word; sed -n '1,30p' reads to the end")
    return out


def attempt(script, folders):
    line = next((l for l in open(script).read().splitlines() if l.startswith(HEAD) and l.rstrip().endswith("}")), None)
    if line is None:
        print(f"NO clean FUNCTION in {script}"); return 1
    body = 'rm() { echo "REMOVED $*"; }\n' + line + '\nclean "$@" 2>&1\n'   # rm is a line of text here
    print(subprocess.run(["bash", "-c", body, "try"] + folders, stdout=subprocess.PIPE, universal_newlines=True).stdout, end="")
    return 0


def main(args):
    if args[:1] == ["--try"]:
        return attempt(args[1], args[2:])
    paths = []
    for a in args:
        paths += sorted(glob.glob(os.path.join(a, "*.sh"))) if os.path.isdir(a) else [a]
    bad = [f for p in paths for f in faults(p)]
    for p in (p for a in args if os.path.isdir(a) for p in sorted(glob.glob(os.path.join(a, "*.py")))):
        text = open(p).read()
        if "tempfile." in text and re.search(r"\bFAIL\b|at fault", text) and "\n    test_outside.block()\n" not in text and not p.endswith(("check_safe.py", "test_outside.py")):
            bad.append(f"BAD {os.path.basename(p)}: it does not call test_outside.block(), so a test could reach a real service")
    for head in (HEAD, "made() { "):   # each script stands alone, so it carries its own copy: the copies never differ
        texts = {l for p in paths for l in open(p).read().splitlines() if l.startswith(head)}
        bad += [f"BAD {head.split('(')[0]}: {len(texts)} different texts of this function in the scripts"] if len(texts) > 1 else []
    print("\n".join(bad + [f"{len(paths)} scripts, {len(bad)} faults."]))
    return 1 if bad or not paths else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) if sys.argv[1:] else (print(__doc__) or 2))
