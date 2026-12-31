"""Project onboarding must report observable permissions and unreadable host rules honestly."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
import unittest

from team_access import inspect, review_matches, role_access
from team_host import NoAnswer


class RoleAccessTest(unittest.TestCase):
    def test_effective_protection_and_classic_admin_exemption(self):
        class Fixture:
            def ask(self, path):
                if path == "/branches/main":
                    return {"protected": False}
                if path == "/branches/dev":
                    return {"protected": True}
                if path.endswith("/protection"):
                    return {"required_pull_request_reviews": {"required_approving_review_count": 2},
                            "enforce_admins": {"enabled": False}}
                if path.startswith("/rules/"):
                    return []
                return {}
        result = io.StringIO()
        with contextlib.redirect_stdout(result):
            inspect(Fixture(), [("main", 1), ("dev", 1)])
        self.assertIn("main: the host reports this branch is unprotected", result.getvalue())
        self.assertIn("required approvals=2, applies to administrators=False", result.getvalue())

    def test_host_approval_uses_actual_author_current_head_and_latest_review(self):
        from unittest.mock import Mock
        host = Mock()
        head = "abcdef123456"
        pr = {"head": {"sha": head}, "user": {"login": "author"}}
        approved = {"id": 1, "state": "APPROVED", "user": {"login": "Reviewer"}, "commit_id": head}
        for author, commit, reviews, expected in (
                ("AUTHOR", head[:7], [[approved]], True),
                ("someone", head, [], False),
                ("author", "different", [], False),
                ("author", head, [[approved], [{**approved, "id": 2, "state": "DISMISSED"}]], False),
                ("author", head, [[{**approved, "commit_id": "old"}]], False)):
            with self.subTest(author=author, commit=commit, reviews=reviews):
                host.ask.side_effect = [pr, reviews]
                self.assertEqual(review_matches(host, 1, author, "reviewer", commit), expected)

    def test_login_must_match_registered_role(self):
        cfg = {"host": "github", "accounts": {"reviewers": ["Independent"]}}
        for login, mismatch in (("independent", False), ("author", True), (None, True)):
            with self.subTest(login=login), patch("team_access.GitHub") as host, patch("team_access.inspect"), contextlib.redirect_stdout(io.StringIO()) as out:
                host.return_value.login.return_value = login
                role_access(cfg, "git@github.com:example/project.git", "reviewer")
                self.assertEqual("not confirmed" in out.getvalue(), mismatch)

    def test_shared_owner_register_and_forecasts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copy(Path(__file__).with_name("limits.sh"), root)
            for module in Path(__file__).resolve().parent.glob("team*.py"):
                shutil.copy(module, root)
            (root / "config.json").write_text(json.dumps({"host": "local", "roles": {"product-manager": {}}}))

            def run(*args, check=True):
                result = subprocess.run([sys.executable, root / "team.py", *args], cwd=root, capture_output=True, text=True)
                if check:
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result
            (root / "VERSION").write_text("3.5\n")
            policy = json.loads(run("preflight", "coordinator", "--policy").stdout)
            self.assertEqual(policy["kit_version"], "3.5")
            self.assertEqual({branch: rule["required_approvals"] for branch, rule in policy["branches"].items()},
                             {"main": 1, "dev": 1, "team-state": 0})
            before = run("project", "coordinator", "--readiness").stdout
            self.assertIn("PLANNING first-use", before)
            self.assertIn("Owner plan approval: pending", before)
            early = run("project", "coordinator", "--plan-agreed", "Proceed", check=False)
            self.assertIn("first confirm the goal", early.stderr)
            same = run("project", "coordinator", "--host", "github", "--builders", "Author", "--reviewers", "AUTHOR")
            self.assertIn("both builder and reviewer", same.stdout)
            run("project", "coordinator", "--host", "local")
            config_path = root / "config.json"
            prior = json.loads(config_path.read_text())
            prior["project"].update(goal="First goal", understanding="First scope", agreed="Approved", plan_agreed="Build")
            config_path.write_text(json.dumps(prior))
            run("project", "coordinator", "--goal", "Revised goal", "--understanding", "Revised scope", "--agreed", "Yes")
            self.assertFalse(json.loads(config_path.read_text())["project"]["plan_agreed"])
            run("owner", "coordinator", "--ask", "Choose delivery order?", "--recommend", "Small first",
                "--default", "Continue planning", "--holds", "none")
            question = next((root / "owner").glob("*.json")).stem
            args = ("owner", "coordinator", "--answer", question, "--text", "Planner chooses", "--delegate-to")
            self.assertNotEqual(run(*args, "unknown-role", check=False).returncode, 0)
            run(*args, "product-manager")
            for kind, value in (("first-use", "Two weeks"), ("full-release", "Five weeks"),
                                ("shared-allowance", "Shared across projects"), ("design-review", "Reviewed prototype"),
                                ("architecture", "Local first. Hosted processing needs a separate approval."),
                                ("environment", "Synthetic data only during development.")):
                run("note", "product-manager", "--kind", kind, "--text", value, "--ref", "artifact=prototype.html")
            revised = run("project", "coordinator", "--readiness").stdout
            self.assertNotIn("PLANNING first-use", revised)
            self.assertNotIn("PLANNING architecture", revised)
            self.assertIn("PLANNING estimate", revised)
            run("board")
            html = (root / "DASHBOARD.html").read_text()
            for value in ("Two weeks", "Five weeks", "Shared across projects", "artifact=prototype.html",
                          "Owner decision register", "Delegated to product-manager", "Planner chooses",
                          "Local first. Hosted processing needs a separate approval.", "Synthetic data only during development."):
                self.assertIn(value, html)

    def test_optional_owner_gate_is_specific_to_artifact_and_positive_permission(self):
        from team_core import Refused
        from team_owner import person_waits
        card = {"task": "design", "status": "Specified", "person_step": "permission: Q2"}
        other = {"task": "backend", "status": "Specified"}
        questions = [{"id": "Q1", "task": "design", "answer": "Continue planning", "stands": False},
                     {"id": "Q2", "task": "design", "permit": "Accept prototype at abc1234", "answer": "No", "stands": False}]
        with patch("team_owner.owner_questions", return_value=questions), patch("team_permit.use") as validate:
            validate.side_effect = Refused("permission declined")
            self.assertEqual(person_waits([card, other]), [card])
            validate.assert_called_once_with("Q2", "design")
            validate.side_effect = None
            self.assertEqual(person_waits([card, other]), [])

    def test_role_specific_branch_matrix(self):
        class Fixture:
            def ask(self, path):
                if not path:
                    return {"full_name": "example/project", "permissions": {"admin": True}}
                if "team-state" in path:
                    return [{"type": "deletion"}, {"type": "non_fast_forward"}]
                if "dev" in path:
                    raise NoAnswer("unavailable")
                return [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}}]
        result = io.StringIO()
        with contextlib.redirect_stdout(result):
            inspect(Fixture(), [("main", 1), ("dev", 1), ("team-state", 0)])
        out = result.getvalue()
        self.assertIn("repository admin is reported", out)
        self.assertIn("dev: active rulesets unknown", out)
        self.assertIn("force-push=False, approvals=1", out)
        self.assertIn("force-push=True, approvals=0", out)


if __name__ == "__main__":
    unittest.main()
