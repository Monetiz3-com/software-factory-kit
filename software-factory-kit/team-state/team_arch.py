#!/usr/bin/env python3
"""The link from every task to the whole: the vision, the components of the architecture and which may use which,
and a check of the code against them. A task names the components it touches; a review cannot pass while the code
breaks the architecture."""
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

from team_core import HUB, ROOT, Refused, card_of, dump, journal, load, now, records
from team_check import paths_of
from team_settings import settings

PLANNERS = (HUB, "product-manager")
# The size rule. Each value is a setting: size.limit, size.grace, size.include (file endings of source code) and
# size.exclude (patterns of paths that are never counted, for example generated code or migrations).
SIZE = {"limit": 400, "grace": 0, "exclude": [],
        "include": (".py .js .jsx .mjs .cjs .ts .tsx .vue .svelte .go .rs .java .kt .kts .scala .swift .c .h .cc .cpp .hpp .cs .m .mm "
                    ".rb .php .pl .lua .dart .ex .exs .clj .hs .sh .bash").split()}


def save_plan(name, record):
    """The one place that writes a record of the plan folder: vision, components, flows, the imported files."""
    dump(f"plan/{name}.json", record)


def size_rule():
    """The size settings; a list may be given as text with commas or spaces."""
    rule = {**SIZE, **(settings().get("size") or {})}
    for key in ("include", "exclude"):
        if isinstance(rule[key], str):
            rule[key] = rule[key].replace(",", " ").split()
    return rule


def vision():
    path = ROOT / "plan/vision.json"
    return load(path)["text"] if path.exists() else ""


def components():
    path = ROOT / "plan/components.json"
    return load(path)["components"] if path.exists() else {}


def cmd_vision(a):
    """Record the one-paragraph vision and goal of the product. Every agent sees it in its brief."""
    if a.role not in PLANNERS:
        raise Refused("The product manager records the vision, from the owner's words")
    save_plan("vision", {"text": a.text, "by": a.role, "time": now()})
    journal(a.role, "vision")
    print("Vision recorded.")


def cmd_component(a):
    """Record one component of the architecture: where its code is, how a use of it looks, and what it may use."""
    if a.role not in PLANNERS:
        raise Refused("The product manager records components, from the architecture document")
    if a.pattern:
        try:
            re.compile(a.pattern)
        except re.error as error:
            raise Refused(f"--pattern is a search pattern for how other code uses this component; this one is not valid: {error}")
        if not re.search(r"[.\\/(|:<#]|import|from|require|include|use ", a.pattern):
            raise Refused("--pattern must match the line that uses this component in code, for example '(from|import) myapp\\.store' or "
                          "'require\\(.store/'. A plain word or the name of a design pattern matches the wrong lines or nothing")
    comps = components()
    comps[a.name] = {"purpose": a.purpose, "paths": [p.strip() for p in a.paths.split(",") if p.strip()],
                     "pattern": a.pattern or "", "uses": [u.strip() for u in (a.uses or "").split(",") if u.strip() and (a.uses or "").strip() != "none"]}
    unknown = [u for c in comps.values() for u in c["uses"] if u not in comps]
    save_plan("components", {"components": comps, "time": now()})
    journal(a.role, "component", name=a.name)
    print(f"Component {a.name} recorded." + (f" Not recorded yet, but named in 'uses': {sorted(set(unknown))}" if unknown else ""))


def cmd_flow(a):
    """Record one flow of the architecture: its name and the steps it passes through, in order. The dashboard shows it."""
    if a.role not in PLANNERS:
        raise Refused("The product manager records flows, from the architecture document")
    steps = [s.strip() for s in a.steps.replace("->", ">").replace(",", ">").split(">") if s.strip()]
    if len(steps) < 2:
        raise Refused("A flow has two steps or more, in order: --steps \"web > api > store\"")
    path = ROOT / "plan/flows.json"
    flows = load(path)["flows"] if path.exists() else {}
    flows[a.name] = {"steps": steps, "about": a.about or ""}
    save_plan("flows", {"flows": flows, "time": now()})
    journal(a.role, "flow", name=a.name)
    unknown = [s for s in steps if s not in components()]
    print(f"Flow {a.name} recorded: {' > '.join(steps)}." + (f" Not recorded as components: {unknown}" if unknown and components() else ""))


