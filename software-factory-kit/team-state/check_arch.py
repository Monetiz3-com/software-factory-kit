#!/usr/bin/env python3
"""The rules of ARCHITECTURE.md that can be read from the code itself. Usage: check_arch.py [folder of team.py] [--map]
Prints one line for each rule and ends "N rules, M broken."; exit 1 when one is broken."""
import ast
import fnmatch
import re
import sys
from pathlib import Path

HERE = Path(next((a for a in sys.argv[1:] if not a.startswith("--")), Path(__file__).parent))
FILES = sorted(HERE.glob("team*.py")) + sorted(HERE.glob("import_*.py"))
TREES = {p.stem: ast.parse(p.read_text()) for p in FILES}
WRITER = {"tasks": "team_cards", "acceptance": "team_cards", "status": "team_inbox", "acks": "team_inbox", "reflections": "team_inbox",
          "config.json": "team_settings", "docs": "team_docs", "docchecks": "team_docs", "ready": "team_ready", "usage": "team_meter", "releases": "team_release", "deadlines": "team_deadline", "expected": "team_sure", "exams": "team_exam", "questions": "team_exam", "repeats": "team_repeat", "freed": "team_repeat", "impacts": "team_impact", "inputs": "team_input", "known": "team_known", "asked": "team_known", "causes": "team_bug", "trouble": "team_trouble", "settled": "team_trouble", ".trouble": "team_trouble", ".deadline": "team_deadline", "interfaces": "team_interface", "parts": "team_help", ".meter": "team_meter", "plan": "team_arch", "arch": "team_arch",
          "messages": "team_core", "journal": "team_core", "owner": "team_owner", "landed": "team_gate", "approvals": "team_gate", "qa": "team_qa",
          "models": "team_roles", "checked": "team_checks", "proofs": "team_prove", "designs": "team_design", ".proof-red": "team_prove", "listchecks": "team_lists", ".heard": "team_author", ".programs": "team_programs", ".published": "team_local", ".not-published": "team_local", ".brief-mark": "team_local", ".brief-shown": "team_local", ".copies": "team_copies", "board.json": "team_board", "unblocked": "team_route", "connections": "team_intake", "notes": "team_inbox",
          "lessons.jsonl": "team_inbox", "lessons-refused.jsonl": "team_inbox", "decisions.jsonl": "team_inbox", "requirements.jsonl": "team_bulk",
          "ciruns": "team_ci", "turns": "team_awake", "wakes": "team_awake", ".turn-open": "team_awake", ".usage": "team_rest", ".rest-named": "team_rest", "DASHBOARD.html": "team_dash", "BOARD.md": "team_board", "project.md": "team_intake", ".cycle-marks": "team_local", ".still-named": "team_local"}
GENERIC = ("team_core", "team_undo", "team_kept", "team_merge")   # put, dump and append themselves, and the merge driver, which writes the file git hands it
# The ten core parts and the modules of each. A module belongs to one part; team.py is the command layer above them all.
PARTS = {"P1 records": "team_short team_kept team_core team_undo team_merge team_inbox team_rules team_fresh", "P2 roles and identity": "team_repeat team_roles team_author team_define team_exam team_cases",
         "P3 lifecycle and evidence": "team_qa team_sure team_weight team_early team_links team_face team_interface team_life team_hist team_evid team_stand team_ahead team_reach team_retract team_papers team_permit team_place team_journey team_design team_depth team_proof team_cards team_flow team_land team_gate team_effect team_tests team_joined team_carry team_earlier team_main team_batch team_owed team_content team_train team_docs",
         "P4 scheduler and routing": "team_limits team_deadline team_help team_awake team_runway team_stack team_shared team_sched team_route team_even team_queue team_load",
         "P5 plan and settings": "team_except team_impact team_input team_release team_ready team_needs team_lists team_settings team_probes team_rest team_check team_arch team_owner team_project team_start team_plan team_bulk team_gap team_intake import_read import_plan",
         "P6 checks": "team_known team_bug team_access team_ci team_host team_slots team_checks team_ran team_room team_prove", "P7 views": "team_proven team_pace team_agent team_speed team_doctor team_chart team_facts team_top team_page team_dash team_board team_view team_brief team_loop team_due team_still",
         "P10 runner and local marks": "team_fence team_trouble team_meter team_local team_programs team_copies team_only team_shell", "command layer": "team team_send"}
