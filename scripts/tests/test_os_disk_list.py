"""Exercise the public disk-list command with controlled lsblk and df output."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/sre/log-diagnostics/os-disk-list/scripts/os-disk-list.sh"

LSBLK = """#!/bin/sh
case "$*" in
    *SIZE,USED*) exit 1 ;;
esac
case " $* " in
    *" --pairs "*|*" -P "*)
        echo 'NAME="sda1" MOUNTPOINT="/data" FSTYPE="ext4" SIZE="1073741824"'
        echo 'NAME="sdb1" MOUNTPOINT="" FSTYPE="ext4" SIZE="1073741824"' ;;
    *)
        echo 'sda1  /data  ext4 1073741824'
        echo 'sdb1         ext4 1073741824' ;;
esac
"""
DF = """#!/bin/sh
echo 'Size Used Mounted on'
echo '1073741824 0 /data'
"""


class TestDiskList(unittest.TestCase):
    def test_skips_unmounted_formatted_partition(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, contents in (("lsblk", LSBLK), ("df", DF)):
                command = Path(tmp, name)
                command.write_text(contents)
                command.chmod(0o755)
            result = subprocess.run(
                ["bash", str(SCRIPT), "--json"],
                env={**os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"]},
                capture_output=True,
                text=True,
                check=True,
            )

        self.assertEqual(
            json.loads(result.stdout),
            [
                {
                    "device": "/dev/sda1",
                    "mountpoint": "/data",
                    "fstype": "ext4",
                    "size": "1G",
                    "used": "0B",
                }
            ],
        )
