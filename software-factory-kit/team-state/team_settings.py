"""The settings of a project, in one place: every key, its default, its check, and the one writer of config.json.
Every module reads a setting through config() or setting(); nothing else opens the file."""
from team_core import HUB, ROOT, Refused, dump, emit, journal, load, records, there
import json
import re
from pathlib import Path


STANDARD_DOCS = {"README.md": "release-docs", "docs/GUIDE.md": "release-docs", "CHANGELOG.md": "release-docs",
                 "docs/TASKS.md": "release-docs", "docs/PRD.md": "product-manager", "docs/ARCHITECTURE.md": "product-manager"}


def config():
    """The settings. A settings file that names no code host gives "unknown", never "local": an unknown host keeps
    the second-account approval, and the coordinator owes the missing setting."""
    stored = settings()
    return {**DEFAULT_CONFIG, **({"host": "unknown"} if stored or (ROOT / "config.json").exists() else {}), **stored}   # the defaults are those of the one table, SETTINGS


def tracker():
    """Where plans, reports and verdicts of a task are posted: "issues" (the code host's issues) or "none" (notes on the card)."""
    return config().get("tracker") or "none"


def limit_split(problems):
    """With an owner's limit: the plan problems that name a task inside it, and how many lie outside it."""
    import re
    only = limit_tasks()
    inside = [p for p in problems if not only or (re.match(r"task (\S+)", p) or [None, None])[1] in only]
    return inside, len(problems) - len(inside)


def limit_tasks(cards=None):
    """The tasks of the owner's limit and everything they need, however far back. Empty when no limit is set."""
    only = set(config().get("only") or [])
    if not only:
        return only
    needs = {c["task"]: c.get("needs") or [] for c in (records("card") if cards is None else cards)}
    todo = list(only)
    while todo:
        for need in needs.get(todo.pop(), []):
            if need not in only:
                only.add(need)
                todo.append(need)
    return only


def auto():
    return config().get("schedule", "coordinator") == "auto"


def limit(name):
    """schedule_build: cards one builder may have in build at once; schedule_review: in review. The value and its default come from the table."""
    return setting(f"schedule_{name}")


def host(cfg):
    """The code host of these settings. A settings file that names none is "unknown", never "local"."""
    return cfg.get("host") or ("unknown" if (ROOT / "config.json").exists() else "local")


def settings():
    return load(f"{ROOT}/config.json") if there("config.json") else {}


def numbers(path, newer=""):
    """The places of each class of heavy work as this file names them, or as the settings of the shared copy do (`newer`, their text) when another folder changed them. 0: the default of gate.sh."""
    checks = (json.loads(newer) if newer else load(path)).get("checks") or {}
    return " ".join(str(v if type(v) is int and v >= 0 else 0) for v in (checks.get(k, 0) for k in ("parallel", "light", "database_parallel", "short_parallel", "workers")))


def landed_form(by, task="NN", branch="", commit="<merge commit>", head="<the commit of the PASS>", documents=False):
    """The command that records a merge, with every option this project's record needs: the one place that prints it, so what is
    printed is accepted once its <...> are filled in. `branch`: the development branch when none is named."""
    cfg = settings()
    branch = branch or cfg.get("merge", {}).get("dev") or "dev"
    owner = not documents and branch == main_name() and cfg.get("main_after", "release") != "task"
    return (f"team.py landed {by} {task} --branch {branch}{'' if host(cfg) == 'local' else ' --pr N'} --commit {commit}"
            + (" --for documents" if documents else f" --head {head}") + (' --owner-said "<the owner\'s words>"' if owner else ""))


def main_name():
    """The name of the main branch of this project (setting merge.main). Never assume it is called main."""
    return settings().get("merge", {}).get("main", "main")


def has_role(role):
    """True when the project has this role: it is configured, or its chat has recorded a status."""
    return role in settings().get("roles", {}) or (ROOT / f"status/{role}.json").exists()


DEPTHS = ("light", "standard", "deep")