# A task or its code moves in these places alone, and each asks the gate (team_owner.hold) by the function named beside it; "" where what is written says that the work moved already.
MOVERS = {("write_card", "team_cards"): "gate", ("cmd_landed", "team_gate"): "landed_ready held_back", ("landed_ready", "team_gate"): "held_back", ("move", "team_train"): "landed_ready", ("put_together", "team_train"): "not_ready",
          ("not_ready", "team_joined"): "hold_text", ("next_hop", "team_route"): "stopped", ("stopped", "team_route"): "hold", ("reasons", "team_start"): "hold", ("gate", "team_plan"): "hold_text start_lacks", ("under_way", "team_load"): "hold", ("due_lines", "team_due"): "hold"}
MOVING = {"write_landed": {("cmd_landed", "team_gate"), ("move", "team_train")}, "forward": {("move", "team_train")}, "record=": {("write", "team_route"), ("write_card", "team_cards"), ("moved_head", "team_route"), ("assign_back", "team_even")}}   # who may write a merge, move the branch, and say that a move is a record of work done
broken, rules = [], 0


def rule(name, faults):
    global rules
    rules += 1
    print(("ok    " if not faults else "BROKEN ") + name + ("" if not faults else ": " + "; ".join(map(str, faults[:12]))))
    if faults:
        broken.append(name)


def imports():
    graph = {m: set() for m in TREES}
    for m, tree in TREES.items():
        for n in ast.walk(tree):
            names = [n.module] if isinstance(n, ast.ImportFrom) and n.module else [a.name for a in n.names] if isinstance(n, ast.Import) else []
            graph[m] |= {x for x in names if x in TREES}
    return graph


def cycles(graph):
    """Every group of modules that import each other, late imports included (Tarjan)."""
    index, low, stack, on, out, count = {}, {}, [], set(), [], [0]

    def go(v):
        index[v] = low[v] = count[0]
        count[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph[v]:
            if w not in index:
                go(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            group = []
            while True:
                w = stack.pop()
                on.discard(w)
                group.append(w)
                if w == v:
                    break
            if len(group) > 1 or v in graph[v]:
                out.append(sorted(group))
    for v in graph:
        if v not in index:
            go(v)
    return out


def name_of(node, names, consts):
    """The folder or file a path expression names: the first text of ROOT / "..." in it, a variable that holds one, or a constant of a module."""
    for n in ast.walk(node):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div) and isinstance(n.left, ast.Name) and n.left.id == "ROOT":
            r = n.right
            text = r.value if isinstance(r, ast.Constant) and isinstance(r.value, str) else \
                r.values[0].value if isinstance(r, ast.JoinedStr) and r.values and isinstance(r.values[0], ast.Constant) else consts.get(r.id) if isinstance(r, ast.Name) else None
            if text:
                return text.split("/")[0]
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and n.id in names:
            return names[n.id]
    return None


def writers():
    """{record kind: modules that write it}: every dump(...) and append(...) whose first argument starts with a folder or file
    name, and every write_text(...) and open(..., "w" or "a") on a path under ROOT. A write whose place cannot be read is "?"."""
    found = {}
    consts = {t.id: n.value.value for tree in TREES.values() for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
              and isinstance(n.value.value, str) for t in n.targets if isinstance(t, ast.Name)}
    for m, tree in TREES.items():
        for fn in [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)]:
            names = {}
            for n in ast.walk(fn):
                if isinstance(n, ast.Assign):
                    place = name_of(n.value, {}, consts)
                    for t in ast.walk(ast.Tuple(elts=n.targets, ctx=ast.Load())) if place else []:
                        if isinstance(t, ast.Name):
                            names[t.id] = place
            for n in ast.walk(fn):
                if not isinstance(n, ast.Call):
                    continue
                if isinstance(n.func, ast.Name) and n.func.id in ("dump", "append", "put") and n.args:
                    first = n.args[0]
                    text = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else \
                        first.values[0].value if isinstance(first, ast.JoinedStr) and first.values and isinstance(first.values[0], ast.Constant) else None
                    if text:
                        found.setdefault(text.split("/")[0], set()).add(m)
                elif m in GENERIC:
                    continue
                elif isinstance(n.func, ast.Attribute) and n.func.attr == "write_text":
                    found.setdefault(name_of(n.func.value, names, consts) or "?", set()).add(m)
                elif isinstance(n.func, ast.Name) and n.func.id == "open" and len(n.args) > 1 and isinstance(n.args[1], ast.Constant) and str(n.args[1].value)[:1] in ("w", "a"):
                    found.setdefault(name_of(n.args[0], names, consts) or "?", set()).add(m)
    return found


