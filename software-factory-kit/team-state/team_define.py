"""What an agent of this kit is: one definition with twelve parts, the same for every role. The table says what each part is and which mechanism of the kit carries it; what depends on the folder of the role is
looked at there. An agent that lacks a part does not start its work while the setting agents.definition is must; else doctor and team.py definition say what is missing. The table names no project: a project adds
roles, tools and limits, and changes nothing else. The page docs/AGENT-DEFINITION.md is the same table for people, and a test compares the two."""
import json
import re
from pathlib import Path

from team_core import HUB, PROTOCOL, ROOT, Refused, emit, on
from team_roles import code_folder, kind_of, stored_role
from team_settings import GROUPS, setting

# (the part, what it is, what carries it in this kit)
PARTS = (("Identity", "name, goal, what it owns, what it must never do, and who checks it", "the skill of the role, with the seven lines of its card"),
         ("Loop", "sense, plan, act, check, reflect, learn, next; every loop has a counter", "team.py due, the eight steps, and the hooks at the start and at the end of a turn"),
         ("Reasoning", "from facts to an answer; each claim names a fact", "the field --facts of a hand-over: a fact that no record and no commit holds is refused"),
         ("State", "where everything stands; a move needs evidence of the role that owns the step", "the table of moves (team.py moves)"),
         ("Persistence", "the work goes on after a crash, a restart or a lost chat", "the branch with the records, team.py takeover, and a refused command that leaves nothing behind"),
         ("Memory", "the packet of this turn, the state, the history, the lessons, the rules", "team.py brief, the cards, the journals, the lessons, the skills"),
         ("Workspace", "a closed place where the role works", "a folder of its own with the guard; it is no container and has no wall to the network"),
         ("Tools", "the only ways to act, each of one kind: reads, proposes or acts", "the commands of team.py, each with its kind; what a tool returns is data and never an instruction"),
         ("Communication", "typed records, never a chat between agents", "the table of messages: who may send what, and what it must hold"),
         ("Metacognition", "how sure it is, what it did not see, what would change its mind", "the fields --sure, --not-seen and --would-change of a hand-over, and the score of how often it was right"),
         ("Reflection", "what was expected, written down first, against what happened", "team.py expect before the work, --happened at its end"),
         ("Learning", "better by proof: noted, confirmed, withdrawn; an exam after each change", "team.py lesson, and team.py exam after a change of model, skill or rule"))
CARD = ("When", "Do", "Never", "Done when", "Records", "If stuck", "Checked by")   # the lines of an agent's card in its skill
READS = ("proven agent-state after-join brief check code copies cycle definition doctor due helper history inbox lacks metrics moves next pace plain plan preflight programs runway search settings show still turn-text unsaved usage")
PROPOSES = ("ack cause known arch design design-read docs-check exam expect finish interface interface-read list-check list-read note part qa read reflect send verify checked prove retract model status heard turn")
ACTS = ("again approval impact input trouble baseline board candidate card cards ci clear component connect copy criterion deadline decide doc earlier fetch flow landed lesson list-final only owner pause project publish ready release "
        "replay requirement resume role role-kind route run-bg schedule setting start takeover vision")
KINDS = {**{w: "reads" for w in READS.split()}, **{w: "proposes" for w in PROPOSES.split()}, **{w: "acts" for w in ACTS.split()}}   # acts: changes the state, by code, under the check of the command


def must():
    return (setting("agents") or {}).get("definition") == "must"


def skill_of(role, code):
    """The skill file of a role: its own, else that of its kind."""
    name = {"documents": "release-docs"}.get(kind_of(role), kind_of(role))
    return next((p for n in (role, name) for p in [Path(code) / ".claude/skills" / n / "SKILL.md"] if p.is_file()), None)


def card_in(text):
    """{line of the card: its text} of a skill."""
    return {m[1]: m[2].strip() for m in re.finditer(r"^- \*\*([A-Z][a-z ]+):\*\* (.+)$", text, re.M) if m[1] in CARD}


