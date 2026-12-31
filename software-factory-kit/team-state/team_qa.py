"""The test of the whole product: when one is owed, and its record. It names a commit that is there, what was run and what was not; the merge into the main branch asks for it."""
from team_core import ROOT, Refused, dump, finished, journal, load, new_id, now, over, records
from team_land import git, repository
from team_settings import setting, settings


def qa_records():
    return sorted((load(p) for p in (ROOT / "qa").glob("*.json")), key=lambda r: r["time"]) if (ROOT / "qa").exists() else []


def qa_owed(cards, agents):
    """Why a test of the whole product is owed now, or None. Only when a role named qa exists."""
    cfg = settings()
    every = setting("qa_every")
    if not every or not any(s["role"] == "qa" for s in agents) and "qa" not in cfg.get("roles", {}):
        return None
    runs = qa_records()
    done = sorted(c["task"] for c in cards if finished(c))
    covered = set(runs[-1]["tasks"]) if runs else set()
    fresh = [t for t in done if t not in covered]
    if runs and runs[-1]["result"] == "fail" and not fresh:
        return None   # the defects are with the coordinator as messages; nothing new to test
    if len(fresh) >= every or (done and all(over(c) for c in cards) and fresh):
        return f"{len(fresh)} tasks are done since the last test of the whole product ({fresh[:8]}). Send qa an assign to test the development branch"
    return None


def cmd_qa(a):
    """The qa role records one test of the whole product on one commit: what was run, what was not, and the result."""
    if a.role != "qa":
        raise Refused("Only the role qa records a test of the whole product")
    if a.result == "pass" and a.defects:
        raise Refused("A pass has no open defects. Record fail, or leave --defects out")
    root = repository(None)
    if root and git(root, "rev-parse", "--verify", "-q", a.commit + "^{commit}") is None:
        raise Refused(f"Nothing is there to test: the code folder holds no commit {a.commit}. Fetch it (git fetch origin), and name the commit you ran")
    if a.result == "fail" and not a.defects:
        raise Refused("A fail names its defects: --defects \"<what fails, how to see it>; ...\"")
    done = sorted(c["task"] for c in records("card") if finished(c))
    record = {"id": new_id(a.role), "time": now(), "commit": a.commit, "result": a.result, "ran": a.ran, "not_run": a.not_run or "",
              "defects": [d.strip() for d in (a.defects or "").split(";") if d.strip()], "tasks": done}
    dump(f"qa/{record['id']}.json", record)
    journal(a.role, "qa", commit=a.commit, result=a.result)
    print(f"Test of the whole product recorded: {a.result} on {a.commit}, covering {len(done)} done tasks."
          + (" Send the coordinator a blocker that lists the defects; it makes a fix task for each." if a.result == "fail" else ""))
