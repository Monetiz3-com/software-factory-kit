#!/usr/bin/env python3
"""The preflight: `team.py doctor [<role>]` looks at one role folder and says, one line each, whether the install is
complete. `setup.sh` runs it at its end and `session-start.sh` once a day. Each line starts with ok, NOTE or FAULT; a
FAULT says who does what. Exit 3 while a fault is found. Also here: the model a chat runs on, as its session-start
hook read it (`team.py model <role> --seen <model>`), and the list of every setting this version reads."""
import json
import os
import re
import sys
import subprocess
from pathlib import Path

from team_core import emit, HUB, ROOT, quoted, typed
from team_roles import code_folder, git, model_gaps, preflight_of, stored_role
from team_docs import absent
from team_settings import SETTINGS, settings, wake_lack

KNOWN = tuple(SETTINGS)   # the one table of settings: a key outside it is read by nothing
HOOKS = (("SessionStart", "session-start.sh"), ("UserPromptSubmit", "turn-start.sh"), ("PreToolUse", "guard.sh"),
         ("Stop", "stop-check.sh"), ("PreCompact", "pre-compact.sh"))
ALLOW = "Bash(python3 ../state/team.py *)"
IGNORED = "Ignoring N permissions.allow entries"   # what the product prints in a folder it was not told to trust


def hosted(url):
    return bool(url) and not url.startswith(("/", ".", "file:", "~")) and not os.path.isdir(url)


def state_lines(out):
    listed = git(ROOT, "status", "--porcelain")
    if listed is None:
        out("FAULT", f"git cannot read the state folder, so nobody can tell whether its records are saved: run git status in {ROOT} and read what it says")
    dirty = [l for l in (listed or "").splitlines() if not l.endswith(("BOARD.md", "board.json", "DASHBOARD.html"))]
    if dirty:
        out("FAULT", f"the state folder holds {len(dirty)} records that are not saved: ./sync.sh <role> \"<task and step>\" in {ROOT}")
    url = git(ROOT, "remote", "get-url", "origin")
    if not url:
        return out("NOTE", "the state has no server (no remote named origin): it is kept on this computer only, and one folder is one role")
    listed = git(ROOT, "ls-remote", "origin", "refs/heads/team-state")
    if listed is None:
        return out("FAULT", "the shared copy of the state cannot be reached: check the network or the address of origin, then run this again")
    if not listed:
        return out("FAULT" if stored_role()[0] else "NOTE", "the server has no branch team-state yet: the owner uploads it once: git push -u origin team-state")
    theirs, mine = listed.split()[0], git(ROOT, "rev-parse", "HEAD")
    if theirs == mine:
        out("ok", "the state is reachable and current")
    elif git(ROOT, "merge-base", "--is-ancestor", theirs, "HEAD") is not None:
        out("FAULT", f"records of this folder are saved here but not shared: ./sync.sh <role> \"<task and step>\" in {ROOT}")
    else:
        out("NOTE", "the others saved records that are not in this folder yet. Nothing is to be done: every turn and every save take them in by themselves (now: ./sync.sh <role> \"look again\")")


