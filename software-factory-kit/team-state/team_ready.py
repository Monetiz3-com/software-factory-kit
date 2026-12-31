"""What has to be true before a stage of the work: one table, one record for each entry, one gate. A row says which stage it holds, which kind of
role takes care of it, what that role does, and how the tool sees that it is so. What a role owes, what a start, the owner's word on the plan and a
merge wait for, what waits for a person, and the page: all read this table. A new demand is one more row here, or one in the setting readiness.topics.
A row that needs the owner's word is answered for one content: when the content changes, the word no longer counts."""
import json
import re
from collections import namedtuple

from team_core import HUB, KEPT, ROOT, Refused, dump, journal, now, on, quoted
from team_needs import (access, content, data, design, disputes, field, fields, forecasts, hosted, look_access, look_reviewer, look_tools, options, origin, reviewer, stored, target,
                        tools, word_of)
from team_project import goal_problems, project
from team_roles import kind_of
from team_settings import GROUPS, config, setting

STAGES = {"plan": "the owner's word on the plan", "build": "the start of a task", "merge": "a merge"}
# stage; who: a kind of role, or "each" for every role of the team, about itself; need: the fields a record must have; owner: the
# owner's word is needed; waive: it may be left out with a reason; look: the tool looks by itself (a function here); lack: what a record still lacks (a function here)
Row = namedtuple("Row", "stage who do need owner waive look lack", defaults=((), False, False, None, None))


TABLE = {
    "requirements": Row("plan", "product-manager", "read everything the owner gave and name each contradiction with both sides", ("read",), waive=True, lack=disputes),
    "architecture": Row("plan", "product-manager", "compare two ways to build it, with cost and place of the data, and give your advice", ("option", "advice"), True, True, lack=options),
    "forecast": Row("plan", "product-manager", "say when it can be used first, when it is done, and what it costs", (), waive=True, look="none", lack=forecasts),
    "repository": Row("build", HUB, "show the owner which repository the team writes to", ("target",), True, lack=target),
    "data": Row("build", HUB, "say for each place what kind of data it holds: invented, masked or real", ("place",), True, lack=data),
    "tools": Row("build", "each", "look at what this computer has", look=look_tools, lack=tools),
    "access": Row("build", "each", "look at the account and how far its sign-in reaches", look=look_access, lack=access),
    "reviewer": Row("merge", HUB, "look whether the reviewing account can approve", look=look_reviewer, lack=reviewer),
    "design": Row("build", "product-manager", "show the owner the design with its exact version", ("name", "artifact", "tasks"), True, lack=design),
}
SEEN = {}
NAMED = ("design",)   # as many entries as there are designs, and none is owed by itself


def table():
    own = {name: Row(r["stage"], r["who"], r["do"], ("evidence",), bool(r.get("owner")), True, lack=lambda record, key: []) for name, r in (setting("readiness").get("topics") or {}).items()}
    return {**TABLE, **own}


def lacks_of(key, row, role):
    """([what is missing], True when only the owner's word is) for one entry of the table."""
    record = stored(key) or ({"by": role} if row.look == "none" else {})
    if record.get("waived"):
        return [], False
    if not record:
        return [row.do + (f" (this folder shares with {origin() or 'none yet'})" if key == "repository" else "")], False
    out = [f"{n} is missing" for n in row.need if not fields(record, n)] + row.lack(record, key)
    if not out and row.owner and not word_of(key, record):
        return ["the owner has not agreed to it" + (" since it changed" if stored(f"{key}--owner") else "")], True
    return out, False


def team():
    """The roles that look at their own computer: those that have begun."""
    return sorted({p.stem for p in (ROOT / "status").glob("*.json")} | {HUB})


def entries():
    """[{key, topic, stage, who, lacks, owner, tasks}] of the whole table, for the project as it is. Asked for each card and each builder: found once, until this command writes."""
    if SEEN.get("at") != KEPT.wrote:
        SEEN.update(at=KEPT.wrote, rows=found_entries())
    return SEEN["rows"]


def found_entries():
    out = []
    for topic, row in table().items():
        if topic in ("reviewer", "repository") and not hosted():
            continue
        named = sorted(p.stem for p in (ROOT / "ready").glob(f"{topic}--*.json") if not p.stem.endswith("--owner")) if topic in NAMED else None
        for key, who in [(k, row.who) for k in named] if named is not None else [(f"{topic}--{r}", r) for r in team()] if row.who == "each" else [(topic, row.who)]:
            lacks, owner = lacks_of(key, row, who)
            tasks = [t.strip() for text in fields(stored(key), "tasks") for t in text.split(",")] if topic in NAMED else []
            out.append({"key": key, "topic": topic, "stage": row.stage, "who": who, "lacks": lacks, "owner": owner, "tasks": tasks, "each": row.who == "each", "waived": stored(key).get("waived", "")})
    return out


def holds():
    return project() is not None and setting("readiness").get("hold") == "yes"