def events():
    """({event: modules that emit it}, {event: modules that registered for it}), from every emit("...") and on("...") in the code."""
    sent, heard = {}, {}
    for m, tree in TREES.items():
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("emit", "on") and n.args and isinstance(n.args[0], ast.Constant):
                (sent if n.func.id == "emit" else heard).setdefault(n.args[0].value, set()).add(m)
    return sent, heard


# An except that neither raises nor calls anything says nothing. These are kept on purpose, each named in ARCHITECTURE.md section 5:
# the function's answer for "cannot be read" is its meaning, and the caller says it.
KEPT = {("team_fence", "cards_in"), ("team_author", "by_hand"), ("team_core", "read_time"), ("team_access", "invited"), ("team_meter", "entry_of"), ("team_meter", "logs_in"), ("team_meter", "load_mark"), ("team_trouble", "seen"), ("team_host", "log"), ("team_arch", "violations"), ("team_rules", "check_one"), ("team_settings", "pattern"),
        ("team_settings", "cmd_setting"), ("team_roles", "git"), ("team_land", "whole"),
        ("team_only", "programs_in"), ("team_only", "not_asked"), ("team_only", "take_away"), ("team_programs", "born"), ("team_programs", "in_group"), ("team_programs", "carries"), ("team_undo", "cut_off")}   # a process that ended or is another user's; a removal that failed is what it returns
QUIET_TYPES = ("ProcessLookupError", "PermissionError", "BrokenPipeError")   # the program has ended, or belongs to another user; the reader closed


def silent():
    out = []
    for m, tree in TREES.items():
        funcs = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)]
        for n in ast.walk(tree):
            if isinstance(n, ast.ExceptHandler) and not any(isinstance(x, (ast.Raise, ast.Call)) for b in n.body for x in ast.walk(b)):
                kind = ast.unparse(n.type) if n.type is not None and hasattr(ast, "unparse") else ""
                inside = [f.name for f in funcs if f.lineno <= n.lineno <= f.end_lineno][-1:]
                if kind not in QUIET_TYPES and (m, (inside or [""])[0]) not in KEPT:
                    out.append(f"{m}:{n.lineno}")
    return out


def layers(graph):
    """{module: its layer}: 0 imports no module of the tool; any other is one above the highest module it imports."""
    depth = {}

    def of(m, seen=()):
        if m not in depth:
            depth[m] = 0 if m in seen else 1 + max((of(x, seen + (m,)) for x in graph[m] if x != m), default=-1)
        return depth[m]
    for m in graph:
        of(m)
    return depth