# The default never list: renting, starting, stopping or deleting a server, and spending money. A list of patterns cannot see
# every such command; it stops the usual ones, and the rule in the rules file stays in force for the rest.
NEVER = [r"\b(aws|awscli|gcloud|az|doctl|hcloud|linode-cli|oci|scw|vultr-cli|flyctl|fly|heroku)\b[^|;&]*\b(create|run-instances|start|stop|delete|destroy|terminate|resize|scale|launch|deploy|purchase|reboot)\b",
         r"(?:^|[|;&(`]\s*|\b(?:ba|z|da|k)?sh\s+(?:-\w+\s+)*-\w*c\s+[\"'])(?:(?:sudo|uvx|pipx\s+run|python3?\s+-m)\s+)?(?:\S*/)?(vastai|runpodctl|sky|modal|brev|pspace|paperspace|gradient|tnr|dstack|jl|cwic|nebius|yc|prime|lambda-cloud|verda|datacrunch)\s([^|;&]*\s)?(create|start|stop|launch|rent|deploy|run|up|serve|apply|resume|reserve|provision|terminate|destroy|delete|remove|down|kill)\b",   # rental of graphics processors
         r"\bcurl\b(?=[^|;&]*\b(runpod\.io|vast\.ai|lambdalabs\.com|lambda\.ai|paperspace\.com|modal\.com|coreweave\.com|jarvislabs\.ai|datacrunch\.io|nebius\.cloud)\b)[^|;&]*\s(-X\s*(POST|PUT|PATCH|DELETE)|--request(?: |=)(POST|PUT|PATCH|DELETE)|-d|--data\S*|--json)\b",
         r"\b(terraform|tofu|pulumi)\s+(apply|destroy|up|import)\b", r"\bkubectl\s+(delete|scale|drain)\s+(node|nodes|deployment|statefulset)\b",
         r"\b(shutdown|reboot|poweroff|halt)\b", r"\bsystemctl\s+(start|stop|restart|enable|disable|poweroff|reboot)\b",
         r"\bdocker\s+(machine|swarm)\b", r"\b(stripe|paypal)\b[^|;&]*\b(charge|charges|pay|payout|payouts|create)\b"]
def pattern(text):
    """True when the text is a pattern the guard can read."""
    try:
        return bool(re.compile(text))
    except re.error:
        return False


whole = lambda low: lambda v: not isinstance(v, bool) and isinstance(v, int) and v >= low


