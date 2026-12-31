"""Where a test ran. A run of the full check names its place (the system, the kind of processor, the rights of the user, and the project's own
words) and the tests it skipped; checks.sh asks here for both, and the run record keeps them. A test that every place skipped ran nowhere: that is
said at the run, at the verdict and at the candidate, and on the way to the main branch it stops until the test ran or a decision names it.
Nothing here writes a record."""
import os
import platform
import re
from datetime import datetime, timezone

from team_checks import checks_of, probe, tree_of, whole
from team_core import ROOT, load, on
from team_effect import allowed, command, merged_as
from team_land import git, repository
from team_settings import settings

MOST = 100   # names of skipped tests one record keeps; what is more is one entry that never counts as run


def plain(text, most=160):
    """A name as one part of the facts of a run, which a role pastes between double quotes: without the signs that end a part or mean something to a shell."""
    return " ".join(re.sub(r"[|;\"'`$\\\x00-\x1f]", "_", str(text)).split())[:most]


def here(cfg=None, code="."):
    """This computer in words, for the record of a run."""
    said = probe(cfg or settings(), "place", code) or []
    return ", ".join([f"{platform.system()} {platform.machine()}", "root" if getattr(os, "geteuid", lambda: 1)() == 0 else "ordinary user"] + [plain(x, 60) for x in said[:4]])


def skips(output, cfg, code="."):
    """The tests the last run skipped, as the project's own command reads them from its output; None where none is named or it does not answer."""
    found = probe(cfg, "skips_probe", code, output, KIT_RUN_OUTPUT=output)
    names = None if found is None else sorted({plain(x) for x in found})
    return names if names is None or len(names) <= MOST else names[:MOST] + [f"{len(names) - MOST} more tests"]


def facts(output, config):
    """The part of the facts of a run that checks.sh takes from here; `config`: the settings file it was called with."""
    cfg = load(config)
    names = skips(output, cfg)
    return f"place={here(cfg)}" + ("" if names is None else f"|skipped={';'.join(names)}")


def full_runs(tasks=(None,)):
    """The passes of a full check of these tasks, or of all, one record for each run."""
    return list({(r["by"], r["commit"], r.get("run") or r.get("time"), r.get("command"), r.get("place")): r for task in tasks for r in checks_of(task) if r["result"] == "pass" and whole(r)}.values())


def beside(name, commit, root):
    """The paths a test stands for: the component that holds its file, else the folder of the file; [] when the name holds no path of a file."""
    path = re.split(r"::|[:# ]", name)[0].strip("/")
    if not path or git(root, "cat-file", "-t", f"{commit}:{path}") != "blob":
        return []
    parts = load(ROOT / "plan/components.json")["components"].values() if (ROOT / "plan/components.json").exists() else []
    return next((c["paths"] for c in parts if any(path.startswith(p.rstrip("/*") + "/") for p in c.get("paths") or [])), [os.path.dirname(path) or path])


class Seen:
    """What the way to the main branch asks for every task, asked once for all of them: the passes of the full check, the places, the tests that somebody
    named as gone, the tip of the main branch, and which of these commits holds which."""
    def __init__(self, commits, root):
        from team_content import at_hand
        self.root, self.runs, self.places = root, full_runs(), places()
        self.full = at_hand(root, sorted({*commits, *(r["commit"] for r in self.runs)})) if root else {}
        self.at, self.inside = {c: n for n, c in enumerate(sorted(set(self.full.values())))}, None

    def holds(self, late, early):
        """True when the first commit came after the second one, or is it, and holds it."""
        one, two = self.full.get(late), self.full.get(early)
        if not one or not two:
            return False
        if self.inside is None:   # from the newest commit down, each hands to its parents who holds it: the history is read once, whatever the number of runs
            self.inside, known = {}, {c: 1 << n for c, n in self.at.items()}
            for line in (git(self.root, "rev-list", "--topo-order", "--parents", *self.at) or "").splitlines():
                commit, *parents = line.split()
                mine = known.pop(commit, 0)
                if commit in self.at:
                    self.inside[commit] = mine
                for p in parents:
                    known[p] = known.get(p, 0) | mine
        return bool(self.inside.get(two, 0) >> self.at[one] & 1)


def ran_in(name, commit, tree, seen):
    """The run in which this test ran on this work: on the same files, on a later commit that holds it, or on an older one since when nothing beside the test changed."""
    root = seen.root
    for r in seen.runs:
        if name in r.get("skipped", [name]):   # a run that names no skipped tests says nothing about this one
            continue
        if tree and r.get("tree") == tree or r["commit"] == commit:
            return r
        if seen.holds(r["commit"], commit):
            return r
        paths = beside(name, commit, root) if root else []
        if paths and seen.holds(commit, r["commit"]) and git(root, "diff", "--quiet", r["commit"], commit, "--", *paths) is not None:
            return r
    return None


def skipped_on(tasks, commit, root=None):
    """[(a test that a full run skipped on this commit, the run in which it did run, or None)] for the work of these tasks."""
    root = root or repository(None)
    tree, seen = tree_of(commit, root), Seen([commit], root)
    same = [r for r in full_runs(tasks) if tree and r.get("tree") == tree or r["commit"] == commit]
    return [(name, ran_in(name, commit, tree, seen)) for name in sorted({n for r in same for n in r.get("skipped") or []})]


def nowhere(tasks, commit, root=None):
    """The tests that ran nowhere on this work."""
    return [name for name, ran in skipped_on(tasks, commit, root) if not ran]


