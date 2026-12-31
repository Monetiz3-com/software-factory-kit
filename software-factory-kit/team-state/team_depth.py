"""How deep the proof of one task goes, and the rules that depend on it. One table says which duties apply at each
depth (light, standard, deep); the report, the verdict, the documents check and the brief all read it. Also here: the
settings of the speed rules with their checks, the two kinds of need, the frozen acceptance list and the classes of a
defect. Nothing in this file moves a card: team_life.py asks it for the evidence of a move."""

import os

from team_core import ROOT, Refused, load
from team_settings import settings, DEPTHS, GROUPS, setting

# duty: (what it is, light, standard, deep, checked by the tool?)
DUTIES = {
    "attacked": ("the report says what the builder attacked (--attacked) and what it did not (--not-attacked)",
                 "one --attacked line", "--attacked and --not-attacked", "--attacked and --not-attacked", True),
    "faults": ("faults planted and run by the tool (team.py prove), each caught by a test: the builder's own before its first report, and others of the reviewer's own before a PASS; "
               "where the project names no check command, the builder types --faults", "none", "at least one", "at least three", True),
    "probes": ("the traits of the card, named when its list is called final (--traits), and an answer to each question they bring, in the first report and in a PASS (--probe)", "no", "yes", "yes", True),
    "review": ("the review", "the reviewer reads the difference and runs the task's own test",
               "the reviewer verifies every acceptance point on the head commit",
               "as standard, and the verdict names the reviewer's own attacks (--attacked)", True),
    "list": ("the acceptance list before the assign", "written", "checked with a pass (team.py list-check), called final (list-final) and read by the card's reviewer (list-read)",
             "as standard", True),
    "design": ("the ways to fail, written by the builder before the code (team.py design) and read by another role (team.py design-read); after so many verdicts NOT PASS (setting rethink_after) "
               "it is written anew at every depth, with the one cause", "no", "no", "yes", True),
    "second_reader": ("a second reader on the risky part", "no", "no", "yes: the coordinator names one, and its note is cited in the verdict", False),
    "full_check": ("runs of the checks, where the project names the commands: the builder records the quick check of the commit it reports; a PASS stands on one recorded pass "
                   "of the full check on that tree, run by a role that runs it (setting checks.full_by); the merger runs it once on the commit that joins the passed work, before the development branch moves (team.py candidate), when that is another tree",
                   "one for each tree, by any role (team.py checked --show before a run)", "one for each tree (team.py checked --show before a run)",
                   "one for each tree, and the merger runs it on the merged tree", True),
    "own_full": ("a full run of its own at the review, also where the full check is made once for all passed work (setting checks.full_at = train)", "no", "no", "yes", True),
    "docs": ("documents", "a record for each required document; no-change where the task changes no behaviour", "every required document",
             "every required document", True),
    "docs_check": ("the check of the documents before Done", "the reviewer or the product manager", "the card's reviewer", "the card's reviewer", True),
}
CLASSES = {"acceptance": "fails an acceptance point", "data": "loses data", "safety": "breaks safety", "users": "hurts a running user",
           "input": "wrong result on input the project really has"}
HARD = ("data", "safety", "users")
LIST_MAX = 600
PROVEN = 4   # a card with this mark (`rules`) or a higher one started when faults were planted by the tool and probes were answered (team_evid.start_rules)


def depth_setting(parts, value):
    """The check of a key depth.<depth>.<duty>."""
    if len(parts) != 3 or parts[1] not in DEPTHS or parts[2] not in DUTIES or value not in ("yes", "no"):
        raise Refused(f"The depth table is set as depth.<{'|'.join(DEPTHS)}>.<{'|'.join(DUTIES)}> with the value yes or no")
    if parts[2] in ("review", "docs", "docs_check") and value == "no":
        raise Refused(f"The duty {parts[2]} holds at every depth: the lifecycle needs it")


def depth_lines():
    return ["The depth table (team.py setting coordinator --key depth.<depth>.<duty> --value yes|no):"] + \
        [f"  {duty} ({row[0]}): " + " | ".join(f"{d}: {row[1 + i]}" for i, d in enumerate(DEPTHS)) + ("" if row[4] else "  [a matter of the skills; the tool does not check it]")
         for duty, row in DUTIES.items()]


GROUPS["depth"] = (depth_setting, depth_lines)