free = lambda v: True
LIMITS = {name: int(n) for name, n in re.findall(r"(?m)^(\w+)=(\d+)", (Path(__file__).resolve().parent / "limits.sh").read_text())}   # every time limit, from the one table
CHECK_SECONDS = LIMITS["LIMIT_CHECK"]   # the time limit of one check command, where checks.time_limit_seconds names no other
# Every setting this version reads: name: (default, check of a value, what it is). team.py settings prints them, the doctor and
# setup call any other key unknown, and the hooks read one with team.py setting --get <name>.
SETTINGS = {
    "schedule": ("coordinator", lambda v: v in ("auto", "coordinator"), "auto: the tool makes the routine moves; coordinator: the coordinator makes them"),
    "schedule_build": (1, whole(1), "cards one builder may have in build at once"),
    "schedule_review": (2, whole(1), "cards of one builder that may be in review at once"),
    "schedule_small": (3, whole(1), "small cards (depth light, size under small_size) one builder may have in build at once, counted beside schedule_build"),
    "small_size": (200, whole(1), "a card of depth light whose size is under this many lines is a small card"),
    "heavy": ([], lambda v: isinstance(v, list) and all(isinstance(x, str) and x.strip() and pattern(x) for x in v),
              "patterns a heavy command begins with; such a command takes a place in the queue of the computer: the guard refuses one typed bare and names checks.sh run -- <command>; the full check commands are heavy without being listed"),
    "counters": ({}, lambda v: isinstance(v, dict) and all(isinstance(x, str) and x.strip() and pattern(x) for x in v.values()), "files that every task may change by a rule, for example a shared list with a number: counters.<path> = a pattern of the lines that may change or go. Such a file is held by no card against another"),
    "schedule_order": ({}, lambda v: isinstance(v, dict), "for a lane, the order in which its cards start: schedule_order.<lane> = \"id,id\""),
    "wait_limit_minutes": (30, whole(1), "after this many minutes with the coordinator, any role's run of the scheduler makes the routine hop itself"),
    "idle_minutes": (45, whole(1), "after this many minutes without a turn and without a record, a role that holds a task in work is an owed action of the coordinator"),
    "hold_limit": (3, whole(0), "how many times in a row the stop hook holds a turn before it lets the turn end"),
    "rules_max": (25, whole(1), "the most rules (accepted lessons) in force at once; one more needs one retired"),
    "depth_default": ("standard", lambda v: v in DEPTHS, "the depth of a card that names none: light, standard or deep"),
    "depth": ({}, lambda v: isinstance(v, dict), "the depth table: depth.<depth>.<duty> = yes|no"),
    "risk": ({}, lambda v: v == {}, "what makes a card deep whatever depth was typed: risk.money, risk.data, risk.machine, risk.access = a list of paths, component:<name>, trait:<name>"),
    "proof": ("count", lambda v: v in ("count", "risk"), "count: each card has as many planted faults as its depth asks for; risk: beside these, one for every point that touches a risk (the table risk, or its words) or failed once, and three of the reviewer among the others"),
    "rethink_after": (3, whole(1), "after this many verdicts NOT PASS on one task its builder writes the design anew, with the one cause, before it reports again"),
    "urgent_minutes": (5, whole(1), "an urgent card that nobody began after this many minutes goes to a free role of the same kind; where none is free, the coordinator owes it"),
    "never": (NEVER, lambda v: isinstance(v, list) and all(isinstance(x, str) and x.strip() and pattern(x) for x in v),
              "command patterns the guard refuses for every role (the owner's standing rules); a list of regular expressions"),
    "tracker": ("none", lambda v: v in ("issues", "none"), "issues (the issues of the code host) or none (notes on the task card)"),
    "host": ("local", lambda v: isinstance(v, str) and bool(v.strip()), "the code host: local, or the name of the host; any other than local needs a second account's approval"),
    "disk_floor_gb": (10, whole(0), "the free disk in GB under which no check and no heavy run starts (the smaller of this and a twentieth of the disk); 0 turns it off"),
    "private": ([], lambda v: isinstance(v, list) and all(isinstance(x, str) and x.startswith("/") and x.strip("/") for x in v),
                "folders of this computer, as absolute paths, that no role reads; the installer with --role writes a deny rule for each into the settings of a role's folder"),
    "build_folders": (["node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".gradle", ".next", "build", "dist", "target", "*.egg-info"],
                      lambda v: isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v),
                      "names of folders that a tool fills again (dependencies, builds): what git ignores inside them keeps no working copy; every other ignored file does"),
    "probes": ({}, lambda v: v == {}, "the traits of a card and the questions they bring: the project's own traits, words and questions"),
    "usage_probe": ("", lambda v: isinstance(v, str), "the project's own command that prints how much of the product's usage limit is used, in percent, and if known when it starts anew: 83 2030-01-31 18:00 (UTC)"),
    "usage_finish_at": (80, whole(1), "from this percentage of the usage limit on nothing new starts and what is finished is landed"),
    "usage_save_at": (95, whole(1), "from this percentage of the usage limit on every role saves and rests"),
    "wait_seconds": (0, whole(0), "how long the stop hook waits for a record before it lets a turn end"),
    "owner_items_max": (5, whole(1), "the most open questions for the owner at once"),
    "qa_every": (5, whole(0), "a test of the whole product is owed after this many done tasks; 0: never"),
    "main_after": ("release", free, "when done tasks go to the main branch"),
    "publish": ({}, lambda v: isinstance(v, dict), "the health page for people who are elsewhere: publish.command, publish.url"),
    **{name: (default, lambda v, d=default: isinstance(v, type(d)), what) for name, default, what in (
        ("merge", {}, "the names of the branches: merge.dev, merge.main"), ("profile", "standard", "the kind of project, for the plan checks"),
        ("accounts", {}, "the accounts that write and that review: accounts.builders, accounts.reviewers"),
        ("required_docs", STANDARD_DOCS, "the documents every task records, and the role that records each"),
        ("business_docs", [], "documents for people, checked for plain language"), ("checks", {}, f"the check commands and their runs: checks.quick.<name>, checks.full.<name>, checks.time_limit_seconds ({CHECK_SECONDS}), checks.parallel (heavy runs at once on one computer; 1), checks.database_parallel (runs against a database at once; 1), checks.short_parallel (short runs at once; as checks.light) and checks.short_seconds (a command that ended within this time the last time is short; 120), checks.light (quick checks and light runs at once; processors / 6), "
         "checks.workers (workers one heavy command may start, given to it as KIT_WORKERS; two thirds of the processors, divided by the places), checks.slow_fraction (0.6: a command over this share of the limit is named slow), "
         "checks.full_by (the kinds of role that run the full check: reviewer, merger, qa), checks.full_at (review: a PASS stands on a full run of its commit; train: on the quick one, and the full check is made once for all passed work before it is merged; review), "
         "checks.join (named commands that run first on work that was joined: generated files, types, and the tests of the rules that hold for the whole repository), checks.changed_tests (a command that runs the test files named after it: before the full check it gets every one that the joined work adds or changes), checks.full_wait_minutes (30: waiting full runs together over this, and the cycle names train), "
         "checks.flaky (checks that are run once more, alone, after a time-out), checks.serial_vars (NAME= forms no command may set), "
         "checks.timings_probe, checks.list_probe, checks.limit_probe (the project's own commands that print test times, the tests a command starts, the framework's limit per test), "
         "checks.test_paths (where the tests of the project lie, for a reviewer that writes missing ones: <folder>/ at any depth, a pattern for a file name, or a path from the top; the usual names), "
         "checks.clean_first (true: a full check does not start beside files that git ignores and that lie in no folder of build_folders; false: it names them), "
         "checks.prepare (the project's own command that makes a fresh copy ready to run, by linking or installing what git does not hold; it runs in the top folder of the copy, more than once, and KIT_CODE is the code folder of the role), "
         "checks.fails_probe (a command that gets the output of a test run as $1 and prints the name of each failed test on a line of its own), "
         "checks.passes_probe (the same for each passed test: a planted fault counts as caught only by a test that this command named without the fault), "
         "checks.place (a command that prints the project's own words for the computer it runs on, kept with each full run), "
         "checks.skips_probe (a command that gets the output of a full run as $1 and prints the name of each skipped test on a line of its own), "
         "checks.journeys (a user's ways through the product: {name: {paths, run}}; a joined commit that changes one of the paths needs a recorded pass of that command before the branch moves), "
         "checks.guards (short tests that look at the whole repository, by name: they run in every quick check and on joined work), "
         "checks.ties ({name: {paths, run}}: when a changed file is one of the paths, the quick check runs that command too: a changed query, the tests that install an older database), "
         "checks.install_words (a regular expression for the line with which the product's own installation refuses to go on: a planted fault that it stops before any test runs counts as caught, by that line), "
         "checks.where (local, ci or ci-then-local: where the heavy checks run; checks.where_full, checks.where_database and checks.where_long go before it for one kind; team.py ci sets it), "
         "checks.ci (the machine: repository, workflow, workflow_database, workflow_long, label, prefix check/, parallel 1, jobs, inputs, wait_minutes 15, limit_minutes 60, per_minute, month_most, host github), "
         "checks.needs (what the tests need on every machine: {programs, database, branches}; the name of the file that holds an example password, never the password), "
         "checks.places (a list of words, each a place a joined commit is checked on before it goes to the main branch: a run counts when the place in its record holds the word), "
         "checks.preflight (a list: the project's own commands that touch something the product may guard; team.py preflight prints them)"),
        ("roles", {}, "the roles of the team (team.py role)"), ("project", {}, "the project record (team.py project)"),
        ("only", [], "the owner's limit (team.py only)"), ("only_said", "", "the owner's words for the limit"), ("plan_agreed_for", [], "the tasks of the plan the owner agreed"),
        ("import_fields", {}, "columns of an imported plan and the card fields they fill (import_fields.after: the column that only orders the work)"), ("rules", "", "the file that holds the team rules"),
        ("docs", {}, "where the kit's documents live in this project"), ("size", {}, "the size rule: size.limit, size.include; size.findings_max: the most findings of the architecture check one record keeps (5,000)"),
        ("work", {}, "the tasks under way: work.open_max (how many may be started and not Done before the tool starts no new one; two for each builder), "
         "work.still_hours (3: so many hours of recorded work without a closed task, and the project is said to stand still), "
         "work.batch_most and work.batch_minutes (8 and 120: a candidate of the merge role takes no more tasks when it holds so many, or when its first one has waited so long), "
         "work.needs_from (done: a card starts when the tasks it needs are Done; review: when they are reported and in review, and it closes after them; pass: after a current independent PASS on the reported commit; default done), "
         "work.ahead (no; yes: while a card is reviewed the merge role joins and tests it and the owners of the documents write from its report), "
         "work.stack_max (3: so many unfinished cards may stand on each other when a card starts on reported code), "
         "work.reach (must: no PASS on a code card that does not say how a user reaches what it built, the field reach of a card; note)"),
        ("readiness", {}, "what has to be true before the plan is agreed, before a task starts and before a merge (team.py ready): readiness.hold (yes: these wait for it; no: it is only shown), readiness.topics (the project's own rows)"),
        ("prices", {}, "what a million tokens cost, for team.py usage: prices.<model> = {input, cache_write, cached, output}, prices.currency"),
        ("lists", {}, "the acceptance lists: lists.ahead (2: the list of a card is owed while at most so many tasks not begun stand in a row before it; 0: only once its card waits for nothing else), lists.writer and lists.checker (one role or a list of roles each; the same role is never in both: who writes a list and who checks it; the product manager, and the coordinator)"),
        ("agents", {}, "the agents: agents.definition (note; must: an agent that lacks one of the twelve parts of the definition starts no work, and each hand-over says how sure it is)"),
        ("owner", {}, "the owner's words: owner.typed (note; must: a yes to money, to a permission or to the main branch is recorded only when the owner typed it in the chat of the coordinator)"),
        ("help", {}, "help for a long task: help.build_hours (4) and help.review_hours (3): after so many hours its holder names a part that another chat can take; help.silent_minutes (30): after so many minutes without a sign a chat that holds a card is woken once, then named to the coordinator; 0 turns one off"),
        ("paused", {}, "the owner's pause (team.py pause)"))},
    "wake": ({}, lambda v: v in ("", "runner", "person") or isinstance(v, dict), "what starts the turn of a role when work arrives: runner (run.sh runs), person (a person starts every turn), or wake.command (the project's own command wakes a chat); wait_seconds needs none of it"),
}

