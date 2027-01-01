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

    def role(self, name, **settings):
        """A role's folder on a local bare origin whose HEAD is the development branch."""
        base = Path(self.temp.name).resolve()
        folder, origin = base / name, base / "origin.git"
        git = lambda *words: subprocess.run(["git", *words], check=True, capture_output=True)
        git("init", "--bare", "-q", "-b", "dev", origin)
        git("init", "-q", "-b", "dev", folder / "code")
        here = ["-C", folder / "code", "-c", "user.name=F", "-c", "user.email=noreply@example.com", "-c", "commit.gpgsign=false"]
        git(*here, "commit", "-q", "--allow-empty", "-m", "first")
        git(*here, "remote", "add", "origin", origin)
        git(*here, "push", "-q", "origin", "dev", "dev:main")
        git(*here, "worktree", "add", "-q", "-b", "team-state", "../state")
        (folder / "state/.role").write_text(name)
        (folder / "state/config.json").write_text(json.dumps(settings))
        return folder, origin

    def rules(self, folder, *private):
        from permissions import profile
        with patch.dict("os.environ", KIT_GATE_DIR=str(folder.parent / "gate"), CODEX_HOME=str(folder.parent / "home")):
            text = profile(folder, private)
        return dict(line.split(" = ") for line in text.splitlines() if line.startswith('"'))

    def test_profile_opens_folders_and_closes_files(self):
        folder, origin = self.role("builder-1", roles={"builder-1": {}, "merger": {}}, private=["/secret/place"])
        rules = self.rules(folder, "/other/place")
        at = lambda *path: rules.get(json.dumps(str(Path(*path))))
        for open_one in (folder / "state", folder / "copies", folder / "tmp", folder / "code/.git", folder / "code/.git/worktrees/state", origin / "objects", origin / "refs/heads"):
            self.assertEqual(at(open_one), '"write"')
            self.assertTrue(open_one.is_dir(), f"{open_one}: the sandbox of Linux opens only a folder that exists")
        for closed in (folder / "code/.git/config", folder / "code/.git/hooks", folder / "code/.claude/hooks", origin / "refs/heads/main"):
            self.assertEqual(at(closed), '"read"')
        for private in ("/secret/place", "/other/place", folder.parent / "home/auth.json", folder.parent / "home/sessions"):
            self.assertEqual(at(private), '"deny"')
        self.assertIsNone(at(origin))

    def test_profile_of_who_joins(self):
        """Git locks HEAD beside the branch it points at: the one role that moves the development branch gets the folder, and not its settings or hooks."""
        for name, roles in (("merger", {"merger": {}}), ("coordinator", {"builder-1": {}})):
            folder, origin = self.role(name, roles=roles)
            rules = self.rules(folder)
            self.assertEqual(rules[json.dumps(str(origin))], '"write"')
            for closed in ("config", "HEAD", "hooks", "refs/heads/main"):
                self.assertEqual(rules[json.dumps(str(origin / closed))], '"read"')
            shutil.rmtree(origin)

    def test_profile_reads_the_shared_settings(self):
        """The folder of a role may be behind: who joins is read from the origin."""
        folder, origin = self.role("coordinator", roles={"merger": {}})
        here = ["git", "-C", folder / "state", "-c", "user.name=F", "-c", "user.email=noreply@example.com", "-c", "commit.gpgsign=false"]
        for words in (["add", "config.json"], ["commit", "-qm", "roles"], ["push", "-q", "origin", "team-state"]):
            subprocess.run([*here, *words], check=True, capture_output=True)
        (folder / "state/config.json").write_text("{}")
        self.assertNotIn(json.dumps(str(origin)), self.rules(folder))

    def test_packed_main_gets_its_own_file(self):
        folder, origin = self.role("builder-1")
        was = subprocess.check_output(["git", "-C", origin, "rev-parse", "main"], text=True)
        subprocess.run(["git", "-C", origin, "pack-refs", "--all"], check=True)
        self.assertFalse((origin / "refs/heads/main").exists())
        self.rules(folder)
        self.assertEqual((origin / "refs/heads/main").read_text(), was)
        self.assertEqual(subprocess.check_output(["git", "-C", origin, "rev-parse", "main"], text=True), was)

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
