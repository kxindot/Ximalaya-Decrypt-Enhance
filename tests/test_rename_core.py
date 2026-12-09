import os
import tempfile
import unittest
from pathlib import Path

from ximalaya_decrypt.rename_core import rename_files


def touch(folder, name):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


class RenameFilesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def test_rename_rules_and_skips(self):
        touch(self.folder, "003 标题.mp3")
        touch(self.folder, "[0004] 标题.wav")
        touch(self.folder, "无数字.mp3")
        touch(self.folder, "note.txt")
        touch(self.folder, os.path.join("子目录", "007 子目录.mp3"))
        touch(self.folder, "01 同名.mp3")
        touch(self.folder, "1 同名.mp3")
        touch(self.folder, "005 大写.MP3")

        report = rename_files(self.folder)

        self.assertEqual(report.scanned, 6)
        self.assertEqual(len(report.successes), 3)
        self.assertEqual(len(report.failures), 1)

        successes = dict(report.successes)
        failures = dict(report.failures)

        self.assertEqual(successes.get("003 标题.mp3"), "[0003] 标题.mp3")
        self.assertEqual(successes.get("005 大写.MP3"), "[0005] 大写.MP3")

        conflict_names = {"01 同名.mp3", "1 同名.mp3"}
        success_conflicts = conflict_names & set(successes)
        failure_conflicts = conflict_names & set(failures)
        self.assertEqual(len(success_conflicts), 1)
        self.assertEqual(len(failure_conflicts), 1)
        self.assertEqual(success_conflicts | failure_conflicts, conflict_names)
        success_conflict = next(iter(success_conflicts))
        failure_conflict = next(iter(failure_conflicts))
        self.assertEqual(successes[success_conflict], "[0001] 同名.mp3")
        self.assertIn("目标文件名已存在或重复", failures[failure_conflict])

        listed_names = set(successes) | set(failures)
        self.assertNotIn("[0004] 标题.wav", listed_names)
        self.assertNotIn("无数字.mp3", listed_names)
        self.assertNotIn("note.txt", listed_names)
        self.assertNotIn(os.path.join("子目录", "007 子目录.mp3"), listed_names)

        root = Path(self.folder)
        self.assertFalse((root / "003 标题.mp3").exists())
        self.assertFalse((root / "005 大写.MP3").exists())
        self.assertTrue((root / "[0003] 标题.mp3").is_file())
        self.assertTrue((root / "[0005] 大写.MP3").is_file())
        self.assertTrue((root / "[0001] 同名.mp3").is_file())

        self.assertTrue((root / failure_conflict).is_file())

        self.assertTrue((root / "[0004] 标题.wav").is_file())
        self.assertTrue((root / "无数字.mp3").is_file())
        self.assertTrue((root / "note.txt").is_file())
        self.assertTrue((root / "子目录" / "007 子目录.mp3").is_file())

    def test_existing_destination_is_failure(self):
        touch(self.folder, "008 已存在.mp3")
        touch(self.folder, "[0008] 已存在.mp3")

        report = rename_files(self.folder)

        self.assertEqual(report.scanned, 2)
        self.assertEqual(report.successes, [])
        self.assertEqual(
            report.failures,
            [("008 已存在.mp3", "目标文件名已存在或重复: [0008] 已存在.mp3")],
        )
        self.assertTrue((Path(self.folder) / "008 已存在.mp3").is_file())

    def test_read_only_directory_records_permission_failure(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root 用户不受目录权限限制")

        touch(self.folder, "006 只读.mp3")
        os.chmod(self.folder, 0o555)
        try:
            report = rename_files(self.folder)
        finally:
            os.chmod(self.folder, 0o755)

        self.assertEqual(report.scanned, 1)
        self.assertEqual(report.successes, [])
        self.assertEqual(len(report.failures), 1)
        name, reason = report.failures[0]
        self.assertEqual(name, "006 只读.mp3")
        self.assertTrue(reason)
        self.assertIn("006 只读.mp3", reason)
        self.assertTrue((Path(self.folder) / "006 只读.mp3").is_file())


if __name__ == "__main__":
    unittest.main()
