import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECKER = Path(__file__).resolve().parents[1] / "check_grape_cli_drift.py"


class TestScanRoot(unittest.TestCase):
    def test_missing_or_empty_scan_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skills"
            for state in ("missing", "empty"):
                if state == "empty":
                    root.mkdir()
                with self.subTest(state=state):
                    result = subprocess.run(
                        [sys.executable, str(CHECKER), "--root", str(root)],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(str(root), result.stderr)
                    self.assertNotIn("OK:", result.stdout)