def code_lines(out, code, cfg):
    here = (code / ".claude/kit-version").read_text().strip() if (code / ".claude/kit-version").exists() else ""
    tool = (ROOT / "VERSION").read_text().strip() if (ROOT / "VERSION").exists() else ""
    if here and tool and here != tool:
        out("FAULT", f"the state tool is version {tool} and the hooks and skills in {code} are {here}: pull the development branch there; if they still differ, the owner runs setup again")
    elif here and tool:
        out("ok", f"the code folder and the state tool are both version {tool}")
    else:
        out("NOTE", "the version of " + ("the state tool" if here else "the hooks and skills") + " is not recorded, so the two were not compared")
    commands, allow = [], []
    for name in ("settings.json", "settings.local.json"):
        try:
            data = json.loads((code / ".claude" / name).read_text())
        except (OSError, ValueError):
            if name == "settings.json":
                out("FAULT", f"{code}/.claude/settings.json is missing or cannot be read, so no hook runs: the owner runs setup again")
            continue
        allow += (data.get("permissions") or {}).get("allow") or []
        commands += [(event, str(h.get("command", ""))) for event, entries in (data.get("hooks") or {}).items() if isinstance(entries, list)
                     for e in entries if isinstance(e, dict) for h in e.get("hooks", []) if isinstance(h, dict)]
    wrong = 0
    for event, script in HOOKS:
        n = sum(1 for ev, cmd in commands if re.search(r"\.claude/hooks/" + re.escape(script) + r"(?![\w.-])", cmd))
        there = sum(1 for ev, cmd in commands if ev == event and script in cmd)
        if n != 1 or there != 1:
            wrong += 1
            out("FAULT", f"the hook {script} is registered {n} times" + ("" if there or not n else f", none under {event}") +
                " in .claude/settings.json; it must be there once: the owner runs setup again, which replaces older entries")
        elif not os.access(code / ".claude/hooks" / script, os.X_OK):
            wrong += 1
            out("FAULT", f".claude/hooks/{script} is missing or cannot be run: the owner runs setup again")
    if not wrong:
        out("ok", "each of the five hooks is registered once")
    rules = cfg.get("rules") or "CLAUDE.md"
    files = [code / rules] + sorted((code / ".claude/skills").glob("**/*.md")) + sorted((code / ".claude/agents").glob("*.md"))
    marks = [f"{p.relative_to(code)}:{n}: {m}" for p in files if p.is_file()
             for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1) for m in re.findall(r"<[A-Z][A-Z_]*>", line)]
    if not (code / rules).is_file():
        out("FAULT", f"the rules file {rules} does not exist in {code}: the owner runs setup again, or names the file with KIT_RULES")
    if marks:
        own = marks[0].startswith(rules + ":")   # the owner's own rules file is never overwritten by setup
        out("FAULT", f"{len(marks)} placeholders of the kit are not filled, first {marks[0]}: "
            + ("the owner writes the project's name there, or merges the kit's rules (the file setup put beside it) into it" if own else "the owner runs setup again, which fills them"))
    elif (code / rules).is_file():
        out("ok", "no placeholder is left in the rules file, the skills and the checker agents")
    filled = code / ".claude/kit-filled.json"
    try:
        was = json.loads(filled.read_text()) if filled.exists() else None
    except ValueError:
        was = None
        out("NOTE", "the file .claude/kit-filled.json cannot be read, so what setup filled in last time cannot be compared with the settings; run setup again, which writes it")
    if was is not None:
        moved = [f"{k}: {was.get('docs', {}).get(k)} -> {v}" for k, v in sorted((cfg.get("docs") or {}).items()) if was.get("docs", {}).get(k) not in (None, v)]
        moved += [f"rules: {was.get('rules')} -> {rules}"] if was.get("rules") not in (None, rules) else []
        if "host" in was and (was["host"] == "local") != (cfg.get("host") == "local"):
            out("FAULT", f"the code host changed since the last install ({was['host'] or 'not set'} -> {cfg.get('host') or 'not set'}), and the instruction files were "
                "written for the old one (with or without pull requests): the owner runs setup again")
        if moved:
            out("FAULT", f"the setting docs or rules changed since the last install ({'; '.join(moved[:3])}), and the instruction files still name the old path: the owner runs setup again")
    if ALLOW not in allow:
        out("FAULT", f"the allow list of .claude/settings.json does not hold {ALLOW}, so the agent is asked at every state command: the owner runs setup again, or adds the line")
    if (code.parent / ".codex-role").is_file():
        try:
            probe = subprocess.run([sys.executable, str(code / ".codex/start-role"), str(code.parent), "--doctor"],
                                   capture_output=True, text=True, timeout=25)
            out("FAULT" if probe.returncode else "ok", (probe.stdout + probe.stderr).strip())
        except (OSError, subprocess.TimeoutExpired) as exc:
            out("FAULT", f"Codex role doctor could not run: {exc}")
    else:
        trust_line(out, code)


def trust_line(out, code):
    """Whether the product was told to trust the folder. Until it was, it ignores the allow list of the project."""
    how = (f"open {code} once in the product and accept the trust question; until then it prints \"{IGNORED}\" "
           "and the agent is asked for permission at every state command")
    try:
        projects = json.loads((Path.home() / ".claude.json").read_text()).get("projects") or {}
    except (OSError, ValueError):
        return out("NOTE", f"whether the product trusts this folder could not be read here. If it does not: {how}")
    if any((projects.get(str(p)) or {}).get("hasTrustDialogAccepted") for p in [code, *code.parents]):
        out("ok", "the product was told to trust the code folder, so the allow list is in effect")
    else:
        out("FAULT" if stored_role()[0] else "NOTE", f"the product has not been told to trust the code folder, so the allow list is ignored: {how}")


def preflight_notes(out):
    """One note for every role that works and never ran its preflight, and one for each command the product refused it."""
    from team_core import records
    started = sorted(s["role"] for s in records("status"))
    late = [r for r in started if not preflight_of(r)]
    if late:
        out("NOTE", f"no preflight is recorded for {', '.join(late)}: a question of the product for permission may come while no person is there. In that chat: team.py preflight <role>")
    for role in started:
        if preflight_of(role).get("refused"):
            out("NOTE", f"the product did not allow {role}: {'; '.join(preflight_of(role)['refused'])}")


