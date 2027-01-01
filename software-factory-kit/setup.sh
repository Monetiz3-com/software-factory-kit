#!/usr/bin/env bash
# Software Factory Kit 3.5.1: installs the kit into a git repository, or upgrades an earlier version. One command for both.
# Usage:  ./setup.sh [/path/to/your/repo] [dev-branch]        (defaults: the current folder, and "dev")
#         ./setup.sh --verify [/path/to/your/repo] [dev-branch]   changes nothing: prints each setting this version
#                                                                 needs and where its value comes from.
#         ./setup.sh --full-tests [/path/to/your/repo] [dev-branch]   the same install after all tests of the kit (half an
#                                                                 hour or more), for whoever maintains it. Without it setup
#                                                                 runs a short proof that this computer can run the kit.
#         ./setup.sh --undo [/path/to/your/repo] [dev-branch]   takes the last upgrade back: the records, the tool and the agent
#                                                                 files are as before it. Only while nothing was saved after it.
#         ./setup.sh --role <name> [--team <folder>] [--model <alias>] [/path/to/your/repo]
#             makes the folder of one role on this computer: <folder>/<name>/code (a copy of the repository on the
#             development branch) and <folder>/<name>/state (its records). It records the role and its model as the
#             coordinator, stores the role in the folder, writes .claude/settings.local.json with the model and the
#             allow list, and prints the first message for the chat. Default folder: "team" beside the repository.
# It asks for the project: name, goal, the file with the project details (a PRD or description), the task list
#   (a file, or a folder with one file for each task), the builder's account and the reviewer's account on the code
#   host, and whether tasks have issues there. Without a terminal, give them as variables: KIT_NAME KIT_GOAL KIT_DONE
#   KIT_DETAILS KIT_PLAN KIT_MAIN_AFTER KIT_BUILDER KIT_REVIEWER KIT_HOST (local|github|gitlab|other) KIT_TRACKER (issues|none).
#   At an upgrade it asks whether the team is stopped now (KIT_PAUSED="<your words>") and records that pause.
#   KIT_RULES=<file> names the file that holds the team rules when it is not CLAUDE.md (for example .claude/rules/team.md);
#   KIT_DOCS="requirements=<path>,architecture=<path>,..." names your documents where they are not the kit's names.
#   Anything left empty is listed at the end and owed to the coordinator, and no task can start until it is recorded.
# A setting is never lost or weakened: it is carried over from your state, else worked out from the repository,
#   else asked for. The code host is never taken to be "local" while the repository has a server.
# New project: adds the agent files to your development branch (never overwrites a file) and creates the branch
#   "team-state" with the state tool.
# Project that has the kit: replaces the state tool (records are kept) and the hooks, skills and checker agents
#   (old copies go to .claude/kit-backup). Your .claude/settings.json keeps your own lines: the kit's are joined in,
#   and a hook entry of an earlier kit version (any command under .claude/hooks/) is replaced, never added twice.
#   A role's own rules are kept in .claude/skills/<role>/PROJECT.md, which the kit never replaces, and are put back
#   under "Project additions" of its skill at every install. The rules file is replaced only while it is still the
#   kit's own text; yours is kept, the new rules are put beside it, and what changed in the kit's rules is shown.
# Nothing is committed on the development branch, nothing is pushed, main is never touched.
# Every check and the short proof run before the first change. A run that stopped half-way can be run again.
# The state folder is "state" beside the repository. Another place: TEAM_STATE_DIR=/path/to/folder ./setup.sh ...
set -euo pipefail
# clean <folder>...: remove what this run made. Only a folder that mktemp made is removed; anything else is refused and named.
clean() { local D REAL; REAL="$(cd "${TMPDIR:-/tmp}" 2>/dev/null && pwd -P)" || REAL=/none; for D in "$@"; do case "$D" in */..|*/../*|*/.|*/./*) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; /tmp/tmp.*|"${TMPDIR:-/tmp}"/tmp.*|"${TMPDIR:-/tmp}"tmp.*|"$REAL"/tmp.*) rm -rf "$D";; *) echo "refusing to remove '$D': not a temporary folder of this run" >&2;; esac; done; }
# made: a new temporary folder, by its real path: on macOS /tmp and TMPDIR are links, and what the tool prints is the real path.
made() { local D; D="$(mktemp -d "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && ( cd "$D" && pwd -P ); }
# typed <path>: the path as it is typed in a shell. Every command that this script prints holds its paths this way, so that it can be copied as it stands.
typed() { case "$1" in *[!A-Za-z0-9_./:@%+=,-]*|"") printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")" ;; *) printf '%s' "$1" ;; esac; }
GIVEN=""; for A in "$@"; do GIVEN="$GIVEN $(typed "$A")"; done   # what was typed after the name of this script, to print it again
VERIFY=""; UNDO=""; FULL_TESTS=""; ROLE_NEW=""; TEAM_DIR=""; ROLE_MODEL=""; REPO=""; DEV=""   # an option counts wherever it stands: one that was passed over in silence would install where --undo was typed
while [ $# -gt 0 ]; do case "$1" in
  --runtime)
    case "${2:-}" in codex|both) KIT_RUNTIME_TARGET="$2"; KIT_CODEX_DIR="$(cd "$(dirname "$0")/../codex" && pwd)"; export KIT_CODEX_DIR; KIT_RUNTIME_ARG=codex ;;
      claude) unset KIT_CODEX_DIR KIT_RUNTIME_TARGET; KIT_RUNTIME_ARG=claude ;; *) echo "Use --runtime claude, codex or both." >&2; exit 2 ;; esac
    shift 2 ;;
  --verify) VERIFY=1; shift ;;
  --undo) UNDO=1; shift ;;
  --full-tests) FULL_TESTS=1; shift ;;
  --role|--team|--model) [ $# -ge 2 ] || { echo "STOPPED, nothing was changed. $1 needs a value: $1 <${1#--}>"; exit 1; }
    case "$1" in --role) ROLE_NEW="$2" ;; --team) TEAM_DIR="$2" ;; --model) ROLE_MODEL="$2" ;; esac; shift 2 ;;
  --?*) echo "STOPPED, nothing was changed. There is no option $1. The options: --verify, --undo, --full-tests, --role <name>, --team <folder>, --model <name>"; exit 1 ;;
  *) if [ -z "$REPO" ]; then REPO="$1"; elif [ -z "$DEV" ]; then DEV="$1"; else echo "STOPPED, nothing was changed. '$1' is one word too many: a folder and a development branch are all it takes"; exit 1; fi; shift ;; esac; done
V=3.5.1; KIT="$(cd "$(dirname "$0")" && pwd)"; REPO="${REPO:-.}"; DEV="${DEV:-dev}"; CALLED_FROM="$PWD"; INSTALLER="bash $(typed "${KIT_CALLED_AS:-$KIT/setup.sh}")"
[ -z "${KIT_RUNTIME_ARG:-}" ] || INSTALLER="$INSTALLER --runtime $KIT_RUNTIME_ARG"
stopped() { echo "STOPPED, nothing was changed. $1"; shift; for LINE in "$@"; do echo "$LINE"; done; exit 1; }
command -v git >/dev/null || stopped "git is needed and was not found."
command -v python3 >/dev/null || stopped "python3 is needed and was not found."
# The files of this run in the temporary folder go with it, however it ends; a folder in which nothing can be written is said before anything is asked of it.
CFG=""; SETTLED=""; KITF=""; TRY=""; trap 'for D in "$CFG" "$SETTLED" "$KITF" "$TRY"; do [ ! -e "$D" ] || clean "$D"; done' EXIT
ROOM="Make room, or name a folder on another disk, then run this again:  export TMPDIR=<a folder with room>"
{ TRY="$(mktemp "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")" && echo "a line" > "$TRY"; } 2>/dev/null || stopped "Nothing can be written in the temporary folder ${TMPDIR:-/tmp}: it is full, or it is not there." "$ROOM"
rm -f "$TRY"
[ -d "$REPO" ] && cd "$REPO" && git rev-parse --git-dir >/dev/null 2>&1 || stopped "Not a git repository: $( [ "$REPO" != . ] && echo "$REPO" || echo "$CALLED_FROM, the folder you are in" )." "Go into the folder of your project first, then type it again:" "  cd <the folder of your project> && $INSTALLER$GIVEN" "A project that has no repository yet gets one there with: git init"
REPO="$(git rev-parse --show-toplevel)"; cd "$REPO"
# The state folder: "state" beside the repository, or the folder named in TEAM_STATE_DIR.
STATE="${TEAM_STATE_DIR:-}"; OWN_PLACE=""
if [ -n "$STATE" ]; then OWN_PLACE=1; case "$STATE" in /*) ;; *) STATE="$CALLED_FROM/$STATE" ;; esac
  mkdir -p "$(dirname "$STATE")"; STATE="$(cd "$(dirname "$STATE")" && pwd)/$(basename "$STATE")"
else STATE="$(cd .. && pwd)/state"; fi
KEPT="$(cd "$(git rev-parse --git-common-dir)" && pwd)/kit-undo"   # what stood here before the last upgrade
# keep_before: before an upgrade changes anything, what it is taken back to: the commit of the records, and the agent files as they are.
keep_before() { local F HAD; HAD="$(cat "$STATE/VERSION" 2>/dev/null || true)"
  [ "$HAD" != "$V" ] || return 0   # the same version once more, or a run that goes on after a stop: the way back stays the one of the upgrade
  [ ! -d "$KEPT" ] || mv "$KEPT" "$KEPT.earlier-$(date +%s)-$$"
  mkdir -p "$KEPT/code"; [ ! -d .claude ] || ( cd .claude && find . -path ./worktrees -prune -o -type f -print ) | while read -r F; do mkdir -p "$KEPT/code/.claude/$(dirname "$F")"; cp -p ".claude/$F" "$KEPT/code/.claude/$F"; done
  for F in CLAUDE.md "CLAUDE.kit-$V.md" "$RULES"; do echo "$F" >> "$KEPT/files"; [ ! -f "$F" ] || { mkdir -p "$KEPT/code/$(dirname "$F")"; cp -p "$F" "$KEPT/code/$F"; }; done
  git -C "$STATE" rev-parse HEAD > "$KEPT/state"
  echo "To take this upgrade back, as long as nothing was saved with the new version: cd $(typed "$REPO") && $INSTALLER --undo"; }
# asked <git words>: what git says in the state folder, in SAID. A git that fails has said nothing about the records, so nothing goes on: a failure is never read as "nothing there".
asked() { SAID="$(git -C "$STATE" "$@" 2>&1)" || stopped "git cannot tell: git -C $(typed "$STATE") $* failed: $(printf '%s\n' "$SAID" | tail -1)" "Repair that, then run it again."; }
# take_back: --undo. Nothing is deleted: what the upgrade wrote is moved into the folder that is named at the end; the records go back by a commit of their own.
# still_before <commit before the upgrade> <its last commit> <shared branch>: the shared records hold nothing of the upgrade, and the tool there is the one of before.
still_before() { local OLD NEW; git -C "$STATE" merge-base --is-ancestor "$1" "$3" 2>/dev/null || return 1
  [ "$(git -C "$STATE" merge-base "$2" "$3" 2>/dev/null)" = "$(git -C "$STATE" rev-parse "$1^{commit}")" ] || return 1
  OLD="$(git -C "$STATE" ls-tree "$1" VERSION team.py 2>&1)" && NEW="$(git -C "$STATE" ls-tree "$3" VERSION team.py 2>&1)" && [ "$OLD" = "$NEW" ]; }
take_back() { local BASE LAST AFTER AWAY F SAID OURS=refs/remotes/origin/team-state
  [ -f "$KEPT/state" ] || stopped "This repository keeps no upgrade that could be taken back."
  [ -d "$STATE" ] || stopped "$STATE is missing."
  asked status --porcelain; [ -z "$SAID" ] || stopped "$STATE holds records that are not saved. Save them there first."
  BASE="$(cat "$KEPT/state")"; LAST="$(cat "$KEPT/last" 2>/dev/null || git -C "$STATE" rev-parse HEAD)"
  AWAY=""; asked remote
  if printf '%s\n' "$SAID" | grep -qx origin; then asked ls-remote origin refs/heads/team-state
    if [ -n "$SAID" ]; then asked fetch -q origin "+refs/heads/team-state:$OURS"   # fetched and compared in one folder, by the full name of the branch
      asked log --format='  %h %s' "HEAD..$OURS"
      if [ -n "$SAID" ] && still_before "$BASE" "$LAST" "$OURS"; then AWAY="$SAID"   # the upgrade was never uploaded: the others went on with the version of before, and this folder goes to where they are
      elif [ -n "$SAID" ]; then stopped "The shared records are newer than $STATE: somebody saved after the upgrade was uploaded." "$(printf '%s\n' "$SAID" | sed -n 1,10p)" \
        "An earlier version cannot be trusted to read them, so the upgrade stays. Take these saves into this folder and go on with version $V:" "  cd $(typed "$STATE") && ./sync.sh coordinator \"after the upgrade\""; fi; fi; fi
  asked log --format='  %h %s' "$LAST..HEAD"
  [ -z "$SAID" ] || stopped "Records were saved after the upgrade, and the earlier version cannot be trusted to read them:" "$(printf '%s\n' "$SAID" | sed -n 1,10p)" "So the upgrade stays; go on with version $V. The state before the upgrade is the commit $BASE of the branch team-state."
  AFTER="$KEPT/after"; mkdir -p "$AFTER"
  if [ -n "$AWAY" ]; then git -C "$STATE" update-ref "refs/kit/kept/upgrade-$(date +%s)" HEAD && git -C "$STATE" read-tree --reset -u "$OURS" && git -C "$STATE" update-ref HEAD "$OURS"
  else git -C "$STATE" read-tree --reset -u "$BASE" && git -C "$STATE" commit -q --allow-empty -m "The upgrade to version $V is taken back"; fi
  # what this version kept for this computer alone and the earlier one does not know: its next save would share it
  git -C "$STATE" ls-files -o --exclude-standard | while IFS= read -r F; do mkdir -p "$AFTER/state/$(dirname "$F")"; mv "$STATE/$F" "$AFTER/state/$F"; done
  [ ! -d "$KEPT/codex" ] || python3 "$KIT/../codex/install.py" "$REPO" --restore "$KEPT/codex"
  [ ! -d .claude ] || mv .claude "$AFTER/.claude"
  [ ! -d "$KEPT/code/.claude" ] || cp -Rp "$KEPT/code/.claude" .claude
  [ ! -d "$AFTER/.claude/worktrees" ] || { mkdir -p .claude; mv "$AFTER/.claude/worktrees" .claude/worktrees; }
  while read -r F; do [ ! -f "$F" ] || { mkdir -p "$AFTER/$(dirname "$F")"; mv "$F" "$AFTER/$F"; }; [ ! -f "$KEPT/code/$F" ] || cp -p "$KEPT/code/$F" "$F"; done < "$KEPT/files"
  F="$KEPT.taken-back-$(date +%s)-$$"; mv "$KEPT" "$F"
  echo "The upgrade to version $V is taken back: the records, the tool and the agent files are as before it."
  [ -z "$AWAY" ] || { echo "Saved by others meanwhile, with the version of before, and kept:"; printf '%s\n' "$AWAY" | sed -n 1,10p; }
  echo "What the upgrade had written is kept in $F/after. Nothing was pushed. If the upgrade was committed or pushed, save this the same way:"
  echo "  git add -A && git commit -m \"Kit upgrade taken back\" && git push --atomic origin $DEV team-state"; }
START="$(git symbolic-ref -q --short HEAD || true)"   # the branch setup started on
# not_shared <state folder>: why this copy of the records may not be left behind by an upgrade, or nothing.
not_shared() { local N; N="$(git -C "$1" status --porcelain 2>&1)" || { echo "records that git cannot read, so nobody can tell whether they are saved: $(printf '%s\n' "$N" | tail -1)"; return; }
  [ -z "$N" ] || { echo "records that are not saved"; return; }
  N="$(git -C "$1" rev-list --count refs/remotes/origin/team-state..HEAD 2>&1)" || { echo "saves that nobody can compare with the server: $(printf '%s\n' "$N" | tail -1)"; return; }
  [ "$N" -eq 0 ] || echo "$N saves that are not on the server"; }
# whose <state folder of a role>: does it belong to this project? "ours": it shares its records through the same server. "other": another
# server and no common beginning. "unknown": git cannot read it, or the same beginning on another server (a copy, or another way to write the address).
place_of() { local U; U="$(git -C "$1" config --get remote.origin.url 2>/dev/null)" || return 0; [ ! -d "$U" ] || U="$(cd "$U" && pwd -P)"; U="${U%/}"; printf '%s\n' "${U%.git}"; }
whose() { local MINE THEIRS A B; MINE="$(place_of .)"; THEIRS="$(place_of "$1")"
  if [ -n "$MINE" ] && [ "$MINE" = "$THEIRS" ]; then echo ours; return; fi
  B="$(git -C "$1" rev-list --max-parents=0 HEAD 2>/dev/null | sort | sed -n 1p)"
  A="$( { git rev-list --max-parents=0 refs/heads/team-state 2>/dev/null || git rev-list --max-parents=0 refs/remotes/origin/team-state 2>/dev/null; } | sort | sed -n 1p)"
  [ "$(git -C "$1" rev-parse --is-shallow-repository 2>/dev/null)" != true ] || B=""   # its beginning is not here
  if [ -n "$THEIRS" ] && [ -n "$A" ] && [ -n "$B" ] && [ "$A" != "$B" ]; then echo other; else echo unknown; fi; }
has() { git show-ref -q --verify "refs/heads/$1" || git show-ref -q --verify "refs/remotes/origin/$1"; }
# deny_private <code folder> <state folder>: the folder's own settings deny reading each private folder of the project (setting
# private). A list that lacks one is completed; nothing else of the file changes.
deny_private() { python3 - "$1/.claude/settings.local.json" "$2" <<'PY'
import json, os, sys
path, state = sys.argv[1:3]
sys.path.insert(0, state); sys.dont_write_bytecode = True
try:
    from team_copies import deny_rule
    from team_settings import setting
    want = [deny_rule(p) for p in setting("private")]
except (ImportError, KeyError):   # the state on the server is of an earlier version, which knows no private folder
    want = []
have = json.load(open(path)) if os.path.exists(path) else {}
deny = have.setdefault("permissions", {}).setdefault("deny", []) if want else []
new = [r for r in want if r not in deny]
if new:
    deny.extend(new)
    json.dump(have, open(path, "w"), indent=2)
print(f"{len(new)} deny rules for private folders were added to its settings." if new else "Nothing was changed.")
PY
}
# known_here <state folder> [more]: how this computer runs the installer, for the commands that the tool prints there for a person (team_roles.folder_command). Of this computer only: git ignores it.
known_here() { printf 'cd %s && %s%s\n' "$(typed "$REPO")" "$INSTALLER" "${2:-}" > "$1/.installer"; }
# make_role: the folder of one role on this computer (setup.sh --role). The repository must hold the kit and have a
# server (a folder on this computer is enough) with the development branch and the branch team-state on it. Every
# check runs before the folder is made.
make_role() { local ROLE="$ROLE_NEW" URL TEAM DEVB CODE ST MODEL RULESF CFG HELD K
  unset TEAM_STATE_DIR   # it named the records of this repository; the folder of a role has records of its own, and every command below is for those
  case "$ROLE" in ""|-*|*[!a-z0-9-]*) stopped "A role is named in small letters, digits and dashes, for example builder-1: --role <name>." ;; esac
  [ -e .claude/kit-version ] || stopped "This repository does not hold the kit yet. Run setup without --role first."
  CFG="$(mktemp "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")"; { { [ -f "$STATE/config.json" ] && ours && cat "$STATE/config.json"; } || git show team-state:config.json 2>/dev/null || git show origin/team-state:config.json 2>/dev/null || echo '{}'; } > "$CFG"
  cfg() { python3 -c 'import functools, json, sys
try: print(functools.reduce(lambda v, k: v[k], sys.argv[2].split("."), json.load(open(sys.argv[1]))))
except Exception: print(sys.argv[3])' "$CFG" "$1" "${2:-}"; }
  DEVB="$(cfg merge.dev "$(git symbolic-ref -q --short HEAD || echo dev)")"; RULESF="$(cfg rules CLAUDE.md)"; HELD="$(cfg "roles.$ROLE.model" "")"; rm -f "$CFG"
  MODEL="${ROLE_MODEL:-$HELD}"
  if [ -n "${KIT_CODEX_DIR:-}" ]; then
    MODEL="${ROLE_MODEL:-${CODEX_MODEL:-}}"
    if [ -z "$MODEL" ] && [ -f "${TEAM_DIR:-$(cd .. && pwd)/team}/$ROLE/.codex-role" ]; then MODEL="$HELD"; fi
    [ -n "$MODEL" ] || stopped "Set CODEX_MODEL to an available Codex model or supply --model."
  fi
  [ -n "$MODEL" ] || MODEL="$(cd "$KIT/team-state" && python3 -B -c 'import sys, team_roles; print(team_roles.usual_model(sys.argv[1]))' "$ROLE")"
  URL="$(git config --get remote.origin.url || true)"
  [ -n "$URL" ] || stopped "This repository has no server (no remote named origin), and the role folders share their work through one." \
    "A folder on this computer is enough. Copy these two lines, then run this again:" \
    "  git clone -q --bare . ../shared.git && git remote add origin \"\$(cd .. && pwd)/shared.git\"" "  git push -u --atomic origin $DEVB team-state"
  [ ! -d "$URL" ] || URL="$(cd "$URL" && pwd)"
  [ "$(git ls-remote -q origin "refs/heads/team-state" "refs/heads/$DEVB" 2>/dev/null | wc -l)" -eq 2 ] ||
    stopped "The server does not hold both branches yet ($DEVB and team-state), and a role folder is a copy of them." "Upload them first (step 2 of the install), then run this again:" "  git push -u --atomic origin $DEVB team-state"
  git fetch -q origin "+refs/heads/$DEVB:refs/remotes/origin/$DEVB" 2>/dev/null || true
  git cat-file -e "origin/$DEVB:.claude/hooks/session-start.sh" 2>/dev/null ||
    stopped "The branch $DEVB on the server does not hold the kit yet." "Save and upload it first (step 2 of the install), then run this again:" "  git add -A && git commit -m \"Software Factory Kit\" && git push -u --atomic origin $DEVB team-state"
  TEAM="${TEAM_DIR:-$(cd .. && pwd)/team}"; case "$TEAM" in /*) ;; *) TEAM="$CALLED_FROM/$TEAM" ;; esac
  CODE="$TEAM/$ROLE/code"; ST="$TEAM/$ROLE/state"
  if [ -e "$TEAM/$ROLE" ]; then   # one folder holds one role
    [ "$(cat "$ST/.role" 2>/dev/null)" = "$ROLE" ] || stopped "$TEAM/$ROLE exists and does not hold the role $ROLE$( [ ! -s "$ST/.role" ] || echo " (it holds the role $(cat "$ST/.role"))" )." "One folder holds one role. Name another team folder with --team, or move that folder away."
    [ "$(whose "$ST")" != other ] || stopped "$TEAM/$ROLE belongs to another project: its records are shared through $(place_of "$ST")." "Name a team folder of this project with --team <folder>, or give each project a parent folder of its own."
    git -C "$ST" pull -q --ff-only origin team-state 2>/dev/null || true   # the settings of today
    if [ -n "${KIT_CODEX_DIR:-}" ] && [ "$HELD" != "$MODEL" ]; then
      stopped "The existing role $ROLE has registered model '$HELD', but '$MODEL' was requested." "The coordinator changes the registered model with team.py role before this role is restarted."
    fi
    known_here "$ST" " --team $(typed "$TEAM")"
    if [ -n "${KIT_CODEX_DIR:-}" ]; then
      touch "$TEAM/$ROLE/.codex-role"; echo "Start the registered role: python3 $(typed "$CODE/.codex/start-role") $(typed "$TEAM/$ROLE")"; return 0
    fi
    echo "The folder of $ROLE exists already: $TEAM/$ROLE. $(deny_private "$CODE" "$ST")"; echo "First message for its chat: You are $ROLE. Read $RULESF and begin."; return 0; fi
  mkdir -p "$TEAM/$ROLE"; TEAM="$(cd "$TEAM" && pwd)"; CODE="$TEAM/$ROLE/code"; ST="$TEAM/$ROLE/state"
  git clone -q -b "$DEVB" "$URL" "$CODE" 2>/dev/null || { echo "The repository could not be copied from $URL (branch $DEVB) into $CODE. Take the folder $TEAM/$ROLE away, then run this again."; exit 1; }
  for K in user.name user.email; do [ -z "$(git config --local --get "$K" || true)" ] || git -C "$CODE" config "$K" "$(git config --local --get "$K")"; done
  ( cd "$CODE" && git worktree add -q -b team-state ../state origin/team-state )
  grep -qsx '.claude/settings.local.json' "$CODE/.git/info/exclude" || echo '.claude/settings.local.json' >> "$CODE/.git/info/exclude"
  # The role and its model are recorded as the coordinator first: once the role is stored in the folder, the tool
  # and sync.sh refuse a record written as another role.
  if [ "$HELD" != "$MODEL" ]; then
    if ! ( cd "$ST" && python3 team.py role coordinator --name "$ROLE" --model "$MODEL" >/dev/null && ./sync.sh coordinator "role $ROLE on $MODEL" ) | sed 's/^/  /'; then
      echo "The model of $ROLE could not be shared. The coordinator records it: team.py role coordinator --name $ROLE --model $MODEL"
      [ -z "${KIT_CODEX_DIR:-}" ] || exit 1
    fi
  fi
  python3 - "$CODE/.claude" "$MODEL" <<'PY'
import json, os, sys
folder, model = sys.argv[1:3]
allow = (json.load(open(os.path.join(folder, "settings.json"))).get("permissions") or {}).get("allow") or []
json.dump({"model": model, "permissions": {"allow": allow}}, open(os.path.join(folder, "settings.local.json"), "w"), indent=2)
PY
  known_here "$ST" " --team $(typed "$TEAM")"
  deny_private "$CODE" "$ST" | grep -v "^Nothing" | sed "s/^/  /" || true
  ( cd "$CODE" && CLAUDE_PROJECT_DIR="$CODE" .claude/hooks/session-start.sh "$ROLE" </dev/null | grep -v '^FAULT' | sed 's/^/  /' ) || true
  [ "$(cat "$ST/.role" 2>/dev/null)" = "$ROLE" ] || { echo "The role could not be stored in $ST; see the lines above."; exit 1; }
  if [ -n "${KIT_CODEX_DIR:-}" ]; then
    touch "$TEAM/$ROLE/.codex-role"; echo "Start the registered role: python3 $(typed "$CODE/.codex/start-role") $(typed "$TEAM/$ROLE")"
    echo "Trust the checkout and review its factory hooks in /hooks, then restart the role."
    return 0
  fi
  echo "Made the folder of $ROLE: $TEAM/$ROLE (code: the repository on $DEVB; state: its records). Model: $MODEL, written to .claude/settings.local.json with the allow list."
  echo "Open $CODE once in the product and accept the trust question. Until then the product ignores the allow list (it prints \"Ignoring N permissions.allow entries\") and asks at every state command."
  echo "First message for its chat: You are $ROLE. Read $RULESF and begin."
  echo "Put nothing else in the first message. A limit to some tasks or a stop is said in the coordinator's chat, which records it for every role; said in a role's own chat, it stays there and the team does not see it."
  echo "To run every role folder of $TEAM without a person: $(typed "$ST/run.sh") $(typed "$TEAM") <most turns> <most USD>"; }
# ours: the state folder is a worktree of this repository, not of a neighbour that has the kit too.
ours() { [ -d "$STATE" ] && [ "$(cd "$STATE" && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P)" = "$(cd "$(git rev-parse --git-common-dir)" && pwd -P)" ]; }
# unfinished: an earlier run made the state folder and stopped before its first commit. This run continues it.
unfinished() { ours && ! git show-ref -q --verify refs/heads/team-state && [ "$(git -C "$STATE" symbolic-ref -q --short HEAD)" = team-state ]; }

if [ -n "$ROLE_NEW" ]; then make_role; exit 0; fi
if [ -n "$UNDO" ]; then take_back; exit 0; fi
# 1. Checks. Each one runs before the first change, so a stop here leaves the repository as it was.
git var GIT_COMMITTER_IDENT >/dev/null 2>&1 || stopped "Git does not know your name and email, so it cannot save anything." \
  "Run these two lines, then run this again:" "  git config user.name \"Your Name\"" "  git config user.email \"<your email address>\""
if [ -e .claude/settings.json ] && ! python3 -c 'import json,sys; assert isinstance(json.load(open(sys.argv[1])), dict)' .claude/settings.json 2>/dev/null; then
  stopped "Your .claude/settings.json cannot be read: it is not valid JSON." "Repair it (or move it away), then run this again."; fi
if git remote get-url origin >/dev/null 2>&1; then RC=0; git ls-remote -q --exit-code origin team-state >/dev/null 2>&1 || RC=$?
  case $RC in
    0) git fetch -q origin '+refs/heads/team-state:refs/remotes/origin/team-state' ;;
    2) ;;   # the server answers and has no branch team-state: a new project
    *) git show-ref -q --verify refs/heads/team-state || stopped "The server (origin) cannot be reached, so it is not known whether your team" \
         "already has the branch team-state there. A second one would split the records. Run this again when the server answers." ;;
  esac; fi
if [ -e "$STATE" ] && { ! ours || { ! has team-state && ! unfinished; }; }; then
  stopped "The kit keeps its records in a folder named state beside the repository, and" \
    "$STATE already exists and belongs to something else (another project with the kit?). Do not delete it." \
    "Two ways to go on:" \
    "  1. Give this repository a parent folder of its own:  mkdir $(typed "../$(basename "$REPO")-home") && mv $(typed "$REPO") $(typed "../$(basename "$REPO")-home/")   then run this again from there." \
    "  2. Or name another folder for the records:  TEAM_STATE_DIR=/path/to/a/new/folder  in front of this command, each time you run it here. The folder of a role (--role) has its own records and needs no variable."; fi
# An upgrade changes the files of the state tool: every record has to be on the server first, or an older folder meets the new one with work in its hands.
if has team-state && { [ ! -e "$STATE" ] || { ours && asked ls-files && [ -n "$SAID" ]; }; }; then OPEN_WORK=""; TEAM="${TEAM_DIR:-$(cd .. && pwd)/team}"; case "$TEAM" in /*) ;; *) TEAM="$CALLED_FROM/$TEAM" ;; esac
  for ST in "$TEAM"/*/state; do [ -d "$ST" ] || continue; WHOSE=ours; [ -n "$TEAM_DIR" ] || WHOSE="$(whose "$ST")"; [ "$WHOSE" != other ] || continue; git -C "$ST" fetch -q origin team-state:refs/remotes/origin/team-state 2>/dev/null || true
    WHY="$(not_shared "$ST")"; [ -z "$WHY" ] || OPEN_WORK="$OPEN_WORK
  $ST: $WHY$([ "$WHOSE" = ours ] || echo ". Nobody can tell whether this folder belongs to this project. If it does not, name the team folder of this project: --team <folder>")"; done
  [ -z "$OPEN_WORK" ] || stopped "These chats hold work that the others do not have yet, and the state tool is about to be replaced:$OPEN_WORK" "In each folder run ./sync.sh <role> \"before the upgrade\", then run this again."
  [ ! -e "$STATE" ] || asked status --porcelain; if [ -e "$STATE" ] && [ -z "$SAID" ] && git show-ref -q --verify refs/remotes/origin/team-state; then
    git -C "$STATE" merge -q --ff-only refs/remotes/origin/team-state >/dev/null 2>&1 || [ "$(git -C "$STATE" rev-list --count HEAD..refs/remotes/origin/team-state)" -eq 0 ] ||
      stopped "The records in $STATE and those on the server went different ways." "Bring them together there: ./sync.sh <role> \"before the upgrade\", then run this again."; fi; fi
case "${KIT_HOST:-}" in ""|local|github|gitlab|other) ;; *) stopped "KIT_HOST is ${KIT_HOST}, and the code host is one of: local, github, gitlab, other." ;; esac
case "${KIT_TRACKER:-}" in ""|issues|none) ;; *) stopped "KIT_TRACKER is ${KIT_TRACKER}, and the tracker is one of: issues, none." ;; esac
case "${KIT_RULES:-}" in /*|*..*|*" "*) stopped "KIT_RULES is ${KIT_RULES}, and the rules file is a path inside the repository, without spaces, that ends in .md." ;;
  ""|*.md) ;; *) stopped "KIT_RULES is ${KIT_RULES}, and the rules file is a path inside the repository that ends in .md." ;; esac
# settle <apply|verify> <settings file, or - for none>: every setting this version needs, in this order: carried over
# from the old state; else worked out from the repository; else the answer given (KIT_HOST, KIT_TRACKER); never a weaker
# default taken silently. Prints one line for each setting with where its value comes from; apply also writes the file.
main_branch() { local M B; M="$( (git symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null || true) | sed 's#^origin/##')"
  if [ -z "$M" ] || [ "$M" = "$DEV" ]; then M=""   # no default on the server: main, then master, then the branch setup started on
    for B in main master "$START"; do [ -n "$M" ] || [ -z "$B" ] || [ "$B" = "$DEV" ] || ! has "$B" || M="$B"; done; fi   # also a branch that is only on the server
  echo "$M"; }
settle() { python3 - "$1" "$2" "$(git config --get remote.origin.url 2>/dev/null || true)" "$DEV" "$(main_branch)" "${KIT_HOST:-}" "${KIT_TRACKER:-}" "${3:-}" "${KIT_RULES:-}" "${KIT_DOCS:-}" "$KIT/team-state" "${KIT_BUILDER:-}" "${KIT_REVIEWER:-}" <<'PY'
import glob, json, os, re, sys
mode, path, remote, dev, main, said_host, said_tracker, issues, said_rules, said_docs = sys.argv[1:11]
sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[11])
from team_doctor import KNOWN   # every setting this version of the tool reads: one list, kept in the tool
try:
    cfg = json.load(open(path)) if path != "-" and os.path.exists(path) else {}
    assert isinstance(cfg, dict)
except Exception:
    sys.exit("STOPPED, nothing was changed. The settings file config.json of your team state cannot be read. Repair it there, then run this again.")
old, lines = dict(cfg), []
# A key that is not in KNOWN is printed, never silently ignored.
# The documents the instruction files name, by what each is for. The setting "docs" gives each its path in this project.
DOCS = {"requirements": "docs/PRD.md", "architecture": "docs/ARCHITECTURE.md", "design": "docs/DESIGN.md", "tasks": "docs/TASKS.md",
        "guide": "docs/GUIDE.md", "readme": "README.md", "changelog": "CHANGELOG.md", "test_plan": "docs/TEST-PLAN.md",
        "infra": "docs/INFRA.md", "runbook": "docs/RUNBOOK.md"}
named = dict((k.strip(), v.strip()) for k, v in (pair.split("=", 1) for pair in said_docs.split(",") if "=" in pair))
if [k for k in named if k not in DOCS] or said_docs.strip() and not named:
    sys.exit(f"STOPPED, nothing was changed. KIT_DOCS is written as name=path,name=path and the names are: {', '.join(DOCS)}.")
def put(key, value, source):
    if key not in old:
        cfg[key] = value
    lines.append(f"  {key} = {json.dumps(cfg[key])}  ({'carried over from your state' if key in old else source})")
local = not remote or remote.startswith(("/", ".", "file:")) or os.path.isdir(remote)
host = "local" if local else next((h for h in ("github", "gitlab") if h in remote.lower()), "other")
put("host", said_host or host, "your answer" if said_host else "no server: the repository has no remote address" if not remote else f"worked out from the remote address: {'a folder on this computer' if local else host}")
if old.get("host") == "local" and not local:   # a protection would stay lost: only the owner's answer settles it
    if not said_host:
        sys.exit("STOPPED, nothing was changed. The code host is recorded as local, but the repository's server has an address, and with local "
                 f"no second account approves a merge. Run this again with KIT_HOST={host} in front (or KIT_HOST=local when no approval is meant).")
    cfg["host"] = said_host
    lines[-1] = f"  host = {json.dumps(said_host)}  (your answer; it was recorded as local)"
used = issues == "yes"
put("tracker", said_tracker or ("issues" if used else "none"), "your answer" if said_tracker else "worked out: task cards name issues" if used else
    "worked out: there is no code host" if cfg["host"] == "local" else "not said, and no task card names an issue; to change it: team.py setting coordinator --key tracker --value issues")
put("merge", {"dev": dev, "main": main or "main", "method": "merge commit"}, "worked out from the branches of the repository" if main else "the main branch was not found, so the name main was recorded; if it has another name, tell the coordinator")
put("profile", "standard", "the default")
# The two accounts: given with KIT_BUILDER and KIT_REVIEWER, when the project is recorded in this run (a new project,
# or an upgrade of one that has no project record yet; otherwise team.py project changes them).
logins = [[x.strip() for x in said.split(",") if x.strip()] if "project" not in old else [] for said in sys.argv[12:14]]
owed = "; the coordinator owes them, and no task starts before" if cfg["host"] != "local" else ""
put("accounts", {"builders": logins[0], "reviewers": logins[1]}, "not named yet" + owed if not any(logins) else "your answer" if all(logins) else
    f"your answer; the {'reviewer' if logins[0] else 'builder'} account is not named yet" + owed)
put("rules", said_rules or "CLAUDE.md", "your answer" if said_rules else "the default; another file: run setup again with KIT_RULES=<file>")
if said_rules and cfg["rules"] != said_rules:
    lines[-1] = f"  rules = {json.dumps(said_rules)}  (your answer; it was recorded as {cfg['rules']})"
    cfg["rules"] = said_rules
docs = {**DOCS, **(old.get("docs") or {}), **named}
# An upgrade from before the setting "docs": the project's required documents say where its documents are. Each is
# found by its file name; one that is not named there goes into the folder of the requirements document.
found = {}
if not named and not old.get("docs") and isinstance(old.get("required_docs"), dict):
    names = dict((os.path.basename(default).lower(), key) for key, default in DOCS.items())
    for doc in sorted((d for d in old["required_docs"] if isinstance(d, str)), key=lambda d: (d.count("/"), d)):   # of two with one name, the one nearer the root
        found.setdefault(names.get(os.path.basename(doc).lower()), doc)
    found.pop(None, None)
    if "requirements" in found:
        folder = os.path.dirname(found["requirements"])
        found.update((key, (folder + "/" if folder else "") + os.path.basename(default)) for key, default in DOCS.items() if key not in found and "/" in default)
    docs.update(found)
FOUND = "worked out from your required documents"
put("docs", docs, "your answer" if named else FOUND if found else "the kit's names; another path: team.py setting coordinator --key docs.requirements --value <path>, then run setup again")
if cfg["docs"] != docs:   # a name this version added, or your answer
    cfg["docs"] = docs
    lines[-1] = f"  docs = {json.dumps(docs)}  ({'your answer' if named else 'completed with the names this version adds'})"
put("required_docs", {docs["readme"]: "release-docs", docs["guide"]: "release-docs", docs["changelog"]: "release-docs", docs["tasks"]: "release-docs",
                      docs["requirements"]: "product-manager", docs["architecture"]: "product-manager"}, "the standard six")
put("business_docs", [docs["readme"], docs["guide"], docs["requirements"]], FOUND if found else "the default")
put("checks", {"quick": {}, "full": {}}, "none yet; until they are named, checks.sh reports not_run")
put("roles", {}, "none yet")
lines += [f"UNKNOWN SETTING {key}: not read by this version" for key in old if key not in KNOWN]
if mode == "values":   # the settings as they will be, for the steps that fill the installed files; nothing is written
    print(json.dumps(cfg))
    sys.exit(0)
print("\n".join(lines))
if mode == "apply" and cfg != old:
    json.dump(cfg, open(path, "w"), indent=2); open(path, "a").write("\n")
PY
}
# The settings as they are recorded now (an empty file when there is no state yet), and whether a task card names an issue.
CFG="$(mktemp "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")"; ISSUES=""
if [ -f "$STATE/config.json" ] && ours; then cp "$STATE/config.json" "$CFG"; grep -lqs '"issue": *"[^"]' "$STATE"/tasks/*.json && ISSUES=yes
else for B in team-state origin/team-state; do [ -s "$CFG" ] || git show "$B:config.json" > "$CFG" 2>/dev/null || true; done
  for B in team-state origin/team-state; do ! git grep -q '"issue": *"[^"]' "$B" -- tasks 2>/dev/null || ISSUES=yes; done; fi
[ -s "$CFG" ] || { rm -f "$CFG"; CFG=-; }
if [ -n "$VERIFY" ]; then echo "Settings this version needs, and where each value comes from (nothing is changed):"
  settle verify "$CFG" "$ISSUES"; R=$?; [ "$CFG" = - ] || rm -f "$CFG"; exit $R; fi
SETTLED="$(mktemp "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")"; settle values "$CFG" "$ISSUES" > "$SETTLED" || exit 1
[ "$CFG" = - ] || rm -f "$CFG"
settled() { python3 -c 'import functools, json, sys; print(functools.reduce(lambda v, k: v[k], sys.argv[2].split("."), json.load(open(sys.argv[1]))))' "$SETTLED" "$1"; }
RULES="$(settled rules)"; RULES_KEPT=""
if ! has team-state && ! unfinished && ! git rev-parse -q --verify HEAD >/dev/null 2>&1; then
  case "$(git worktree add -h 2>&1 || true)" in *--orphan*) ;; *)   # git older than 2.42 cannot start an empty branch in an empty repository
    stopped "This repository has no commit yet and this git is older than 2.42." "Make a first commit, then run this again." ;; esac; fi

# 2. Tests. They run in the kit's own folder and in temporary folders, so a failure also leaves the repository as it was.
copy_tool() { local F; for F in "$KIT"/team-state/* "$KIT"/team-state/.gitattributes "$KIT"/team-state/.gitignore; do [ ! -f "$F" ] || cp -p "$F" "$STATE"/; done
              echo "$V" > "$STATE/VERSION"; }
# suite <what it shows> <words of its last line> <command>...: run it, print each stage or a count while it runs, and stop the install when it fails.
# A case that this computer was too busy for (BUSY) is no fault of the kit: it is said, and the install goes on.
# Only the test of whole projects may stop at such a case, for each step needs the one before it. A suite that counts its cases always comes to its last line; one that does not has broken off, busy or not.
suite() { local WHAT="$1" LAST="$2" LOG R=0 T0=$SECONDS; shift 2; LOG="$(mktemp "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX")"; echo "  $WHAT"
  { "$@" 2>&1 || echo "ended with a fault"; } | tee "$LOG" | awk '/^stage: /{sub(/^stage: /, ""); print "    " $0; fflush()} /^(ok|FAIL|BUSY) /{n++; if (n % 100 == 0) {print "    " n " cases"; fflush()}}'
  tail -1 "$LOG" | grep -q "$LAST" || if grep '^FAIL\|^BAD\|FAILED' "$LOG"; then R=1; elif [ "$LAST" != "^E2E PASSED" ] || ! grep -q '^BUSY' "$LOG"; then tail -5 "$LOG"; R=1; fi
  [ $R = 1 ] || { echo "    ok, $((SECONDS - T0)) seconds"; ! awk '/^BUSY /{print; n = 3; next} /^(ok|FAIL|stage:|[0-9]+ cases)/{n = 0} n > 0 {print "      " $0; n--}' "$LOG" | grep . || echo "    The cases named BUSY could not be judged, because this computer has too much else to do. No fault was found, and the install goes on."; }; rm -f "$LOG"
  [ $R = 0 ] || { echo "The kit does not work on this computer as it is. Nothing was changed. Send the lines above to whoever maintains the kit."; exit 1; }; }
guarded() { local OUT; for OUT in 'git push --force origin main:2' 'git status:0'; do ( cd "$KIT/dev" && printf '{"tool_name": "Bash", "tool_input": {"command": "%s"}}' "${OUT%:*}" | TEAM_ROLE=builder-1 TEAM_STATE_DIR="$KIT/team-state" CLAUDE_PROJECT_DIR="$PWD" .claude/hooks/guard.sh >/dev/null 2>&1; [ $? = "${OUT##*:}" ] ) || { echo "FAIL  the guard on: ${OUT%:*}"; return 1; }; done; echo "the guard answers"; }
# disk <MB> <files>: the proof works in the temporary folder, and its folders go as it goes on. A full disk would look like a fault of the kit, so it is asked first. A disk can
# have room and take no more files; one that counts none (0 in all) has no such end.
disk() { local FREE LEFT; LEFT="$(python3 -c 'import os, sys; s = os.statvfs(sys.argv[1]); print(s.f_favail if s.f_files else "")' "${TMPDIR:-/tmp}")" || LEFT=""
  [ "${LEFT:-$2}" -ge "$2" ] || stopped "The check of this computer writes up to $2 files in the temporary folder ${TMPDIR:-/tmp}, and there is a place for $LEFT more." "$ROOM"
  FREE="$(df -Pk "${TMPDIR:-/tmp}" 2>/dev/null | awk 'NR == 2 { print int($4 / 1024) }')"; [ "${FREE:-$1}" -ge "$1" ] || stopped "The check of this computer needs up to $1 MB in the temporary folder ${TMPDIR:-/tmp}, and $FREE MB are free there." "$ROOM"; }
tested() { local T="$KIT/team-state" H="$KIT/dev/.claude/hooks"; export PYTHONDONTWRITEBYTECODE=1
  if [ -n "$FULL_TESTS" ]; then local MOST; MOST="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"; [ "$MOST" -le 8 ] 2>/dev/null || MOST=8   # as many parts at once as there are processors, up to 700 MB each
    disk $((1000 + MOST * 1000)) $((20000 + MOST * 20000)); echo "Running the long tests of the kit on this computer (about half an hour, and much longer beside other work). Nothing is changed before they pass."
    suite "1 of 4: the state tool, about 700 cases" "cases, 0 failed" "$T/selftest.sh"
    suite "2 of 4: the way of a task, about 1,800 cases" "cases, 0 failed" "$T/attack.sh"
    suite "3 of 4: the hooks, about 400 cases" "cases, 0 failed" "$H/test-hooks.sh" "$T"
    suite "4 of 4: whole small projects from the first card to the end" "^E2E PASSED" "$T/e2e.sh"
  else disk 200 10000; echo "Checking that this computer can run the kit (about a minute). Nothing is changed before it passes. The long tests: --full-tests"
    suite "1 of 3: every instruction names files and commands that exist" "0 wrong" instructions
    suite "2 of 3: the guard hook" "the guard answers" guarded
    suite "3 of 3: one task from the first card to Done, by six roles in folders of their own" "^E2E PASSED" "$T/e2e.sh" local
  fi; unset PYTHONDONTWRITEBYTECODE; }
instructions() { local OUT; OUT="$("$KIT/dev/.claude/hooks/check-skills.sh" --kit 2>&1)" || { echo "$OUT" | grep '^FAIL' || echo "FAIL  the check of the skill files could not run: $OUT"; return 1; }
  python3 "$KIT/dev/.claude/hooks/check-commands.py" "$KIT/team-state" "$KIT/dev/CLAUDE.md" "$KIT"/dev/.claude/skills/*/*.md; }