# The defaults every reader of the whole settings gets (config()): taken from the table, never written a second time.
def wake_lack(cfg):
    """Why no role is woken when work arrives for it, or "". Doctor, the page and the list for a person all ask here."""
    ran = (ROOT / ".runner").exists() and (ROOT / ".runner").read_text().strip()
    return "" if str(cfg.get("wait_seconds") or "0") not in ("0", "") or cfg.get("wake") or ran else "nothing wakes a role when work arrives"


def wakes_chats():
    """Does something of the project wake a chat, so that waking one is the coordinator's own action? A person who starts every turn is no such thing: a silent chat then stands in the list for a person."""
    return setting("wake") not in ({}, "", "person")


DEFAULT_CONFIG = {name: SETTINGS[name][0] for name in ("required_docs", "roles", "host", "accounts", "business_docs")}
GROUPS = {}   # a group of settings with its own table: name -> (check(parts, value), lines()). The owner of the table registers it.


def save(cfg):
    """The one place that writes config.json."""
    dump("config.json", cfg)


def setting(name):
    """The value of one setting of the table; its default when it is not set or not a value it takes."""
    value = settings().get(name, SETTINGS[name][0])
    return value if SETTINGS[name][1](value) else SETTINGS[name][0]


def work(name, default):
    """One value of the group `work`, or the default where it is not set or no whole number."""
    value = setting("work").get(name)
    return value if whole(1)(value) else default


