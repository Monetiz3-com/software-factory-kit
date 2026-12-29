"""What did this run of a test prove? One answer for every reader: it PASSED; it FAILED BY NAME, so a test that ran and passed without the fault
failed with it; or NEVER RAN, so whatever was red was the build, the start or the collection, which no test saw. The names come from the project's own
commands (settings checks.fails_probe, checks.passes_probe) or, where it names none, from what the usual test tools print. No output is taken for more than it says."""
import re

from team_core import Refused

PASSED, FAILED, NEVER = "passed", "failed by name", "never ran"
NOBODY = "no test ran"
SETTING = ("let each test print \"PASS <name>\" or \"FAIL <name>\", or the coordinator names the two commands that print the names, one on a line, from the output of a run ($1): "
           "team.py setting coordinator --key checks.fails_probe --value \"<command>\", and the same with checks.passes_probe")
# The words a test tool prints when it was started and ran no test, and those that say that some test did run.
NO_TEST = re.compile(r"(?im)\bran 0 tests\b|\bcollected 0 items\b|\bno tests? (ran|found|to run)\b|\bno test files found\b|^\s*0 passing\b|^running 0 tests\b|^1\.\.0\b")
SOME_TEST = re.compile(r"(?im)\b[1-9]\d* (tests? )?(passed|passing)\b|\bran [1-9]\d* tests?\b|^running [1-9]\d* tests?\b|^--- pass|^ok\s+\S+\s+[\d.]+s\s*$|^ok [1-9]")
# (the test tool, the words of a check command that start it, the lines with which it names a failed test, those with which it names one that passed, how it is made to name them)
# A pair among them: the tool writes the name first and the word for "passed" when the test is over, and what the code prints stands between the two.
PLAIN = "a script that prints PASS and FAIL"
RUNNERS = (
    ("pytest", r"\b(pytest|py\.test|tox|nox)\b", (r"^(?:FAILED|ERROR) (\S+::.+?)(?: - .*)?$", r"^_{3,} (?!ERROR)([\w.\[\]-]+) _{3,}$"), (r"^PASSED (\S+::.+?)$", r"^(\S+::.+?) PASSED\b.*$", r"^(?:\[\w+\] )?(?:\[ *\d+%\] )?PASSED (\S+::.+?)$", (r"^(\S+\.py::\S+) ", r"PASSED(?: +\[ *\d+%\])?")), "pytest -rA"),
    ("unittest", r"\bunittest\b|\bmanage\.py test\b", (r"^(?:FAIL|ERROR): (?!setUpClass|setUpModule|tearDown)(\w+ \((?!unittest\.loader)[^)]*\))",), ((r"^(\w+ \([\w.<>]+\))(?:\n.*)? \.\.\. ", r"ok"),), "python3 -m unittest -v"),
    ("go test", r"\bgo test\b", (r"--- FAIL: (\S+) \(", r"^\s*--- FAIL: (\S+)$"), (r"--- PASS: (\S+) \(", r"^\s*--- PASS: (\S+)$"), "go test -v"),
    ("cargo test", r"\bcargo (nextest|test)\b", (r"^test (\S+) \.\.\. FAILED$", r"^\s+FAIL \[[^\]]*\] (.+)$"), ((r"^test (\S+) \.\.\. ", r"ok"), r"^\s+PASS \[[^\]]*\] (.+)$"), "cargo test"),
    ("jest or vitest", r"\b(jest|vitest)\b", (r"^\s*● (?!Test suite failed)(.+)$", r"^\s*[✕×] (.+?)(?: \(?\d+ ?ms\)?)?$", r"^\s*FAIL\s+(\S+ > .+)$"), (r"^\s*[✓√] (.+?)(?: \(?\d+ ?ms\)?)?$",), "jest --verbose, or vitest run --reporter=verbose"),
    ("mocha", r"\bmocha\b", (r"^\s+✗ (.+)$",), (r"^\s+[✓✔] (.+?)(?: \(\d+ms\))?$",), "mocha --reporter spec"),
    ("node --test", r"\bnode\b.*--test\b", (r"^\s*✖ (?!failing tests)(.+?)(?: \([\d.]+ms\))?$",), (r"^\s*✔ (.+?)(?: \([\d.]+ms\))?$",), "node --test --test-reporter=spec"),
    ("a TAP tool", r"\b(prove|bats|tap)\b", (r"^\s*not ok \d+(?: -)? (?!.*# (?:SKIP|TODO))(.+)$",), (r"^\s*ok \d+(?: -)? (?!.*# (?:SKIP|TODO))(.+)$",), "bats --tap, or prove -v"),
    ("a test tool for the JVM", r"\b(mvnw?|gradlew?)\b", (r"^(?:\[ERROR\] )?\s*(\S+)\s.*<<< (?:FAILURE|ERROR)!", r"^(?!>)(\S+ > .+) FAILED$"), (r"^(?!>)(\S+ > .+) PASSED$", r"^(?:\[INFO\] )?Tests run: [1-9]\d*, Failures: 0, Errors: 0.* in (\S+)$"), "mvn test, or gradle with testLogging { events 'passed', 'failed' }"),
    ("rspec", r"\brspec\b", (r"^rspec (\S+(?::\d+|\[[\d:]+\])(?: # .+)?)$",), (r"^\s{2,}(?!#)(\S.*?)$",), "rspec --format documentation"),
    ("phpunit", r"\bphpunit\b", (r"^\d+\) (\S+::\S+)",), (r"^Test '([^']+)' ended$", r"^Test Passed \((\S+?)\)$"), "phpunit --debug"),
    ("dotnet test", r"\bdotnet test\b", (r"^\s*Failed (\S+) \[",), (r"^\s*Passed (\S+) \[",), "dotnet test --logger \"console;verbosity=detailed\""),
    (PLAIN, r"(?!)", (r"^FAIL(?:ED)?:? +([^\s(].*)$",), (r"^(?:PASS(?:ED)?|ok|OK):? +(?!\[ *\d+%\]|\S+\s+(?:\(cached\)|[\d.]+s\b))([^\s(].*)$",), "print \"PASS <name>\" or \"FAIL <name>\" for each test"))
