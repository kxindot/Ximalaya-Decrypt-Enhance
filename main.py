import os
import glob
import sys
import tkinter as tk
from tkinter import filedialog

from ximalaya_decrypt.core import decrypt_xm_file


def select_file():
    root = tk.Tk()
    root.withdraw()
    file_path = filedialog.askopenfilename()
    root.destroy()
    return file_path


def select_directory():
    root = tk.Tk()
    root.withdraw()
    directory_path = filedialog.askdirectory()
    root.destroy()
    return directory_path


def main_loop():
    while True:
        print("\n" + "="*50)
        print(" 欢迎使用喜马拉雅音频解密工具 (v1.0.7)")
        print(" 核心算法: @sld272 | 维护加强: @a176073240-cmd ")
        print("="*50)
        print("1. 解密单个文件")
        print("2. 批量解密文件")
        print("3. 退出")
        choice = input("请输入选项: ")
        
        if choice == "1" or choice == "2":
            if choice == "1":
                files_to_decrypt = [select_file()]
                if files_to_decrypt == [""]:
                    print("检测到文件选择窗口被关闭")
                    continue
            elif choice == "2":
                dir_to_decrypt = select_directory()
                if dir_to_decrypt == "":
                    print("检测到目录选择窗口被关闭")
                    continue
                files_to_decrypt = glob.glob(os.path.join(dir_to_decrypt, "*.xm"))
                
            total_files = len(files_to_decrypt)
            if total_files == 0:
                print("未找到待处理的 .xm 文件！")
                continue
                
            print("\n请选择是否需要在文件名前面加上序号（按顺序重命名）：")
            print("1. 不进行按顺序重命名 (输出例如：马拉车.m4a)")
            print("2. 进行按顺序重命名   (输出例如：0204 - 马拉车.m4a)")
            rename_choice = input("请输入 (1/2): ")
            do_rename = (rename_choice == "2")

            print("\n请选择是否需要设置输出路径：（不设置默认为本程序目录下的output文件夹）")
            print("1. 设置输出路径")
            print("2. 不设置输出路径")
            out_choice = input("请输入 (1/2): ")
            
            if out_choice == "1":
                output_path = select_directory()
                if output_path == "":
                    print("检测到目录选择窗口被关闭")
                    continue
            else:
                output_path = os.path.join(os.getcwd(), "output")
                
            if not os.path.exists(output_path):
                os.makedirs(output_path)

            success_count = 0
            failed_list = []
            
            print(f"\n🚀 开始火力全开处理，共 {total_files} 个文件...")
            print("（运行期间将隐藏成功提示，保持静默，请耐心等待进度条走完）\n")
            
            for i, file in enumerate(files_to_decrypt, 1):
                file_name = os.path.basename(file)
                
                print(f"\r⏳ 正在解密进度: [ {i} / {total_files} ]", end="", flush=True)
                
                try:
                    if os.path.getsize(file) == 0:
                        raise Exception("文件大小为 0KB (空文件)")
                        
                    decrypt_xm_file(file, output_path, do_rename)
                    success_count += 1
                except Exception as e:
                    failed_list.append((file_name, str(e)))
            
            print("\n\n" + "="*50)
            print(" 📊 解密任务分类报告")
            print("="*50)
            
            print(f"✅ 完美解密文件: {success_count} 个")
            
            if failed_list:
                print(f"\n🚨 智能拦截残次品/失败: {len(failed_list)} 个，清单如下：")
                print("-" * 45)
                for fail_name, reason in failed_list:
                    print(f"❌ {fail_name}")
                    print(f"   -> 状态: {reason}")
                print("-" * 45)
                print("\n💡 提示：请根据以上清单，回客户端重新下载这几个文件即可。")
            else:
                print("\n🎉 恭喜！本次转码零失误，全部完美保存！")
            
            print("="*50)
            
        elif choice == "3":
            sys.exit()
        else:
            print("输入错误，请重新输入！")

if __name__ == "__main__":
    try:
        main_loop()
    except Exception as e:
        print(f"\n\n🚨 哎呀！程序发生了意外的崩溃！")
        print(f"崩溃原因: {e}")
    finally:
        input("\n按回车键退出窗口...")
