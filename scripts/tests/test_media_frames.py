"""Exercise subtitle frame boundaries without an audio dependency."""
import runpy
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parents[2] /
          "skills/coding/content-generation/narrated-explainer-video/scripts/inspect_media.py")


class TestMediaFrames(unittest.TestCase):
    def test_nested_cues_and_rounding_overlap(self):
        read_srt = runpy.run_path(str(SCRIPT))["read_srt"]
        warnings = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.srt"
            path.write_text(
                "1\n00:00:00,000 --> 00:00:01,000\nouter\n\n"
                "2\n00:00:00,100 --> 00:00:00,200\ninner\n\n"
                "3\n00:00:00,300 --> 00:00:00,400\nstill covered\n\n"
                "4\n00:00:01,000 --> 00:00:01,001\nshort\n\n"
                "5\n00:00:01,001 --> 00:00:01,200\nnext\n",
                encoding="utf-8",
            )
            cues = read_srt(path, Fraction(30), warnings)
        self.assertEqual([c["endFrame"] for c in cues], [30, 6, 12, 31, 36])
        self.assertEqual([(w["code"], w["cueIndex"]) for w in warnings],
                         [("overlap", 2), ("overlap", 3), ("frame_overlap", 5)])