FILE = re.compile(r"^\S+\.(?:[cm]?[jt]sx?|py|rb|php|go|rs|sh|java|kt|cs)$")   # a file as a whole is no test: it is named when it could not even be read
EXAMPLES = re.compile(r"(?m)^[1-9]\d* examples?, 0 failures")   # rspec names a passed test by an indented line alone, so its own last line has to stand below them


class Unseen(Refused):
    """The command is green without the fault and no test that passed is named: where the same command once named one, that test does not run any more."""


def ended(text, start, word):
    """The names that `start` finds and whose stretch, up to the next name or the closing lines of the tool, ends with this word."""
    marks = [m for m in re.finditer("(?m)" + start, text)]
    close = re.compile(r"(?m)^(?:={20,}|-{20,}|={3,} .* ={3,}|failures:|test result: .*|Ran \d+ tests?\b.*)$")
    out = []
    for m, after in zip(marks, marks[1:] + [None]):
        end = close.search(text, m.end(), after.start() if after else len(text))
        if (after or end) and re.search(f"(?:{word})$", text[m.end():(end or after).start()].rstrip()):   # a run that broke off says nothing of its last test
            out.append(m.group(1))
    return out


def names_in(text, passed=False):
    """[the names of the failed tests], or of the passed ones, as the usual test tools print them."""
    found = []
    for tool, _, failing, passing, _ in RUNNERS:
        if passed and tool == "rspec" and not EXAMPLES.search(text):
            continue
        for form in (passing if passed else failing) if tool != PLAIN or passed or not found else ():   # the plain form would name the failed tests of another tool a second time
            found += [n.strip()[:200] for n in (ended(text, *form) if isinstance(form, tuple) else re.findall("(?m)" + form, text)) if "::" in n or not FILE.match(n.strip().split(" [")[0])]
    if not passed and re.search(r"(?m)^\s*[1-9]\d* failing\b", text):   # mocha numbers them after its count
        found += [n[:200] for n in re.findall(r"(?m)^\s+\d+\) (.+)$", text)]
    return list(dict.fromkeys(found))


