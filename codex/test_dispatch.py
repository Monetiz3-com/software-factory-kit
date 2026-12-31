"""Exercise the installed launcher with real Git worktrees and a recorded provider invocation."""
import contextlib
import fcntl
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

RUN = runpy.run_path(str(Path(__file__).with_name("start-role")))
launch = RUN["launch"]


class DispatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.role = base / "builder-1"
        self.code = self.role / "code"
        self.state = self.role / "state"
        self.code.mkdir(parents=True)
        def git(*args):
            subprocess.run(["git", *args], cwd=self.code, check=True, capture_output=True)
        git("init", "-q", "-b", "dev")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "noreply@example.com")
        git("commit", "--allow-empty", "-qm", "dev")
        git("worktree", "add", "-qb", "team-state", "../state")
        (self.state / ".role").write_text("builder-1")
        (self.state / "config.json").write_text(json.dumps({"roles": {"builder-1": {"model": "fixture"}}}))
        (self.state / "team.py").write_text(
            "import sys\nfrom pathlib import Path\nif sys.argv[1]=='role-kind': print('builder')\n"
            "else:\n code, text=Path('../state/due').read_text().split(' ',1); print(text); sys.exit(int(code))\n")
        self.due = self.state / "due"
        self.due.write_text("3 DUE message first")
        git("-C", "../state", "add", "-A")
        git("-C", "../state", "commit", "-qm", "role")
        git("clone", "-q", "--bare", ".", str(base / "remote"))
        git("remote", "add", "origin", str(base / "remote"))
        (self.code / ".codex").mkdir()
        (self.code / ".codex/hooks.json").write_text("{}")
        for name in ("task-loop", "builder"):
            path = self.code / ".agents/skills" / name
            path.mkdir(parents=True)
            (path / "SKILL.md").touch()
        self.calls = []
        original = subprocess.run
        def run(cmd, **kwargs):
            if cmd[0] == "codex":
                self.calls.append(cmd)
                if self.fail:
                    raise subprocess.CalledProcessError(1, cmd)
                return subprocess.CompletedProcess(cmd, 0)
            return original(cmd, **kwargs)
        self.fail = False
        for mock in (patch.dict(launch.__globals__, inspect=lambda code: None), patch.object(subprocess, "run", run)):
            mock.start()
            self.addCleanup(mock.stop)

    def test_duplicate_and_new_wake(self):
        self.assertTrue(launch(self.role, due=True))
        self.assertFalse(launch(self.role, due=True))
        self.due.write_text("3 DUE message second")
        self.assertTrue(launch(self.role, due=True))
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[0][self.calls[0].index("--model") + 1], "fixture")

    def test_no_work_pause_concurrent_and_failed_turn(self):
        for line in ("0 No work", "0 PAUSED by the owner"):
            self.due.write_text(line)
            self.assertFalse(launch(self.role, due=True))
        self.due.write_text("3 DUE message first")
        with (self.role / ".codex-turn.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertFalse(launch(self.role, due=True))
        self.fail = True
        with self.assertRaises(subprocess.CalledProcessError):
            launch(self.role, due=True)
        self.fail = False
        self.assertTrue(launch(self.role, due=True))
        self.assertEqual(len(self.calls), 2)

    def test_budget_refused(self):
        stderr = io.StringIO()
        with patch.object(sys, "argv", ["start-role", str(self.role), "--max-usd", "3"]), contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit):
            RUN["main"]()
        self.assertIn("Cost is unknown", stderr.getvalue())
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