tested

# 3. Changes start here.
# The first change is the move to the development branch. When git refuses it, nothing was changed.
moved() { "$@" || stopped "Git could not move to the branch $DEV; its own message is above." "Most often you have changes that are not committed: commit them or put them aside, then run this again."; }
if git show-ref -q --verify "refs/heads/$DEV"; then [ "$START" = "$DEV" ] || moved git checkout -q "$DEV" --
elif has "$DEV"; then moved git checkout -q -b "$DEV" --track "origin/$DEV"
else moved git checkout -q -b "$DEV"; echo "Created the branch $DEV."; fi
# join_settings <yours> <the kit's>: the kit's rules and hooks are added to your settings file; your lines stay.
join_settings() { python3 - "$1" "$2" <<'PY'
import json, sys
mine, kit = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
# A hook the kit installed, in this or any earlier version, runs a file under .claude/hooks/: such an entry is taken
# out before the kit's own entries go in, so an upgrade leaves one entry for each event and never a second one.
# Your own script in that folder stays: it has another name than every kit hook, exists, and does not load the kit's lib.sh.
import os, re
def ours(hook):
    found = re.search(r"\.claude/hooks/([\w.-]+)", str(hook.get("command", ""))) if isinstance(hook, dict) else None
    if not found:
        return False
    path = os.path.join(".claude", "hooks", found.group(1))
    if found.group(1) in kit_files or not os.path.isfile(path):
        return True
    return bool(re.search(r"lib\.sh|team\.py|team-state", open(path, errors="replace").read()))
kit_files = set(os.listdir(os.path.join(os.path.dirname(sys.argv[2]), "hooks")))
now = {h.get("command") for entries in kit.get("hooks", {}).values() for e in entries for h in e.get("hooks", [])}
for event, entries in list(mine.get("hooks", {}).items()) if isinstance(mine.get("hooks"), dict) else []:
    kept = []
    for entry in entries if isinstance(entries, list) else []:
        hooks = entry.get("hooks", []) if isinstance(entry, dict) else []
        for gone in [h for h in hooks if ours(h) and h.get("command") not in now]:
            print(f"removed the {event} hook of an earlier kit version: {gone.get('command')}")
        if any(ours(h) and h.get("command") in now for h in hooks) and entry not in kit.get("hooks", {}).get(event, []):
            print(f"replaced the {event} hook entry of an earlier kit version, which had the same command and other fields")
        if not any(ours(h) for h in hooks):
            kept.append(entry)
        elif any(not ours(h) for h in hooks):
            kept.append({**entry, "hooks": [h for h in hooks if not ours(h)]})
    mine["hooks"][event] = kept
    if not kept and event not in kit.get("hooks", {}):
        del mine["hooks"][event]
rules = mine.get("permissions") if isinstance(mine.get("permissions"), dict) else {}
for line in [x for x in rules.get("allow") or [] if re.fullmatch(r"Bash\(git -C \.\./state reset .*--hard origin/team-state\)", str(x))]:
    rules["allow"].remove(line)   # a permission of an earlier kit: the save brings the copies together now, and nobody resets the state folder
    print(f"removed the permission of an earlier kit version: {line}")
def join(a, b):
    """The kit's settings added to yours: lists are joined without repeats, yours win on a single value."""
    for key, value in b.items():
        if key not in a:
            a[key] = value
        elif isinstance(value, dict) and isinstance(a[key], dict):
            join(a[key], value)
        elif isinstance(value, list) and isinstance(a[key], list):
            a[key] += [x for x in value if x not in a[key]]
    return a
json.dump(join(mine, kit), open(sys.argv[1], "w"), indent=2); open(sys.argv[1], "a").write("\n")
PY
}
ask() { local var="$1" text="$2" cur; cur="$(eval "printf '%s' \"\${$var:-}\"")"
        if [ -z "$cur" ] && [ -t 0 ]; then read -r -p "$text: " cur || true; fi; eval "$var=\"\$cur\""; }
