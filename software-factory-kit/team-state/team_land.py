"""What a merge record must show before it is accepted: the merged head is the commit of the verdict (or gives the
same tree on the base), and a change to a component that another task changed since holds the present base."""
import bisect
import re
import subprocess

from datetime import datetime, timezone

from team_core import KEPT, ROOT, Refused, emit, load
from team_settings import LIMITS


def stamp():
    """A time to the part of a second, for records whose order matters within one minute."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")


def git(root, *args, limit=None):
    out = whole(root, *args, limit=limit)
    return None if out is None else out.strip()


def whole(root, *args, limit=None):
    """What git prints, unchanged, or None when it fails or needs longer than `limit` seconds. Bytes that are no UTF-8 stay what they are."""
    try:
        done = subprocess.run(["git", "-C", root, *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", errors="surrogateescape", stdin=subprocess.DEVNULL, timeout=limit)
    except subprocess.TimeoutExpired:
        return None
    return done.stdout if done.returncode == 0 else None


def same(one, two):
    from team_evid import same as same_commit
    return same_commit(one, two)


def tree_on(root, base, commit):
    """The tree that results when `commit` is merged into `base`, or None when git cannot say (a conflict, an old git)."""
    out = git(root, "merge-tree", "--write-tree", base, commit)
    return out.splitlines()[0] if out else None


def repository(given):
    """The code folder at hand: the one named with --root, else the project folder this state belongs to. None when there is none."""
    from team_roles import code_folder
    root = given or code_folder(None)
    return str(root) if root and git(str(root), "rev-parse", "--git-dir") else None


def shared_lack(commit, root=None):
    """What a hand-over or a join lacks because its commit is nowhere but on one computer; "" when a branch of the shared repository holds it
    (in a repository without a server: when the repository holds it), and where nothing can be asked: no code folder at hand, or no answer of the server."""
    root = repository(root)
    if not root or not commit:
        return ""
    full, remote = lambda: git(root, "rev-parse", "--verify", "-q", commit + "^{commit}"), (git(root, "remote") or "").split()
    held = lambda: bool(full()) and (not remote or bool(git(root, "for-each-ref", "--count=1", "--contains", full(), "refs/remotes")))
    if held():
        return ""
    answered = not remote or git(root, "fetch", "-q", "origin" if "origin" in remote else remote[0], limit=LIMITS["LIMIT_GIT"]) is not None
    if held():
        return ""
    if not answered:
        print(f"NOTE the server did not answer, so nobody can say now whether commit {commit} is shared; the join asks again.")
        return ""
    return (f"commit {commit} is on no branch of the shared repository, so nobody else can read, check or join it. The one who made it shares it first: git push -u {'origin' if 'origin' in remote else remote[0]} {full()[:12]}:refs/heads/<its branch>"
            if full() else f"the repository has no commit {commit} (it was looked for in {root}). When that is not the folder of the code, name it: --root <folder>. Else name a commit that is there (git rev-parse HEAD), and share it first (git push -u origin HEAD)")


def added_only(card, commit):
    """The promise of a card that only adds lines to a file (field `adds`), checked in git: no line that was there on the
    development branch is changed or gone at this commit. Gives what the record says; "" when the card promises nothing."""
    from team_arch import base_of
    from team_settings import settings
    paths, root = [*(card.get("adds") or []), *[p for p in settings().get("counters") or {} if p not in (card.get("holds") or []) + (card.get("adds") or [])]], repository(None)
    if not paths:
        return ""
    base = base_of(root, commit)[0] if root and commit and git(root, "rev-parse", "--verify", "-q", commit + "^{commit}") else None
    if not base:
        print(f"NOTE whether task {card['task']} only adds lines to {', '.join(paths)} was not checked: no repository at hand holds the commit and the development branch.")
        return "not checked"
    for path in [p for p in (whole(root, "diff", "--name-only", "-z", "--no-renames", base, commit, "--", *paths) or "").split("\0") if p]:
        gone = lines_gone(*(outside_rule(path, whole(root, "show", f"{at}:{path}")) for at in (base, commit)))
        if gone:
            raise Refused(f"Task {card['task']} only adds lines to {path}, and commit {commit[:12]} changes or removes {gone} (against {base[:12]}). "
                          f"Take that change out, or have the file moved to --holds: team.py card coordinator {card['task']} --holds \"<what it holds>,{path}\" --adds \"<the others, or none>\"")
    return f"checked at {commit}"


def own_tests(a, card, given):
    """The tests a reviewer wrote itself because only they were missing: accepted with a PASS when its commits only add tests of
    the project, compared with the commit the builder reported. Gives the field the verdict carries."""
    from team_evid import builder_of, reported
    from team_settings import no_tests
    task, root = card["task"], repository(None)
    if a.result != "PASS":
        raise Refused("--own-test belongs to a verdict of PASS: a test that is missing is else a defect")
    tests = {name.strip(): rule.strip() for name, _, rule in (t.partition("=") for t in given)}
    if not all(name and rule for name, rule in tests.items()):
        raise Refused("--own-test \"<test>=<the rule it was seen to fail without>\", once for each test you wrote")
    was, now = reported(task, builder_of(card)), dict(p.split("=", 1) for p in a.ref or [] if "=" in p).get("commit", "")
    if not root or not was or not now or git(root, "merge-base", "--is-ancestor", was, now) is None:
        raise Refused(f"Your own tests are read in git: name the new commit with --ref commit=<sha>; it stands on the one the builder reported ({was or 'none'}), in a repository at hand")
    names = [n for n in (whole(root, "diff", "--name-only", "-z", "--no-renames", was, now) or "").split("\0") if n]
    code = no_tests(names)
    if code or not names:
        raise Refused(f"From {was[:12]} to {now[:12]} " + (f"{code[0]} changes too, which is no test of the project (checks.test_paths). A reviewer writes tests only: what the code lacks is a defect and goes back to its builder"
                                                          if code else "no file changes, so there is no test of yours"))
    broken = [f"{n} ({gone})" for n, gone in ((n, lines_gone(whole(root, "show", f"{was}:{n}"), whole(root, "show", f"{now}:{n}"))) for n in names) if gone]
    if broken:   # a reviewer only adds: what the builder's tests ask stays as it was reported
        raise Refused(f"From {was[:12]} to {now[:12]} tests of the builder are changed or removed: {', '.join(broken)}. A reviewer only adds: take that out, and put your test in a file of its own or below the lines that are there. "
                      "A test of the builder that is wrong is a defect and goes back to its builder")
    return {"own_tests": tests, "own_tests_on": was}


def outside_rule(path, text):
    """The text of a file without the lines that every task may change by the rule of the project (setting counters)."""
    from team_settings import settings
    rule = (settings().get("counters") or {}).get(path)
    return text if not rule or not text else "".join(line for line in text.splitlines(True) if not re.search(rule, line))


def lines_gone(was, now):
    """What of a file's lines is not there any more, in words, or "". The lines are compared, not the way git writes the
    change: a last line without a line end is the same line once another one follows it."""
    if not was:
        return ""
    if now is None or "\0" in was or "\0" in now:   # deleted, or no text: changed as a whole
        return "it as a whole"
    rest, gone = iter(now.split("\n")), 0
    old = was[:-1].split("\n") if was.endswith("\n") else was.split("\n")
    if all(line in rest for line in old):   # each line of before, in its order, with others between
        return ""
    from difflib import SequenceMatcher
    gone = sum(j - i for tag, i, j, _, _ in SequenceMatcher(None, old, now.split("\n"), autojunk=False).get_opcodes() if tag in ("replace", "delete")) if len(old) < 5000 else 0
    return f"{gone or 'some'} of its lines"


def tip_of(branch):
    """The commit a branch stands at, on the server when the project has one, and None when git cannot say. The state folder
    is a worktree of the project's repository, so no code folder has to be named. A view asks for many tasks: the server is asked once in ten seconds."""
    here, name = str(ROOT), "refs/heads/" + branch
    if git(here, "remote", "get-url", "origin") is not None:
        name = "refs/remotes/origin/" + branch
        if not KEPT.lately(name):
            git(here, "fetch", "-q", "origin", f"+refs/heads/{branch}:{name}")   # not reached: the last known place counts
    return git(here, "rev-parse", "--verify", "-q", name + "^{commit}")