def skipped_lines(tasks, commit, root=None):
    """One line for the skipped tests that ran elsewhere, one for each that ran nowhere."""
    found = skipped_on(tasks, commit, root)
    root = root or repository(None)
    lines = [f"SKIPPED here, and it ran on {ran.get('place') or 'a place nobody named'} ({ran['by']}, {ran['time']}): {name}" for name, ran in found if ran]
    lost = [name for name, ran in found if not ran]
    return lines[:8] + ([f"... and {len(lines) - 8} more that ran elsewhere"] if len(lines) > 8 else []) + [f"RAN NOWHERE on this work: {name}" + ("" if root else " (without a code folder here only runs of this same commit are seen)") for name in lost[:12]] + \
        ([f"... and {len(lost) - 12} more that ran nowhere"] if len(lost) > 12 else [])


on("skipped", lambda tasks, commit: [print(line) for line in skipped_lines(tasks, commit)] and None)


def places():
    """The places a joined commit has to be checked on before the main branch (setting checks.places), the one with the fewest recorded runs first."""
    named = [p for p in (settings().get("checks") or {}).get("places") or [] if isinstance(p, str) and p.strip()]
    runs = [r for r in checks_of() if r["result"] == "pass" and whole(r)] if len(named) > 1 else []
    return sorted(named, key=lambda p: sum(p in (r.get("place") or "") for r in runs))


def places_left(tasks, commit, root=None, tree="", seen=None):
    """The named places on which no full run of this commit passed, the rarest first."""
    named = seen.places if seen else places()
    if not named:
        return []
    tree, seen = tree or tree_of(commit, root), seen or Seen([commit], root)
    ran = [r.get("place") or "" for r in seen.runs if tree and r.get("tree") == tree or r["commit"] == commit or seen.holds(r["commit"], commit)]
    return [p for p in named if not any(p in x for x in ran)]


def joined():
    """The newest commit of joined work, checked for the merge or merged already: (its tasks, the commit), or None."""
    found = [(r.get("at") or 0, r.get("tasks") or [r["task"]], r["commit"]) for r in checks_of() if r["result"] == "pass" and r.get("for") == "merge"]
    found += [(datetime.strptime(r["at"], "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=timezone.utc).timestamp(), r.get("with") or [r["task"]], r["run_on"])
              for r in map(load, (ROOT / "landed").glob("*.json")) if r.get("run_on") and r.get("at")]
    return max(found, key=lambda f: f[0])[1:] if found else None


def place_due(role):
    """What the merge role owes the places: a run of the newest joined commit, where its own computer is such a place. For another place a person starts it there (place_note)."""
    found = joined() if places() else None
    left = places_left(*found, repository(None)) if found else []
    now_at = here() if left else ""
    return [f"place: the joined commit {found[1][:12]} was not checked on {p}, and this computer is one: team.py copy {role} {found[0][0]} --commit {found[1]} --for check, there "
            f"../../state/checks.sh full --for merge, and its record: team.py checked {role} {','.join(found[0])} --commit {found[1]} --command full, with the facts it prints" for p in left if p in now_at]


def place_note():
    """One line for the cycle: the places on which the newest joined commit still has to be checked."""
    found = joined() if places() else None
    left = places_left(*found, repository(None)) if found else []
    return f"PLACES: the joined commit {found[1][:12]} (task {', '.join(found[0])}) was not checked on {', '.join(left)}, the rarest first. It goes to no main branch before that" if left else ""


def main_stops(records):
    """{task: why it does not go to the main branch yet} for these merge records, {task: record}, without the tasks that nothing holds."""
    from team_land import tip_of
    from team_settings import main_name
    from team_tests import all_named, differ
    records = {t: r for t, r in records.items() if r}   # without one an earlier version merged it
    if not records:
        return {}
    root, tip = repository(None), tip_of(main_name())
    seen, named = Seen([r["run_on"] for r in records.values()], root), all_named()
    if tip and len(records) > 1:
        differ(str(ROOT), [(tip, r["run_on"]) for r in records.values()])
    return {t: why for t, why in ((t, stop_of(t, r, seen, tip, named)) for t, r in records.items()) if why}


def stop_of(task, record, seen, tip, named):
    """Why this task does not go to the main branch yet: a test that ran nowhere, or a place without a run, that no decision names; "" when nothing holds it."""
    tasks, commit, tree = record.get("with") or [task], record["run_on"], record.get("run_tree") or ""
    lost = [n for n in record.get("ran_nowhere") or [] if not ran_in(n, commit, tree, seen) and not allowed("without-run", tasks, n, commit)]
    left = [p for p in places_left(tasks, commit, seen.root, tree, seen) if not allowed("without-run", tasks, p, commit)]
    from team_owed import owed_lines
    from team_roles import merge_role
    open_ones = owed_lines(merge_role(), task) if record.get("left_out") else []
    if open_ones:
        return f"task {task} does not go to the main branch yet: {open_ones[0]}"
    from team_tests import main_lack
    fewer = main_lack(task, tip, commit, named)
    if fewer:
        return f"task {task} does not go to the main branch yet: {fewer}"
    what = ([f"these tests ran nowhere: {', '.join(lost[:5])}" + (f" and {len(lost) - 5} more" if len(lost) > 5 else "")] if lost else []) + ([f"it was not checked on {', '.join(left)}"] if left else [])
    return "" if not what else (f"task {task} does not go to the main branch yet: {'; '.join(what)}. Run the full check of commit {commit[:12]} where they run, and record it "
                                f"(team.py checked <role> {','.join(tasks)}); or record why it may go without, with the name of each: "
                                + command("without-run", (lost + left)[0], task, f"may it go to the main branch without a run of {(lost + left)[0]}?"))