RISKS = {"money": "money", "data": "data that cannot be made again", "machine": "the machines the product runs on", "access": "who may do or see what", "tenant": "what keeps one company from the data of another",
         "erase": "what is deleted for good", "migration": "the change of stored data to a new form", "truth": "whether a statement holds to its source"}


def risk_setting(parts, value):
    """The check of a key risk.<word>."""
    if len(parts) != 2 or parts[1] not in RISKS or not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise Refused(f"A risk is set as risk.<{'|'.join(RISKS)}> with a list of paths, component:<name>, trait:<name> and word:<a word of an acceptance point>: --value '[\"src/pay\", \"component:billing\", \"trait:secret\"]'")


def risk_lines():
    cfg = settings().get("risk") or {}
    return ["What makes a card deep, whatever depth was typed (team.py setting coordinator --key risk.<word> --value '[\"<path>\", \"component:<name>\", \"trait:<name>\"]'):"] + \
        [f"  {word} ({what}): {', '.join(cfg.get(word) or []) or 'nothing named'}" for word, what in RISKS.items()]


GROUPS["risk"] = (risk_setting, risk_lines)


def touches(card, places):
    """The first of these places (a path, component:<name>, trait:<name>) that this card touches, or ""."""
    import fnmatch
    paths = [str(p).strip("/") for p in (card.get("holds") or []) + (card.get("adds") or [])]
    kept = f"{ROOT}/acceptance/{card['task']}.json"
    inside = lambda path, place: path == place or path.startswith(place + "/") or place.startswith(path + "/") or fnmatch.fnmatch(path, place)
    for place in places:
        kind, _, name = place.partition(":")
        if kind == "component":
            parts = load(ROOT / "plan/components.json")["components"].get(name, {}).get("paths", []) if (ROOT / "plan/components.json").exists() else []
            hit = name in (card.get("components") or []) or any(inside(p, x.rstrip("/*")) for p in paths for x in parts)
        elif kind == "trait":
            hit = os.path.exists(kept) and name in (load(kept).get("traits") or [])
        elif kind == "word":   # it speaks of one point and not of the card (team_weight)
            hit = False
        else:
            hit = any(inside(p, place.strip("/")) for p in paths)
        if hit:
            return place
    return ""


def risk_of(card):
    """What of the project's risks this card touches, in words, or "". A card keeps from its start on what held then."""
    if card.get("status") != "Specified":
        return card.get("risk") or ""
    named = settings().get("risk")
    return "; ".join(f"{word}: {place}" for word, places in named.items() if word in RISKS and isinstance(places, list) for place in [touches(card, places)] if place) if isinstance(named, dict) else ""


def depth_of(card):
    return "deep" if risk_of(card) else card.get("depth") if card.get("depth") in DEPTHS else setting("depth_default")


def applies(card, duty):
    """True when this duty holds for this card: the table, changed by a setting depth.<depth>.<duty> = yes|no."""
    return asks(depth_of(card), duty)


def asks(depth, duty):
    cfg = settings()
    said = (cfg.get("depth") or {}).get(depth, {}).get(duty) if isinstance(cfg.get("depth"), dict) else None
    if said in ("yes", "no"):
        return said == "yes"
    return DUTIES[duty][1 + DEPTHS.index(depth)] not in ("none", "no", "written")


def of_train():
    """True when the full check is made once, on the commit that joins all passed work, and not at each review."""
    return (settings().get("checks") or {}).get("full_at", "review") == "train"


def own_full(card):
    """True when a PASS on this card stands on a full run of its own: the full check is made at the review, or the depth asks for one (own_full)."""
    return not of_train() or applies(card, "own_full")


def duties(card):
    """The duties of this card, one line each, for show and the brief."""
    depth = depth_of(card)
    return [f"{DUTIES[d][0]}: {DUTIES[d][1 + DEPTHS.index(depth)] if applies(card, d) else 'not at this depth'}" for d in DUTIES]


def needs_face(card):
    """The tasks whose interface is enough for this card to begin (--needs-interface)."""
    return list(card.get("needs_interface") or [])


def ends_after(card):
    """The tasks that must be Done before this card is closed, though it may begin before them: --passes-after and --needs-interface."""
    return [*(card.get("passes_after") or []), *needs_face(card)]


def strict(card):
    """A card that started under these rules (the tool marks it at the assign). A card that started before keeps the rules it started with."""
    return (card.get("rules") or 0) >= 2


