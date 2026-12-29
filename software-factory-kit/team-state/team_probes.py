"""Traits and probes: what went wrong before is a table, and the next card is held to it. A trait is a word a card carries
(`once`: something that must happen one time); a probe is a question the trait brings, and the report and the verdict answer
each one. The table, the words that propose a trait, and what a project adds to both stand here. A project's own part is the
setting group `probes`; team_settings writes it. Nothing here reads or writes a card: the callers hand one in and keep the answer."""
import re

from team_core import HUB, Refused
from team_settings import GROUPS, no_tests, save, settings

MAX = 6              # the most probes one trait holds: a longer list is answered without thought
OWN_TRAITS = 20      # the most traits a project adds
QUESTION = (15, 300)   # the shortest and the longest question
ANSWER = (12, 1000)  # the shortest and the longest answer
PATTERNS_MAX = 60    # the most words or paths of its own a project gives one trait

# trait: (what it is, its questions). The number of a question is its place, so a question is never moved or taken out: a new
# one goes to the end, and one that is not wanted any more becomes None. A project's own questions are numbered apart (once-own1).
TRAITS = {
    "once": ("a call or an action that must happen one time", (
        "The other side takes the request and the connection drops before its answer: does the action happen twice, or not at all?",
        "The caller is killed between the action and its record: what does the next run do?",
        "The same request comes in twice: is the second one recognised?")),
    "limit": ("a number that is refused or enforced", (
        "One under, exactly at and one over the limit: what happens at each?",
        "On every way in (page, command, file, direct call): who refuses it?",
        "Zero, a negative number and no number at all: what happens?")),
    "waits": ("waiting, timers, retries", (
        "The other side hangs instead of failing: when does the wait end, and what is said then?",
        "The computer is slow, short of memory or its clock jumps: does anything, a stand-in included, judge by a tight time or by it?",
        "A test failed now and then: what did each red run show by itself, how many runs in a row passed, and under what load?",
        "What the product does by itself (a timer): does each stand-in tell it from a caller's call, and which tests count calls?",
        "The longest wait that the product itself is allowed: does the time limit of each test cover it?",
        "A made-up clock: does it go on only when the code under test sleeps again, and never after a short real pause?")),
    "deletes": ("removing or overwriting", (
        "It is stopped half way: what is left, and can it be run again?",
        "Something lies there that this work did not make: is it kept?",
        "Somebody else writes there at the same moment: whose work is lost?",
        "Which call that cannot be undone trusts one answer? What second source shows that the thing is ours?")),
    "secret": ("keys, passwords, tokens", (
        "Search every output, error, log and record and the list of processes for the secret: where does it show?",
        "The secret is missing, wrong or expired: what is said, and is the secret itself in that message?")),
    "moves_state": ("an upgrade, a migration, a changed format of what is stored", (
        "Does the older version still read what the new one wrote, or say plainly that it cannot?",
        "The way back, walked on a copy: what is lost?",
        "Cut off at each step: does a second run finish it?", "Files recorded from each release, and a made-up next one with a field and a kind nobody knows: which test reads them?")),
    "advice": ("a message that names a next step", (
        "The step typed exactly as it is shown, as an ordinary user on an installed system: does it repair the fault?",)),
    "two_users": ("used or run by more than one user", (
        "Walked through as each of the users: who cannot finish?",
        "What one user writes: can the other read it when they should, and not when they should not?")),
    "parallel": ("many callers or roles at once", (
        "Two do it at the same moment: is anything lost or done twice?",
        "Many wait at once: does each get its turn?",
        "A place, reserve or lock is given back and the caller leaves at the first wait of that: is it still given back?")),
    "reads_format": ("reads a language or a format", (
        "Compared value by value with a reference (the format's own parser) on real files: where do they differ?",
        "Which forms are refused by name, and does the refusal say the file and the line?",
        "A planted difference: does the comparison find it?")),
}

