import tkinter as tk
from tkinter import filedialog

from ximalaya_decrypt.rename_core import rename_files


def main():
    root = tk.Tk()
    root.withdraw()
    print("==================================================")
    print(" 强迫症专属重命名工具 (终极版：无视旧前缀，强制清理)")
    print("==================================================")
    print("请在弹出的窗口中选择你的音频文件夹...")
    folder_path = filedialog.askdirectory()

    if not folder_path:
        print("已取消操作：未选择文件夹。")
        input("\n按回车键退出窗口...")
        return

    report = rename_files(folder_path)

    if report.scanned == 0:
        print("没有在选择的文件夹里找到音频文件哦！")
        input("\n按回车键退出窗口...")
        return

    print(f"\n扫描到 {report.scanned} 个文件，开始强制清洗...\n")

    # ---------------- 打印结果汇总 ----------------
    print("="*50)
    print(f"处理完成！共成功修改 {len(report.successes)} 个文件。")
    print("="*50)

    if report.successes:
        print("\n【成功清单】:")
        for old_name, new_name in report.successes:
            print(f"  ✓ {old_name}  ==>  {new_name}")

    if report.failures:
        print("\n【失败清单】:")
        for old_name, reason in report.failures:
            print(f"  × {old_name} (原因: {reason})")

    # 结束拦截，等待用户按回车关闭窗口
    input("\n任务结束，请按回车键退出窗口...")

if __name__ == "__main__":
    main()
