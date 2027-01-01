"""Is the work of a merged task still on a branch? Read from the files, not from what a commit says of itself: what the merge changed is
compared with the branch as it is now. A later accepted task may change the same lines, and so may any commit made by hand: a line that was
changed still stands. Only a line that was taken out with nothing like it in its place is gone. The work is taken back when nothing of it
is left; when a part that counts (from a QUARTER on, a whole file, or a test) is gone, nobody can tell, and a person looks."""
import functools
import re
import subprocess
from collections import Counter

from team_core import ROOT, load, records
from team_land import whole
from team_settings import ASSERTS, BEGINS, SKIPS

THERE, BACK, UNKNOWN, UNSURE, REPLACED = "there", "taken back", "cannot tell", "a part is gone", "replaced"
QUARTER = 0.25   # less than that of its lines gone is the everyday work on a file
FORM = "--format=%x01%H %P"
RAW = ("--first-parent", "-m", "--raw", "-z", "--no-abbrev", "--no-renames")


def changes(text):
    """[(commit, [its parents], {path: (its content before, after)})] from what git log printed; a content is its mode and number."""
    out = []
    parts = (text or "").split("\0")
    while parts:
        part = parts.pop(0).lstrip("\n")
        if part.startswith("\x01"):
            head, _, part = part[1:].partition("\n")
            out.append((head.split()[0], head.split()[1:], {}))
            part = part.lstrip("\n")
        if part.startswith(":") and out and parts:
            mode, mode2, one, two = part[1:].split()[:4]
            out[-1][2][parts.pop(0)] = (mode + one, mode2 + two)
    return out


class Lines(Counter):
    """The lines of a file with their number, and in `text` in their order."""
    text = ()


def lines_of(text):
    text = [line.strip() for line in text.splitlines() if re.search(r"\w", line)]
    out = Lines(text)
    out.text = text
    return out


READ = {}   # {the name git gives a content: its Lines}, for this run: a name stands for one content for ever, and nobody changes these Lines


