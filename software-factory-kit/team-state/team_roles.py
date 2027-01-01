"""Who a role is: the name stored in its folder, the kind of each role, and the shapes of the names a record may carry
(task ids, commit names). Every module asks here; nothing else reads .role or guesses a kind from a name."""
from team_core import ROOT, Refused, HUB, load, dump, journal, now, on
import re
import zlib
from team_settings import LIMITS, NEVER, settings, config, save as save_settings
from functools import lru_cache
from pathlib import Path
import os


HEX = re.compile(r"[0-9a-fA-F]{7,40}")


# The table of role kinds: (kind, the whole names that are of this kind when the coordinator stored no kind for the role).
# A kind is never read from the start of a name: a role named builder-docs is no builder unless team.py role coordinator --kind builder says so.
KINDS = (("coordinator", r"coordinator"), ("product-manager", r"product-manager"), ("builder", r"builder(-[0-9]{1,3})?"),
         ("reviewer", r"reviewer(-[0-9]{1,3})?"), ("merger", r"merger"), ("documents", r"release-docs"), ("qa", r"qa"), ("infra", r"infra"), ("investigator", r"investigator(-[0-9]{1,3})?"))
KIND_NAMES = tuple(k for k, _ in KINDS) + ("other",)
STANDARD = re.compile("|".join(f"(?:{names})" for _, names in KINDS))


def kind_of(role, cfg=None):
    """The kind of a role: the one the coordinator stored for it, else the kind whose whole name it carries, else 'other'."""
    stored = ((cfg if cfg is not None else settings()).get("roles") or {}).get(role) or {}
    if stored.get("kind") in KIND_NAMES:
        return stored["kind"]
    return next((kind for kind, names in KINDS if re.fullmatch(names, str(role or ""))), "other")


def stored_role():
    """The role this folder holds. The stored name wins; TEAM_ROLE names a role only where none is stored. Returns
    (role, the other name when TEAM_ROLE disagrees with the stored one, else '')."""
    stored = (ROOT / ".role").read_text().strip() if (ROOT / ".role").exists() else ""
    named = os.environ.get("TEAM_ROLE", "")
    return stored or named, named if stored and named and named != stored else ""


def seal():
    """The file beside git's own records of this folder that says which role a person gave it, or None where there is no git."""
    git = ROOT / ".git"
    if git.is_file():
        there = git.read_text().partition("gitdir:")[2].strip()
        git = Path(there) if os.path.isabs(there) else ROOT / there
    return git / "kit-role" if git.is_dir() else None


def same_role(a):
    """The session start seals the role of a folder. A .role that says something else since was changed by hand: no chat becomes another role that way."""
    mark, role = seal(), stored_role()[0]
    given = mark.read_text().strip() if mark and mark.is_file() else ""
    if given and role != given and a.verb not in ("doctor", "role-kind"):
        raise Refused(f"A person gave this folder the role {given}, and .role says {role or 'nothing'} since: it was changed by hand. A folder keeps its role. Put it back ({given}), or a person gives it another one: "
                      f".claude/hooks/session-start.sh <role> --replace")


on("command", same_role)


def ci_prefix(cfg):
    """[the beginning of the branches that carry a commit to the CI machine, did the owner allow that push], or [] where no check runs there."""
    ci = (cfg.get("checks") or {}).get("ci") or {}
    prefix = ci.get("prefix") or "check/"
    return [prefix, (ci.get("may_push") or {}).get("prefix") == prefix] if ci.get("repository") else []


def main_yes(main):
    """Did the owner say yes to a question about the main branch after the last merge into it? One yes opens one merge.
    Only the fixed field counts: an answer without it, as versions before 3.5.1 wrote it, opens nothing, whatever its words."""
    from team_core import load
    last = max((load(p).get("time", "") for p in (ROOT / "landed").glob(f"*--{main.replace('/', '_')}.json")), default="")
    asked = [load(p) for p in (ROOT / "owner").glob("Q*.json") if "--" not in p.name] if (ROOT / "owner").is_dir() else []
    said = [load(p) for q in asked if q.get("about") == "main" for p in [ROOT / f"owner/{q['id']}--answer.json"] if p.exists()]
    return any(not s.get("default_stands") and s.get("time", "") >= last and s.get("given") == "yes" for s in said)


