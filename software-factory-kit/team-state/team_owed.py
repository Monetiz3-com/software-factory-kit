"""What has to be known about a joined commit before its merge is recorded: the caught faults of its deep tasks planted again on it, and a walk
of every journey that its files can break. One gate for every way a merge is recorded: before the branch moves it refuses, and where the
branch has moved already (a merge on the code host, team.py landed) the merge record names what was left out. The merge role owes that until it is done."""
from team_checks import proofs_of
from team_core import KEPT, ROOT, Refused, card_of, lines_of, load
from team_depth import depth_of
from team_journey import left, record_of
from team_land import git, same

AGAIN = "proofs-again"   # the receipt in the journal of the merge role


def deep_proofs(held):
    """The caught faults of these deep tasks, [(task, .., the commit of its PASS)], each patch once: what is planted again on the joined commit."""
    found = {(p["task"], p["digest"]): p for t, _, head in held if depth_of(card_of(t)) == "deep" for p in proofs_of(t) if p["result"] == "caught" and p["kind"] == "fault" and same(p["commit"], head)}
    return list(found.values())


def receipt(role, made, wanted):
    """What repeating these proofs on this commit gave, {proof: result}, or None: the merge role has not done it, or not for all of them. The
    closed list: every one of them was caught again. After the merge it counts too where the coordinator was told of the others."""
    kept = [e for e in lines_of(ROOT / f"journal/{role}.jsonl") if e.get("event") == AGAIN and same(e.get("commit"), made) and isinstance(e.get("proofs"), dict) and wanted <= set(e["proofs"])]
    return kept[-1]["proofs"] if kept and (kept[-1].get("told") or not open_in(kept[-1]["proofs"], wanted)) else None


def open_in(results, wanted=None):
    """The proofs that did not catch their fault again, whatever else the run said of them."""
    return sorted(p for p in (results if wanted is None else wanted) if results.get(p) != "caught")


def files_between(root, base, made, heads=()):
    """The files that a join changed, or None when git here cannot tell. The own change of each task counts too: a merge that was made as a rebase names only its last commit."""
    seen = [git(root, "diff", "--name-only", "--no-renames", base, made)] if root and base and made else [None]
    seen += [git(root, "diff", "--name-only", "--no-renames", f"{base}...{h}") for h in heads if seen[0] is not None and git(root, "rev-parse", "--verify", "-q", f"{h}^{{commit}}")]
    return None if None in seen else sorted({f for text in seen for f in text.splitlines()})


def owed_on(role, root, base, made, held):
    """[(kind, name, what to do)] of everything that is not known yet about this commit."""
    wanted = {p["id"] for p in deep_proofs(held)}
    out = [] if not wanted or receipt(role, made, wanted) else [
        ("proofs", "", f"the {len(wanted)} proofs of the deep tasks were not repeated on {made[:12]}, or not every one caught its fault again, so nobody knows whether joining switched a part or its test off")]
    return out + [("journey", name, f"JOURNEY {name}: a file it depends on changed" + ("" if files else ", or nobody can tell which files changed") + f". In the copy of the commit: `{run}`   then: {record_of(role, name, made, [t for t, _, _ in held])}")
                  for files in [files_between(root, base, made, [h for _, _, h in held])] for name, run in left(files, made, [t for t, _, _ in held])]


def gate(role, root, base, made, held, moved, reason=""):
    """The one gate. Not moved yet: refuse while something is owed (the proofs may be left out with a reason, which is kept). Moved: say and
    return what was left out. Returns what the merge record says of it."""
    wanted, owed = {p["id"] for p in deep_proofs(held)}, owed_on(role, root, base, made, held)
    done = receipt(role, made, wanted) if wanted else None
    keep, reason = {"proofs_again": done} if done else {}, " ".join((reason or "").split())
    if reason and any(kind == "proofs" for kind, *_ in owed):
        print(f"LEFT OUT: the {len(wanted)} proofs of the deep tasks were not repeated on {made[:12]}: {reason}")
        keep, owed = {"proofs_left_out": reason}, [o for o in owed if o[0] != "proofs"]
    if owed and not moved:
        kind, _, text = owed[0]
        raise Refused(text[0].upper() + text[1:] + f". Run: team.py candidate {role} --prove. To leave it out, with a reason that is kept: team.py candidate {role} --move --without-proofs \"<why>\"" if kind == "proofs"
                      else "The development branch was not moved: " + "\n".join(t for k, _, t in owed if k == "journey"))
    for kind, _, text in owed:
        print(f"LEFT OUT at this merge, and owed now: {text}" + (f". Run: {again_on(role, made, held)}" if kind == "proofs" else ""))
    return {**keep, **({"left_out": [f"{kind} {name}".strip() for kind, name, _ in owed], "left_out_base": base or ""} if owed else {})}


def again_on(role, made, held):
    return f"team.py candidate {role} {','.join(t for t, _, _ in held)} --prove --on {made}"


def owed_lines(role, only=None):
    """What the merge role owes: whatever a merge record says was left out, as long as nothing shows that it was done since."""
    from team_land import repository
    out, seen, root = [], set(), repository(None)
    for r in (load(f"{ROOT}/landed/{n}") for n in (KEPT.of("landed", only) if only else KEPT.names("landed"))):
        made = r.get("run_on") or r["commit"]
        if not r.get("left_out") or r.get("gone") or made in seen or only and r["task"] != only:
            continue
        seen.add(made)
        held = [(t, "", load(p).get("head") or "") for t in r.get("with") or [r["task"]] for p in [ROOT / f"landed/{t}--{r['branch'].replace('/', '_')}.json"] if p.exists()]
        for kind, name, text in owed_on(role, root, r.get("left_out_base") or None, made, held):
            if f"{kind} {name}".strip() in r["left_out"]:
                out.append(f"left out at the merge of task {', '.join(t for t, _, _ in held)}: {text}" + (f". Run: {again_on(role, made, held)}" if kind == "proofs" else ""))
    return out