def contents(root, blobs):
    """{the mode and number of a file: its Lines}, read in one call, or None when git did not give them all. A file that is no text counts as one line."""
    names, out = sorted({b[6:] for b in blobs if set(b[6:]) != {"0"} and not b.startswith("160000")} - READ.keys()), {}
    data = subprocess.run(["git", "-C", root, "cat-file", "--batch"], input="".join(f"{n}\n" for n in names).encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout if names else b""
    at, texts = 0, READ
    for name in names:
        end = data.find(b"\n", at)
        head = data[at:end].split()
        if end < 0 or len(head) != 3:
            return None
        size = int(head[2])
        body, at = data[end + 1:end + 1 + size], end + size + 2
        texts[name] = lines_of(f"content {name}" if b"\0" in body else body.decode("utf-8", "surrogateescape"))
    for b in blobs:
        out[b] = texts.get(b[6:], Lines())
    return out


COMMENT = re.compile(r"(?:#(?!\[)|//|--|/?\*|;|%|<!--)\s*")


def silent(lines):
    """Is every line of this file a comment, so that nothing of it runs?"""
    return bool(+lines) and all(map(COMMENT.match, lines))


def runs(lines):
    """(the tests of a file that run, those that a mark takes out of the run, the marks that belong to no test and so speak of all), by the line each begins with."""
    on, off, wide, marks, last = [], [], [], [], None
    for line in lines.text:
        mark = SKIPS.search(line) if not COMMENT.match(line) else None
        test = BEGINS.search(line) or mark and re.match(r"x[a-z]+\b", line)
        if mark and re.search(r"\bonly\b|^pytestmark\b", mark.group()) or mark and not test and last is None and not re.match(r"[@#\[]", line):
            wide.append(line)
        elif test:
            last = re.sub(r"^x(?=[a-z])|\.(?:skip|todo|fixme)\b", "", line)
            (off if mark or marks else on).append(last)
            marks = []
        elif mark and re.match(r"[@#\[]", line):
            marks.append(line)
        elif mark and last in on:   # a call in the body of the test
            on.remove(last)
            off.append(last)
    return on, off, wide + marks


def switched_off(before, after):
    """Did this commit take a test out of the run whose text stays? A new test that is skipped from its first day takes none out."""
    (on, off, wide), (_, off2, wide2) = runs(before), runs(after)
    names, now = {*on, *off}, {*runs(after)[0], *off2}
    return bool({*on} & {*off2} or {*wide2} - {*wide} or {*off2} - names and names - now)


def muted(gone, came):
    """The lines of `gone` that assert something and came back as a comment."""
    said = {COMMENT.sub("", line, count=1).strip() for line in came if COMMENT.match(line)}
    return [line for line in gone if ASSERTS.search(line) and line in said]


def added(counters):
    """The sum of many Counters, in time that grows with their size (`sum` copies the whole for each of them)."""
    total = Counter()
    for one in counters:
        total.update(one)
    return total


@functools.lru_cache(maxsize=None)
def asserting(line):
    """Does this line assert something? A comment asserts nothing. Asked once for each line: the same lines come back for every open task."""
    return bool(ASSERTS.search(line)) and not COMMENT.match(line)


def says(lines):
    """How many of these lines assert something."""
    return sum(n for line, n in lines.items() if asserting(line))


def taken_out(gone, came):
    """The lines of `gone` (a Counter) for which nothing like them came in the same commit: a line that was spaced, split, joined or quoted anew has its words
    there, and one that was changed has at least half of them in a line of its own."""
    words = lambda line: Counter(re.findall(r"\w+", line))
    pool, rest = added(words(line) for line in came.elements()), []
    for line in gone.elements():
        if words(line) - pool:
            rest.append(line)
        else:
            pool -= words(line)
    left, out = [w for w in map(words, came.elements()) if w & pool], Counter()
    if len(rest) * len(left) > 100000:   # too many to compare each with each: they count by their number
        return Counter(rest[len(left):])
    for line in rest:
        own = words(line)
        like = max(left, key=lambda w: sum((own & w).values()), default=None)
        if like is not None and 2 * sum((own & like).values()) >= sum(own.values()):
            left.remove(like)
        else:
            out[line] += 1
    return out


def way_in(parents, commit, tip):
    """The commits that came after this one on its way into the branch, the newest first, or None when the branch does not hold it. `parents`: {commit: its parents} of the
    branch. Work that was joined as part of a group came in by a later merge: that merge brings the group and did not come after it; what the group did after this commit did."""
    children = {}
    for one, own in parents.items():
        for p in own:
            children.setdefault(p, []).append(one)
    holds, todo = {commit}, [commit]
    while todo:
        new = [c for c in children.get(todo.pop(), ()) if c not in holds]
        holds.update(new)
        todo += new
    if tip not in holds:
        return None
    out = []
    while tip != commit:
        own = parents[tip]
        if own[0] in holds:
            out.append(tip)
            tip = own[0]
        else:   # the merge that brought the group
            tip = next(p for p in own if p in holds)
    return out


def fates(root, tip, merged, own):
    """{task: (one of the five, why)} for tasks whose merge is part of this branch. `merged`: {task: (its merge commit, the commit of its PASS)}, full
    names; `own`: {commit: the task or other accepted work it belongs to}, or a function that says it of (commit, its parents): "" for a stranger."""
    if not merged:
        return {}
    whose = own if callable(own) else lambda commit, parents: next((own[c] for c in [commit, *parents[1:]] if c in own), "")
    unread = {t: (UNKNOWN, "git here cannot read what the branch holds or what the merge changed") for t in merged}
    first = {c: (parents, files) for c, parents, files in changes(whole(root, "log", "--no-walk=unsorted", *RAW, FORM, *sorted({m for m, _ in merged.values()})))}
    said = whole(root, "ls-tree", "-r", "-z", "--full-tree", tip)
    if said is None or not first:
        return unread
    now = {path: (lambda f: f[0] + f[2])(facts.split()) for facts, _, path in (e.partition("\t") for e in said.split("\0") if e)}
    held = lambda path, after: now.get(path, "") == after or path not in now and set(after[6:]) == {"0"}
    out, open_ones = {}, {}
    for task, (commit, head) in merged.items():
        if commit not in first:
            out[task] = unread[task]
            continue
        files = dict(first[commit][1])
        if len(first[commit][0]) == 1 and head and head != commit:   # a squash names all, a rebase only its last commit: the task's own change fills the rest
            base = (whole(root, "merge-base", head, first[commit][0][0]) or "").strip()
            for _, _, more in changes(whole(root, "log", "--no-walk", *RAW, FORM, head)) if base and base != head else []:
                files = {**{p: v for p, v in more.items() if p not in files}, **files}
        moved = {p: v for p, v in files.items() if not held(p, v[1])}
        if moved:
            open_ones[task] = (commit, files, moved)
        else:
            out[task] = (THERE, "")
    if not open_ones:
        return out
    before = sorted({p for c, _, _ in open_ones.values() for p in first[c][0][:1]})   # a later merge stands on an earlier one: the walk ends where all of them begin
    start = (whole(root, "merge-base", "--octopus", *before) or "").strip() if before else ""
    chain = changes(whole(root, "log", *RAW, FORM, tip, *(["--not", start] if start else [])))
    known, place, graph = {one[0]: one for one in chain}, {one[0]: n for n, one in enumerate(chain)}, {}
    if any(c not in place for c, _, _ in open_ones.values()):
        graph = {c: own for c, *own in map(str.split, (whole(root, "rev-list", "--topo-order", "--parents", tip, *(["--not", start] if start else [])) or "").splitlines())}
    for task, (commit, files, moved) in open_ones.items():
        after = list(place)[:place[commit]] if commit in place else way_in(graph, commit, next(iter(graph), ""))
        if after is None:
            out[task] = unread[task]
            continue
        group = [c for c in after if c not in known]   # what the group did, before a later merge brought it in
        known.update({one[0]: one for one in (changes(whole(root, "log", "--no-walk=unsorted", *RAW, FORM, *group)) if group else [])})
        since = [known[c] for c in after if c in known]
        later = [(c, whose(c, parents), {p: v for p, v in f.items() if p in files}, f) for c, parents, f in since if not files.keys().isdisjoint(f)]
        owner = next((w for _, w, _, _ in later), "")
        if owner and all(held(p, v[0]) for p, v in files.items()):
            out[task] = (REPLACED, f"task {owner}, which was accepted later, put its files back as they were before it")
            continue
        strange = [(c, f, wide) for c, w, f, wide in later if not w and any(p in moved for p in f)]
        if not strange:
            out[task] = (THERE, "")
            continue
        text = contents(root, {b for v in files.values() for b in v} | {b for _, _, wide in strange for v in (wide.values() if len(wide) <= 50 else ()) for b in v} | {b for _, f, _ in strange for v in f.values() for b in v} | {now[p] for p in {*moved, *(q for _, _, wide in strange for q in (wide if len(wide) <= 50 else ()))} if p in now})
        if text is None:
            out[task] = unread[task]
            continue
        total, lost, whole_ones = 0, 0, []
        where = ("", "")
        stands = lambda p: text.get(now.get(p, ""), Counter())
        spread = {c: added(stands(q) for q, v in wide.items() if v[1] in text) for c, _, wide in strange}   # what stands now in all files of that commit: added up once, never anew for each file
        asserted = {c: says(lines) for c, lines in spread.items()}
        for p, (before, after) in files.items():
            new, gone = text[after] - text[before], text[before] - text[after]
            total += sum(new.values()) + sum(gone.values()) or 1
            if p not in moved:
                continue
            here = stands(p)
            for c, f, wide in strange:
                if p not in f:
                    continue
                other = [q for q, v in wide.items() if q != p and v[1] in text]   # moved into another file by the same commit: what stands there now counts
                mine = here if wide[p][1] in text else Counter()
                elsewhere = Counter({line: spread[c][line] - mine[line] for line in new})
                there = asserted[c] - says(mine)
                out_of, came = text[f[p][0]] - text[f[p][1]], text[f[p][1]] - text[f[p][0]]
                taken = taken_out((new & out_of) - here - elsewhere, came - gone) + (gone & came & here)
                if not new and not gone and not held(p, after):
                    taken = Counter(["its mode or its content that is no text"])
                left_there = text[f[p][1]]
                if new and not +here and not +left_there and 2 * sum(taken.values()) >= sum(new.values()):
                    whole_ones.append(f"commit {c[:12]}, which belongs to no task, took {p} away or emptied it")
                elif new and silent(here) and silent(left_there) and not silent(text[after]):
                    whole_ones.append(f"commit {c[:12]}, which belongs to no task, turned the whole of {p} into comments")
                elif any(BEGINS.search(line) for line in taken):
                    whole_ones.append(f"commit {c[:12]}, which belongs to no task, took a test out of {p}")
                elif any(map(BEGINS.search, text[after])) and any(map(SKIPS.search, came & here)) and switched_off(text[f[p][0]], left_there):
                    whole_ones.append(f"commit {c[:12]}, which belongs to no task, switched a test off in {p}")
                elif any(map(BEGINS.search, text[after])) and (any(map(ASSERTS.search, taken)) or muted(out_of, came & here)) and says(here) + there < says(text[after]) and says(left_there) + there < says(text[f[p][0]]):
                    whole_ones.append(f"commit {c[:12]}, which belongs to no task, took out what a test in {p} asserts")
                if taken:
                    lost, where = lost + sum(taken.values()), (next((d for d, _, g in since if p in g or any(q in g for q in other)), c), p)
        out[task] = (BACK, where[0]) if lost and lost >= total else (UNSURE, f"{whole_ones[0]}; whether the work still stands, git cannot tell") if whole_ones else (THERE, "") if lost < QUARTER * total or not lost else \
            (UNSURE, f"commit {where[0][:12]}, which belongs to no task, took {lost} of the {total} lines that it changed out again (the last in {where[1]}); whether the work still stands, git cannot tell")
    return out


def own_change(root, commit, dev_tip):
    """{file: what the work on this commit changes in it against the development branch it stands on}, or None when git cannot tell. A merge of the
    development branch, or the same change on a newer base, changes nothing here."""
    base = (whole(root, "merge-base", commit, dev_tip) or "").strip()
    text = whole(root, "-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff", "--no-renames", "--unified=0", "--binary", base, commit) if base else None
    if text is None:
        return None
    parts = ("\n" + text).split("\ndiff --git ")[1:]
    return {p.split("\n", 1)[0]: [line for line in p.split("\n")[1:] if not line.startswith(("index ", "@@"))] for p in parts}


def since_verdict(root, was, now, dev_tip):
    """(the files whose own change is another one at `now` than at `was`, why it cannot be said or "")."""
    old, new = own_change(root, was, dev_tip), own_change(root, now, dev_tip)
    if old is None or new is None:
        return [], "git here cannot compare them"
    return sorted({f.split(" b/", 1)[-1] for f in {*old, *new} if old.get(f) != new.get(f)}), ""


def at_hand(root, names):
    """{name: its full commit} of what this folder has."""
    said = subprocess.run(["git", "-C", root, "cat-file", "--batch-check"], input="".join(f"{x}^{{commit}}\n" for x in names), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, universal_newlines=True).stdout.splitlines() if names else []
    return {x: line.split()[0] for x, line in zip(names, said) if line.split()[1:2] == ["commit"]}


def owners(root):
    """{commit: the task it belongs to}: every commit that a merge record, a report, a verdict or a record of a document names."""
    out = {}
    for r in map(load, sorted((ROOT / "landed").glob("*.json"))) if (ROOT / "landed").is_dir() else []:
        out.update({c: r["task"] for c in [r.get("commit"), r.get("head"), *(r.get("covers") or [])] if c})
    out.update({m["refs"]["commit"]: m["task"] for m in records("message") if m["type"] in ("handover", "info") and (m.get("refs") or {}).get("commit") and m["task"] != "none"})
    out.update({f["commit"]: d["task"] for d in records("doc") for f in d["files"].values() if f.get("commit")})
    full = at_hand(root, sorted(out))
    return {full[c]: task for c, task in out.items() if c in full}


def still_on(branch_tip, dev_tip, merges, found):
    """Of the tasks that are part of this branch by their commit (`found`: {task: what shows it}): {task: (taken back or cannot tell, why)} for those whose files say
    otherwise. What a release brings from the development branch is no stranger's."""
    here = str(ROOT)
    names = {t: [c for c in (merges[t].get("commit"), merges[t].get("head")) if c] for t in found}
    full = at_hand(here, sorted({c for cs in names.values() for c in cs}))
    listed = whole(here, "rev-list", branch_tip)
    if listed is None:
        return {t: (UNKNOWN, "git could not list the branch") for t in found}
    inside = set(listed.split())
    merged = {t: (full[cs[0]], full.get(cs[-1], "")) for t, cs in names.items() if cs and full.get(cs[0]) in inside}
    work, dev = owners(here), set((whole(here, "rev-list", dev_tip) or "").split()) if dev_tip and merged else set()
    whose = lambda commit, parents: next((work[c] for c in [commit, *parents[1:]] if c in work), "") or ("a release" if any(p in dev for p in parents[1:]) else "")
    return {t: said for t, said in fates(here, branch_tip, merged, whose).items() if said[0] in (BACK, UNKNOWN, UNSURE)}
