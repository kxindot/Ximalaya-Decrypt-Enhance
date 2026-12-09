import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import mutagen

from ximalaya_decrypt import __version__, cli, core

_sample_env = os.environ.get("XM_SAMPLE_FILE")
SAMPLE_FILE = Path(_sample_env) if _sample_env else None
SAMPLE_AVAILABLE = SAMPLE_FILE is not None and SAMPLE_FILE.is_file()
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


def run_cli(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = cli.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class CliTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        patcher = mock.patch("ximalaya_decrypt.cli.core.validate_wasm")
        self.validate_wasm = patcher.start()
        self.addCleanup(patcher.stop)

    def make_file(self, relative="a.xm", data=b"xm"):
        path = self.tmp / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class SingleFileTests(CliTestBase):
    def test_single_file_success(self):
        file = self.make_file()
        out = self.tmp / "out"
        target = out / "专辑" / "标题.m4a"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file", return_value=str(target)
        ) as decrypt:
            code, stdout, stderr = run_cli([str(file), "-o", str(out)])
        self.assertEqual(code, 0)
        decrypt.assert_called_once_with(
            str(file.resolve()), str(out.resolve()), False
        )
        self.assertIn("成功", stdout)
        self.assertEqual(stderr, "")

    def test_rename_flag_passed(self):
        file = self.make_file()
        out = self.tmp / "out"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file",
            return_value=str(out / "专辑" / "标题.m4a"),
        ) as decrypt:
            code, _, _ = run_cli([str(file), "-o", str(out), "--rename"])
        self.assertEqual(code, 0)
        decrypt.assert_called_once_with(str(file.resolve()), str(out.resolve()), True)

    def test_invalid_file_returns_1(self):
        file = self.make_file()
        out = self.tmp / "out"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file",
            side_effect=ValueError("XM 文件缺少必要的 ID3 元数据"),
        ):
            code, _, stderr = run_cli([str(file), "-o", str(out)])
        self.assertEqual(code, 1)
        self.assertIn("缺少必要的 ID3 元数据", stderr)

    def test_special_character_path(self):
        folder = self.tmp / "目录 空格!"
        folder.mkdir()
        file = folder / "第 1 集!.xm"
        file.write_bytes(b"xm")
        out = self.tmp / "输出 目录!"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file",
            return_value=str(out / "专辑" / "标题.m4a"),
        ) as decrypt:
            code, _, stderr = run_cli([str(file), "-o", str(out)])
        self.assertEqual(code, 0, stderr)
        decrypt.assert_called_once_with(
            str(file.resolve()), str(out.resolve()), False
        )
        self.assertTrue(out.is_dir())


