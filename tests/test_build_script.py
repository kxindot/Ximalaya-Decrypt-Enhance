from pathlib import Path
import unittest

class BuildScriptTests(unittest.TestCase):
    def setUp(self):
        self.script = (Path(__file__).resolve().parents[1] / "build_exe.ps1").read_text(encoding="utf-8")

    def test_packages_wasm_from_package_data(self):
        self.assertIn("ximalaya_decrypt/data/xm_encryptor.wasm;ximalaya_decrypt/data", self.script)

    def test_no_python_magic_binary_dependency(self):
        self.assertNotIn("python-magic-bin", self.script)

    def test_keeps_output_names(self):
        self.assertIn("--name Ximalaya-Decrypt", self.script)
        self.assertIn("--name Ximalaya-Rename", self.script)
