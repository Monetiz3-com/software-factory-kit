"""A task that others wait for says first what they will see of it: names, types, tables and test doubles, on one commit and without behaviour (team.py interface). Another
role reads it, and from then on a card with --needs-interface NN is built on that commit, side by side with task NN. The order of the ends stays: such a card is
reported after NN is reported and closed after NN is Done. When what it stands on looks different in the newest commit of NN, its report waits until that commit is joined."""
from team_core import ROOT, Refused, card_of, dump, emit, finished, journal, load, now, on, over, records
from team_depth import needs_face
from team_design import reader_for, reader_now
from team_evid import builder_of, reported
from team_face import face
from team_inbox import assign
from team_land import git, repository, shared_lack, whole
from team_life import REPORT, SETTLE, in_work, stage_of
from team_load import cards_now
from team_roles import task_id


def interfaces(task):
    """The interfaces a task published, the newest last, each with its reading under `read`."""
    found = [load(p) for p in (ROOT / "interfaces").glob(f"{task}--*.json")] if (ROOT / "interfaces").is_dir() else []
    read = {r["interface"]: r for r in sorted((r for r in found if r["task"] == task and "interface" in r), key=lambda r: r["time"])}
    return sorted(({**r, "read": read.get(r["id"])} for r in found if r["task"] == task and "interface" not in r), key=lambda r: r["number"])


def standing(task):
    """The newest interface of a task that another role read and found whole, or None."""
    return next((i for i in reversed(interfaces(task)) if i["read"] and i["read"]["result"] == "pass"), None)


def linked(a, card, cards):
    """Check the list --needs-interface of a card."""
    named, by = needs_face(card), {c["task"]: c for c in cards}
    for n in named:
        task_id(n, "task id in --needs-interface")
        if n == a.task or n in (card.get("needs") or []):
            raise Refused(f"--needs-interface names other tasks than the card itself and than its --needs: a need waits for the finished work of {n}, an interface only for its names")
    todo, seen = list(named), set()
    while todo:   # the lower one is reported first: when it waits for this card in any way, neither could end
        n = todo.pop()
        if n == a.task:
            raise Refused(f"Task {a.task} cannot stand on an interface of {', '.join(named)}: that task waits for {a.task} itself")
        if n not in seen and n in by:
            seen.add(n)
            todo += [*(by[n].get("needs") or []), *(by[n].get("passes_after") or []), *needs_face(by[n])]


def start_stops(card, by_id):
    """Why a card cannot begin on the interface of another one yet, or ""."""
    for n in needs_face(card):
        lower = by_id.get(n)
        if lower is None or not finished(lower) and not standing(n):
            last = (interfaces(n) or [None])[-1]
            return "interface", f"it stands on the interface of task {n}, which " + ("has no card" if lower is None else "nobody read yet" if last and not last["read"] else "has gaps" if last else "is not published yet")
    return None


def stands_on(card):
    """{task: the commit of its interface} for a card that begins now."""
    return {n: standing(n)["commit"] for n in needs_face(card) if not finished(card_of(n)) and standing(n)}


def head(task):
    """The commit that says how a task looks now: the one its builder reported last, else its newest interface."""
    last = (interfaces(task) or [None])[-1]
    return reported(task, builder_of(card_of(task))) or (last or {}).get("commit")


def differs(task, commit):
    """[the files of the interface of this task that look different in `commit`] and the newest commit of the task; ([], "") where no code is at hand."""
    root, seen, new = repository(None), standing(task), head(task)
    if not root or not seen or not new or not commit:
        return [], ""
    for one in (new, commit):
        if shared_lack(one, root):
            return [], ""   # the hand-over itself says so
    return [f for f in seen["files"] if face(f, whole(root, "show", f"{new}:{f}")) != face(f, whole(root, "show", f"{commit}:{f}"))], git(root, "rev-parse", "--verify", new + "^{commit}") or new


def report_stops(card, move, given):
    """Why the report of a card that stands on an interface waits, or ""."""
    for n in needs_face(card) if move == "report" else []:
        lower = card_of(n)
        if over(lower) and not finished(lower):
            return f"task {n}, whose interface it stands on, is cancelled: the coordinator says what it stands on now (--needs-interface)"
        if not reported(n, builder_of(lower)) and not finished(lower):
            return f"it stands on the interface of task {n}, and that one is not reported yet: this card is reported after it. Keep the commit and go on when the save names it"
        files, new = differs(n, ((given or {}).get("refs") or {}).get("commit"))
        if files:
            return f"INTERFACE CHANGED in {', '.join(files)}: join {new} (task {n}), look at what changed for your work, run its tests again, and report that commit"
    return ""


