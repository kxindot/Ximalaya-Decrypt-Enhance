from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class GuiWrapperTests(unittest.TestCase):
    def test_main_wrapper_keeps_gui_entry(self):
        text = (ROOT / "main.py").read_text(encoding="utf-8")
        for needle in ("def select_file", "def select_directory", "def main_loop",
                       "欢迎使用喜马拉雅音频解密工具", "请输入选项", "按回车键退出窗口",
                       "from ximalaya_decrypt.core import decrypt_xm_file"):
            self.assertIn(needle, text)

    def test_rename_wrapper_keeps_gui_entry(self):
        text = (ROOT / "rename.py").read_text(encoding="utf-8")
        for needle in ("def main", "强迫症专属重命名工具", "开始强制清洗",
                       "按回车键退出窗口",
                       "from ximalaya_decrypt.rename_core import rename_files"):
            self.assertIn(needle, text)