def stops(stage, task=None, role=None):
    """Why this stage does not begin yet: [text]. What concerns one task or one role is said for that one alone."""
    if not holds():
        return []
    return [f"{e['key']}: {'; '.join(e['lacks'])}" for e in entries() if e["stage"] == stage and e["lacks"]
            and (role == e["who"] if e["each"] else task in e["tasks"] if e["tasks"] else task is None and role is None)]


def duties(role):
    """What this role takes care of now. A merge is prepared once the plan is agreed; the owner's word is asked for by the coordinator."""
    if not holds() or goal_problems():
        return []
    agreed = (config().get("project") or {}).get("plan_agreed")
    mine = [e for e in entries() if e["lacks"] and not e["owner"] and (e["who"] == role or not e["each"] and kind_of(role) == e["who"]) and (agreed or e["stage"] != "merge")]
    return [f"ready {e['key']} (before {STAGES[e['stage']]}): {'; '.join(e['lacks'])}. {command(role, e)}" for e in mine if not only_person(e)]


def command(role, e):
    row = table()[e["topic"]]
    if row.look == "none":
        return "Record what is named"
    return f"team.py ready {role} --topic {e['topic']}" + "".join(f" --field \"{n}=...\"" for n in row.need if not fields(stored(e["key"]), n))


def only_person(e):
    """True when the tool has looked, and what is left is done by a person: it is shown to the person, and no chat asks again and again."""
    return e["topic"] in ("tools", "access", "reviewer") and bool(stored(e["key"]))


def for_person(cards, messages, agents, held):
    """What only a person can do, for the one list of what waits for a person."""
    if not holds() or goal_problems():
        return []
    agreed, out = (config().get("project") or {}).get("plan_agreed"), []
    for e in entries():
        if not e["lacks"] or e["stage"] == "merge" and not agreed or not (e["owner"] or only_person(e)):
            continue
        chat = e["who"] if e["each"] else HUB
        name = f" --name {e['key'].split('--', 1)[1]}" if e["topic"] in NAMED else ""
        do = (f"say whether you agree: {e['key']}, {shown(stored(e['key']))}. The coordinator records your words: team.py ready {HUB} --topic {e['topic']}{name} --owner-said \"...\"" if e["owner"] else
              f"{'; '.join(e['lacks'])}. Then that chat looks again: team.py ready {chat} --topic {e['topic']}")
        out.append(("ready", chat, do, stored(e["key"]).get("time", ""), "none", "all" if e["stage"] == "plan" else "none"))
    return out


def shown(record):
    """The content in one line, for the owner."""
    return "; ".join(f"{k}: {v}" for k, v in record.get("fields", [])) or record.get("waived") and f"left out: {record['waived']}" or "looked at by the tool"


def look(role, topic):
    """The tool looks by itself, and records it when something is new."""
    row = table()[topic]
    key = f"{topic}--{role}" if row.who == "each" else topic
    record, old = {"key": key, "topic": topic, "by": role, "fields": [], "seen": row.look(role)}, stored(key)
    if {k: old.get(k) for k in record} != record:
        dump(f"ready/{key}.json", {**record, "time": now()})
    return key


def on_read(role):
    """A role that reads the project looks at its own computer in the same moment: nobody has to remind it."""
    for text in fields(stored("data"), "place"):
        name, _, kind = text.partition("=")
        print(f"DATA {name}: {kind}" + (f"; only {', '.join(fields(stored('data'), 'roles'))} may touch it" if kind == "real" else ""))
    if holds():
        for topic in ("tools", "access"):
            look(role, topic)


def cmd_ready(a):
    """What is still missing before the plan, the building and a merge, and who takes care of it; with --topic, one answer."""
    if not a.topic:
        return print("\n".join(overview()))
    rows = table()
    if a.topic not in rows:
        raise Refused(f"{a.topic} is no topic. There are: {', '.join(rows)}")
    row, given = rows[a.topic], [tuple(x.strip() for x in f.partition("=")[::2]) for f in a.field]
    if any(not k or not v for k, v in given):
        raise Refused("Write each field as name=value: --field \"target=...\"")
    named = a.name or field({"fields": given}, "name")
    if a.topic in NAMED and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", named) or named == "owner":
        raise Refused(f"A {a.topic} has a short name of small letters, digits and dashes: --name checkout")
    key = f"{a.topic}--{named}" if a.topic in NAMED else a.topic
    if a.owner_said:
        return owners_word(a, key, given)
    if callable(row.look) and not given and not a.not_needed:
        if row.who not in ("each", a.role):
            raise Refused(f"{row.who} looks at this: team.py ready {row.who} --topic {a.topic}")
        key = look(a.role, a.topic)
    elif row.look and not (a.not_needed and row.waive):
        raise Refused(f"The tool looks at this by itself: team.py ready {a.role} --topic {a.topic}" if callable(row.look) else f"{row.do}: with team.py note")
    else:
        if kind_of(a.role) != row.who and a.role not in (row.who, HUB):
            raise Refused(f"{row.who} takes care of this, or the coordinator")
        if a.not_needed and not row.waive:
            raise Refused(f"{a.topic} is never left out")
        old = stored(key)
        if old and old["by"] != a.role and a.role != HUB:
            raise Refused(f"{old['by']} wrote this one. It goes on with it, or the coordinator does")
        again = ("conflict", "settled")   # these grow; every other field is written anew when it is given
        kept = [f for f in old.get("fields", []) if f[0] in again or f[0] not in {k for k, _ in given}]
        new = [["name", named]] * (a.topic in NAMED) + [list(g) for g in given if g[0] != "name"]
        merged = [f for n, f in enumerate([list(f) for f in kept] + new) if f not in ([list(k) for k in kept] + new)[:n]]
        dump(f"ready/{key}.json", {"key": key, "topic": a.topic, "by": a.role, "fields": merged, "waived": a.not_needed or "", "time": now()})
    journal(a.role, "ready", topic=key)
    lacks, owner = lacks_of(key, row, a.role)
    print(f"READY {key}" if not lacks else f"OPEN {key}: " + "; ".join(lacks) + (f". The coordinator shows it to the owner: {shown(stored(key))}" if owner else ""))