OF_COMMIT = []   # a check that is recorded for a commit reads the files of that commit: what a test run left beside them is not a part of it


def tracked(root):
    out = subprocess.run(["git", "-C", str(root), "ls-files", *(["-c"] if OF_COMMIT else ["-co", "--exclude-standard"])], capture_output=True, text=True)
    if out.returncode:
        raise Refused(f"{root} is not a git repository. Give --root <path of the code>")
    return out.stdout.splitlines()


def owner_of(path, comps):
    return next((name for name, c in comps.items() if any(fnmatch.fnmatch(path, g) or path.startswith(g.rstrip("/*") + "/")
                                                          for g in c["paths"])), None)


def measured(rel, rule):
    """True when the size rule counts the lines of this file."""
    return rel.lower().endswith(tuple(e.lower() for e in rule["include"])) and not any(
        fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel.rsplit("/", 1)[-1], g) or rel.startswith(g.rstrip("/*") + "/") for g in rule["exclude"])


def too_long(root, paths):
    """Those of these files that are over the size limit on the development branch, or here where it is not found."""
    rule, base = size_rule(), base_of(root)[0] or "HEAD"
    counted = [p for p in paths if measured(p, rule)]
    return {p for p, lines in lines_at(root, base, counted).items() if lines > rule["limit"]}


def base_of(root, commit="HEAD"):
    """The commit of the development branch that this commit (else this checkout) started from, and the branch's name. None when it is not found."""
    dev = settings().get("merge", {}).get("dev", "dev")
    git = lambda *x: subprocess.run(["git", "-C", str(root), *x], capture_output=True, text=True)
    for ref in (f"refs/remotes/origin/{dev}", f"refs/heads/{dev}"):
        base = git("merge-base", commit, ref)
        if not base.returncode and base.stdout.strip():
            return base.stdout.strip(), dev
    return None, dev


def texts_at(root, base, paths):
    """The content each of these files had at a commit; a file that was not there is left out. One call of git for all."""
    if not base or not paths:
        return {}
    out = subprocess.run(["git", "-C", str(root), "cat-file", "--batch"], input="".join(f"{base}:{p}\n" for p in paths).encode(),
                         capture_output=True).stdout
    found, at = {}, 0
    for path in paths:
        end = out.index(b"\n", at)
        head, at = out[at:end].split(), end + 1
        if len(head) == 3 and head[1] == b"blob":
            size = int(head[2])
            found[path] = out[at:at + size]
            at += size + 1
    return found


def lines_at(root, base, paths):
    return {path: len(text.splitlines()) for path, text in texts_at(root, base, paths).items()}


def newer(root, uses, sizes):
    """The findings that the development branch did not have where this work left it: a forbidden use that is not in the file there, and every
    finding of size, which is one only because the file is new, grew or crossed the limit. None where that branch cannot be read."""
    base = base_of(root)[0]
    if base is None:
        return None
    then = texts_at(root, base, sorted({rel for rel, _, _ in uses}))
    return {line for rel, pattern, line in uses if not re.search(pattern, then.get(rel, b"").decode("utf-8", "replace"))} | set(sizes)


