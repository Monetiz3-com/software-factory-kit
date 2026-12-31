"""Regression checks for ordered file sharing, current PASS and project planning."""
import json
import shutil
import sys
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import team
import team_carry
import team_check
import team_core
import team_project
import team_shared


class DependencyTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "tasks").mkdir()
        self.cards = {n: {"task": n, "status": "Specified", "holds": ["lib/a.py"], "needs": []}
                      for n in ["01", "02", "03"]}
        for c in self.cards.values():
            self.save(c)
        for mock in (patch.object(team_shared, "ROOT", self.root), patch("team_settings.settings", return_value={})):
            mock.start()
            self.addCleanup(mock.stop)

    def save(self, card):
        (self.root / "tasks" / (card["task"] + ".json")).write_text(json.dumps(card))

    def share(self, upper, lower, role="coordinator"):
        team_shared.record(self.cards[upper], role, [(lower, "lib/a.py", "Change separate functions")])
        self.save(self.cards[upper])

    def test_approved_contract_ignores_verdict_but_detects_requirement_edits(self):
        point = {"id": "A1", "text": "Save the record", "expect": "Readable after restart"}
        lists = [{"task": "01", "criteria": [point]}]
        before = team_project.approved_plan(self.cards.values(), lists)
        point.update(passes=True, evidence="Observed")
        self.assertEqual(before, team_project.approved_plan(self.cards.values(), lists))
        self.cards["01"]["person_step"] = "permission: Q1"
        self.assertNotEqual(before, team_project.approved_plan(self.cards.values(), lists))
        del self.cards["01"]["person_step"]
        point["expect"] = "Readable before restart only"
        self.assertNotEqual(before, team_project.approved_plan(self.cards.values(), lists))

    def test_bulk_index_checks_source_on_the_next_run(self):
        for name in ("team_core.py", "team_kept.py", "team_undo.py"):
            shutil.copy(Path(__file__).with_name(name), self.root)
        code = """from team_core import dump
import os
for n in range(45):
    path = f'notes/{n}.json'
    dump(path, {'id': str(n), 'text': 'before'})
    os.utime(path, (1, 1))
"""
        subprocess.run([sys.executable, "-c", code], cwd=self.root, check=True)
        self.assertTrue((self.root / ".kept/notes").is_file())
        note = self.root / "notes/2.json"
        note.write_text('{"id":"2","text":"after"}')
        read = [sys.executable, "-c", "from team_core import ROOT, load; print(load(ROOT/'notes/2.json')['text'])"]
        self.assertEqual(subprocess.check_output(read, cwd=self.root, text=True).strip(), "after")
        note.write_text("incomplete")
        broken = subprocess.run(read, cwd=self.root, capture_output=True, text=True)
        self.assertNotEqual(broken.returncode, 0)
        self.assertIn("cannot be read", broken.stderr)

    def test_exact_pair_only(self):
        a, b, c = self.cards.values()
        self.assertTrue(team_check.clash(a, b))
        self.share("02", "01")
        self.assertFalse(team_check.clash(a, b))
        self.assertTrue(team_check.clash(a, c))
        b["holds"].append("lib")
        self.assertTrue(team_check.clash(a, b))

    def test_order_and_role(self):
        with self.assertRaises(team_core.Refused):
            self.share("02", "01", "builder-1")
        self.share("02", "01")
        self.share("03", "02")
        with self.assertRaises(team_core.Refused):
            self.share("01", "03")

    def test_shared_file_requires_landed_ancestor(self):
        self.share("02", "01")
        card = self.cards["02"]
        def git(*args):
            return subprocess.check_output(["git", "-C", self.root, *args], text=True).strip()
        git("init", "-qb", "dev")
        git("-c", "user.name=Fixture", "-c", "user.email=t@example.com", "commit", "--allow-empty", "-qm", "base")
        base = git("rev-parse", "HEAD")
        git("-c", "user.name=Fixture", "-c", "user.email=t@example.com", "commit", "--allow-empty", "-qm", "lower")
        lower = git("rev-parse", "HEAD")
        with patch.object(team_carry, "records", return_value=[]), patch.object(team_carry, "early", return_value=[]):
            with patch("team_gate.landed", return_value=None):
                self.assertEqual(team_carry.unjudged(card, str(self.root), base, base)[0], team_carry.WAIT)
            with patch("team_gate.landed", return_value={"commit": lower}), patch.object(team_carry, "who_names", return_value=set()):
                self.assertEqual(team_carry.unjudged(card, str(self.root), base, base)[0], team_carry.BACK)
                self.assertEqual(team_carry.unjudged(card, str(self.root), lower, base), ("", ""))

    def test_pass_mode_requires_current_verdict(self):
        card = {"task": "01", "status": "In review", "step": "5 Independently verify"}
        with patch.object(team_check, "settings", return_value={"work": {"needs_from": "pass"}}):
            with patch.object(team_check, "emit", return_value=[set()]):
                self.assertFalse(team_check.in_review(card))
            with patch.object(team_check, "emit", return_value=[{"abcd123"}]):
                self.assertTrue(team_check.in_review(card))
                self.assertFalse(team_check.in_review(dict(card, status="Cancelled")))

    def test_plan_snapshot_tracks_scope(self):
        old = team_project.plan_version(self.cards.values())
        self.cards["01"].update(held_by="builder-1", status="In progress")
        self.assertEqual(old, team_project.plan_version(reversed(self.cards.values())))
        self.cards["01"]["goal"] = "A revised requirement"
        self.assertNotEqual(old, team_project.plan_version(self.cards.values()))


if __name__ == "__main__":
    unittest.main()
