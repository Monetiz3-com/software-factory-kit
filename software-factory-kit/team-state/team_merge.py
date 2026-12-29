#!/usr/bin/env python3
"""Merge driver for the JSON records two roles may write at the same time (status, cards, acceptance lists,
document records). Without it git stops on the two versions and no later save of that role passes.
Each field is merged on its own: a field only one side changed keeps that change; a field both sides changed
takes the value of the newer record. Lists of entries with an id (acceptance points) and tables (document files)
are merged entry by entry. A reworded acceptance point wins over a verdict on its old text: it is verified again.
Two roles that create the same new record file at the same moment are merged the same way: each side's entries are
kept. Only one thing stops the merge: one entry (a row of a table, or a list item with an id) that both sides added
with different content. It is named in .merge-clash, which sync.sh prints. Status records and the settings never
stop: there a field both sides changed takes the newer value. A task card is joined field by field: two changes to
different fields are both kept, and one field that both sides set to different values stops the merge, with the
field and both values named, because a card has one stage and one holder and the tool does not choose between two.
sync.sh names this driver; .gitattributes gives it the records. Usage (by git): team_merge.py <base> <ours> <theirs> [<path>]"""
import json
import sys

CLASH = []   # entries both sides added with different content
NEWER_WINS = ("status/", "tasks/", "config.json")


def read(path):
    text = open(path).read()
    return json.loads(text) if text.strip() else {}


def stamp(record):
    return (record.get("updated") or record.get("time") or "") if isinstance(record, dict) else ""


def by_id(value):
    return isinstance(value, list) and all(isinstance(x, dict) and "id" in x for x in value)


def content(entry):
    return {k: v for k, v in entry.items() if k not in ("time", "updated")}


def both_added(key, old, one, two, strict):
    """Note an entry that is new on both sides and not the same: a real clash, which no rule can settle."""
    record = lambda d: isinstance(d, dict) and any(not isinstance(v, dict) for v in d.values())   # a row with fields, not a table of rows
    if strict and old is None and record(one) and record(two) and content(one) != content(two):
        CLASH.append(str(key))


def merge(base, a, b, b_newer, strict=False):
    if a == b or b == base:
        return a
    if a == base:
        return b
    if isinstance(a, dict) and isinstance(b, dict):
        base = base if isinstance(base, dict) else {}
        for k in a:
            both_added(k, base.get(k), a[k], b.get(k), strict and k in b)
        if "text" in a and "passes" in a and a.get("text") != b.get("text"):   # an acceptance point reworded on one side
            return a if a.get("text") != base.get("text") else b
        newer = stamp(b) >= stamp(a) if stamp(a) or stamp(b) else b_newer
        return {k: merge(base.get(k), a.get(k), b.get(k), newer, strict) for k in list(a) + [k for k in b if k not in a]
                if k in a or k in b}
    if by_id(a) and by_id(b):
        old = {x["id"]: x for x in base} if by_id(base) else {}
        one, two = {x["id"]: x for x in a}, {x["id"]: x for x in b}
        for i in set(one) & set(two):
            both_added(i, old.get(i), one[i], two[i], strict)
        return [merge(old.get(i), one.get(i, two.get(i)), two.get(i, one.get(i)), b_newer, strict) for i in sorted(set(one) | set(two))]
    if base is None and isinstance(a, list) and isinstance(b, list):
        return a + [x for x in b if x not in a]   # a list both sides started: every item of both
    if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool):
        return max(a, b)   # counters: revision, turns
    return b if b_newer else a


FIELD = []   # fields of a task card that both sides set to different values
CARD_NEWER = ("updated",)   # the time of the last change: the later one
CARD_ADDED = ("owner_moves",)


def card(base, shared, mine):
    """Join two changes of one task card. sync.sh replays this role's records on the shared copy, so the first
    version is the shared one and the second is this role's."""
    out = {}
    place = lambda c: (c.get("status"), c.get("step"))   # status and step are one value: the place of the card
    if place(shared) != place(mine) and place(base) not in (place(shared), place(mine)):
        FIELD.append(("status and step", list(place(shared)), list(place(mine))))
    took = mine if place(shared) == place(base) else shared
    for k in list(shared) + [k for k in mine if k not in shared]:
        old, a, b = base.get(k), shared.get(k), mine.get(k)
        if k in ("status", "step"):
            value = took.get(k)
        elif a == b or b == old:
            value = a
        elif a == old:
            value = b
        elif k in CARD_NEWER:
            value = max(a or "", b or "")
        elif k in CARD_ADDED and isinstance(a, list) and isinstance(b, list):
            value = a + [x for x in b if x not in a]   # a list the tool only adds to: the entries of both
        else:
            FIELD.append((k, a, b))
            continue
        if k in ("status", "step") and any(f[0] == "status and step" for f in FIELD):
            continue
        if value is not None or k in shared and k in mine:
            out[k] = value
    return out


def main(base, ours, theirs, path=""):
    try:
        old, mine, other = read(base), read(ours), read(theirs)
    except ValueError as why:   # git then reports the clash for this file, and sync.sh names the way back
        sys.stderr.write(f"team_merge: {path or 'a record'} is not valid JSON in one of the copies ({why}); it is left for a person\n")
        return 1
    if path.startswith("tasks/") and all(isinstance(x, dict) for x in (old, mine, other)):
        merged = card(old, mine, other)
        if FIELD:
            with open(".merge-clash", "a") as out:
                out.write("".join(f"{path}: the field {k} was changed by another agent to {json.dumps(a, ensure_ascii=False)} and by you to "
                                  f"{json.dumps(b, ensure_ascii=False)}\n" for k, a, b in FIELD))
            return 1
    else:
        merged = merge(old, mine, other, stamp(other) >= stamp(mine), strict=not path.startswith(NEWER_WINS))
    if CLASH:   # the two versions stay as git left them; sync.sh names the entry and the way back
        with open(".merge-clash", "a") as out:
            out.write("".join(f"{path}: the entry {key} was written by you and by another agent, with different content\n" for key in CLASH))
        return 1
    with open(ours, "w") as out:
        out.write(json.dumps(merged, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
