"""What an earlier version of the kit left open and the rules of this one cannot close: a task that was finished before the upgrade has no
merge record and no verdict that this version accepts, and a question that was answered in the old way has no reply that names it. It is settled
once: at the upgrade, where git or the records say it, and for the rest by one command of the coordinator for many at a time (team.py earlier).
Nothing of the old records is changed; what is settled is a record of its own."""
from team_core import HUB, ROOT, Refused, journal, lines_of, finished, on, over, records, replied, there
from team_gate import landed, write_earlier
from team_hist import baseline
from team_joined import branch_names, branch_tip
from team_land import git, repository
from team_life import REFRESH, SELECT
from team_settings import main_name


def upgraded_at():
    """The first baseline, to the second and in digits, as the id of a message begins: what was written before it was written by an earlier version. "" where none is recorded."""
    first = next((e.get("at") or e.get("time", "") for e in lines_of(ROOT / f"journal/{HUB}.jsonl") if e.get("event") == "baseline"), "")
    return "".join(c for c in first if c.isdigit()).ljust(14, "0") if first else ""


def written(message):
    return "".join(c for c in message["id"][:16] if c.isdigit())


def unrecorded(cards=None):
    """The tasks that were through their merge when the project was upgraded, are finished, and have no merge record on either branch: nobody can record them by the rules of today."""
    dev, main = branch_names()[0], main_name()
    return [c["task"] for c in (records("card") if cards is None else cards)
            if finished(c) and (baseline(c["task"]) or {}).get("stage") in (REFRESH, SELECT) and not landed(c["task"], dev) and not landed(c["task"], main)]


def on_main(tasks):
    """{task: how git shows it} for those that the main branch holds now: it holds the whole development branch, or every commit that the records of the task name."""
    from team_land import tip_of
    root, main = repository(None) or str(ROOT), tip_of(main_name())   # the state folder is a worktree of the same repository
    if not main or not tasks:
        return {}
    holds = lambda commit: bool(git(root, "rev-parse", "--verify", "-q", f"{commit}^{{commit}}")) and git(root, "merge-base", "--is-ancestor", commit, main) is not None
    dev, tree = git(root, "rev-parse", "--verify", "-q", branch_tip(root) + "^{commit}"), lambda c: git(root, "rev-parse", "--verify", "-q", c + "^{tree}")
    if dev and (holds(dev) or tree(dev) == tree(main)):
        return dict.fromkeys(tasks, f"{main_name()} holds all of {branch_names()[0]}")
    named, wanted = {}, set(tasks)
    for m in records("message"):
        if m["task"] in wanted and m["type"] == "handover" and (m.get("refs") or {}).get("commit"):
            named.setdefault(m["task"], set()).add(m["refs"]["commit"])
    return {t: f"{main_name()} holds the commits its hand-overs name" for t, commits in named.items() if all(map(holds, commits))}


def old_questions(messages=None):
    """The questions, blockers and escalations to the coordinator from before the upgrade that no reply names, each with True when the coordinator wrote to that role about that task afterwards."""
    from team_agent import unanswered
    messages, end = list(records("message")) if messages is None else messages, upgraded_at()
    old = [m for m in unanswered(messages) if written(m) <= end] if end else []
    wrote = {}
    for m in messages if old else []:
        if m["from"] == HUB and written(m) <= end:
            wrote.setdefault((m["to"], m["task"]), []).append(m["id"])
    return [(m, any(i > m["id"] for i in wrote.get((m["from"], m["task"]), []))) for m in old]


def settle_questions(ids, why):
    from team_inbox import put_ack
    for one in ids:
        if not there(f"acks/{one}--{HUB}.json"):
            put_ack(one, HUB, "settled")
    journal(HUB, "settled", messages=sorted(ids), why=why)


def settle():
    """At an upgrade: what git and the records say is written down once, and what is left is said with the command that settles it."""
    tasks, said = unrecorded(), []
    found = on_main(tasks)
    for task, why in found.items():
        write_earlier(HUB, task, why)
    if found:
        said.append(f"{len(found)} tasks that the earlier version finished are recorded as merged into {main_name()}: git shows it.")
    known = [m["id"] for m, answered in old_questions() if answered]
    if known:
        settle_questions(known, "the coordinator wrote to that role about that task before the upgrade")
        said.append(f"{len(known)} old questions that the coordinator answered without naming them are closed.")
    from team_inbox import in_force
    from team_settings import setting
    rules, most = sum(in_force(l) for l in records("lesson")), setting("rules_max")
    if rules > most:
        said.append(f"{rules} lessons of the earlier version count as rules in force, and at most {most} may (setting rules_max), so none can be added. Keep the ones that still help and retire the rest in one command: "
                    f"team.py lesson {HUB} --retire all --keep L<n>,L<n> --reason \"<why>\"")
    return said + left_lines()


def left_lines(cards=None, messages=None):
    """What still needs somebody's word, one line for each kind, with the command."""
    tasks, asked = unrecorded(cards), old_questions(messages)
    clip = lambda names: ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")
    return ([f"{len(tasks)} tasks were finished before the upgrade and no record says that {main_name()} holds them ({clip(tasks)}): look at the branch or ask the owner, then record them in one command: "
             f"team.py earlier {HUB} --merged all --reason \"<who saw it>\" (or --merged <task>,<task>)"] if tasks and main_name() != branch_names()[0] else []) + \
        ([f"{len(asked)} questions from before the upgrade have no reply ({clip([m['id'] for m, _ in asked])}). Answer what is still open with --reply-to, then close the rest in one command: "
          f"team.py earlier {HUB} --answered all --reason \"<why>\" (or --answered <id>,<id>)"] if asked else [])


on("upgraded", settle)
on("earlier", left_lines)


def cmd_earlier(a):
    """Settle many leftovers of an earlier version at once: tasks that are on the main branch (--merged) and old questions (--answered). Without either: say what is left."""
    if a.role != HUB:
        raise Refused("Only the coordinator settles what an earlier version left open")
    if not a.merged and not a.answered:
        return print("\n".join(left_lines()) or "Nothing of an earlier version is left open.")
    if len((a.reason or "").split()) < 3:
        raise Refused("Say how it is known: --reason \"<three words or more>\"")
    tasks, asked = unrecorded(), [m["id"] for m, _ in old_questions()]
    for given, have, what in ((a.merged, tasks, "a task that was finished before the upgrade and has no merge record"), (a.answered, asked, "a question from before the upgrade without a reply")):
        strange = [x.strip() for x in (given or "").split(",") if x.strip() and x.strip() not in (*have, "all")]
        if strange:
            raise Refused(f"{', '.join(strange[:8])} is not {what}. Nothing was written")
    pick = lambda given, have: have if (given or "").strip() == "all" else [x for x in have if x in [y.strip() for y in (given or "").split(",")]]
    for task in pick(a.merged, tasks):
        write_earlier(a.role, task, a.reason)
    if pick(a.answered, asked):
        settle_questions(pick(a.answered, asked), a.reason)
    print(f"Settled: {len(pick(a.merged, tasks))} tasks recorded as merged into {main_name()}, {len(pick(a.answered, asked))} old questions closed.")