def is_one(name, passed):
    """Does the name of a failed test mean one of these passed ones? A tool may name it with its file, its group or its class in one of the two lists and without in the other."""
    if name in passed:
        return True
    return any(name.endswith(("::" + p, " › " + p, " > " + p)) or p.endswith(("::" + name, " › " + name, " > " + name)) or name.startswith(p + ".") or name.endswith(f"({p})") or " # " in name and (name.split(" # ", 1)[1] + " ").endswith(f" {p} ") for p in passed)


def passed_in(text, named=None):
    """The names of the tests that passed in this run: what checks.passes_probe printed, else what the output names."""
    return named if named is not None else names_in(text, passed=True)


def proved(code, text, named, before=()):
    """(one of the four, the names of the failed tests, why). `named`: what checks.fails_probe printed, None where the project names no such command; `before`:
    the names of the tests that the same command ran without the fault, all passed. A red run counts by them alone: whatever else says FAILED (a build step, a message) is no test."""
    said = named if named is not None else names_in(text) if code else []
    if not code:
        empty = NO_TEST.search(text) and not SOME_TEST.search(text)
        return (FAILED, said, "") if said else (NEVER, [], NOBODY) if empty else (PASSED, [], "")
    names = [n for n in said if is_one(n, before)]
    if names:
        return FAILED, names, ""
    return NEVER, [], ("it is red, and " + (f"what its output calls failed ({', '.join(said[:2])}) is no test that passed without the fault, by the names of that run" if said else "its output names no failed test")
                       + ". Either the fault broke the build or the start, which no test saw: plant one with which the project still builds. Or a test failed and one of the two runs does not name it: "
                       "the coordinator names the commands that read the names (checks.fails_probe, checks.passes_probe: team.py setting coordinator --key <key> --value \"<command>\")")


def unnamed(command, named):
    """What to do when a green run names none of the tests that passed: then nobody can say later which of them the fault broke."""
    words = " ".join(command)
    how = next((f"called so that it names them: {how}" for _, start, _, _, how in RUNNERS if re.search(start, words) and not {w for w in how.split() if w.startswith("-")} <= set(command)), "")
    called = not how and any(re.search(start, words) for _, start, *_ in RUNNERS)
    return ("the run without the fault is green and names none of the tests that passed, so nobody can say afterwards that one of them failed. "
            + (f"The test tool can do it, {how}" if how else "It is called so that it would name them, and what it printed is not read as names" if called else f"Let the command {RUNNERS[-1][4]}")
            + ("; or " if named is None else "; checks.fails_probe is named, and ") + "the coordinator names the command that prints the name of each passed test, one on a line, from the output of a run ($1): "
            "team.py setting coordinator --key checks.passes_probe --value \"<command>\"")


