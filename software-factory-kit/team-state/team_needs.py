"""How the tool sees that something is ready: one function for each row of the table in team_ready. A look (look_*) finds out what is so on this computer
or at the code host, and returns facts without a name of a computer, a person's folder or a key. A check reads the record of a row and says what it still
lacks, in words that name what helps. Nothing is written here."""
import hashlib
import json
import os
import platform
import re
import shutil

from team_core import ROOT, load, records
from team_roles import code_folder, codex_role, git, kind_of
from team_settings import config, setting

DATA = ("invented", "masked", "real")   # what kind of data an environment holds
HOW = {"gh": "brew install gh (macOS), or see cli.github.com", "git": "brew install git (macOS), apt-get install git (Debian, Ubuntu)", "node": "brew install node (macOS), or see nodejs.org"}
WORKS = ("builder", "reviewer", "merger")   # the kinds of role that need the code host
fields = lambda record, name: [v for k, v in record.get("fields", []) if k == name]
field = lambda record, name: (fields(record, name) or [""])[-1]
parts = lambda text: [p.strip() for p in text.split("|")]


def stored(key):
    path = ROOT / f"ready/{key}.json"
    return load(path) if path.exists() else {}


def content(record):
    """The content an owner's word is about, as a short mark."""
    return hashlib.sha256(json.dumps([record.get("fields"), record.get("waived"), sorted((record.get("seen") or {}).get("accounts") or [])], sort_keys=True).encode()).hexdigest()[:12]


def word_of(key, record):
    word = stored(f"{key}--owner")
    return word.get("owner_said", "") if word.get("content") == content(record) else ""


def origin():
    """The repository this folder shares with, without a name or a key that an address may carry."""
    text = git(code_folder(None) or ROOT, "remote", "get-url", "origin") or git(ROOT, "remote", "get-url", "origin") or ""
    found = re.fullmatch(r"(?:https?://(?:[^/@]*@)?|ssh://(?:[^/@]*@)?|[\w.-]+@)([\w.-]+)(?::\d+)?[:/](.+?)(?:\.git)?/?", text)
    return f"{found[1]}/{found[2]}".lower() if found else "a folder of this computer" if text else ""


hosted = lambda: config().get("host", "unknown") != "local"


def on_github():
    found = re.fullmatch(r"github\.com/([\w.-]+/[\w.-]+)", origin())
    if not found or config().get("host") != "github":
        return None
    from team_host import GitHub
    return GitHub(found[1])


def disputes(record, key):
    """Each contradiction is named with both sides, and settled with whose word it was."""
    done = {t.split(":")[0].strip() for t in fields(record, "settled") if ":" in t}
    return [f"contradiction {n} is not settled ({c}): --field \"settled={n}: <what holds, and who said so>\"" for n, c in enumerate(fields(record, "conflict"), 1) if str(n) not in done]


def options(record, key):
    named, out = [parts(o) for o in fields(record, "option")], []
    if len({p[0] for p in named}) < 2:
        out.append("two ways to build it at least are compared")
    out += [f"the way {p[0]} says no cost, or not where its data lies: --field \"option={p[0]} | <cost for a month> | <where the data lies>\"" for p in named if len(p) < 3 or not all(p[:3])]
    names = [p[0] for p in named]
    return out + [f"{what} names no way of the list ({', '.join(names)})" for what in ("advice", "choice") if field(record, what) and field(record, what) not in names]


def forecasts(record, key):
    have = {n.get("kind") for n in records("note") if n.get("task") == "none"}
    return [f"{what}: team.py note product-manager --kind {kind} --text \"...\"" for kind, what in (("first-use", "when it can be used first"), ("full-release", "when all of it is done"),
                                                                                                   ("estimate", "what it costs, and which costs nobody knows yet")) if kind not in have]


def target(record, key):
    said, here = field(record, "target").lower(), origin()
    return [f"this folder shares with {here or 'no repository'}, and the record names {said}"] if said and said != here else []


def data(record, key):
    """Real data is touched by named roles alone, each in a folder that no other user of its computer reads."""
    kinds, out = [parts(e.replace("=", "|", 1)) for e in fields(record, "place")], []
    out += [f"the place {p[0]} says no kind of data: --field \"place={p[0]}={'|'.join(DATA)}\"" for p in kinds if len(p) < 2 or p[1] not in DATA]
    if any(len(p) > 1 and p[1] == "real" for p in kinds):
        named = [r.strip() for text in fields(record, "roles") for r in text.split(",") if r.strip()]
        out += [] if named else ["real data is used, and no role is named that may touch it: --field roles=<role>,<role>"]
        for role in named:
            seen = stored(f"tools--{role}").get("seen", {})
            if not seen.get("private"):
                out.append(f"{role} may touch real data, and " + ("its folder can be read by other users of its computer: a person runs chmod 700 on the folder of that role, then " if seen else "its computer was not looked at: ")
                           + f"that chat runs team.py ready {role} --topic tools")
    return out