# fill_kit <project name>: a copy of the kit's files in which every placeholder is filled: <PROJECT>, <DEV>, <RULES>
# (the rules file) and <DOC_...> (the path of each document, from the setting "docs"). The hooks are code that reads
# the branch names from the settings; they hold no placeholder. Then each role's own rules are put into its skill:
# the text of .claude/skills/<role>/PROJECT.md, which the kit never replaces, goes under "Project additions". On the
# first upgrade the text found under that heading in the installed skill is moved into that file.
fill_kit() { KITF="$(made)"; cp -Rp "$KIT/dev/." "$KITF/"; python3 - "$KITF" "$1" "$DEV" "$SETTLED" <<'PY'
import glob, json, os, re, sys
root, name, dev = sys.argv[1:4]
cfg = json.load(open(sys.argv[4]))
marks = {"<PROJECT>": name, "<DEV>": dev, "<RULES>": cfg["rules"]}
marks.update({"<DOC_%s>" % key.upper(): path for key, path in cfg["docs"].items()})
# What was filled in is kept beside the files: team.py doctor says when the settings name another path since.
local = cfg.get("host") == "local"
json.dump({"rules": cfg["rules"], "docs": cfg["docs"], "dev": dev, "host": cfg.get("host", "")}, open(os.path.join(root, ".claude", "kit-filled.json"), "w"), indent=2, sort_keys=True)
# Without a code host there is no pull request and no issue, so the installed texts do not name one: what stands between
# the marks "unless local" is left out, the options that name a pull request go, and the words become "task branch".
ONLY = re.compile(r"<!-- unless local -->(.*?)<!-- /unless local -->", re.S)
LOCAL = re.compile(r"<!-- only local -->(.*?)<!-- /only local -->", re.S)   # the other way round: said only without a code host
WORDS = [(r"--ref pr=(<[^<>]*>|\S+) ", ""), (r" ?--ref pr=(<[^<>]*>|\S+)", ""), (r"\b(pull request:?) (<number>|N\b)", r"\1 <name>"), (r" ?--pr (<[^<>]*>|N\b)", ""), (r"\b([Dd])ocuments pull requests\b", r"\1ocuments branches"),
         (r"\b([Dd])ocuments pull request\b", r"\1ocuments branch"), (r"\b(Pull request:?) (<number>|N\b)", r"\1 <name>"), (r"\bPull request(?=s?\b)", "Task branch"), (r"\bpull request(?=s?\b)", "task branch"),
         (r"\b([Tt])ask branchs\b", r"\1ask branches")]
def for_host(text):
    if not local:
        return LOCAL.sub("", ONLY.sub(r"\1", text))
    text = LOCAL.sub(r"\1", ONLY.sub("", text))
    for old, new in WORDS:
        text = re.sub(old, new, text)
    return text
for folder, _, files in os.walk(root):
    for f in files:
        path = os.path.join(folder, f)
        if f.endswith(".md"):
            text = open(path, encoding="utf-8").read()
            new = for_host(text)
            for mark, value in marks.items():
                new = new.replace(mark, value)
            if new != text:
                open(path, "w", encoding="utf-8").write(new)
HEAD = "## Project additions\n\n"
GONE = [(re.compile(r"(?i)\baccept(ance)? step\b|\byou accept (the|a|each|every) (task|work|card)\b"), "a step in which a role accepts the work, and there is none: the reviewer's PASS on one commit is the acceptance"),
        (re.compile(r"--verified\b"), "the option --verified, which is gone: each chat's session start records its model")]
for new in sorted(glob.glob(root + "/.claude/skills/*/SKILL.md")):
    role = os.path.basename(os.path.dirname(new))
    mine, keep = f".claude/skills/{role}/SKILL.md", f".claude/skills/{role}/PROJECT.md"
    text = open(new, encoding="utf-8").read()
    if HEAD not in text:
        continue
    if not os.path.exists(keep) and os.path.exists(mine):
        old = open(mine, encoding="utf-8").read()
        own = old.split(HEAD, 1)[1] if HEAD in old else ""
        if own.strip() and own.strip() != "None yet." and not re.fullmatch(r"<[^<>\n]*>", own.strip()):   # not the kit's own line
            open(keep, "w", encoding="utf-8").write(own)
            print(f"moved the project additions of {role} into {keep}, which the kit never replaces")
    if os.path.exists(keep):   # what an earlier version did and this one does not: a line of the project that still says it sends two readers two ways
        for n, line in enumerate(open(keep, encoding="utf-8").read().splitlines(), 1):
            for old, now in GONE:
                if old.search(line):
                    print(f"OLD RULE {keep}:{n} speaks of {now}. Take the line out, or change it: {line.strip()[:120]}")
    if os.path.exists(keep) and open(keep, encoding="utf-8").read().strip():
        open(new, "w", encoding="utf-8").write(text.split(HEAD, 1)[0] + HEAD + open(keep, encoding="utf-8").read())
PY
}
# put_rules: the kit's team rules go into the rules file. A file that is still the kit's own text of the last install
# is replaced. Your own file is kept: the new rules are put beside it, and an upgrade shows what changed in the kit's
# rules, so that you merge only that. .claude/kit-rules.md always holds the kit's rules as they were installed last.
put_rules() { local NEW="$KITF/CLAUDE.md" LAST=.claude/kit-rules.md BESIDE=.claude/kit-rules.md OLD D
  [ "$RULES" != CLAUDE.md ] || BESIDE="CLAUDE.kit-$V.md"
  mkdir -p .claude "$(dirname "$RULES")"
  if [ ! -e "$RULES" ]; then cp -p "$NEW" "$RULES"; echo "added $RULES"
  elif cmp -s "$RULES" "$NEW"; then :   # the same file already: nothing to merge
  elif [ -e "$LAST" ] && cmp -s "$RULES" "$LAST"; then cp -p "$NEW" "$RULES"; echo "replaced $RULES (it still was the kit's own text)"
  elif [ "$MODE" = upgrade ] && [ ! -e "$LAST" ] && grep -qs " $(python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$RULES") dev/CLAUDE.md\$" "$KIT/team-state/CHECKSUMS"; then
    mkdir -p .claude/kit-backup; cp -p "$RULES" ".claude/kit-backup/$(basename "$RULES")"; cp -p "$NEW" "$RULES"   # kit 2.0 kept no copy of its rules: the checksum says the file is still the kit's
    echo "replaced $RULES (it still was the rules file of the earlier kit version, with no line of yours; that file: .claude/kit-backup/$(basename "$RULES"))"
  else RULES_KEPT="$BESIDE"; [ "$BESIDE" = "$LAST" ] || cp -p "$NEW" "$BESIDE"
    echo "KEPT your $RULES. The kit's rules are in $BESIDE: the agents follow them only once they are in $RULES"
    if [ "$MODE" = upgrade ]; then OLD="$RULES"; [ ! -e "$LAST" ] || OLD="$LAST"; D=".claude/kit-backup/rules-$V.diff"
      mkdir -p .claude/kit-backup; diff -u "$OLD" "$NEW" > "$D" || true
      if [ -s "$D" ]; then   # empty: the kit's rules are the ones of the last install, nothing new to merge
      echo "What this version changes in the kit's rules, against $( [ "$OLD" = "$LAST" ] && echo "the kit's rules of your last install" || echo "your $RULES" ) (- old, + new; all of it: $D):"
      grep '^[-+]' "$D" | grep -v -e '^+++ ' -e '^--- ' | python3 "$KIT/team-state/team_short.py" 160 | sed -n '1,30s/^/    /p'
      [ "$(grep -c '^[-+]' "$D")" -le 32 ] || echo "    ... and more: see $D"; fi; fi
  fi
  cp -p "$NEW" "$LAST"; }
