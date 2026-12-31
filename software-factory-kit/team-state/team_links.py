"""The needs of a card, one by one. A list that is written whole drops what its writer forgot, and a lost need lets a task start on code that is not there.
So a need is added with its reason (--need-add NN="<file or name used>") or taken off with its reason (--need-drop NN --reason "..."). A list that is
written whole (--needs, or a file of cards) is refused when it would drop one, unless --replace-needs says that this is meant; then each loss is printed."""
from team_core import HUB, Refused, journal
from team_roles import task_id


def real(card):
    return [n for n in (card or {}).get("needs") or [] if n != "none"]


def pair(text, flag, need_reason=True):
    """NN=<why>, as typed."""
    need, _, why = (x.strip() for x in str(text).partition("="))
    if not need or need_reason and not why:
        raise Refused(f"A need is added with what it is for: {flag} NN=\"<the file, contract or symbol it uses>\"")
    return need, why


def kept(old, new, replace):
    """Refuse a list of needs that forgets one; with `replace` say each loss. Asked by the command of one card and by a file of cards."""
    lost = [n for n in real(old) if n not in real(new)]
    if lost and not replace:
        raise Refused("; ".join(f"WOULD DROP {n} from {new['task']}" + why(old, n) for n in lost) + f". One need goes with: team.py card {HUB} {new['task']} --need-drop {lost[0]} --reason \"<why it is no need>\". "
                      "To replace the whole list on purpose: add --replace-needs")
    for n in lost:
        print(f"DROPPED {n} from {new['task']}" + why(old, n))
    return lost


def why(card, need):
    said = (card.get("needs_why") or {}).get(need)
    return f" (it was there for: {said})" if said else ""


def links(a, old, card):
    """The needs of this card after the command `a`: `card` holds the list of --needs already, `old` what stood there. Returns the card."""
    adds, drops = [pair(t, "--need-add") for t in a.need_add or []], [n.strip() for t in a.need_drop or [] for n in t.split(",") if n.strip()]
    whys = [pair(t, "--needs-why", False) for t in a.needs_why or []]
    if not (adds or drops or whys or a.needs is not None):
        return card
    if a.needs is not None and (adds or drops):
        raise Refused("--needs writes the whole list, --need-add and --need-drop change one need: one of the two ways in one command")
    if a.role != HUB and not (a.role == "product-manager" and card["status"] == "Specified"):
        raise Refused("The coordinator, or the product manager while the card is Created, says what a card needs and why")
    if a.needs is not None:
        kept(old, card, a.replace_needs)
    if drops and len((a.reason or "").split()) < 2:
        raise Refused(f"A need goes with its reason: team.py card {a.role} {a.task} --need-drop {drops[0]} --reason \"<why it is no need>\"")
    for n in drops:
        if n not in real(card):
            raise Refused(f"Task {a.task} does not need task {n}: its needs are {', '.join(real(card)) or 'none'}")
    needs = [n for n in real(card) if n not in drops] + [n for n, _ in adds if n not in real(card)]
    reasons = {n: w for n, w in {**(card.get("needs_why") or {}), **dict(adds)}.items() if n in needs}   # a need that was taken off takes its reason with it
    for n, w in whys:
        if n not in needs or not w:
            raise Refused(f"--needs-why \"<a need of this card>=<the file, contract or symbol it waits for>\"; the needs of task {a.task} are {needs or 'none'}")
        reasons[n] = w
    if a.task in needs:
        raise Refused(f"Task {a.task} cannot need itself")
    for n in needs:
        task_id(n, "task id in --needs")
    card = {**card, "needs": needs, **({"needs_why": reasons} if reasons or card.get("needs_why") else {})}
    for n in drops:
        print(f"DROPPED {n} from {a.task}: {a.reason}")
        journal(a.role, "need-dropped", task=a.task, need=n, reason=a.reason)
    a.reason = None if drops else a.reason   # it was the reason of the need, not of a change of hands
    return card