# What proposes a trait, and nothing else does. trait: (words that propose it alone, pairs: a word of the first list AND one of
# the second in the same text, paths). A * at the end of a word stands for any ending, # for any number. Kept narrow on purpose:
# a wrong proposal costs a person a reason, a missing one is still named by the person who confirms the traits.
PATTERNS = {
    "once": ("exactly once|only once|idempot*|payment*|refund*|webhook*|charge the|charge a|double booking*|twice",
             [("send*|sent|post|posts|submit*|place|places", "email*|e mail*|sms|notification*|order|orders|invoice*|booking*|reminder*|money"),
              ("duplicate*|double", "order*|email*|request*|charge*|booking*|entry|entries|message*")],
             "*payment*|*webhook*|*checkout*|billing/"),
    "limit": ("rate limit*|quota*|throttl*|at most|no more than|too many|too large|maximum size|maximum length|size limit*|upload limit*",
              [("limit|limits|limited|limiting|cap|capped|maximum|max|minimum|restrict*", "#|per|upload*|size|length|characters|seats|requests|attempts|number")],
              "*ratelimit*|*rate_limit*|*rate-limit*|*throttl*|*quota*"),
    "waits": ("timeout*|time out|times out|timed out|retry|retries|retrying|retried|backoff|back off|poll|polls|polling|timer|timers|debounce*|wait for|waits for|waiting for|cron|heartbeat*",
              [("every|after|wait|waits|delay*", "second|seconds|minute|minutes|hour|hours")],
              "*retry*|*timeout*|*cron*|*scheduler*|*poller*"),
    "deletes": ("delete*|deletion|deleting|overwrit*|purge*|wipe*|erase*|prune*|drop table*|uninstall*|garbage collect*|retention",
                [("remov*|clean*|clear*|drop|drops", "files|folder*|director*|rows|records|table|tables|bucket*|backup*|account|accounts|volume*|expired|snapshot*|cache|caches"), ("archiv*", "old|closed")],
                "*cleanup*|*purge*|*prune*|*retention*"),
    "secret": ("password*|passphrase*|api key*|apikey*|secret*|credential*|private key*|signing key*|encryption key*|ssh key*|access key*|access token*|api token*|refresh token*|bearer token*|oauth",
               [("token|tokens|key|keys|certificate*", "rotat*|sign|signed|signing|login|log in|expire*|encrypt*|vault|auth*|reset"), ("sign in|log in|login", "code|link|account|password*")],
               ".env|.env.*|*secret*|*credential*|*password*|*.pem"),
    "moves_state": ("migrat*|schema change*|upgrade path|upgrade from|roll back|rollback|rolled back|way back|backfill*|backward compatib*|backwards compatib*|storage format*|config format*|old format",
                    [("upgrad*|convert*|renam*|split*|chang*|alter*|move|moves", "schema|database version|database column*|database table*|existing data|existing records|existing rows|existing files|existing users|stored data|cluster|postgres*|mysql|file format")],
                    "migrations/|migrate/|alembic/|*migration*"),
    "advice": ("error message*|warning message*|help text*|next step*|hint|hints|how to fix|what to do|troubleshoot*|getting started|quick start|install guide|installation guide|setup guide",
               [("error|errors|message|messages|warning|warnings|refusal*", "explain*|suggest*|how to|tell|tells|which command|the command"), ("print*|name|names|show*|say|says|suggest*", "the command|which command")],
               "*troubleshoot*|*quickstart*|install.md"),
    "two_users": ("two users|multi user|different users|another user|other users|permission*|multi tenan*|tenant|tenants|access control|as root|sudo|unprivileged|non root|shared folder*|user roles",
                  [("admin*|owner*|manager*|editor*|teacher*", "viewer*|member*|guest*|role|roles|student*|invite*")],
                  "*permission*|*tenant*|*access_control*"),
    "parallel": ("concurren*|in parallel|race condition*|at the same time|at the same moment|at once|simultaneous*|deadlock*|mutex*|semaphore*|thread pool*|multi thread*|job queue*|task queue*|message queue*|lock file|workers",
                 [("two|many|several|multiple", "processes|threads|writers|jobs|callers|clients|instances"), ("lock|locks|locking", "row|rows|record*|process*|file|files|seat*|two|several|holds")],
                 "*concurren*|*job_queue*|*worker_pool*"),
    "reads_format": ("parse|parses|parsed|parser|parsers|parsing|deserial*|grammar|tokenizer|config file syntax",
                     [("import|imports|importing|read|reads|reading|upload|uploads|load|loads|loading|accept|accepts", "csv|json|xml|yaml|toml|xlsx|excel|spreadsheet*|markdown|ical|log lines|log files|parquet"), ("convert*", "csv|json|xml|yaml|markdown|html")],
                     "*parser*|*tokenizer*|parsers/|*.grammar"),
}
# Words that look like one of the above and are none.
IGNORE = ("design token*|token count*|tokens per|limits of the|limits of this|primary key*|foreign key*|arrow key*|key point*|key figure*|key concept*|parallel text*|social worker*|hint of")
DOCUMENTS = ("advice",)   # a card that only writes documents deletes, waits and sends nothing: of its words these traits alone are read
NAME, ID = re.compile(r"[a-z][a-z0-9_]{1,29}\Z"), re.compile(r"([a-z][a-z0-9_]{1,29})-(own)?([1-9][0-9]{0,8})\Z")
BAD = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069\ud800-\udfff]")   # control characters, marks that turn a line round, halves of characters
FORM = re.compile(r"\A\s*<[^<>]*>\s*\Z|<(why|question|the question|what you tried[^<>]*)>")   # a form that was copied and not filled in
SET = f"team.py setting {HUB} --key probes"