def final_traits(card, record, typed):
    """The traits of a card when its list is called final: the fields the list keeps. The product manager names them from the whole table, where the
    words of the card are only a hint: `none: <why>` is an answer, silence is none. A trait that is on the list already stays until others are named."""
    from team_probes import probes_of, propose, rows
    hints = dict(propose({**card, "criteria": record["criteria"]}))
    if typed is None and (record.get("traits") is not None or not applies(card, "probes") or card.get("kind") == "documents"):
        if hints and record.get("traits") is None:
            print(f"NOTE its words may mean the traits {', '.join(f'{t} ({why})' for t, why in hints.items())}. At depth {depth_of(card)} none is asked for: --traits names them all the same")
        return {}
    word, _, why = (typed or "").partition(":")
    if typed is None or word.strip().lower() == "none" and len(why.split()) < 3:
        lines = "".join(f"\n  {name}: {what}" + (f"   <- hint: {hints[name]}" if name in hints else "") for name, what, _ in rows())
        raise Refused(f"Which of these traits does task {card['task']} have? Each brings the questions that found its faults before, and the report and the verdict answer them. "
                      f"Read the whole table; a hint is only a word of the card, and a missing hint says nothing.{lines}\nAdd --traits \"<trait>,<trait>\", or --traits \"none: <why, in three words or more>\"")
    if word.strip().lower() == "none":
        return {"traits": [], "traits_none": " ".join(why.split()), "probes": []}
    names = [t.strip() for t in typed.split(",") if t.strip()]
    return {"traits": names, "traits_none": "", "probes": [list(p) for p in probes_of(names)]}


def attack_lines(a, card, verdict=False):
    """The attack lines a report (or the verdict of a deep card) must carry; the fields for the record."""
    got = {k: (getattr(a, k, None) or "").strip() for k in ("attacked", "not_attacked")}
    if verdict:
        if depth_of(card) == "deep" and applies(card, "review") and not got["attacked"]:
            raise Refused(f"Task {a.task} has depth deep: the verdict names the reviewer's own attacks: add --attacked \"<what you attacked, and how>\"")
        return {k: v for k, v in got.items() if v}
    if not applies(card, "attacked"):
        return {k: v for k, v in got.items() if v}
    if not got["attacked"]:
        raise Refused("A report says what the builder attacked before the reviewer does: add --attacked \"<many callers at once; a caller that hangs; a call that "
                      "breaks half-way; ...>\" (one line or more)" + ("" if depth_of(card) == "light" else " and --not-attacked \"<what you did not attack>\""))
    if depth_of(card) != "light" and not got["not_attacked"]:
        raise Refused("A report also says what was not attacked, so the reviewer starts there: add --not-attacked \"<what>\" (\"nothing I know of\" is an answer)")
    return {k: v for k, v in got.items() if v}


def defect_list(a, first):
    """The defects of a NOT PASS, each with its class. Returns the list for the record."""
    out = []
    for text in getattr(a, "defect", None) or []:
        kind, _, what = text.partition(":")
        if kind.strip().lower() not in CLASSES or len(what.split()) < 2:
            raise Refused(f"A defect names its class and what is wrong: --defect \"<{'|'.join(CLASSES)}>: <text>\" ({'; '.join(f'{k} = {v}' for k, v in CLASSES.items())}). "
                          f"'{text[:60]}' has no such class. A finding of no class does not return the task: put it in --follow-up \"<text>\", which becomes a card of its own")
        out.append({"class": kind.strip().lower(), "text": what.strip()})
    if getattr(a, "defects", None) and not out:
        raise Refused(f"A NOT PASS names each defect with its class: --defect \"<{'|'.join(CLASSES)}>: <text>\", once for each defect. "
                      "A finding of no class goes into --follow-up and does not return the task")
    if getattr(a, "defects", None) and a.defects != len(out):
        raise Refused(f"--defects says {a.defects} and {len(out)} defects are named with --defect")
    if first and len(out) > first["defects"] and not getattr(a, "severe", None):
        new = len(out) - first["defects"]
        if sum(1 for d in out if d["class"] in HARD) < new:
            raise Refused(f"Round 1 of task {a.task} listed {first['defects']} defects and the list is closed; {len(out)} is more. A new defect after the first "
                          f"review needs one of the classes {', '.join(HARD)} ({'; '.join(CLASSES[k] for k in HARD)}). Put any other new finding in --follow-up \"<text>\"")
    return out

