#!/usr/bin/env bash
# Checks the instruction files: every role's skill file follows the one template; in the kit's own files (--kit) no
# required step works on one code host only; and, in an installed project, no placeholder of the kit is left unfilled
# in the rules file, a skill, a checker agent or a hook script, and no line of the kit names the wrong branch.
# Usage: .claude/hooks/check-skills.sh [--installed <development branch> [<the rules file, when it is not CLAUDE.md>] | --kit]
# Without the option it asks the state tool for the project's settings (../state/team.py, or TEAM_STATE_DIR): when they
# exist the project is installed, and the development branch and the rules file are read from them.
set -u   # an unset variable stops the script; it never becomes an empty name
HOOKS="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HOOKS/../.." && pwd)"
cd "$HOOKS/../skills" || exit 2
FAIL=0; N=0; DEV=""; MAIN_FILE="CLAUDE.md"; HOST=""; TOOL="${TEAM_STATE_DIR:-$ROOT/../state}/team.py"
bad() { echo "FAIL  $1: $2"; FAIL=$((FAIL+1)); }
if [ "${1:-}" = "--installed" ]; then DEV="${2:-dev}"; MAIN_FILE="${3:-CLAUDE.md}"
elif [ "${1:-}" = "--kit" ]; then DEV=""   # the kit's own files, before an install: placeholders are expected
else
  if [ -f "$TOOL" ] && [ -f "${TOOL%team.py}config.json" ]; then DEV="$(python3 "$TOOL" setting --get merge.dev 2>/dev/null)"; DEV="${DEV:-dev}"   # asked from the one table of settings
    MAIN_FILE="$(python3 "$TOOL" setting --get rules 2>/dev/null)"; MAIN_FILE="${MAIN_FILE:-CLAUDE.md}"; fi; fi
for D in */; do
  R="${D%/}"; F="$R/SKILL.md"; N=$((N+1))
  [ -f "$F" ] || { bad "$R" "no SKILL.md"; continue; }
  [ "$(sed -n 2p "$F")" = "name: $R" ] || bad "$R" "line 2 must be 'name: $R'"
  grep -q '^description: ..*' "$F" || bad "$R" "no description"
  [ "$(wc -l < "$F")" -le 150 ] || bad "$R" "more than 150 lines"
  ! grep -qi 'helper' "$F" || grep -q 'team.py helper' "$F" || bad "$R" "speaks of a helper and does not name team.py helper, which prints the paragraph for its brief"
  [ "$R" != task-loop ] || { grep -q 'A helper commits and never publishes' "$F" && grep -q 'team.py copy <role> NN' "$F"; } || bad "$R" "does not hold the rules for a helper (it commits and never publishes, it works in a copy)"
  case "$R" in task-loop|product-manager|builder|reviewer) grep -q 'reads a language or a format' "$F" || bad "$R" "does not say what the bar is for code that reads a language or a format";; esac
  # The hand-over a skill shows is one the tool takes: a NOT PASS names its defects with their class, a first report its attacks.
  ! grep 'result "NOT PASS"' "$F" | grep -- '--ref commit=' | grep -v 'or "NOT PASS"' | grep -qv -- '--defect "' || bad "$R" "shows a NOT PASS without --defect \"<class>: ...\", which the tool refuses"
  [ "$R" != builder ] || ! grep -- 'team.py finish .*--result done' "$F" | grep -v -- '--fixed' | grep -qv -- '--attacked "' || bad "$R" "shows a first report without --attacked, which the tool refuses"
  [ "$R" = task-loop ] && continue
  for W in When Do Never "Done when" Records "If stuck" "Checked by"; do grep -q "^- \*\*$W:\*\* ..*" "$F" || bad "$R" "the card of the agent has no line '$W'"; done
  ! grep -q "^- \*\*Checked by:\*\* $R\b" "$F" || bad "$R" "is checked by itself"
  grep -q 'Load `task-loop`' "$F" || bad "$R" "does not load task-loop"
  grep -q '^## The same for every role' "$F" || bad "$R" "no section 'The same for every role'"
  for W in 'team.py status' 'team.py send' 'team.py search' 'team.py finish' 'team.py takeover'; do
    grep -q "$W" "$F" || bad "$R" "does not name $W"
  done
  grep -q '^## Records you write' "$F" || bad "$R" "no section 'Records you write'"
  grep -q '^## Project additions' "$F" || bad "$R" "no section 'Project additions'"
  [ "$R" != product-manager ] || grep -q 'a helper may draft lists from one finished list' "$F" || bad "$R" "does not say how lists are drafted side by side (a helper may draft lists from one finished list ...)"
  if [ "$R" = coordinator ]; then
    ! grep -q 'never a question to the owner' "$F" || bad "$R" "the coordinator is the one role that asks the owner; its table must not forbid it"
  else
    grep -q 'never a question to the owner in this chat' "$F" || bad "$R" "does not say that this role never asks the owner in its chat"
  fi
