"""The records of the others, fetched and nothing else: team.py fetch. A refusal that may rest on a record nobody has fetched yet is asked once more on the records of now, and a
run that waited for its place hears of an order that came meanwhile. Nothing here writes a record; git takes the shared copy in only when nothing of this folder is in its way."""
import os
import subprocess
import sys

from team_core import ROOT, open_by_role

SHARED = "refs/remotes/origin/team-state"
BUILT = ("BOARD.md", "board.json", "DASHBOARD.html")   # what the tool builds anew: never in the way
NOT_AGAIN = ("check", "after-join", "replay", "unsaved", "landed", "turn", "turn-text", "publish", "fetch", "prove", "candidate")   # steps of a save, which fetches itself, and commands that run tests or write outside the state


def git(*args):
    from team_settings import LIMITS
    try:
        got = subprocess.run(["git", "-C", str(ROOT), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=LIMITS["LIMIT_FETCH"], env={**os.environ, "LC_ALL": "C", "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired) as why:
        return print(f"NOTE git {args[0]} gave no answer ({type(why).__name__})", file=sys.stderr)
    return got.stdout.decode("utf-8", "replace").strip() if got.returncode == 0 else None


def pull():
    """Take in what the others shared: "new" (records came in), "same" (this copy has them all), "stale" (records of this folder that are not shared are in the way) or "away" (no server answered)."""
    if git("remote", "get-url", "origin") is None or git("fetch", "-q", "origin", f"+refs/heads/team-state:{SHARED}") is None:
        return "away"
    if git("merge-base", "--is-ancestor", SHARED, "HEAD") is not None:
        return "same"
    for name in BUILT:
        if git("ls-files", "--error-unmatch", "--", name) is not None:
            git("checkout", "-q", "--", name)
    return "new" if git("merge", "-q", "--ff-only", SHARED) is not None else "stale"


def once_more(args, words):
    """After a refusal: when records of others came in that this copy did not hold, the same command is asked again on them, once. Returns a word for the refusal when they could not be taken in."""
    if os.environ.get("KIT_ASKED_AGAIN") or not (ROOT / ".role").exists() or args.command in NOT_AGAIN or not (ROOT / ".git").exists():
        return ""
    found = pull()
    if found == "new":
        from team_core import UNDO
        UNDO.back()
        sys.stdout.flush()
        print("FETCHED records of the others that this copy did not hold; the command is asked again on them.", file=sys.stderr, flush=True)
        os.execve(sys.executable, [sys.executable, "-B", sys.argv[0], *words], {**os.environ, "KIT_ASKED_AGAIN": "1"})
    return " (Records of others are on the server and not here, because yours are not shared yet: save first, then ask again.)" if found == "stale" else ""


def cmd_fetch(a):
    """Only fetch the records of the others. --orders: asked by checks.sh when a run has its place: the open orders for this role that came in since then, one line each, and exit 3."""
    had = {m["id"] for m in open_by_role().get(a.role, [])}
    found = pull()
    if a.orders is None:
        return print({"new": "FETCHED: the records of the others are here.", "same": "FETCHED: nothing new, this copy holds every shared record.",
                      "stale": f"NOT TAKEN IN: records of this folder are not shared yet, and the new ones of the others wait for them. Save: ../state/sync.sh {a.role} \"<task and step>\"",
                      "away": "NOT FETCHED: the shared copy cannot be reached. You read the last copy of this computer."}[found]) or int(found in ("stale", "away"))
    from team_core import read_time
    since = [m for m in open_by_role().get(a.role, []) if m["type"] in ("assign", "decision") and (m["id"] not in had or read_time(m["time"]) is not None and read_time(m["time"]).timestamp() >= a.orders - 60)]
    for m in since:
        print(f"ORDER {m['id']} from {m['from']}, task {m['task']}: {m['subject']}")
    if since:
        sys.exit(3)