def hook_facts(role):
    """What the hooks need to know, read in one place: the kind of the role, the names of the protected branches and the
    never list. A config.json that cannot be read raises: the guard then refuses, it never guesses."""
    cfg = settings()
    if not isinstance(cfg, dict):
        raise Refused("config.json does not hold a group of settings")
    merge = cfg.get("merge") or {}
    never = cfg.get("never", NEVER)
    if not isinstance(merge, dict) or not isinstance(never, list) or not all(isinstance(p, str) for p in never):
        raise Refused("the settings merge and never of config.json cannot be read")
    checks = cfg.get("checks") if isinstance(cfg.get("checks"), dict) else {}
    full = checks.get("full") if isinstance(checks.get("full"), dict) else {}
    heavy = [p for p in cfg.get("heavy", []) if isinstance(p, str) and p.strip()] if isinstance(cfg.get("heavy", []), list) else []
    heavy += [r"^\s*" + re.escape(" ".join(c.split())) + r"\s*$" for c in full.values() if isinstance(c, str) and c.strip()]   # the project's own full commands are heavy without being listed
    quick = checks.get("quick") if isinstance(checks.get("quick"), dict) else {}
    light = [r"^\s*" + re.escape(" ".join(c.split())) + r"\s*$" for c in quick.values() if isinstance(c, str) and c.strip()]   # the whole quick command, never the selector of one test
    serial = [str(v).strip().rstrip("=") for v in checks.get("serial_vars", []) if str(v).strip().rstrip("=")] if isinstance(checks.get("serial_vars", []), list) else []
    for pattern in never + heavy:
        re.compile(pattern)
    team = set(cfg.get("roles") or {}) | {p.stem for p in (ROOT / "status").glob("*.json")}
    merger = any(kind_of(r, cfg) == "merger" for r in team)
    return {"merges": kind_of(role, cfg) == ("merger" if merger else "coordinator"), "builders": any(kind_of(r, cfg) == "builder" for r in team), "main_yes": cfg.get("main_after") == "task" or main_yes(merge.get("main") or "main"),
            "expects": (cfg.get("agents") or {}).get("definition") == "must" and kind_of(role, cfg) == "builder", "role": role, "kind": kind_of(role, cfg), "main": merge.get("main") or "main", "dev": merge.get("dev") or "dev", "never": never, "checks_on": ci_prefix(cfg),
            "heavy": heavy, "light": light, "serial_vars": serial, "private": [p for p in cfg.get("private", []) if isinstance(p, str) and p.strip()] if isinstance(cfg.get("private", []), list) else []}


def cmd_role_kind(a):
    """Print the kind of a role: the hooks ask here."""
    print(kind_of(a.name or a.role))


def task_id(task, what="task id"):
    """One pattern for every task id: letters, digits, dot and dash, at most 32 characters, not starting with a dot or a dash."""
    text = str(task)
    if not 1 <= len(text) <= 32 or text[0] in ".-" or not all(ch.isalnum() or ch in ".-" for ch in text):
        raise Refused(f"'{text[:40]}' is not a {what}: letters, digits, dot and dash only, at most 32 characters, not starting with a dot or a dash. Nothing was written")
    return text


def commit_id(name, what="--commit"):
    """A commit name is a full or short hexadecimal id."""
    if name is not None and not HEX.fullmatch(str(name)):
        raise Refused(f"{what} names a commit by its id: 7 to 40 hexadecimal characters (git rev-parse --short HEAD), not '{str(name)[:50]}'")
    return name


def known_role(name):
    """True for a role of this team: a standard role name, a role the coordinator configured, or one that recorded a status."""
    cfg = settings()
    return bool(name) and (bool(STANDARD.fullmatch(name)) or name in cfg.get("roles", {}) or (ROOT / f"status/{name}.json").exists())


def role_name(name, what):
    if not known_role(name):
        raise Refused(f"{name} is no role of this team, so it cannot be {what}. The roles: coordinator, product-manager, builder-N, reviewer-N, merger, "
                      "release-docs, qa, infra, investigator, and every role the coordinator added with team.py role coordinator --name <role> --model <model>")
    return name


def arguments(a):
    """The checks every command shares, before it reads or writes anything."""
    for key in ("task",):
        if getattr(a, key, None) not in (None, "none"):
            [task_id(t.strip()) for t in (getattr(a, key).split(",") if a.fn.__name__ in ("cmd_checked", "cmd_candidate") else [getattr(a, key)])]   # one run of a check, and one candidate, may cover several tasks
    for key in ("commit", "head", "base"):
        if getattr(a, key, None) is not None and a.command in ("verify", "landed", "doc", "approval", "qa", "checked"):
            commit_id(getattr(a, key), f"--{key}")
    for pair in getattr(a, "ref", None) or []:
        if pair.startswith("commit="):
            commit_id(pair[7:], "--ref commit=")


def merge_role():
    from team_settings import has_role
    return "merger" if has_role("merger") else HUB


def by_hand():
    """Does a person bring finished work to the main branch? Without a code host nobody could approve a merge there, and no role pushes to that branch: the owner does it."""
    from team_settings import host
    return host(settings()) == "local"


def main_reader():
    """The one role whose saves read from git what the main branch holds: where the owner moves it, the coordinator, in whose chat the owner is; else the merge role. One reader, so that two never write the same record."""
    return HUB if by_hand() else merge_role()


