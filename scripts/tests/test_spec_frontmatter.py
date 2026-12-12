"""Exercise both standalone skill testers with the same SKILL.md inputs."""
import runpy
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "skills/qa/auto-testing"


class TestSpecFrontmatter(unittest.TestCase):
    def test_only_standalone_delimiters_split_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "example"
            skill.mkdir()
            for tester in ("skill-tester", "rest-api-skill-tester"):
                with self.subTest(tester=tester):
                    mod = runpy.run_path(str(ROOT / tester / "scripts/spec_check.py"))
                    for bom in ("", "\ufeff"):
                        (skill / "SKILL.md").write_text(
                            bom + '---\nname: example\ndescription: "a---b"\ntriggers: [demo]\n'
                            'version: bad\n---\nIntro\n---\nEnd', encoding="utf-8")
                        problems = mod["check_frontmatter"](str(skill))
                        self.assertTrue(any("version" in msg for msg in problems), problems)
                        body = mod["_read_skill_md"](str(skill))[2]
                        self.assertEqual(body.strip(), "Intro\n---\nEnd")

    def test_missing_closing_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            for tester in ("skill-tester", "rest-api-skill-tester"):
                with self.subTest(tester=tester):
                    mod = runpy.run_path(str(ROOT / tester / "scripts/spec_check.py"))
                    (Path(tmp) / "SKILL.md").write_text(
                        '---\nname: demo\ndescription: "x---y"\n', encoding="utf-8")
                    self.assertFalse(mod["_read_skill_md"](tmp)[1])
