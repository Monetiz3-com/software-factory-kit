"""Everything that a card still needs, said at once and by role: before its start, before its report and before its verdict. The rules stay where they
are and each is asked here (team_start, team_evid, team_stand, team_design), so this list and a refusal never differ; a refusal of a hand-over names
all that is left, not only what it met first. Nothing here writes a record."""
from team_core import HUB, Refused, card_of, emit
from team_depth import applies, depth_of
from team_design import designs, design_step
from team_evid import builder_of, counted, list_of, list_steps, reported, run_lack
from team_life import CREATED, PICKUP, REPORT, VERIFY, at, missing_to_start
from team_reach import reach_lack
from team_roles import settle_role
from team_short import shorten
from team_stand import by_tool, chosen_faults, faults_lack, proof_lack
from team_start import reasons


def before_start(card):
    """[(role, what)]: the fields of the card, the plan, and each step of its acceptance list, those that come after another one too."""
    lists = list_steps(card)
    said, texts = [], [text for _, text in lists]
    for text in missing_to_start(card):
        if text not in texts and not text.startswith("an acceptance list"):
            said.append((HUB, text))
    if card.get("uses", "") is None:
        said.append((settle_role(), "what it uses from other tasks (--uses \"<thing>, <thing>\", or --uses none)"))
    found = [(role, text + (fault_hint(card) if text.startswith("the reading") else "")) for role, text in lists]
    waits = [("nobody: it waits", text) for kind, text in reasons(card) if kind not in ("list", "incomplete", "plan", "ready")]
    return said + found + [(settle_role(), text) for kind, text in reasons(card) if kind == "plan"] + waits


def fault_hint(card):
    """The same command takes the faults that the builder plants, so the reviewer names them with its reading and not when the report is refused."""
    return (", and with it the faults that its builder plants before the report: add --fault \"<what is broken, and where>\"" + (" three times" if depth_of(card) == "deep" else "")) if faults_lack(card) else ""


def before_report(card, given=None):
    """The same for the report of its builder. `given`: the arguments of the hand-over that was refused; without them every line that a report takes is named."""
    if card.get("kind") == "documents":
        return []
    task, builder, commit = card["task"], builder_of(card) or "its builder", commit_in(given)
    step, out = design_step({**card, "rules": card.get("rules") or 4}), []
    if step:
        out.append(step)
        if not designs(task):
            out.append(("another role", f"reads that design (team.py design-read <role> {task} --result pass|gaps --text \"...\")"))
    if faults_lack(card):
        out.append((card.get("reviewer") or HUB, faults_lack(card)))
    if commit:
        out += [(builder, text) for text in (run_lack(card, "report", {"from": builder, "refs": {"commit": commit}}), proof_lack(card, "report", {"from": builder, "refs": {"commit": commit}, "survivors": getattr(given, "survivors", None)})) if text]
    else:
        from team_settings import settings
        out += [(builder, "the quick check of its commit, recorded by itself (checks.sh quick, then team.py checked)")] * bool((settings().get("checks") or {}).get("quick"))
        out += [(builder, f"{3 if depth_of(card) == 'deep' else 1} planted fault{'s' if depth_of(card) == 'deep' else ''} that a test caught, by the tool (team.py prove {builder} {task} ...)")] * by_tool(card)
    out += [(builder, text) for text in emit("report-stops", card, "report", {"refs": {"commit": commit}}) if text]
    return out + [(builder, text) for text in spoken(card, given, applies(card, "attacked"), depth_of(card) != "light")]