def shown(value, most=60):
    """Any value as a short text that is safe to print."""
    text = BAD.sub("?", value if isinstance(value, str) else repr(value) if isinstance(value, (int, float, type(None))) else f"a {type(value).__name__}")
    text = " ".join(text[:4 * most].split())
    return text if len(text) <= most else text[:most] + "..."


def words(text):
    """A text as its words in small letters, a space on both sides: what a pattern is looked for in."""
    return " " + " ".join(re.findall(r"[^\W_]+", text.lower())) + " "


def text_fault(text, sizes, what):
    """Why this is no usable text, or an empty text."""
    if not isinstance(text, str):
        return f"{what} is a text, not {shown(text)}"
    if BAD.search(text):
        return f"{what} holds a control character: {shown(text)}"
    size = len(" ".join(text.split()))
    if not sizes[0] <= size <= sizes[1]:
        return f"{what} has {sizes[0]} to {sizes[1]} characters, this one {size}: {shown(text)}"
    return f"{what} still holds the <...> of the form: {shown(text)}" if FORM.search(text) else ""


def list_fault(value, kind):
    """Why this is no list of words (or paths) that can be looked for, or an empty text."""
    if not isinstance(value, list) or len(value) > PATTERNS_MAX:
        return f"is a list of at most {PATTERNS_MAX} {kind}"
    for x in value:
        if not isinstance(x, str) or BAD.search(x) or len(x) > 100:
            return f"takes texts of at most 100 characters; {shown(x)} is none"
        if len(re.findall(r"[^\W_]", x)) < 2:
            return f"takes {kind} with two letters or more; {shown(x)} would fit nearly everything"
        if kind == "paths" and x.replace("**", "*").count("*") > 2:
            return f"takes paths with at most two *; {shown(x)} has more"
        if kind == "words" and "*" in x.rstrip()[:-1]:
            return f"takes a * at the end of a word only: {shown(x)}"
    return ""


