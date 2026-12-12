"""Unit tests for scripts/check_grape_cli_drift.py (grape CLI doc drift checker).

Smoke assertions required by issue #199 acceptance criteria:
  - #154 drift detected: `issues list --state all` (issues group has --status, not --state)
  - #157 drift detected: `feedback submit --category/--feedback_kind/--title/--description`
    (feedback submit only accepts --json request-body form)
  - correct command examples produce no drift (no false positives)

Run: python3 -m unittest discover -s scripts/tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import importlib.util

spec = importlib.util.spec_from_file_location("check_grape_cli_drift", SCRIPTS_DIR / "check_grape_cli_drift.py")
chk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chk)

FAKE_CONTRACT = {
    "cli_version": "grape test",
    "global_options": {"--token": "value", "--timeout": "value", "-h": "flag", "--help": "flag"},
    "builtin_passthrough": {"commands": "pattern", "refresh": "none", "git": "passthrough"},
    "commands": {
        "issues list": {
            "options": {"--owner": {"value": True}, "--repo": {"value": True},
                        "--status": {"value": True}, "--json-out": {"value": False}},
            "body": "no", "body_fields": [],
        },
        "issues detail": {
            "options": {"--owner": {"value": True}, "--repo": {"value": True},
                        "--number": {"value": True}, "--json-out": {"value": False}},
            "body": "no", "body_fields": [],
        },
        "feedback submit": {
            "options": {"--json": {"value": True}, "--json-out": {"value": False}},
            "body": "yes",
            "body_fields": [{"name": "category", "required": True},
                            {"name": "description", "required": True},
                            {"name": "title", "required": True},
                            {"name": "feedback_kind", "required": False}],
        },
        "a2a handoff": {
            "options": {"--json": {"value": True}, "--json-out": {"value": False}},
            "body": "yes",
            "body_fields": [{"name": "agent", "required": True}, {"name": "payload", "required": True}],
        },
        "git-repo issues comments create": {
            "options": {"--owner": {"value": True}, "--repo": {"value": True},
                        "--number": {"value": True}, "--json": {"value": True}, "--json-out": {"value": False}},
            "body": "yes",
            "body_fields": [{"name": "body", "required": True}],
        },
    },
}


def write_md(skill_dir: Path, text: str) -> Path:
    # scan root layout: skills/<agent_type>/<sub_scene>/<skill>/references/*.md
    root = skill_dir.parent.parent.parent
    refs = skill_dir / "references"
    refs.mkdir(parents=True, exist_ok=True)
    (refs / "runbook.md").write_text(text, encoding="utf-8")
    return root


def run_scan(md_text: str) -> list[str]:
    with tempfile.TemporaryDirectory() as td:
        # layout mirrors skills/<agent_type>/<sub_scene>/<skill>/references/*.md
        skill_dir = Path(td) / "skills" / "vod" / "feedback-loop" / "some-skill"
        root = write_md(skill_dir, md_text)
        return [str(d) for d in chk.scan(root, FAKE_CONTRACT)]


class TestIssue154Drift(unittest.TestCase):
    """#154: vod-runbook annotation mentions `issues list --state all` — must be flagged."""

    def test_code_block_state_option(self):
        md = "```bash\ngrape issues list --owner \"$REPO_OWNER\" --repo \"$REPO_NAME\" --state all --json-out\n```\n"
        drifts = run_scan(md)
        self.assertEqual(len(drifts), 1)
        self.assertIn("unknown-option", drifts[0])
        self.assertIn("--state", drifts[0])

    def test_inline_annotation_state_option(self):
        md = "- 用 `issues list --state all`（含 open/closed）判断重复。\n"
        drifts = run_scan(md)
        self.assertEqual(len(drifts), 1)
        self.assertIn("--state", drifts[0])


