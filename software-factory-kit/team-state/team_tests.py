"""The tests of a commit are an inventory: each has a name, read by the project's own command (setting checks.list_probe) or out of the test
files. Between two commits a test may move, and a new one may come; one that is gone stops the step until somebody names it, with the test that
replaced it or the reason it was taken away. Asked at the report, at the verdict, when passed work is joined (against both sides), at a
merge record and before the main branch. A test that lost its lines but kept its name is not seen here: the reviewer and the planted faults see that."""
import functools
import re
import subprocess
import tarfile
import tempfile
import zlib
from collections import Counter

from team_core import KEPT, ROOT, Refused, records, quoted, typed
from team_effect import command, yes_for
from team_land import git, repository, whole
from team_settings import BEGINS, no_tests, settings

QUOTED = r"""\s*\(\s*(['"`])(.+?)\2"""
NAMES = (   # (the end of the file name, the form of a test in it; the last group that holds something is the name)
    (r"py", r"(?m)^[ \t]*(?:async[ \t]+)?def[ \t]+(test\w*)"),
    (r"[cm]?[jt]sx?", r"\b(it|test|specify)(?:\.\w+)*" + QUOTED),
    (r"go", r"(?m)^func[ \t]+((?:Test|Fuzz|Example)\w*)\("),
    (r"rs", r"#\[(?:\w+::)?test\b[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)"),
    (r"java|kt|groovy|scala", r"@(?:Test|ParameterizedTest|RepeatedTest)\b[^{;=]*?\b(?:void|fun)\s+(`[^`]+`|\w+)"),
    (r"rb", r"(?m)^\s*(?:it|test|specify|scenario)[ (]+(['\"])(.+?)\1|^\s*def\s+(test_\w+)"),
    (r"php", r"\bfunction\s+(test\w+)"),
    (r"cs|fs|vb", r"\[(?:Fact|Theory|Test|TestCase|TestMethod)\b[^\]]*\][^({;]*?\b(\w+)\s*\("),
    (r"swift", r"\bfunc\s+(test\w+)"),
    (r"exs?", r"(?m)^\s*test\s+\"(.+?)\""),
    (r"dart", r"\b(test|testWidgets)" + QUOTED),
    (r"bats", r"(?m)^@test\s+(['\"])(.+?)\1"))
GONE = "--gone \"<test, file or folder>=replaced by <test>\" or --gone \"<test, file or folder>=taken away because <why>\", once for each"
ANSWER = re.compile(r"(.+?)=(replaced by|taken away because)\s+(\S.*)", re.S)


def names_of(path, text):
    """The names of the tests in this file; the file itself, when its language is not known here or it holds none and is a script."""
    form = next((f for end, f in NAMES if re.search(rf"\.(?:{end})$", path)), None)
    if form is None:   # a script whose tests have no form that is known: it is one test, as long as it holds something
        return [path] if text.strip() and re.search(r"(?:^|/)[^/.]+$|\.(?:sh|bash|zsh|pl|t|lua|r|sql|feature|robot)$|(?:^|/)test_[^/]*$|[_.](?:test|spec)\.", path) else []
    found = re.finditer(form, text)
    return [f"{path}::{next(g for g in reversed(m.groups()) if g).strip('`')}" for m in found]


@functools.lru_cache(None)
def by_command(root, commit):
    """What the project's own command prints in a folder that holds this commit, or None: it names none, or it answers nothing there."""
    cfg = settings()
    checks = cfg.get("checks") or {}
    if not checks.get("list_probe") or not checks.get("full"):
        return None
    full = git(root, "rev-parse", "--verify", "-q", commit + "^{commit}")
    return full and KEPT.fact(f"{full}-{zlib.crc32(str([checks['list_probe'], checks['full']]).encode())}", lambda: asked_in(root, full, cfg))