def table():
    """The kit's table with the project's own part, and one sentence for each part of the setting that cannot be read (it counts as empty)."""
    stored, faults = settings().get("probes", {}), []
    if not isinstance(stored, dict):
        faults, stored = [f"probes is no group of settings but {shown(stored)}. Empty it: {SET} --value '{{}}'"], {}

    def part(name, kind=dict):
        value = stored.get(name, kind())
        if isinstance(value, kind):
            return value
        faults.append(f"probes.{name} is {shown(value)}. Empty it: {SET}.{name} --value '{'{}' if kind is dict else '[]'}'")
        return kind()
    faults += [f"probes.{shown(k)} is no part of the group (traits, rows, replaced, words, paths, ignore)" for k in stored if k not in ("traits", "rows", "replaced", "words", "paths", "ignore")][:5]
    names, own, named = {t: what for t, (what, _) in TRAITS.items()}, 0, part("traits")
    for name, what in named.items():
        fault = "" if what == "none" else text_fault(what, (5, 120), "what a trait is")
        own += name not in TRAITS
        if not NAME.match(name) or name == "none" or fault or own > OWN_TRAITS:
            faults.append(f"probes.traits.{shown(name)}: {fault or f'a name of small letters, digits and _, and at most {OWN_TRAITS} of them'}")
        elif what == "none":
            names.pop(name, None)
        else:
            names[name] = what
    every = {f"{t}-{n}": text for t, (_, questions) in TRAITS.items() for n, text in enumerate(questions, 1) if text}
    for one, text in part("rows").items():
        form, fault = ID.match(one), text_fault(text, QUESTION, "a question")
        if form and form[1] not in TRAITS and form[1] not in named:
            faults.append(f"probes.rows.{one}: there is no trait {form[1]}. Name it: {SET}.traits.{form[1]} --value \"<what it is>\"")
        elif not form or not form[2] or fault:
            faults.append(f"probes.rows.{shown(one)}: {fault or 'an own question is numbered <trait>-own<number>'}"
                          + (f". Write it again: {SET}.rows.{one} --value \"<the question>\"" if form and form[2] else ""))
        else:
            every[one] = " ".join(text.split())
    gone = {}
    for old, new in part("replaced").items():
        if new == "none":
            continue
        if isinstance(new, str) and old in every and new in every and old != new and ID.match(old)[1] == ID.match(new)[1]:
            gone[old] = new
        else:
            faults.append(f"probes.replaced.{shown(old)}: {shown(new)} is no other question of that trait, so {shown(old)} is asked as before")
    live = {t: [] for t in names}
    for one, text in every.items():
        if one not in gone and ID.match(one)[1] in live:
            live[ID.match(one)[1]].append((one, text))
    for trait, found in live.items():
        mine = [x for x in found if ID.match(x[0])[2]]
        keep = mine[-MAX:] + [x for x in found if x not in mine][:max(0, MAX - len(mine))]   # what the project learned goes before what the kit ships, and the newest of it first
        left = [x[0] for x in found if x not in keep]
        if left:
            faults.append(f"the trait {trait} holds more than {MAX} questions, so these are not asked: {', '.join(left[:10])}")
        live[trait] = [x for x in found if x in keep]
    lists = {}
    for kind in ("words", "paths"):
        for trait, value in part(kind).items():
            fault = "" if trait in TRAITS or trait in named else "no such trait"
            fault = fault or list_fault(value, kind)
            if fault:
                faults.append(f"probes.{kind}.{shown(trait)} {fault}")
            else:
                lists[kind, trait] = value
    ignore = part("ignore", list)
    fault = list_fault(ignore, "words")
    if fault:
        faults.append(f"probes.ignore {fault}")
    return {"names": names, "every": every, "gone": gone, "live": live, "lists": lists, "ignore": [] if fault else ignore, "faults": faults}


def faults():
    """What in the setting group cannot be read, one sentence each: for the doctor. Such a part counts as empty."""
    return table()["faults"]


def rows():
    """The whole table as it holds now: [(trait, what it is, [(id, question), ...]), ...]."""
    t = table()
    return [(name, what, t["live"][name]) for name, what in t["names"].items()]


def found(text, phrases):
    """The words of this text (from words()) that fit one of the phrases, as they stand there, or an empty text."""
    for phrase in phrases:
        if phrase == "#":
            hit = re.search(r" (\d\w*)(?= )", text)
            if hit:
                return hit[1]
            continue
        look = words(phrase)[:-1] + ("" if phrase.rstrip().endswith("*") else " ")
        at = text.find(look)
        if at >= 0:
            return text[at + 1:text.index(" ", at + len(look) - 1)]
    return ""


def propose(card):
    """The traits this card may have, each with what in it says so: [(trait, reason), ...] in the order of the table. A proposal,
    never a finding: a person confirms it or strikes it out. Read: title, goal, criteria (texts, or the records of the
    acceptance list), holds and adds; kind `documents` or a card that holds only texts is read for DOCUMENTS alone."""
    if not isinstance(card, dict):
        raise Refused(f"Traits are proposed for a card, not for {shown(card)}")
    t = table()
    several = lambda key: card.get(key) if isinstance(card.get(key), list) else []
    points = [p.get("text") if isinstance(p, dict) else p for p in several("criteria")]
    paths = [p for p in several("holds") + several("adds") if isinstance(p, str) and p.strip()]
    texts = [(where, text) for where, text in [("the title", card.get("title")), ("the goal", card.get("goal"))] + [(f"point {n} of the list", p) for n, p in enumerate(points, 1)]
             if isinstance(text, str)]
    ignored, read = IGNORE.split("|") + t["ignore"], []
    for where, text in texts:
        text = words(text)
        for phrase in ignored:
            text = re.sub(re.escape(words(phrase)[:-1]) + (r"\w*" if phrase.rstrip().endswith("*") else "") + r"(?= )", " _", text)   # a mark no pattern fits, so that the words around it do not join
        read.append((where, text))
    only = card.get("kind") == "documents" or bool(paths) and all(p.lower().endswith((".md", ".rst", ".txt", ".adoc")) for p in paths)
    out = []
    for trait in t["names"]:
        alone, pairs, places = PATTERNS.get(trait, ("", [], ""))
        alone, reason = [x for x in alone.split("|") if x] + t["lists"].get(("words", trait), []), ""
        for where, text in read if not only or trait in DOCUMENTS or ("words", trait) in t["lists"] else []:
            hits = [found(text, alone)] if found(text, alone) else next(([a, b] for a, b in ((found(text, x.split("|")), found(text, y.split("|"))) for x, y in pairs) if a and b), [])
            if hits:
                reason = f"{where} says " + " and ".join(f'"{shown(h)}"' for h in hits)
                break
        places = [x for x in places.split("|") if x] + t["lists"].get(("paths", trait), [])
        for path in paths if not reason and places else []:
            fits = [p for p in places if not no_tests([path.lower()[:300]], [p.lower().replace("**", "*")])]
            if fits:
                reason = f"the card changes {shown(path, 100)}, which fits {shown(fits[0])}"
                break
        if reason:
            out.append((trait, reason))
    return out


