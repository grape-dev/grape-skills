import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = ROOT / "skills/coding/content-generation/nine-grid-storyboard/scripts/validate_storyboard.py"
SHOT = """### SHOT-{number:02}
- 来源/覆盖：原稿
- 职责：展示
- 目的：说明
- 时间范围：{start}-{number}s
- 起点：静止
- 动作：抬起
- 终点：停下
- 摄影机：固定
- 情绪/信息变化：平静
- 风险：无
- 参考用途：姿态
- 声音/台词：无
"""


class TestStoryboard(unittest.TestCase):
    def test_required_content_and_time_units(self):
        sample = "".join(SHOT.format(number=i, start=i - 1) for i in range(1, 10))
        cases = [
            ("8-9s", "8-9秒", 0),
            ("8-9s", "8-9", 0),
            ("8-9s", "8-9分钟", 1),
            ("8-9s", "8-9:30", 1),
            ("动作：抬起", "动作：  ", 1),
            ("动作：抬起", "备注：动作：抬起", 1),
            ("- 动作：抬起", "* 动作：抬起", 0),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "story.md"
            for original, replacement, status in cases:
                with self.subTest(replacement=replacement):
                    path.write_text(sample.replace(original, replacement, 1), encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(VALIDATOR), str(path)],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, status, result.stdout)
                    self.assertIn("INVALID" if status else "VALID:", result.stdout)
