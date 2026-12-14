"""分享包：两个平台的 zip 能对上启动说明，且不写死暂停。"""

from __future__ import annotations

import json
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "package_release.py"


class PackageReleaseTests(unittest.TestCase):
    def test_zips_match_start_notes_and_leave_pause_unset(self) -> None:
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            subprocess.run(
                [sys.executable, str(SCRIPT), "--dest", str(dest)],
                cwd=ROOT,
                check=True,
            )
            mac_name = f"eye-care-pc-lock-macos-v{version}.zip"
            win_name = f"eye-care-pc-lock-windows-v{version}.zip"
            self.assertTrue((dest / mac_name).is_file())
            self.assertTrue((dest / win_name).is_file())
            notes = (dest / "release-notes.md").read_text(encoding="utf-8")
            self.assertIn(f"v{version}", notes)
            self.assertIn("./start_eye_care.sh", notes)
            self.assertIn("start_eye_care.bat", notes)
            self.assertIn(commit, notes)

            self._check_mac(dest / mac_name, version, commit)
            self._check_windows(dest / win_name, version, commit)

            again = dest / "again"
            subprocess.run(
                [sys.executable, str(SCRIPT), "--dest", str(again)],
                cwd=ROOT,
                check=True,
            )
            self.assertEqual(
                (dest / mac_name).read_bytes(),
                (again / mac_name).read_bytes(),
            )
            self.assertEqual(
                (dest / win_name).read_bytes(),
                (again / win_name).read_bytes(),
            )

    def _check_mac(self, path: Path, version: str, commit: str) -> None:
        folder = f"eye-care-pc-lock-macos-v{version}"
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            self.assertIn(f"{folder}/启动说明.txt", names)
            self.assertIn(f"{folder}/start_eye_care.sh", names)
            self.assertNotIn(f"{folder}/start_eye_care.bat", names)
            self.assertFalse(any(name.startswith("tests/") or "/tests/" in name for name in names))
            notes = archive.read(f"{folder}/启动说明.txt").decode("utf-8")
            self.assertNotIn("\r\n", notes)
            self.assertIn("./start_eye_care.sh", notes)
            self.assertIn(folder, notes)
            self.assertIn(commit, notes)
            self.assertIn(version, notes)
            config = json.loads(archive.read(f"{folder}/config.json"))
            self.assertNotIn("pause_kind", config)
            self.assertNotIn("pause_until", config)
            source = archive.read(f"{folder}/eye_care.py").decode("utf-8")
            self.assertIn(f'APP_VERSION = "{version}"', source)
            for script in (
                "start_eye_care.sh",
                "stop_eye_care.sh",
                "start_eye_care.command",
            ):
                info = archive.getinfo(f"{folder}/{script}")
                mode = info.external_attr >> 16
                self.assertTrue(mode & stat.S_IXUSR, script)

    def _check_windows(self, path: Path, version: str, commit: str) -> None:
        folder = f"eye-care-pc-lock-windows-v{version}"
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            self.assertIn(f"{folder}/start_eye_care.bat", names)
            self.assertNotIn(f"{folder}/start_eye_care.sh", names)
            notes = archive.read(f"{folder}/启动说明.txt").decode("utf-8")
            self.assertIn("\r\n", notes)
            self.assertIn("start_eye_care.bat", notes)
            self.assertIn(folder, notes)
            self.assertIn(commit, notes)
            config = json.loads(archive.read(f"{folder}/config.json"))
            self.assertNotIn("pause_kind", config)
            self.assertNotIn("pause_until", config)


if __name__ == "__main__":
    unittest.main()