sys.path.insert(0, str(HERE))
graph = imports()
if "--map" in sys.argv:   # the partition and the module map as the code has them: ARCHITECTURE.md copies this output
    seen, depth = writers(), layers(graph)
    for part, names in PARTS.items():
        print(f"{part}: " + "; ".join(m + (" (writes " + ", ".join(sorted(k for k, mods in seen.items() if m in mods)) + ")" if any(m in mods for mods in seen.values()) else "")
                                      for m in names.split()))
    for level in sorted(set(depth.values()), reverse=True):
        print(f"layer {level}: " + "  ".join(sorted(m for m, d in depth.items() if d == level)))
    print(f"{len(graph)} modules, {sum(len(v) for v in graph.values())} imports between them, {len(cycles(graph))} circles.")
    sys.exit(0)
owned = [m for names in PARTS.values() for m in names.split()]
rule("every module belongs to exactly one part of the architecture", sorted(set(TREES) ^ set(owned)) + sorted({m for m in owned if owned.count(m) > 1}))
rule("no module imports another in a circle, imports inside functions included", cycles(graph))
rule("the table of moves imports nothing above it: not the scheduler, not a view, not a command module",
     sorted(graph["team_life"] - {"team_core", "team_settings", "team_roles", "team_arch", "team_check", "team_depth", "team_evid", "team_papers", "team_stand", "team_inbox", "team_load"}))
seen = writers()
rule("each kind of record is written by one module",
     [f"{kind}: {sorted(mods)}" for kind, mods in sorted(seen.items()) if kind != "?" and (len(mods) > 1 or kind in WRITER and mods != {WRITER[kind]})]
     + [f"{kind} is written by {sorted(mods)} and has no owner in the list" for kind, mods in sorted(seen.items()) if kind != "?" and kind not in WRITER]
     + [f"{m} writes a file whose place cannot be read from the code" for m in sorted(seen.get("?", set()) - set(GENERIC))])
shared = {kind for kind in WRITER if not kind.startswith(".") and "." not in kind}
rule("each folder of records has its line in the rules of what may be saved: a record that nobody may save would stop the save of its writer",
     sorted(k for k in shared if not re.search(rf"[\"']{re.escape(k)}[\"'/]", (HERE / "team_rules.py").read_text(), re.M)))
sent, heard = events()
top, todo = set(), ["team"]   # every module that is loaded once team.py is: its imports at the top, and theirs
while todo:
    tree = TREES.get(todo.pop())
    new = {x for n in (tree.body if tree else []) for x in ([n.module] if isinstance(n, ast.ImportFrom) else [a.name for a in n.names] if isinstance(n, ast.Import) else [])} - top
    top, todo = top | new, todo + sorted(new, key=str)
rule("every event a module announces is heard: a module that is loaded with team.py has registered for it",
     [f"{name} (announced by {sorted(mods)})" for name, mods in sorted(sent.items()) if not heard.get(name, set()) & top]
     + [f"{name} is registered for and never announced" for name in sorted(set(heard) - set(sent))])
rule("only the settings module opens config.json",
     [p.name for p in FILES if p.stem not in ("team_settings", "team_core", "team_merge") and re.search(r'ROOT / "config\.json"|open\([^)]*config\.json', p.read_text())])
