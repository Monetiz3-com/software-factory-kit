#!/usr/bin/env bash
# Runs before every shell command, and before every read and search of a file. It blocks the few commands that are never allowed:
# a push to the main branch, a forced push, the deletion of a branch on the server, a change to repository settings,
# a push to a branch that is already merged into the development branch or that passed its review and waits for its merge.
# What one role may change, push and merge, and another may not, stands in one table (team_fence.py): it is asked here before every
# command, every edit of a file and every push. It holds .role, the records, the tool and the hooks shut for every chat.
# For every role it also refuses a command that matches the never list of the team (setting never: by default, commands
# that rent, start or stop a server or spend money). A list of patterns cannot see every such command: it stops the
# plain ones, and the rule itself stays with every agent.
# It refuses git reset --hard in the state folder: the save itself brings a copy together with the shared one.
# It refuses a heavy command typed bare (setting heavy, and the full check commands): it runs as checks.sh run -- <command>,
# in the queue of the computer; a quick check command typed bare (checks.sh run --light -- <command>); and a command that sets a variable of checks.serial_vars.
# It refuses a read inside a private folder (setting private), and a search that starts above the role's own folder: with
# the tools of the product, and with the usual shell commands for it (the table TOOLS; links are resolved).
# It reads a command as the shell does: patterns, variables set in the same command and cd are followed, and a message, a
# commit text, a text searched for and the body of a here-document are data. A script or a program that reads or runs something itself is not seen,
# nor a link that was made before or a variable set elsewhere. The guard is a help against a slip, not a wall.
# The kind of the role, the names of the main and the development branch (merge.main, merge.dev) and the never list are
# asked from the state tool (team_roles.hook_facts), never read from a name or from config.json here.
# The guard fails closed: a command it cannot read is refused when it holds a push or a gh call, so is a push whose
# branch it cannot look up on the server, and when the settings cannot be read every command is refused except the
# ones that show or repair the state folder.
set -u   # an unset variable stops the script; it never becomes an empty name
HAS_NUL=0
IFS= read -r -d '' INPUT && HAS_NUL=1   # valid JSON ends at EOF
case "$0" in */*) HOOKS="${0%/*}";; *) HOOKS=.;; esac
HOOKS="$(cd "${HOOKS:-/}" && pwd)"; . "$HOOKS/lib.sh"
[ -n "$ROLE" ] || exit 0
refuse() { case "$1" in
  =*) echo "Blocked: ${1#=}." >&2 ;;
  *) echo "Blocked by the never list: $1. Send the coordinator a blocker with team.py send, save, end your turn. Do not ask in chat." >&2 ;; esac; exit 2; }
[ "$HAS_NUL" = 0 ] || refuse "=invalid JSON hook event"
VERDICT=$(STATE="$STATE" ROLE="$ROLE" HOOK_GUARD="$HOOK_GUARD" LIMIT_LOCAL="$LIMIT_LOCAL" LIMIT_GIT="$LIMIT_GIT" python3 -S -c '
import json, os, re, sys, time
data = json.load(sys.stdin)
command, start = data.get("tool_input", {}).get("command", ""), data.get("cwd") or os.getcwd()
main, shared, role, state = {"main", "master"}, {"team-state"}, os.environ.get("ROLE", ""), os.environ.get("STATE", "")
tool, asked = data.get("tool_name") or "Bash", data.get("tool_input", {})
try:
    sys.path.insert(0, state)
    sys.dont_write_bytecode = True
    if tool == "Bash":
        import glob, subprocess
        from team_shell import bare, commands, places, program, read_places, runs, spelled, whole
    import team_fence as fence
    from team_roles import hook_facts
    from team_settings import no_tests
    facts = hook_facts(role)
except BaseException as why:   # the tool is not there, or config.json cannot be read: nothing is guessed
    facts = None
    broken = str(why)[:120] or type(why).__name__
if "team_shell" not in sys.modules:   # no reader of commands: only one plain command can be told apart
    commands = lambda text: [text.split()] if not set(text.strip()) & set("\n;&|()<>`$" + chr(34) + chr(39) + chr(92)) else [["?"]]
if facts:
    facts["code"] = os.path.realpath(os.getcwd())
kind, dev, never = (facts["kind"], facts["dev"], facts["never"]) if facts else ("", "dev", [])
heavy, light, serial = (facts.get("heavy", []), facts.get("light", []), facts.get("serial_vars", [])) if facts else ([], [], [])
main.add(facts["main"] if facts else "main"); shared.add(dev)
private = [os.path.realpath(os.path.expanduser(p)) for p in facts.get("private", [])] if facts else []
own = os.path.dirname(os.path.realpath(state))   # the folder of this role: its code, its state, its copies
REPAIR = ("status", "diff", "log", "show", "checkout", "restore", "pull", "stash")
def closed(text):
    """With no settings to read, only a command that shows or repairs the state folder passes."""
    for words in commands(text):
        names = [os.path.basename(w) for w in words]
        if not words or names[0] in ("cd", "ls", "cat", "pwd", "echo") and not set("$`") & set(" ".join(words)):
            continue
        if names[0] == "git" and [w for w in words[1:] if not w.startswith("-") and w not in (state, ".")][:1] in ([s] for s in REPAIR) or \
                names[0] in ("python3", "python") and names[1:2] == ["team.py"] and words[2:3] == ["doctor"]:
            continue
        return ("=the guard cannot read the settings of the team (%s), so it lets no command through but the ones that show or repair the state folder: "
                "python3 %s/team.py doctor, git -C %s status|diff|checkout -- config.json. Repair config.json, or tell the coordinator" % (broken, state, state))
    return ""
def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")
def looks(path, search):
    """Why a role does not read this path, or start a search there."""
    real = os.path.realpath(os.path.expandvars(os.path.expanduser(path)))
    hit = next((p for p in private if inside(real, p)), "")
    if hit:
        return "=%s is in a private folder of this project (setting private: %s), and no role reads there. If your task needs something from it, send the coordinator a question" % (path, hit)
    if search and real != own and inside(own, real):
        return "=this search starts at %s, above your own folder %s, and would read the folders of others. Start it in your own folder" % (path, own)
    hit = next((p for p in private if search and inside(p, real)), "")
    if hit:
        return "=this search starts at %s, and the private folder %s lies in it. Start it in a narrower folder" % (path, hit)
    if facts is None and not inside(real, own):
        return "=the guard cannot read the settings of the team (%s), so it lets nothing outside your own folder be read. Repair config.json, or tell the coordinator" % broken
    return ""
def product_write():
    """The tools of the product that change a file."""
    path = os.path.join(start, asked.get("file_path") or asked.get("notebook_path") or ".")
    found = fence.wall(facts, path, state, facts is None) or (fence.before_work(facts, state) if facts and inside(os.path.realpath(path), own) else "")
    return found or looks(path, False)
def base_of(number):
    """The branch a pull request goes into, asked from the code host."""
    try:
        out = subprocess.run(["gh", "api", "repos/{owner}/{repo}/pulls/" + number, "--jq", ".base.ref"] if number.isdigit() else ["gh", "pr", "view", number, "--json", "baseRefName", "--jq", ".baseRefName"], cwd=start, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, universal_newlines=True, timeout=max(0.1, min(EACH, BEGAN + MOST - time.monotonic())))
    except Exception:
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None
def product_read():
    """The tools of the product that read a file or search a folder."""
    base = os.path.join(start, asked.get("path") or ".")
    found = looks(os.path.join(start, asked.get("file_path") or asked.get("notebook_path") or "."), False) if tool == "Read" else looks(base, True)
    if tool == "Glob" and not found:   # the pattern may name a folder of its own
        found = looks(os.path.join(base, re.split(r"[^/]*[*?\[{]", asked.get("pattern") or "")[0]), True)
    return found
def shell_read(words, where, known):
    """The usual shell commands that do the same, and a file sent into any command with <."""
    asked_for, deep = read_places(words)
    for w, place in asked_for:
        for path, top in places(w, where, known):
            if not os.path.exists(path) and not any(inside(os.path.realpath(path), p) for p in private):
                continue
            into = deep and place and top is not None and os.path.isdir(path)
            found = looks(path, into) or (looks(top, True) if into and top else "")   # the pattern stands for folders: the search starts where the pattern does
            if found:
                return found
    return ""
def forbidden(text):
    """The first pattern of the never list this text matches."""
    return next((p for p in never if re.search(p, text)), "")
BEGAN, MOST, EACH = time.monotonic(), int(os.environ["HOOK_GUARD"]) - int(os.environ["LIMIT_LOCAL"]), int(os.environ["LIMIT_GIT"])
def git(where, *args):
    """What a git command prints, or None when it fails or takes too long."""
    try:
        out = subprocess.run(["git", "-C", where] + list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                             universal_newlines=True, timeout=max(0.1, min(EACH, BEGAN + MOST - time.monotonic())), env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except Exception:
        return None
    return out.stdout.strip() if out.returncode == 0 else None
def passed_task(dst):
    """The task whose branch this is, when it passed its review and is not merged yet (step 6 Close with no merge record)."""
    state = os.environ.get("STATE", "")
    for path in sorted(glob.glob(os.path.join(state, "tasks", "*.json"))):
        try:
            card = json.load(open(path))
        except Exception:
            continue
        if card.get("branch") == dst and card.get("status") == "In review" and str(card.get("step", "")).startswith("6") \
                and not glob.glob(os.path.join(state, "landed", str(card.get("task")) + "--*.json")):
            return str(card.get("task"))
    return None
def branch_push(where, remote, src, dst):
    """Rules for a push to a branch: nothing more is pushed to a merged branch or to one that passed its review and waits
    for its merge, and a reviewer pushes documents and tests only."""
    if dst == "team-state":
        return "=the records are shared by the save and by nothing else, for it checks who may write what: %s/sync.sh %s \"<task and step>\"" % (state, role)
    ours = facts.get("checks_on") or [] if facts else []
    if ours and dst.startswith(ours[0]):   # a commit on its way to the CI machine: no work is pushed there, by any role
        return "" if ours[1] else ("=the owner has not allowed the push of branches that begin with %s. The coordinator asks once: python3 ../state/team.py ci coordinator --may-push --owner-said <the words of the owner>" % ours[0])
    waiting = passed_task(dst)
    if waiting and kind != "reviewer" and dst != dev:
        return ("=task %s passed its review on the branch %s and is not merged yet, so nothing more is pushed to it now. If a change is needed, "
                "send the coordinator a blocker; a later commit re-opens the review of that commit" % (waiting, dst))
    place = next((p for p in (where, start) if os.path.isdir(p)), start)
    has = lambda sha: git(place, "cat-file", "-e", sha + "^{commit}") is not None
    listed = git(place, "ls-remote", "--heads", remote, "refs/heads/" + dst, "refs/heads/" + dev)
    cannot = "=the guard could not learn from the server whether the branch %s is already merged into %s, so run the push again when the server answers" % (dst, dev)
    if listed is None:
        return cannot
    tips = {line.split()[1][len("refs/heads/"):]: line.split()[0] for line in listed.splitlines() if len(line.split()) == 2}
    old, head = tips.get(dst), tips.get(dev)
    if head and not has(head):
        git(place, "fetch", "-q", remote, "refs/heads/" + dev)
    if old and head and old != head and dst not in shared:
        shallow = git(place, "rev-parse", "--is-shallow-repository") == "true"
        if shallow and not has(old):
            git(place, "fetch", "-q", remote, "refs/heads/" + dst)
        if not has(head) or shallow and (not has(old) or git(place, "merge-base", old, head) is None):
            return cannot
        if has(old) and git(place, "merge-base", "--is-ancestor", old, head) is not None:
            chain = git(place, "rev-list", "--first-parent", head)   # a branch made from the development branch sits on this line; a merged one does not
            if chain is None:
                return cannot
            if old not in chain.split():
                return "=the branch %s is already merged into %s, so open a new branch from %s for this work" % (dst, dev, dev)
    may = fence.bound(facts, dst) if old or dst != dev else None   # the first push makes the development branch
    if may is not None:
        new = git(place, "rev-parse", "-q", "--verify", src + "^{commit}")
        if old and not has(old):
            git(place, "fetch", "-q", remote, "refs/heads/" + dst)
        base = old or (git(place, "merge-base", new, head) if new and head and has(head) else None)
        names = git(place, "diff", "--name-only", base, new) if new and base and has(base) else None
        if names is None:
            return "=the guard could not list the files this push changes, and %s pushes only %s" % ("a reviewer" if kind == "reviewer" else role, " and ".join(may))
        other = fence.other_files(names.splitlines(), may, no_tests)
        if other:
            return fence.push_text(facts, dst, may, other)
    return ""
VALUE = ("-o", "--push-option", "--repo", "--receive-pack", "--exec")
SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
def branch(name):
    return name[len("refs/heads/"):] if name.startswith("refs/heads/") else name
def current(where):
    """The branch checked out in a folder; empty when it cannot be read."""
    for place in (where, start):
        if os.path.isdir(place):
            out = subprocess.run(["git", "-C", place, "symbolic-ref", "-q", "--short", "HEAD"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
            return out.stdout.strip()
    return ""
def verdict(text, where, depth=0):
    folders, known = [os.path.join(start, where)], {}   # the folder of each level of ( ), and the variables set in this text
    for words in commands(text):
        del folders[words.level + 1:]
        folders += [folders[-1]] * (words.level + 1 - len(folders))
        where, body = folders[-1], bare(words)
        hit = forbidden(program(body))
        if hit:
            return "=this command is on the never list of the team (it matches %s): no role runs it. If the owner wants it done, the owner does it" % hit
        sets = [w.split("=")[0] for w in list(words[:len(words) - len(body)]) + runs(body) if not re.search(r"\s", w.split("=")[0]) and "=" in w and w.split("=")[0] in serial]
        if sets:
            return ("=this command sets %s, which the project lists in checks.serial_vars: no command names its own number of workers. "
                    "The queue gives each run its share as KIT_WORKERS (setting checks.workers)" % sets[0])
        for w in words if not body or body[0] in ("export", "local", "declare") else []:
            m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)=", w)
            if m:
                known[m.group(1)] = spelled(w.raw[m.end():], known)
        plain = " ".join([os.path.basename(body[0])] + body[1:]) if body else ""
        for w in fence.changed_by(body, words.writes):
            for path, top in places(whole(w[3:]) if w.startswith("of=") else w, where, known):
                hit = "" if top is None else fence.wall(facts, path, state)
                if hit and (fence.inside(fence.real(path), os.path.realpath(state)) or os.path.exists(path)):   # a new file beside the code is looked at when it is pushed
                    return hit
        hit = fence.not_for_a_chat(body, where, state, role)
        if hit:
            return hit
        seen = shell_read(body, where, known)
        if seen:
            return seen
        if body and os.path.basename(body[0]) != "checks.sh" and next((p for p in heavy if re.match(p, plain) or re.match(p, " ".join(body))), ""):   # the command begins with the pattern
            return ("=this is a heavy command of the project (settings heavy and checks.full), and a heavy command typed bare takes the computer from every other role: "
                    "run it as `../state/checks.sh run -- %s` so it takes a place in the queue (the full check itself: ../state/checks.sh full)" % " ".join(body))
        if body and next((p for p in light if re.match(p, plain) or re.match(p, " ".join(body))), ""):
            return ("=this is a quick check of the project (checks.quick), and typed bare it runs beside the checks of every other role without a place: "
                    "run it as `../state/checks.sh run --light -- %s` (all quick checks: ../state/checks.sh quick). One single test needs no place" % " ".join(body))
        if body[:1] in (["cd"], ["pushd"]):
            to = [w for w in body[1:] if not w.startswith("-")][:1] or ([] if body[1:] else [whole("~")])
            folders[-1] = where = next((p for w in to for p, top in places(w, where, known) if top or not re.search(r"[*?\[]", w)), where)
        words = runs(body)                       # from here on only what can run something: a text of an argument is none
        names = [os.path.basename(w) for w in words]
        for i, n in enumerate(names):            # sh -c "..." and eval "...": look inside
            if n in SHELLS + ("eval",) and depth < 3:
                inner = words[i + 1:] if n == "eval" else [words[j + 1] for j in range(i + 1, len(words) - 1) if re.match(r"-[a-z]*c$", words[j])]
                for one in inner:
                    found = verdict(one, where, depth + 1)
                    if found:
                        return found
        asked_to = fence.merge_asked(words)
        if asked_to is not None:
            hit = "a merge that skips the approval (--admin)" if "--admin" in words else fence.merge_stops(facts, asked_to, state, base_of)
            if hit:
                return hit
        if "gh" in names and names[0] != "git":
            rest = words[names.index("gh") + 1:]
            if rest[:1] == ["repo"] and rest[1:2] and rest[1] in ("edit", "delete", "archive", "rename") or "--visibility" in rest \
                    or any(r.startswith("--visibility=") for r in rest) \
                    or rest[:1] == ["api"] and any(r.upper() in ("DELETE", "-XDELETE", "--METHOD=DELETE") for r in rest):
                return "a change to repository settings"
        if "git" not in names or names[0] == "gh":
            continue
        rest, sub, skip = words[names.index("git") + 1:], None, False
        for i, a in enumerate(rest):             # the git subcommand: the first word that is not an option or its value
            if skip:
                skip = False
            elif a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
                skip = True
                if a == "-C" and i + 1 < len(rest):
                    where = os.path.join(where, rest[i + 1])
            elif not a.startswith("-"):
                sub, rest = a, rest[i + 1:]
                break
        if sub == "reset" and "--hard" in rest and state and os.path.realpath(os.path.join(start, where)) == os.path.realpath(os.path.join(start, state)):
            return ("=git reset --hard in the state folder throws away records that nobody else has. Save instead: %s/sync.sh %s \"<task and step>\". "
                    "It keeps your copy, takes the records of the others and makes yours again" % (state, role))
        if sub == "commit" and facts:
            hit = fence.before_work(facts, state)
            if hit:
                return hit
        if sub != "push":
            continue
        args, skip = [], False
        for a in rest:
            if skip:
                skip = False
            elif a in VALUE:
                skip = True
            else:
                args.append(a)
        flags = [a for a in args if a.startswith("-")]
        refs = [a for a in args if not a.startswith("-")][1:]
        remote, pushes = ([a for a in args if not a.startswith("-")] or ["origin"])[0], []
        short = "".join(f[1:] for f in flags if not f.startswith("--"))
        force = "f" in short or any(f == "--force" or f.startswith("--force=") for f in flags) or any(r.startswith("+") for r in refs)
        lease = any(f.startswith("--force-with-lease") for f in flags)
        delete = "d" in short or "--delete" in flags
        if "--all" in flags or "--mirror" in flags or "--prune" in flags or "--branches" in flags or any("*" in r for r in refs):
            return "a push of every branch"
        for r in refs or ["HEAD"]:
            dst = branch(r.lstrip("+").split(":")[-1])
            if "$" in dst:
                return "a push to a branch named by a variable (write the name of the branch out)"
            if dst in ("HEAD", "@", ""):
                dst = current(where)
                if not dst:
                    return "a push that does not name its branch, from a place where the branch cannot be read (name the branch)"
            if dst in main:
                from team_main import guard_text
                return "=a push to %s is no command of an agent. %s" % (facts["main"], guard_text())
            if (delete or r.startswith(":")) and (dst in shared or "/" not in dst):
                return "the deletion of a shared branch on the server"
            if force or (lease and (dst in shared or "/" not in dst)):
                return "a forced push"
            src = r.lstrip("+").split(":")[0]
            if not (delete or r.startswith(":") or "tag" in refs or "--tags" in flags or r.startswith("refs/tags/")):
                pushes.append(("HEAD" if src in ("@", "") else src, dst))
        for src, dst in pushes:                  # only when no rule above refused the command
            found = branch_push(where, remote, src, dst)
            if found:
                return found
    return ""
print(product_write() if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit") and "fence" in globals() else product_read() if tool != "Bash" else closed(command) if facts is None else verdict(command, start))
' <<< "$INPUT" 2>/dev/null) || { printf '%s' "$INPUT" | grep -Eq 'push|(^|[^a-z])gh[^a-z]' && refuse "a command the guard could not read (write it as one plain command)"; }
[ -n "$VERDICT" ] && refuse "$VERDICT"
exit 0
