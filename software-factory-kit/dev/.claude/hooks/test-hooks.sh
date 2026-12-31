#!/usr/bin/env bash
# Tests the hooks: inside a role folder, outside the team, without network and without the timeout command.
# Usage: .claude/hooks/test-hooks.sh [<folder that holds team.py and sync.sh>]     It works in a temporary folder.
# Without the folder it uses ../state beside the repository (in the kit: team-state) when that holds team.py.
set -u
unset TEAM_ROLE TEAM_STATE_DIR CLAUDE_PROJECT_DIR KIT_GATE_HELD   # the tests never use the role or the state folder of the chat that runs them
HOOKS="$(cd "$(dirname "$0")" && pwd)"; GIVEN="${1:-}"
if [ $# -eq 0 ]; then for GIVEN in "$HOOKS/../../../state" "$HOOKS/../../../team-state" ""; do [ ! -f "$GIVEN/team.py" ] || break; done; fi
[ -n "$GIVEN" ] && [ -f "$GIVEN/team.py" ] || { echo "Give the folder that holds team.py and sync.sh (the state tool): $0 <folder>   In a project that is ../state; in the kit, team-state."; exit 2; }
TOOL="$(cd "$GIVEN" && pwd -P)"
[ -z "${TEST_HOOKS_TOOL_ONLY:-}" ] || { echo "$TOOL"; exit 0; }   # asked only which state tool would be tested
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
TMP="$(made)" && [ -d "$TMP" ] || { echo "No temporary folder could be made. Nothing was run." >&2; exit 2; }
PATH="$(python3 "$TOOL/test_outside.py" "$TMP" $$):$PATH" && export PATH || exit 2   # no test reaches a real service
cd "$TMP" || exit 2   # a command whose own folder is missing runs here, never in the folder this was started from
export KIT_GATE_DIR="$TMP/.gate" KIT_GATE_FREE_MB=999999   # the queue of this run: it waits for no other program and no disk of this computer
trap 'clean "$TMP"' EXIT; PASS=0; FAIL=0
. "$TOOL/test_busy.sh" || exit 2   # ROOMY, until_true, fails
# This harness installs hooks as well as the tool. Scale their outer deadlines with the nested limits.
mkdir -p "$TMP/hook-limits"
sed 's/^\(HOOK_[A-Z_]*=[0-9]*\)/\10/' "$ROOMY" > "$TMP/hook-limits/limits.sh" || exit 2
ROOMY="$TMP/hook-limits/limits.sh"
ok() { if eval "$2" >/dev/null 2>&1; then PASS=$((PASS+1)); echo "ok    $1"; else fails "$1" ""; fi; }
git init -q --bare "$TMP/remote.git"; git init -q -b dev "$TMP/code"; mkdir -p "$TMP/code/.claude/hooks"; cp "$HOOKS"/*.sh "$TMP/code/.claude/hooks/"; cp "$ROOMY" "$TMP/code/.claude/hooks/"
( cd "$TMP/code" && git config user.email t@t && git config user.name t && git remote add origin "$TMP/remote.git" && git add -A && git commit -qm c && git push -q origin dev
  { git worktree add -q --orphan -b team-state ../state 2>/dev/null || { git worktree add -q --detach ../state && ( cd ../state && git checkout -q --orphan team-state && git rm -rfq . ); }; } && cp "$TOOL"/team*.py "$TOOL"/sync.sh "$TOOL"/gate.sh "$ROOMY" "$TOOL"/.gitattributes "$TOOL"/.gitignore ../state/ 2>/dev/null
  cd ../state && git config user.email t@t && git config user.name t && git add -A && git commit -qm s && git push -q origin team-state ) >/dev/null 2>&1
H="$TMP/code/.claude/hooks"; export CLAUDE_PROJECT_DIR="$TMP/code"; S="$TMP/state"
hook() { local name="$1" input="${2:-{\}}"; shift; printf '%s' "$input" | "$H/$name.sh"; }
say() { printf '{"last_assistant_message": "%s"}' "$1"; }
mkdir -p "$TMP/lone/repo/.claude/hooks" "$TMP/kitlike/dev/.claude/hooks" "$TMP/kitlike/team-state"; cp "$HOOKS/test-hooks.sh" "$HOOKS/check-commands.py" "$TMP/lone/repo/.claude/hooks/"
cp "$HOOKS/test-hooks.sh" "$HOOKS/check-commands.py" "$TMP/kitlike/dev/.claude/hooks/"; cp "$TOOL"/team*.py "$ROOMY" "$TMP/kitlike/team-state/"; cp "$HOOKS/check-commands.py" "$TMP/code/.claude/hooks/"
ok "with a folder that holds no state tool, a file in its place, or no folder and none beside the repository, this test stops with one line that says what to pass" '( for ARG in "" "$TMP" "$HOOKS/lib.sh"; do OUT="$(bash "$TMP/lone/repo/.claude/hooks/test-hooks.sh" $ARG 2>&1)"; [ $? -eq 2 ] && [ "$(printf "%s\n" "$OUT" | wc -l)" -eq 1 ] && printf "%s" "$OUT" | grep -q "Give the folder that holds team.py" || exit 1; done )'
ok "... and so does check-commands.py: one usage line and exit 2, never a trace" '( for ARG in "" "$TMP" "$HOOKS/lib.sh"; do OUT="$(python3 "$TMP/lone/repo/.claude/hooks/check-commands.py" $ARG 2>&1)"; [ $? -eq 2 ] && [ "$(printf "%s\n" "$OUT" | wc -l)" -eq 1 ] && printf "%s" "$OUT" | grep -q "Give the folder that holds team.py" || exit 1; done )'
ok "without an argument, beside a state folder (a project) or beside team-state (the kit), this test takes that folder: the same as when it is named" '[ "$(TEST_HOOKS_TOOL_ONLY=1 bash "$H/test-hooks.sh")" = "$(TEST_HOOKS_TOOL_ONLY=1 bash "$H/test-hooks.sh" "$S")" ] && [ "$(TEST_HOOKS_TOOL_ONLY=1 bash "$H/test-hooks.sh")" = "$(cd "$S" && pwd -P)" ] && [ "$(TEST_HOOKS_TOOL_ONLY=1 bash "$TMP/kitlike/dev/.claude/hooks/test-hooks.sh")" = "$(cd "$TMP/kitlike/team-state" && pwd -P)" ]'
printf 'Run `team.py status builder-1 --doing x --next y` and `team.py nosuch builder-1`.\n' > "$TMP/cmds.md"
ok "... and check-commands.py gives the same result without the folder as with it, in a project and in the kit" 'K="$TMP/kitlike/dev/.claude/hooks/check-commands.py"; cp "$TMP/cmds.md" "$TMP/kitlike/dev/CLAUDE.md"; mkdir -p "$TMP/code/.claude/skills/x" && cp "$TMP/cmds.md" "$TMP/code/.claude/skills/x/SKILL.md" && echo "# rules" > "$TMP/code/CLAUDE.md"; A="$(python3 "$H/check-commands.py" 2>&1 | tail -1)"; B="$(python3 "$H/check-commands.py" "$S" 2>&1 | tail -1)"; C1="$(python3 "$K" 2>&1 | tail -1)"; C2="$(python3 "$K" "$TMP/kitlike/team-state" 2>&1 | tail -1)"; clean "$TMP/code/.claude/skills" "$TMP/code/CLAUDE.md"; [ "$A" = "1 wrong commands in 2 files." ] && [ "$A" = "$B" ] && [ "$C1" = "1 wrong commands in 1 files." ] && [ "$C1" = "$C2" ]'
printf 'Old: `team.py lesson --text x`, `team.py decide ...`, `team.py role --name b --model m`, `team.py clear builder-1`.\nNew: `team.py lesson coordinator --text x --check y --scope kind:code`, `team.py decide coordinator ...`, `team.py role coordinator --name b --model m`, `team.py clear coordinator builder-1`, `team.py lesson`.\n' > "$TMP/c16.md"
ok "C16: check-commands.py names each example that leaves out the role that writes (lesson, decide, role, clear), and accepts the form with the role first" '[ "$(python3 "$HOOKS/check-commands.py" "$TOOL" "$TMP/c16.md" | grep -c ":1: team.py .*: the role that writes comes first: team.py .* coordinator")" = 4 ] && python3 "$HOOKS/check-commands.py" "$TOOL" "$TMP/c16.md" | grep -q "^4 wrong commands in 1 files"'
# F16: a command that the texts print is taken by the tool as it is printed.
printf 'Bad: `team.py lesson coordinator --text "..." --check x`, `team.py lesson coordinator --text "..." --check x --scope all`, `team.py owner coordinator --ask "..."`, `team.py finish <role> --task NN --result done --subject "..." --well "..." --ref pr=1`.\nGood: `team.py lesson coordinator --text "..." --check x --scope kind:code`, `team.py lesson coordinator --refuse --text "..." --reason "..."`, `team.py owner coordinator --ask ... --task NN`.\n' > "$TMP/f16.md"
ok "F16: check-commands.py names a printed command that lacks what the tool asks for beyond the usage line (a lesson without its scope, a question to the owner without its default)" 'python3 "$HOOKS/check-commands.py" "$TOOL" "$TMP/f16.md" > "$TMP/f16.txt"; [ "$(grep -c ":1: team.py .*: it is refused without --" "$TMP/f16.txt")" = 4 ] && grep -q "^4 wrong commands in 1 files" "$TMP/f16.txt"'
# What the scripts print is read too: the commands they advise, the settings they advise, and a {name} that nobody filled in.
cat > "$TMP/said.py" <<'PY'
FORM = "team.py setting {role} --key x"
def say(out, role, n):
    out("team.py setting coordinator --key wait_seconds --value soon (or --value 600 when it waits)")
    out("team.py setting coordinator --key wake --value never, or --value person")
    out(f"team.py card {role} {n} --nosuch x, then save")
    out(f"team.py finish {role} --task {n} --result done")
    out(f"task {n} " + "is with {role} now")
    out(FORM.format(role=role) + f" --value {n}; team.py send {role} --to coordinator --type info --subject \"<what is ready>\", then end the turn. " + 'a {"key": 1}')
PY
printf 'echo "Type: team.py setting coordinator --key tracker --value $T, or team.py setting coordinator --key tracker --value paper"\n# team.py setting coordinator --key tracker --value comment\n' > "$TMP/said.sh"
python3 "$HOOKS/check-commands.py" "$TOOL" "$TMP/said.py" "$TMP/said.sh" > "$TMP/said.txt" 2>&1
ok "A command that a script prints is read by the tool: a value it does not take, an option it does not have and one that is missing are named, each alone" '[ "$(sed -n "s/^FAIL  [^:]*said\.\([a-z]*:[0-9]*\): .*/\1/p" "$TMP/said.txt" | tr "\n" " ")" = "py:3 py:4 py:5 py:6 py:7 sh:1 " ] && grep -q ":4: .*--value never: REFUSED" "$TMP/said.txt" && grep -q "^6 wrong commands in 2 files" "$TMP/said.txt" || { cat "$TMP/said.txt"; false; }'
ok "... a {name} that nobody filled in is named with its line" 'grep -q ":7: the line shows {role}" "$TMP/said.txt"'
ok "Every command that the tool, its scripts and the hooks print is taken by the tool, and no line shows a {name}" '( set -- "$TOOL"/team*.py; for F in "$TOOL"/*.sh "$HOOKS"/*.sh; do case "${F##*/}" in attack*|selftest*|e2e*|test_*|test-*|speed*) ;; *) set -- "$@" "$F" ;; esac; done; OUT="$(python3 "$HOOKS/check-commands.py" "$TOOL" "$@" 2>&1)" || { echo "$OUT" | grep "^FAIL" | cut -c1-300; false; } )'
mkdir -p "$TMP/f16"; cp "$TOOL"/team*.py "$ROOMY" "$TMP/f16/"
ok "F16: every form of team.py lesson that the coordinator skill prints for a new rule runs as printed" 'python3 - "$HOOKS/../skills/coordinator/LESSONS.md" "$TMP/f16" <<PY
import re, shlex, subprocess, sys
found = [c for c in re.findall(r"\`(team\.py lesson [^\`]*)\`", open(sys.argv[1]).read()) if "--text" in c and "--refuse" not in c]
assert found
subprocess.run([sys.executable, "team.py", "setting", "coordinator", "--key", "rethink_after", "--value", "2"], cwd=sys.argv[2], stdout=subprocess.PIPE, check=True)
for n, c in enumerate(found):
    for left, right in ((" [--replaces <id>]", ""), ("<trait>", "limit"), ("<duty>", "faults"), ("<key>", "rethink_after"), ("<the question>", "What happens on the last day of the month"), ("\"...\"", "\"a test sees the fault\"")):
        c = c.replace(left, right)
    words = shlex.split(re.sub(r"<[^<>]*>(?=[^\"]*(?: --|$))", "tests/x.sh", c.replace("--task NN ", "").replace("->", "so")))
    done = subprocess.run([sys.executable] + words, cwd=sys.argv[2], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    assert re.search("(Rule|Lesson) L%d (written|is a (probe|gate|setting) now)" % (n + 1), done.stdout), (c, done.stdout)
PY'
ok "no role stored: every hook is silent and lets everything through" '[ -z "$(hook session-start; hook turn-start; hook stop-check; hook pre-compact)" ] && say x | "$H/guard.sh"'
ok "no role stored: a push to main is left alone" 'printf "%s" "{\"tool_input\":{\"command\":\"git push origin main\"}}" | "$H/guard.sh"'
"$H/session-start.sh" builder-1 >/dev/null 2>&1
ok "session-start with a role stores it and prints the brief" '[ "$(cat $S/.role)" = builder-1 ] && "$H/turn-start.sh" | grep -q "Team state for builder-1"'
HERE24="$(git -C "$S" rev-parse HEAD | cut -c1-12)"
ok "24: a wake line that names a save which is not here is said, with who announced it" 'printf "%s" "{\"prompt\":\"new record from reviewer-1 0123456789ab\"}" | "$H/turn-start.sh" | grep -q "^MISSING the save 0123456789ab that reviewer-1 announced"'
ok "24: ... one that is here says nothing, and neither does a wake line without a save" '! printf "%s" "{\"prompt\":\"new record from reviewer-1 $HERE24\"}" | "$H/turn-start.sh" | grep -q MISSING && ! printf "%s" "{\"prompt\":\"new record from reviewer-1\"}" | "$H/turn-start.sh" | grep -q MISSING'
ok "with a role the guard blocks a push to main" '! printf "%s" "{\"tool_input\":{\"command\":\"git push origin dev:main\"}}" | "$H/guard.sh"'
GM='{"tool_input":{"command":"git push origin rel:main"}}'; main12() { printf '%s' "$GM" | TEAM_ROLE=coordinator "$H/guard.sh" 2>&1; }
ok "13: a push to main is refused with who does it: without a code host the owner, and while nothing waits for it no push is printed (attack.sh, part 39, has work that waits)" 'main12 | grep -q "^Blocked: a push to main is no command of an agent.*the owner does it by hand, and nothing waits for it now" && ! main12 | grep -q "refs/heads/main" && ! main12 | grep -q "Send the coordinator a blocker"'
[ ! -e "$S/config.json" ] || cp "$S/config.json" "$TMP/cfg12"; rm -f "$(git -C "$S" rev-parse --absolute-git-dir)/kit-role"   # from here on this test gives the folder its role by hand
( cd "$S" && echo coordinator > .role && python3 team.py setting coordinator --key host --value github; echo builder-1 > .role ) >/dev/null
ok "12: ... with a code host the merge role, by a pull request" 'main12 | grep -q "opens the pull request from dev into main on the code host" && ! main12 | grep -q "refs/heads/main"'; git -C "$S" checkout -q -- . ; git -C "$S" clean -fdq journal config.json 2>/dev/null; [ ! -e "$TMP/cfg12" ] || cp "$TMP/cfg12" "$S/config.json"
ok "F4: a relative folder name works: behind the line that makes it a full path, this script never uses the name as it was given" '[ "$(sed "1,/^TOOL=/d" "$HOOKS/test-hooks.sh" | grep -v "F4: a relative" | grep -c "[$]GIVEN\|[$]{GIVEN")" = 0 ] && ( cd "$TOOL/.." && [ "$(TEST_HOOKS_TOOL_ONLY=1 "$HOOKS/test-hooks.sh" "$(basename "$TOOL")")" = "$TOOL" ] )'
echo 9.9 > "$S/VERSION"; ok "skills and tool of different versions: the start brief says so" '"$H/session-start.sh" | grep -q "KIT VERSIONS DIFFER"'; rm -f "$S/VERSION"
g() { printf '%s' "{\"tool_input\":{\"command\":\"$1\"}}" | "$H/guard.sh" 2>/dev/null; }
ok "guard: quoted main, a force flag at the end and --all are blocked" '! g "git push origin \\\"main\\\"" && ! g "git push origin dev -f" && ! g "git push --all origin" && ! g "cd x && git push origin HEAD:main"'
ok "guard: a forced refspec and a lease on a shared branch are blocked" '! g "git push origin +dev" && ! g "git push --force-with-lease origin dev"'
ok "guard: a branch push followed by the word main, and a normal push, pass" 'g "git push origin claude/x && echo merged main now" && g "git push -u origin claude/task-01" && g "git commit -m main && git push origin dev" && g "git push --force-with-lease origin claude/x"'
# The guard's verdict table. Each line: B (must be blocked) or P (must pass), the folder the command runs in
# (dev, main or task: a copy of the repository on that branch; none: on no branch), and the command. One case per line.
( cd "$TMP/code" && git worktree add -q -b main "$TMP/on-main" && git worktree add -q -b claude/task-01 "$TMP/on-task" && git worktree add -q --detach "$TMP/on-none" ) >/dev/null 2>&1
# Branches on the server for the two rules that ask it. stale: made from dev with no commit, before dev moved on.
# merged: has a commit and is merged into dev with a merge commit. open: has a commit that is not merged.
# fresh: made from the newest dev with no commit. Folders docs, code, opendoc and opencode hold commits that are not pushed.
( cd "$TMP/code" && wt() { git worktree add -q -b "claude/$1" "$TMP/on-$1" "${2:-dev}"; } && put() { mkdir -p "$TMP/on-$1/$(dirname "$2")" && echo x >> "$TMP/on-$1/$2" && git -C "$TMP/on-$1" add -A && git -C "$TMP/on-$1" commit -qm "$2"; }
  git push -q origin dev:claude/stale && wt merged && put merged src/a.py && git push -q origin claude/merged
  wt open && put open src/b.py && git push -q origin claude/open
  git merge -q --no-ff -m "Merge claude/merged" claude/merged && git push -q origin dev && git push -q origin dev:claude/fresh
  put merged src/more.py
  wt docs && put docs README.md && put docs docs/guide/a.txt && wt code && put code src/c.py && wt tests && put tests tests/t.py && put tests src/b_test.py && put tests README.md
  wt opendoc claude/open && put opendoc docs/NOTES.md
  wt opencode claude/open && put opencode src/d.py ) >/dev/null 2>&1
gq() { python3 -c 'import json,sys; print(json.dumps({"cwd": sys.argv[1], "tool_input": {"command": sys.argv[2]}}))' "$1" "$2" | "$H/guard.sh" 2>/dev/null; }
for R in reviewer-1 reviewer-2; do cp -R "$S" "$TMP/state-$R"; echo "$R" > "$TMP/state-$R/.role"; done   # the stored role wins over TEAM_ROLE: a reviewer has a state folder of its own
while IFS='|' read -r WANT WHERE CMD; do
  WHO=""; case "$WHERE" in r:*) WHO=reviewer-1; WHERE="${WHERE#r:}" ;; esac   # r: the chat's role is a reviewer
  case "$WHERE" in dev) DIR="$TMP/code" ;; *) DIR="$TMP/on-$WHERE" ;; esac
  if [ "$WANT" = B ]; then ok "guard blocks, ${WHO:+as a reviewer, }on $WHERE: $CMD" '! TEAM_ROLE="${WHO:-builder-1}" TEAM_STATE_DIR="${WHO:+$TMP/state-$WHO}" gq "$DIR" "$CMD"'
  else ok "guard allows, ${WHO:+as a reviewer, }on $WHERE: $CMD" 'TEAM_ROLE="${WHO:-builder-1}" TEAM_STATE_DIR="${WHO:+$TMP/state-$WHO}" gq "$DIR" "$CMD"'; fi