def cmd_doctor(a):
    """Look at this role folder and say what is not complete: one line each, exit 3 while a fault is found."""
    from team_core import records
    from team_rest import paused, rest_lines, usage_line
    from team_settings import config
    cfg, found = config(), []

    def out(kind, text):
        found.append(kind)
        print(f"{kind:<5} {text}")
    stored = stored_role()[0]   # the same rule as every command: the stored name wins over the name in the environment
    if a.role and stored != a.role:
        out("FAULT", f"this folder holds {'the role ' + stored if stored else 'no role'}, not {a.role}: run .claude/hooks/session-start.sh {a.role} in the code folder"
            + (" (one folder holds one role; a second role needs a folder of its own: the installer with --role)" if stored else ""))
    elif stored:
        out("ok", f"the role {stored} is stored in this folder")
    else:
        out("NOTE", "no role is stored in this folder yet: each chat stores its own with .claude/hooks/session-start.sh <role>")
    state_lines(out)
    for kind, text in (x for found in emit("doctor", a.role or stored) for x in found):
        out(kind, text)
    from team_checks import first_green
    if first_green():   # said by the records alone: no code folder is needed for it
        out("NOTE", first_green()[2:])
    code = code_folder(a.code)
    if code is None:
        out("NOTE", "the code folder of this state folder was not found, so the hooks, skills and allow list were not looked at: team.py doctor --code <folder>")
    else:
        code_lines(out, code, cfg)
        from team_checks import probe_lines
        probe_lines(out, code, cfg)
    from team_ran import doctor_lines as names_lines
    names_lines(out, cfg, code)
    from team_journey import doctor_lines as journey_lines
    journey_lines(out)
    from team_checks import prepare_note
    prepare_note(out, cfg)
    from team_probes import faults
    for fault in faults():
        out("FAULT", f"the questions of the traits (setting probes): {fault}")
    from team_slots import suggestion
    if suggestion():
        out("NOTE", suggestion())
    from team_ci import doctor_lines as ci_lines
    ci_lines(out, cfg, code)
    from team_joined import doctor_lines
    doctor_lines(out)
    from team_main import doctor_lines as main_lines
    main_lines(out)
    from team_copies import private_lines
    private_lines(out, code)
    preflight_notes(out)
    from team_local import dashboard_line
    out("ok" if (cfg.get("publish") or {}).get("url") else "NOTE", dashboard_line())
    if cfg.get("only"):
        out("NOTE", f"the owner's limit is set: work only on tasks {cfg['only']} (team.py only coordinator --lift --owner-said ... lifts it)")
    from team_stack import advice
    for line in filter(None, [advice(list(records("card")))]):
        out("NOTE", line)
    from team_still import why
    still = why()
    if still:
        out("NOTE", f"nothing moves now ({still[0]}): {still[2]}")
    for line in [paused()] * bool(paused()) + rest_lines():
        out("NOTE", line)
    out("ok" if "% used" in usage_line() else "NOTE", usage_line() + (". Name the command that prints it, if the product has one: team.py setting coordinator --key usage_probe --value \"<command>\"" if usage_line().endswith("not watched") else ""))
    url = git(code or ROOT, "config", "--get", "remote.origin.url")   # the address as it is written, before any rewriting
    if settings() and "host" not in settings():
        out("FAULT", "the code host is not recorded, so every task needs the approval of a second account: team.py project coordinator --host github|gitlab|other|local")
    elif cfg.get("host") == "local" and hosted(url or ""):
        out("FAULT", f"the code host is recorded as local, but origin has a server address ({url}): with local no second account approves a merge. "
            "The owner runs setup again with KIT_HOST=<host>, or the coordinator records it: team.py project coordinator --host github|gitlab|other")
    else:
        out("ok", f"the code host is {cfg.get('host')}" + ("" if hosted(url or "") or cfg.get("host") == "local" else "; origin is a folder on this computer"))
    stray = [k for k in settings() if k not in KNOWN]
    for key in stray:
        out("FAULT", f"UNKNOWN SETTING {key}: not read by this version. Record it under the name this version reads (team.py setting, only, project), then take the old key out of config.json")
    fresh = not stored and all(c["status"] == "Specified" for c in records("card"))   # an install that no chat has begun to use: what the coordinator records first is not wrong yet
    checks = cfg.get("checks") or {}
    if checks.get("full") or checks.get("quick"):
        out("ok", "check commands are named")
    else:
        out("NOTE" if fresh else "FAULT", "no check command is named, so checks.sh reports not_run: team.py setting coordinator --key checks.full.tests --value \"<command>\"")
    missing = absent(list(config()["required_docs"]))
    if missing:
        out("NOTE", f"{len(missing)} required documents do not exist on the development branch yet: {', '.join(missing)}. The role that records one writes it with the first task that needs it")
    ran = (ROOT / ".runner").read_text().strip() if (ROOT / ".runner").exists() else ""
    if not wake_lack(cfg):
        out("ok", "a wake-up is configured: " + (f"wait_seconds {cfg.get('wait_seconds')}" if cfg.get("wait_seconds") else f"wake = {cfg.get('wake')}" if cfg.get("wake")
                                                 else f"run.sh last started a turn in this folder on {ran}"))
    else:
        out("NOTE" if fresh else "FAULT", f"{wake_lack(cfg)}: team.py setting coordinator --key wait_seconds --value 600, or start run.sh and record "
            "team.py setting coordinator --key wake --value runner (or --value person when a person starts every turn)")
    from team_proof import audit, none_needs
    from team_queue import circles, lane_notes, over_limit
    cards = list(records("card"))
    broken, older, said = audit(cards)
    for line in broken[:20]:
        out("FAULT", f"lifecycle broken: {line}. A card is where its records put it (team.py moves): the coordinator puts the card back with team.py card, "
                     "or records the owner's word for it (--owner-said)")
    if len(broken) > 20:
        out("FAULT", f"lifecycle broken: and {len(broken) - 20} more findings of the same kind")
    if not broken:
        out("ok", f"the lifecycle holds: each of {len(cards)} cards is where its records put it, by moves of the table"
                  + (f"; {len(said)} move{'s' if len(said) != 1 else ''} made on the owner's word" if said else ""))
    if older:
        out("NOTE", f"older history: {len(older)} cards were moved by an earlier version, which recorded no step ({', '.join(older[:8])}{' ...' if len(older) > 8 else ''}). "
                    "They are kept as they are. To have a later hand change of them found, record where each is now: team.py baseline coordinator (setup does it at an upgrade)")
    if none_needs(cards):
        out("NOTE", f"{len(none_needs(cards))} cards hold the word none as a need ({', '.join(none_needs(cards)[:8])}): it is read as no need. To clear it: team.py card coordinator NN --needs none")
    ring = circles(cards)
    from team_depth import depth_of
    from team_speed import chain_note, lane_note, wait_line
    from team_copies import copy_notes
    from team_programs import program_note
    cards_now = list(records("card"))
    for note in (chain_note(cards_now), lane_note(cards_now), *lane_notes(cards_now), wait_line(cards_now), program_note(None, 30), *copy_notes(code)):
        if note:
            out("NOTE", note)
    if len(cards_now) >= 5 and len({depth_of(c) for c in cards_now}) == 1:
        out("NOTE", f"every card has the depth {depth_of(cards_now[0])}: a small task is cheaper at depth light and a risky one safer at deep "
                    "(team.py card product-manager NN --depth light|standard|deep; team.py settings prints what each depth asks)")
    if ring:
        out("FAULT", f"{len(ring)} cards never start because of a circle of needs ({', '.join(sorted(ring)[:8])}{' ...' if len(ring) > 8 else ''}): "
                     f"task {sorted(ring)[0]}: {ring[sorted(ring)[0]]}")
    for builder, build, most in (over_limit(cards) if cfg.get("schedule") == "auto" else []):
        out("FAULT", f"{builder} has {len(build)} cards in build ({', '.join(build)}) and the limit is {most} (settings schedule_build, and schedule_small for small cards): the next save takes back a start "
                     "nobody picked up; else the coordinator puts one card back or raises the limit")
    known = {c["task"] for c in cards}
    lost = sorted({f"{c['task']} needs {n}" for c in cards for n in c.get("needs", []) if n not in known})
    if lost:
        out("FAULT", f"{len(lost)} needs name a task that has no card ({'; '.join(lost[:5])}{' ...' if len(lost) > 5 else ''}), so those tasks never start: "
                     "create the card, or correct the need: team.py card coordinator <task> --needs <every need>")
    mode = cfg.get("schedule", "coordinator")
    out("ok", "the scheduler is on (schedule = auto): the tool makes the routine moves" if mode == "auto" else
        "the scheduler is off (schedule = coordinator): the coordinator makes every routine move. To turn it on: team.py setting coordinator --key schedule --value auto")
    for role, seen, want in model_gaps(cfg):
        if not a.role or role in (a.role, stored) or stored == HUB:
            out("NOTE", f"{role} runs on {seen}, and its configured model is {want}. Nothing is wrong when the owner chose it; the coordinator then records it: "
                        f"team.py role coordinator --name {role} --model {quoted(seen)} (or --model any: the owner chooses in the chat, and nobody is told). Else the owner switches that chat: /model {want}")
    faults = found.count("FAULT")
    print(f"{faults} faults." if faults else "No fault found.")
    if faults:
        sys.exit(3)