def before_pass(card, given=None):
    """The same for the PASS of its reviewer."""
    task, reviewer, points = card["task"], card.get("reviewer") or HUB, counted(card["task"])
    commit = commit_in(given) or reported(task, builder_of(card)) or ""
    left, on = [p["id"] for p in points if not p["passes"]], {p.get("commit") for p in points if p["passes"]}
    out = [(reviewer, f"each acceptance point verified as passing; open: {', '.join(left) or 'there is no list yet'} (team.py verify {reviewer} {task} --id <id> --passes yes --evidence \"...\" --commit {commit or '<id>'})")] if left or not points else []
    out += [(reviewer, f"every point verified on one commit; the records name {', '.join(sorted(map(str, on)))}")] if len(on) > 1 else []
    if card.get("kind") != "documents":
        out += [(reviewer, text) for text in (run_lack(card, "pass", {"refs": {"commit": commit}}) if commit else "", proof_lack(card, "pass", {"from": reviewer, "refs": {"commit": commit}, "survivors": getattr(given, "survivors", None)})) if text]
    out += [(HUB, reach_lack(card))] if reach_lack(card) else []
    return out + [(reviewer, text) for text in spoken(card, given, depth_of(card) == "deep" and applies(card, "review"), False)]


def commit_in(given):
    return dict(p.split("=", 1) for p in getattr(given, "ref", None) or [] if "=" in p).get("commit", "")


def spoken(card, given, attacked, left_out):
    """The lines of the hand-over itself that are missing: the answers to the questions of the card, what was attacked and what was not."""
    has = {t.partition("=")[0].strip() for t in getattr(given, "probe", None) or []}
    asked = [one for one, _ in list_of(card["task"]).get("probes") or [] if one not in has] if applies(card, "probes") else []
    out = [f"an answer to each question of the card: {', '.join(asked)} (--probe \"<id>=<what you tried, and what happened>\"; team.py brief prints them)"] if asked else []
    if attacked and not getattr(given, "attacked", None) and not asked:
        out.append("--attacked \"<what you attacked, and how>\"")
    if attacked and left_out and not getattr(given, "not_attacked", None) and not asked:
        out.append("--not-attacked \"<what you did not attack>\"")
    return out


def lines(found, most=360):
    return [f"- {role}: {shorten(text, most)}" for role, text in found]


def rest_of(a, card, why):
    """A refusal of a report or a PASS, with everything else that this hand-over still needs. Where nothing more is missing it stays as it is."""
    mine = a.role in (card.get("held_by"), builder_of(card), card.get("reviewer")) and card.get("held_by") == a.role
    found = before_pass(card, a) if mine and a.result == "PASS" and at(card, VERIFY) else before_report(card, a) if mine and a.result == "done" and at(card, REPORT) and builder_of(card) == a.role and not reported(a.task, a.role) else []
    return why + (f"\nAll that this {'verdict' if a.result == 'PASS' else 'report'} still needs, so that it is refused once:\n" + "\n".join(lines(found)) if len(found) > 1 else "")


def cmd_lacks(a):
    """Everything a task still needs, by role: before its start, its report and its verdict. Ask it when the card is written."""
    card = card_of(a.task)
    if card["status"] not in ("Specified", "In progress", "In review"):
        raise Refused(f"Task {a.task} is {card['status']}: nothing is needed for its start, report or verdict any more")
    parts = ([("its start", before_start(card))] if at(card, CREATED) else []) + ([("its report", before_report(card))] if not at(card, VERIFY) and not reported(a.task, builder_of(card)) else []) + [("its verdict", before_pass(card))]
    for name, found in parts:
        print(f"BEFORE {name.upper()}" + ("" if found else ": nothing more"))
        for line in lines(found):
            print(line)


def say_start(card):
    """One line for whoever writes a card that has not started: what its start still needs, by role."""
    found = [(role, text) for role, text in before_start(card) if not role.startswith("nobody")] if card["status"] == "Specified" else []
    if found:
        print(f"STILL NEEDED before task {card['task']} can start: " + "; ".join(f"{role}: {shorten(text, 200)}" for role, text in found) + f". The rest of its way: team.py lacks {HUB} {card['task']}")


def say_report(card):
    """For the builder that begins a task: what its report needs, so that what others have to do is asked for on the first day."""
    found = before_report(card_of(card["task"])) if at(card, PICKUP) else []
    if found:
        print("Its report will need, so begin with what others have to do:\n" + "\n".join(lines(found)))
