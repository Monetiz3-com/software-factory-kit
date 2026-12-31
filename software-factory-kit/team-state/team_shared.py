"""A coordinator may allow two named cards to edit an exact file in a stated order."""
from team_core import HUB, ROOT, Refused, load
from team_check import path_form, same_place
from team_roles import code_folder, task_id


def record(card, role, entries):
    if role != HUB or card["status"] != "Specified":
        raise Refused("Only the coordinator records shared files before the upper card starts")
    agreements = dict(card.get("shared_files") or {})
    for lower, raw, reason in entries:
        task_id(lower)
        try:
            path = path_form(raw)
        except ValueError as exc:
            raise Refused(str(exc)) from exc
        code = code_folder(None)
        if raw.endswith("/") or any(char in path for char in "*?[") or code and (code / path).is_dir():
            raise Refused("A shared-file agreement must name one file inside the repository")
        if lower == card["task"] or not path or len(reason.split()) < 3:
            raise Refused("Name the earlier task, an exact file and the agreed change in at least three words")
        other = ROOT / f"tasks/{lower}.json"
        if not other.is_file() or path not in same_place(load(other).get("holds") or []) or path not in same_place(card.get("holds") or []):
            raise Refused(f"Both cards must explicitly hold {path}")
        pending, seen = [lower], set()
        while pending:
            current = pending.pop()
            if current == card["task"]:
                raise Refused("Shared-file merge orders form a cycle")
            if current not in seen:
                seen.add(current)
                item = load(ROOT / f"tasks/{current}.json")
                pending.extend(r["after"] for r in item.get("shared_files", {}).values())
                pending.extend(n for n in item.get("needs", []) if n != "none" and (ROOT / f"tasks/{n}.json").exists())
        agreements[path] = {"after": lower, "change": reason.strip()}
    card["shared_files"] = agreements


def agreement_fault(card):
    """Check the persisted authorization again on save using the same rule as card creation."""
    rules = card.get("shared_files", {})
    if not isinstance(rules, dict):
        return "shared_files must name files and their agreements"
    entries = []
    for path, rule in rules.items():
        if not isinstance(rule, dict) or not all(isinstance(rule.get(k), str) for k in ("after", "change")):
            return "a shared-file agreement needs an earlier card and a change description"
        entries.append((rule["after"], path, rule["change"]))
    draft = {**card, "shared_files": {}, "status": "Specified"}
    try:
        record(draft, HUB, entries)
    except Refused as why:
        return str(why)
    if draft["shared_files"] != rules:
        return "shared-file agreements must use canonical paths and fields"
    return ""
