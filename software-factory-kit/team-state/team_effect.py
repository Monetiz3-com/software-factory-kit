"""What a decision makes a program do stands in a field of it, its effect: a kind, what it is about, the commit, and yes or no. The
words of the question and of the answer are for people, and no program reads them. The last answer on the same thing counts. A decision
without an effect lets nothing pass; where work stands still beside one, the doctor names it."""
from team_core import KEPT, ROOT, HUB, Refused, load, quoted, records

KINDS = {"stays-off": "stays-off=<branch>: the accepted work of the task stays off this branch",
         "still-on": "still-on=<branch>: a person looked, and the accepted work of the task stands on this branch, though its lines were changed by hand",
         "test-gone": "test-gone=<test, file or folder>: it is right that this test is not there any more",
         "without-run": "without-run=<test or place>: the work goes to the main branch although it never ran there"}


def merged_as(task):
    """The merge record of a task that names the commit its full check ran on, or {}."""
    return next((r for r in (load(f"{ROOT}/landed/{n}") for n in KEPT.of("landed", task) if not n.endswith("--documents.json")) if r.get("run_on")), {})


def fields(a):
    """The effect that `decide` records, or {}: its commit is read from the records, so the word holds for this work and not for what comes later."""
    from team_evid import verified
    if not a.effect and not a.answer:
        return {}
    if not a.effect:
        raise Refused(f"--answer belongs to an effect, and this decision names none. A decision that only people read needs neither: run the same command without --answer. "
                      f"With an effect (--effect), it is one of these: {'; '.join(KINDS.values())}. Nothing was written")
    kind, _, about = a.effect.partition("=")
    if kind not in KINDS or not about.strip():
        raise Refused(f"An effect is one of these: {'; '.join(KINDS.values())}. Nothing was written")
    if not a.answer:
        raise Refused("An effect needs its answer in a field of its own: --answer yes or --answer no. The words of --decision are for people, no program reads them")
    commit = "" if not a.task else merged_as(a.task).get("run_on") if kind == "without-run" else verified(a.task)
    if not commit:
        raise Refused(f"This effect belongs to {'a task with a PASS on a commit' if kind != 'without-run' else 'a task that is merged into the development branch'}: name it with --task")
    return {"effect": {"kind": kind, "about": about.strip(), "commit": commit, "yes": a.answer == "yes"}}


def allowed(kind, tasks, about, commit):
    """The number of the decision that says yes to this for one of these tasks on this commit, or 0. The last answer counts."""
    from team_land import same
    said = 0
    for n, d in enumerate(records("decision"), 1):
        e = d.get("effect") or {}
        if e.get("kind") == kind and e.get("about") == about and d.get("task") in tasks and same(e.get("commit") or "-", commit or "+"):
            said = n if e.get("yes") is True else 0
    return said


def yes_for(kind, tasks):
    """What the decisions of this kind say yes to, for these tasks or for all: the last answer on each counts."""
    said = {(d["task"], e["about"]): e.get("yes") is True for d in records("decision") for e in [d.get("effect") or {}] if e.get("kind") == kind and (tasks is None or d.get("task") in tasks)}
    return sorted({about for (_, about), yes in said.items() if yes})


def command(kind, about, task, question, answers="yes|no"):
    """The decision to record, as a command."""
    return (f"team.py decide {HUB} --task {task} --asked-by {HUB} --question {quoted(question)} --decision \"<in words>\" --reason \"<why>\" "
            f"--effect {quoted(f'{kind}={about}')} --answer {answers}")


def without(tasks):
    """[(number, task)] of the decisions on these tasks that carry no effect: whoever wrote one to let work pass has to say so in the field."""
    return [(n, d["task"]) for n, d in enumerate(records("decision"), 1) if d.get("task") in tasks and not d.get("effect")]
