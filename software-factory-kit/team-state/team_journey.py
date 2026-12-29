"""The journeys of a project: what a user does from one end to the other, each with the files that can break it and the command that walks
it (setting checks.journeys). Which ones a joined commit needs is read from the files it changes, not from anybody's memory: the candidate
names them, and a merge record is not complete before each has a recorded pass on that very commit (team_owed)."""
from team_core import quoted
from team_checks import checks_of
from team_land import same
from team_settings import matches, setting

COMMAND = "journey "   # the command of such a run in the records: journey <name>
HOW = ("team.py setting coordinator --key checks.journeys --value '{\"<name>\": {\"paths\": [\"<files that can break it>\"], \"run\": \"<command that walks it>\"}}'")


def table():
    return setting("checks").get("journeys") or {}


def touched(files):
    """[(name, the command that walks it)] of every journey that one of these files can break; of every journey, when nobody can tell which files changed (None)."""
    return [(name, one["run"]) for name, one in sorted(table().items()) if files is None or any(matches(f, p) for f in files for p in one["paths"])]


def left(files, at, tasks):
    """Those of them that have no recorded pass on this commit yet."""
    if not table():
        return []
    runs = {(r.get("command"), r["commit"]) for t in tasks for r in checks_of(t) if r["result"] == "pass"}
    return [(name, run) for name, run in touched(files) if not any(command == COMMAND + name and same(commit, at) for command, commit in runs)]


def record_of(role, name, at, tasks):
    return f"team.py checked {role} {','.join(tasks)} --commit {at} --result pass --command {quoted(COMMAND + name)} --minutes <N> --run \"commit={at}\""


def doctor_lines(out):
    """No journey is named: nobody walks the product from one end to the other after a join, and the tool cannot know which way is one."""
    if not table():
        out("NOTE", f"no journey of a user is named (checks.journeys), so no join asks for a walk through the product. The coordinator names each with the files that can break it: {HOW}")
