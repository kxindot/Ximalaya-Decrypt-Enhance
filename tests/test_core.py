import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ximalaya_decrypt import core


def fake_audio(type_name):
    return type(type_name, (), {})()


class DetectAudioFormatTests(unittest.TestCase):
    def test_detects_flac_signature(self):
        self.assertEqual(core.detect_audio_format(b"fLaC" + b"\x00" * 8), "flac")

    def test_detects_wav_signature(self):
        data = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8
        self.assertEqual(core.detect_audio_format(data), "wav")

    def test_detects_m4a_signature(self):
        data = b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 8
        self.assertEqual(core.detect_audio_format(data), "m4a")

    def test_detects_id3_mp3_signature(self):
        self.assertEqual(core.detect_audio_format(b"ID3" + b"\x00" * 8), "mp3")

    def test_detects_mpeg_frame_mp3_signature(self):
        self.assertEqual(core.detect_audio_format(b"\xff\xfb" + b"\x00" * 8), "mp3")

    def test_rejects_unknown_bytes(self):
        with self.assertRaisesRegex(ValueError, "unexpected format"):
            core.detect_audio_format(b"not audio")

    def test_mutagen_fallback_maps_known_types(self):
        cases = {
            "MP4": "m4a",
            "MP3": "mp3",
            "FLAC": "flac",
            "WAVE": "wav",
        }
        for type_name, expected in cases.items():
            with self.subTest(type_name=type_name):
                with mock.patch(
                    "ximalaya_decrypt.core.mutagen.File",
                    return_value=fake_audio(type_name),
                ):
                    self.assertEqual(core.detect_audio_format(b"\x00" * 16), expected)

    def test_mutagen_fallback_rejects_unknown_type(self):
        with mock.patch(
            "ximalaya_decrypt.core.mutagen.File",
            return_value=fake_audio("OggVorbis"),
        ):
            with self.assertRaisesRegex(ValueError, "unexpected format OggVorbis"):
                core.detect_audio_format(b"\x00" * 16)

    def test_mutagen_fallback_rejects_unparsed_audio(self):
        with mock.patch("ximalaya_decrypt.core.mutagen.File", return_value=None):
            with self.assertRaisesRegex(ValueError, "unexpected format unknown"):
                core.detect_audio_format(b"\x00" * 16)


class ReplaceInvalidCharsTests(unittest.TestCase):
    def test_replaces_invalid_chars_with_spaces(self):
        result = core.replace_invalid_chars("a/b:c*?.mp3")
        self.assertEqual(result, "a b c .mp3")
        for char in '/\\:*?"<>|':
            self.assertNotIn(char, result)

    def test_prefixes_windows_reserved_device_name(self):
        self.assertEqual(core.replace_invalid_chars("CON"), "_CON")

    def test_blank_and_dot_names_become_unnamed(self):
        self.assertEqual(core.replace_invalid_chars(""), "未命名")
        self.assertEqual(core.replace_invalid_chars("."), "未命名")


class UniqueOutputFileTests(unittest.TestCase):
    def test_appends_suffix_when_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.m4a")
            Path(path).write_bytes(b"x")
            self.assertEqual(
                core.unique_output_file(path),
                os.path.join(tmp, "x (1).m4a"),
            )


class WasmResourceTests(unittest.TestCase):
    def test_wasm_path_exists_in_package(self):
        self.assertTrue(core.wasm_path().is_file())

    def test_validate_wasm_loads_packaged_module(self):
        self.assertIsNone(core.validate_wasm())

    def test_validate_wasm_raises_for_invalid_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_wasm = Path(tmp) / "bad.wasm"
            bad_wasm.write_bytes(b"not wasm")
            with mock.patch(
                "ximalaya_decrypt.core.wasm_path", return_value=bad_wasm
            ):
                with self.assertRaises(Exception):
                    core.validate_wasm()


if __name__ == "__main__":
    unittest.main()