class DirectoryTests(CliTestBase):
    def test_directory_processes_first_level_only(self):
        indir = self.tmp / "in"
        top = self.make_file("in/a.xm")
        nested = self.make_file("in/sub/b.xm")
        decoy = indir / "foo.xm"
        decoy.mkdir()

        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file",
            return_value=str(self.tmp / "out1" / "专辑" / "a.m4a"),
        ) as decrypt:
            code, _, stderr = run_cli([str(indir), "-o", str(self.tmp / "out1")])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            [call.args[0] for call in decrypt.call_args_list],
            [str(top.resolve())],
        )

        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file",
            return_value=str(self.tmp / "out2" / "专辑" / "a.m4a"),
        ) as decrypt:
            code, _, stderr = run_cli(
                [str(indir), "-o", str(self.tmp / "out2"), "--recursive"]
            )
        self.assertEqual(code, 0, stderr)
        processed = sorted(Path(call.args[0]) for call in decrypt.call_args_list)
        self.assertEqual(processed, sorted([top.resolve(), nested.resolve()]))
        self.assertNotIn(decoy.resolve(), processed)

    def test_batch_one_success_one_failure_continues(self):
        self.make_file("a.xm")
        self.make_file("b.xm")
        out = self.tmp / "out"
        target = out / "专辑" / "a.m4a"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file"
        ) as decrypt:
            decrypt.side_effect = [str(target), ValueError("坏文件")]
            code, stdout, stderr = run_cli([str(self.tmp), "-o", str(out)])
        self.assertEqual(code, 1)
        self.assertEqual(decrypt.call_count, 2)
        self.assertIn("坏文件", stderr)
        self.assertIn("成功 1 个，失败 1 个", stdout)

    def test_empty_directory_returns_0_with_hint(self):
        indir = self.tmp / "empty"
        indir.mkdir()
        code, stdout, stderr = run_cli([str(indir)])
        self.assertEqual(code, 0)
        self.assertIn("未找到", stdout)
        self.assertEqual(stderr, "")

    def test_empty_directory_json_zero_files(self):
        indir = self.tmp / "empty"
        indir.mkdir()
        code, stdout, stderr = run_cli([str(indir), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        payload = json.loads(stdout)
        self.assertEqual(payload["command"], "decrypt")
        self.assertIsNone(payload["error"])
        self.assertEqual(
            payload["summary"], {"total": 0, "success": 0, "failed": 0}
        )
        self.assertEqual(payload["files"], [])
        self.assertTrue(os.path.isabs(payload["output_dir"]))


class OutputDirectoryTests(CliTestBase):
    def test_custom_output_directory_is_used(self):
        file = self.make_file()
        out = self.tmp / "custom"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file",
            return_value=str(out / "专辑" / "a.m4a"),
        ) as decrypt:
            code, _, _ = run_cli([str(file), "-o", str(out)])
        self.assertEqual(code, 0)
        decrypt.assert_called_once_with(
            str(file.resolve()), str(out.resolve()), False
        )
        self.assertTrue(out.is_dir())

    def test_default_output_directory_is_cwd_output(self):
        file = self.make_file()
        original_cwd = Path.cwd()
        os.chdir(self.tmp)
        try:
            expected = (Path.cwd() / "output").resolve()
            with mock.patch(
                "ximalaya_decrypt.cli.core.decrypt_xm_file",
                return_value=str(expected / "专辑" / "a.m4a"),
            ) as decrypt:
                code, _, stderr = run_cli([str(file)])
            self.assertEqual(code, 0, stderr)
            decrypt.assert_called_once_with(
                str(file.resolve()), str(expected), False
            )
            self.assertTrue(expected.is_dir())
        finally:
            os.chdir(original_cwd)

    @unittest.skipIf(IS_ROOT, "root 不受权限位限制")
    def test_unwritable_output_directory_returns_2(self):
        file = self.make_file()
        out = self.tmp / "locked"
        out.mkdir()
        os.chmod(out, 0o555)
        self.addCleanup(os.chmod, out, 0o755)
        code, stdout, stderr = run_cli([str(file), "-o", str(out), "--json"])
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertIsNotNone(payload["error"])
        self.assertTrue(os.path.isabs(payload["output_dir"]))
        self.assertIn("xm-decrypt: error:", stderr)

    def test_output_path_is_regular_file_returns_2(self):
        file = self.make_file()
        out_file = self.make_file("out", data=b"not a directory")
        code, stdout, stderr = run_cli(
            [str(file), "-o", str(out_file), "--json"]
        )
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertIsNotNone(payload["error"])
        self.assertEqual(payload["output_dir"], str(out_file.resolve()))
        self.assertIn("xm-decrypt: error:", stderr)


class GlobalErrorTests(CliTestBase):
    def test_nonexistent_path_returns_2(self):
        code, stdout, stderr = run_cli([str(self.tmp / "missing.xm")])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("xm-decrypt: error:", stderr)

    def test_nonexistent_path_json_error_envelope(self):
        code, stdout, stderr = run_cli(
            [str(self.tmp / "missing.xm"), "--json"]
        )
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertEqual(payload["command"], "decrypt")
        self.assertIsNotNone(payload["error"])
        self.assertEqual(
            payload["summary"], {"total": 0, "success": 0, "failed": 0}
        )
        self.assertEqual(payload["files"], [])
        self.assertIsNone(payload["output_dir"])
        self.assertIn("xm-decrypt: error:", stderr)

    @unittest.skipIf(IS_ROOT, "root 不受权限位限制")
    def test_unreadable_file_returns_2(self):
        file = self.make_file()
        os.chmod(file, 0o000)
        self.addCleanup(os.chmod, file, 0o600)
        code, _, stderr = run_cli([str(file)])
        self.assertEqual(code, 2)
        self.assertIn("xm-decrypt: error:", stderr)

    @unittest.skipIf(IS_ROOT, "root 不受权限位限制")
    def test_unreadable_directory_returns_2(self):
        indir = self.tmp / "locked"
        indir.mkdir()
        os.chmod(indir, 0o000)
        self.addCleanup(os.chmod, indir, 0o755)
        code, _, stderr = run_cli([str(indir)])
        self.assertEqual(code, 2)
        self.assertIn("xm-decrypt: error:", stderr)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "当前平台不支持 FIFO")
    def test_special_file_returns_2(self):
        fifo = self.tmp / "pipe.xm"
        os.mkfifo(fifo)
        code, _, stderr = run_cli([str(fifo)])
        self.assertEqual(code, 2)
        self.assertIn("xm-decrypt: error:", stderr)

    def test_no_arguments_returns_2(self):
        code, stdout, stderr = run_cli([])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("usage", stderr.lower())

    def test_unknown_option_with_json_returns_2(self):
        code, stdout, stderr = run_cli(["--json", "--bogus"])
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertIsNotNone(payload["error"])
        self.assertEqual(
            payload["summary"], {"total": 0, "success": 0, "failed": 0}
        )
        self.assertEqual(payload["files"], [])
        self.assertIn("usage", stderr.lower())
        self.assertIn("xm-decrypt: error:", stderr)

    def test_unknown_option_without_json_has_no_json_stdout(self):
        code, stdout, stderr = run_cli(["--bogus"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("usage", stderr.lower())
        self.assertIn("xm-decrypt: error:", stderr)


class JsonOutputTests(CliTestBase):
    def test_json_success_and_failure_records(self):
        self.make_file("a.xm")
        self.make_file("b.xm")
        out = self.tmp / "out"
        target = out / "专辑" / "a.m4a"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file"
        ) as decrypt:
            decrypt.side_effect = [str(target), ValueError("坏文件")]
            code, stdout, stderr = run_cli(
                [str(self.tmp), "-o", str(out), "--json"]
            )
        self.assertEqual(code, 1)
        payload = json.loads(stdout)
        for key in ("command", "version", "error", "output_dir", "summary", "files"):
            self.assertIn(key, payload)
        self.assertEqual(payload["version"], __version__)
        self.assertIsNone(payload["error"])
        self.assertTrue(os.path.isabs(payload["output_dir"]))
        self.assertEqual(
            payload["summary"], {"total": 2, "success": 1, "failed": 1}
        )
        records = payload["files"]
        self.assertEqual([record["status"] for record in records], ["success", "failed"])
        self.assertTrue(os.path.isabs(records[0]["input"]))
        self.assertTrue(os.path.isabs(records[0]["output"]))
        self.assertEqual(os.path.basename(records[0]["output"]), "a.m4a")
        self.assertIsNone(records[0]["error"])
        self.assertIsNone(records[1]["output"])
        self.assertIn("坏文件", records[1]["error"])
        self.assertIn("坏文件", stderr)

    def test_quiet_suppresses_stdout_but_keeps_errors(self):
        file = self.make_file()
        out = self.tmp / "out"
        with mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file",
            side_effect=ValueError("坏文件"),
        ):
            code, stdout, stderr = run_cli(
                [str(file), "-o", str(out), "--quiet"]
            )
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("坏文件", stderr)


