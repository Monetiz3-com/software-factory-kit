"""Missing provider accounting must end a bounded run before a second turn."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class CostTest(unittest.TestCase):
    def test_unmetered_turn_stops_runner(self):
        runner = Path(__file__).resolve().parents[1] / "software-factory-kit/team-state/run.sh"
        with tempfile.TemporaryDirectory() as folder:
            team = Path(folder)
            role = team / "builder-1"
            state = role / "state"
            state.mkdir(parents=True)
            (role / "code").mkdir()
            (state / ".role").write_text(role.name)
            (state / "team.py").write_text("import sys\nif sys.argv[1] == 'again': raise SystemExit(0)\nprint('DUE next task'); raise SystemExit(3)\n")
            agent = team / "agent"
            agent.write_text('#!/bin/sh\necho "{\\"type\\":\\"result\\"}"\n')
            agent.chmod(0o755)
            result = subprocess.run(["bash", runner, team, "2", "1"], env={**os.environ, "CLAUDE_CMD": str(agent)},
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
            self.assertIn("cost of turn 1 (builder-1) is unknown", result.stderr)
            self.assertNotIn("turn 2:", result.stdout)


if __name__ == "__main__":
    unittest.main()