done <<'TABLE'
B|dev|git push origin claude/merged
B|dev|git push origin HEAD:claude/merged
B|dev|git push origin claude/open:refs/heads/claude/merged
B|merged|git push
B|merged|git push -u origin HEAD
B|merged|git push --force-with-lease origin HEAD
B|dev|git push no-such-server claude/open
B|r:code|git push origin HEAD
B|r:code|git push -u origin claude/code
B|r:opencode|git push origin HEAD:claude/open
B|r:dev|git push origin claude/code:claude/docs
B|r:dev|git push origin claude/code:dev
B|r:dev|git push origin no-such-branch
B|r:merged|git push
P|dev|git push origin claude/fresh
P|dev|git push origin claude/stale
P|dev|git push origin claude/open
P|open|git push
P|opencode|git push origin HEAD:claude/open
P|code|git push -u origin HEAD
P|dev|git push origin --delete claude/merged
P|r:tests|git push origin HEAD
P|r:docs|git push -u origin HEAD
P|r:docs|git push origin claude/docs
P|r:opendoc|git push origin HEAD:claude/open
B|r:dev|git push origin team-state
B|r:dev|git -C ../state push -q origin HEAD:team-state
P|r:dev|git push origin --delete claude/docs
B|dev|git push origin main
B|dev|git push origin HEAD:main
B|dev|git push origin HEAD:refs/heads/main
B|dev|git push origin refs/heads/dev:refs/heads/master
B|dev|git push origin dev main
B|dev|git push https://host.example/o/r.git HEAD:main
B|dev|git  push   origin   main
B|dev|git push --no-verify origin main
B|dev|git push -o ci.skip origin main
B|dev|git push origin 'main'
B|dev|git push origin ma""in
B|dev|git -c push.default=current push origin main
B|dev|git -C x push --force
B|dev|GIT_TRACE=1 git push origin main
B|dev|env X=1 git push origin master
B|dev|command git push origin main
B|dev|/usr/bin/git push origin main
B|dev|cd x && git push origin main
B|dev|(cd x && git push origin main)
B|dev|(git push origin main)
B|dev|{ git push origin main; }
B|dev|if true; then git push origin main; fi
B|dev|echo ok; git push origin main;
B|dev|git push origin main>/dev/null
B|dev|git push origin main 2>&1 | tail -3
B|dev|git push origin main&
B|dev|git push origin main &
B|dev|git push origin HEAD:main # note
B|dev|$(git push origin main)
B|dev|x=`git push origin main`
B|dev|bash -c "git push origin main"
B|dev|sh -c 'git push --force origin dev'
B|dev|eval "git push origin main"
B|dev|B=main; git push origin $B
B|dev|git push origin HEAD:$(echo main)
B|dev|git push -f
B|dev|git push -f origin dev
B|dev|git push -uf origin dev
B|dev|git push -fu origin claude/x:dev
B|dev|git push --force origin claude/x
B|dev|git push origin +dev
B|dev|git push origin +HEAD:dev
B|dev|git push --force-with-lease
B|dev|git push --force-with-lease origin dev
B|dev|git push --force-with-lease=dev origin dev
B|dev|git push --force-with-lease origin HEAD:refs/heads/dev
B|dev|git push --force-with-lease origin team-state
B|dev|git push --force-if-includes --force-with-lease origin dev
B|dev|git push origin main --force-with-lease
B|dev|git push --all
B|dev|git push --mirror origin
B|dev|git push --prune origin 'refs/heads/*'
B|dev|git push origin 'refs/heads/*:refs/heads/*'
B|dev|git push origin :main
B|dev|git push origin --delete main
B|dev|git push origin --delete dev
B|dev|git push origin :dev
B|dev|git push origin :team-state
B|dev|git push -d origin team-state
B|main|git push
B|main|git push origin
B|main|git push origin HEAD
B|main|git push -u origin HEAD
B|main|git push origin @
B|dev|git -C ../on-main push origin HEAD
B|dev|cd ../on-main && git push
B|none|git push origin HEAD
B|dev|gh repo edit --visibility public
B|dev|gh repo delete o/r --yes
B|dev|gh repo archive o/r -y
B|dev|gh repo rename new-name
B|dev|gh api -X DELETE repos/o/r
B|dev|gh api --method DELETE repos/o/r/branches/main/protection
B|dev|gh pr merge 5 --admin --merge
B|dev|cd x && gh pr merge --admin 5
P|dev|git push
P|dev|git push origin dev
P|dev|git push -u origin dev
P|dev|git push origin HEAD
P|dev|git push -u origin claude/task-01
P|task|git push
P|task|git push origin HEAD
P|task|git push -u origin HEAD
P|task|git push --force-with-lease
P|task|git push --force-with-lease origin HEAD
P|dev|git push --force-with-lease origin claude/x
P|dev|git push origin --delete claude/task-01
P|dev|git push origin :claude/task-01
B|dev|git push origin team-state
B|dev|git push origin HEAD:team-state
B|dev|git -C ../state push -q origin HEAD:team-state
P|dev|git push origin feature/main
P|dev|git push origin claude/task-07/master
P|dev|git push origin claude/fix-main-menu
P|dev|git push origin v1.0-main
P|dev|git push origin tag main-v1
P|dev|git push origin dev 2>&1 | grep -v main
P|dev|git commit -m "do not git push origin main; ever"
P|dev|git commit -m "never: git push --force" && git push origin dev
P|dev|echo "git push origin main"
P|dev|grep -rn "git push origin main" docs/
P|dev|grep -n "gh repo edit" docs/x.md
P|dev|python3 ../state/team.py send builder-1 --to coordinator --type blocker --subject "git push origin main was refused; what now" --need x
P|dev|python3 ../state/team.py send builder-1 --to coordinator --type info --subject "asked the owner to run gh repo edit"
P|dev|git log --oneline main | grep push
P|dev|git log --grep push main
P|dev|git diff main -- push
P|dev|git stash push -m "wip main"
P|dev|git stash push -- main
P|dev|git fetch origin main && git merge origin/main
P|dev|git checkout main && git pull
P|dev|gh repo view o/r
P|dev|gh repo create o/r --private
P|dev|gh pr list --json visibility
B|dev|gh pr merge 5 --merge
P|dev|gh pr create --base dev --title "Task 01" --body "pushes nothing to main"
P|dev|gh api repos/o/r/pulls/5/reviews
P|dev|../state/sync.sh builder-1 "Task 01 step 3"
TABLE
ok "guard: a push to main on a second line is blocked" '! gq "$TMP/code" "git push origin dev
git push origin main"'
mkdir -p "$TMP/cfg" "$TMP/cfg2" "$TMP/s9"; for D in cfg cfg2 s9; do cp "$TOOL"/team*.py "$ROOMY" "$TMP/$D/"; done   # a state folder holds the tool: the guard asks it, and refuses without it
mkdir -p "$TMP/cfg"; echo '{"merge": {"main": "trunk", "dev": "develop"}}' > "$TMP/cfg/config.json"
ok "guard: the main and development branch named in config.json are protected" '! TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/cfg" gq "$TMP/code" "git push origin trunk" && ! TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/cfg" gq "$TMP/code" "git push origin --delete develop" && ! TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/cfg" gq "$TMP/code" "git push -f origin develop" && TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/cfg" gq "$TMP/code" "git push origin develop"'
ok "guard: a push to a merged branch is answered with one sentence that says what to do" 'printf "%s" "{\"tool_input\":{\"command\":\"git push origin claude/merged\"}}" | "$H/guard.sh" 2>&1 | grep -qx "Blocked: the branch claude/merged is already merged into dev, so open a new branch from dev for this work."'
ok "guard: when the server cannot be asked the push is refused, and the sentence says so" 'printf "%s" "{\"tool_input\":{\"command\":\"git push no-such-server claude/open\"}}" | "$H/guard.sh" 2>&1 | grep -qx "Blocked: the guard could not learn from the server whether the branch claude/open is already merged into dev, so run the push again when the server answers."'
ok "guard: a reviewer who pushes code is told the first file that is not a document" 'printf "%s" "{\"tool_input\":{\"command\":\"git push origin HEAD\"}}" | TEAM_ROLE=reviewer-2 TEAM_STATE_DIR="$TMP/state-reviewer-2" CLAUDE_PROJECT_DIR="$TMP/on-code" "$H/guard.sh" 2>&1 | grep -qx "Blocked: a reviewer pushes only documents (\*.md and files under docs/) and tests (setting checks.test_paths), and this push also changes src/c.py."'
ok "guard: the development branch named in config.json is the one a merged branch is looked up in" 'echo "{\"merge\": {\"dev\": \"claude/open\"}}" > "$TMP/cfg2.json"; mkdir -p "$TMP/cfg2" && mv "$TMP/cfg2.json" "$TMP/cfg2/config.json" && TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/cfg2" gq "$TMP/code" "git push origin claude/merged" && TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/cfg2" gq "$TMP/code" "git push origin claude/open"'
# A branch that passed its review and waits for its merge takes no more push (the card is at 6 Close and no merge is recorded).
S9="$TMP/s9"; mkdir -p "$S9/tasks"; echo '{"merge": {"dev": "dev"}}' > "$S9/config.json"
s9card() { printf '{"task": "07", "branch": "claude/open", "status": "%s", "step": "%s", "held_by": "coordinator"}\n' "$1" "$2" > "$S9/tasks/07.json"; }
s9push() { TEAM_ROLE="${2:-builder-1}" TEAM_STATE_DIR="$S9" gq "$TMP/code" "$1"; }
s9card "In review" "6 Close"
ok "guard: a push to the branch of a task that passed its review and is not merged yet is blocked" '! s9push "git push origin claude/open"'
ok "... the sentence names the task and what to do" 'python3 -c "import json,sys; print(json.dumps({\"cwd\": sys.argv[1], \"tool_input\": {\"command\": \"git push origin claude/open\"}}))" "$TMP/code" | TEAM_ROLE=builder-1 TEAM_STATE_DIR="$S9" "$H/guard.sh" 2>&1 | grep -q "Blocked: task 07 passed its review on the branch claude/open and is not merged yet, so nothing more is pushed to it now. If a change is needed, send the coordinator a blocker; a later commit re-opens the review of that commit"'
ok "... also when the branch is named as the target of another one" '! s9push "git push origin HEAD:refs/heads/claude/open"'
ok "... a push to another branch is not touched by this rule" 's9push "git push origin claude/other"'
s9card "In review" "5 Independently verify"
ok "guard: while the review runs, the branch still takes a push" 's9push "git push origin claude/open"'
s9card "In review" "6 Close"; mkdir -p "$S9/landed"; echo '{"task": "07"}' > "$S9/landed/07--dev.json"
ok "guard: once the merge is recorded this rule no longer holds the branch" 's9push "git push origin claude/open"'
clean "$S9/landed"; s9card "In progress" "3 Report"
ok "guard: a branch in work takes a push" 's9push "git push origin claude/open"'
ok "guard: input it cannot read is refused when it holds a push, and passes when it does not" '! printf "%s" "git push origin {not json" | "$H/guard.sh" && printf "%s" "ls {not json" | "$H/guard.sh"'
( cd "$S" && python3 team.py status builder-1 --doing x --next y ) >/dev/null
ok "unsaved records block the end of the turn" '! say done | "$H/stop-check.sh"'
ok "the same reason does not hold a turn twice: the second time the turn ends and the reason is printed" 'say done | "$H/stop-check.sh" 2>&1 | grep -q "Not held again for the same reason: Team state has records that are not saved"; say done | "$H/stop-check.sh"'
( cd "$S" && ./sync.sh builder-1 t ) >/dev/null 2>&1
ok "saved, and the reply is a statement: the turn may end, and the mark of the last reason is gone" 'say "Saved. Handed over." | "$H/stop-check.sh" && [ ! -e "$S/.stop-count" ]'
I2="$(cd "$S" && cd "$(dirname "$(git rev-parse --git-path index)")" && pwd)/index"; cp "$I2" "$TMP/index2"; echo torn > "$I2"
ok "2: a git that cannot read the records is no saved record: the turn is held, and it is said that nobody can tell" '! say "Saved. Handed over." | "$H/stop-check.sh" 2>"$TMP/torn2" && grep -q "Nobody can say whether the records in .* git cannot tell: .*index" "$TMP/torn2"'
cp "$TMP/index2" "$I2"; rm -f "$S/.stop-count" "$S/.stop-reason"; mkdir "$TMP/bin2"; printf '#!/bin/sh\ncase " $* " in *"/team.py due "*) echo "OSError: planted" >&2; exit 1;; esac\nexec %s "$@"\n' "$(command -v python3)" > "$TMP/bin2/python3"; chmod +x "$TMP/bin2/python3"
ok "2: ... nor is a tool that fails nothing due: the turn is held with its last line" '! say "Saved. Handed over." | PATH="$TMP/bin2:$PATH" "$H/stop-check.sh" 2>"$TMP/torn2" && grep -q "nobody can tell what is due: team.py due builder-1 failed (exit code 1): OSError: planted" "$TMP/torn2"'
rm -f "$S/.stop-count" "$S/.stop-reason"; ( cd "$S" && ./sync.sh builder-1 t ) >/dev/null 2>&1
ok "a builder that ends with a question to the owner is blocked and told to send a record" 'say "May I record the verdict?" | "$H/stop-check.sh" 2>&1 | grep -q "to coordinator"; rm -f "$S/.stop-count"; ! say "May I record the verdict?" | "$H/stop-check.sh"'
rm -f "$S/.stop-count"
ok "a statement that holds a link or a command with a question mark is not taken for a question" 'say "The report is at https://host.example/item?id=3 and I ran `ls src/?.py`. Handed over." | "$H/stop-check.sh"'
python3 -c 'import json,sys; print(json.dumps({"last_assistant_message": sys.argv[1]}))' 'I recorded the question "which port?" for the coordinator and saved it. The block ```x ? a : b``` is unchanged. Handed over.' > "$TMP/quoted.json"
ok "a question mark inside quoted words or a code block is not taken for a question" '"$H/stop-check.sh" < "$TMP/quoted.json"'
ok "a question in the middle of the last lines is still caught" '! say "Shall I go on? I will wait here." | "$H/stop-check.sh"'; rm -f "$S/.stop-count"
ok "the fixed line for a refused command passes" 'say "blocked: builder-1 needs the owner to allow python3 ../state/team.py" | "$H/stop-check.sh"'
ok "after three holds in a row the hook asks nothing more than the wake-up line for its own save, and then the turn may end" 'echo "3 0" > "$S/.stop-count"; echo "Your reply ends with a question in this chat." > "$S/.stop-reason"; ! say "why?" | "$H/stop-check.sh" 2>"$TMP/end3.err" && grep -q "^WAKE coordinator$" "$TMP/end3.err" && say "why?" | "$H/stop-check.sh" && [ ! -e "$S/.stop-count" ]'
told10() { grep -l "the stop hook let a turn of builder-1 end after" "$S"/messages/*.json 2>/dev/null | wc -l | tr -d " "; }
ok "D10: a turn that ends without having been held as often as the limit writes no such record" 'A="$(told10)"; say "Saved. Handed over." | "$H/stop-check.sh" && [ "$(told10)" = "$A" ]'
ok "D10: after the last hold the turn ends, and one record tells the coordinator why it was held" '[ ! -e "$S/.stop-reason" ] && grep -l "the stop hook let a turn of builder-1 end after 3 holds" "$S"/messages/*.json | xargs grep -l "The reason it held the turn: Your reply ends with a question in this chat." | grep -q builder-1'
ok "D10: ... and that record is saved and shared by the hook itself" '[ -z "$(git -C "$S" status --porcelain | grep -v turn-count)" ] && [ -z "$(git -C "$S" log --oneline origin/team-state..HEAD)" ]'
# The coordinator is held only for what it can do itself now: an unanswered record of another chat waits for that chat or for a person.
git init -q --bare "$TMP/d10.git"; git init -q -b team-state "$TMP/d10"; cp "$TOOL"/team*.py "$TOOL"/sync.sh "$TOOL"/gate.sh "$ROOMY" "$TOOL"/.gitattributes "$TOOL"/.gitignore "$TMP/d10/"
( cd "$TMP/d10" && git config user.email t@t && git config user.name t && git remote add origin "$TMP/d10.git" && git add -A && git commit -qm s && git push -q origin team-state && T="python3 team.py"
  $T status coordinator --doing x --next y && $T send coordinator --to builder-1 --type info --subject "hello to you over there"
  python3 -c "
import glob, json
for p in glob.glob('messages/*.json'):
    m = json.load(open(p)); m['time'] = '2020-01-01 00:00 UTC'; json.dump(m, open(p, 'w'), indent=2)"; echo coordinator > .role; ./sync.sh coordinator t
  cd "$TMP" && git clone -q -b team-state d10.git d10b && cd d10b && git config user.email t@t && git config user.name t && $T status builder-1 --doing x --next y && ./sync.sh builder-1 t
  cd "$TMP/d10" && git pull -q --rebase origin team-state ) >/dev/null 2>&1
d10() { say done | TEAM_ROLE=coordinator TEAM_STATE_DIR="$TMP/d10" "$H/stop-check.sh"; }
ok "D10: a silent chat that no command can wake waits for a person: the cycle shows it" '( cd "$TMP/d10" && python3 team.py cycle | grep -q "^  open the chat of builder-1: it has not acknowledged" )'
ok "D10: ... it waits for that chat, so it is shown as waiting and is not due" '( cd "$TMP/d10" && python3 team.py due coordinator > "$TMP/d10.txt"; [ $? -eq 0 ] && grep -q "^  open the chat of builder-1" "$TMP/d10.txt" && ! grep -q "^DUE" "$TMP/d10.txt" )'
ok "D10: ... and the stop hook does not hold the coordinator for it" 'd10 && [ ! -e "$TMP/d10/.stop-count" ]'
( cd "$TMP/d10" && python3 team.py setting coordinator --key wake.command --value "wake-chat" && ./sync.sh coordinator t ) >/dev/null 2>&1
ok "D10: where the project has a way to wake a chat, waking it is the coordinator.s own action: it is due, and the turn is held" '( cd "$TMP/d10" && python3 team.py due coordinator | grep -q "^DUE follow-up" ) && ! d10 2>/dev/null'
echo coordinator > "$S/.role"; ( cd "$S" && python3 team.py status coordinator --doing x --next y && python3 team.py card coordinator 01 --title T --goal g --reviewer reviewer-1 && ./sync.sh coordinator t ) >/dev/null 2>&1
ok "the coordinator may ask the owner in its chat" '! say "Shall I start task 01?" | "$H/stop-check.sh" 2>&1 | grep -q "do not ask the owner"'
( cd "$S" && python3 team.py send coordinator --to builder-1 --type info --subject "hello to you" && ./sync.sh coordinator t; cd "$TMP" && git clone -q -b team-state remote.git b && cd b && git config user.email t@t && git config user.name t && python3 team.py status builder-1 --doing x --next y && python3 team.py send builder-1 --to coordinator --type question --subject "which port is it" --need n && ./sync.sh builder-1 q ) >/dev/null 2>&1
rm -f "$S/.stop-count"
ok "the coordinator cannot end its turn while an action is owed" '! say done | "$H/stop-check.sh" 2>"$TMP/held.txt" && grep -q "question" "$TMP/held.txt"'
ok "... the same owed actions, unchanged, do not hold it a second time" 'say done | "$H/stop-check.sh" 2>&1 | grep -q "Not held again for the same reason: The coordinator.s turn is not finished"'
( cd "$TMP/b" && python3 team.py status builder-1 --doing "something else" --next y && ./sync.sh builder-1 t ) >/dev/null 2>&1
ok "... a new record of another role arrives and the owed lines are the same: the turn is held again, then not a second time" '! say done | "$H/stop-check.sh" 2>"$TMP/held2.txt" && ! grep -q "Not held again" "$TMP/held2.txt" && cmp -s "$TMP/held.txt" "$TMP/held2.txt" && say done | "$H/stop-check.sh" 2>&1 | grep -q "Not held again"'
# The owner's limit: plan faults in ten tasks outside it never hold the coordinator's turn.
git init -q --bare "$TMP/lim.git"; git init -q -b team-state "$TMP/lim"; cp "$TOOL"/team*.py "$TOOL"/sync.sh "$TOOL"/gate.sh "$ROOMY" "$TOOL"/.gitattributes "$TOOL"/.gitignore "$TMP/lim/"
( cd "$TMP/lim" && git config user.email t@t && git config user.name t && git remote add origin "$TMP/lim.git" && git add -A && git commit -qm s && git push -q origin team-state && T="python3 team.py"
  $T status coordinator --doing x --next y && $T card coordinator 01 --title One --goal "one thing works" --reviewer reviewer-1 --uses none && $T criterion coordinator 01 --id A1 --text "the one thing is stored and can be listed again by its owner" --check "run the command" --expect "the output says so"
  for I in 02 03 04 05 06 07 08 09 10 11; do $T card coordinator $I --title "Task $I"; done; ./sync.sh coordinator t ) >/dev/null 2>&1
lim() { say done | TEAM_ROLE=coordinator TEAM_STATE_DIR="$TMP/lim" "$H/stop-check.sh"; }
ok "a plan with faults in ten tasks holds the coordinator's turn while there is no limit" '! lim 2>"$TMP/held.txt" && grep -q "OWED\|plan: task 02" "$TMP/held.txt"'
( cd "$TMP/lim" && rm -f .stop-count && python3 team.py only coordinator --tasks 01 --owner-said "only task 01" && ./sync.sh coordinator t ) >/dev/null 2>&1
ok "... limited to one clean task, the turn ends with no hold" 'lim && [ ! -e "$TMP/lim/.stop-count" ]'
ok "the stop hook counts the turns that came to their end, in a file that is never saved" 'A="$(cat "$TMP/lim/.turn-count")"; lim; [ "$(cat "$TMP/lim/.turn-count")" -eq $((A + 1)) ] && ! git -C "$TMP/lim" status --porcelain | grep -q turn-count'
ok "turn-start shows the note about plan faults outside the limit" 'TEAM_ROLE=coordinator TEAM_STATE_DIR="$TMP/lim" "$H/turn-start.sh" | grep -q "^PLAN [0-9]* findings outside the owner.s limit (team.py plan --all)"'
# The owner's pause: every hook of every role prints the one line and lets the turn end. Then the wait of the stop hook.
git clone -q -b team-state "$TMP/lim.git" "$TMP/limb" 2>/dev/null; git -C "$TMP/limb" config user.email t@t; git -C "$TMP/limb" config user.name b
co() { ( cd "$TMP/lim" && python3 team.py "$@" && ./sync.sh coordinator t ) >/dev/null 2>&1; }
as_c() { TEAM_ROLE=coordinator TEAM_STATE_DIR="$TMP/lim" "$@"; }; as_b() { TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/limb" TEAM_WAIT_STEP=1 "$@"; }
one_line() { local OUT; OUT="$("$@" 2>&1)" && [ "$(printf '%s\n' "$OUT" | wc -l)" -eq 1 ] && case "$OUT" in "PAUSED by the owner"*"stop for today"*) true ;; *) false ;; esac; }
co only coordinator --lift --owner-said "all of it again"; rm -f "$TMP/lim/.stop-count"
ok "before a pause the coordinator's turn is held by the plan" '! lim 2>/dev/null'
co pause coordinator --owner-said "stop for today"
ok "paused: the stop hook of the coordinator prints one line and lets the turn end, also for the same owed lines" 'one_line lim && one_line lim'
ok "paused: session-start and turn-start of the coordinator print one line and exit 0" 'one_line as_c "$H/session-start.sh" && one_line as_c "$H/turn-start.sh"'
ok "paused: a builder's hooks print the one line, and a turn that ends with a question is let through" 'one_line as_b "$H/turn-start.sh" && one_line as_b "$H/session-start.sh" && say "Shall I go on?" > "$TMP/q.json" && one_line as_b "$H/stop-check.sh" < "$TMP/q.json"'
ok "paused: due prints PAUSED by the owner and exits 0 for every role, and no task starts" '( cd "$TMP/lim" && for R in coordinator builder-1 reviewer-1; do python3 team.py due $R | grep -q "^PAUSED by the owner" || exit 1; done; python3 team.py card coordinator 01 --status "In progress" --held-by builder-1 2>&1 | grep -q "REFUSED Task 01 cannot start: the team is paused by the owner" )'
co resume coordinator --owner-said "go on"; rm -f "$TMP/lim/.stop-count"
ok "resumed: the coordinator's turn is held again, and the builder's hook prints its brief" '! lim 2>/dev/null && as_b "$H/turn-start.sh" | grep -q "Team state for builder-1"'
co only coordinator --tasks 01 --owner-said "only task 01"; co send coordinator --to builder-1 --type info --subject "a first note for you"
ok "wait_seconds is off by default: a record that waits holds the turn once, then it ends at once" '! say "Saved." | as_b "$H/stop-check.sh" 2>"$TMP/wait.txt" && grep -q "DUE message .* a first note for you" "$TMP/wait.txt" && say "Saved." | as_b "$H/stop-check.sh" && [ ! -e "$TMP/limb/.wait-count" ]'
co setting coordinator --key wait_seconds --value 2; git -C "$TMP/limb" pull -q --rebase origin team-state 2>/dev/null
rm -f "$TMP/limb/.stop-count"
ok "wait_seconds set: a line the turn was held for already starts no other turn, the hook waits and the turn ends" '! say "Saved." | as_b "$H/stop-check.sh" 2>/dev/null && T0=$SECONDS && say "Saved." | as_b "$H/stop-check.sh" 2>/dev/null && [ $((SECONDS - T0)) -ge 2 ]'
co setting coordinator --key wait_seconds --value 900   # the hook looks on until the record is there, however long the save beside it takes
say "Saved." | as_b "$H/stop-check.sh" >/dev/null 2>&1   # the changed setting is a new record: the hold for it is used up here
( sleep 2; co send coordinator --to builder-1 --type info --subject "a second note for you" ) &
ok "... a record that arrives while the hook waits starts the next turn, without a model until then" '! say "Saved." | as_b "$H/stop-check.sh" 2>"$TMP/wait.txt" && grep -q "a second note for you" "$TMP/wait.txt"'; wait; co setting coordinator --key wait_seconds --value 8
co pause coordinator --owner-said "stop for today"
ok "... and a paused team is not woken by the wait" 'say "Saved." > "$TMP/q.json" && one_line as_b "$H/stop-check.sh" < "$TMP/q.json"'
# One role rests: its hooks print one line and hold nothing; the coordinator's hook works on and asks for no chat of the resting role.
co resume coordinator --owner-said "go on"; co send coordinator --to builder-1 --type info --subject "a third note for you"; co role coordinator --name builder-1 --model sonnet; co pause coordinator --roles builder-1 --owner-said "builder-1 stops for today"
rest_line() { local OUT; OUT="$("$@" 2>&1)" && [ "$(printf '%s\n' "$OUT" | wc -l)" -eq 1 ] && case "$OUT" in "RESTS builder-1, by the owner"*"stops for today"*) true ;; *) false ;; esac; }
git -C "$TMP/limb" pull -q --rebase origin team-state 2>/dev/null; rm -f "$TMP/limb/.stop-count"
ok "a role at rest: its start hooks print one line" 'rest_line as_b "$H/turn-start.sh" && rest_line as_b "$H/session-start.sh"'
ok "... its turn ends, whatever waits for it" 'say "Saved." > "$TMP/q.json" && rest_line as_b "$H/stop-check.sh" < "$TMP/q.json"'
ok "... and the coordinator's own brief goes on" 'as_c "$H/turn-start.sh" > "$TMP/co.brief" && grep -q "Team state for coordinator\|^BRIEF" "$TMP/co.brief" && grep -q "^RESTS builder-1" "$TMP/co.brief"'
co resume coordinator --roles builder-1 --owner-said "go on"; co pause coordinator --owner-said "stop for today"
# What the owner told the coordinator reaches every role as a record: a limit, then its lifting with the owner's words, then a new task.
co resume coordinator --owner-said "go on"; co only coordinator --tasks 01 --owner-said "only task 01, then stop"
ok "the owner's limit is in the brief of a builder at the start of its turn, with the owner's words and the time" 'as_b "$H/turn-start.sh" | grep -q "^OWNER LIMIT (20.* UTC): only tasks \[.01.\]: \"only task 01, then stop\""'
co only coordinator --lift --owner-said "go on with all tasks"; co send coordinator --to builder-1 --type assign --task 02 --subject "task 02 is yours now"
ok "... the lifting, recorded by the coordinator with the owner's words, is in the builder's brief at its next turn" 'echo 5 > "$TMP/limb/.turn-count"; as_b "$H/turn-start.sh" > "$TMP/lifted.txt"; grep -q "^OWNER LIMIT LIFTED (20.* UTC): \"go on with all tasks\"" "$TMP/lifted.txt" && grep -q "a limit the owner gave earlier, in this chat or any other, no longer holds" "$TMP/lifted.txt"'
ok "... and due gives the builder the new task" '( cd "$TMP/limb" && python3 team.py due builder-1 > "$TMP/due-b.txt"; [ $? -eq 3 ] && grep -q "assign from coordinator: task 02 is yours now" "$TMP/due-b.txt" )'
# The files the tool rebuilds are restored before an update, whether git tracks them or not.
( cd "$S" && echo "<!-- changed here -->" >> DASHBOARD.html && echo changed >> BOARD.md; cd "$TMP/b" && python3 team.py status builder-1 --doing "a newer record" --next y && ./sync.sh builder-1 t ) >/dev/null 2>&1
ok "board files that git does not track, and a changed dashboard: the update still works and the dashboard is restored" '! git -C "$S" ls-files --error-unmatch BOARD.md 2>/dev/null && "$H/turn-start.sh" > "$TMP/turn.txt" && ! grep -q "could not be updated" "$TMP/turn.txt" && [ "$(git -C "$S" rev-parse HEAD)" = "$(git -C "$TMP/remote.git" rev-parse team-state)" ] && ! grep -q "changed here" "$S/DASHBOARD.html"'
( cd "$S" && python3 team.py board && git add -f BOARD.md board.json && git commit -qm "as before 3.1: the board files are tracked" && git push -q origin HEAD:team-state && echo changed >> BOARD.md && echo " " >> board.json
  cd "$TMP/b" && git pull -q --rebase origin team-state && python3 team.py status builder-1 --doing "one more record" --next y && git add -A && git commit -qm r && git push -q origin HEAD:team-state ) >/dev/null 2>&1
ok "a copy from before 3.1 that still tracks the board files: they are restored and the update works" 'git -C "$S" ls-files --error-unmatch BOARD.md >/dev/null && "$H/turn-start.sh" > "$TMP/turn.txt" && ! grep -q "could not be updated" "$TMP/turn.txt" && [ "$(git -C "$S" rev-parse HEAD)" = "$(git -C "$TMP/remote.git" rev-parse team-state)" ] && [ -z "$(git -C "$S" status --porcelain)" ]'
rm -f "$S/.stop-count"; BIN="$TMP/bin"; mkdir -p "$BIN"; for c in bash git python3 perl cat grep cut head rm echo dirname sed tr ls mkdir cp env sort date; do p=$(command -v $c) && ln -sf "$p" "$BIN/$c"; done
ok "without the timeout command the hooks still work (perl stands in)" 'rm -f "$S/.brief-mark"; PATH="$BIN" "$H/turn-start.sh" | grep -q "Team state for coordinator"'
# The time limits: one table, its sums, and the longest honest case of two hooks on a made-up clock.
LIMITS="$TOOL/limits.sh"
ok "E: the hooks read a copy of the one table, and settings.json carries its limits" 'cmp -s "$LIMITS" "$HOOKS/limits.sh" && python3 -c "
import json, re, sys
at = dict(re.findall(r\"(?m)^(\w+)=(\d+)\", open(sys.argv[1]).read())); hooks = json.load(open(sys.argv[2]))[\"hooks\"]
names = dict(SessionStart=\"HOOK_START\", UserPromptSubmit=\"HOOK_TURN\", PreToolUse=\"HOOK_GUARD\", Stop=\"HOOK_STOP\", PreCompact=\"HOOK_COMPACT\")
sys.exit(any(h[\"timeout\"] != int(at[names[e]]) for e, all in hooks.items() for one in all for h in one[\"hooks\"]))" "$LIMITS" "$HOOKS/../settings.json"'
ok "E: the waits of each hook add up to less than its limit, and each wait in a hook is one that its line names" 'python3 -c "
import re, sys
table, hooks = open(sys.argv[1]).read(), sys.argv[2]
at = {n: int(v) for n, v in re.findall(r\"(?m)^(\w+)=(\d+)\", table)}
of = {n: said.split(\";\")[0].split() for n, said in re.findall(r\"(?m)^(HOOK_\w+)=.*# of: (.*)$\", table)}
shared = set(re.findall(r\"LIMIT_\w+\", open(hooks + \"/lib.sh\").read()))
for hook, name in dict(HOOK_START=\"session-start\", HOOK_TURN=\"turn-start\", HOOK_STOP=\"stop-check\", HOOK_GUARD=\"guard\").items():
    used = set(re.findall(r\"limited .?\\\$(LIMIT_\w+)\", open(hooks + \"/\" + name + \".sh\").read()))
    assert used <= set(of[hook]), (name, used)
assert len(of) == 5 and all(sum(at[x] for x in names) < at[hook] for hook, names in of.items()), of" "$LIMITS" "$HOOKS"'
cp "$LIMITS" "$H/limits.sh"   # these cases judge the limits themselves, by a clock of their own
SLOW="$TMP/slow"; mkdir -p "$SLOW"; REALPY="$(command -v python3)"; REALDATE="$(command -v date)"   # every wait that asks the server takes its whole limit; each call of the tool five seconds
printf '#!/bin/sh\necho "$1" >> "%s/clock"\n' "$SLOW" > "$SLOW/ahead"   # one line for each wait: two programs of one pipe add theirs at the same moment
printf "#!/bin/sh\nawk '{n += \$1} END {print n}' '%s/clock'\n" "$SLOW" > "$SLOW/now"
printf '#!/bin/sh\n[ "$*" = "+%%s" ] && exec "%s/now"; exec %s "$@"\n' "$SLOW" "$REALDATE" > "$SLOW/date"
printf '#!/bin/sh\n%s/ahead 5; exec %s "$@"\n' "$SLOW" "$REALPY" > "$SLOW/python3"; printf '#!/bin/sh\n%s/ahead "$1"\n' "$SLOW" > "$SLOW/sleep"
printf '#!/bin/sh\nN="$1"; shift; case "$*" in *fetch*|*sync.sh*|*doctor*) %s/ahead "$N"; exit 124 ;; esac; exec "$@"\n' "$SLOW" > "$SLOW/timeout"; chmod +x "$SLOW"/*
took() { local MOST="$1"; shift; echo 1000 > "$SLOW/clock"; PATH="$SLOW:$PATH" "$@" > "$SLOW/out" 2>&1; echo "$(($("$SLOW/now") - 1000)) of $MOST" >> "$SLOW/out"; [ $(($("$SLOW/now") - 1000)) -lt "$MOST" ]; }
DAYF="$(git -C "$TMP/limb" rev-parse --absolute-git-dir)/kit-doctor-day"; rm -f "$DAYF"
start_slow() { printf '{"model":"another-model"}' | as_b "$H/session-start.sh"; }
ok "E: the start of a chat with a server that hangs at every question ends before its limit" 'took "$(sed -n "s/^HOOK_START=\([0-9]*\).*/\1/p" "$LIMITS")" start_slow'
ok "E: ... a daily look that did not come to its end is not marked as done, and is said" '[ ! -e "$DAYF" ] && grep -q "did not come to its end" "$SLOW/out"'
start_slow > "$SLOW/out2" 2>&1; ok "E: ... the next start makes it up" '[ -s "$DAYF" ]'
co setting coordinator --key wait_seconds --value 3600; co resume coordinator --owner-said "go on"; git -C "$TMP/limb" pull -q --rebase origin team-state 2>/dev/null
stop_slow() { say "Saved." | TEAM_WAIT_STEP=300 TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/limb" "$H/stop-check.sh"; }
quiet_b() { local I; ( cd "$TMP/limb"; for I in $(python3 team.py inbox builder-1 | sed -n 's/.*"id": "\([^"]*\).*/\1/p'); do python3 team.py ack builder-1 "$I"; done; python3 team.py read builder-1; ./sync.sh builder-1 x ) >/dev/null 2>&1; }; quiet_b
ok "E: a turn that ends and waits for an hour beside a slow server ends before its limit: it reads the clock" 'took "$(sed -n "s/^HOOK_STOP=\([0-9]*\).*/\1/p" "$LIMITS")" stop_slow && [ "$("$SLOW/now")" -gt 3000 ]'; cp "$ROOMY" "$H/limits.sh"
co setting coordinator --key wait_seconds --value 0; git -C "$TMP/limb" pull -q --rebase origin team-state 2>/dev/null
ok "E: without the timeout command a limit ends what the program started too, with the same exit code" '( HOOKS="$HOOKS"; cd "$TMP"; eval "$(sed -n "/^limited()/,/^}/p" "$HOOKS/lib.sh")"; PATH="$BIN"; limited 1 bash -c "bash -c \"exec /bin/sleep 47\" & echo \$! > \"$TMP/child\"; wait"; [ $? -eq 124 ] ) && case "$(ps -o stat= -p "$(cat "$TMP/child")")" in ""|Z*) true ;; *) false ;; esac'
git -C "$S" remote set-url origin "$TMP/nowhere.git"
ok "without network the failure is shown, and the last saved copy is still read" '"$H/turn-start.sh" | grep -q "could not be updated" && rm -f "$S/.brief-mark" && "$H/turn-start.sh" | grep -q "Team state for coordinator"'
ok "TEAM_ROLE and TEAM_STATE_DIR let several roles share one folder" 'TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/b" "$H/turn-start.sh" | grep -q "Team state for builder-1"'
# A second copy of the repository, with its own state folder: roles, records that were never shared, the server's answers.
K="$TMP/k"; mkdir -p "$K"; git clone -q -b dev "$TMP/remote.git" "$K/code" 2>/dev/null; KH="$K/code/.claude/hooks"; cp "$HOOKS"/*.sh "$KH/"
k() { CLAUDE_PROJECT_DIR="$K/code" "$@"; }
k "$KH/session-start.sh" reviewer-1 >/dev/null 2>&1
ok "a folder that holds one role refuses a second role and says how to run one" '! k "$KH/session-start.sh" qa >/dev/null && k "$KH/session-start.sh" qa | grep -q "TEAM_ROLE" && [ "$(cat "$K/state/.role")" = reviewer-1 ]'
ok "the same role again is accepted, and TEAM_ROLE never changes the stored role" 'k "$KH/session-start.sh" reviewer-1 >/dev/null && TEAM_ROLE=qa k "$KH/session-start.sh" >/dev/null && [ "$(cat "$K/state/.role")" = reviewer-1 ]'
ok "the stored role wins: with TEAM_ROLE naming another role, the hooks still act as the stored one" 'echo "{\"tool_input\":{\"command\":\"git push origin main\"}}" > "$TMP/push-main.json"; ! TEAM_ROLE= k "$KH/guard.sh" < "$TMP/push-main.json" >/dev/null 2>&1 && TEAM_ROLE=qa k "$KH/turn-start.sh" 2>/dev/null | grep -q "Team state for reviewer-1"'
ok "a role is replaced only on purpose" 'k "$KH/session-start.sh" qa --replace >/dev/null && [ "$(cat "$K/state/.role")" = qa ] && k "$KH/session-start.sh" reviewer-1 --replace >/dev/null'
( cd "$K/state" && git config user.email t@t && git config user.name t && python3 team.py status reviewer-1 --doing "kept work" --next y && git add -A && git commit -qm "reviewer-1: local only" ) >/dev/null 2>&1
stopk() { say "Saved here. The shared copy cannot be reached." | k "$KH/stop-check.sh" 2>"$TMP/k.err"; }
ok "saved but not shared costs one extra turn, not three: then the hook shares it itself, and one hold more only gives the wake line of that" '! stopk && { stopk || { grep -q "^WAKE " "$TMP/k.err" && stopk; }; } && [ -z "$(git -C "$K/state" log --oneline origin/team-state..HEAD)" ]'
mkdir -p "$K/gone"; mv "$K/state" "$K/gone/state"; k "$KH/session-start.sh" reviewer-1 >/dev/null 2>&1
ok "a lost state folder is made again from the local branch: records that were never shared are kept" 'grep -q "kept work" "$K/state/status/reviewer-1.json"'
git init -q --bare "$TMP/fresh.git"; git -C "$K/state" remote set-url origin "$TMP/fresh.git"
ok "a server without the branch team-state: the save says so and names the upload" '( cd "$K/state" && ./sync.sh reviewer-1 t ) 2>&1 | grep -q "has no branch team-state yet"'
git -C "$K/state" remote set-url origin "$TMP/nowhere.git"
ok "a server that cannot be reached: the save says so" '( cd "$K/state" && ./sync.sh reviewer-1 t ) 2>&1 | grep -q "cannot be reached"'
# A neighbour: another repository whose ../state belongs to someone else.
N="$TMP/n"; mkdir -p "$N"; git clone -q -b team-state "$TMP/remote.git" "$N/state" 2>/dev/null; echo builder-2 > "$N/state/.role"
git init -q -b dev "$N/code"; mkdir -p "$N/code/.claude/hooks"; cp "$HOOKS"/*.sh "$N/code/.claude/hooks/"
n() { CLAUDE_PROJECT_DIR="$N/code" "$@"; }
ok "a state folder that belongs to another repository is not used: the start says so, the other hooks are silent, its role is not touched" 'n "$N/code/.claude/hooks/session-start.sh" qa | grep -q "belongs to another repository" && [ -z "$(n "$N/code/.claude/hooks/turn-start.sh"; say "why?" | n "$N/code/.claude/hooks/stop-check.sh" 2>&1)" ] && [ "$(cat "$N/state/.role")" = builder-2 ]'
ok "TEAM_STATE_DIR names a state folder of its own, also beside a neighbour" 'rm -f "$TMP/b/.brief-mark"; TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/b" n "$N/code/.claude/hooks/turn-start.sh" | grep -q "Team state for builder-1"'
# check-skills.sh on a small set of instruction files of its own: one code host, one tracker, placeholders.
C="$TMP/c"; mkdir -p "$C/.claude/hooks" "$C/.claude/skills/task-loop" "$C/.claude/skills/builder"; cp "$HOOKS/check-skills.sh" "$C/.claude/hooks/"
printf -- '---\nname: task-loop\ndescription: the steps\n---\nPost the plan in the tracker: the issue of the task, or a note on its card. For a helper: team.py copy <role> NN, team.py helper. A helper commits and never publishes. Code that reads a language or a format has a reference.\n' > "$C/.claude/skills/task-loop/SKILL.md"
printf -- '---\nname: builder\ndescription: builds for <PROJECT>\n---\nLoad `task-loop`.\nBranch from `<DEV>`. Approve on the code host. On GitHub: `gh pr review`.\n## Records you write\nteam.py status, team.py send, team.py search, team.py finish, team.py takeover\n## The same for every role\nnever a question to the owner in this chat. Code that reads a language or a format: as the task loop says.\n- **When:** a task comes.\n- **Do:** its work.\n- **Never:** more than that.\n- **Done when:** it is reported.\n- **Records:** its report.\n- **If stuck:** a question.\n- **Checked by:** reviewer: another chat.\n## Project additions\nNone yet.\n' > "$C/.claude/skills/builder/SKILL.md"
echo "# <PROJECT>: branch from <DEV>" > "$C/CLAUDE.md"
cs() { "$C/.claude/hooks/check-skills.sh" "$@"; }
ok "check-skills: the kit's files with their placeholders pass before an install" 'cs --kit | grep -q "2 skill files, 0 faults"'
ok "check-skills: a mark for the code host that is opened and not closed with its own word is a fault of the kit itself" 'cp "$C/.claude/skills/builder/SKILL.md" "$TMP/builder.keep" && echo "Record it <!-- unless local -->with its number<!-- /unless local -->." >> "$C/.claude/skills/builder/SKILL.md" && cs --kit && echo "Record it <!-- unless local -->with its number<!-- end -->." >> "$C/.claude/skills/builder/SKILL.md" && ! cs --kit > "$TMP/cs.txt"; cp "$TMP/builder.keep" "$C/.claude/skills/builder/SKILL.md"; grep -q "FAIL  .claude/skills/builder/SKILL.md:[0-9]*: a mark of the kit for the code host has no other half" "$TMP/cs.txt"'
ok "D23: check-skills: a task loop without the rules for a helper fails, and says which" 'F="$C/.claude/skills/task-loop/SKILL.md"; cp "$F" "$TMP/loop.keep" && sed "s/ A helper commits and never publishes\\.//" "$TMP/loop.keep" > "$F" && ! cs --kit > "$TMP/cs.txt"; cp "$TMP/loop.keep" "$F"; grep -q "FAIL  task-loop: does not hold the rules for a helper (it commits and never publishes, it works in a copy)" "$TMP/cs.txt"'
ok "M14: check-skills: a builder skill that does not name the bar for code that reads a language or a format fails" 'F="$C/.claude/skills/builder/SKILL.md"; cp "$F" "$TMP/builder.keep" && sed "s/reads a language or a format/reads/" "$TMP/builder.keep" > "$F" && ! cs --kit > "$TMP/cs.txt"; cp "$TMP/builder.keep" "$F"; grep -q "FAIL  builder: does not say what the bar is for code that reads" "$TMP/cs.txt"'
ok "M11: check-skills: a skill that speaks of a helper and does not name team.py helper fails" 'F="$C/.claude/skills/builder/SKILL.md"; cp "$F" "$TMP/builder.keep" && echo "Start a helper for it." >> "$F" && ! cs --kit > "$TMP/cs.txt"; cp "$TMP/builder.keep" "$F"; grep -q "FAIL  builder: speaks of a helper and does not name team.py helper" "$TMP/cs.txt"'
ok "check-skills: a skill that shows a NOT PASS without its classed defects, or a first report without its attacks, fails" 'F="$C/.claude/skills/builder/SKILL.md"; cp "$F" "$TMP/builder.keep" && printf "%s\n" "team.py finish x --result \"NOT PASS\" --ref commit=<sha> --defects 2" "team.py finish x --result done --faults \"planted=3 caught=3\"" >> "$F" && ! cs --kit > "$TMP/cs.txt"; cp "$TMP/builder.keep" "$F"; grep -q "FAIL  builder: shows a NOT PASS without --defect" "$TMP/cs.txt" && grep -q "FAIL  builder: shows a first report without --attacked" "$TMP/cs.txt"'
ok "D22: check-skills: a product manager skill that does not say how lists are drafted side by side fails; with the paragraph it passes" 'mkdir -p "$C/.claude/skills/product-manager" && sed -e "s/^name: builder/name: product-manager/" "$C/.claude/skills/builder/SKILL.md" > "$C/.claude/skills/product-manager/SKILL.md" && ! cs --kit > "$TMP/cs.txt"; grep -q "FAIL  product-manager: does not say how lists are drafted side by side" "$TMP/cs.txt" && echo "Lists drafted side by side: a helper may draft lists from one finished list as the form (team.py helper)." >> "$C/.claude/skills/product-manager/SKILL.md" && cs --kit | grep -q "3 skill files, 0 faults"; RC=$?; rm -f "$C/.claude/skills/product-manager/SKILL.md"; rmdir "$C/.claude/skills/product-manager"; [ $RC = 0 ]'
ok "check-skills: after an install an unfilled placeholder fails, with file and line" '! cs --installed dev > "$TMP/cs.txt" && grep -q "FAIL  CLAUDE.md:1: the placeholder <PROJECT> is not filled" "$TMP/cs.txt" && grep -q "builder/SKILL.md:6: the placeholder <DEV> is not filled" "$TMP/cs.txt"'
sed "s/<PROJECT>/Demo/g; s/<DEV>/dev/g" "$C/CLAUDE.md" > "$C/x" && mv "$C/x" "$C/CLAUDE.md"; sed "s/<PROJECT>/Demo/g; s/<DEV>/dev/g" "$C/.claude/skills/builder/SKILL.md" > "$C/x" && mv "$C/x" "$C/.claude/skills/builder/SKILL.md"
ok "check-skills: filled files pass, and the settings beside the project say that it is installed" 'cs --installed dev >/dev/null && mkdir -p "$TMP/cst" && cp "$TOOL"/team*.py "$ROOMY" "$TMP/cst/" && echo "{\"merge\": {\"dev\": \"team/dev\"}}" > "$TMP/cst/config.json" && ! TEAM_STATE_DIR="$TMP/cst" cs > "$TMP/cs.txt" && grep -q "names the branch dev, and this project.s development branch is team/dev" "$TMP/cs.txt"'
cp "$HOOKS/turn-start.sh" "$C/.claude/hooks/"; echo "# made for <PROJECT>" >> "$C/.claude/hooks/turn-start.sh"
ok "check-skills: a placeholder left in a hook script fails after an install, with file and line; in the kit too, since setup fills none there" '! cs --installed dev > "$TMP/cs.txt" && grep -q "FAIL  .claude/hooks/turn-start.sh:[0-9]*: the placeholder <PROJECT> is not filled" "$TMP/cs.txt" && ! cs --kit >/dev/null'; rm -f "$C/.claude/hooks/turn-start.sh"
mkdir -p "$C/.claude/rules"; echo "# Demo: the team rules. Branch from <DEV>." > "$C/.claude/rules/team.md"; echo "{\"rules\": \".claude/rules/team.md\"}" > "$TMP/cst/config.json"
ok "check-skills: the rules file named in the settings is the one that is checked, and a rules file that does not exist fails" '! TEAM_STATE_DIR="$TMP/cst" cs > "$TMP/cs.txt" && grep -q "FAIL  .claude/rules/team.md:1: the placeholder <DEV> is not filled" "$TMP/cs.txt" && ! cs --installed dev no/such.md > "$TMP/cs.txt" && grep -q "the rules file does not exist" "$TMP/cs.txt"'
# The project's own lines: a PROJECT.md of a role, and the lines of a skill under "Project additions" up to the next heading.
cp "$C/.claude/skills/builder/SKILL.md" "$TMP/cs.skill"
printf 'GitHub here: REST only (`gh api`).\nThe acceptance list is on each task issue.\nOur second branch is `dev`.\n' > "$C/.claude/skills/builder/PROJECT.md"
sed '$d' "$TMP/cs.skill" > "$C/.claude/skills/builder/SKILL.md"; cat "$C/.claude/skills/builder/PROJECT.md" >> "$C/.claude/skills/builder/SKILL.md"
ok "check-skills: the project's own lines may name its code host and its issues: a PROJECT.md and the lines under Project additions pass, before and after an install" 'cs --kit > "$TMP/cs.txt" && cs --installed dev >> "$TMP/cs.txt" && [ "$(grep -c "2 skill files, 0 faults" "$TMP/cs.txt")" = 2 ]'
ok "check-skills: a branch named dev in the project's own lines is the project's business; the kit's own lines are still checked for it" '! cs --installed team/dev > "$TMP/cs.txt" && grep -q "FAIL  CLAUDE.md:1: names the branch dev" "$TMP/cs.txt" && grep -q "builder/SKILL.md:6: names the branch dev" "$TMP/cs.txt" && ! grep -q "PROJECT.md\|SKILL.md:[12][0-9]" "$TMP/cs.txt"'
echo "Name the task <TASK> in the title." >> "$C/.claude/skills/builder/PROJECT.md"; echo "Name the task <TASK> in the title." >> "$C/.claude/skills/builder/SKILL.md"
ok "check-skills: a placeholder in the project's own lines still fails after an install, in both files, and passes before one" '! cs --installed dev > "$TMP/cs.txt" && grep -q "FAIL  .claude/skills/builder/PROJECT.md:4: the placeholder <TASK> is not filled" "$TMP/cs.txt" && grep -q "FAIL  .claude/skills/builder/SKILL.md:22: the placeholder <TASK> is not filled" "$TMP/cs.txt" && [ "$(grep -c "^FAIL" "$TMP/cs.txt")" = 2 ] && cs --kit >/dev/null'
rm -f "$C/.claude/skills/builder/PROJECT.md"; sed '$d' "$TMP/cs.skill" > "$C/.claude/skills/builder/SKILL.md"; printf 'GitHub here: REST only.\n## Later\nOpen the pull request with `gh pr create`.\n' >> "$C/.claude/skills/builder/SKILL.md"
ok "check-skills: the project's own lines end at the next heading: a step for one code host after it fails, with its line" '! cs --kit > "$TMP/cs.txt" && grep -q "FAIL  .claude/skills/builder/SKILL.md:21: names one code host as a required step" "$TMP/cs.txt" && [ "$(grep -c "^FAIL" "$TMP/cs.txt")" = 1 ]'
cp "$TMP/cs.skill" "$C/.claude/skills/builder/SKILL.md"
echo "Create the task with \`gh issue create\` before you start." >> "$C/.claude/skills/task-loop/SKILL.md"
ok "check-skills: a required step that works on one code host only fails, and so does a step that asks for an issue" '! cs --kit > "$TMP/cs.txt" && grep -q "names one code host as a required step" "$TMP/cs.txt" && grep -q "asks for an issue" "$TMP/cs.txt"'
# The two rules for whoever writes the kit are not applied in an installed project; a rules file the project kept as its own is searched for a placeholder only.
echo "Open the pull request with \`gh pr create\` and close the issue." >> "$C/CLAUDE.md"
ok "check-skills: in an installed project the code-host rule and the issue rule are not applied to any file, with the option and with the settings found; before an install both files fail" 'cs --installed dev > "$TMP/cs.txt" && grep -q "2 skill files, 0 faults" "$TMP/cs.txt" && echo "{\"merge\": {\"dev\": \"dev\"}}" > "$TMP/cst/config.json" && TEAM_STATE_DIR="$TMP/cst" cs > "$TMP/cs.txt" && grep -q "2 skill files, 0 faults" "$TMP/cs.txt" && ! cs --kit > "$TMP/cs.txt" && grep -q "FAIL  CLAUDE.md:2: names one code host" "$TMP/cs.txt" && grep -q "task-loop/SKILL.md:6: asks for an issue" "$TMP/cs.txt"'
cp "$C/CLAUDE.md" "$C/.claude/kit-rules.md"
ok "check-skills: a rules file that still is the kit's text as installed is checked for the branch name" '! cs --installed team/dev > "$TMP/cs.txt" && grep -q "FAIL  CLAUDE.md:1: names the branch dev" "$TMP/cs.txt"'
echo "Our own rule: the branch dev is ours. Name the task <TASK>." >> "$C/CLAUDE.md"
ok "check-skills: a rules file the project kept as its own (it differs from .claude/kit-rules.md) is searched for a placeholder only; the kit's skills are still checked for the branch name" '! cs --installed team/dev > "$TMP/cs.txt" && [ "$(grep -c "FAIL  CLAUDE.md" "$TMP/cs.txt")" = 1 ] && grep -q "FAIL  CLAUDE.md:3: the placeholder <TASK> is not filled" "$TMP/cs.txt" && grep -q "builder/SKILL.md:6: names the branch dev" "$TMP/cs.txt"'
rm -f "$C/.claude/kit-rules.md"
mkdir -p "$TMP/csl"; cp "$TOOL"/team*.py "$ROOMY" "$TMP/csl/"; echo '{"host": "local"}' > "$TMP/csl/config.json"
ok "check-skills: installed without a code host, a line of the kit that still names a pull request or an issue fails with file and line; with a code host it does not" 'TEAM_STATE_DIR="$TMP/csl" cs --installed dev > "$TMP/cs.txt"; grep -q "FAIL  CLAUDE.md:[0-9]*: names pull request, and this project has no code host" "$TMP/cs.txt" && echo "{\"host\": \"github\"}" > "$TMP/csl/config.json" && ! TEAM_STATE_DIR="$TMP/csl" cs --installed dev | grep -q "no code host"'
# The allow list holds both ways of writing a state command, and the guard lets both through.
SET="$HOOKS/../settings.json"; [ -f "$SET" ] || SET="$HOOKS/settings.json"
ok "F15: ... and from inside a copy, where the state folder is one level further up" 'grep -qF "\"Bash(../../state/checks.sh *)\"" "$SET" && grep -qF "\"Bash(python3 ../../state/team.py *)\"" "$SET"'
ok "the allow list names the state tool and the save both ways: from the code folder and from inside the state folder" '( for F in "Bash(python3 ../state/team.py \*)" "Bash(python3 team.py \*)" "Bash(../state/sync.sh \*)" "Bash(./sync.sh \*)"; do grep -q "\"$F\"" "$SET" || exit 1; done )'
ok "guard: both forms of a state command pass" 'g "python3 ../state/team.py show builder-1" && g "cd ../state && python3 team.py show builder-1" && g "../state/sync.sh builder-1 x" && g "cd ../state && ./sync.sh builder-1 x"'
# The preflight (team.py doctor) in a role folder made like an install, and the model of the chat read from the hook's input.
P="$TMP/p"; git init -q --bare "$P.git"; git init -q -b dev "$P/code"; mkdir -p "$P/code/.claude/hooks" "$P/code/.claude/skills/builder" "$P/home" "$P/home2"
cp "$HOOKS"/*.sh "$P/code/.claude/hooks/"; cp "$SET" "$P/code/.claude/settings.json"; echo 3.1 > "$P/code/.claude/kit-version"
echo "# Demo: the team rules" > "$P/code/CLAUDE.md"; echo "Build Demo." > "$P/code/.claude/skills/builder/SKILL.md"
echo '{"rules": "CLAUDE.md", "docs": {"requirements": "docs/PRD.md"}}' > "$P/code/.claude/kit-filled.json"
( cd "$P/code" && git config user.email t@t && git config user.name t && git remote add origin "$P.git" && git add -A && git commit -qm c && git push -q origin dev
  { git worktree add -q --orphan -b team-state ../state 2>/dev/null || { git worktree add -q --detach ../state && ( cd ../state && git checkout -q --orphan team-state && git rm -rfq . ); }; }
  cp "$TOOL"/team*.py "$TOOL"/sync.sh "$TOOL"/gate.sh "$ROOMY" "$TOOL"/.gitattributes "$TOOL"/.gitignore ../state/; cd ../state; echo 3.1 > VERSION
  echo '{"host": "local", "tracker": "none", "rules": "CLAUDE.md", "docs": {"requirements": "docs/PRD.md"}, "checks": {"full": {"tests": "python3 -m unittest"}}, "wake": "person", "roles": {"builder-1": {"model": "sonnet"}}}' > config.json
  git add -A && git commit -qm s && git push -q origin team-state ) >/dev/null 2>&1
printf '{"projects": {"%s": {"hasTrustDialogAccepted": true}}}' "$(cd "$P/code" && pwd -P)" > "$P/home/.claude.json"; echo '{"projects": {}}' > "$P/home2/.claude.json"
PH="$P/code/.claude/hooks"; DH="$P/home"
ph() { HOME="$DH" CLAUDE_PROJECT_DIR="$P/code" "$@"; }
doc() { OUTD="$(cd "$P/code" && HOME="$DH" python3 ../state/team.py doctor "$@" 2>&1)"; RCD=$?; }
pc() { ( cd "$P/state" && python3 -c 'import json, sys; c = json.load(open("config.json")); exec(sys.argv[1]); json.dump(c, open("config.json", "w"), indent=2)' "$1" && git commit -qam settings && git push -q origin HEAD:team-state ) >/dev/null 2>&1; }
fault() { ok "doctor names $1, and exits 3" "[ \"\$RCD\" = 3 ] && printf '%s\n' \"\$OUTD\" | grep -q \"^FAULT .*$2\""; }
ph "$PH/session-start.sh" builder-1 > "$TMP/p-first.txt" 2>&1
ok "session-start prints no fault of the preflight in a complete role folder" 'grep -q "Team state for builder-1" "$TMP/p-first.txt" && ! grep -q "^FAULT" "$TMP/p-first.txt"'
doc builder-1
ok "doctor in a complete role folder: one line for each check, no fault, exit 0" '[ "$RCD" = 0 ] && printf "%s\n" "$OUTD" | grep -q "^No fault found" && [ "$(printf "%s\n" "$OUTD" | grep -c "^ok ")" -ge 8 ] && ! printf "%s\n" "$OUTD" | grep -q "^FAULT"'
doc qa; fault "a folder that holds another role" "this folder holds the role builder-1, not qa"
mkdir -p "$P/state/notes"; echo '{}' > "$P/state/notes/x.json"; doc builder-1; clean "$P/state/notes"; fault "records that are not saved" "records that are not saved"
git -C "$P/state" remote set-url origin "$P/nowhere.git"; doc builder-1; git -C "$P/state" remote set-url origin "$P.git"; fault "a shared copy that cannot be reached" "cannot be reached"
echo 9.9 > "$P/code/.claude/kit-version"; doc builder-1; echo 3.1 > "$P/code/.claude/kit-version"; fault "another version in the code folder than in the state" "state tool is version 3.1 and the hooks and skills .* are 9.9"
python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); s["hooks"]["Stop"].append({"hooks": [dict(s["hooks"]["Stop"][0]["hooks"][0], timeout=14700)]}); json.dump(s, open(sys.argv[1], "w"))' "$P/code/.claude/settings.json"
doc builder-1; cp "$SET" "$P/code/.claude/settings.json"; fault "a hook that is registered twice" "the hook stop-check.sh is registered 2 times"
echo "For <PROJECT>." >> "$P/code/CLAUDE.md"; rm -f "$P/code/.git/worktrees/state/kit-doctor-day"; rmdir "$KIT_GATE_DIR"/doctor-* 2>/dev/null; ph "$PH/session-start.sh" < /dev/null > "$TMP/p-day1.txt" 2>&1; ph "$PH/session-start.sh" < /dev/null > "$TMP/p-day2.txt" 2>&1
doc builder-1; echo "# Demo: the team rules" > "$P/code/CLAUDE.md"; fault "a placeholder that is left" "1 placeholders of the kit are not filled, first CLAUDE.md:2: <PROJECT>"
ok "session-start runs the preflight once a day and prints its faults: the first start of the day names the placeholder, the second is quiet" 'grep -q "^FAULT 1 placeholders" "$TMP/p-day1.txt" && grep -q "Team state for builder-1" "$TMP/p-day2.txt" && ! grep -q "^FAULT" "$TMP/p-day2.txt"'
pc 'c["docs"]["requirements"] = "specs/product.md"'; doc builder-1; pc 'c["docs"]["requirements"] = "docs/PRD.md"'; fault "a docs setting changed since the last install" "docs or rules changed since the last install (requirements: docs/PRD.md -> specs/product.md).*runs setup again"
git -C "$P/code" config "url.$P.git.insteadOf" https://git.example.com/team/demo.git; git -C "$P/code" remote set-url origin https://git.example.com/team/demo.git; doc builder-1
git -C "$P/code" remote set-url origin "$P.git"; git -C "$P/code" config --unset "url.$P.git.insteadOf"; fault "a host recorded as local while origin has a server address" "recorded as local, but origin has a server address"
pc 'c["task_limit"] = ["01"]'; doc builder-1; pc 'del c["task_limit"]'; fault "a setting this version does not read" "UNKNOWN SETTING task_limit: not read by this version"
pc 'c["checks"] = {"quick": {}, "full": {}}'; doc builder-1; pc 'c["checks"] = {"full": {"tests": "python3 -m unittest"}}'; fault "check commands that are not named" "no check command is named"
pc 'del c["wake"]'; doc builder-1; fault "that nothing wakes a role" "nothing wakes a role"
pc 'c["wait_seconds"] = 600; c["only"] = ["01"]; c["paused"] = {"owner_said": "stop for today", "time": "now"}'; doc builder-1
ok "doctor: a wake-up by wait_seconds counts, and the owner's limit and pause are shown as notes, not as faults" '[ "$RCD" = 0 ] && printf "%s\n" "$OUTD" | grep -q "^ok .*wait_seconds 600" && printf "%s\n" "$OUTD" | grep -q "^NOTE .*limit is set: work only on tasks \[.01.\]" && printf "%s\n" "$OUTD" | grep -q "^NOTE .*PAUSED by the owner"'
pc 'del c["wait_seconds"], c["only"], c["paused"]; c["wake"] = "person"'
# D18, D13: what the project's own probes say about its check commands; without a probe the line says "not checked".
doc builder-1
ok "D13: doctor --code: without a probe the framework's own limit for each test is said to be not checked" 'printf "%s\n" "$OUTD" | grep -q "^NOTE .*own time limit for each test: not checked (the project names no command that prints it: setting checks.limit_probe)"'
pc 'c["checks"] = {"full": {"unit": "true", "all": "true"}}'; doc builder-1
ok "D18: doctor --code: two full commands and no probe: whether they start the same tests is not checked, and one full command is the rule" 'printf "%s\n" "$OUTD" | grep -q "^NOTE .*2 full commands are set (unit, all); whether they start the same tests: not checked .*setting checks.list_probe.*One full command is the rule"'
pc 'c["checks"]["list_probe"] = "if [ \"$1\" = unit ]; then printf \"t_a\\nt_b\\n\"; else printf \"t_a\\nt_b\\nt_c\\n\"; fi"; c["checks"]["limit_probe"] = "echo 60"'; doc builder-1
ok "D18: ... with the project's probe (checks.list_probe) the overlap is counted: the two full commands start 2 of the same tests" 'printf "%s\n" "$OUTD" | grep -q "^NOTE .*the two full commands unit and all start 2 of the same tests"'
ok "D13: ... and with checks.limit_probe the framework's default limit is named, with the advice to name it in the project" 'printf "%s\n" "$OUTD" | grep -q "^NOTE .*own time limit for each test is the framework.s default (60 s); name it in the project"'
pc 'c["checks"] = {"full": {"tests": "python3 -m unittest"}}'
DH="$P/home2"; doc builder-1; DH="$P/home"; fault "a code folder the product was not told to trust, with the product's own message" "not been told to trust the code folder, so the allow list is ignored.*Ignoring N permissions.allow entries"
python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); s["permissions"]["allow"] = []; json.dump(s, open(sys.argv[1], "w"))' "$P/code/.claude/settings.json"; doc builder-1; cp "$SET" "$P/code/.claude/settings.json"; fault "an allow list without the state tool" "allow list of .claude/settings.json does not hold"
# The hook's input names the model: recorded for the role, saved, and owed only when it differs from the configured one.
owed_model() { ( cd "$P/state" && git pull -q --rebase origin team-state 2>/dev/null; python3 team.py cycle 2>&1 | grep "switch the chat of" ); }
printf '{"hook_event_name": "SessionStart", "source": "startup", "model": "claude-sonnet-4-5"}' | ph "$PH/session-start.sh" >/dev/null 2>&1
ok "session-start reads the model from the hook's input, records it for its role and shares the record" '[ "$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))[\"model\"])" "$P/state/models/builder-1.json")" = claude-sonnet-4-5 ] && [ -z "$(git -C "$P/state" status --porcelain)" ] && git -C "$P.git" cat-file -e team-state:models/builder-1.json'
ok "M4: the first session of a role names the preflight, while a person sits there" 'printf "%s" "{\"hook_event_name\": \"SessionStart\", \"source\": \"startup\"}" | ph "$PH/session-start.sh" 2>&1 | grep -q "^PREFLIGHT NOT DONE: .*team.py preflight builder-1"'
( cd "$P/state" && python3 team.py preflight builder-1 --done && ./sync.sh builder-1 t ) >/dev/null 2>&1
ok "M4: ... and once it is recorded no session does" '! printf "%s" "{\"hook_event_name\": \"SessionStart\", \"source\": \"startup\"}" | ph "$PH/session-start.sh" 2>&1 | grep -q PREFLIGHT'
ok "... the configured model: nothing is owed" '[ -z "$(owed_model)" ]'
printf '{"hook_event_name": "SessionStart", "source": "resume", "model": {"id": "claude-haiku-4-5", "display_name": "Haiku"}}' | ph "$PH/session-start.sh" >/dev/null 2>&1
ok "... another model, and the chat has recorded no status yet: nothing is owed for a role whose chat may not have started (C15b)" '[ -z "$(owed_model)" ]'
( cd "$P/state" && TEAM_ROLE=builder-1 python3 team.py status builder-1 --doing "reads the project" --next "wait for a task" && TEAM_ROLE=builder-1 ./sync.sh builder-1 "first status" ) >/dev/null 2>&1
ok "... another model: one line that names both" '[ "$(owed_model | wc -l)" -eq 1 ] && owed_model | grep -q "builder-1 to sonnet: it runs on claude-haiku-4-5"'
doc; ok "S16: the doctor notes a chat on another model than the configured one: the owner may have chosen it, so it is no fault" 'grep -q "^NOTE .*builder-1 runs on claude-haiku-4-5, and its configured model is sonnet" <<< "$OUTD" && ! grep -q "^FAULT .*runs on" <<< "$OUTD"'
N0="$(git -C "$P.git" rev-list --count team-state)"; printf '{"model": {"id": "claude-haiku-4-5"}}' | ph "$PH/session-start.sh" >/dev/null 2>&1; ph "$PH/session-start.sh" builder-1 < /dev/null >/dev/null 2>&1
ok "... the same model again, and a start by hand with the role, write no new record" '[ "$(git -C "$P.git" rev-list --count team-state)" = "$N0" ] && [ -z "$(git -C "$P/state" status --porcelain)" ]'
# The never list (setting never): for every role, read from the one table of settings; and the guard with settings it cannot read.
NV="$TMP/nv"; mkdir -p "$NV"; cp "$TOOL"/team*.py "$ROOMY" "$NV/"
nv() { TEAM_ROLE="$1" TEAM_STATE_DIR="$NV" gq "$TMP/code" "$2"; }
for R in coordinator product-manager builder-1 reviewer-1 merger release-docs qa infra; do
  ok "never list: $R may not start, stop or rent a server, or spend money" '! nv "$R" "aws ec2 run-instances --image-id i-1" && ! nv "$R" "cd /tmp && terraform apply -auto-approve" && ! nv "$R" "bash -c \"gcloud compute instances stop box\"" && ! nv "$R" "sudo systemctl stop web" && ! nv "$R" "stripe charges create --amount 5"'
done
ok "F5: never list: a rented graphics processor costs money like any server" '! nv builder-1 "runpodctl create pod --gpuType x" && ! nv builder-1 "vastai create instance 12 --image x" && ! nv qa "cd /tmp && sky launch -c big task.yaml" && ! nv infra "python3 -m modal deploy app.py" && ! nv infra "python3 -mmodal deploy app.py" && ! nv infra "sudo python3.11 -u -m awscli ec2 run-instances" && nv infra "python3 -m pytest -m modal tests/run.py" && ! nv builder-1 "bash -c \"brev start box\"" && ! nv builder-1 "curl -s -X POST https://rest.runpod.io/v1/pods -d x"'
ok "F5: ... and a word like it in another command, or a look at what is rented, passes" 'nv builder-1 "npx vitest modal run" && nv builder-1 "grep -rn sky start src" && nv builder-1 "vastai show instances" && nv builder-1 "curl -s https://rest.runpod.io/v1/pods" && nv builder-1 "python3 tests/modal.py run"'
ok "never list: the sentence says the command is on the never list and that the owner does it" 'python3 -c "import json,sys; print(json.dumps({\"cwd\": sys.argv[1], \"tool_input\": {\"command\": \"terraform destroy\"}}))" "$TMP/code" | TEAM_ROLE=builder-1 TEAM_STATE_DIR="$NV" "$H/guard.sh" 2>&1 | grep -q "Blocked: this command is on the never list of the team .*no role runs it"'
ok "never list: a plain command, and a word of the list inside another word, pass" 'nv builder-1 "ls -la" && nv builder-1 "grep -rn restart src" && nv builder-1 "python3 -m pytest tests/test_deploy.py"'
( cd "$NV" && python3 team.py setting coordinator --key never --value "[\"\\\\bmake\\\\s+release\\\\b\"]" --owner-said "yes, use this list" ) >/dev/null 2>&1
ok "never list: the team sets its own list (team.py setting --key never), and the guard reads that one" '! nv builder-1 "make release" && nv builder-1 "make test" && [ "$(cd "$NV" && python3 team.py setting --get never)" = "\\bmake\\s+release\\b" ]'
ok "never list: a value that is not a list of patterns is refused by the setting" '! ( cd "$NV" && python3 team.py setting coordinator --key never --value "[\"(\"]" ) && ! ( cd "$NV" && python3 team.py setting coordinator --key never --value yes )'
# D19: a heavy command runs in the queue of the computer, and no command names its own number of workers.
HV="$TMP/hv"; mkdir -p "$HV"; cp "$TOOL"/team*.py "$ROOMY" "$HV/"; hv() { TEAM_ROLE="$1" TEAM_STATE_DIR="$HV" gq "$TMP/code" "$2"; }
( cd "$HV" && python3 team.py setting coordinator --key heavy --value '["pytest -q tests/"]' && python3 team.py setting coordinator --key checks.serial_vars --value '["PYTEST_XDIST_WORKERS="]' && python3 team.py setting coordinator --key checks.full.all --value "make check" ) >/dev/null 2>&1
ok "D19: a heavy command of the project (setting heavy) typed bare is refused, for every role" '! hv builder-1 "pytest -q tests/" && ! hv reviewer-1 "cd src && pytest -q tests/ -x" && ! hv merger "bash -c \"pytest -q tests/\""'
ok "D19: ... the sentence names the way: checks.sh run -- <command>, so that it takes a place in the queue" 'python3 -c "import json,sys; print(json.dumps({\"cwd\": sys.argv[1], \"tool_input\": {\"command\": \"pytest -q tests/\"}}))" "$TMP/code" | TEAM_ROLE=builder-1 TEAM_STATE_DIR="$HV" "$H/guard.sh" 2>&1 | grep -q "run it as \`../state/checks.sh run -- pytest -q tests/\` so it takes a place in the queue"'
ok "D19: ... through checks.sh run -- it passes; so does another command, and one that only names it" 'hv builder-1 "../state/checks.sh run -- pytest -q tests/" && hv builder-1 "pytest tests/test_one.py::test_x -q" && hv builder-1 "grep -rn \"pytest -q tests/\" docs"'
ok "D19: the project's own full command is heavy without being listed: typed bare it is refused, through checks.sh full it runs" '! hv builder-1 "make check" && hv builder-1 "../state/checks.sh full" && hv builder-1 "make checkout-help"'
( cd "$HV" && python3 team.py setting coordinator --key checks.quick.unit --value "make quick" ) >/dev/null 2>&1
ok "M5: a quick check command of the project typed bare is refused, and the sentence names checks.sh run --light" '! hv builder-1 "make quick" && ! hv reviewer-1 "cd src && make  quick" && python3 -c "import json,sys; print(json.dumps({\"cwd\": sys.argv[1], \"tool_input\": {\"command\": \"make quick\"}}))" "$TMP/code" | TEAM_ROLE=builder-1 TEAM_STATE_DIR="$HV" "$H/guard.sh" 2>&1 | grep -q "checks.sh run --light -- make quick"'
ok "M5: ... through checks.sh it runs, and the selector of one test needs no place" 'hv builder-1 "../state/checks.sh run --light -- make quick" && hv builder-1 "../state/checks.sh quick" && hv builder-1 "make quick TEST=test_one" && nv builder-1 "make quick"'
ok "D19: a command that sets a variable of checks.serial_vars is refused, with the reason" '! hv builder-1 "PYTEST_XDIST_WORKERS=8 pytest tests/test_one.py" && ! hv builder-1 "export PYTEST_XDIST_WORKERS=8" && hv builder-1 "OTHER=8 ls" && python3 -c "import json,sys; print(json.dumps({\"cwd\": sys.argv[1], \"tool_input\": {\"command\": \"PYTEST_XDIST_WORKERS=8 pytest tests/test_one.py\"}}))" "$TMP/code" | TEAM_ROLE=builder-1 TEAM_STATE_DIR="$HV" "$H/guard.sh" 2>&1 | grep -q "sets PYTEST_XDIST_WORKERS, which the project lists in checks.serial_vars"'
ok "D19: a project that names nothing heavy is asked nothing: the same commands pass" 'nv builder-1 "pytest -q tests/" && nv builder-1 "PYTEST_XDIST_WORKERS=8 pytest tests/test_one.py" && nv builder-1 "make check"'
BR="$TMP/broken"; mkdir -p "$BR"; cp "$TOOL"/team*.py "$ROOMY" "$BR/"; echo '{"merge": {"dev": ' > "$BR/config.json"
br() { TEAM_ROLE="${2:-builder-1}" TEAM_STATE_DIR="$BR" gq "$TMP/code" "$1"; }
ok "guard: with a config.json it cannot read, it lets through no push, no server command and no other command" '! br "git push origin claude/open" && ! br "aws ec2 run-instances" && ! br "make test" && ! br "git push origin claude/open" coordinator'
ok "... the sentence says that the settings cannot be read and names the commands that repair them" 'python3 -c "import json,sys; print(json.dumps({\"cwd\": sys.argv[1], \"tool_input\": {\"command\": \"make test\"}}))" "$TMP/code" | TEAM_ROLE=builder-1 TEAM_STATE_DIR="$BR" "$H/guard.sh" 2>&1 | grep -q "Blocked: the guard cannot read the settings of the team .*team.py doctor"'
ok "... the commands that show or repair the state folder pass" 'br "git -C $BR status" && br "git -C $BR checkout -- config.json" && br "python3 $BR/team.py doctor builder-1" && br "ls"'
ok "... and a state folder without the tool is refused the same way" 'mkdir -p "$TMP/notool" && echo "{}" > "$TMP/notool/config.json" && ! TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/notool" gq "$TMP/code" "git push origin claude/open"'
# The kind of a role comes from the table of roles, never from the start of its name.
PK="$TMP/kind"; mkdir -p "$PK"; cp "$TOOL"/team*.py "$ROOMY" "$PK/"
kind() { ( cd "$PK" && python3 team.py role-kind --name "$1" ); }
ok "role kinds: the standard names have their kind, and a name that only starts like one has none" '[ "$(kind builder-2)" = builder ] && [ "$(kind reviewer-1)" = reviewer ] && [ "$(kind release-docs)" = documents ] && [ "$(kind builder-docs)" = other ] && [ "$(kind reviewer-notes)" = other ] && [ "$(kind reviewers)" = other ]'
ok "role kinds: a role named like a reviewer is not held to the reviewer's rule of documents only, and is not let past the rule of a passed branch" 'cp -R "$TMP/state-reviewer-2" "$TMP/state-rn" && echo reviewer-notes > "$TMP/state-rn/.role" && printf "%s" "{\"tool_input\":{\"command\":\"git push origin HEAD\"}}" | TEAM_STATE_DIR="$TMP/state-rn" CLAUDE_PROJECT_DIR="$TMP/on-code" "$H/guard.sh" 2>&1 | grep -vq "a reviewer pushes only documents"'
( cd "$PK" && python3 team.py role coordinator --name builder-docs --model sonnet --kind builder ) >/dev/null 2>&1
ok "role kinds: the coordinator stores a kind for a role (team.py role coordinator --kind), and every part reads that one" '[ "$(kind builder-docs)" = builder ] && ( cd "$PK" && python3 -c "import team_roles; assert team_roles.hook_facts(\"builder-docs\")[\"kind\"] == \"builder\"" )'
# The stop hook reads its limit from the table of settings.
( cd "$S" && python3 team.py setting coordinator --key hold_limit --value 1 ) >/dev/null 2>&1
ok "stop hook: the number of holds in a row is the setting hold_limit, not a number in the hook" 'echo "1 0" > "$S/.stop-count"; say "why?" | "$H/stop-check.sh" && [ ! -e "$S/.stop-count" ] && ! grep -q "ge 3" "$H/stop-check.sh"'
( cd "$S" && python3 team.py setting coordinator --key hold_limit --value 3 ) >/dev/null 2>&1
# check-sync.py: the documents and the tool say the same, both ways.
Y="$HOOKS/check-sync.py"; mkdir -p "$TMP/sy/tool"; cp "$TOOL"/team*.py "$ROOMY" "$TMP/sy/tool/"
python3 - "$TMP/sy/tool" "$TMP/sy/guide.md" <<'PY'
import os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1]); os.environ["TEAM_STATE_DIR"] = sys.argv[1]
import team, team_agent, team_core, team_settings
subs = next(a for a in team.parser()._actions if isinstance(getattr(a, "choices", None), dict)).choices
lines = ["# A guide that names everything the tool has", ""] + [f"- `team.py {c}`" for c in subs] + [f"- setting `{k}`" for k in team_settings.SETTINGS]
lines += [f"- {x}" for x in list(team_core.STEPS) + sorted(team_core.STATUSES) + sorted(team_core.PROTOCOL) + list(team_agent.STATES)]
open(sys.argv[2], "w").write("\n".join(lines) + "\n")
PY
sy() { python3 "$Y" "$TMP/sy/tool" --guide "$TMP/sy/guide.md" "$@" 2>&1; }
doc() { printf '%s\n' "$1" > "$TMP/sy/doc.md"; sy "$TMP/sy/doc.md"; }
ok "check-sync: a guide that names every command, setting, step, status, type of message and state of an agent has no difference" 'sy | grep -q "^0 differences in 1 files, both ways"'
ok "check-sync: without a folder that holds the tool it prints one usage line and exits 2" 'OUT="$(python3 "$Y" "$TMP" 2>&1)"; [ $? -eq 2 ] && [ "$(printf "%s\n" "$OUT" | wc -l)" -eq 1 ]'
ok "check-sync: a document that names a command the tool does not have is a difference, with file and line" 'doc "Run \`team.py nosuch coordinator\` first." | grep -q "doc.md:1: team.py nosuch: the tool has no such command" && ! doc "Run \`team.py nosuch coordinator\`." >/dev/null'
ok "check-sync: ... and an option the command does not have" 'doc "Then \`team.py verify reviewer-1 --task 03 --nosuch-option x\`." | grep -q "team.py verify: the tool has no option --nosuch-option"'
ok "check-sync: ... a command after a shell separator is judged by its own options" 'doc "\`team.py brief builder-1 && team.py cycle --all-roles\`" | grep -q "^0 differences\|team.py cycle: the tool has no option --all-roles" && ! doc "\`team.py brief builder-1 && git log --oneline\`" | grep -q "no option --oneline"'
ok "check-sync: ... a setting the table does not have" 'doc "Set it: \`team.py setting coordinator --key nosuch_setting --value 1\`." | grep -q "the setting nosuch_setting: the tool has no such setting"'
ok "check-sync: ... a step under a wrong name, a step that does not exist, and a status that does not exist" 'doc "At 3 Settle the builder waits." | grep -q "step 3 of the tool is .3 Report." && doc "\`team.py card coordinator 01 --step \"9 Archive\"\`" | grep -q "the tool has no such step" && doc "\`team.py card coordinator 01 --status Finished\`" | grep -q "the tool has no such status"'
kd() { printf '%s\n' "$1" > "$TMP/sy/doc.md"; python3 "$Y" "$TMP/sy/tool" --guide "$TMP/sy/doc.md" 2>&1; }   # as a document of the kit
ok "check-sync: another count of steps than the one of the tool is a difference" 'kd "A task goes through nine steps." | grep -q "doc.md:1: .nine steps.: a task has 8 steps" && ! kd "A task goes through eight steps." | grep -q "doc.md:1:"'
ok "check-sync: a row of the table of steps that is not the row of the tool is a difference, and the right row is printed" 'doc "| 6 | Close | The merger | Merged, and the documents are recorded |" | grep -q "doc.md:1: the row of step 6 is not the one of the tool, which says: | 6 | Close |"'
ok "check-sync: ... and the tool prints rows it accepts" '(cd "$TMP/sy/tool" && python3 -B -c "import team_chart; print(chr(10).join(team_chart.steps_table()))") > "$TMP/sy/doc.md"; python3 "$Y" "$TMP/sy/tool" "$TMP/sy/doc.md" | grep -q "^0 differences"'
ok "check-sync: a word the kit retired is a difference in a document of the kit, and free in one of a project" 'kd "The card moves one stage at a time." | grep -q "doc.md:1: .stage." && kd "| Board, BOARD.md and board.json | Nobody; built on every save |" | grep -q "doc.md:1: .*is not saved" && kd "Confirm it (--verified yes)." | grep -q "doc.md:1: .--verified" && printf "The build has one stage.\n" > "$TMP/sy/doc.md" && python3 "$Y" "$TMP/sy/tool" "$TMP/sy/doc.md" | grep -q "^0 differences"'
ok "check-sync: ... and a type of message the protocol does not have" 'doc "\`team.py send builder-1 --to coordinator --type shout --subject x\`" | grep -q -- "--type shout: the tool has no such type of message"'
ok "check-sync: the real names pass: a step, a status, a type, a setting" 'doc "At 3 Report: \`team.py send builder-1 --to coordinator --type question --task 01 --subject x\`, then \`team.py setting --get hold_limit\` and \`team.py card coordinator 01 --status Closed\`." | grep -q "^0 differences"'
ok "check-sync: a file of the kit that the guide carries whole is not read as a sentence about the tool" '{ printf "# g\n\n\`\`\`\n"; for i in $(seq 40); do echo "team.py nosuch $i"; done; printf "\`\`\`\n"; cat "$TMP/sy/guide.md"; } > "$TMP/sy/g2.md" && python3 "$Y" "$TMP/sy/tool" --guide "$TMP/sy/g2.md" | grep -q "^0 differences"'
for WORD in 'team.py agent-state' 'hold_limit' '5 Independently verify' 'In review' 'not started' 'handover'; do
  grep -v -- "$WORD" "$TMP/sy/guide.md" > "$TMP/sy/less.md"
  ok "check-sync: the other way: a guide that does not name '$WORD' of the tool is a difference" '! python3 "$Y" "$TMP/sy/tool" --guide "$TMP/sy/less.md" > "$TMP/sy/less.out" 2>&1 && grep -q "of the tool is not named in the guide" "$TMP/sy/less.out"'
done
ok "check-sync: without a guide the last line says that only one direction was checked" 'printf "ok\n" > "$TMP/sy/doc.md"; python3 "$Y" "$TMP/sy/tool" "$TMP/sy/doc.md" | grep -q "one way: every document against the tool (no guide was given"'
# Row 93, no hand-over by chat text: a role that holds a task at its own step ends its turn with a record, not with a reply.
git init -q --bare "$TMP/h93.git"; git init -q -b team-state "$TMP/h93"; cp "$TOOL"/team*.py "$TOOL"/sync.sh "$TOOL"/gate.sh "$ROOMY" "$TOOL"/.gitattributes "$TOOL"/.gitignore "$TMP/h93/"
( cd "$TMP/h93" && git config user.email t@t && git config user.name t && git remote add origin "$TMP/h93.git" && T="python3 team.py"
  $T card coordinator 05 --title "A small change" && $T card coordinator 06 --title "Another change" && $T status builder-1 --doing x --next y && $T status builder-2 --doing x --next y
  python3 -c "
import json
for n, who in (('05', 'builder-1'), ('06', 'builder-2')):
    c = json.load(open('tasks/%s.json' % n)); c.update(status='In progress', step='3 Report', held_by=who, next='build it'); json.dump(c, open('tasks/%s.json' % n, 'w'), indent=2)"
  echo builder-1 > .role; git add -A && git commit -qm s && git push -q origin team-state ) >/dev/null 2>&1
h93() { say "$1" | TEAM_STATE_DIR="$TMP/h93" "$H/stop-check.sh"; }
h93move() { ( cd "$TMP/h93" && python3 -c "
import json, sys
c = json.load(open('tasks/%s.json' % sys.argv[1])); c.update(status=sys.argv[2], step=sys.argv[3], held_by=sys.argv[4]); json.dump(c, open('tasks/%s.json' % sys.argv[1], 'w'), indent=2)" "$@" && git add -A && git commit -qm moved && git push -q origin team-state ) >/dev/null 2>&1; rm -f "$TMP/h93/.stop-count"; }
ok "93: a builder that holds a task at its step and ends the turn with a reply only is held, and the hold names the task and the command" '! h93 "The work is done, see above." 2> "$TMP/h93.err" && grep -q "wrote no hand-over" "$TMP/h93.err" && grep -q "DUE task 05 at step 3 Report" "$TMP/h93.err" && grep -q "team.py finish builder-1" "$TMP/h93.err" && ! grep -q "task 06" "$TMP/h93.err"'
ok "93: ... after the hand-over (the card is at the step of the next role) the turn ends, though another role still holds a task" 'h93move 05 "In review" "5 Independently verify" reviewer-1; h93 "Handed over."'
ok "93: ... a second task that comes to the builder holds its next turn" 'h93move 06 "In progress" "3 Report" builder-1; ! h93 "Fine." 2> "$TMP/h93b.err" && grep -q "DUE task 06 at step 3 Report" "$TMP/h93b.err"'
ok "93: ... after a blocker for the task is sent and saved the turn ends: the role waits, by a record" '( cd "$TMP/h93" && python3 team.py send builder-1 --to coordinator --type blocker --task 06 --subject "the input file is missing" --need "the file" && ./sync.sh builder-1 t ) >/dev/null 2>&1; rm -f "$TMP/h93/.stop-count"; h93 "A blocker is sent."'
# C15b, C15c: a role whose folder exists and whose chat never started owes nothing; a role the owner is asked about is quiet.
mkdir -p "$TMP/c15" && cp "$TOOL"/team*.py "$ROOMY" "$TMP/c15/" && ( cd "$TMP/c15" && git init -q -b team-state . && T="python3 team.py"
  $T status coordinator --doing x --next y && $T role coordinator --name builder-2 --model opus --lane 1 && $T model builder-2 --seen haiku ) >/dev/null 2>&1
c15() { ( cd "$TMP/c15" && python3 team.py "$@" 2>&1 ); }
ok "C15b: a role with a model record and no status (its folder was made, no chat started) is not started" 'c15 agent-state --name builder-2 | grep -q "^not started: no chat of this role has recorded anything"'
ok "C15b: ... no model is due or owed for it, and it is no free builder" '! c15 due coordinator | grep -q "switch the chat of builder-2" && ! c15 cycle | grep -q "switch the chat of" && ! c15 next | grep -q "Free builders:.*builder-2"'
ok "C15b: ... once its chat has recorded a status the model line is there (so the case above can fail)" 'c15 status builder-2 --doing x --next y >/dev/null; c15 due coordinator | grep -q "switch the chat of builder-2 to opus: it runs on haiku"'
ok "C15c: an open question to the owner that names the role quiets the lines for it, and one line says that it waits for the owner" 'c15 owner coordinator --ask "May builder-2 run on the smaller model for this week" --recommend "yes" --default "work waits" --waiting builder-2 >/dev/null; c15 cycle > "$TMP/c15.cycle"; c15 due coordinator > "$TMP/c15.due"; ! grep -q "OWED.*builder-2\|^DUE.*builder-2\|switch the chat of builder-2" "$TMP/c15.cycle" "$TMP/c15.due" && [ "$(grep -c "^  answer Q.*May builder-2 run.*builder-2 waits for it" "$TMP/c15.cycle")" = 1 ] && grep -q "^  answer Q.*May builder-2 run" "$TMP/c15.due"'
ok "C15c: ... after the answer the line is owed again" 'Q="$(ls "$TMP/c15/owner" | head -1)"; c15 owner coordinator --answer "${Q%.json}" --text "no, keep the configured model" >/dev/null; c15 due coordinator | grep -q "switch the chat of builder-2 to opus: it runs on haiku" && ! c15 cycle | grep -q "builder-2 waits for it"'
# C18, D20: the end of a turn wakes the coordinator only when the save says so.
ok "C18: the task loop sends the wake line only to a role that the save named, and the kit's rules file says the same" 'grep -q "Wake each role that the save names.*a save that prints \`WAKE none\` ends the turn in silence" "$HOOKS/../skills/task-loop/SKILL.md" && { F="$HOOKS/../../CLAUDE.md"; ! grep -q "Then you woke whom the save names" "$F" 2>/dev/null || grep -q "a save that prints \`WAKE none\` ends the turn in silence" "$F"; }'
# Safety: a hook or a script of this folder removes only a temporary folder that the run made (the state tool's check_safe.py holds the rules).
ok "safety: every script of the hooks folder stops at an unset variable and removes no folder named by a variable outside the cleanup function" 'python3 "$TOOL/check_safe.py" "$H" | grep -q "^[0-9]* scripts, 0 faults\.$"'
ok "safety: the cleanup of this suite refuses /tmp, /, an empty name, the home folder and a plain folder, and removes a folder that mktemp made" 'OUT="$(env -u TMPDIR python3 "$TOOL/check_safe.py" --try "$H/test-hooks.sh" /tmp / "" "$HOME" /home/user/work /tmp/tmp.Ab12Cd)"; [ "$(echo "$OUT" | grep -c "^refusing to remove")" = 5 ] && [ "$(echo "$OUT" | grep -c "^REMOVED")" = 1 ] && echo "$OUT" | grep -q "^REMOVED -rf /tmp/tmp.Ab12Cd$"'
# M7: a copy with records that are not saved still gets what the others share, and nothing sends a role to a reset of its state folder.
git init -q --bare "$TMP/m7.git"; git init -q -b team-state "$TMP/m7a"; cp "$TOOL"/team*.py "$TOOL"/sync.sh "$TOOL"/gate.sh "$ROOMY" "$TOOL"/.gitattributes "$TOOL"/.gitignore "$TMP/m7a/" 2>/dev/null
( cd "$TMP/m7a" && git config user.email t@t && git config user.name t && git remote add origin "$TMP/m7.git" && git add -A && git commit -qm s && git push -q origin team-state; echo coordinator > .role
  cd "$TMP" && git clone -q -b team-state m7.git m7b && cd m7b && git config user.email t@t && git config user.name t && echo builder-1 > .role
  python3 team.py status builder-1 --doing x --next y && ./sync.sh builder-1 t && python3 team.py send builder-1 --to coordinator --type info --subject "words that are not saved"
  cd "$TMP/m7a" && git pull -q --rebase origin team-state; python3 team.py status coordinator --doing x --next y; python3 team.py send coordinator --to builder-1 --type info --subject "news that came in later"; ./sync.sh coordinator t ) >/dev/null 2>&1
m7() { rm -f "$TMP/m7b/.brief-mark"; TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/m7b" "$H/$1.sh"; }
ok "M7: a brief with unsaved records shows a message that came in later" 'm7 turn-start | grep -q "news that came in later"'
ok "M7: ... and the unsaved record is still there" '[ -n "$(git -C "$TMP/m7b" status --porcelain -uall messages)" ]'
( cd "$TMP/m7b" && git add -A && git commit -qm "saved, not shared"; cd "$TMP/m7a" && python3 team.py send coordinator --to builder-1 --type info --subject "one more word"; ./sync.sh coordinator t ) >/dev/null 2>&1
ok "M7: with a commit that is not shared the brief says in one line that it is stale and what to do" '[ "$(m7 turn-start | grep -c "^Team state: STALE.*sync.sh builder-1")" = 1 ]'
( cd "$TMP/m7b" && ./sync.sh builder-1 t ) >/dev/null 2>&1; ok "M7: ... after the save the brief is complete and says nothing" 'm7 turn-start > "$TMP/m7.txt"; ! grep -q STALE "$TMP/m7.txt" && grep -q "one more word" "$TMP/m7.txt"'
printf '%s\n' '{"program": "team.py", "words": ["note", "builder-1"], "files": {}, "cwd": "", "about": ["note", "builder-1"], "made": [], "wrote": [], "state": "refused", "why": "the task is held by another role"}' > "$TMP/m7b/.unsaved"
ok "M7: a refused command stands first in the brief" 'm7 turn-start | head -1 | grep -q "^NOT SAVED 1: team.py note builder-1: the task is held by another role"'
ok "M7: ... and holds the end of the turn" '! say "Saved. Handed over." | m7 stop-check 2>"$TMP/m7.err" && grep -q "^NOT SAVED 1" "$TMP/m7.err"'
( cd "$TMP/m7b" && python3 team.py unsaved builder-1 --drop 1 --reason "the other role does it" && ./sync.sh builder-1 t; rm -f ./.stop-count ) >/dev/null 2>&1
ok "M7: ... until it is dropped: then only what it has not read holds it" '! say "Saved. Handed over." | m7 stop-check 2>"$TMP/m7.err" && ! grep -q "NOT SAVED" "$TMP/m7.err" && grep -q "^DUE message .* one more word" "$TMP/m7.err"'
ok "M7: the guard refuses a hard reset of the state folder in every way it is written, and names the save" '! g "git -C $S reset -q --hard origin/team-state" && ! g "cd $S && git reset --hard" && printf "%s" "{\"tool_input\":{\"command\":\"git -C $S reset --hard\"}}" | "$H/guard.sh" 2>&1 | grep -q "sync.sh"'
ok "M7: ... and leaves a reset of the code folder alone" 'g "git -C $TMP/code reset --hard HEAD"'
ok "M7: no script, skill, rule or setting of the kit holds such a reset (the tests of the kit are no such file)" '[ -d "$HOOKS/../skills" ] && ! grep -rlE "reset (-q )?--hard" "$HOOKS"/.. "$HOOKS/../../CLAUDE.md" "$TOOL"/*.sh "$TOOL"/*.py 2>/dev/null | grep -vE "/(test-hooks|guard|attack|selftest).sh$|/worktrees/" | grep -q .'
# M9, R9: a chat reads its whole brief once. A turn in which nothing changed of what the brief shows gets one line.
co resume coordinator --owner-said "go on"; ( cd "$TMP/limb" && git pull -q --rebase origin team-state; rm -f .brief-mark .brief-shown .stop-count ) >/dev/null 2>&1
turn() { as_b "$H/turn-start.sh" > "$TMP/turn9.txt" 2>&1; }; whole() { grep -q "^Team state for builder-1" "$TMP/turn9.txt" && ! grep -q "^BRIEF as before" "$TMP/turn9.txt"; }; one9() { [ "$(wc -l < "$TMP/turn9.txt")" -eq 1 ] && grep -q "$1" "$TMP/turn9.txt"; }
over9() { say "Saved." | as_b "$H/stop-check.sh" >/dev/null 2>&1; rm -f "$TMP/limb/.stop-count"; ( cd "$TMP/limb" && git checkout -q -- . && git clean -fdq && git reset -q --hard origin/team-state ) >/dev/null 2>&1; }   # the turn comes to its end; what the hook wrote of it is no matter here
ok "M9: the first prompt of a chat gets the whole brief" 'turn && whole'
over9; co send coordinator --to builder-1 --type info --subject "first of three"; co send coordinator --to builder-1 --type info --subject "second of three"; co send coordinator --to builder-1 --type decision --subject "third of three"
part9() { grep -q "^BRIEF: what is new or changed since your last turn; " "$TMP/turn9.txt" && ! grep -q "^Team state for" "$TMP/turn9.txt" && [ "$(wc -c < "$TMP/turn9.txt")" -lt "$W9" ]; }
W9="$(wc -c < "$TMP/turn9.txt")"
ok "S18: the next turn, with something new, gets what is new and not the whole brief again" 'turn && part9 && grep -q "third of three" "$TMP/turn9.txt" && grep -q "^Open messages: " "$TMP/turn9.txt"'
over9
ok "M9: a turn with nothing new gets one line" 'turn && one9 "^BRIEF as before; 0 new records since (team.py inbox builder-1)$"'
g9() { ( cd "$TMP/h93" && python3 -c "
import json, sys
c = json.load(open('tasks/06.json')); c['goal'] = sys.argv[1]; json.dump(c, open('tasks/06.json', 'w'), indent=2)" "$1" && git add -A && git commit -qm goal && git push -q origin HEAD:team-state ) >/dev/null 2>&1; }
t9() { TEAM_ROLE=builder-1 TEAM_STATE_DIR="$TMP/h93" "$H/turn-start.sh" > "$TMP/turn9.txt" 2>&1; }
g9 "it answers within 5 minutes"; t9; ( cd "$TMP/h93" && python3 team.py turn-text builder-1 --ended ); g9 "it answers within 2 minutes"
ok "R9: a number of minutes in a goal is content: when it changes the line comes again" 't9 && part9 && grep -q "within 2 minutes" "$TMP/turn9.txt"'
( cd "$TMP/h93" && python3 team.py turn-text builder-1 --ended ); ok "R9: ... and when it does not, one line" 't9 && one9 "^BRIEF as before"'
turn; ok "R9: after a turn that was broken off (no end of a turn) the whole brief comes again" 'turn && whole'
over9; ok "R9: ages, the time and the free space do not count, and the marks they carry are never printed" '( cd "$TMP/limb"; T9() { KIT_TURN_TEXT=1 python3 -c "import team_core as t; print(\"Team state,\", t.aged(\"$1\"), \"goal: 2 minutes\")"; }; rm -f .brief-mark .brief-shown; T9 "3 minutes" | python3 team.py turn-text builder-1 > "$TMP/t9a"; python3 team.py turn-text builder-1 --ended; T9 "90 minutes" | python3 team.py turn-text builder-1 > "$TMP/t9b" ); grep -qx "Team state, 3 minutes goal: 2 minutes" "$TMP/t9a" && grep -q "^BRIEF as before" "$TMP/t9b" && turn && ! grep -q "$(printf "[\\016\\017]")" "$TMP/turn9.txt"'
ok "M9: after a compaction the whole brief comes again" 'turn && whole'
as_b "$H/session-start.sh" >/dev/null 2>&1
ok "M9: ... and after the start of a session" 'turn && whole'
ok "M9: typed by hand, the brief is always whole" '( cd "$TMP/limb" && python3 team.py brief builder-1 > "$TMP/turn9.txt" ) && whole'
ok "M9: the mark is never saved" 'turn && over9 && turn && [ -f "$TMP/limb/.brief-mark" ] && [ -f "$TMP/limb/.brief-shown" ] && ! git -C "$TMP/limb" status --porcelain -uall | grep -q brief-'
co status coordinator --doing x --next y; rm -f "$TMP/lim/.brief-mark"
ok "M9: the coordinator's text holds what its loop owes, and the same rule" 'as_c "$H/turn-start.sh" > "$TMP/c9a"; grep -q "^GOAL" "$TMP/c9a"; X=$?; ( cd "$TMP/lim" && python3 team.py turn-text coordinator --ended ); as_c "$H/turn-start.sh" > "$TMP/c9b"; [ $X = 0 ] && [ "$(wc -l < "$TMP/c9b")" -eq 1 ]'
# M11: a private folder is not read, and no search starts above the role's own folder: with the product's tools and with the usual commands.
V="$TMP/v"; mkdir -p "$V/team/builder-1/code/src/deep" "$V/team/builder-1/code/.claude/hooks" "$V/team/reviewer-1/code" "$V/private" "$V/other"; cp "$HOOKS"/*.sh "$V/team/builder-1/code/.claude/hooks/"
cp -R "$TMP/b" "$V/team/builder-1/state"; echo builder-1 > "$V/team/builder-1/state/.role"; V="$(cd "$V" && pwd -P)"; O="$V/team/builder-1"; ( cd "$O/code" && git init -q . ) >/dev/null 2>&1; echo secret > "$V/private/notes.txt"; echo x > "$V/other/x"; echo y > "$O/code/src/deep/y"; ln -s "$V/private" "$O/code/src/link"
( cd "$O/state" && python3 - "$V/private" <<'PY'
import json, sys
c = json.load(open("config.json")) if __import__("os").path.exists("config.json") else {}
c["private"] = [sys.argv[1]]
json.dump(c, open("config.json", "w"))
PY
)
rd() { python3 -c 'import json,sys; print(json.dumps({"cwd": sys.argv[1], "tool_name": sys.argv[2], "tool_input": dict(p.split("=", 1) for p in sys.argv[3:])}))' "${IN:-$O/code}" "$@" | CLAUDE_PROJECT_DIR="$O/code" TEAM_STATE_DIR="$O/state" "$O/code/.claude/hooks/guard.sh" 2>"$TMP/rd.err"; }
no() { ! rd "$@" && grep -q "$SAYS" "$TMP/rd.err"; }
SAYS="private folder"
ok "M11: a read of a private file is refused, and the refusal names the setting" 'no Read "file_path=$V/private/notes.txt" && grep -q "setting private" "$TMP/rd.err"'
ok "M11: ... also through a link that leads there, and by a path with dots" 'no Read "file_path=$O/code/src/link/notes.txt" && no Read "file_path=../../../private/notes.txt"'
ok "M11: ... and with the usual commands of the shell" 'no Bash "command=cat $V/private/notes.txt" && no Bash "command=cd $V && head -3 private/notes.txt" && no Bash "command=ls && grep secret $V/private/notes.txt" && no Bash "command=bash -c \"tail $V/private/notes.txt\""'
ok "M11: ... and a search inside it" 'no Grep "pattern=x" "path=$V/private" && no Glob "pattern=$V/private/*.txt"'
SAYS="above your own folder"
ok "M11: a search from the folder of the team, or from above it, is refused" 'no Grep "pattern=x" "path=$V/team" && no Glob "pattern=**/*.py" "path=/" && no Glob "pattern=../../**/*.py" && IN="$V/team" no Grep "pattern=x"'
ok "M11: ... so are grep -r, rg, find and a deep list from there" 'no Bash "command=grep -rn x $V/team" && no Bash "command=cd ../.. && grep -r x ." && no Bash "command=rg x ../.." && no Bash "command=find / -name y" && no Bash "command=find ../../ -name y" && no Bash "command=ls -R $V/team" && IN="$V/team" no Bash "command=rg x"'
ok "M11: the same in the role's own folder passes: reads, searches, lists, and its state" 'rd Read "file_path=$O/code/src/deep/y" && rd Read "file_path=../state/config.json" && rd Grep "pattern=x" "path=$O" && rd Grep "pattern=x" && rd Glob "pattern=src/**/*" && rd Bash "command=grep -rn / src/deep" && rd Bash "command=find . -name y -newer /" && rd Bash "command=cd src && ls .. && rg x deep" && rd Bash "command=ls ../.."'
ok "M11: a folder that is neither private nor above is not the matter of this rule" 'rd Read "file_path=$V/other/x" && rd Grep "pattern=x" "path=$V/other"'
# F14: the command is read as the shell reads it: patterns, variables, cd and < are followed; a quoted text and a here-document are data.
SAYS="private folder"; b() { no Bash "command=$1"; }; p() { rd Bash "command=$1"; }; Q="'"; NL='
'
mkdir -p "$V/private/sub"
ok "F14: a pattern that leads into a private folder is followed" 'b "cat $V/private/*" && b "cat $V/private/*.txt" && b "grep x $V/private/*" && b "grep -r x $V/priv*" && b "cat $V/pri{vate,x}/notes.txt" && b "ls $V/priv*/sub"'
ok "F14: ... so are cd, a variable and a loop in the same command" 'b "cd $V/private && cat *" && b "(cd $V/private; cat notes.txt)" && b "D=$V/private; cat \$D/notes.txt" && b "for F in $V/private/*; do wc -l \$F; done"'
ok "F14: ... a file sent in with <, and a command after a word of the shell or one that only starts it" 'b "cat < $V/private/notes.txt" && b "python3 x.py < $V/private/notes.txt" && b "if true; then cat $V/private/notes.txt; fi" && b "timeout 5 cat $V/private/notes.txt" && b "../state/checks.sh run -- cat $V/private/notes.txt" && b "grep -f $V/private/notes.txt x"'
ok "F14: ... and a command inside \$( ), also in quotes" 'b "echo \"\$(cat $V/private/notes.txt)\"" && b "X=\`cat $V/private/notes.txt\`" && b "cat <<E${NL}\$(cat $V/private/notes.txt)${NL}E" && b "bash <<E${NL}cat $V/private/notes.txt${NL}E"'
SAYS="above your own folder"
ok "F14: a pattern above the role's own folder is a search from there" 'b "grep -r x ../../*" && b "find ../../* -name y" && b "rg x $V/team/*" && p "grep -rn x ../code/*" && p "grep -r x src/deep/*" && p "grep -r x ../../*.md"'
ok "F14: a text of several lines runs nothing: a message, a commit text, the body of a here-document" 'p "python3 ../state/team.py send builder-1 --to coordinator --type question --subject x --need y --body \"I ran:${NL}find / -name x${NL}and it was refused\"" && p "git commit -m \"How to search${NL}${NL}grep -r foo ../.. is not allowed\"" && p "cat > notes.md <<\"E\"${NL}find / -name x${NL}cat $V/private/notes.txt${NL}E"'
ok "F14: ... also inside \$( ) with an apostrophe in the text, and what comes after it is still read" 'p "git commit -m \"\$(cat <<\"E\"${NL}It isn${Q}t find / -name x${NL}E${NL})\"" && b "cat > n.md <<\"E\"${NL}It isn${Q}t${NL}E${NL}find / -name x" && b "ls # don${Q}t${NL}find / -name x"'
ok "F14: ... and a message that names a command of the never list is no such command" 'p "git commit -m \"Docs: terraform apply is the owner${Q}s\"" && p "python3 ../state/team.py send builder-1 --to coordinator --type info --subject \"who runs terraform destroy\"" && ! p "echo \"\$(terraform destroy)\"" && ! p "cd x && terraform destroy"'
SAYS="private folder"
ok "F14: a link made to a private folder names it, and so does a name in it that braces make" 'b "ln -s $V/private x && cat x/a" && b "D=$V/private; cat \$D/a" && b "cat $V/private/{a,b}.txt" && b "cp $V/private/notes.txt x"'
SAYS="above your own folder"
ok "F14: rg --files and a copy of whole folders are searches of where they start" 'b "rg --files ../.." && b "cp -r ../.. $TMP/x" && b "cp -a ../.. $TMP/x" && b "rsync -a ../.. $TMP/x" && p "rg --files src" && p "cp -r src ../copies" && p "cp x ../.."'
git init -q -b claude/x "$O/x"; SAYS="a push to main"; git -C "$O/code" symbolic-ref HEAD refs/heads/main
ok "F14: the folder of git -C belongs to that one command: the push after it is judged where it runs" 'b "git -C ../x status; git push" && git -C "$O/code" symbolic-ref HEAD refs/heads/claude/y && git -C "$O/x" symbolic-ref HEAD refs/heads/main && b "git -C ../x push" && ! b "git -C ../x status; git push"'
SAYS="above your own folder"
ok "F14: a word in the text of an argument runs nothing: echo, printf, a search for it, a message, a title" 'p "echo \"terraform apply\"" && p "echo git push --force origin x" && p "printf \"%s\" \"gh repo delete\"" && p "grep -rn \"terraform apply\" src" && p "rg \"git push --force\" src" && p "git log --grep=\"terraform apply\"" && p "git commit -am \"terraform apply; git push --force\"" && p "gh pr create --title \"no terraform apply\" --body \"git push --force origin main\"" && p "python3 ../state/team.py status builder-1 --doing \"git push --force is refused\" --next y"'
ok "F14: ... nor does the text that a here-document writes, and << in a sum begins none" 'p "cat > n.md <<E${NL}terraform apply${NL}git push --force origin main${NL}E" && p "tee n.md <<\"E\"${NL}terraform destroy${NL}E" && p "echo \$((1 << 2))${NL}echo done" && p "X=\$((1<<2)); echo \$X" && ! p "echo \$((1 << 2))${NL}terraform apply"'
ok "F14: ... and the program itself is still judged, however it is started" '! p "sudo terraform apply" && ! p "bash -c \"terraform apply\"" && ! p "ssh host \"terraform apply\"" && ! p "find . -name x -exec terraform apply {} ;" && ! p "echo x | xargs terraform apply" && ! p "echo ok; git push --force origin claude/x" && ! p "timeout 5 git push -f origin claude/x"'
ok "F14: the value of an option is no place, and a cd in ( ) ends with it" 'p "rg -t py / src" && p "grep -r -m 1 / src" && p "grep -rm1 / src" && p "head -n 3 x" && p "(cd ../.. && ls); grep -r x ." && p "find src -name x -path /" && b "rg -t py x /" && b "grep -r -m 1 x /"'
ok "M11: with settings that cannot be read, nothing outside the role's own folder is read" 'cp "$O/state/config.json" "$TMP/cfg.keep"; echo "{" > "$O/state/config.json"; rd Read "file_path=$O/state/config.json" && ! rd Read "file_path=$V/other/x"; RC=$?; cp "$TMP/cfg.keep" "$O/state/config.json"; [ $RC = 0 ]'
cost() { python3 - "$O" <<'PY'
import json, os, resource, subprocess, sys   # the time of the processor, of the guard and what it starts: other programs of this computer do not count
spent = lambda: sum(resource.getrusage(resource.RUSAGE_CHILDREN)[:2])
own, best = sys.argv[1], 9.0
for _ in range(15):
    t = spent()
    subprocess.run([own + "/code/.claude/hooks/guard.sh"], input=json.dumps({"cwd": own + "/code", "tool_name": "Read", "tool_input": {"file_path": own + "/code/src/deep/y"}}).encode(),
                   env=dict(os.environ, CLAUDE_PROJECT_DIR=own + "/code", TEAM_STATE_DIR=own + "/state"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    best = min(best, spent() - t)
print(int(best * 1000))
PY
}
COST="$(cost)"
ok "M11: the guard costs a read less than 100 ms of the processor (the best of 15 here: $COST ms)" '[ "$COST" -lt 100 ]'
ok "M11: the kit registers the guard for the shell and for the product's tools that read, search and change files" 'F="$HOOKS/../settings.json"; [ ! -f "$F" ] || python3 -c "import json,sys; m=[e[\"matcher\"] for e in json.load(open(sys.argv[1]))[\"hooks\"][\"PreToolUse\"] if \"guard.sh\" in str(e)]; assert m == [\"Bash|Read|Grep|Glob|Edit|Write|MultiEdit|NotebookEdit\"], m" "$F"'
# R8: a role does not fall asleep beside a record it has not read, and no wake line is lost.
git init -q --bare "$TMP/r8.git"; git init -q -b team-state "$TMP/r8coordinator"; cp "$TOOL"/team*.py "$TOOL"/sync.sh "$TOOL"/gate.sh "$ROOMY" "$TOOL"/.gitattributes "$TOOL"/.gitignore "$TMP/r8coordinator/"
( cd "$TMP/r8coordinator" && git config user.email t@t && git config user.name t && git remote add origin "$TMP/r8.git" && echo coordinator > .role && T="python3 team.py"
  $T status coordinator --doing x --next y; for R in builder-1 reviewer-1; do $T role coordinator --name $R --model sonnet; done; git add -A && git commit -qm s && git push -q origin team-state
  for R in builder-1 reviewer-1; do git clone -q -b team-state "$TMP/r8.git" "$TMP/r8$R" && cd "$TMP/r8$R" && git config user.email t@t && git config user.name t && echo $R > .role && $T status $R --doing x --next y && $T read $R; ./sync.sh $R t; done ) >/dev/null 2>&1
r8()   { local R="$1"; shift; ( cd "$TMP/r8$R" && python3 team.py "$@" 2>&1 ); }
save8() { ( cd "$TMP/r8$1" && ./sync.sh "$1" t 2>&1 ); }
stop8() { say "${2:-Saved.}" | TEAM_ROLE="$1" TEAM_STATE_DIR="$TMP/r8$1" "$H/stop-check.sh" 2>"$TMP/r8.err"; }
begin8() { echo '{}' | TEAM_ROLE="$1" TEAM_STATE_DIR="$TMP/r8$1" "$H/turn-start.sh" >/dev/null 2>&1; }   # a turn of this chat begins, as the product says it
ack8()  { local I; for I in $(cd "$TMP/r8$1" && python3 -c "import sys, team_core; print(*[m['id'] for m in team_core.open_messages(sys.argv[1])])" "$1"); do r8 "$1" ack "$1" "$I"; done >/dev/null; save8 "$1"; }
r8 coordinator decide coordinator --asked-by builder-1 --question port --decision "port 80" --reason free >/dev/null; r8 coordinator send coordinator --to builder-1 --type info --subject "the first of two" >/dev/null
ok "R8: the first record wakes its receiver" 'save8 coordinator | grep -q "^WAKE builder-1$"'
( cd "$TMP/r8builder-1" && git pull -q --rebase origin team-state ) >/dev/null 2>&1; I8="$(r8 builder-1 due builder-1 | sed -n 's/^DUE message \([^ ]*\) .*/\1/p')"
r8 coordinator send coordinator --to builder-1 --type info --subject "the second of two" >/dev/null; ok "R8: ... the second, while the first is unread, does not" 'save8 coordinator | grep -q "^WAKE none$"'
for I in $I8; do r8 builder-1 ack builder-1 "$I" >/dev/null; done; r8 builder-1 status builder-1 --doing "the first is done" --next wait >/dev/null
( cd "$TMP/r8builder-1" && git add -A && git commit -qm t && git pull -q --rebase origin team-state && git push -q origin HEAD:team-state ) >/dev/null 2>&1
begin8 builder-1; ok "R8: a turn does not end beside a record that came in during it: it is held and the record is named" '! stop8 builder-1 && grep -q "^DUE message .* the second of two" "$TMP/r8.err" && grep -q "team.py ack builder-1" "$TMP/r8.err"'
ok "R8: ... once it is read and saved the turn ends" 'ack8 builder-1 && stop8 builder-1'
r8 coordinator send coordinator --to builder-1 --type info --subject "after the save" >/dev/null; save8 coordinator >/dev/null; begin8 builder-1
ok "R8: ... also for a record that the copy of the role does not hold yet: the hook brings the state up to date first" '! stop8 builder-1 && grep -q "^DUE message .* after the save" "$TMP/r8.err"'
ok "R8: a role that ends its turn all the same is written as asleep, and that is shared" 'stop8 builder-1; git -C "$TMP/r8builder-1" show origin/team-state:turns/builder-1.json | grep -q "\"open\": false"'
r8 reviewer-1 status reviewer-1 --doing z --next z >/dev/null
ok "R8: ... the next save of any role wakes it" 'save8 reviewer-1 | grep -q "^WAKE builder-1$"'
r8 reviewer-1 status reviewer-1 --doing z2 --next z >/dev/null; ok "R8: ... once" 'save8 reviewer-1 | grep -q "^WAKE none$"'
begin8 builder-1; rm -f "$TMP/r8builder-1/.stop-count"; stop8 builder-1; stop8 builder-1
( cd "$TMP/r8reviewer-1" && git pull -q --rebase origin team-state ) >/dev/null 2>&1; r8 reviewer-1 status reviewer-1 --doing z3 --next z >/dev/null
ok "R8: ... and not again when it had its turn, did nothing and the same waits" 'save8 reviewer-1 | grep -q "^WAKE none$"'
ack8 builder-1 >/dev/null
r8 builder-1 send builder-1 --to coordinator --type blocker --subject "the test server is gone" --need "a server" --tried "a restart" >/dev/null; begin8 builder-1; echo "3 0" > "$TMP/r8builder-1/.stop-count"
ok "R8: the save that the stop hook makes after the last hold gives its wake lines to the chat" '! stop8 builder-1 && grep -q "^WAKE coordinator$" "$TMP/r8.err" && [ -z "$(git -C "$TMP/r8builder-1" log --oneline origin/team-state..HEAD)" ]'
ok "R8: ... and the turn ends after that, whatever it says" 'stop8 builder-1 "Shall I go on?"'
( cd "$TMP/r8coordinator" && git pull -q --rebase origin team-state ) >/dev/null 2>&1
r8 coordinator send coordinator --to builder-1 --type answer --reply-to "$(r8 coordinator due coordinator | sed -n 's/^DUE blocker: \([^ ]*\) from.*/\1/p')" --subject "it is back" >/dev/null; ack8 coordinator >/dev/null
git clone -q -b team-state "$TMP/r8.git" "$TMP/r8again" 2>/dev/null; ( cd "$TMP/r8again" && git config user.email t@t && git config user.name t && echo builder-1 > .role && python3 team.py status builder-1 --doing "taken over" --next y ) >/dev/null 2>&1
ok "R8: the first save from a new folder wakes nobody for what was read long ago" '( cd "$TMP/r8again" && ./sync.sh builder-1 t ) | grep -q "^WAKE none$"'
# No loop: roles that do only what the hooks ask, and roles that do nothing, wake one another until nothing is new; then every turn has ended.
play8() { # play8 <polite|stubborn> <first role>: a queue of woken roles; prints how many turns were started
  local HOW="$1" Q="$2" R N=0 K W; while [ -n "$Q" ] && [ "$N" -lt 30 ]; do R="${Q%% *}"; case "$Q" in *" "*) Q="${Q#* }" ;; *) Q="" ;; esac; N=$((N + 1)); W=""; begin8 "$R"
    ( cd "$TMP/r8$R" && git pull -q --rebase origin team-state ) >/dev/null 2>&1; for K in 1 2 3 4 5 6; do stop8 "$R" && break; W="$W $(sed -n 's/^WAKE \([a-z].*\)/\1/p' "$TMP/r8.err" | grep -v none | tr '\n' ' ')"; [ "$HOW" = stubborn ] || W="$W $(ack8 "$R" | sed -n 's/^WAKE //p' | grep -v none | tr '\n' ' ')"; done
    for W in $W; do case " $Q " in *" $W "*) ;; *) Q="${Q:+$Q }$W" ;; esac; done; done; echo "$N"; }