def commits_of(name, root=None):
    """[(commit, its tree, its time, its first line)] of everything this commit holds, the newest first."""
    out = whole(root or str(ROOT), "log", "-z", "--format=%H%x09%T%x09%ct%x09%s", name) or ""
    return [tuple(one.split("\t", 3)) for one in out.split("\0") if one]


def numbers_of(commits):
    """{the number of a request: the commits whose first line ends with it}."""
    out = {}
    for c in commits:
        for m in filter(None, [re.search(r"\(#(\d+)\)\s*$", c[3])]):
            out.setdefault(m.group(1), []).append(c[0])
    return out


def files_of(commits):
    """{commit: the files it changes}; of a merge what it brought in."""
    out, parts, at = whole(str(ROOT), "log", "-z", "--no-walk=unsorted", "-m", "--first-parent", "--name-only", "--format=%x01%H", *commits) if commits else "", {}, None
    for part in (out or "").split("\0"):
        part = part.lstrip("\n")
        if re.fullmatch(r"\x01[0-9a-f]{40,64}", part):
            at = parts.setdefault(part[1:], set())
        elif part and at is not None:
            at.add(part)
    return parts


def taken_back(tip, numbers=None, root=None):
    """Every commit whose work the branch took back: the ones a commit names in "This reverts commit ..." (git, the code hosts) or
    in "Reverts ...#N", with everything a named merge brought in. A revert that was itself reverted takes nothing back.
    Returns {commit: the revert}."""
    here = root or str(ROOT)
    said = whole(here, "log", "-z", "--format=%H%n%B", "--grep=^This reverts commit", "--grep=^Reverts .*#[0-9]", tip) or ""
    names, numbers = {}, numbers_of(commits_of(tip, here)) if numbers is None and "Reverts " in said else numbers or {}
    for part in filter(None, said.split("\0")):
        named = re.findall(r"(?m)^This reverts commit ([0-9a-f]{7,64})", part) + [c for n in re.findall(r"(?m)^Reverts .*#(\d+)", part) for c in numbers.get(n, [])]
        names[part.partition("\n")[0]] = [c for c in (git(here, "rev-parse", "--verify", "-q", n + "^{commit}") for n in named) if c]
    stands = lambda revert, seen=(): revert in seen or not any(revert in targets and stands(other, seen + (revert,)) for other, targets in names.items())
    out = {}
    for revert, targets in names.items():
        for target in targets if stands(revert) else []:
            for c in (git(here, "rev-list", target, f"^{target}^1") or target).split():
                out.setdefault(c, revert)
    return out


