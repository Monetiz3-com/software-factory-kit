"""The code host as the checks see it, behind one small interface. A host is a class with these methods; HOSTS names it by the word of the setting checks.ci.host, and nothing
else in the kit knows which one it is. Each asks with the sign-in that is on the computer already: no key is read, kept or printed here.
  signed_in()                 "" when the sign-in works, else why not
  start(workflow, branch, inputs)   start this workflow on this branch
  runs(workflow)              the newest runs of it: [{"id", "branch", "commit", "state", "result", "url"}]; state: queued | running | ended
  look(run)                   one run, the same fields
  jobs(run)                   its jobs: [{"id", "name", "state", "result", "machine", "labels", "seconds", "red"}]; red: the steps that failed
  log(job)                    what the job printed, or ""
  stop(run)                   end a run that this kit started
  by_hand(workflow)           True, False, or None when nobody can tell: may it be started by hand?
  machines()                  the labels of the machines that are known, or None when this sign-in may not read them
result: pass | fail | cancelled | timeout | other. A question that got no answer raises NoAnswer; nothing is guessed."""
import base64
import json
import subprocess
from datetime import datetime

from team_short import shorten


class NoAnswer(Exception):
    pass


def seconds(start, end):
    try:
        read = lambda text: datetime.fromisoformat(text.replace("Z", "+00:00"))
        return max(0, int((read(end) - read(start)).total_seconds()))
    except (AttributeError, ValueError) as why:   # a job that never began has no times
        return len(str(why)) * 0


class GitHub:
    """GitHub Actions, asked by its own program gh."""
    RESULT = {"success": "pass", "failure": "fail", "cancelled": "cancelled", "timed_out": "timeout", "skipped": "skipped", "neutral": "pass"}

    def __init__(self, repository):
        self.at = f"repos/{repository}"

    def ask(self, path, *more, given=None, plain=False):
        return self.query(f"{self.at}{path}", *more, given=given, plain=plain)

    def login(self):
        return self.query("user").get("login")

    def query(self, endpoint, *more, given=None, plain=False):
        try:
            got = subprocess.run(["gh", "api", endpoint, *more], input=given, stdin=None if given is not None else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        except FileNotFoundError:
            raise NoAnswer("the program gh is not on this computer")
        except subprocess.TimeoutExpired:
            raise NoAnswer("the code host gave no answer in 60 seconds")
        text = got.stdout.decode("utf-8", "replace")
        if got.returncode:
            raise NoAnswer(" ".join(got.stderr.decode("utf-8", "replace").split())[-300:] or f"gh ended with exit code {got.returncode}")
        try:
            return text if plain else json.loads(text) if text.strip() else {}
        except ValueError:
            raise NoAnswer("the code host answered with something that is no record")

    def signed_in(self):
        try:
            return "" if self.ask("").get("full_name") else "the code host does not know the repository"
        except NoAnswer as why:
            return str(why)

    def start(self, workflow, branch, inputs):
        self.ask(f"/actions/workflows/{workflow}/dispatches", "-X", "POST", "--input", "-", given=json.dumps({"ref": branch, "inputs": inputs}).encode())

    def one(self, r):
        return {"id": str(r["id"]), "branch": r.get("head_branch") or "", "commit": r.get("head_sha") or "", "url": r.get("html_url") or "", "result": self.RESULT.get(r.get("conclusion"), "other") if r.get("conclusion") else "",
                "state": "ended" if r.get("status") == "completed" else "running" if r.get("status") == "in_progress" else "queued"}

    def runs(self, workflow):
        return [self.one(r) for r in self.ask(f"/actions/workflows/{workflow}/runs?per_page=50").get("workflow_runs", [])]

    def look(self, run):
        return self.one(self.ask(f"/actions/runs/{run}"))

    def jobs(self, run):
        out, page = [], 1
        while True:
            found = self.ask(f"/actions/runs/{run}/jobs?per_page=100&page={page}").get("jobs", [])
            for j in found:
                one = self.one({**j, "id": j["id"]})
                out.append({"id": str(j["id"]), "name": j.get("name") or "a job without a name", "state": one["state"], "result": one["result"], "machine": j.get("runner_name") or "", "labels": j.get("labels") or [],
                            "seconds": seconds(j.get("started_at"), j.get("completed_at")), "red": [s.get("name") or "" for s in j.get("steps") or [] if s.get("conclusion") == "failure"]})
            if len(found) < 100:
                return out
            page += 1

    def log(self, job):
        try:
            return self.ask(f"/actions/jobs/{job}/logs", plain=True)
        except NoAnswer as why:
            return f"(its log could not be read: {why})"

    def stop(self, run):
        self.ask(f"/actions/runs/{run}/cancel", "-X", "POST")

    def by_hand(self, workflow):
        try:
            text = base64.b64decode(self.ask(f"/contents/.github/workflows/{workflow}").get("content", "")).decode("utf-8", "replace")   # as the default branch holds it: only there it can be started
        except NoAnswer as why:
            return False if "404" in str(why) else None
        return "workflow_dispatch" in text

    def machines(self):
        try:
            return sorted({label["name"] for m in self.ask("/actions/runners?per_page=100").get("runners", []) for label in m.get("labels", [])})
        except NoAnswer as why:
            return print(f"NOTE the machines of the code host cannot be listed with this sign-in ({shorten(str(why), 120)})")


HOSTS = {"github": GitHub}
