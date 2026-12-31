"""Who wrote an answer of the owner. Every record that carries the owner's words says which role wrote it, in which chat and on which computer, and which message of the owner it repeats: typed by the owner, when these very
words stand in a message that a person typed in this chat, else reported by the role. A yes to money, to a permission or to the main branch needs the first kind (setting owner.typed = must): without it nothing is
recorded and the work waits. The messages themselves are never kept: a file of this computer holds a mark of each word, made with a random number of its own.
What this cannot do: on an account that several people or agents share, only a sign-in of its own or a signature proves who typed."""
import hashlib
import json
import re
import secrets
import sys

from team_core import HUB, ROOT, Refused, lines_of, now, on, put, read_time
from team_programs import computer
from team_settings import GROUPS, setting

HEARD, KEEP = ".heard", 40
TYPED = "typed by the owner"
MONEY = re.compile(r"(?i)\b(money|spend|pay|paid|buy|purchase|rent|subscribe|budget)\b")
# a turn that no person began: the wake line of a save, a message of another chat, a notice of the program
NOT_A_PERSON = re.compile(r"Nobody typed this|new record from [a-z0-9-]+|^\s*WAKE |^\s*<(cross-session-message|task-notification|system-reminder|webhook|wake|teammate-message)\b", re.M)


def words(text):
    return re.findall(r"\w+", str(text or "").lower())


def marks(text, salt):
    return [hashlib.sha256(f"{salt}{w}".encode("utf-8", "surrogateescape")).hexdigest()[:12] for w in words(text)]


def heard():
    path = ROOT / HEARD
    try:
        return json.loads(path.read_text()) if path.exists() else {"salt": secrets.token_hex(8), "said": []}
    except ValueError:
        return {"salt": secrets.token_hex(8), "said": []}


def cmd_heard(a):
    """Asked by the hook that runs when a turn begins: what the person typed, on the standard input as the product gives it. Only a mark of each word is kept, on this computer."""
    raw = "" if sys.stdin.isatty() else sys.stdin.read()
    given = json.loads(raw) if raw.lstrip()[:1] == "{" and raw.rstrip()[-1:] == "}" else {}
    text = given.get("prompt") if isinstance(given, dict) else None
    if a.role != HUB or not isinstance(text, str) or not words(text) or NOT_A_PERSON.search(text):
        return   # the owner speaks with the coordinator; a turn that the runner or another chat began is nobody's word
    kept = heard()
    kept["said"] = [*kept["said"], {"at": now(), "chat": str(given.get("session_id") or "")[:12], "id": hashlib.sha256(f"{kept['salt']}{now()}{text}".encode("utf-8", "surrogateescape")).hexdigest()[:12], "words": marks(text, kept["salt"])}][-KEEP:]
    put(HEARD, json.dumps(kept))


def origin(role, said, since=""):
    """{role, chat, computer, message, kind} of these words. `since`: they answer a question of that time, so an older message is none of the answer."""
    kept, found = heard(), None
    mine = marks(said, kept["salt"])
    for m in reversed(kept["said"]):
        if since and read_time(since) and read_time(m["at"]) < read_time(since):
            break
        if mine and any(m["words"][i:i + len(mine)] == mine for i in range(len(m["words"]) - len(mine) + 1)):
            found = m
            break
    last = kept["said"][-1] if kept["said"] else {}
    return {"role": role, "chat": (found or last).get("chat", ""), "computer": computer(), "message": f"{found['id']} {found['at']}" if found else "", "kind": TYPED if found else f"reported by {role}"}


def must():
    return (setting("owner") or {}).get("typed") == "must"