def patch_ids(commits):
    """{commit: the id of its change}, the same for a commit that was made anew by a rebase or a cherry-pick."""
    if not commits:
        return {}
    shown = subprocess.run(["git", "-C", str(ROOT), "log", "--no-walk", "-p", *commits], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    ids = subprocess.run(["git", "-C", str(ROOT), "patch-id", "--stable"], input=shown, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode().split()
    return dict(zip(ids[1::2], ids[0::2]))


def alone(record, commit, taken, held):
    """True when this one commit, which is no merge, is the whole task: it holds the change of the verdict's commit as one (a
    squash), or the commit before it is no part of the task (a merge, the commit of another task: `taken`, or one that the branch
    holds as it is: `held`). A record names one
    commit; what else came along with a rebase or a fast-forward no record says."""
    here = str(ROOT)
    before = git(here, "rev-parse", "--verify", "-q", commit + "^1")
    head = git(here, "rev-parse", "--verify", "-q", (record.get("head") or "x") + "^{commit}")
    if before and (before in taken or held(before) or git(here, "rev-parse", "--verify", "-q", before + "^2")):
        return True
    start = head and head != commit and before and git(here, "merge-base", before, head)
    return bool(start) and git(here, "diff", start, head) == git(here, "diff", before, commit)


def reached(branch, dev, merges, recorded=None):
    """What a branch holds of these merges into the development branch as it is now, read from git and the merge records alone.
    Returns (its tip, {task: what shows it}, {task for which nothing can tell: why}, {task: the revert that took it out}).
    A squash and a rebase make new commits, so a merge counts by the first of these that holds: its commit, or the commit of the
    verdict, is part of the branch; the commit that a record of a person names there is (`recorded`, by task); a commit of the
    branch ends its first line with the number of its request; a commit of the branch has the very files of a state of the
    development branch that holds it; each of its changes is on the branch as the same change. What the branch took back with a
    revert counts by none of them. Where the branch has a commit of its own that none of these explains, made later than the
    merge and in a file of it, that commit may hold the task or not: nothing can tell."""
    here, tip = str(ROOT), tip_of(branch) if merges else None
    if not tip:
        return tip, {}, {}, {}
    whole = commits_of(tip)
    names, numbers = sorted(c[0] for c in whole), numbers_of(whole)
    back = taken_back(tip, numbers)
    number = lambda r: numbers.get(str(r.get("pr") or "").lstrip("#"), [])
    def held(commit):   # its full name when the branch holds it, or ""
        place = bisect.bisect_left(names, (commit or "").lower())
        return names[place] if commit and place < len(names) and names[place].startswith(commit.lower()) else ""
    found, out = {}, {}
    for t, r in merges.items():
        signs = [(held(r.get("commit")), "its commit"), (held(r.get("head")), "the commit of its verdict"), (held((recorded or {}).get(t)), "the commit a person recorded"),
                 *((c, "its request number") for c in number(r))]
        shown = next((what for c, what in signs if c and c not in back), None)
        if shown and not any(c in back for c, what in signs[:2] if c):
            found[t] = shown
        elif any(c in back for c, _ in signs if c):
            again = next((what for c, what in signs[2:] if c and c not in back), None)   # delivered once more by another commit
            found.update({t: again}) if again else out.update({t: next(back[c] for c, _ in signs if c in back)})
    left = [t for t in merges if t not in found and t not in out]
    top = tip_of(dev) if left else None
    if left and not top:
        return tip, found, {t: f"the branch {dev} cannot be read here" for t in left}, out
    log = commits_of(top) if left else []
    there = {c[0] for c in log}
    own = [c for c in whole if c[0] not in there]
    if not own or not left:   # the branch only moved along the development branch: whatever it does not hold waits
        return tip, found, {}, out
    full = lambda commit: next((c for c in there if commit and c.startswith(commit.lower())), None)
    left = {t: full(merges[t].get("commit")) for t in left}
    trees = {c[1] for c in own if c[0] not in back}
    twin = next((c[0] for c in log if c[1] in trees), None)
    inside = set((git(here, "rev-list", twin) or "").split()) if twin else set()
    equal = lambda one, two: {x[2:] for x in (git(here, "cherry", one, two) or "").splitlines() if x.startswith("- ")}
    moved = equal(tip, top)   # the changes of the development branch that the branch holds as commits of its own
    undone = {i: back[c] for c, i in patch_ids([c[0] for c in own if c[0] in back]).items()}
    changes = patch_ids(sorted(moved)) if undone else {}
    unsure, taken = {}, {full(r.get("commit")) for r in merges.values()} - {None}
    mixed = f"{branch} has a commit in its files that matches none of the merges (a squash or a rebase with changes of its own, or a repair)"
    for t, commit in left.items():
        parts = (git(here, "rev-list", "--no-merges", commit, f"^{commit}^1") or commit).split() if commit and moved else []
        gone = [undone[changes[p]] for p in parts if changes.get(p) in undone]
        if commit in inside:
            found[t] = "the same files"
        elif gone and len(gone) == len(parts):
            out[t] = gone[0]
        elif gone:   # a part of the task was taken back
            unsure[t] = "a part of it was taken back"
        elif parts and moved.issuperset(parts):
            if parts != [commit] or alone(merges[t], commit, taken, held):
                found[t] = "the same changes"
            else:
                unsure[t] = f"{branch} has the change of commit {commit[:12]}, and its record does not say whether the task was more than this commit"
    left = {t: c for t, c in left.items() if t not in found and t not in out and t not in unsure}
    known = equal(top, tip) | {c for r in merges.values() for c in number(r)} | set(back) | set(back.values())
    merged = set((git(here, "rev-list", "--merges", tip) or "").split())
    states = {c[1] for c in log}
    open_ones = [c for c in own if c[0] not in known and c[0] not in merged and c[1] not in states] if left else []
    changed, when = files_of([c[0] for c in open_ones] + [c for c in left.values() if c]) if open_ones else {}, {c[0]: int(c[2]) for c in log}
    unsure.update({t: mixed for t, c in left.items() if open_ones and (not c or any(int(o[2]) >= when[c] and changed.get(o[0], set()) & changed.get(c, set()) for o in open_ones))})
    return tip, found, unsure, out


def delivery_proof(a, verdict, record):
    """The proof of a merge into the main branch of work that is merged into the development branch already: a release carries
    many tasks in one commit, so what counts is that the commit holds the verdict or the merge of this task (`record`), or that
    the branch holds the work in another form (reached). No tree of a head is compared: that was done at the merge before."""
    root = repository(a.root) or str(ROOT)
    full = lambda name: git(root, "rev-parse", "--verify", "-q", (name or "-") + "^{commit}")
    there = full(a.commit)
    inside = [c for c in (verdict, record["commit"]) if there and full(c) and git(root, "merge-base", "--is-ancestor", full(c), there) is not None]
    if inside:
        return {"head": verdict or record["commit"], "checked": "repository"}
    now_there = tip_of(a.branch)
    if there and now_there and full(record["commit"]) and git(root, "merge-base", "--is-ancestor", full(record["commit"]), now_there) is not None:
        raise Refused(f"Task {a.task} is in {a.branch}, and not by commit {a.commit}, which does not hold its merge {record['commit']}. Name the commit of {a.branch} that brought it there")
    tip, found, unsure, _ = reached(a.branch, record["branch"], {a.task: record}, {a.task: a.commit})
    if there and tip and a.task not in found and a.task not in unsure:
        raise Refused(f"Task {a.task} cannot be recorded as merged into {a.branch}: commit {a.commit} holds neither its verdict's commit {verdict} nor its merge {record['commit']}, "
                      f"and {a.branch} has no commit with its changes. Name the commit of {a.branch} that brought it there, or fetch the branch first (git fetch)")
    if a.task not in found:
        print(f"NOTE git here cannot show that {a.commit} brings task {a.task} to {a.branch}: the record stands on the word of who writes it.")
    return {"head": verdict or record["commit"], "checked": "repository" if a.task in found else "names only"}


def head_proof(a, verdict):
    """S6: the head that was merged is the commit of the verdict, or both give the same tree when merged into the base.
    With a code folder at hand the tool resolves both names itself; a name alone proves only that it was typed."""
    head = a.head or a.commit
    if not verdict:   # a PASS of an older version that names no commit: there is nothing to compare
        return {}
    root = repository(a.root)
    if not root:
        if same(head, verdict):
            print(f"NOTE the merged head {head} was compared with the verdict's commit by name only: no code folder is at hand. With --root <code folder> the tool resolves both.")
            return {"head": head, "checked": "names only"}
        raise Refused(f"Task {a.task} cannot be recorded as merged: the verdict is for commit {verdict}, and the merged head is {head}. Name the head that was merged "
                      f"with --head <sha>; when it is another commit than {verdict}, add --root <code folder> so the tool can compare what the two give on the base")
    full = lambda name: git(root, "rev-parse", "--verify", "-q", name + "^{commit}")
    parents = (git(root, "rev-list", "--parents", "-n", "1", a.commit) or "").split()
    if not a.head and len(parents) == 3:   # a merge commit: its second parent is the head that was merged
        head = parents[2]
    lack = shared_lack(verdict, root) or shared_lack(head, root)
    if lack:
        raise Refused(f"Task {a.task} cannot be recorded as merged: {lack}")
    one, two = full(verdict), full(head)
    if not one or not two:
        if head == verdict:   # the code folder does not hold the commit: only the very same name is taken
            print(f"NOTE the code folder {root} does not hold commit {head}: the merged head equals the verdict's commit by name, and no tree was compared.")
            return {"head": head, "checked": "names only"}
        raise Refused(f"Task {a.task} cannot be recorded as merged: the code folder {root} does not hold {'the merged head ' + head if not two else 'the commit of the verdict ' + verdict}, "
                      f"so the tool cannot compare it with {'the verdict on ' + verdict if not two else 'the merged head'}. Fetch it there (git fetch), or name the head exactly as the verdict names its commit")
    trees = git(root, "rev-parse", one + "^{tree}"), git(root, "rev-parse", two + "^{tree}")
    print(f"TREES the verdict's commit {one[:12]} has the tree {trees[0]}; the merged head {two[:12]} has the tree {trees[1]}.")
    if one == two:
        return {"head": two, "checked": "repository", "tree": trees[0]}
    base = a.base or (parents[1] if len(parents) == 3 else git(root, "merge-base", two, one))
    one, two = (tree_on(root, base, one), tree_on(root, base, two)) if base else (None, None)
    if one and one == two:
        print(f"PROOF the verdict's commit {verdict} and the merged head {head} give the same tree on the base {base[:12]}: {one} and {two}.")
        return {"head": head, "base": base, "tree": one, "checked": "repository"}
    joined, why = next(iter(emit("carried", a.task, full(verdict), full(a.head or a.commit), root, merged=not a.head)), (None, "nothing here can compare them"))
    why = next(filter(None, emit("joined-waits", a.task, joined, root)), "") if joined else why
    if joined and not why:
        print(f"PROOF {(a.head or a.commit)[:12]} holds the verdict's commit {verdict} unchanged: everything else in it is the accepted work of task {', '.join(joined['with']) or '(none)'}, joined by git alone.")
        return {"head": full(verdict), "base": base, "joined": joined, "checked": "repository"}
    raise Refused(f"Task {a.task} cannot be recorded as merged: the verdict is for commit {verdict} and the merged head is {head}; merged into the base "
                  f"{(base or 'unknown')[:12]} they give the trees {one or 'none (git could not merge it)'} and {two or 'none (git could not merge it)'}. "
                  f"The reviewer verifies the points on {head}, then the merge is recorded. As work joined with others it does not count: {why}")


def base_problem(a, verdict):
    """S7: another task changed a component of this task after its points were verified. Then this change must hold that
    merge and be verified on a commit that holds it."""
    from team_arch import card_components
    card = load(ROOT / f"tasks/{a.task}.json") if (ROOT / f"tasks/{a.task}.json").exists() else {}
    mine = set(card_components(card) or [])
    if not mine or not (ROOT / "landed").exists():
        return None
    from team_evid import counted
    points = counted(a.task)
    seen = max((p.get("at", "") for p in points), default="")   # when the last result of this task was recorded, to the second
    for path in sorted((ROOT / "landed").glob("*.json")):
        other = load(path)
        if other["task"] == a.task or other.get("branch") != a.branch or other.get("for", "code") != "code":
            continue
        ocard = ROOT / f"tasks/{other['task']}.json"
        shared = mine & set(card_components(load(ocard)) or []) if ocard.exists() else set()
        if not shared:
            continue
        inside = lambda commit: git(a.root, "merge-base", "--is-ancestor", commit, a.head or verdict) is not None
        holds = inside(other["commit"]) or bool(other.get("head")) and inside(other["head"]) if a.root else None   # its merge, or the very work that was merged: joined before the points were verified, nothing came after them
        late = bool(other.get("at")) and other["at"] > seen   # merged after the last result of this task was recorded
        if holds is False or (holds is None and late):
            return (f"Task {a.task} cannot be merged as it is: task {other['task']} changed the component {sorted(shared)[0]} on {a.branch} "
                    f"({other['commit']}, {other.get('time')}) after the points of task {a.task} were verified ({seen or 'never'}). Bring the branch of task {a.task} "
                    f"up to the present {a.branch}, run the checks on that commit, and the reviewer verifies the points on it; then it is merged (team.py candidate <merger> gives it back to its builder)"
                    + ("" if a.root else " (with --root <code folder> the tool checks that the head holds that merge)"))
    return None


def merge_problems(a, verdict, before=None):
    """`before`: the merge record on the development branch, where this is the way on to the main branch."""
    if before:
        return delivery_proof(a, verdict, before)
    proof = head_proof(a, verdict)
    why = base_problem(a, verdict)
    if why:
        raise Refused(why)
    return proof