# record_settings: the settings this version needs, each carried over, worked out or asked for (see settle).
record_settings() { local ISSUES=""; grep -lqs '"issue": *"[^"]' "$STATE"/tasks/*.json && ISSUES=yes
  if [ -z "${KIT_TRACKER:-}" ] && [ -z "$ISSUES" ] && [ -t 0 ] && ! grep -qs '"tracker"' "$STATE/config.json" && { case "${KIT_HOST:-}" in local) false ;; "") case "$(git config --get remote.origin.url)" in ""|/*|.*|file:*) false ;; esac ;; esac; }; then   # a folder on this computer is no code host
    ask KIT_TRACKER "Does each task have an issue on the code host? (issues/none)"
    case "$KIT_TRACKER" in issues|none|"") ;; *) echo "  Not one of issues, none: recorded as none."; KIT_TRACKER=none ;; esac; fi
  settle apply "$STATE/config.json" "$ISSUES" > "$STATE/.settle.log" || { cat "$STATE/.settle.log"; rm -f "$STATE/.settle.log"; exit 1; }
  if grep -v "carried over" "$STATE/.settle.log" | grep -q .; then echo "Settings recorded (team.py setting or team.py project changes one):"; grep -v "carried over" "$STATE/.settle.log"; fi
  rm -f "$STATE/.settle.log"; }
# old_tool: runs before the new tool is copied over an installed one. A tool file that the project changed (it differs
# from the file of its version, by the checksums the kit ships for each version) is named and kept in
# archive/tool-<version>/ on the state branch. A tool file of an older version that this version no longer has is removed.
old_tool() { python3 - "$STATE" "$KIT/team-state" "$V" <<'PY'
import hashlib, os, re, shutil, sys
state, kit, new = sys.argv[1:4]
sums = {}
if os.path.isfile(kit + "/CHECKSUMS"):
    for line in open(kit + "/CHECKSUMS"):
        if len(line.split()) == 3:
            version, digest, name = line.split()
            sums.setdefault(version, {})[name] = digest
digest = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
here = {f: digest(os.path.join(state, f)) for f in os.listdir(state) if os.path.isfile(os.path.join(state, f))}
old = open(state + "/VERSION").read().strip() if os.path.isfile(state + "/VERSION") else ""
if old not in sums and sums and not old:   # no version recorded (kit 2.0 wrote none): the version most of the files are of
    best = max(sums, key=lambda v: sum(here.get(f) == d for f, d in sums[v].items()))
    old = best if sum(here.get(f) == d for f, d in sums[best].items()) * 2 > len(sums[best]) else old
known = sums.get(old, {})
keep = os.path.join(state, "archive", "tool-" + (old or "unknown"))
def archive(name):
    os.makedirs(keep, exist_ok=True); shutil.copy2(os.path.join(state, name), os.path.join(keep, name))
changed = sorted(f for f, d in known.items() if f in here and here[f] != d and here[f] != sums.get(new, {}).get(f))
for name in changed:
    archive(name)
    print(f"CHANGED by your project: the tool file {name} is not the one of version {old}. Yours is kept in archive/tool-{old}/{name} on the state branch; put your change into the new file if it is still needed.")
now = set(os.listdir(kit))
older = {f for v, files in sums.items() for f in files}
for name in sorted(here):
    tool = name in older or re.fullmatch(r"(team_\w+|import_\w+)\.py", name)
    if tool and name not in now and name != "VERSION":
        if name not in changed and name not in known:   # of no version the kit knows: kept, because nothing says it is the kit's
            archive(name)
        os.remove(os.path.join(state, name))
        print(f"removed {name}: a tool file of an older version that version {new} no longer has" + ("" if name in known and name not in changed else f" (kept in archive/tool-{old or 'unknown'}/)"))
PY
}
recorded_name() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("project", {}).get("name", ""))' "$STATE/config.json" 2>/dev/null || true; }
if has team-state; then MODE=upgrade
  if [ ! -d "$STATE" ]; then git worktree remove "$STATE" 2>/dev/null || true   # its folder is gone: git forgets this one and no other
    if git show-ref -q --verify refs/heads/team-state; then git worktree add -q "$STATE" team-state
    else git worktree add -q -B team-state "$STATE" origin/team-state; fi; fi
  asked status --porcelain; [ -z "$SAID" ] || { echo "$STATE has unsaved records. Save them there (./sync.sh <role> \"<note>\", or git add -A && git commit -m records), then run this again."; exit 1; }
  if ls "$STATE"/status/*.md >/dev/null 2>&1; then
    echo "This team-state holds text records of a kit older than 2.0; version $V cannot read them."
    echo "Move them into a folder named archive on that branch, commit, run this again, then re-create the task cards."; exit 1; fi
  keep_before
  old_tool
  copy_tool
  record_settings
  ( cd "$STATE" && git ls-files -z -c -i --exclude-standard | xargs -0 git rm -q --cached --ignore-unmatch -- BOARD.md >/dev/null 2>&1   # what belongs to one computer (.gitignore) is no longer saved
    python3 team.py board >/dev/null && git add -A && { git diff --cached --quiet || git commit -qm "Team state tool: version $V"; } )
  echo "State tool upgraded in $STATE (committed, not pushed). Records kept."
  NAME="$(recorded_name)"; grep -q '"project"' "$STATE/config.json" || ask KIT_NAME "Project name"
  NAME="${NAME:-${KIT_NAME:-}}"; [ -n "$NAME" ] || { NAME="$(basename "$REPO")"; NAME_GUESSED=1; }
  fill_kit "$NAME"
  mkdir -p .claude/kit-backup
  ( cd "$KITF" && find .claude -type f ) | while read -r F; do
    if [ "$F" = .claude/settings.json ] && [ -e "$F" ]; then   # your own rules and hooks stay; the kit's are joined in
      if ! cmp -s "$F" "$KITF/$F"; then mkdir -p .claude/kit-backup/.claude; cp -p "$F" "$F.new"; join_settings "$F.new" "$KITF/$F"
        if cmp -s "$F" "$F.new"; then rm -f "$F.new"   # nothing to join: the file, and your copy of it from before the kit, stay as they are
        else cp -p "$F" ".claude/kit-backup/$F"; mv "$F.new" "$F"; echo "joined the kit's rules and hooks into your $F (your lines are kept; your file before: .claude/kit-backup/$F)"; fi; fi
      continue
    elif [ -e "$F" ] && ! cmp -s "$F" "$KITF/$F"; then mkdir -p ".claude/kit-backup/$(dirname "$F")"; cp -p "$F" ".claude/kit-backup/$F"; echo "replaced $F"
    elif [ ! -e "$F" ]; then echo "added $F"; fi
    mkdir -p "$(dirname "$F")"; cp -p "$KITF/$F" "$F"
  done
  put_rules
else MODE=install
  echo; echo "The project (press Enter to leave one open; the coordinator will then ask you for it):"
  ask KIT_NAME "Project name"; NAME="${KIT_NAME:-}"; [ -n "$NAME" ] || { NAME="$(basename "$REPO")"; NAME_GUESSED=1; }
  fill_kit "$NAME"
  ( cd "$KITF" && find . -type f ) | while read -r F; do
    if [ "$F" = ./CLAUDE.md ] || { [ -e "$F" ] && cmp -s "$F" "$KITF/$F"; }; then continue   # the rules: below. Or already there, from an earlier run
    elif [ "$F" = ./.claude/settings.json ] && [ -e "$F" ]; then
      [ -e "$F.before-kit" ] || cp -p "$F" "$F.before-kit"; join_settings "$F" "$KITF/$F"
      echo "JOINED the kit's rules and hooks into your $F (your file before: $F.before-kit)"
    elif [ -e "$F" ]; then cp -p "$KITF/$F" "$F.kit-$V"; echo "KEPT your existing $F (the kit's version is beside it: $F.kit-$V; merge by hand)"
    else mkdir -p "$(dirname "$F")"; cp -p "$KITF/$F" "$F"; echo "added $F"; fi
  done | awk '/^added /{n++; next} {print} END {if (n) print "added " n " files of the kit under .claude/"}'
  put_rules
  if unfinished; then echo "Continuing the install that stopped earlier, in $STATE."
  elif ! git worktree add -q --orphan -b team-state "$STATE" 2>/dev/null; then   # git older than 2.42
    git worktree add -q --detach "$STATE" && ( cd "$STATE" && git checkout -q --orphan team-state && { git rm -rfq . 2>/dev/null || true; } )
  fi
  copy_tool
  record_settings
  ( cd "$STATE" && git add -A && git commit -qm "Team state: start" )
  echo "Created the branch team-state in $STATE."
fi
DOC_NAMES="$(settled docs.requirements) $(settled docs.architecture) $(settled docs.tasks)"
clean "$KITF" "$SETTLED"; mkdir -p .claude; echo "$V" > .claude/kit-version
# The scheduler: on in a new install (the tool makes the routine moves), as before after an upgrade until the owner turns it on.
( cd "$STATE" && if [ "$MODE" = install ]; then python3 team.py setting coordinator --key schedule --value auto >/dev/null
    python3 team.py setting coordinator --key readiness.hold --value yes >/dev/null   # a new project: the plan, the first task and a merge wait for what team.py ready lists. An upgrade shows the list and holds nothing
    for PAIR in work.ahead=yes proof=risk owner.typed=must agents.definition=must; do python3 team.py setting coordinator --key "${PAIR%%=*}" --value "${PAIR#*=}" >/dev/null; done   # joined and documented while it is reviewed; a planted fault for each point at risk; a yes to money, to a permission or to the main branch typed by the owner; an agent with all twelve parts of the definition. An upgrade leaves them off
  elif ! grep -q '"schedule"' config.json; then python3 team.py setting coordinator --key schedule --value coordinator >/dev/null
    echo "The scheduler is off, as before the upgrade: the coordinator makes every routine move. To let the tool make them:"
    echo "  python3 ../state/team.py setting coordinator --key schedule --value auto   (said in the coordinator's chat; team.py plan --next shows what it would start)"; fi
  # Where every card is now is recorded once (the baseline): from here on a card changed by hand is found, also a card of an earlier version.
  if [ "$MODE" = install ]; then python3 team.py baseline coordinator >/dev/null; else python3 team.py baseline coordinator; fi
  git add -A; git diff --cached --quiet || git commit -qm "Schedule setting and baseline recorded at setup"
  git rev-parse -q --verify HEAD > "$(git rev-parse --git-path team-saved)" 2>/dev/null || true )   # without a server, the save check compares with this commit
if [ "$MODE" = install ] || ! grep -q '"project"' "$STATE/config.json"; then
  [ "$MODE" = install ] || { echo; echo "The project (press Enter to leave one open; the coordinator will then ask you for it):"; }
  ask KIT_NAME "Project name"; ask KIT_GOAL "The goal in one sentence"; ask KIT_DONE "Done when (who sees what)"
  ask KIT_DETAILS "File with the project details (PRD or description)"; ask KIT_PLAN "The task list, if you have one: a file (CSV, a markdown table, JSON, YAML) or a folder with one file for each task"
  ask KIT_MAIN_AFTER "Finished work goes to main after every task, or at release? (task/release)"
  ask KIT_BUILDER "Account that writes the code on the code host"; ask KIT_REVIEWER "Second account, which approves the merges"
  # full <file or folder>: its full path, seen from where you typed the command, then from the repository. Empty when there is none.
  full() { local D; for D in "$CALLED_FROM" "$REPO"; do ( cd "$D" && cd "$(dirname "$1")" 2>/dev/null && [ -e "$(basename "$1")" ] && echo "$(pwd)/$(basename "$1")" ) && return 0; done; return 0; }
  DETAILS=""; [ -z "$KIT_DETAILS" ] || { DETAILS="$(full "$KIT_DETAILS")"; [ -f "$DETAILS" ] || { DETAILS=""; echo "  NOT RECORDED: there is no file $KIT_DETAILS. Your other answers are kept. The coordinator will ask you for the file."; }; }
  PLAN=""; [ -z "$KIT_PLAN" ] || { PLAN="$(full "$KIT_PLAN")"; [ -n "$PLAN" ] || echo "  NOT IMPORTED: there is no file $KIT_PLAN. Import it later: python3 $(typed "$STATE/import_plan.py") coordinator <file or folder>"; }
  ( cd "$STATE" && set -- project coordinator "--name=$KIT_NAME" "--goal=$KIT_GOAL" "--done-when=$KIT_DONE"
    [ -z "$DETAILS" ] || set -- "$@" "--details=$DETAILS"
    [ -z "$KIT_BUILDER" ] || set -- "$@" "--builders=$KIT_BUILDER"; [ -z "$KIT_REVIEWER" ] || set -- "$@" "--reviewers=$KIT_REVIEWER"
    python3 team.py status coordinator --doing "setting up the project" --next "record what is missing, then create the plan" >/dev/null
    python3 team.py "$@" | sed 's/^/  /' || true   # blanks are listed and owed to the coordinator; they do not stop the install
    case "$KIT_MAIN_AFTER" in task|release) python3 team.py setting coordinator --key main_after --value "$KIT_MAIN_AFTER" | sed 's/^/  /' ;; esac
    if [ -n "$PLAN" ]; then R=0
      python3 import_plan.py coordinator "$PLAN" > .import.log 2>&1 || R=$?
      tail -15 .import.log | sed 's/^/  /'; rm -f .import.log
      case $R in 0) echo "  Your task list was imported." ;;
        3) echo "  Your task list was imported. The lines marked NOT MAPPED name what the product manager still has to add; you need do nothing now." ;;
        *) echo "  The task list was not imported; see the lines above." ;; esac; fi
    python3 team.py board >/dev/null; git add -A; git diff --cached --quiet || git commit -qm "Project recorded at setup" )
fi
# A team that the owner stopped in words alone counts as a team that hangs: nobody recorded the stop. So an upgrade asks once, and writes it down.
if [ "$MODE" = upgrade ] && ! grep -q '"paused"' "$STATE/config.json"; then
  ask KIT_PAUSED "Is the team stopped now? Type your words, for example: it rests until I say go on. Or press Enter when it works on"
  case "$KIT_PAUSED" in [Nn]|[Nn]o|NO|[Nn]o.) KIT_PAUSED="" ;; [Yy]|[Yy]es|YES|[Yy]es.) KIT_PAUSED="Yes, the team is stopped now" ;; esac   # an answer to the question, and no words of a stop
  ( cd "$STATE" && if [ -n "$KIT_PAUSED" ]; then python3 team.py pause coordinator --owner-said "$KIT_PAUSED"; git add -A; git commit -qm "The owner's pause recorded at setup"
    else echo "The team counts as working. If it is stopped, record that, or every chat that rests counts as one that hangs:"; echo "  python3 ../state/team.py pause coordinator --owner-said \"<your words>\"   (in the coordinator's chat, or KIT_PAUSED=\"<your words>\" in front of this command)"; fi )
fi
# Where the heavy tests run is asked once, at the first setup or the first upgrade to a version that knows the answer; an answer is kept, also the usual one.
if ! ( cd "$STATE" && [ -n "$(python3 team.py setting --get checks.where 2>/dev/null)" ] ); then
  [ -n "${KIT_WHERE:-}" ] || [ ! -t 0 ] || printf '%s\n' "Where shall the heavy tests run?" "  1. On this computer (works without anything else)" "  2. On a CI machine in the cloud" "  3. On the CI machine, and on this computer when the machine does not answer"
  ask KIT_WHERE "1, 2 or 3. Or press Enter for 1"
  WAY=""; case "${KIT_WHERE:-}" in "") [ ! -t 0 ] || WAY=local ;; 1|local) WAY=local ;; 2|ci) WAY=ci ;; 3|ci-then-local) WAY=ci-then-local ;; *) echo "  NOT RECORDED: '$KIT_WHERE' is none of 1, 2 and 3. The heavy tests run on this computer." ;; esac
  if [ "$WAY" = ci ] || [ "$WAY" = ci-then-local ]; then
    ask KIT_CI_REPOSITORY "The repository on GitHub, as owner/name"; ask KIT_CI_WORKFLOW "The workflow file that runs the tests there, for example heavy.yml"; ask KIT_CI_LABEL "The label of the machine, for example ubuntu-24.04 or the word you gave your own"
    ask KIT_CI_MONTH "The most money for it in one month, as a number. 0 or Enter: no ceiling"; case "${KIT_CI_MONTH:-0}" in 0|"") ;; *) ask KIT_CI_MINUTE "What one minute of that machine costs, for example 0.008" ;; esac
  fi
  if [ -n "$WAY" ]; then ( cd "$STATE"; set -- --where "$WAY"
    [ "$WAY" = local ] || set -- "$@" --repository "$KIT_CI_REPOSITORY" --workflow "$KIT_CI_WORKFLOW" --label "$KIT_CI_LABEL" --month-most "${KIT_CI_MONTH:-0}" --per-minute "${KIT_CI_MINUTE:-0}"
    python3 team.py ci coordinator "$@" 2>&1 | sed 's/^/  /' || true
    if [ -z "$(python3 team.py setting --get checks.where 2>/dev/null)" ]; then echo "  NOT RECORDED, so the heavy tests run on this computer. The coordinator can set it later: team.py ci coordinator --where ci ..."; fi
    git add -A; git diff --cached --quiet || git commit -qm "Where the heavy tests run, asked at setup" ); fi
fi
( cd "$STATE" && git rev-parse -q --verify HEAD > "$(git rev-parse --git-path team-saved)" 2>/dev/null || true )   # what setup itself wrote is saved
# What a person does now stands on the screen. Everything else (blanks that the coordinator fills in, how the parts work) goes into a file.
HOST="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("host") or "")' "$STATE/config.json")"; SERVER="$(git config --get remote.origin.url || true)"
mkdir -p "$STATE/kit-guide"; for F in GUIDE.md UPGRADE.md README.md; do [ ! -f "$KIT/$F" ] || cp "$KIT/$F" "$STATE/kit-guide/$F"; done   # to read later: the kit itself may lie in a folder that goes
if [ -n "${KIT_CODEX_DIR:-}" ]; then
  if [ "$MODE" = upgrade ] && [ -f "$KEPT/state" ]; then
    python3 "$KIT_CODEX_DIR/install.py" "$REPO" --rules "$RULES" --snapshot "$KEPT/codex"
  else python3 "$KIT_CODEX_DIR/install.py" "$REPO" --rules "$RULES"; fi
  cp "$KIT_CODEX_DIR/README.md" "$STATE/.install.txt"
else
usual() { ( cd "$STATE" && python3 -B -c 'import sys, team_roles; print(team_roles.usual_model(sys.argv[1]))' "$1" ); }
{
echo; echo "Still to fill in. The agents cannot follow a blank; the coordinator chat can fill these in with you:"
for D in $DOC_NAMES; do [ -e "$D" ] || echo "  $D does not exist yet"; done
# A document for people must read as plain business language before it can be recorded as updated: say now what each lacks.
python3 -c 'import json, sys; print("\n".join(json.load(open(sys.argv[1])).get("business_docs") or []))' "$STATE/config.json" 2>/dev/null | while IFS= read -r D; do
  [ -f "$D" ] || continue; FOUND="$(python3 "$STATE/team.py" plain "$D" 2>/dev/null | grep '^PLAIN ' | sed -n 1p || true)"
  [ -z "$FOUND" ] || echo "  $D is a document for people and does not read as plain business language yet: ${FOUND#PLAIN } (all findings: python3 ../state/team.py plain $D). Until it does, its record as updated is refused"
done
python3 - "$STATE/config.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
if c.get("host") != "local" and not c.get("accounts", {}).get("reviewers"):
    print("  config.json: name the two accounts (accounts.builders, accounts.reviewers). A merge is approved by the reviewer's account, never the author's")
if not c.get("checks", {}).get("full"):
    print("  name your check commands: team.py setting coordinator --key checks.full.tests --value \"<command>\"; until then checks.sh reports not_run")
if not c.get("checks", {}).get("journeys"):
    print("  name the ways of a user through the product (checks.journeys), each with the files that can break it and the command that walks it: the coordinator asks for them when the plan is made")
PY
[ -z "$OWN_PLACE" ] || echo "  The records are in $STATE, not in ../state. Put TEAM_STATE_DIR=$(typed "$STATE") in front of this installer and of a chat you open in this very folder. A role's own folder (--role) has its own records: start its chat without the variable"
[ "$DEV" = dev ] || echo "  Your development branch is $DEV: the installed files name it, and the hooks read it from the settings."
cat <<MSG

How the parts work together:
1. The blanks listed above are filled in with the coordinator, in its chat. $( [ $MODE != upgrade ] || echo "A role's own rules are in .claude/skills/<role>/PROJECT.md and were put back into its skill; the replaced files are in .claude/kit-backup." )
2. $( [ "$HOST" = local ] && echo "This project has no code host: the tool merges on the development branch, and no second account approves." || cat <<RULES
On your code host (on GitHub: Settings, Branches) add a rule for your main branch, for $DEV and for team-state:
   nobody may overwrite or delete them. For the main branch and $DEV: a change needs one approval from the second account.
   Two accounts: sign the reviewer chats in to the code host with the second account, and every other chat with the first.
   The kit records which account approved. Only on GitHub, with the option --verify, does it read the approval from the host.
RULES
)
3. The permissions of the chats:
   .claude/settings.json lists the commands that run without a prompt, so no agent has to ask in its own chat:
     python3 ../state/team.py ...   ../state/sync.sh ...   ../state/checks.sh ...   .claude/hooks/session-start.sh ...
   Remove a line there if you do not want it; the agent then reports "blocked" to the coordinator instead.
   The product reads this list only in a folder you told it to trust. Open each role's folder once and accept the
   trust question; until then it prints "Ignoring N permissions.allow entries" and
   asks for permission at every state command. team.py doctor says which folder is not trusted.
4. Open one chat for each role: coordinator, product-manager, builder-1, reviewer-1, release-docs.
   Each chat has its own copy of the repository and its own state folder. After step 2, this makes one for a role:
     cd $(typed "$REPO") && $INSTALLER --role <name> [--team <folder>]     (for example --role builder-1)
   It makes <folder>/<name>/code and <folder>/<name>/state, records the role and its model, and prints the first message.
   Folders of this computer that no role may read: name them in the coordinator's chat before you make the role folders
   (team.py setting coordinator --key private --value '["/path/to/folder"]'); better still, keep them away from the team folder.
   Optional roles, when the project needs them: infra, qa, merger, investigator. Without a merger chat the coordinator merges.
   The usual model of each chat: $(for R in coordinator product-manager builder-1 reviewer-1 release-docs infra qa merger investigator; do printf '%s %s; ' "$R" "$(usual "$R")"; done)
   First message: "You are <role>. Read $RULES and begin."  A replacement chat: "You are <role>. Read $RULES, run team.py takeover <role> and continue."
   Stay at the computer until every chat has printed PREFLIGHT DONE. In its first session each chat runs the commands it will need
   (team.py preflight <role>), so that the product asks for its permissions now, while you are there, and not at night.
   Put nothing else in the first message. A limit to some tasks ("work only on task N") or a stop is said in the coordinator's chat,
   which records it for every role (team.py only, team.py pause); said in a role's own chat, it stays there and the team does not see it.
5. Start with the coordinator alone. You talk only to that chat. It reads everything, asks you what is missing or
   unclear, says the goal back to you and records your agreement. Then the product manager turns the details into
   requirements, architecture and a task plan; you agree the plan; and building starts. Every agent reads the project first.
6. To see how the project stands, open the page of the coordinator's folder in a browser (each of its saves builds it anew):
     <folder>/coordinator/state/DASHBOARD.html   (without --team: $(cd .. && pwd)/team/coordinator/state/DASHBOARD.html)
7. Work without a person at the keyboard. Both ways are off until you turn one on:
     ../state/run.sh <team folder> <most turns> <most USD>   in a terminal: starts one turn (claude -p) for each role
       that has something due, until a limit is reached. Where nothing moves in two rounds it waits for a rest or a
       usage limit that ends by itself; where a person is needed it ends and says what to do. The team folder holds
       <role>/code and <role>/state for each role.
     python3 ../state/team.py setting coordinator --key wait_seconds --value 600   each chat then waits that long at
       the end of a turn, without a model, and starts its next turn when something is due.
   To stop the team, say so in the coordinator's chat: it records team.py pause, and nothing is due until team.py resume.
An existing plan, a file or a folder with one file for each task: python3 ../state/import_plan.py coordinator <file or folder> --dry-run
Optional, for whoever maintains the kit: all its long tests before the install (half an hour or more):   $INSTALLER --full-tests $(typed "$REPO")
The full guide is $STATE/kit-guide/GUIDE.md; UPGRADE.md and README.md of the kit are beside it. The folder is of this computer only.
MSG
} > "$STATE/.install.txt"
fi
echo; echo "Next steps ($MODE):"
[ ! -e "CLAUDE.kit-$V.md" ] || echo "  CLAUDE.md is your own file: copy the content of CLAUDE.kit-$V.md into it (keep your lines), then delete CLAUDE.kit-$V.md"
[ -z "${NAME_GUESSED:-}" ] || echo "  No project name was given, so the installed files call the project $NAME, after its folder. If that is wrong, run this again with KIT_NAME=\"<name>\"."
[ -z "$RULES_KEPT" ] || [ "$RULES" = CLAUDE.md ] || echo "  $RULES is your own file: merge what changed in the kit's rules into it from $RULES_KEPT (keep your lines)"
[ "$RULES" = CLAUDE.md ] || ! grep -qs 'team\.py' CLAUDE.md || echo "  CLAUDE.md still holds team rules of an earlier install, and the rules are now in $RULES: take them out of CLAUDE.md"
STEP=1; next() { echo "$STEP. $1"; STEP=$((STEP + 1)); }
if [ -z "$SERVER" ]; then next "The folders of the roles share their work through one place. This repository has none yet; a folder on this computer is enough:"
  echo "     cd $(typed "$REPO") && git clone -q --bare . ../shared.git && git remote add origin \"\$(cd .. && pwd)/shared.git\""; fi
next "Save and upload the two branches:"
echo "     cd $(typed "$REPO") && git add -A && git commit -m \"Software Factory Kit\""
echo "     cd $(typed "$REPO") && git push -u --atomic origin $DEV team-state"
[ "$MODE" = install ] || { echo "   Both go up together or neither. When the server refuses because somebody saved meanwhile, take that save in first, then type the line above again:"
  echo "     cd $(typed "$STATE") && ./sync.sh coordinator \"the upgrade\""; }
[ "$HOST" = local ] || next "On your code host, protect your main branch, $DEV and team-state: nobody overwrites or deletes them, and a change of the first two needs one approval from the second account."
if [ -n "${KIT_CODEX_DIR:-}" ]; then
  if [ "${KIT_RUNTIME_TARGET:-codex}" = both ]; then
    echo "Both runtimes are installed. Choose one host for each role folder."
    echo "For a Claude coordinator: cd $(typed "$REPO") && bash $(typed "${KIT_CALLED_AS:-$KIT/setup.sh}") --runtime claude --role coordinator"
  fi
  next "Export CODEX_MODEL with an available model ID, or add --model MODEL to the role setup command:"
  echo "     cd $(typed "$REPO") && $INSTALLER --role coordinator"
  echo "     python3 $(typed "${TEAM_DIR:-$(cd .. && pwd)/team}/coordinator/code/.codex/start-role") $(typed "${TEAM_DIR:-$(cd .. && pwd)/team}/coordinator")"
elif [ "$MODE" = install ]; then next "Make the folder of the coordinator, open a chat in it with the first message it prints, and say yes when the product asks whether you trust the folder:"
  echo "     cd $(typed "$REPO") && $INSTALLER --role coordinator"
  next "Talk to that chat alone. It asks for what is missing, and says when it needs the next role (the same command with another name)."
else next "Go on in the chats as before: each takes the new version with its next start."; fi
echo "How the parts work, the other roles, and working without a person at the keyboard: $STATE/.install.txt, and the whole guide: $STATE/kit-guide/GUIDE.md"
[ "$MODE" != upgrade ] || [ ! -d "$KEPT" ] || git -C "$STATE" rev-parse HEAD > "$KEPT/last"   # what is saved from here on is no longer the upgrade's
# The preflight: one line for each thing an install needs, and who does what about a fault. It changes nothing.
known_here "$STATE"
FOUND="$(python3 "$STATE/team.py" doctor --code "$REPO" 2>&1 || true)"; { echo; echo "Preflight (team.py doctor):"; printf '%s\n' "$FOUND" | sed 's/^/  /'; } >> "$STATE/.install.txt"
N="$(printf '%s\n' "$FOUND" | grep -c '^FAULT' || true)"; echo; echo "Checked with team.py doctor: $N faults."
printf '%s\n' "$FOUND" | grep '^FAULT' | sed 's/^/  /' || true
# The last step: no placeholder of the kit is left in an installed file, and none names the branch dev where yours has another name.
CHECKED="$(.claude/hooks/check-skills.sh --installed "$DEV" "$( if [ "$RULES" = CLAUDE.md ] && [ -e "CLAUDE.kit-$V.md" ]; then echo "CLAUDE.kit-$V.md"; else echo "${RULES_KEPT:-$RULES}"; fi )" 2>&1 || true)"
case "$CHECKED" in *" skill files, 0 faults."*) CHECKED="" ;; *"FAIL "*) CHECKED="$(echo "$CHECKED" | grep '^FAIL')" ;; *) CHECKED="FAIL  the check itself could not run on this computer: $CHECKED" ;; esac
if [ -n "$CHECKED" ]; then echo; echo "NOT COMPLETE: an installed file still holds a placeholder or the wrong branch name:"; echo "$CHECKED"
  echo "Correct each line named above (or send them to whoever maintains the kit), then run this again."; exit 1; fi