def settle_role():
    """Who decides the open questions of a report and brings the acceptance lists on: the product manager, or the coordinator where the project has none."""
    from team_settings import has_role
    return "product-manager" if has_role("product-manager") else HUB


def list_roles(which):
    """The roles that the project names for the acceptance lists: lists.writer or lists.checker, one role or several."""
    named = (settings().get("lists") or {}).get(which) or []
    return [named] if isinstance(named, str) else list(named)


def writer_for(task, by=None):
    """The one of the writers that has the list of this task: the one that began it (`by`), else the tasks are divided among them by their name, so that two never write one list."""
    all_ = list_roles("writer") or [settle_role()]
    return by if by in all_ else all_[zlib.crc32(str(task).encode()) % len(all_)]


def writes_lists(role):
    return role in (HUB, "product-manager", *list_roles("writer"))


def builders(lane):
    roles = config().get("roles", {})
    return sorted(r for r, v in roles.items() if kind_of(r) == "builder" and str(v.get("lane") or "") == str(lane or ""))


def lanes(cards):
    return sorted({str(c.get("lane") or "") for c in cards} | {str(v.get("lane") or "") for r, v in config().get("roles", {}).items() if kind_of(r) == "builder"})


USUAL = {"coordinator": "opus", "reviewer": "opus", "investigator": "opus", "documents": "haiku"}   # the model class of each kind of role until the coordinator records another; every other kind: sonnet


def usual_model(role):
    """The one table of models: the installer's texts, the folder of a role and the printed commands read it."""
    return USUAL.get(role if role == HUB else kind_of(role), "sonnet")


def models():
    """The model each role's chat runs on, as its session-start hook last read it."""
    return {p.stem: load(p).get("model", "") for p in sorted((ROOT / "models").glob("*.json"))} if (ROOT / "models").is_dir() else {}


def same_model(configured, seen):
    """A configured alias (opus) names every model whose id holds it (claude-opus-4-1)."""
    a, b = str(configured).strip().lower(), str(seen).strip().lower()
    return not a or not b or a == "any" or a in b or b in a   # any: the owner chooses in the chat


def model_gaps(cfg):
    """Roles whose chat was seen on another model than the configured one: [(role, seen, configured)]. A role that
    no hook has reported yet, or whose chat has recorded no status yet, is not listed: nothing is owed for it."""
    seen = models()
    return [(name, seen[name], r.get("model", "")) for name, r in sorted((cfg.get("roles") or {}).items())
            if name in seen and (ROOT / f"status/{name}.json").exists() and not same_model(r.get("model", ""), seen[name])]   # a role without a status has no chat yet


def git(where, *args, limit=LIMITS["LIMIT_GIT"]):
    """What a git command prints, or None when it fails or takes too long."""
    import subprocess
    try:
        out = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, timeout=limit, stdin=subprocess.DEVNULL,
                             env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def code_folder(given):
    """The folder of the code of this run (see found_folder), asked from git once for each folder a command runs in."""
    return found_folder(given, str(Path.cwd()))


@lru_cache(maxsize=None)
def found_folder(given, here):
    """The folder of the code that belongs to this state folder: the one given, the one the command runs in, or the
    repository this state folder is a worktree of. None when there is none (a state folder that is a clone of its own)."""
    places = [Path(given)] if given else []
    top = git(here, "rev-parse", "--show-toplevel")
    places += [Path(top)] if top else []
    common = git(ROOT, "rev-parse", "--git-common-dir")
    if common:
        places.append((ROOT / common).resolve().parent)
    return next((p.resolve() for p in places if (p / ".claude").is_dir() and p.resolve() != ROOT.resolve()), None)


def codex_role():
    """Role startup is local to this workspace. The shared scheduler is host-independent."""
    return (ROOT.parent / ".codex-role").is_file()


def folder_command(role):
    """What the owner types to make the folder of a role: the installer as this computer has it (setup.sh writes .installer), else in words."""
    known = ROOT / ".installer"
    return f"{known.read_text().strip()} --role {role}" if known.exists() else f"the installer of the kit, run in the project's folder with --role {role},"


def cmd_model(a):
    """Record the model this role's chat runs on. The session-start hook calls it with the model the product names."""
    path, seen = ROOT / f"models/{a.role}.json", a.seen.strip()
    if not seen or path.exists() and load(path).get("model") == seen:
        return print(f"The model of {a.role} is recorded as {seen or 'unknown'} already. Nothing was written.")
    dump(f"models/{a.role}.json", {**(load(path) if path.exists() else {}), "role": a.role, "model": seen, "time": now()})
    journal(a.role, "model", model=seen)
    print(f"Model of {a.role} recorded: {seen}.")


