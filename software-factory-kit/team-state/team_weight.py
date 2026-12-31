"""How much proof each point of a card gets, by what can go wrong (setting proof = risk). Full proof is a planted fault for the point itself, caught by a test of its builder: every point of a card
that touches a risk of the project, every point whose words speak of one, and every point that failed once. The other points keep their test, the reviewer runs it, and the reviewer plants three faults among them:
one that stays green puts the whole card back to full proof. The report compares what was really changed with the places of the risks. All of it is read from records that are never taken away, so the
proof of a card can rise and never fall; the number of faults that the depth of a card asks for stays beside it."""
import re

from team_checks import proofs_of
from team_core import on, records
from team_depth import RISKS, risk_of, touches
from team_evid import builder_of, counted
from team_land import git, repository
from team_settings import setting, settings

SAMPLE = 3
# The words by which a point speaks of a risk, in the language of the kit; the project's own stand in the setting risk.<word> as word:<text>.
WORDS = {"access": r"sign(ing|s|ed)?[- ]?in\b|log(ging|s|ged)?[- ]?in\b|password|permission|\brights\b|not allowed|forbidden|\badmin", "tenant": r"\btenant|another (company|customer|account)|other (companies|customers|accounts)",
         "erase": r"\b(delet|eras|purg|wip(e|ing))", "data": r"\b(lost|loses?|losing|overwrit|backup|restor)", "money": r"\b(money|price|invoice|refund|payment|pays?\b|paid|charg|currenc|tax\b)", "migration": r"\bmigrat|older? (database|version of the data)|schema",
         "truth": r"\b(source|cite[sd]?|citation|quot(e|ed|es))\b"}


def by_risk():
    return setting("proof") == "risk"


def places():
    named = settings().get("risk")
    return {word: list(v) for word, v in named.items() if word in RISKS and isinstance(v, list)} if isinstance(named, dict) else {}


def spoken(text):
    """The risk that these words speak of, or ""."""
    low = str(text).lower()
    own = {word: [p[5:].strip().lower() for p in v if p.startswith("word:")] for word, v in places().items()}
    return next((word for word in RISKS if word in WORDS and re.search(WORDS[word], low) or any(w and w in low for w in own.get(word, []))), "")


def really(card, commit):
    """The first risk that the files of this commit touch, whatever the card says, or ""."""
    root = repository(None)
    if not root or not commit or not places():
        return ""
    from team_joined import branch_tip
    files = (git(root, "diff", "--name-only", f"{branch_tip(root)}...{commit}") or "").splitlines()
    seen = {"task": card["task"], "holds": files, "components": []} if files else None
    return next((f"{word}: {place}" for word, v in places().items() for place in [touches(seen, [p for p in v if not p.startswith("word:")])] if place), "") if seen else ""


def failed_once(task):
    return {e["id"] for e in records("journal") if e.get("event") == "verify" and e.get("task") == task and not e.get("passes")}


def stayed_green(card, every):
    """The faults of another role than the builder that no test saw: they put the card back to full proof, also when a later test sees them."""
    return [p for p in every if p["role"] != builder_of(card) and p["result"] == "survived"]


def full_points(card, commit=""):
    """{id of a point: why it gets full proof}, by the card, by the change itself and by what happened to it."""
    points, every = counted(card["task"]), proofs_of(card["task"])
    whole = risk_of(card) and f"the card touches {risk_of(card)}" or really(card, commit) and f"the change touches {really(card, commit)}" or \
        next((f"fault {p['id']} at point {p['point']} stayed green" for p in stayed_green(card, every)), "")
    failed, out = failed_once(card["task"]), {}
    for p in points:
        why = whole or ("it failed once" if p["id"] in failed else "") or (f"it speaks of {RISKS[spoken(p['text'])]}" if spoken(p["text"]) else "")
        if why:
            out[p["id"]] = why
    return out


def lack(card, move, given, held):
    """What the proof of a report or of a PASS lacks by risk; "" when nothing does. `held`: (role, commit) -> the caught faults of a role that hold on this commit."""
    if not by_risk() or card.get("kind") == "documents":
        return ""
    task, commit, builder = card["task"], (given.get("refs") or {}).get("commit"), builder_of(card)
    full = full_points(card, commit)
    proven = {p["point"] for p in held(builder, commit)}
    left = [f"{one} ({why})" for one, why in full.items() if one not in proven]
    if left:
        return (f"full proof is owed for point {', '.join(left)}: a planted fault for each, caught by its test on commit {commit}, by the builder: "
                f"team.py prove {builder} {task} --point {left[0].split(' ')[0]} --fault <patch file> --chosen-by <the role that named it> -- <the command of its test>")
    light = [p["id"] for p in counted(task) if p["id"] not in full]
    mine = [p for p in held(given.get("from"), commit) if p["point"] in light] if move == "pass" else []
    if move == "pass" and light and len(mine) < SAMPLE:
        return (f"the points {', '.join(light)} have light proof, so {given.get('from')} plants {SAMPLE} faults of its own among them, and {len(mine)} are recorded on commit {commit}: "
                f"team.py prove {given.get('from')} {task} --point {light[0]} --fault <patch file> -- <the command of its test>. One that stays green puts the whole card back to full proof")
    return ""


def told(card):
    """For who begins a card or reads it: which points get full proof, and why."""
    if not by_risk() or card.get("kind") == "documents":
        return []
    full = full_points(card)
    return ([f"full proof (a planted fault for the point itself, by its builder): {', '.join(f'{one}, {why}' for one, why in full.items())}"] if full else []) + \
        ([f"light proof: every other point keeps its test, and its reviewer plants {SAMPLE} faults among them"] if len(full) < len(counted(card["task"])) else [])


on("proof-by-risk", lack)
on("proof-told", told)