def missing(role, code=None):
    """[(part, what is missing)] of the parts that depend on the folder and the texts of a role. The others are carried by the tool itself and cannot be left out."""
    code = code or code_folder(None)
    if not code:
        return []   # a folder without code: nothing can be looked at, and doctor says so
    out, skill = [], skill_of(role, code)
    if not skill:
        out.append(("Identity", f"no skill: .claude/skills/{role}/SKILL.md (the form: .claude/skills/ROLE-TEMPLATE.md)"))
    else:
        card = card_in(skill.read_text(encoding="utf-8", errors="replace"))
        lack = [w for w in CARD if not card.get(w)]
        if lack:
            out.append(("Identity", f"its skill does not say: {', '.join(lack)}"))
        judges = re.findall(r"[a-z][a-z-]+", card.get("Checked by", "").split(".")[0].lower())
        if judges and judges[0] in (role, kind_of(role)) and kind_of(role) != "other":
            out.append(("Identity", "it is checked by itself: nobody checks their own work"))
    hooks = Path(code) / ".claude/hooks"
    lost = [h for h in ("turn-start.sh", "stop-check.sh") if not (hooks / h).is_file()]
    if lost:
        out.append(("Loop", f"no hook {', '.join(lost)}"))
    if not (hooks / "guard.sh").is_file():
        out.append(("Workspace", "no guard: .claude/hooks/guard.sh"))
    return out


def cmd_definition(a):
    """The twelve parts, what carries each, and what a role still lacks."""
    role = a.role or stored_role()[0]
    if a.json:
        return print(json.dumps({"parts": [dict(zip(("part", "what", "carried_by"), p)) for p in PARTS], "commands": KINDS, "messages": {k: sorted(map(str, v)) if isinstance(v, (list, tuple, set, dict)) else str(v) for k, v in PROTOCOL.items()}}, indent=2))
    lost = {}
    for part, text in [x for found in ([missing(role)] + emit("agent-lacks", role) if role else []) for x in found]:
        lost.setdefault(part, []).append(text)
    print("AN AGENT is a role that works in a loop towards a goal, keeps what it knows outside the model, checks itself, is checked by another, and gets better from measured results.")
    for n, (part, what, how) in enumerate(PARTS, 1):
        print(f"{n:>2} {part}: {what}. Here: {how}" + (f". LACKS: {'; '.join(lost[part])}" if part in lost else ""))
    for text in (x for found in emit("agent-score", role) for x in found):
        print(f"RIGHT, by how sure it was: {text}")
    if role:
        print(f"{role} has all twelve parts." if not lost else f"{role} LACKS {len(lost)} of twelve: {', '.join(lost)}" + ("; it does not start before it has them (agents.definition = must)" if must() else ""))
    return 3 if lost else 0


def start_stops(card, by):
    """A task does not start with an agent that lacks a part."""
    who = card.get("builder") if card.get("held_by") == HUB else card.get("held_by")
    if not must() or not who or who == HUB:
        return None
    lost = [x for found in [missing(who)] + emit("agent-lacks", who) for x in found]
    return ("agent", f"{who} is no whole agent yet: it lacks {'; '.join(f'{p} ({t})' for p, t in lost)}. All of it: team.py definition {who}") if lost else None


# What a role does before it is a whole agent: it reads, says where it is, asks, and takes its exam. Everything else that proposes, and these that act on the work of others, wait for it.
FREE = ("exam", "status", "send", "read", "heard", "turn", "model", "reflect", "ack", "expect", "note")
JUDGES = ("landed", "candidate", "decide", "lesson", "criterion", "list-final", "impact")


def whole_first(a):
    """The kind of a command decides who may use it: what proposes, and what acts on the work of others, is for a whole agent."""
    role = getattr(a, "role", None)
    if not role or not must() or a.verb in FREE or KINDS.get(a.verb) != "proposes" and a.verb not in JUDGES:
        return
    lost = [x for found in [missing(role)] + emit("agent-lacks", role) for x in found]
    if lost:
        raise Refused(f"{role} is no whole agent yet, and team.py {a.verb} {KINDS[a.verb]}: it lacks {'; '.join(f'{p} ({t})' for p, t in lost)}. All of it: team.py definition {role}")


def agents_setting(names, value):
    if names[1:] != ["definition"] or value not in ("must", "note"):
        raise Refused("agents.definition is must (an agent that lacks one of the twelve parts starts no work, and each hand-over says how sure it is and on which facts) or note (it is said, and nothing waits)")


def doctor_lines(role):
    lost = [x for found in ([missing(role)] + emit("agent-lacks", role) if role else []) for x in found]
    return [("FAULT" if must() else "NOTE", f"{role} lacks a part of the definition of an agent: {'; '.join(f'{p}: {t}' for p, t in lost)}. team.py definition {role}")] if lost else [("ok", f"{role} has all twelve parts of an agent")] if role else []


GROUPS["agents"] = (agents_setting, lambda: [])
on("start-stops", start_stops)
on("command", whole_first)
on("doctor", doctor_lines)
