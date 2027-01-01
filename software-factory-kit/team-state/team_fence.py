"""The reach of each role outside the tool: which files it may change and push, who merges on the code host, and what only the hooks and a person run. One table for every kind of role; the guard asks here before a command, an edit
or a push, and nothing here is said to a role as advice. A role with a table entry does the work of nobody else: where the team has no builder, nobody is kept from the code. What a script or a program does by itself cannot be
seen here: that is caught later, by the check of each save and by the merge record. Only the standard library, for the guard starts it anew before every command."""
import glob
import json
import os
import re

DOCUMENTS, TESTS, KIT = "documents (*.md and files under docs/)", "tests (setting checks.test_paths)", "the texts of the kit (.claude/ and CLAUDE.md)"
# kind of role: what it may push. A kind that is not named pushes any file to a branch of its own; into the development branch nobody but the merge role brings code.
PUSHES = {"reviewer": (DOCUMENTS, TESTS), "qa": (DOCUMENTS, TESTS), "investigator": (TESTS,), "product-manager": (DOCUMENTS,), "documents": (DOCUMENTS,), "merger": (DOCUMENTS,), "coordinator": (DOCUMENTS, KIT)}
NO_CODE = ("coordinator", "product-manager", "documents", "merger")   # they do not change code in their folder either; the others try things out there, and their push is looked at
HOOK_ONLY = {"heard": "what a person typed is noted by the hook that runs when a turn begins"}   # a command of team.py that no chat runs itself
CHANGES = {"rm": 0, "rmdir": 0, "unlink": 0, "shred": 0, "truncate": 0, "touch": 0, "tee": 0, "mv": 0, "chmod": 1, "chown": 1, "cp": -1, "install": -1, "ln": -1, "rsync": -1}   # the first of their words that is changed; -1: the last one


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def real(path):
    """The place a name stands for; the last part itself is not followed, for a link is taken away and not what it points to."""
    folder, name = os.path.split(os.path.normpath(path))
    return os.path.join(os.path.realpath(folder), name)


def other_files(names, may, no_tests):
    """Those of these files that are none of what `may` allows."""
    is_doc = lambda n: n.lower().endswith(".md") or n.startswith("docs/")
    is_kit = lambda n: n.startswith(".claude/") or n in ("CLAUDE.md", "AGENTS.md", ".gitignore")
    rest = [n for n in names if n and not (DOCUMENTS in may and is_doc(n)) and not (KIT in may and is_kit(n))]
    return no_tests(rest) if TESTS in may else rest


def bound(facts, dst):
    """What this role may push to this branch, or None for anything."""
    if dst == facts["dev"]:
        return None if facts["merges"] else PUSHES.get(facts["kind"], (DOCUMENTS,))
    return None if facts["merges"] or not facts["builders"] and facts["kind"] != "reviewer" else PUSHES.get(facts["kind"])


def push_text(facts, dst, may, other):
    who = "reviewer" if facts["kind"] == "reviewer" else facts["role"]
    more = other[0] + (" and %d more" % (len(other) - 1) if other[1:] else "")
    if dst == facts["dev"] and facts["kind"] not in PUSHES:
        return "=code comes into %s only by the merge role, after its review: %s pushes %s to a branch of its own and reports it with team.py finish" % (dst, who, more)
    return "=a %s pushes only %s, and this push also changes %s" % (who, " and ".join(may), more)


def wall(facts, path, state, broken=False):
    """Why this role does not change this file by hand, or "". `broken`: the settings cannot be read, so they may be repaired."""
    path, state = real(path), os.path.realpath(state)
    own, name = os.path.dirname(state), os.path.basename(path)
    if inside(state, path) and os.path.exists(path) and inside(path, own):
        return "=%s holds the records of this role: nobody takes that folder away" % path
    if inside(path, state):
        rel = os.path.relpath(path, state)
        if broken and rel == "config.json" or "/" not in rel and rel.endswith(".md") and rel not in ("BOARD.md", "project.md"):
            return ""
        what = "it says which role this folder is, and a chat does not give itself another role (a person does, with session-start.sh <role> --replace)" if rel == ".role" else \
            "a file of the tool changes with an upgrade by the installer" if rel.endswith((".py", ".sh")) or rel in ("VERSION", "CHECKSUMS") else "a record is written by team.py and by nothing else"
        return "=%s is not changed by hand: %s" % (rel, what)
    at = path.find("/.claude/")
    if at >= 0 and inside(path, own) and (path[at:].startswith("/.claude/hooks") or path[at:] == "/.claude/settings.json") or path.endswith("/.claude") and inside(path, own):
        return "=%s holds the guard and the hooks of this team: they change with an upgrade by the installer, never by the chat they guard" % name
    if facts and facts["kind"] in NO_CODE and facts["builders"] and inside(path, own):
        code = facts.get("code") or ""
        rel = os.path.relpath(path, code) if code and inside(path, code) else ""
        if rel and rel != "." and other_files([rel], (DOCUMENTS, KIT), None) and not os.path.isdir(path):
            return "=%s does not change product code (%s): a builder does, on a task of its own. Send it as a finding, or make a task of it" % (facts["role"], rel)
    return ""