for HOW in polite stubborn; do
  r8 builder-1 send builder-1 --to coordinator --type info --subject "news of builder-1, $HOW" >/dev/null; save8 builder-1 >/dev/null; r8 coordinator send coordinator --to builder-1 --type info --subject "news for builder-1, $HOW" >/dev/null; save8 coordinator >/dev/null
  P8="$(play8 $HOW "coordinator builder-1")"; ok "R8: two roles with an info for each other come to rest when each is $HOW (turns: $P8)" '[ "$P8" -ge 2 ] && [ "$P8" -le 8 ]'
done
# R12: one rule wakes. After every save each role is looked at: does it owe something, and has its chat ended its turn?
for R in coordinator builder-1 reviewer-1; do begin8 "$R"; ack8 "$R" >/dev/null; stop8 "$R"; rm -f "$TMP/r8$R/.stop-count"; done
s12() { r8 "$1" status "$1" --doing "$2" --next z >/dev/null; save8 "$1"; }
r8 coordinator send coordinator --to builder-1 --type question --need "a yes or a no" --subject "work for the rule of waking" >/dev/null; save8 coordinator >/dev/null
end12() { begin8 builder-1; r8 builder-1 status builder-1 --doing "$1" --next z >/dev/null; stop8 builder-1; stop8 builder-1; stop8 builder-1; stop8 builder-1; }   # a turn that wrote something and ends beside the unread message
end12 "part one"; ok "R12: a turn that ended with something due: the next save of another role wakes it" 's12 reviewer-1 a1 | grep -q "^WAKE builder-1$"'
end12 "part two"; ok "R12: ... a second turn that ended so is woken again: there is no memory of once" 's12 reviewer-1 a2 | grep -q "^WAKE builder-1$"'
end12 "part three"; r8 builder-1 status builder-1 --doing "a line after the end" --next z >/dev/null; save8 builder-1 >/dev/null
ok "R12: ... also when other lines stand behind the end of the turn" 's12 reviewer-1 a3 | grep -q "^WAKE builder-1$"'
r8 coordinator pause coordinator --owner-said "stop for the night" >/dev/null; save8 coordinator >/dev/null; ( cd "$TMP/r8builder-1" && git pull -q --rebase origin team-state ) >/dev/null 2>&1
begin8 builder-1; stop8 builder-1; r8 coordinator resume coordinator --owner-said "go on" >/dev/null
ok "R12: the save after the word of the owner to go on wakes a role whose turn ended in the pause" 'save8 coordinator | grep -q "^WAKE builder-1$"'
begin8 builder-1; ack8 builder-1 >/dev/null; stop8 builder-1; begin8 builder-1
for K in 1 2 3 4; do r8 builder-1 status builder-1 --doing "held $K" --next z >/dev/null; stop8 builder-1 "Shall I go on $K?"; save8 builder-1 >/dev/null; done   # interrupted after the last hold: the turn did not end
begin8 coordinator; ack8 coordinator >/dev/null; r8 coordinator status coordinator --doing "read all" --next z >/dev/null; save8 coordinator >/dev/null; for K in 1 2 3 4; do stop8 coordinator; done
begin8 builder-1; r8 builder-1 send builder-1 --to coordinator --type blocker --subject "the licence is missing" --need "a licence" --tried "asked twice" >/dev/null
unsaved12() { git -C "$TMP/r8builder-1" fetch -q origin +refs/heads/team-state:refs/remotes/origin/team-state 2>/dev/null; [ -n "$(git -C "$TMP/r8builder-1" log --oneline origin/team-state..HEAD)$(git -C "$TMP/r8builder-1" status --porcelain | grep -v BOARD)" ]; }
ok "R12: a mark that an interrupted turn left behind lets no turn end unlooked at: what is not saved holds it" '! stop8 builder-1 && grep -q "not saved" "$TMP/r8.err" && unsaved12'
ok "R12: ... held once more for the same reason the hook saves by itself, and the wake line is given to the chat" '! stop8 builder-1; ! unsaved12 && grep -q "^WAKE coordinator$" "$TMP/r8.err"'
P="$TMP/r7copy"; git -C "$TMP/code" worktree add -q --detach "$P" 2>/dev/null; G7="$(git -C "$P" rev-parse --absolute-git-dir)"; mv "$P" "$P.away"; mv "$TMP/state" "$TMP/state.away"
"$H/session-start.sh" builder-1 >/dev/null 2>&1; ok "R7: a start that makes the state folder again forgets no other copy whose folder is away just now" '[ -d "$TMP/state" ] && [ -f "$G7/logs/HEAD" ]'

busy_said; echo "$((PASS+FAIL+BUSY)) cases, $FAIL failed."; [ "$FAIL" -eq 0 ]