TEST_PATHS = ["test/", "tests/", "__tests__/", "spec/", "specs/", "e2e/", "test_*", "*_test.*", "*.test.*", "*.spec.*", "conftest.py"]


# What begins a test, in the languages whose tests are written in a form; a helper in the same folder has none of it.
BEGINS = re.compile(r"""^\s*(?:async\s+)?def\s+test(?![a-z])|\bclass\s+\w*Tests?\b|\bclass\s+Test|@\w*Test\b|\b(?:it|test|describe|specify|scenario|context|suite)(?:\.\w+)*\s*(?:\(|["'])|\bfunc\s+(?:Test|Benchmark|Fuzz|Example|test)
    |\#\[(?:\w+::)*test\b|\bTEST(?:_\w+)?\s*\(|\[(?:Fact|Theory|Test|TestMethod|TestCase)\b|\bfunction\s+test""", re.M | re.X)

# What takes a test out of the run though its text stays, and what a test says yes or no with.
SKIPS = re.compile(r"""\b(?:it|test|describe|context|suite|specify)\.(?:\w+\.)*(?:skip|todo|fixme|only)\b|\b(?:xit|xtest|xdescribe|xcontext|xspecify|xscenario)\b
    |@(?:\w+\.)*(?:skip|skipif|skipIf|skipUnless|xfail|expectedFailure|Disabled|Ignore)\b|\b(?:pytest|self|t|b)\.(?:skip|skipTest|Skip|Skipf|SkipNow|xfail)\(
    |^pytestmark\s*=.*\b(?:skip|skipif|xfail)\b|\#\[ignore|\[Ignore\b|\bSkip\s*=\s*"|\bGTEST_SKIP\b|\bmarkTestSkipped\b|^skip\b|@(?:skip|ignore|wip)\b""", re.M | re.X)
