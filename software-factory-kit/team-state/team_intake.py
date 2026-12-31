#!/usr/bin/env python3
"""The start of a project: its name, its goal, its details, where the code lives and which two accounts write
and approve. The coordinator records them from what the owner gives. Every agent reads them before its first
task; the tool refuses the start of a task until the project is complete and the holder has read it."""
from pathlib import Path

from team_core import emit, HUB, ROOT, Refused, dump, journal, load, put, records, typed
from team_settings import settings, save as save_settings
from team_project import DETAILS, SECRET, details, goal_problems, account_problems, project, project_problems, plan_version, version

SHOWN = 20000   # characters of the details printed by `read`; the file itself is kept whole


def cmd_project(a):
    """The coordinator records the project from what the owner gave; with no option, prints what is missing."""
    if a.role != HUB:
        raise Refused("Only the coordinator records the project")
    if getattr(a, "readiness", False):
        from team_project import compare_plan, intake_open, planning_readiness
        print("Planning handoff:", "waiting for project intake" if intake_open() or not project() else "intake complete")
        intake = project() or {}
        matches, detail = compare_plan(intake, list(records("card")))
        print("Owner plan approval:", "pending" if not intake.get("plan_agreed") else
              "earlier scope approved; reconcile changes" if matches is False else "recorded")
        print(detail)
        for problem in goal_problems():
            print("MISSING", problem, "(holds the planning)")
        for problem in account_problems():
            print("MISSING", problem, "(holds the building, not the planning)")
        for kind, action in planning_readiness(records("note")):
            print(f"PLANNING {kind}: {action}")
        print("The scheduler checks each card and its dependencies at assignment.")
        return
    cfg = settings()
    p = cfg.setdefault("project", {"name": "", "goal": ""})
    before = version(p)
    for key in ("name", "goal", "done_when", "understanding", "agreed", "plan_agreed"):
        if getattr(a, key) is not None:
            p[key] = getattr(a, key).strip()
    if a.agreed and not p.get("understanding"):
        raise Refused("Record your understanding first (--understanding), tell it to the owner, then record the owner's agreement")
    if a.plan_agreed and not p.get("agreed"):
        raise Refused("The owner must first confirm the goal before agreeing the plan")
    if a.plan_agreed:
        from team_gap import agreement_lacks
        why = agreement_lacks(list(records("card"))) + [text for found in emit("ready-stops", "plan") for text in found]
        if why:
            raise Refused("The plan cannot be agreed yet: " + "; ".join(why[:5]) + ". Have the product manager correct it (team.py plan): send it an assign for the plan, and show the owner the plan it hands back")
        from team_project import approved_plan
        cards = list(records("card"))
        p["approved_scope"] = plan_version(cards)
        p["approved_plan"] = approved_plan(cards, records("acceptance"))
        p["approved_tasks"] = len(cards)
        cfg["plan_agreed_for"] = sorted(cfg.get("only") or [])
    if a.host is not None:
        cfg["host"] = a.host
    acc = cfg.setdefault("accounts", {"builders": [], "reviewers": []})
    for key in ("builders", "reviewers"):
        if getattr(a, key) is not None:
            acc[key] = [x.strip() for x in getattr(a, key).split(",") if x.strip()]
    if a.details is not None:
        source = found_file(a.details)
        put(DETAILS, source.read_text())
        from team_gate import plain_findings
        if plain_findings(source.read_text()):
            print("NOTE the details file does not read as plain business language (team.py plain <file> says why). "
                  "It is kept as given; the product manager writes the documents for people from it.")
    if version(p) != before and a.agreed and not a.plan_agreed:
        p["plan_agreed"] = ""   # the owner confirmed the revised goal; the plan still needs its own decision
    if version(p) != before and not a.agreed and p.get("agreed"):
        p["agreed"], p["plan_agreed"] = "", ""
        print("The goal or the details changed: the owner's agreement is cleared. Tell the owner what changed and record the agreement again.")
    save_settings(cfg)
    journal(a.role, "project", version=version(p))
    missing = project_problems()
    print(f"Project '{p['name'] or '(no name)'}' recorded, version {version(p)}.")
    print("\n".join("MISSING " + m for m in missing) if missing
          else "The project is complete. Every agent reads it once: team.py read <role>.")
    if missing and not goal_problems():
        print("The planning can begin now. The building waits for what is missing.")
    emit("schedule", a.role)   # the owner's agreement to the plan lets the first cards start