from team_doctor import KNOWN  # noqa: E402
from team_settings import SETTINGS  # noqa: E402
rule("the settings the doctor knows are the keys of the one table of settings", sorted(set(KNOWN) ^ set(SETTINGS)))
table_names = {x.id for n in TREES["team_settings"].body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SETTINGS" for x in ast.walk(n.value) if isinstance(x, ast.Name)}
rule("a module that names a default for a setting names the one of the table, so that what is printed is what holds (host is asked with host())",
     [f"{m}:{n.lineno} {n.args[0].value}: {getattr(n.args[1], 'value', getattr(n.args[1], 'id', ''))!r}, the table says {SETTINGS[n.args[0].value][0]!r}" for m, tree in TREES.items() for n in ast.walk(tree)
      if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and len(n.args) == 2 and isinstance(n.args[0], ast.Constant) and isinstance(n.args[1], (ast.Constant, ast.Name))
      and n.args[0].value in SETTINGS and n.args[0].value != "host" and getattr(n.args[1], "id", "") not in table_names and getattr(n.args[1], "value", n) not in (None, "") and getattr(n.args[1], "value", n) != SETTINGS[n.args[0].value][0] and re.search(r"(cfg|config\(\)|settings\(\)|whole)$", ast.unparse(n.func.value) if hasattr(ast, "unparse") else "cfg")])
hooks = [p for folder in (HERE.parent / "code", HERE.parent / ".claude/hooks", HERE.parent / "dev/.claude/hooks") if folder.is_dir() for p in sorted(folder.glob("*.sh"))]
rule("the kind of a role is asked from the table of roles, never read from the start of its name",
     [f"{p.name}:{i}" for p in FILES + hooks if p.name not in ("team_roles.py", "check_arch.py", "test-hooks.sh") for i, line in enumerate(p.read_text().splitlines(), 1)
      if re.search(r"startswith\(\(?\"(builder|reviewer)|\b(builder|reviewer)[-]?\*\)", line)])
def done_tests(path):
    """The lines that compare something with the word Done or Cancelled: whether a card is over or delivered is asked with the words of team_core."""
    words = lambda n: [x.value for x in ast.walk(n) if isinstance(x, ast.Constant) and x.value in ("Done", "Cancelled")]
    return [f"{path.name}:{n.lineno}" for n in ast.walk(TREES[path.stem]) if isinstance(n, ast.Compare) and any(words(x) for x in [n.left] + n.comparators)]


rule("no module but team_core and team_life compares a status with Done or Cancelled: over() and finished() are asked",
     [x for p in FILES if p.stem not in ("team_core", "team_life", "check_arch") for x in done_tests(p)])
# A cut at a number of signs goes through a command. These functions cut what nobody types: test names, a path that is compared, a word of a record, the program that runs.
CUTS = {("team_checks", "run_facts"), ("team_prove", "*"), ("team_ran", "*"), ("team_probes", "*"), ("team_programs", "*")}


def plain_cuts():
    """Every text cut at 100 signs or more by its place, outside team_short.shorten."""
    out = []
    for m, tree in TREES.items():
        for f in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)] if m.startswith("team") and (m, "*") not in CUTS else []:
            out += [f"{m}:{n.lineno} in {f.name}" for n in ast.walk(f) if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice) and n.slice.lower is None and isinstance(n.slice.upper, ast.Constant)
                    and isinstance(n.slice.upper.value, int) and n.slice.upper.value >= 100 and (m, f.name) not in CUTS]
    return out


rule("a text that a person reads is made shorter in one way, which keeps a command and a path whole: shorten() of team_short (what may be cut plainly is named in the list CUTS)", plain_cuts())
rule("no error is swallowed: an except that neither raises nor calls anything says nothing (the kept ones are named in the list KEPT)", silent())
# A move of a card is written by team_route, team_even, team_sched and team_cards. The kept calls elsewhere move nothing, each with what it writes.
CARD_WRITES = {("team_flow", "followup"): "a new card for a finding after round 1, always Created", ("team_bulk", "cmd_cards"): "cards of a file: new ones, or fields of the plan", ("import_plan", "write"): "the cards of an imported plan, each at the place its file names"}


def moves_elsewhere():
    """The functions of other modules that write a card, by write_card or by the writer of the standard move."""
    out = []
    for m, tree in TREES.items():
        names = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module in ("team_cards", "team_route")
                 for a in n.names if a.name in ("write_card", "write")}
        out += [f"{m}.{f.name}" for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and m not in ("team_route", "team_even", "team_sched", "team_cards") and (m, f.name) not in CARD_WRITES
                and any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in names for n in ast.walk(f))]
    return out