ASSERTS = re.compile(r"\w*assert\w*\b|\bexpect\w*\b|\bshould\b|\b(?:EXPECT|ASSERT|CHECK|REQUIRE)\w*\(|\brequire\.\w|\b[tb]\.(?:Error|Fatal|Fail)", re.I)


def matches(path, pattern):
    """Is this file meant? A folder is written with its last slash; a pattern without a slash is compared with the name of the file alone."""
    import fnmatch
    return "/" + pattern.lstrip("/") in "/" + path if pattern.endswith("/") else fnmatch.fnmatch(path if "/" in pattern else path.rsplit("/", 1)[-1], pattern)


def no_tests(paths, where=None):
    """Those of these files that are no test: outside checks.test_paths, or the usual names where the project names none. The verdict and the guard ask here."""
    where = where or setting("checks").get("test_paths") or TEST_PATHS
    return [path for path in paths if not any(matches(path, p) for p in where)]


def setting_check(key, value):
    """Refuse a key this version does not read, a value the table does not take, and a key of a group that its table does not hold."""
    top = key.split(".")[0]
    if top in ("project", "roles", "only", "only_said", "paused", "plan_agreed_for"):
        raise Refused(f"{top} has its own command (team.py project, role, only, pause)")
    if top == "required_docs" and "." in key:
        known = set(settings().get("roles", {})) | {p.stem for p in (ROOT / "status").glob("*.json")} | {HUB, "product-manager", "release-docs", "infra", "qa", "merger", "investigator"}
        if value not in known and value != "none":
            raise Refused(f"The value of {key} is the role that records this document, one of {sorted(known)}, or none: the project does not want this document")
    if top not in SETTINGS:
        raise Refused(f"{top} is not a setting this version reads. team.py settings lists every one")
    if top in GROUPS and "." in key:
        return GROUPS[top][0](key.split(".", 1 if top == "prices" else -1), value)
    if "." not in key and not SETTINGS[key][1](value):
        raise Refused(f"{key} is {SETTINGS[key][2]}. '{value}' is not a value it takes (now: {json.dumps(setting(key))})")
    if key == "checks.preflight" and not (isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)):
        raise Refused('checks.preflight is a list of commands: --value \'["<command>", "<command>"]\'')
    if key == "checks.full_by" and not (isinstance(value, list) and value and all(isinstance(v, str) for v in value)):
        raise Refused('checks.full_by is a list of kinds of role: --value \'["reviewer", "merger", "qa"]\'')
    if key == "checks.test_paths" and not (isinstance(value, list) and value and all(isinstance(v, str) and v.strip("*/. ") for v in value)):
        raise Refused('checks.test_paths is a list of folders and patterns: --value \'["tests/", "test_*.py"]\'')
    words = {**{f"checks.where{k}": ("local", "ci", "ci-then-local") for k in ("", "_full", "_database", "_long")}, "work.needs_from": ("done", "review", "pass"), "work.reach": ("note", "must"), "work.ahead": ("yes", "no")}
    if key in words and value not in words[key]:
        raise Refused(f"{key} is {' or '.join(words[key])}, not {value}")
    if top == "work" and key not in words and (key.split(".")[1:] not in (["open_max"], ["still_hours"], ["batch_most"], ["batch_minutes"], ["stack_max"]) or not whole(1)(value)):
        raise Refused(f"work.open_max, work.still_hours, work.batch_most, work.batch_minutes and work.stack_max are whole numbers, 1 or more; {key} = '{value}' is none of that")
    if key == "checks.guards" and not (isinstance(value, dict) and all(isinstance(v, str) and v.strip() for v in value.values())):
        raise Refused('checks.guards names short tests that look at the whole repository, each with its command: --value \'{"rules": "<command>"}\'')
    if key in ("checks.journeys", "checks.ties") and not (isinstance(value, dict) and all(isinstance(v, dict) and isinstance(v.get("run"), str) and v["run"].strip() and isinstance(v.get("paths"), list) and v["paths"]
                                                                         and all(isinstance(p, str) and p.strip() for p in v["paths"]) for v in value.values())):
        raise Refused(('checks.ties names each kind of file and the command that has to run when one changes: --value \'{"queries": {"paths": ["db/", "*.sql"], "run": "<command>"}}\'') if key == "checks.ties" else 'checks.journeys names each way of a user through the product, the files that can break it and the command that walks it: --value \'{"checkout": {"paths": ["src/pay/", "src/cart.py"], "run": "<command>"}}\'')
    if key == "checks.clean_first" and not isinstance(value, bool):
        raise Refused(f"checks.clean_first is true or false, not {value}")
    if key == "checks.full_at" and value not in ("review", "train"):
        raise Refused(f"checks.full_at is review or train, not {value}")
    if key.startswith("checks.") and key.split(".")[1] in ("parallel", "light", "database_parallel", "short_parallel", "short_seconds", "time_limit_seconds", "full_wait_minutes") and not whole(1)(value):
        raise Refused(f"{key} is a whole number, 1 or more. '{value}' is not")