def violations(root, old=None, uses=None):
    """Every place where the code breaks the recorded architecture, as short lines. A source file over the size limit
    is a fault when it is new, or when it was already over the limit on the development branch and grew by more than
    the grace; a file that was over the limit there and did not grow is added to `old`, never to the faults.
    `uses` receives (file, pattern, finding) for each forbidden use."""
    comps, found, rule, long = components(), [], size_rule(), {}
    for rel in tracked(root):
        full = Path(root) / rel
        try:
            text = full.read_text()
        except (UnicodeDecodeError, OSError):
            continue   # not hidden: blind_spots counts every file that cannot be read as text, and the check prints that line
        lines = len(text.splitlines())
        if lines > rule["limit"] and measured(rel, rule):
            long[rel] = lines
        home = owner_of(rel, comps)
        if home is None:
            continue
        for other, c in comps.items():
            if other != home and c["pattern"] and other not in comps[home]["uses"] and re.search(c["pattern"], text):
                found.append(f"{rel}: component {home} uses {other}, which the architecture does not allow")
                if uses is not None:
                    uses.append((rel, c["pattern"], found[-1]))
    base, dev = base_of(root) if long else (None, "")
    before = lines_at(root, base, sorted(long))
    if long and base is None and old is not None:   # nothing to compare with: say so once, and call no older file a fault
        old.append(f"the development branch {dev} was not found here (setting merge.dev), so the {len(long)} files over the limit of {rule['limit']} "
                   "lines could not be told from files that were long before this work. They are listed, not counted as faults: " + ", ".join(
                       f"{rel} ({n})" for rel, n in sorted(long.items())[:8]) + (f" and {len(long) - 8} more" if len(long) > 8 else ""))
        long = {}
    for rel, lines in sorted(long.items()):
        was = before.get(rel, 0)
        if was <= rule["limit"]:
            found.append(f"{rel}: {lines} lines, the limit is {rule['limit']}")
        elif lines - was > rule["grace"]:
            found.append(f"{rel}: {lines} lines; it had {was} on {dev} and grew by {lines - was}, and a file over the limit of {rule['limit']} "
                         f"may grow by {rule['grace']}")
        elif old is not None:
            old.append(f"{rel}: {lines} lines, {was} on {dev}; over the limit of {rule['limit']} before this work, so not a fault")
    return found


def blind_spots(root):
    """Where the check cannot see: a clean result means little while these stand. Each is a short line."""
    comps, texts, unread = components(), {}, []
    for rel in tracked(root):
        home = owner_of(rel, comps)
        if home:
            try:
                texts.setdefault(home, []).append((Path(root) / rel).read_text())
            except (UnicodeDecodeError, OSError):
                unread.append(rel)
    out = [f"{len(unread)} files of a component cannot be read as text, so the check did not look at them: {', '.join(unread[:5])}"
           + (f" and {len(unread) - 5} more" if len(unread) > 5 else "")] if unread else []
    for name, c in comps.items():
        users = [u for u, other in comps.items() if name in other["uses"] and texts.get(u)]
        if not c["pattern"]:
            out.append(f"component {name} has no pattern: a forbidden use of it cannot be found")
        elif texts.get(name) and users and not any(re.search(c["pattern"], t) for u in users for t in texts[u]):
            out.append(f"the pattern of component {name} matches no line in {users}, which may use it: check the pattern against a real line of code")
    return out


def of_commit(a):
    """The folder has to hold the files of this commit, unchanged. Files that git does not know are no part of it and are left out, by name."""
    git = lambda *x: subprocess.run(["git", "-C", a.root, *x], capture_output=True, text=True)
    head, said = git("rev-parse", "HEAD"), git("status", "--porcelain")
    if head.returncode or said.returncode:
        raise Refused(f"git cannot read {a.root}: {(head.stderr or said.stderr).strip()[-200:]}. Give --root <path of your copy>")
    copy = f"team.py copy {a.role} {a.task} --commit {a.commit}"
    if not head.stdout.startswith(a.commit):
        raise Refused(f"{a.root} holds commit {head.stdout[:12]}, not {a.commit}. Make a copy of that one ({copy}), then run this again there")
    other = [line for line in said.stdout.splitlines() if not line.startswith("??")]
    if other:
        raise Refused(f"{a.root} does not hold commit {a.commit} as it is, changed there: {', '.join(line[3:] for line in other[:5])}{f' and {len(other) - 5} more' if len(other) > 5 else ''}. "
                      f"When a run of the checks did it, put them back (git -C {a.root} checkout -- .); work of your own is no part of the commit. Or make a new copy ({copy}). Then run this again")
    beside = [line[3:] for line in said.stdout.splitlines() if line.startswith("??")]
    if beside:
        print(f"LEFT OUT, because commit {a.commit} does not hold them: {', '.join(beside[:5])}{f' and {len(beside) - 5} more' if len(beside) > 5 else ''}. When a run of the checks makes them, the project names them in .gitignore")
    OF_COMMIT.append(a.commit)