def probes_of(traits):
    """The questions of these traits: [(id, question), ...], each once, in the order of the table. An unknown trait is refused."""
    t = table()
    if not isinstance(traits, (list, tuple)):
        raise Refused(f"The traits of a card are a list, not {shown(traits)}")
    unknown = [x for x in traits if not isinstance(x, str) or x not in t["names"]]
    if unknown:
        raise Refused(f"{', '.join(shown(x) for x in unknown[:5])}: no such trait. The traits: " + "; ".join(f"{n} ({what})" for n, what in t["names"].items())
                      + f". A trait of this project: {SET}.traits.<name> --value \"<what it is>\"")
    return [probe for name in t["names"] if name in traits for probe in t["live"][name]]


def answers(texts, ids):
    """The answers of a hand-over to these probes. `texts`: what --probe was given; `ids`: the ids, or the (id, question) pairs
    kept on the list. Returns the fields of the record: probes {id: {"tried" or "not_here": text}}, attacked and not_attacked
    (texts filled from them; `attacked` is empty when nothing was tried). Without probes and answers: no fields."""
    asked, known = {}, None
    for one in ids or []:
        name, question = (one[0], one[1]) if isinstance(one, (list, tuple)) and len(one) == 2 else (one, None)
        if question is None:
            known = known or table()["every"]
            question = known.get(name, "") if isinstance(name, str) else ""
        asked[str(name)] = shown(question, QUESTION[1])
    form = lambda one: f'--probe "{one}=<what you tried, and what happened>" or --probe "{one}=not here: <why>"'
    got = {}
    for text in texts or []:
        one, sign, said = text.partition("=") if isinstance(text, str) else (shown(text), "", "")
        one, said = one.strip(), said.strip()
        if one not in asked:
            raise Refused(f"{shown(one)} is no probe of this task" + (f"; its probes: {', '.join(asked)}. One answer: {form(next(iter(asked)))}" if asked else ", which has none: leave --probe out"))
        if one in got:
            raise Refused(f"The probe {one} is answered twice. Give one answer that holds both")
        why = re.match(r"not here\b[\s:,.;-]*(.*)", said, re.I | re.S)
        fault = "the = is missing" if not sign else text_fault(why[1], (8, ANSWER[1]), "the why of a not here") if why else text_fault(said, ANSWER, "an answer")
        if fault:
            raise Refused(f"The probe {one} ({asked[one]}) has no answer that can be read: {fault}. The form: {form(one)}")
        got[one] = {"not_here" if why else "tried": " ".join((why[1] if why else said).split())}
    missing = [one for one in asked if one not in got]
    if missing:
        raise Refused(f"{len(missing)} of {len(asked)} probes of this task have no answer: " + "; ".join(f"{one}: {asked[one]}" if asked[one] else one for one in missing)
                      + f". Add for each: {form(missing[0])}")
    line = lambda kind: "; ".join(f"{one}: {said[kind]}" for one, said in got.items() if kind in said)
    return {"probes": got, "attacked": line("tried"), "not_attacked": line("not_here") or "none of the probes was left out"} if asked else {}