def cmd_settings(a):
    """Every setting this version reads, with its value; then the table of each group."""
    cfg = settings()
    for name, (default, _, what) in SETTINGS.items():
        shown = json.dumps(setting(name)) if not isinstance(default, (dict, list)) or name == "never" and name in cfg else ("set" if cfg.get(name) else "not set")
        print(f"{name} = {shown}{'' if name in cfg else ' (default)'}: {what}")
    print("Change one: team.py setting coordinator --key <name> --value <value>. Read one: team.py setting --get <name>.")
    for name in sorted(GROUPS):
        for line in GROUPS[name][1]():
            print(line)


def cmd_setting(a):
    """The coordinator sets one value of config.json, named by its path with dots; the value is JSON or plain text. With --get, any role reads one."""
    if getattr(a, "get", None) == "host":   # a settings file that names no host is "unknown", never the default
        return print(host(settings()))
    if getattr(a, "get", None):
        node = {**{k: v[0] for k, v in SETTINGS.items()}, **settings()}
        for part in a.get.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        return print("" if node is None or node == {} or node == [] else node if isinstance(node, str) else "\n".join(map(str, node)) if isinstance(node, list) else json.dumps(node))
    if a.role != HUB:
        raise Refused("Only the coordinator changes a setting")
    if not a.key or a.value is None:
        raise Refused("Name the setting and its value: team.py setting coordinator --key <name> --value <value>")
    cfg, was = settings(), json.loads(json.dumps(settings()))
    node = cfg
    parts = a.key.split(".")
    if parts[0] in ("required_docs", "counters", "prices") and len(parts) > 1:   # the rest of the key is a file name, and a file name holds dots
        parts = [parts[0], a.key.split(".", 1)[1]]
    for part in parts[:-1]:
        node = node.setdefault(part, {})
        if not isinstance(node, dict):
            raise Refused(f"{part} is not a group of settings")
    try:
        value = json.loads(a.value)
    except ValueError:
        value = a.value
    setting_check(a.key, value)
    if parts[0] == "required_docs" and "required_docs" not in settings():
        node.update({k: v for k, v in DEFAULT_CONFIG["required_docs"].items() if k not in node})   # adding one keeps the standard six
    node[parts[-1]] = value
    if parts[0] == "required_docs" and value == "none":
        node.pop(parts[-1])
    word = next((w for w in emit("setting-asked", a, was, cfg) if w), {})   # a protection is taken back by the owner alone
    save(cfg)
    journal(a.role, "setting", key=a.key, **word)
    print(f"Setting {a.key} = {json.dumps(value)}")
    emit("setting", a.role, parts)   # the owner of what the setting steers acts on it (documents owed, the scheduler)