rule("only team_route, team_even, team_sched and team_cards write the move of a card (the kept writers of new cards are named in the list CARD_WRITES)", moves_elsewhere())
rule("every module is under 400 lines", [f"{p.name}: {len(p.read_text().splitlines())}" for p in FILES if len(p.read_text().splitlines()) >= 400])
rule("no module reads a generated page back as a source",
     [p.name for p in FILES if p.stem not in ("team_board", "team_dash", "team_rules", "team_core", "team_merge") and re.search(r"(load|open|read_text)\([^)]*(board\.json|DASHBOARD\.html|BOARD\.md)", p.read_text())])
# A duty and a readiness are decided by the table of moves (team_life.missing, can, at, in_work), never by a view's own
# test of a status or a step word. DECIDERS: the functions that say what is owed, what is due and what is ready.
DECIDERS = {"team_loop": ("owed",), "team_due": ("cmd_due",), "team_plan": ("ready",), "team_start": ("reasons",)}


# R2: a view shows records and writes none. A view module imports no function that writes; the kept cases are named,
# each with what it writes: the two generated pages (their own kind), the marks of this computer, and the one record of
# the stop hook that let a turn end (the cycle is the only place that knows it).
VIEW_WRITES = {("team_board", "dump"): "board.json, the page of the board itself", ("team_board", "build_dashboard"): "the dashboard is built with the board",
               ("team_brief", "build_board"): "the brief builds the board it prints from", ("team_loop", "save_cycle_marks"): "a mark of this computer, never saved",
               ("team_loop", "journal"): "the hold that ended", ("team_view", "journal"): "that a new chat took a role over", ("team_loop", "post"): "the hold that ended, told to the coordinator"}


def view_writes():
    """Every import, by a module of the part "views", of a function that writes: a dump, an append, a journal line, a message, a file."""
    def writing(tree):
        fns = {f.name: f for f in tree.body if isinstance(f, ast.FunctionDef)}
        hit = lambda f, names: any(isinstance(n, ast.Call) and (isinstance(n.func, ast.Name) and (n.func.id in names or n.func.id == "open" and len(n.args) > 1
                                   and isinstance(n.args[1], ast.Constant) and str(n.args[1].value)[:1] in ("w", "a")) or isinstance(n.func, ast.Attribute) and n.func.attr == "write_text")
                                   for n in ast.walk(f))
        out, size = {n for n, f in fns.items() if hit(f, ("dump", "append", "journal", "post"))}, -1
        while size != len(out):   # and every function of the module that calls one of them
            size = len(out)
            out |= {n for n, f in fns.items() if hit(f, tuple(out))}
        return out
    known = {m: writing(tree) | ({"dump", "append", "journal", "post"} if m == "team_core" else set()) for m, tree in TREES.items()}
    return [f"{m}:{n.lineno} imports {a.name} of {n.module}" for m in PARTS["P7 views"].split() if m in TREES for n in ast.walk(TREES[m]) if isinstance(n, ast.ImportFrom)
            and n.module in known for a in n.names if a.name in known[n.module] and (m, a.name) not in VIEW_WRITES]


def own_tests():
    out = []
    for path in FILES:
        for fn in [n for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.FunctionDef) and n.name in DECIDERS.get(path.stem, ())]:
            for node in [n for n in ast.walk(fn) if isinstance(n, ast.Compare)]:
                sides = [node.left] + list(node.comparators)
                words = [k.value for x in sides for k in ast.walk(x) if isinstance(k, ast.Constant) and k.value in ("status", "step")]
                consts = [x for x in sides if isinstance(x, (ast.Constant, ast.Tuple, ast.List, ast.Set)) and not (isinstance(x, ast.Constant) and x.value in ("status", "step"))]
                if words and consts:
                    out.append(f"{path.name}:{node.lineno}: {fn.name} compares a card's {words[0]} with a constant")
    return out