def add_row(trait, text, replaces=None):
    """Add a question of this project to a trait and return its id. A full trait asks which one it replaces. No id is ever given a second time."""
    t = table()
    if not isinstance(trait, str) or trait not in t["names"]:
        probes_of([trait])   # refuses, with the traits there are
    broken = [f for f in t["faults"] if f.startswith(("probes is no", "probes.rows", "probes.replaced"))]
    if broken:
        raise Refused(f"No question is added while the table cannot be read whole: {broken[0]}")
    fault = text_fault(text, QUESTION, "a question")
    if fault:
        raise Refused(f"The probe is not written: {fault}")
    text, live = " ".join(text.split()), t["live"][trait]
    same = [one for one, old in live if words(old) == words(text)]
    if same:
        raise Refused(f"The trait {trait} asks this already: {same[0]}")
    now = "; ".join(f"{one}: {old}" for one, old in live)
    if replaces and replaces not in dict(live):
        raise Refused(f"{shown(replaces)} is no question of the trait {trait}. Its questions: {now}")
    if len(live) >= MAX and not replaces:
        raise Refused(f"The trait {trait} holds {MAX} questions, the most there can be. Name the one this replaces with --replaces <id>: {now}")
    cfg = settings()
    group = cfg.setdefault("probes", {})
    used = [int(ID.match(one)[3]) for one in t["every"] if one.startswith(f"{trait}-own")]
    new = f"{trait}-own{1 + max(used, default=0)}"
    group.setdefault("rows", {})[new] = text
    if replaces:
        group.setdefault("replaced", {})[replaces] = new
    save(cfg)
    return new


def probes_setting(parts, value):
    """The check of a key probes.<part>.<name>. Questions are added by add_row, so that an id never changes its meaning."""
    part, name, t = parts[1], parts[2] if len(parts) == 3 else "", table()
    stored = settings().get("probes")
    now = stored.get(part) if isinstance(stored, dict) else None
    if len(parts) == 2 and part == "ignore":
        fault = list_fault(value, "words")
    elif len(parts) == 2 and part in ("traits", "rows", "replaced", "words", "paths"):
        fault = "" if value == {} and now is not None and not isinstance(now, dict) else "is set by the names under it; the whole is emptied only when it cannot be read"
    elif len(parts) == 3 and part == "traits":
        fault = "" if value == "none" else text_fault(value, (5, 120), "takes what the trait is, or none (not used here):")
        if not NAME.match(name) or name == "none" or name not in t["names"] and name not in TRAITS and value != "none" and len(set(now if isinstance(now, dict) else ()) - set(TRAITS) - {name}) >= OWN_TRAITS:
            fault = f"needs a name of small letters, digits and _, and a project has at most {OWN_TRAITS} traits of its own"
    elif len(parts) == 3 and part in ("words", "paths"):
        fault = list_fault(value, part) if name in t["names"] else f"names no trait; the traits: {', '.join(t['names'])}"
    elif len(parts) == 3 and part == "rows":
        mend = ID.match(name) and ID.match(name)[2] and isinstance(now, dict) and name in now and name not in t["every"]
        fault = text_fault(value, QUESTION, "a question") if mend else f"is not set by hand. A new question: team.py lesson {HUB} --as probe --trait <trait> --text \"<question>\", with --replaces <id> in place of another"
    elif len(parts) == 3 and part == "replaced":
        trait = ID.match(name)[1] if name in t["every"] else ""
        fault = "" if value == "none" and isinstance(now, dict) and name in now and len(t["live"].get(trait, [])) < MAX else f"takes only none, which asks a replaced question again, and only while its trait holds fewer than {MAX}"
    else:
        fault = "is no key of this group: probes.traits.<name>, probes.words.<trait>, probes.paths.<trait>, probes.ignore"
    if fault:
        raise Refused(f"{shown('.'.join(parts))} {fault}")


def probes_lines():
    """The group as team.py settings prints it."""
    t = table()
    out = [f"The traits of a card and the questions (probes) each brings. Another word for a trait: {SET}.words.<trait> --value '[\"<word>\"]' (also .paths.<trait>); a word that means none: .ignore; "
           "a trait of this project: .traits.<name> --value \"<what it is>\", or none to leave one out:"]
    for name, what, probes in rows():
        out += [f"  {name} ({what})" + "".join(f"; own {kind}: {', '.join(map(shown, t['lists'][kind, name]))}" for kind in ("words", "paths") if t["lists"].get((kind, name)))]
        out += [f"    {one}: {text}" for one, text in probes] or [f"    no question yet: team.py lesson {HUB} --as probe --trait {name} --text \"<question>\""]
    if t["ignore"]:
        out.append(f"  not read as a trait: {', '.join(map(shown, t['ignore']))}")
    return out + [f"  replaced: {old} by {new}" for old, new in t["gone"].items()] + [f"  NOT READ {shown(fault, 400)}" for fault in t["faults"]]


GROUPS["probes"] = (probes_setting, probes_lines)