def announce(record):
    """The lower task was reported: each builder on its interface hears of it when what it stands on looks different now. A change inside the functions is silent."""
    if record.get("type") != "handover" or record.get("result") != "done" or not (record.get("refs") or {}).get("commit"):
        return
    for card in records("card"):
        task = record["task"]
        if task not in needs_face(card) or not in_work(card) or stage_of(card) not in (REPORT, SETTLE):
            continue
        base = (card.get("stands_on") or {}).get(task)
        files, new = differs(task, base)
        if files:
            assign(record["from"], builder_of(card), card["task"], f"INTERFACE CHANGED in {', '.join(files)}: join {new}", {"for": "stacked", "below": task, "commit": new, "cites": record["id"]})


def duties(role):
    """What a role owes for the interfaces others wait for: its builder publishes it, another role reads it."""
    cards, out = cards_now(), []
    wanted = {}
    for c in cards:
        for n in needs_face(c) if c["status"] == "Specified" else []:
            wanted.setdefault(n, []).append(c["task"])
    for c in cards:
        waits, last = wanted.get(c["task"]), (interfaces(c["task"]) or [None])[-1] if c["task"] in wanted else None
        if not waits or not in_work(c) or standing(c["task"]):
            continue
        if last and not last["read"]:
            if reader_now(c, last) == role:
                out.append(f"read the interface of task {c['task']}, which {', '.join(waits)} wait for: {read_form(role, c['task'])}")
        elif builder_of(c) == role:
            gaps = f" The last one has gaps: {last['read']['text']}." if last else ""
            out.append(f"task {', '.join(waits)} wait{'s' if len(waits) == 1 else ''} for the interface of task {c['task']} alone: write its names, types, tables and test doubles first, without behaviour, and commit them.{gaps} team.py interface {role} {c['task']} --commit <sha> --files <path>,<path>")
    return out


def read_form(role, task):
    return f"team.py interface-read {role} {task} --result pass|gaps --text \"<what you looked at, or what is missing>\""


def cmd_interface(a):
    """The builder publishes what others will see of its task: one commit with names, types, tables and test doubles, without behaviour."""
    card, root = card_of(a.task), repository(None)
    if a.role != builder_of(card) or not in_work(card):
        raise Refused(f"The interface of task {a.task} is published by its builder while the task is in work ({builder_of(card) or 'it has not started'})")
    files = list(dict.fromkeys(f.strip() for f in a.files.split(",") if f.strip()))
    if not files or not root:
        raise Refused("Name the files of the interface: --files <path>,<path>" if root else "No code folder is at hand, so nobody can look at this commit: run it in the folder of your role")
    if shared_lack(a.commit, root):
        raise Refused(shared_lack(a.commit, root))
    commit = git(root, "rev-parse", "--verify", a.commit + "^{commit}")
    lost = [f for f in files if git(root, "cat-file", "-t", f"{commit}:{f}") != "blob"]
    if lost:
        raise Refused(f"Commit {a.commit} holds no file {', '.join(lost)}")
    number, reader = len(interfaces(a.task)) + 1, reader_for(card)
    dump(f"interfaces/{a.task}--{number}.json", {"id": f"{a.task}--{number}", "task": a.task, "number": number, "by": a.role, "commit": commit, "files": files, "reader": reader, "time": now()})
    journal(a.role, "interface", task=a.task, commit=commit)
    assign(a.role, reader, a.task, f"Read interface {number} of task {a.task}: can others build on it?", {"for": "interface", "commit": commit}, body="Files: " + ", ".join(files))
    print(f"Interface {number} of task {a.task} published on {commit[:12]}. {reader} reads it: {read_form(reader, a.task)}")


def cmd_interface_read(a):
    """Another role reads the interface of a task before others build on it."""
    card, last = card_of(a.task), (interfaces(a.task) or [None])[-1]
    if not last or last["read"]:
        raise Refused(f"Task {a.task} has no interface that waits for a reader" + (f": {last['read']['by']} read number {last['number']} ({last['read']['result']})" if last else ""))
    if a.role in (last["by"], builder_of(card)):
        raise Refused(f"An interface is read by another role than its builder: {last['reader']} reads this one")
    if len((a.text or "").split()) < 4:
        raise Refused(f"Say what you looked at or what is missing, in four words or more: {read_form(a.role, a.task)}")
    dump(f"interfaces/{last['id']}--{a.role}.json", {"task": a.task, "interface": last["id"], "by": a.role, "result": a.result, "text": " ".join(a.text.split()), "time": now()})
    assign(a.role, last["by"], a.task, f"Interface {last['number']} of task {a.task}: " + ("read, others build on it now" if a.result == "pass" else "it has gaps, publish it again"), {"for": "interface"}, body=a.text)
    print(f"Reading of interface {last['number']} of task {a.task} recorded: {a.result}.")
    emit("schedule", a.role)


on("interface-links", linked)
on("start-stops", start_stops)
on("stands-on", stands_on)
on("report-stops", report_stops)
on("replacement-head", announce)
on("duties", duties)