def found_file(given):
    """The file a command names: as it stands from the folder where it was typed, else from the folder of the code, else from the state folder."""
    from team_roles import code_folder
    beside = sorted(p for p in ROOT.resolve().parent.iterdir() if (p / ".claude").is_dir())   # in the folder of a role the code lies beside the state
    places = list(dict.fromkeys([Path.cwd()] + ([Path(code_folder(None))] if code_folder(None) else []) + beside + [ROOT]))
    hit = next((p / Path(given).expanduser() for p in places if (p / Path(given).expanduser()).is_file()), None)
    if not hit:
        raise Refused(f"There is no file {given}. It was looked for in {', '.join(typed(p) for p in places)}. Give its whole path. Nothing of this command is recorded: run it again with the path that is right")
    return hit


def cmd_read(a):
    """Print the project and record that this role has read it."""
    p = project()
    if p is None:
        print("No project is recorded. The coordinator records it with team.py project.")
        return
    text, cfg = details(), settings()
    print(f"PROJECT {p.get('name', '')}\nGOAL {p.get('goal', '')}\nDONE WHEN {p.get('done_when', '')}\nUNDERSTOOD AS {p.get('understanding', '')}\n"
          f"OWNER AGREED {p.get('agreed', '') or 'not yet'}\nPLAN AGREED {p.get('plan_agreed', '') or 'not yet'}\nCODE HOST {cfg.get('host', 'unknown')}; TRACKER {cfg.get('tracker') or 'none'}; "
          f"builder accounts {cfg.get('accounts', {}).get('builders', [])}; reviewer accounts {cfg.get('accounts', {}).get('reviewers', [])}\n")
    print(text[:SHOWN] + (f"\n... {len(text) - SHOWN} more characters in ../state/{DETAILS}; read the part your task needs" if len(text) > SHOWN else ""))
    merge = cfg.get("merge", {})
    print(f"\nMERGE POLICY development branch {merge.get('dev', 'dev')}; main branch {merge.get('main', 'main')}; into main after: "
          f"{cfg.get('main_after', 'release')}; method: merge commit; approval by the reviewer's account, into main by the owner")
    for c in connections():
        if a.role in (HUB, c["for"]):
            print(f"CONNECTION {c['name']} ({c['kind']}): where: {c['where']}; allowed: {c['scope']}")
    for m in project_problems():
        print("MISSING " + m)
    journal(a.role, "read", version=version(p))
    emit("project-read", a.role)
    print(f"\nRecorded: {a.role} has read version {version(p)}.")


def connections():
    return [load(p) for p in sorted((ROOT / "connections").glob("*.json"))] if (ROOT / "connections").exists() else []


def connection_record(a):
    """Write one connection the owner gave: a cloud account, a server, a service. Names and places only, never a value."""
    from team_core import now
    if a.role != HUB:
        raise Refused("Only the coordinator records a connection: the owner gives access in the coordinator's chat, nowhere else")
    for text in (a.where, a.scope, a.name):
        if SECRET.search(text or ""):
            raise Refused("This looks like a key or password. Record only where it is stored and what it is called, never the value")
    if not a.owner_said:
        raise Refused("A connection is the owner's to give: add --owner-said \"<the owner's words>\"")
    record = {"name": a.name, "kind": a.kind, "where": a.where, "scope": a.scope, "owner_said": a.owner_said, "for": a.to, "time": now()}
    dump(f"connections/{a.name}.json", record)
    journal(a.role, "connection", name=a.name, kind=a.kind)
    return record