def owners_word(a, key, given):
    if a.role != HUB:
        raise Refused("The coordinator records the owner's word")
    record = stored(key)
    if any(k == "accept" for k, _ in given):
        if a.topic != "access":
            raise Refused("accept= belongs to the topic access")
        known = {f for t in fields(stored(f"{key}--owner"), "accept") for f in t.split(",")} | {r.strip() for k, v in given for r in v.split(",")}
        dump(f"ready/{key}--owner.json", {"key": f"{key}--owner", "topic": a.topic, "by": HUB, "fields": [["accept", ",".join(sorted(known))]], "owner_said": a.owner_said, "content": "", "time": now()})
    else:
        lacks, only_word = lacks_of(key, table()[a.topic], HUB) if record else (["nothing is recorded that the owner could agree to"], False)
        lacks = [] if only_word or record and a.topic == "reviewer" else lacks
        lacks += options({"fields": record["fields"] + given}, key) if record and a.topic == "architecture" else []
        if lacks:
            raise Refused(f"The owner's word comes last. {key}: {'; '.join(lacks)}")
        dump(f"ready/{key}--owner.json", {"key": f"{key}--owner", "topic": a.topic, "by": HUB, "fields": [list(g) for g in given], "owner_said": a.owner_said, "content": content(record), "time": now()})
    journal(a.role, "ready", topic=key, owner_said=a.owner_said)
    print(f"Recorded for {key}: the owner said {quoted(a.owner_said)}.")


def overview():
    out = ["" if holds() else f"NOTE this list is shown and holds nothing. To let it hold: team.py setting {HUB} --key readiness.hold --value yes"]
    out += [f"GOAL {text}" for text in goal_problems()]
    rows = entries()
    for stage, what in STAGES.items():
        mine = [e for e in rows if e["stage"] == stage]
        out.append(f"BEFORE {what}: {sum(not e['lacks'] for e in mine)} of {len(mine)} ready")
        out += [f"  {'ok  ' if not e['lacks'] else 'OPEN'} {e['key']}" + (f" (left out: {e['waived']})" if e["waived"] else f" ({'the owner' if e['owner'] else e['who']}): {'; '.join(e['lacks'])}" if e["lacks"] else "") for e in mine]
    first = next((e for stage in STAGES for e in rows if e["stage"] == stage and e["lacks"]), None)
    return [x for x in out if x] + ([f"NEXT {first['key']}: {'the owner answers in the chat of the coordinator' if first['owner'] else first['who'] + ' takes care of it'}"] if first else ["NEXT nothing: everything is ready"])


def readiness_setting(names, value):
    """readiness.hold is yes or no; readiness.topics holds the project's own rows of the table."""
    if names[1:] == ["hold"] and value in ("yes", "no"):
        return
    rows = value if names[1:] == ["topics"] else {names[2]: value} if len(names) == 3 and names[1] == "topics" else None
    if not isinstance(rows, dict) or not all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", n) and n not in TABLE and "--" not in n and isinstance(r, dict) and r.get("stage") in STAGES
                                             and all(isinstance(r.get(k), str) and r[k].strip() for k in ("who", "do")) and r["who"] != "each" for n, r in rows.items()):
        raise Refused("readiness.hold is yes or no. A row of the project's own: --key readiness.topics.<name> --value '{\"stage\": \"plan|build|merge\", \"who\": \"<kind of role>\", "
                      "\"do\": \"<what it does>\", \"owner\": true}'")


GROUPS["readiness"] = (readiness_setting, lambda: [f"readiness.topics.{n} = {json.dumps(r, ensure_ascii=False)}" for n, r in (setting("readiness").get("topics") or {}).items()])
on("ready-stops", stops)
on("duties", duties)
on("ready-entries", lambda: entries() if holds() else [])
on("project-read", on_read)
on("calls", for_person)