def look_tools(role):
    """What this role finds on its computer. No name of the computer or of a person is recorded."""
    needs = ((setting("checks") or {}).get("needs") or {}).get("programs") or []
    want = ["git", "python3", "bash"] + ["gh"] * (config().get("host") == "github" and kind_of(role) in WORKS) + ["codex"] * codex_role() + [str(n) for n in needs]
    place = str(code_folder(None) or ROOT)
    private = all(any(not os.stat(up).st_mode & 0o077 for up in climb(p)) for p in (place, str(ROOT)))   # one closed folder on the way is enough
    return {"programs": {w: bool(shutil.which(w)) for w in dict.fromkeys(want)}, "system": platform.system(), "shell": os.path.basename(os.environ.get("SHELL", "")) or "unknown", "private": private}


def climb(path):
    path = os.path.realpath(path)
    while True:
        yield path
        if os.path.dirname(path) == path:
            return
        path = os.path.dirname(path)


def tools(record, key):
    return [f"{name} is not on the computer of {record['by']}: a person installs it ({HOW.get(name, 'see its own page')})" for name, there in record["seen"]["programs"].items() if not there]


def look_access(role):
    """Which account this role works with, and how far its sign-in reaches. The key itself is never read."""
    from team_access import reach
    host = on_github()
    return reach(host) if host and kind_of(role) in WORKS else {"asked": "no" if not hosted() or kind_of(role) not in WORKS else "nobody"}


def access(record, key):
    seen, role, accounts = record["seen"], record["by"], config().get("accounts") or {}
    if seen.get("asked") == "no":
        return []
    if seen.get("asked") == "nobody" or not seen.get("account"):
        return [] if key in accepted("access") else [f"the tool cannot see with which account {role} works ({seen.get('why') or 'no tool for this code host'}): sign in, or the owner says that it is right (accept={role})"]
    kind, out = kind_of(role), []
    listed = [n.casefold() for n in accounts.get("reviewers" if kind == "reviewer" else "builders") or []]
    if listed and seen["account"].casefold() not in listed:
        out.append(f"{role} works with an account that is not recorded for its kind: a person signs this chat in with the right one")
    if not seen.get("write"):
        out.append(f"the account of {role} may not write to the repository: the owner of the repository gives it that right")
    if seen.get("wide") and key not in accepted("access"):
        out.append(f"the sign-in of {role} reaches every repository of its account: a person makes one for this repository alone, or the owner accepts it (accept={role})")
    return out


def accepted(topic):
    """The keys the owner accepted as they are, by his word on the topic as a whole."""
    word = stored(f"{topic}--owner")
    return {f"{topic}--{r.strip()}" for text in fields(word, "accept") for r in text.split(",")} if word.get("owner_said") else set()


def look_reviewer(role):
    from team_access import invited
    host, names = on_github(), (config().get("accounts") or {}).get("reviewers") or []
    return {"accounts": invited(host, names)} if host else {"accounts": {n: "unknown" for n in names}}


def reviewer(record, key):
    """An approval that the tool read from the code host is the best proof: whoever gave one can give one."""
    if not hosted():
        return []
    proved = {load(p)["approver"].casefold() for p in (ROOT / "approvals").glob("*.json") if load(p).get("verified_on_host")}
    say = {"none": "is not invited, or this sign-in may not see it: the owner of the repository invites it with the right to write", "invited": "is invited and has not accepted: that person opens the invitation",
           "reads": "may only read: the owner of the repository gives it the right to write", "unknown": "cannot be looked at from here: the owner says that it can approve"}
    names = (config().get("accounts") or {}).get("reviewers") or []
    seen = {n: record["seen"]["accounts"].get(n, "none") for n in names}
    return [f"the reviewing account {n} {say[s]}" for n, s in seen.items() if s != "approves" and n.casefold() not in proved and not (s in ("unknown", "none") and word_of(key, record))]


def design(record, key):
    return [] if fields(record, "tasks") else ["no task is named that waits for it: --field tasks=05,06"]
