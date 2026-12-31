"""Questions about the product, answered from its code by the investigator. Whoever does not know asks here (asked/), the investigator reads the code once and answers with the files and the commit it stands on (known/), and
the one who asked reads it. So nobody reads the same code twice and nobody answers from memory. When one of the files changed since, the answer says so; an answer that turned out wrong is asked again by naming it. An
answer without a source is refused. In a team without an investigator whoever read the code keeps the answer."""
from team_core import HUB, ROOT, Refused, dump, journal, load, now, on, there
from team_inbox import put_ack
from team_land import git, repository
from team_roles import kind_of
from team_settings import settings
from team_short import shorten


def investigators():
    return sorted(r for r in settings().get("roles") or {} if kind_of(r) == "investigator")


def kept(folder):
    return sorted((load(p) for p in (ROOT / folder).glob("*.json")), key=lambda r: (r["time"], r["id"])) if (ROOT / folder).is_dir() else []


def tip(root):
    return git(root, "rev-parse", "-q", "--verify", "HEAD^{commit}")


def moved(record, root):
    """The files of an answer that changed since it was given."""
    return [f for f in record["sources"] if git(root, "diff", "--quiet", record["commit"], tip(root), "--", f) is None] if root and git(root, "cat-file", "-e", record["commit"]) is not None else []


def sources_of(root, commit, typed):
    """The files an answer stands on, each of them in that commit."""
    files = [s.strip() for s in (typed or "").split(",") if s.strip()]
    lost = [s for s in files if git(root, "cat-file", "-e", f"{commit}:{s}") is None]
    if lost or not files:
        raise Refused(f"{', '.join(lost)} is no file of commit {commit[:12]}, so nothing stands on it" if lost else "Say on which files of the code this stands: --sources <file>,<file>")
    return files


def waiting():
    """The questions without an answer."""
    done = {r.get("asked") for r in kept("known")}
    return [q for q in kept("asked") if q["id"] not in done]


def cmd_known(a):
    """Find an answer (words), ask one (--question), answer one (--answer with --question or --to), or say that yours was read (--read)."""
    if a.read:
        if not a.role or not there(f"known/{a.read}.json"):
            raise Refused(f"Name yourself and a recorded answer: team.py known <role> --read <id>")
        return put_ack(a.read, a.role, "read") or print(f"{a.read} is read.")
    if a.answer:
        return answer(a)
    if a.question:
        return ask(a)
    root, words = repository(None), [w.lower() for w in a.words or []]
    wrong = {q["wrong"]: q["by"] for q in kept("asked") if q.get("wrong")}
    found = [r for r in kept("known") if all(w in f"{r['id']} {r['question']} {r['answer']}".lower() for w in words)]
    for r in found:
        old = moved(r, root)
        print(f"{r['id']} {r['question']}\n   {r['answer']}\n   read at {r['commit'][:12]} in {', '.join(r['sources'])}; {r['sure']}" + (f". OLD: {', '.join(old)} changed since: ask again" if old else "")
              + (f". SAID TO BE WRONG by {wrong[r['id']]}" if r["id"] in wrong else ""))
    return print(f"{len(found)} answers." + ("" if found else " Ask it: team.py known <role> --question \"...\""))


def ask(a):
    if not a.role:
        raise Refused("Say who asks: team.py known <role> --question \"...\"")
    if a.wrong and not there(f"known/{a.wrong}.json"):
        raise Refused(f"There is no answer {a.wrong}")
    if not investigators():
        raise Refused(f"This team has no investigator. Read the code and keep what you find for the others: --answer \"...\" --sources <file>,<file> --sure certain|likely|unsure; or the coordinator adds the role: team.py role {HUB} --name investigator --model <model>")
    if kind_of(a.role) == "investigator":
        raise Refused("An investigator answers: read the code, then --question \"...\" --answer \"...\" --sources ... --sure ...")
    name = f"A{1 + sum(q['by'] == a.role for q in kept('asked'))}-{a.role}"
    dump(f"asked/{name}.json", {"id": name, "question": a.question, "by": a.role, "wrong": a.wrong or "", "time": now()})
    journal(a.role, "asked", id=name)
    print(f"Asked as {name}. {investigators()[0]} answers from the code; the answer comes back to you as a duty.")


def answer(a):
    root, question = repository(None), next((q for q in kept("asked") if q["id"] == a.to), None)
    if a.to and not question or a.to and a.to not in {q["id"] for q in waiting()}:
        raise Refused(f"{a.to} is no question that waits for an answer")
    if not a.role or not (question or a.question) or not a.sure:
        raise Refused("An answer is kept with its role, --question or --to <id>, --answer, --sources <files of the code> and --sure certain|likely|unsure")
    if investigators() and kind_of(a.role) != "investigator":
        raise Refused(f"{investigators()[0]} answers from the code here: ask with team.py known {a.role} --question \"...\"")
    commit = git(root, "rev-parse", "-q", "--verify", (a.commit or "HEAD") + "^{commit}") if root else None
    if not commit:
        raise Refused("An answer names a commit of the code: run this in the code folder, or give --commit")
    name = f"K{1 + sum(r['by'] == a.role for r in kept('known'))}-{a.role}"
    dump(f"known/{name}.json", {"id": name, "question": question["question"] if question else a.question, "answer": a.answer, "sources": sources_of(root, commit, a.sources), "commit": commit, "sure": a.sure, "by": a.role, "asked": a.to or "", "time": now()})
    journal(a.role, "known", id=name)
    print(f"Kept as {name}: {shorten(question['question'] if question else a.question, 160)}")


def duties(role):
    team, asks = investigators(), {q["id"]: q for q in kept("asked")}
    out = [f"question {q['id']} of {q['by']}: {shorten(q['question'], 300)}" + (f" (your answer {q['wrong']} is said to be wrong)" if q["wrong"] else "") + f". Read the code, then: team.py known {role} --to {q['id']} --answer \"...\" --sources <file>,<file> --sure certain|likely|unsure"
           for q in waiting()] if team[:1] == [role] else []
    return out + [f"answer {r['id']} to your question: {shorten(r['answer'], 300)} ({', '.join(r['sources'])}; {r['sure']}). Then: team.py known {role} --read {r['id']}; when it is wrong: --question \"<what differs>\" --wrong {r['id']}"
                  for r in kept("known") if asks.get(r.get("asked"), {}).get("by") == role and not there(f"acks/{r['id']}--{role}.json")]


def in_hand():
    return [(f"question {q['id']} of {q['by']}", (investigators() or [HUB])[0], "an answer with its files") for q in waiting()]


on("duties", duties)
on("in-hand", in_hand)
