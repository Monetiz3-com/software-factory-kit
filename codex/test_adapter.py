"""Local regression checks for the Codex overlay. Run with python3 codex/test_adapter.py."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from install import HERE, install, restore
from unittest.mock import patch


class AdapterTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "sample project"
        shutil.copytree(HERE.parent / "software-factory-kit/dev", self.root)
        self.agents = self.root / "AGENTS.md"
        self.agents.write_text("# Project guidance\n")
        self.config = self.root / ".codex/hooks.json"
        self.config.parent.mkdir()
        self.existing = {"hooks": [{"type": "command", "command": "echo project"}]}
        self.config.write_text(json.dumps({"hooks": {"Stop": [self.existing]}}))

    def test_existing_project_and_repeat_install(self):
        install(self.root, "CLAUDE.md")
        before = self.config.read_bytes(), self.agents.read_bytes()
        install(self.root, "CLAUDE.md")
        self.assertEqual(before, (self.config.read_bytes(), self.agents.read_bytes()))
        self.assertIn(self.existing, json.loads(self.config.read_text())["hooks"]["Stop"])
        self.assertTrue(self.agents.read_text().startswith("# Project guidance\n"))
        self.assertTrue((self.root / ".agents/skills/task-loop/templates.md").is_file())
        self.assertIn('sandbox_mode = "read-only"', (self.root / ".codex/agents/spec-checker.toml").read_text())

    def test_project_additions_preserve_shared_planning_instructions(self):
        install(self.root, "CLAUDE.md")
        for role in ("coordinator", "product-manager"):
            skill = self.root / ".agents/skills" / role / "SKILL.md"
            shared, project = skill.read_text().split("## Project additions", 1)
            self.assertIn("## Planning and handoff", shared)
            self.assertEqual(project.strip(), "None yet.")

    def test_installed_coordinator_start_instructions_cover_both_hosts(self):
        install(self.root, "CLAUDE.md")
        start = (self.root / ".agents/skills/coordinator/START.md").read_text()
        self.assertIn('python3 .codex/start-role "$TEAM" --max-turns', start)
        self.assertIn("CODEX_MODEL", start)
        self.assertIn("../state/run.sh", start)
        self.assertNotIn("--model sonnet", start)

    def test_local_origin_default_branch_lock(self):
        from permissions import profile
        folder = self.root / "merger"
        state = folder / "state"
        state.mkdir(parents=True)
        (state / ".role").write_text("merger")
        (state / "config.json").write_text("{}")
        code = folder / "code"
        origin = self.root / "origin.git"
        subprocess.run(["git", "init", "-q", "-b", "dev", code], check=True)
        subprocess.run(["git", "init", "--bare", "-q", "-b", "dev", origin], check=True)
        subprocess.run(["git", "-C", code, "remote", "add", "origin", origin], check=True)
        result = profile(folder)
        self.assertIn(f'{json.dumps(str(origin / "HEAD.lock"))} = "write"', result)
        self.assertNotIn(f'{json.dumps(str(origin / "HEAD"))} = "write"', result)
        self.assertIn(f'{json.dumps(str(origin / "refs/heads/main.lock"))} = "deny"', result)

    def test_skill_collision_preserves_project(self):
        (self.root / ".agents/skills/builder").mkdir(parents=True)
        before = self.agents.read_bytes(), self.config.read_bytes()
        with self.assertRaises(ValueError):
            install(self.root, "CLAUDE.md")
        self.assertEqual(before, (self.agents.read_bytes(), self.config.read_bytes()))
        self.assertFalse((self.root / ".codex/factory-hook.py").exists())

    def test_upgrade_undo_preserves_unrelated_files(self):
        snapshot = Path(self.temp.name) / "snapshot"
        originals = self.config.read_bytes(), self.agents.read_bytes()
        install(self.root, "CLAUDE.md", snapshot)
        unrelated = self.root / ".codex/local-policy"
        unrelated.write_text("keep me")
        install(self.root, "CLAUDE.md", snapshot)
        restore(self.root, snapshot)
        self.assertEqual(originals, (self.config.read_bytes(), self.agents.read_bytes()))
        self.assertEqual(unrelated.read_text(), "keep me")
        self.assertFalse((self.root / ".agents/skills/infra").is_symlink())
        install(self.root, "CLAUDE.md")
        self.assertTrue((self.root / ".agents/skills/infra/SKILL.md").is_file())

    def test_resume_interrupted_install(self):
        import os
        replace = os.replace
        def interrupt(source, target):
            if target.name == "start-role":
                raise InterruptedError("simulated interruption")
            replace(source, target)
        with patch("install.os.replace", side_effect=interrupt), self.assertRaises(InterruptedError):
            install(self.root, "CLAUDE.md")
        install(self.root, "CLAUDE.md")
        install(self.root, "CLAUDE.md")
        self.assertEqual(len(json.loads(self.config.read_text())["hooks"]["Stop"]), 2)

    def test_role_and_checker_sources(self):
        import re
        install(self.root, "CLAUDE.md")
        for skill in (self.root / ".claude/skills").glob("*/SKILL.md"):
            self.assertEqual(skill.resolve(), (self.root / ".agents/skills" / skill.parent.name / "SKILL.md").resolve())
        for source in (self.root / ".claude/agents").glob("*.md"):
            config = (self.root / ".codex/agents" / (source.stem + ".toml")).read_text()
            instructions = re.search(r"^developer_instructions = (.*)$", config, re.M)
            self.assertEqual(json.loads(instructions[1]), source.read_text().split("---\n", 2)[2].strip())

    def test_patch_guard_checks_move_destination(self):
        install(self.root, "CLAUDE.md")
        guard = self.root / ".claude/hooks/guard.sh"
        guard.write_text(
            "python3 -c 'import json, sys; call=json.load(sys.stdin); path=call[\"tool_input\"][\"file_path\"]; assert call[\"tool_name\"] == \"Write\"; "
            "print(path); sys.exit(2 if path.startswith(\"private/\") else 0)'"
        )
        payload = {"tool_name": "apply_patch", "tool_input": {
            "command": "*** Update File: public.txt\n*** Move to: private/moved.txt\n"
        }}
        result = subprocess.run(
            [sys.executable, self.root / ".codex/factory-hook.py", "PreToolUse"],
            input=json.dumps(payload), text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout.splitlines(), ["public.txt", "private/moved.txt"])

    def test_shell_payload_and_stop_hold(self):
        install(self.root, "CLAUDE.md")
        hook = self.root / ".codex/factory-hook.py"
        scripts = self.root / ".claude/hooks"
        (scripts / "guard.sh").write_text('cat > captured.json\necho denied >&2\nexit 2\n')
        result = subprocess.run(["python3", hook, "PreToolUse"], text=True, capture_output=True,
                                input=json.dumps({"tool_input": {"cmd": "git status", "workdir": "src"}}))
        self.assertEqual(result.returncode, 2)
        self.assertIn("denied", result.stderr)
        payload = json.loads((self.root / "captured.json").read_text())
        self.assertEqual(payload["tool_input"]["command"], "git status")
        self.assertEqual(Path(payload["cwd"]), self.root.resolve() / "src")
        (scripts / "stop-check.sh").write_text('echo "unsaved records" >&2\nexit 2\n')
        result = subprocess.run(["python3", hook, "Stop"], text=True, capture_output=True, input="{}")
        self.assertEqual((result.returncode, result.stderr.strip()), (2, "unsaved records"))


if __name__ == "__main__":
    unittest.main()