def typed(role, said, what, since=""):
    """The origin of the owner's words for something that needs the owner's own hand; refused when nobody typed them here."""
    asked = re.fullmatch(r"(?:(.*) \(question )?(Q\S+?)\)?", (said or "").strip(), re.S)   # the owner's answer to a recorded question stands for the words: so another role than the coordinator names it
    if asked:
        from team_owner import answer_origin
        found = answer_origin(asked[2])
        if found and (found["kind"] == TYPED or not must()):
            return found
        said = asked[1] or said
    found = origin(role, said, since)
    if must() and found["kind"] != TYPED:
        raise Refused(f"ANSWER WITHOUT AN AUTHOR: {what} needs words that the owner typed in the chat of the {HUB}, and no message there since {since or 'it was opened'} holds these. The work waits. Ask the owner to type the answer in this chat, "
                      f"then record exactly those words; another role names the answered question: --owner-said <its id>. (On an account that several share, only a sign-in or a signature proves who it was.)")
    return found


def sensitive(question):
    """What of the three this question of the owner is about, or ""."""
    from team_settings import main_name
    text = f"{question.get('question', '')} {question.get('options', '')}"
    return "a permission" if question.get("permit") else "money" if question.get("about") == "money" or MONEY.search(text) else \
        f"the branch {main_name()}" if question.get("about") == "main" or re.search(rf"(?i)\b(the |to |into )?{re.escape(main_name())} branch\b|\bbranch {re.escape(main_name())}\b", text) else ""


# The settings that protect the owner and the proof: the value that protects. For a list or a group it is each thing in it.
PROTECTS = {"agents.definition": "must", "owner.typed": "must", "readiness.hold": "yes", "proof": "risk", "never": None, "private": None, "checks.full": None, "checks.quick": None}


def lowered(was, new):
    """The protections that the new settings take away."""
    def at(cfg, key):
        for part in key.split("."):
            cfg = cfg.get(part) if isinstance(cfg, dict) else None
        return cfg
    from team_settings import SETTINGS
    held = lambda cfg, key: at(cfg, key) if at(cfg, key) is not None else SETTINGS[key][0] if key in SETTINGS else None   # not set: what the kit takes then
    out = []
    for key, strong in PROTECTS.items():
        before, after = held(was, key), held(new, key)
        if strong is not None and before in (strong, strong == "yes") and before is not None and before != after or \
                strong is None and isinstance(before, (list, dict)) and any(x not in (after if isinstance(after, (list, dict)) else []) for x in before):
            out.append(key)
    return out


def protected(a, was, new):
    """A protection goes only with the owner's word, typed where the project asks for that. Returns what the journal says of it."""
    gone = lowered(was, new)
    if not gone:
        return {}
    if not (a.owner_said or "").strip():
        raise Refused(f"{', '.join(gone)} protects the owner and the proof, and the {HUB} does not take it away: ask the owner, then add --owner-said \"<the owner's words>\"")
    return {"owner_said": a.owner_said, "origin": typed(HUB, a.owner_said, f"taking back the protection {', '.join(gone)}"), "lowered": gone}


def by_hand(before, text):
    """Asked by the save: why these settings are not taken, or None. What an editor took away has no line in the journal that names the owner's word."""
    try:
        gone = lowered(json.loads(before or "{}"), json.loads(text))
    except ValueError:
        return "not valid JSON; write it with team.py, not by hand"
    said = {k for e in lines_of(ROOT / f"journal/{HUB}.jsonl") if e.get("event") == "setting" for k in e.get("lowered") or []} if gone else set()
    left = [k for k in gone if k not in said]
    return f"{', '.join(left)} protects the owner and the proof, and no word of the owner takes it away: team.py setting {HUB} --key {left[0]} --value ... --owner-said \"...\"" if left else None


def owner_setting(names, value):
    if names[1:] != ["typed"] or value not in ("must", "note"):
        raise Refused("owner.typed is must (a yes to money, a permission or the main branch counts only when the owner typed it in the coordinator's chat) or note (the record says who wrote it, and nothing waits for it)")


GROUPS["owner"] = (owner_setting, lambda: [])
on("setting-asked", protected)
on("settings-saved", by_hand)
on("origin", origin)
on("typed", typed)
on("sensitive", sensitive)