class WasmFailureTests(CliTestBase):
    def test_wasm_failure_stops_before_processing(self):
        file = self.make_file()
        out = self.tmp / "out"
        with mock.patch(
            "ximalaya_decrypt.cli.core.validate_wasm",
            side_effect=RuntimeError("wasm 损坏"),
        ), mock.patch(
            "ximalaya_decrypt.cli.core.decrypt_xm_file"
        ) as decrypt:
            code, stdout, stderr = run_cli(
                [str(file), "-o", str(out), "--json"]
            )
        self.assertEqual(code, 2)
        decrypt.assert_not_called()
        payload = json.loads(stdout)
        self.assertIsNotNone(payload["error"])
        self.assertEqual(
            payload["summary"], {"total": 0, "success": 0, "failed": 0}
        )
        self.assertEqual(payload["files"], [])
        self.assertTrue(os.path.isabs(payload["output_dir"]))
        self.assertIn("wasm", stderr)


class RenameCommandTests(CliTestBase):
    def test_rename_success_json_absolute_paths(self):
        indir = self.tmp / "音频 目录"
        indir.mkdir()
        source = indir / "003 标题.mp3"
        source.write_bytes(b"audio")
        code, stdout, stderr = run_cli(["rename", str(indir), "--json"])
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["command"], "rename")
        self.assertEqual(payload["version"], __version__)
        self.assertIsNone(payload["error"])
        self.assertTrue(os.path.isabs(payload["directory"]))
        self.assertEqual(payload["directory"], str(indir.resolve()))
        self.assertEqual(
            payload["summary"], {"total": 1, "success": 1, "failed": 0}
        )
        record = payload["files"][0]
        self.assertEqual(record["status"], "success")
        self.assertIsNone(record["error"])
        self.assertTrue(os.path.isabs(record["input"]))
        self.assertEqual(record["input"], str(source.resolve()))
        self.assertTrue(os.path.isabs(record["output"]))
        self.assertTrue(Path(record["output"]).is_file())
        self.assertEqual(Path(record["output"]).name, "[0003] 标题.mp3")
        self.assertFalse(source.exists())
        self.assertEqual(stderr, "")

    def test_rename_conflict_returns_1_with_failure_record(self):
        indir = self.tmp / "conflict"
        indir.mkdir()
        (indir / "01 同名.mp3").write_bytes(b"a")
        (indir / "1 同名.mp3").write_bytes(b"b")
        code, stdout, stderr = run_cli(["rename", str(indir), "--json"])
        self.assertEqual(code, 1)
        payload = json.loads(stdout)
        self.assertEqual(
            payload["summary"], {"total": 2, "success": 1, "failed": 1}
        )
        failures = [
            record for record in payload["files"] if record["status"] == "failed"
        ]
        self.assertEqual(len(failures), 1)
        failure = failures[0]
        self.assertIsNone(failure["output"])
        self.assertTrue(failure["error"])
        self.assertIn("已存在或重复", failure["error"])
        self.assertTrue(os.path.isabs(failure["input"]))
        self.assertIn("改名失败", stderr)

    def test_rename_all_skipped_returns_0_with_hint(self):
        indir = self.tmp / "skips"
        indir.mkdir()
        (indir / "无数字.mp3").write_bytes(b"a")
        existing = indir / "[0001] 标题.mp3"
        existing.write_bytes(b"b")
        code, stdout, stderr = run_cli(["rename", str(indir)])
        self.assertEqual(code, 0)
        self.assertIn("没有可处理的音频文件", stdout)
        self.assertEqual(stderr, "")
        self.assertTrue(existing.is_file())

    def test_rename_all_skipped_json_zero_files(self):
        indir = self.tmp / "skips"
        indir.mkdir()
        (indir / "无数字.mp3").write_bytes(b"a")
        (indir / "[0001] 标题.mp3").write_bytes(b"b")
        code, stdout, stderr = run_cli(["rename", str(indir), "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout)
        self.assertEqual(payload["command"], "rename")
        self.assertIsNone(payload["error"])
        self.assertEqual(
            payload["summary"], {"total": 0, "success": 0, "failed": 0}
        )
        self.assertEqual(payload["files"], [])
        self.assertEqual(payload["directory"], str(indir.resolve()))
        self.assertEqual(stderr, "")

    def test_rename_empty_directory_json_zero_files(self):
        indir = self.tmp / "empty"
        indir.mkdir()
        code, stdout, stderr = run_cli(["rename", str(indir), "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(stdout)
        self.assertEqual(
            payload["summary"], {"total": 0, "success": 0, "failed": 0}
        )
        self.assertEqual(payload["files"], [])
        self.assertIsNone(payload["error"])
        self.assertEqual(stderr, "")

    def test_rename_missing_directory_returns_2_json(self):
        missing = self.tmp / "missing"
        code, stdout, stderr = run_cli(["rename", str(missing), "--json"])
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertEqual(payload["command"], "rename")
        self.assertIsNotNone(payload["error"])
        self.assertEqual(
            payload["summary"], {"total": 0, "success": 0, "failed": 0}
        )
        self.assertEqual(payload["files"], [])
        self.assertIsNone(payload["directory"])
        self.assertIn("xm-decrypt: error:", stderr)

    def test_rename_regular_file_returns_2_json_absolute_directory(self):
        file = self.make_file("plain.mp3", data=b"audio")
        code, stdout, stderr = run_cli(["rename", str(file), "--json"])
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertEqual(payload["command"], "rename")
        self.assertIsNotNone(payload["error"])
        self.assertEqual(payload["directory"], str(file.resolve()))
        self.assertIn("xm-decrypt: error:", stderr)

    def test_rename_rejects_unsupported_options(self):
        indir = self.tmp / "dir"
        indir.mkdir()
        cases = (["--recursive"], ["-o", str(self.tmp / "out")], ["--rename"])
        for extra in cases:
            with self.subTest(extra=extra):
                code, stdout, stderr = run_cli(["rename", str(indir), *extra])
                self.assertEqual(code, 2)
                self.assertIn("不适用于 rename", stderr)
                self.assertEqual(stdout, "")

    def test_rename_rejects_unsupported_options_json(self):
        indir = self.tmp / "dir"
        indir.mkdir()
        cases = (["--recursive"], ["-o", str(self.tmp / "out")], ["--rename"])
        for extra in cases:
            with self.subTest(extra=extra):
                code, stdout, stderr = run_cli(
                    ["rename", str(indir), "--json", *extra]
                )
                self.assertEqual(code, 2)
                payload = json.loads(stdout)
                self.assertEqual(payload["command"], "rename")
                self.assertIsNotNone(payload["error"])
                self.assertEqual(
                    payload["summary"], {"total": 0, "success": 0, "failed": 0}
                )
                self.assertEqual(payload["files"], [])
                self.assertIn("不适用于 rename", stderr)

    def test_rename_quiet_suppresses_stdout_but_keeps_errors(self):
        indir = self.tmp / "conflict"
        indir.mkdir()
        (indir / "01 同名.mp3").write_bytes(b"a")
        (indir / "1 同名.mp3").write_bytes(b"b")
        code, stdout, stderr = run_cli(["rename", str(indir), "--quiet"])
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("改名失败", stderr)

    def test_rename_help_lists_usage_and_subcommand(self):
        code, stdout, stderr = run_cli(["rename", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("usage", stdout.lower())
        self.assertIn("rename", stdout)
        self.assertEqual(stderr, "")

    def test_rename_parse_error_prints_usage_before_error(self):
        code, stdout, stderr = run_cli(["rename"])
        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("usage", stderr.lower())
        self.assertIn("xm-decrypt: error:", stderr)
        self.assertLess(
            stderr.lower().index("usage"), stderr.index("xm-decrypt: error:")
        )

    def test_rename_parse_error_with_json_outputs_envelope(self):
        code, stdout, stderr = run_cli(["rename", "--json"])
        self.assertEqual(code, 2)
        payload = json.loads(stdout)
        self.assertEqual(payload["command"], "rename")
        self.assertIsNotNone(payload["error"])
        self.assertEqual(payload["files"], [])
        self.assertIn("usage", stderr.lower())


class VersionAndHelpTests(CliTestBase):
    def test_version_has_priority(self):
        code, stdout, stderr = run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.strip(), f"xm-decrypt {__version__}")
        self.assertEqual(stderr, "")

        code, stdout, _ = run_cli(["--json", "--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.strip(), f"xm-decrypt {__version__}")
        self.assertNotIn("{", stdout)

    def test_help_has_priority(self):
        code, stdout, stderr = run_cli(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("usage", stdout.lower())
        self.assertIn("rename", stdout)
        self.assertIn("--version", stdout)
        self.assertEqual(stderr, "")

        code, stdout, _ = run_cli(["-h", "--bogus"])
        self.assertEqual(code, 0)
        self.assertIn("usage", stdout.lower())
        self.assertIn("rename", stdout)
        self.assertIn("--version", stdout)


@unittest.skipUnless(SAMPLE_AVAILABLE, f"真实样本不可用: {SAMPLE_FILE}")
class RealSampleTests(CliTestBase):
    def test_real_sample_metadata_preserved(self):
        out = self.tmp / "out"
        code, stdout, stderr = run_cli(
            [str(SAMPLE_FILE), "-o", str(out), "--json"]
        )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(
            payload["summary"], {"total": 1, "success": 1, "failed": 0}
        )
        record = payload["files"][0]
        self.assertEqual(record["status"], "success")
        output = Path(record["output"])
        self.assertTrue(output.is_file())

        info = core.get_xm_info(core.read_file(str(SAMPLE_FILE)))
        tags = mutagen.File(output, easy=True)
        self.assertIsNotNone(tags)
        self.assertEqual(tags["title"][0], info.title)
        self.assertEqual(tags["album"][0], info.album)
        self.assertEqual(tags["artist"][0], info.artist)

    def test_real_sample_rename_uses_full_track_number(self):
        info = core.get_xm_info(core.read_file(str(SAMPLE_FILE)))
        self.assertGreater(info.tracknumber, 0)
        out = self.tmp / "out"
        code, stdout, stderr = run_cli(
            [str(SAMPLE_FILE), "-o", str(out), "--rename", "--json"]
        )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        output = Path(payload["files"][0]["output"])
        expected_prefix = f"{info.tracknumber:04d} - "
        self.assertTrue(
            output.name.startswith(expected_prefix),
            f"{output.name} 缺少前缀 {expected_prefix}",
        )
        digits = output.name.split(" - ", 1)[0]
        self.assertEqual(digits, f"{info.tracknumber:04d}")
        self.assertGreaterEqual(len(digits), 4)
        self.assertEqual(len(digits), len(str(info.tracknumber)))

    def test_real_sample_rename_without_valid_track_has_no_prefix(self):
        info = core.get_xm_info(core.read_file(str(SAMPLE_FILE)))
        real_xm_decrypt = core.xm_decrypt

        def strip_track_number(data):
            decrypted_info, audio = real_xm_decrypt(data)
            decrypted_info.tracknumber = 0
            return decrypted_info, audio

        out = self.tmp / "out"
        with mock.patch(
            "ximalaya_decrypt.core.xm_decrypt", side_effect=strip_track_number
        ):
            code, stdout, stderr = run_cli(
                [str(SAMPLE_FILE), "-o", str(out), "--rename", "--json"]
            )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        output = Path(payload["files"][0]["output"])
        expected = f"{core.replace_invalid_chars(info.title)}{output.suffix}"
        self.assertEqual(output.name, expected)

    def test_real_sample_directory_batch(self):
        indir = self.tmp / "input"
        indir.mkdir()
        for name in ("第1集.xm", "第1集 副本.xm"):
            (indir / name).symlink_to(SAMPLE_FILE)
        out = self.tmp / "out"
        code, stdout, stderr = run_cli(
            [str(indir), "-o", str(out), "--json"]
        )
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(
            payload["summary"], {"total": 2, "success": 2, "failed": 0}
        )
        outputs = [Path(record["output"]) for record in payload["files"]]
        for output in outputs:
            self.assertTrue(output.is_file())
        album_dirs = {output.parent for output in outputs}
        self.assertEqual(len(album_dirs), 1)
        self.assertEqual(album_dirs.pop().parent, out.resolve())


if __name__ == "__main__":
    unittest.main()