def opened(commands, root, deep=3):
    """The commands with what stands behind them: the text of a script of the project that they call, the command that a name of package.json or of a Makefile
    stands for, and what those call. A project mostly names its checks by a script, and the test tool stands only there."""
    from pathlib import Path
    text, seen, found = [commands], set(), commands
    for _ in range(deep if root else 0):
        fresh = []
        for word in dict.fromkeys(re.findall(r"[\w./@:-]+", found)):
            path = Path(root) / word
            if word not in seen and re.search(r"\w", word) and path.is_file() and path.stat().st_size < 200_000:
                fresh.append(path.read_text(encoding="utf-8", errors="replace"))
            seen.add(word)
        for file, call in (("package.json", r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+|run-script\s+)?([\w:.-]+)"), ("Makefile", r"\bmake\s+([\w.-]+)")):
            names = [n for n in re.findall(call, found) if (file, n) not in seen]
            seen.update((file, n) for n in names)
            if names and (Path(root) / file).is_file():
                whole = (Path(root) / file).read_text(encoding="utf-8", errors="replace")
                fresh += [m for n in names for m in (re.findall(rf'"{re.escape(n)}"\s*:\s*"((?:[^"\\]|\\.)*)"', whole) if file == "package.json" else re.findall(rf"(?m)^{re.escape(n)}\s*:.*\n((?:\t.*\n?)*)", whole))]
        if not fresh:
            break
        found = "\n".join(fresh)
        text.append(found)
    return "\n".join(text)


def reads(cfg, seen=(), root=None):
    """Who names the tests of this project: words for a person, or "" when nobody does. `seen`: for each recorded proof how many passed tests its clean run named."""
    checks = cfg.get("checks") or {}
    commands = opened(" ; ".join(str(c) for group in ("quick", "full") for c in (checks.get(group) or {}).values()), root)
    if all(str(checks.get(k) or "").strip() for k in ("fails_probe", "passes_probe")):
        return "the project's own commands (checks.fails_probe, checks.passes_probe)"
    tool = next(((name, how) for name, words, _, _, how in RUNNERS if re.search(words, commands)), None)
    if any(seen):
        return "the output of the test command, as the last proofs show"
    return f"the output of {tool[0]}, where a proof calls it with the names of the passed tests ({tool[1]})" if tool else ""


def doctor_lines(out, cfg, root=None):
    """From the first day: a project whose failed tests nobody can name cannot prove a test, and hears it before the first proof."""
    from team_checks import proofs_of
    from team_depth import DEPTHS, asks
    from team_roles import code_folder
    checks = cfg.get("checks") or {}
    if not (checks.get("quick") or checks.get("full")) or not any(asks(d, "faults") for d in DEPTHS):
        return
    proofs = [p.get("passed") for p in proofs_of()]
    who = reads(cfg, proofs, root or code_folder(None))
    if not who and not proofs:   # nothing was run yet, so nothing is known: the first proof reads the output itself and says what is missing
        return out("NOTE", "which test tool the check commands start is not seen in them, nor in the scripts they call. Nothing is wrong yet: the first proof (team.py prove) reads what the "
                           f"tests print. When it names no passed test, {SETTING}")
    out("ok" if who else "FAULT", f"the failed tests of a run are named by {who}" if who else
        f"nobody can read from the output of the check commands which test passed and which failed, so no planted fault counts as caught: {SETTING}")


def stopped_by(cfg, text, before):
    """The line with which the product's own installation refused to go on with the fault (checks.install_words), when the run without the fault has none; else "". Only
    the project can say which line that is: a build that merely broke is seen by no test."""
    words = str((cfg.get("checks") or {}).get("install_words") or "").strip()
    found = next((line.strip()[:200] for line in text.splitlines() if words and re.search(words, line)), "")
    return "" if not found or any(re.search(words, line) for line in before.splitlines()) else found


def near_limit(cfg, named, took, text):
    """Can the load of a computer have made this run red? Only when it came near a limit of time: its own, by its length against the limit of one test
    (`named`, what checks.limit_probe printed) or of the command, or one inside it, which its text names."""
    from team_settings import CHECK_SECONDS
    checks = cfg.get("checks") or {}
    most = float(named[0]) if named and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", named[0].strip()) else checks.get("time_limit_seconds", CHECK_SECONDS)
    return took >= checks.get("slow_fraction", 0.6) * most or bool(re.search(r"(?i)time[- ]?out|timed[- ]out|deadline exceeded", text))