def preflight_of(role):
    """What the chat of a role reported about its preflight: {"at", "refused"}; empty while it has not run it."""
    path = ROOT / f"models/{role}.json"
    return load(path).get("preflight") or {} if path.exists() else {}


FULL_BY = ["reviewer", "merger", "qa"]   # the kinds of role that run the full check: for the PASS, on the merged tree, and on the whole product. Setting checks.full_by


def runs_full(role):
    """True when the full check is this role's to run. A project that names no quick check has one check, and every role runs it."""
    checks = settings().get("checks") or {}
    return not checks.get("quick") or role == merge_role() or kind_of(role) in checks.get("full_by", FULL_BY)


def full_lack(role):
    """Why this role does not start the full check, and what it does instead; "" when it is its to run."""
    if runs_full(role):
        return ""
    by = ", ".join((settings().get("checks") or {}).get("full_by", FULL_BY))
    return (f"The full check is not for {role} to run: it runs once for each tree, by {by} (setting checks.full_by). {role} runs the quick check: ../state/checks.sh quick. "
            "When this step needs the full one for a reason you can name, start it as a heavy run: ../state/checks.sh run -- ../state/checks.sh full")


def preflight_commands(role):
    """The commands the chat of this role will need, from the settings: each run once while a person is there, so that a
    question of the product for permission comes now and not at night."""
    cfg, state = config(), "../state"
    checks, dev = cfg.get("checks") or {}, (cfg.get("merge") or {}).get("dev") or "dev"
    out = [f"python3 {state}/team.py inbox {role}", f"{state}/sync.sh {role} \"preflight\""]
    out += [f"{state}/checks.sh {kind}" for kind in ("quick", "full") if checks.get(kind) and (kind == "quick" or runs_full(role))]
    if cfg.get("host") == "github":
        out.insert(0, f"python3 {state}/team.py preflight {role} --host-check")
    out += ["git fetch origin", f"git push --dry-run origin origin/{dev}:refs/heads/preflight-{role}"]
    return out + list(checks.get("preflight") or [])


def cmd_preflight(a):
    """Print the commands this role's chat will need, to run each once while a person is there; --done records that it was done."""
    if getattr(a, "policy", False):
        import json
        from team_access import branch_policy
        return print(json.dumps(branch_policy(config()), indent=2))
    if getattr(a, "host_check", False):
        from team_access import role_access
        return role_access(config(), git(code_folder(None) or ROOT, "remote", "get-url", "origin"), kind_of(a.role))
    if a.refused and not a.done:
        raise Refused(f"A refused command is recorded with the end of the preflight: team.py preflight {a.role} --done --refused \"<command>\"")
    if a.done:
        if stored_role()[0] not in ("", a.role):
            raise Refused(f"The preflight of {a.role} is recorded by its own chat, in its own folder")
        path = ROOT / f"models/{a.role}.json"   # the one field beside the model that a chat reports about itself
        dump(f"models/{a.role}.json", {"role": a.role, "model": "", "time": now(), **(load(path) if path.exists() else {}), "preflight": {"at": now(), "refused": a.refused}})
        journal(a.role, "preflight", refused=len(a.refused))
        print(f"PREFLIGHT DONE {a.role}" + (f": the product did not allow {'; '.join(a.refused)}. Send the coordinator a blocker for what you cannot do without it" if a.refused else ""))
        return
    print(f"PREFLIGHT {a.role}: run each command once now, while a person sits at this chat, and let the person answer what the product asks:")
    for line in preflight_commands(a.role):
        print("  " + line)
    print(f"Then record it: python3 ../state/team.py preflight {a.role} --done, with --refused \"<command>\" for each one the product did not allow, and save")


def cmd_role(a):
    """The coordinator sets the model class, effort and lane of a role. What is not given keeps its value.
    The model a chat really runs on is recorded by its session start; nobody confirms it."""
    cfg = config()
    old = cfg["roles"].get(a.name, {})
    if not old and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.name):   # the name of a folder and of a file on every computer; setup.sh --role asks the same
        raise Refused(f"A role is named in small letters, digits and dashes, for example builder-1; not '{a.name[:40]}'")
    kind = getattr(a, "kind", None) or old.get("kind")
    if kind and kind not in KIND_NAMES:
        raise Refused(f"--kind is one of: {', '.join(KIND_NAMES)}; got {kind}")
    cfg["roles"][a.name] = {"model": a.model, "lane": old.get("lane", "") if a.lane is None else a.lane,
                            "effort": a.effort or old.get("effort", "medium"), **({"kind": kind} if kind else {})}
    save_settings(cfg)
    journal(HUB, "role", name=a.name, model=a.model)
    print(f"{a.name}: kind {kind_of(a.name, cfg)}, model {a.model}, effort {cfg['roles'][a.name]['effort']}.")