rule("no view decides a duty or a readiness by its own test of a status or a step: it asks the table of moves", own_tests())
def gate_faults():
    """Every place that moves a task or its code and does not ask the gate, and every other place that writes a merge, moves the branch or calls a move a record."""
    fns = {(f.name, m): f for m, tree in TREES.items() for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)}
    calls = lambda f: {n.func.id for n in ast.walk(f) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)} | {"record=" for n in ast.walk(f) if isinstance(n, ast.Call) for k in n.keywords if k.arg == "record"}
    out = [f"{m}.{f} does not ask {name}" for (f, m), names in MOVERS.items() for name in names.split() if (f, m) not in fns or name not in calls(fns[f, m])]
    return out + [f"{m}.{f} uses {what}" for (f, m), fn in fns.items() for what, may in MOVING.items() if what in calls(fn) and (f, m) not in may and f != what]


rule("a task and its code move through one gate, the owner's word: every place that moves one asks it (the lists MOVERS and MOVING)", gate_faults())
def unknown_names():
    """Every name that a module uses and nobody gave it: a function that was not imported ends a command only in the moment in which that line runs."""
    import builtins, symtable
    out = []
    for m in TREES:
        top = symtable.symtable((HERE / f"{m}.py").read_text(), m, "exec")
        have = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()} | set(dir(builtins)) | {"__file__", "__doc__", "__name__"}
        todo = [top]
        while todo:
            one = todo.pop()
            todo += one.get_children()
            have |= {s.get_name() for s in one.get_symbols() if s.is_declared_global() and s.is_assigned()}
            out += [f"{m}.{one.get_name()}: {s.get_name()}" for s in one.get_symbols() if s.is_referenced() and (s.is_global() and not s.is_local() or one is top) and s.get_name() not in have]
    return sorted(set(out))


rule("every name that a module uses is defined or imported in it", unknown_names())
rule("a view module imports no function that writes (the kept cases are named in the list VIEW_WRITES)", view_writes())
rule("one way to write a file of the state folder: put, dump or append of team_core, which leave the old text or the new one and are taken back with their command",
     [f"{m}:{n.lineno}" for m, tree in TREES.items() if m not in GENERIC for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("write_text", "write_bytes")]
     + [f"{m}:{n.lineno}" for m, tree in TREES.items() if m not in GENERIC for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open" and len(n.args) > 1
        and isinstance(n.args[1], ast.Constant) and str(n.args[1].value)[:1] in ("w", "a")])
marks = {}   # every name with a dot in front that the tool or a hook makes in the state folder is of this computer: git ignores it, or a save would be refused for it
for p in FILES + hooks + [p for p in sorted(HERE.glob("*.sh"))]:
    if p.name not in ("check_arch.py", "check_safe.py", "attack.sh", "states.py", "selftest.sh", "test_tools.sh", "e2e.sh", "speed.sh", "test-hooks.sh", "guard.sh"):
        for name in re.findall(r'ROOT / f?"(\.[a-z][\w.-]*)|(?:STATE"?|\$S|[ (>]\.)/(\.[a-z][\w.-]*)|(?:dump|append)\(f?"(\.[a-z][\w.-]*)|[ >"](\.[a-z]+-[a-z-]+|\.role|\.unsaved|\.runner)\b', p.read_text()):
            marks.setdefault(next(n for n in name if n), p.name)
ignored = [line for line in (HERE / ".gitignore").read_text().splitlines() if line and not line.startswith("#")]
kept_names = {line[1:] for line in ignored if line.startswith("!")}
rule("git ignores every mark of this computer: no save meets one", [f"{name} ({where})" for name, where in sorted(marks.items())
     if name not in kept_names and name not in (".git", ".claude") and not any(fnmatch.fnmatch(name, line.rstrip("/")) for line in ignored)] + ([] if len(marks) > 8 else ["the marks were not found in the code"]))
if (HERE.parent / "toolfiles.py").exists():   # the source of the kit itself: this folder is the tool, and a record in it is the leaving of a run
    rule("no record of a project lies in the folder of the tool", [p.name for p in sorted(HERE.iterdir()) if p.name in WRITER or p.name in (".role", ".unsaved")])
print(f"{rules} rules, {len(broken)} broken.")
sys.exit(1 if broken else 0)
