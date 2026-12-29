"""Who rests, until when and why. A role rests by the owner's pause (the record `paused` of the settings, which team_owner writes) of the whole
team or of some roles, by the coordinator's order for some roles (the same record, with a reason in place of the owner's words), or by the
usage limit of the product, where the project names a command that prints it (setting usage_probe). Every part that asks for a role's work or gives it some asks here."""
import json
import os
import re
import signal
import subprocess
import time
from datetime import datetime, timezone

from team_core import HUB, ROOT, aged, put, read_time
from team_settings import LIMITS, config, setting

ASKED = ROOT / ".usage"         # on this computer only: the last answer of the probe
SAID = ROOT / ".rest-named"     # on this computer only: the rests of which this chat was told that they are over
FRESH, SOON, LIMIT = 300, 20, LIMITS["LIMIT_PROBE"]   # seconds an answer of the probe counts, the same for one that holds the team, and seconds it may take
ANSWER = re.compile(r"(\d{1,3})(?:\.\d{1,3})?\s*%?(?:\s+(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d)(?::\d\d)?\s*(?:UTC|Z)?)?")


def over_now(rest):
    """True when the time this pause was given for has passed: it ended by itself."""
    until = read_time(rest.get("until"))
    return until is not None and until <= datetime.now(timezone.utc)


def pauses():
    """Every pause on record, over or not: {"" for the whole team, or a role: its record}."""
    kept = config().get("paused") or {}
    return {**({"": kept} if "owner_said" in kept else {}), **(kept.get("roles") or {})}


def resting():
    """{role: its record} of the roles that were put to rest, while it holds. The whole team at rest is paused()."""
    return {role: rest for role, rest in pauses().items() if role and not over_now(rest)}


def ordered(rest):
    """True for a rest that the coordinator ordered: it ends by the coordinator's word too. The owner's rest ends by the owner's."""
    return "owner_said" not in rest


def word(rest):
    """Whose word a rest is, and the words."""
    return (f"by the {HUB}'s order", rest.get("reason", "")) if ordered(rest) else ("by the owner's word", rest.get("owner_said", ""))


def go_on(roles, rests):
    """The command that ends the rest of these roles."""
    return f"team.py resume {HUB} --roles {roles} " + ("--reason \"<why>\"" if rests and all(map(ordered, rests)) else "--owner-said \"<the owner's words>\"")


def paused(role=""):
    """The one line that is shown while the owner has the whole team paused, or this role at rest; else an empty text."""
    whole, own = pauses().get("") or {}, resting().get(role) or {}
    if whole and not over_now(whole):
        return (f"PAUSED by the owner ({whole.get('time', '')}): \"{whole.get('owner_said', '')}\". Nothing is due, no task starts and the tool makes no routine move until the owner "
                f"says go on in the coordinator's chat: team.py resume {HUB} --owner-said \"<the owner's words>\"" + (f". It ends by itself at {whole['until']}" if whole.get("until") else ""))
    return f"{rest_text(role, own)} Nothing is due from {role} and it gets no work; the other roles go on." if own else ""


def rest_text(role, rest):
    whose, said = word(rest)
    return (f"RESTS {role}, {whose} ({rest.get('time', '')}): \"{said}\", until {rest_end(rest)}. "
            f"It goes on{' earlier' if rest.get('until') else ''} with: {go_on(role, [rest])}.")


def rest_end(rest):
    return rest.get("until") or f"the {HUB if ordered(rest) else 'owner'} says go on"


def rests(role):
    """The one line for a role that does nothing now: by a word of the owner or the coordinator, or because the usage limit is almost reached. Else an empty text."""
    used = usage()
    return paused(role) or (f"RESTS {role}: {usage_line()}. Save your records and end the turn: nothing is due and nothing starts until the use is under {setting('usage_save_at')}% again."
                            if used and used["percent"] >= setting("usage_save_at") else "")


def rest_lines():
    """Who rests, for the brief and the cycle of the coordinator."""
    return [rest_text(role, rest) for role, rest in sorted(resting().items())]


def ended_lines():
    """What the coordinator is told once: the rests that ended by themselves."""
    past = {f"{role}@{rest['until']}": (role, rest) for role, rest in pauses().items() if over_now(rest)}
    told = SAID.read_text().splitlines() if SAID.exists() else []
    new = [key for key in sorted(past) if key not in told]
    if new:
        put(".rest-named", "\n".join(sorted(past)) + "\n")
    return [f"REST OVER: {past[k][0] or 'the whole team'} rested until {past[k][1]['until']}, and that time has passed. What is due is due again." for k in new]


def usage():
    """What the project's probe says about the use of the product's limit: {"percent", "reset"}; {} where it gave no such answer, None
    where the project names no probe. What it prints is data: one number and, if known, one time. Everything else is refused, never shown."""
    command = setting("usage_probe")
    if not command.strip():
        return None
    try:
        kept = dict(json.loads(ASKED.read_text() if ASKED.exists() else "{}"))
    except (ValueError, TypeError):   # cut off or damaged: it is asked again
        kept = dict()
    last = ANSWER.fullmatch(str(kept.get("said") or ""))
    lasts = SOON if last and int(last[1]) >= setting("usage_finish_at") else FRESH   # an answer that stops the team is asked again soon: the limit may be free before its time
    if kept.get("command") != command or not 0 <= time.time() - kept.get("at", 0) < lasts:
        kept = {"command": command, "at": time.time(), "said": ask(command)}
        put(".usage", json.dumps(kept))
    found = ANSWER.fullmatch(kept["said"])
    reset = f"{found[2]} {found[3]} UTC" if found and found[2] else ""
    return {"percent": int(found[1]), "reset": reset} if found and (not reset or read_time(reset)) else {}


def ask(command):
    """The first 200 characters the probe prints; "" when it fails or runs too long. Whatever it started ends with it."""
    from team_roles import code_folder
    run = subprocess.Popen(["bash", "-o", "pipefail", "-c", 'bash -c "$1" | head -c 200', "usage_probe", command], cwd=str(code_folder(None) or ROOT),
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        said = run.communicate(timeout=LIMIT)[0]
    except subprocess.TimeoutExpired:
        os.killpg(run.pid, signal.SIGKILL)
        run.communicate()
        return ""
    return said.decode("utf-8", "replace").strip() if run.returncode == 0 else ""


def usage_line():
    """How much of the usage limit is used, in words: for the brief, the page and doctor."""
    used = usage()
    if used is None:
        return "usage limit: not watched"
    if not used:
        return "usage limit: not known (the project's command, setting usage_probe, printed no number with a time beside it, or none in time)"
    return aged(f"usage limit: {used['percent']}% used" + (f", it starts anew at {used['reset']}" if used["reset"] else ""))


def usage_stop():
    """Why nothing new starts because of the usage limit, or ""."""
    used = usage()
    return f"{usage_line()}: from {setting('usage_finish_at')}% on nothing new starts. Land what is finished" if used and used["percent"] >= setting("usage_finish_at") else ""