def changed_by(words, writes):
    """The words of one command that name what it changes: where > sends its text, and the places that the usual commands change."""
    out, name = [w for w in writes if w != "/dev/null"], os.path.basename(words[0]) if words else ""
    plain = [w for w in words[1:] if not w.startswith("-")]
    if name in CHANGES:
        out += plain[CHANGES[name]:]
    elif name in ("sed", "perl") and any(re.match(r"-[a-zA-Z]*i|--in-place", w) for w in words[1:]):
        out += plain[0 if any(w.startswith(("-e", "-f", "--expression")) for w in words) else 1:] if name == "sed" else plain[-1:]
    elif name == "dd":
        out += [w for w in words[1:] if w.startswith("of=")]
    return out


def not_for_a_chat(words, where, state, role):
    """A command of the kit that this chat does not run: one of the hooks, one that gives it another role, and the tool in the folder of another role."""
    names = [os.path.basename(w) for w in words]
    if "team.py" in names[:3]:
        at = names.index("team.py")
        if words[at + 1:at + 2] and words[at + 1] in HOOK_ONLY:
            return "=team.py %s is no command of a chat: %s" % (words[at + 1], HOOK_ONLY[words[at + 1]])
    if "session-start.sh" in names[:2] and "--replace" in words:
        return "=a chat does not give its folder another role: a person does, in a shell of their own"
    tool = next((w for w, n in zip(words[:3], names) if n in ("team.py", "sync.sh")), "")
    folder = os.path.dirname(os.path.realpath(os.path.join(where, tool))) if tool else ""
    mark = os.path.join(folder, ".role")
    theirs = open(mark).read().strip() if folder and folder != os.path.realpath(state) and os.path.isfile(mark) else ""
    return "=this is the folder of %s, and this chat is %s: each role writes its records from its own folder" % (theirs, role) if theirs and theirs != role else ""


def cards_in(state):
    """The cards that can be read; the tool itself names one that cannot."""
    out = []
    for path in sorted(glob.glob(os.path.join(state, "tasks", "*.json"))):
        try:
            out.append(json.load(open(path)))
        except (OSError, ValueError):
            continue
    return out


def merge_asked(words):
    """The number (or name) of the pull request that this gh or glab command merges; "" where it names none; None when it merges nothing."""
    names = [os.path.basename(w) for w in words]
    tool = next((n for n in names[:2] if n in ("gh", "glab")), "")
    rest = words[names.index(tool) + 1:] if tool else []
    if rest[:2] in (["pr", "merge"], ["mr", "merge"], ["mr", "accept"]):
        named = next((w for w in rest[2:] if not w.startswith("-")), "")
        return (re.findall(r"(\d+)/?$", named) or [named])[-1]
    if rest[:1] == ["api"]:
        found = re.search(r"(?:pulls|merge_requests)/(\d+)/merge\b", " ".join(rest))
        return found.group(1) if found and re.search(r"(?i)(-X|--method)[ =]?PUT\b", " ".join(rest)) else None
    return None


def merge_stops(facts, number, state, base_of):
    """Why this pull request is not merged by this role now, or "". `base_of(number)`: the branch it goes into, or None when the code host does not say."""
    if not facts["merges"]:
        return "=%s merges nothing: the merge role does, after the review" % facts["role"]
    if not number:
        return "=a merge names its pull request by its number"
    cards = [c for c in cards_in(state) if number.isdigit() and re.search(r"(^|\D)%s/?$" % number, str(c.get("pr") or "")) or c.get("branch") == number]
    early = next((c for c in cards if c.get("status") in ("Specified", "In progress") or c.get("status") == "In review" and str(c.get("step", ""))[:1] in "45"), None)
    if early:
        return "=task %s, whose pull request this is, has no PASS yet (it stands at %s): it is merged after its review" % (early["task"], early.get("step"))
    base = base_of(number)
    if base is None:
        return "=the guard could not learn from the code host into which branch pull request %s goes, so run the merge again when it answers" % number
    if base == facts["main"] and not facts["main_yes"]:
        return ("=pull request %s goes into %s, and no word of the owner for that stands in the records. The coordinator asks: team.py owner coordinator --ask \"May the finished work go into %s?\" "
                "--recommend \"...\" --default \"it waits\" --about main, and records the answer with --given yes|no") % (number, base, base)
    return ""


def before_work(facts, state):
    """The task on which this role works without having written down what it expects, or ""."""
    if not facts.get("expects"):
        return ""
    for card in cards_in(state):
        if card.get("held_by") == facts["role"] and card.get("status") == "In progress" and card.get("begun") and not glob.glob(os.path.join(state, "expected", "%s--%s--*.json" % (card["task"], facts["role"]))):
            return "=nothing is written down yet of what will come out of task %s, and afterwards it proves nothing. First: python3 ../state/team.py expect %s %s --text \"<the result, and how it is seen>\"" % (card["task"], facts["role"], card["task"])
    return ""