def cmd_arch(a):
    """Check the code against the architecture. With --task, the reviewer records the result for that task."""
    if a.task and a.commit:
        of_commit(a)
    old, uses = [], []
    found = violations(a.root, old, uses)
    new = newer(a.root, uses, set(found) - {line for *_, line in uses}) if found else set()
    for line in blind_spots(a.root):
        print("ARCH CANNOT SEE: " + line)
    for line in old[:10]:
        print(("ARCH CANNOT SEE: " if line.startswith("the development branch") else "ARCH OLD ") + line)
    if len(old) > 10:
        print(f"ARCH OLD {len(old) - 10} more files were over the limit before this work")
    held = [h.rstrip("/") for h in paths_of(card_of(a.task))] if a.task else []
    mine = [line for line in found if any(line.split(": ")[0] == h or line.startswith(h + "/") for h in held)]   # a finding names its file first
    most = int((settings().get("size") or {}).get("findings_max", 5000))   # a ceiling for the record, for safety
    if a.task and found:   # the total first, then every finding in a file the task holds, then the first of the others
        dev = base_of(a.root)[1]
        print(f"ARCH {len(found)} findings: {f'{len(new)} new against {dev}' if new is not None else f'new: not known (the branch {dev} was not found here)'}, "
              f"{len(mine)} in files that task {a.task} holds.")
    others = sorted((line for line in found if line not in mine), key=lambda line: line not in (new or ()))   # the new ones first
    for line in mine + others[:50 if not a.task else max(0, 20 - len(mine))]:
        print("ARCH " + line)
    left = len(found) - len(mine) - len(others[:50 if not a.task else max(0, 20 - len(mine))])
    if left:
        print(f"ARCH ... and {left} more" + (f"; all in arch/{a.task}.json" if a.task else "; team.py arch <reviewer> --root <code> --task NN --commit <sha> keeps every one in arch/NN.json"))
    print(f"{len(found)} violations." if found else "The code follows the recorded architecture.")
    if a.task:
        if card_of(a.task).get("reviewer") != a.role or not a.commit:
            raise Refused("Only the task's reviewer records the architecture check, with --commit <sha>")
        dump(f"arch/{a.task}.json", {"task": a.task, "commit": a.commit, "clean": not found, "count": len(found), "held": len(mine), "new": None if new is None else len(new), "violations": found[:most],
                                     **({"cut_at": most} if len(found) > most else {}), "by": a.role, "time": now()})
        if len(found) > most:
            print(f"ARCH the record keeps the first {most} of {len(found)} findings (setting size.findings_max) and says so.")
        journal(a.role, "arch", task=a.task, clean=not found)
    if found:
        sys.exit(3)


def card_components(card, comps=None):
    """The components a card touches: those named on the card, else those worked out from the paths it holds."""
    comps = components() if comps is None else comps
    if card.get("components"):
        return list(card["components"])
    held = [h.rstrip("/") for h in paths_of(card)]
    inside = lambda h, g: fnmatch.fnmatch(h, g) or (h + "/").startswith(g.rstrip("/*") + "/") or g.rstrip("/*").startswith(h + "/")
    return [name for name, c in comps.items() if any(inside(h, g) for h in held for g in c["paths"])]


def component_note(card, comps=None):
    """A warning, never a refusal: components are recorded and this card holds no path inside one."""
    comps = components() if comps is None else comps
    if not comps or card_components(card, comps):
        return ""
    return (f"holds no path inside a component of the architecture (it holds {paths_of(card) or 'nothing'}); "
            "if it belongs to one, name it with --components")


def start_problems(card, comps=None, has_requirements=None):
    """Why this task is not tied to the whole yet. Empty when it is. A caller checking many cards passes what it read.
    A card's components are worked out from the paths it holds, so a card that names none is not a fault."""
    comps, why = components() if comps is None else comps, []
    if has_requirements is None:
        has_requirements = any(True for _ in records("requirement"))
    if not card.get("requirements") and has_requirements:
        why.append("it covers no requirement (--requirements)")
    why += [f"component {c} is not recorded" for c in card.get("components", []) if comps and c not in comps]
    return why


def pass_problem(task, commit):
    """Why a PASS may not be recorded for this task, or None."""
    if not components():
        return None
    path = ROOT / f"arch/{task}.json"
    if not path.exists():
        return f"Run the architecture check first: team.py arch <role> --root <code> --task {task} --commit {commit}"
    record = load(path)
    if not record["clean"] or record["commit"] != commit:
        return f"The architecture check of task {task} is not clean on commit {commit}. Fix the code, then run it again"
    return None