done
# The kit's own files (--kit, or no settings found): one code host, one tracker. A step that names a host's own tool
# says "On <host>", and an issue is named only with the tracker. These two are rules for whoever writes the kit; in an
# installed project they are not applied to any file. Installed: no <PLACEHOLDER> in capitals is left, and the default
# branch name is gone where the project uses another. A hook script is searched for a placeholder only, in the kit too (this script
# and the hook test name placeholders as data).
# The project's own lines are the project's business: a PROJECT.md of a role, the lines of a skill from the heading
# "Project additions" to the next heading, and a rules file that is the project's own: one that differs from
# .claude/kit-rules.md, where setup keeps the kit's rules as it installed them. There only the placeholder is searched.
# Installed in a project without a code host (the setting host is local): no line of the kit names a pull request or
# an issue, because setup wrote the texts for that host; a line that still does means setup must run again.
[ -z "$DEV" ] || [ ! -f "$TOOL" ] || [ ! -f "${TOOL%team.py}config.json" ] || HOST="$(python3 "$TOOL" setting --get host 2>/dev/null)"   # no settings file: no project is installed there
lines_of() { python3 - "$ROOT" "$DEV" "$MAIN_FILE" "$HOST" <<'PY'
import glob, os, re, sys
root, dev, host = sys.argv[1], sys.argv[2], sys.argv[4]
files = [root + "/" + sys.argv[3]] + sorted(glob.glob(root + "/.claude/skills/**/*.md", recursive=True)) + sorted(glob.glob(root + "/.claude/agents/*.md"))
if dev and not os.path.isfile(files[0]):
    print(f"{sys.argv[3]}:0: the rules file does not exist; setup writes it, and the setting rules names it")
last = root + "/.claude/kit-rules.md"   # the kit's rules as installed; a rules file that differs from it is the project's own
kept = os.path.isfile(files[0]) and os.path.isfile(last) and open(files[0], "rb").read() != open(last, "rb").read()
hooks = [p for p in sorted(glob.glob(root + "/.claude/hooks/*")) if os.path.basename(p) not in ("check-skills.sh", "test-hooks.sh")]
for path in filter(os.path.isfile, files + hooks):
    name = os.path.relpath(path, root)
    project, own = os.path.basename(path) == "PROJECT.md" and "/.claude/skills/" in path or kept and path == files[0], False
    text = open(path, encoding="utf-8", errors="replace").read()
    if not dev:   # what stays when every pair of marks is taken out is a half: setup would leave it in the project
        rest = re.sub(r"<!-- (unless|only) local -->(.*?)<!-- /\1 local -->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
        for n, line in enumerate(rest.splitlines(), 1):
            if re.search(r"<!-- /?(unless local|only local|end) -->", line):
                print(f"{name}:{n}: a mark of the kit for the code host has no other half (<!-- unless local -->...<!-- /unless local -->)")
    for n, line in enumerate(text.splitlines(), 1):
        if path in hooks:
            for mark in re.findall(r"<[A-Z][A-Z_]*>", line):
                print(f"{name}:{n}: the placeholder {mark} is not filled")
            continue
        if line.startswith("## "):
            own = line.startswith("## Project additions")
        if project or own:   # the project's own line: only a placeholder is a fault
            if dev:
                for mark in re.findall(r"<[A-Z][A-Z_]*>", line):
                    print(f"{name}:{n}: the placeholder {mark} is not filled")
            continue
        if not dev and re.search(r"\bgh |\bglab |GitHub|GitLab|Bitbucket", line) and not re.search(r"\b[Oo]n (GitHub|GitLab|Bitbucket)\b", line):
            print(f"{name}:{n}: names one code host as a required step; write the general step, and 'On <host>: ...' beside it")
        if not dev and re.search(r"\bissues?\b", line) and "tracker" not in line.lower():
            print(f"{name}:{n}: asks for an issue; say 'the tracker', which is an issue or a note on the card")
        if dev:
            for mark in re.findall(r"<[A-Z][A-Z_]*>", line):
                print(f"{name}:{n}: the placeholder {mark} is not filled")
            if "<!-- unless local -->" in line or "<!-- only local -->" in line:
                print(f"{name}:{n}: a mark of the kit for the code host is not filled; setup fills it")
            found = host == "local" and re.search(r"\bpull requests?\b|\bissues?\b", line, re.I)
            if found:
                print(f"{name}:{n}: names {found.group(0).lower()}, and this project has no code host (host is local): run setup again, which writes the texts for it")
            if dev != "dev" and re.search(r"(?<![\w/.<-])dev(?![\w/.>-])", line):
                print(f"{name}:{n}: names the branch dev, and this project's development branch is {dev}")
PY
}
OUT="$(lines_of)" || bad "check-skills.sh" "python3 could not read the files"
while IFS= read -r LINE; do [ -z "$LINE" ] || bad "${LINE%%: *}" "${LINE#*: }"; done <<LINES
$OUT
LINES
echo "$N skill files, $FAIL faults."; [ "$FAIL" -eq 0 ]