def asked_in(root, commit, cfg):
    """The names that the project's command prints in a folder that holds this commit, or None."""
    from team_checks import listed
    with tempfile.TemporaryDirectory(prefix="tmp.") as folder:
        packed = subprocess.Popen(["git", "-C", root, "archive", "--format=tar", commit], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with tarfile.open(fileobj=packed.stdout, mode="r|") as tar:
            for part in tar:
                if part.isfile() or part.isdir():
                    tar.extract(part, folder)
        packed.wait()
        parts, faults = listed(cfg, folder)
    return frozenset(n for names in parts.values() for n in names or []) if parts and not faults and any(parts.values()) else None   # a part that cannot be listed: the names out of the files count, for both commits


def inventory(root, commit, paths=None):
    """The names of the tests a commit holds, how often each: of these files, or of all of them."""
    said = by_command(root, commit) if paths is None else None
    if said:
        return Counter(said)
    from team_arch import texts_at
    paths = [p for p in (whole(root, "ls-tree", "-r", "-z", "--name-only", commit) or "").split("\0") if p] if paths is None else paths
    other = set(no_tests(paths))
    tests = [p for p in paths if p not in other]
    return Counter(n for p, text in texts_at(root, commit, tests).items() for n in names_of(p, text.decode("utf-8", "replace")))


FACTS, READ = {}, {}   # what lies between two commits, and what one content of a file holds: neither can change


def differ(root, pairs):
    """Read what lies between each of these pairs of commits, and the tests of the files that differ: a few calls of git for all pairs together."""
    ask = lambda *args, text: subprocess.run(["git", "-C", root, *args], input=text.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    pairs = [p for p in dict.fromkeys(pairs) if (root, *p) not in FACTS]
    names = list(dict.fromkeys(c for p in pairs for c in p))
    said = ask("cat-file", "--batch-check", text="".join(f"{c}^{{tree}}\n" for c in names)).decode().splitlines() if names else []
    trees = {c: line.split()[0] for c, line in zip(names, said) if line.split()[1:2] == ["tree"]}
    found, at = {}, None
    wanted = dict.fromkeys(f"{trees[a]} {trees[b]}" for a, b in pairs if a in trees and b in trees)
    parts = iter(ask("diff-tree", "--stdin", "-r", "--raw", "-z", "--no-abbrev", "--no-renames", text="".join(f"{w}\n" for w in wanted)).decode("utf-8", "surrogateescape").split("\0") if wanted else [])
    for part in parts:
        if not part.startswith(":"):   # the two trees that the next entries lie between
            head, _, part = part.rpartition("\n")
            at = head.rpartition("\n")[2] or at
        if part:
            found.setdefault(at, {})[next(parts)] = part.split()
    for a, b in pairs:
        FACTS[root, a, b] = found.get(f"{trees.get(a)} {trees.get(b)}", {})
    hold(root, {(path, one) for p in pairs for path, fact in FACTS[(root, *p)].items() for one in fact[2:4]})


def hold(root, files):
    """Read these files, (path, the name of its content), that are not read yet: (the names of its tests, how many lines say something)."""
    files = [(p, one) for p, one in files if (p, one) not in READ and one.strip("0")]
    other = set(no_tests([p for p, _ in files]))
    files = sorted(f for f in files if f[0] not in other)
    if not files:
        return
    out, at = subprocess.run(["git", "-C", root, "cat-file", "--batch"], input="".join(f"{one}\n" for _, one in files).encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout, 0
    for path, one in files:
        end = out.index(b"\n", at)
        head, at = out[at:end].split(), end + 1
        if len(head) == 3 and head[1] == b"blob":
            text, at = out[at:at + int(head[2])].decode("utf-8", "replace"), at + int(head[2]) + 1
            READ[path, one] = names_of(path, text), len([x for x in text.splitlines() if x.strip() and not x.strip().startswith("#")])


@functools.lru_cache(None)
def compare(root, was, now):
    """(the names of the tests that the first commit has and the second has not, sorted; those of them that only moved: the same name stands in another file)."""
    one = by_command(root, was)
    two = one and by_command(root, now)   # a command that answers nothing for the first commit is not asked for hundreds of others
    if two:
        return tuple(sorted(one - two)), ()
    differ(root, [(was, now)])
    facts = FACTS[root, was, now]
    old, new = (Counter(n for path, fact in facts.items() for n in READ.get((path, fact[side]), ((), 0))[0]) for side in (2, 3))
    lost, came = old - new, new - old
    bare = lambda name: name.rsplit("::", 1)[1] if "::" in name else facts[name][2]   # a file without names is known by what it holds
    arrived = Counter()
    for name, n in came.items():
        arrived[name.rsplit("::", 1)[1] if "::" in name else facts[name][3]] += n
    out, elsewhere = [], []
    for name in sorted(lost):
        moved = min(arrived[bare(name)], lost[name])
        arrived[bare(name)] -= moved
        (out if lost[name] > moved else elsewhere).append(name)
    return tuple(sorted(out + thinned(facts, new))), tuple(elsewhere)


def gone(root, was, now):
    return compare(root, was, now)[0]


def thinned(facts, new):
    """The files without test names that kept their place and lost more than half of their lines: they are there and ask nothing any more."""
    lines = lambda path, side: READ.get((path, facts[path][side]), ((), 0))[1]
    return [p for p in facts if p in new and lines(p, 3) * 2 < lines(p, 2)]


def covers(pattern, name):
    """A test is named by itself, by its file or by a folder above it."""
    pattern = pattern.strip().rstrip("/*")
    return name == pattern or name.startswith((pattern + "::", pattern + "/")) or "::" in name and name.rsplit("::", 1)[1] == pattern


def short(names, most=8):
    """Test names for a person: the names of one file together."""
    files = Counter(n.split("::")[0] for n in names)
    said = [n if files[n.split("::")[0]] == 1 else f"{n.split('::')[0]} ({files[n.split('::')[0]]} tests)" for n in names]
    said = list(dict.fromkeys(said))
    return ", ".join(said[:most]) + (f" and {len(said) - most} more" if len(said) > most else "")


def typed_answers(typed, root, commit):
    """--gone as {what: why}; a replacement has to be a test of this commit."""
    out = {}
    for text in typed or []:
        m = ANSWER.fullmatch(text.strip())
        if not m:
            raise Refused(f"A test that is gone is named so: {GONE}. '{text[:80]}' is not of that form")
        what, how, why = m.group(1).strip(), m.group(2), " ".join(m.group(3).split())
        if how == "replaced by" and not any(covers(why, n) for n in inventory(root, commit)):
            there = sorted(inventory(root, commit))
            near = [n for n in there if why.rsplit("::", 1)[-1].rsplit("/", 1)[-1] in n] or [n for n in there if n.split("::")[0] == what.split("::")[0]] or there
            raise Refused(f"'{why}' is no test of commit {commit[:12]}, so nothing replaces {what}. A test is named as the tool lists it, <file>::<name>" + (f", here for example {near[0]}" if near else "") + f". Name one that is there, or say --gone {quoted(what + '=taken away because <why>')}")
        out[what] = f"{how} {why}"
    return out


def handed_over(a, card, commit, before):
    """What a report or a PASS keeps about the tests that are gone since its work began, or a refusal that names each. `before`: the answers of the
    builder's last report, which a reviewer sees and does not repeat."""
    from team_arch import base_of
    from team_stand import own_words
    root = repository(None)
    full = root and commit and git(root, "rev-parse", "--verify", "-q", commit + "^{commit}")
    base = base_of(root, full)[0] if full else None
    if not base:
        return {"tests_gone": "not checked"}
    mine = [m["tests_gone"] for m in said_by(card["task"], a.role)]
    answers = {k: v for one in mine for k, v in one.items()}
    answers.update(typed_answers(getattr(a, "gone", None), root, full))
    lost = gone(root, base, full)
    left = [n for n in lost if not any(covers(k, n) for k in answers)]
    if left:
        told = "; ".join(f"{k}: {v}" for k, v in before.items())
        raise Refused(f"{len(left)} test{'s' if len(left) > 1 else ''} of the development branch {'are' if len(left) > 1 else 'is'} gone at commit {full[:12]}: {short(left)}. " +
                      (f"The builder said: {told}. Say for each what you found: " if told else "Name each: ") + GONE)
    answers = {k: v for k, v in answers.items() if any(covers(k, n) for n in lost)}
    own_words(answers, before, "--gone")
    return {"tests_gone": answers} if answers else {}


def said_by(task, role):
    """The hand-overs of this role on this task that name tests that are gone."""
    from team_evid import thread
    return [m for m in thread(task) if m["type"] == "handover" and m["from"] == role and isinstance(m.get("tests_gone"), dict)]


def told(tasks=None):
    """What reports and verdicts named as gone, of these tasks (and of those they were joined with before the verdict) or of all: [the test, file or folder]."""
    tasks = tasks if tasks is None else {*tasks, *(t for m in records("message") if m["task"] in tasks and m.get("joined") for t in m["joined"].get("with") or {})}
    return [k for m in records("message") if isinstance(m.get("tests_gone"), dict) and (tasks is None or m["task"] in tasks) for k in m["tests_gone"]]


def all_named():
    return told() + yes_for("test-gone", None)


def lost_in(root, merge, tasks, sides=None):
    """The tests that this joined commit has lost and nobody named, compared with both of its sides. What the first side had taken away or moved
    before the two met is no loss of the second one."""
    one, *more = sides or (git(root, "rev-list", "--parents", "-n", "1", merge) or "").split()[1:] or [None]
    if not one:
        return []
    named = told(tasks) + yes_for("test-gone", tasks)
    lost = set(gone(root, one, merge))
    for two in more:
        since = git(root, "merge-base", one, two)
        lost |= set(gone(root, two, merge)) - {n for part in (compare(root, since, one) if since else ()) for n in part}
    return sorted(n for n in lost if not any(covers(k, n) for k in named))


def join_lack(root, merge, tasks, sides=None, task=""):
    """Why this joined commit does not stand, or ""."""
    lost = lost_in(root, merge, tasks, sides)
    return "" if not lost else (f"on the joined commit {len(lost)} test{'s are' if len(lost) > 1 else ' is'} gone that nobody named: {short(lost)}. Bring them back, or " + (f"the next report names each: {GONE}" if not task else
                                f"say for each that it is right: {command('test-gone', '<test, file or folder>', task, 'is it right that these tests are gone?')}"))


def main_lack(task, tip, commit, named=None):
    """Why this work does not go to the main branch: tests that the main branch has, that the work has not, and that nobody named; "" when nothing holds it.
    `named`: what is named as gone (all_named), where a caller asks for many tasks."""
    root = str(ROOT)
    if not tip or not commit:
        return ""
    named = all_named() if named is None else named
    lost = [n for n in gone(root, tip, commit) if not any(covers(k, n) for k in named)]
    return "" if not lost else (f"{len(lost)} tests that the main branch has are gone at {commit[:12]}, and nobody named them: {short(lost)}. Bring them back, or: "
                                + command("test-gone", "<test, file or folder>", task, "is it right that these tests are gone?"))


FORMED = (".bats", ".feature", ".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".go", ".rs", ".java", ".kt", ".kts", ".scala", ".cs", ".rb", ".php", ".swift", ".c", ".cc", ".cpp", ".cxx")
DATA = (".json", ".txt", ".md", ".rst", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".csv", ".tsv", ".xml", ".html", ".css", ".sql", ".snap", ".lock", ".png", ".jpg", ".svg", ".pdf", ".gz", ".zip", ".pyc", ".typed")


# Tests in a form that is one only in this kind of file: a script that asserts as it runs counts where its name calls it a test.
SCRIPTS = {".bats": re.compile(r"^\s*@test\b", re.M), ".feature": re.compile(r"\S"), ".py": re.compile(r"\bdoctest\.testmod\(|\bunittest\.main\(")}
SAYS = re.compile(r"^(?:assert\b|if .*:\s*\n\s+(?:raise|sys\.exit)\b)", re.M)


def holds_test(path, text):
    """Does this file hold a test, or only help the tests (data, fixtures, a package mark)? Its content says it; in a language without a form of its own its name does."""
    name = path.rsplit("/", 1)[-1].lower()
    called = bool(re.search(r"(?:^|[._-])(?:tests?|spec)(?:[._-]|$)", name))
    if any(name.endswith(end) and form.search(text) for end, form in SCRIPTS.items()) or name.endswith(".py") and called and SAYS.search(text):
        return True
    return bool(BEGINS.search(text)) and name != "conftest.py" if name.endswith(FORMED) else not name.endswith(DATA) and called


def tied(cfg, code):
    """{name: command} of checks.ties whose files this branch, or the folder as it is, changes against the development branch: a kind of change that breaks something its own tests do not see."""
    from team_settings import matches
    ties, dev = (cfg.get("checks") or {}).get("ties") or {}, (cfg.get("merge") or {}).get("dev") or "dev"
    if not ties:
        return {}
    ask = lambda *args: subprocess.run(["git", "-C", str(code), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    files = ask("status", "--porcelain", "-z", "--untracked-files=all").stdout.decode("utf-8", "surrogateescape").split("\0")
    files = [f[3:] for f in files if len(f) > 3]
    got = next((g for g in (ask("diff", "--name-only", "-z", "--no-renames", f"{base}...HEAD") for base in (f"refs/remotes/origin/{dev}", f"refs/heads/{dev}")) if not g.returncode), None)
    if got is None:   # nobody can say what changed: every tie holds
        return {name: t["run"] for name, t in ties.items()}
    files += [f for f in got.stdout.decode("utf-8", "surrogateescape").split("\0") if f]
    return {name: t["run"] for name, t in ties.items() if any(matches(f, p) or f.startswith(p.rstrip("/") + "/") for f in files for p in t["paths"])}


def touched_command(cfg, code):
    """(the project's command for single test files (checks.changed_tests) with every file that holds a test and that the join adds or changes against the
    development branch, the other files of the tests that it touches). ("", ...) where there is no such file or no command."""
    from pathlib import Path
    from team_settings import TEST_PATHS, matches
    checks, dev = cfg.get("checks") or {}, (cfg.get("merge") or {}).get("dev") or "dev"
    line, where, files, others = str(checks.get("changed_tests") or "").strip(), checks.get("test_paths") or TEST_PATHS, [], []
    for base in (f"refs/remotes/origin/{dev}", f"refs/heads/{dev}") if line else ():
        got = subprocess.run(["git", "-C", str(code), "diff", "--name-only", "-z", "--no-renames", "--diff-filter=d", f"{base}...HEAD"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if not got.returncode:
            for path in [f for f in got.stdout.decode("utf-8", "surrogateescape").split("\0") if f and any(matches(f, p) for p in where)]:
                one = Path(code) / path
                (files if one.is_file() and holds_test(path, one.read_text("utf-8", "surrogateescape")) else others).append(path)
            break
    return line + " " + " ".join(typed("./" + f if f.startswith("-") else f) for f in files) if files else "", others