class TestIssue157Drift(unittest.TestCase):
    """#157: feedback submit documented with independent --category/... params — must be flagged."""

    def test_independent_params_code_block(self):
        md = ("```bash\n"
              "grape feedback submit --category suggestion --feedback_kind skill_quality \\\n"
              "  --title \"[Agent feedback] ...\" --description \"...\"\n"
              "```\n")
        drifts = run_scan(md)
        self.assertEqual(len(drifts), 1)
        self.assertIn("unknown-option", drifts[0])
        for opt in ("--category", "--feedback_kind", "--title", "--description"):
            self.assertIn(opt, drifts[0])

    def test_json_body_fields_with_both_option_separators(self):
        for separator in (" ", "="):
            with self.subTest(separator=separator):
                command = "grape feedback submit --json" + separator
                valid = command + """'{"category":"suggestion","title":"t","description":"d"}'"""
                self.assertEqual(run_scan(f"```bash\n{valid}\n```\n"), [])
                invalid = valid.replace('"category"', '"unknown_field"')
                drifts = run_scan(f"```bash\n{invalid}\n```\n")
                self.assertEqual(len(drifts), 1)
                self.assertIn("unknown-body-field", drifts[0])

    def test_correct_json_form_no_drift(self):
        md = ("```bash\n"
              "grape feedback submit --json '{\"category\":\"suggestion\",\"title\":\"t\",\"description\":\"d\"}'\n"
              "```\n")
        self.assertEqual(run_scan(md), [])


class TestNoFalsePositives(unittest.TestCase):
    """Acceptance criterion: correct examples produce no drift."""

    def test_correct_examples(self):
        md = (
            "```bash\n"
            "grape issues list --owner \"$REPO_OWNER\" --repo \"$REPO_NAME\" --json-out\n"
            "grape issues detail --owner o --repo r --number 199 --json-out\n"
            "grape a2a handoff --json '{\"agent\":\"qa\",\"payload\":{\"issue_number\":199}}'\n"
            "grape git-repo issues comments create --owner o --repo r --number 1 --json '{\"body\":\"hi\"}'\n"
            "grape refresh\n"
            "grape commands issues\n"
            "grape git status\n"
            "grape --version; grape refresh 2>&1 && echo OK\n"
            "# grape commented-out examples are skipped\n"
            "grape issues list --owner \"$REPO_OWNER\" --repo \"$REPO_NAME\" --json-out | jq -e '.[0]' >/dev/null 2>&1\n"
            "```\n"
            "- inline mention: `grape issues detail --owner o --repo r --number 5 --json-out`\n"
            "- group mention in prose: `grape tasks` and meta `grape <group> --help` are not invocations\n"
        )
        self.assertEqual(run_scan(md), [])

    def test_global_options_and_placeholders(self):
        md = ("```bash\n"
              "grape --token tk_xxx --timeout 120 issues list --owner {owner} --repo {repo} --json-out\n"
              "grape git-repo issues comments create --number {真实 PR 编号} --owner o --repo r --json @/tmp/x.json\n"
              "```\n")
        self.assertEqual(run_scan(md), [])

    def test_signature_style_reference_row(self):
        md = "```bash\ngrape issues detail --owner --repo --number\ngrape git-repo issues comments create --owner --repo --number --json\n```\n"
        self.assertEqual(run_scan(md), [])


class TestOtherDriftKinds(unittest.TestCase):
    def test_unknown_command(self):
        drifts = run_scan("```bash\ngrape tasks wait --task-id t_xxx\n```\n")
        self.assertEqual(len(drifts), 1)
        self.assertIn("unknown-command", drifts[0])

    def test_unknown_body_field(self):
        drifts = run_scan("```bash\ngrape a2a handoff --json '{\"agent\":\"qa\",\"wrong_field\":1}'\n```\n")
        self.assertEqual(len(drifts), 1)
        self.assertIn("unknown-body-field", drifts[0])
        self.assertIn("wrong_field", drifts[0])

    def test_refresh_with_arguments(self):
        drifts = run_scan("```bash\ngrape refresh --force\n```\n")
        self.assertEqual(len(drifts), 1)
        self.assertIn("unexpected-arg", drifts[0])

    def test_line_numbers_reported(self):
        md = "```bash\ngrape issues list --owner o --repo r --json-out\ngrape issues list --state all\n```\n"
        with tempfile.TemporaryDirectory() as td:
            skill_dir = Path(td) / "skills" / "vod" / "feedback-loop" / "some-skill"
            root = write_md(skill_dir, md)
            drifts = chk.scan(root, FAKE_CONTRACT)
            self.assertEqual(len(drifts), 1)
            self.assertTrue(drifts[0].line == 3, f"expected line 3, got {drifts[0].line}")


if __name__ == "__main__":
    unittest.main()
