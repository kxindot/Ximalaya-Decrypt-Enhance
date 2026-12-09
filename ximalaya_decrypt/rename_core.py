import os
import re
from dataclasses import dataclass, field

SUPPORTED_EXTS = {".mp3", ".m4a", ".flac", ".wav"}


@dataclass
class RenameReport:
    scanned: int = 0
    successes: list[tuple[str, str]] = field(default_factory=list)
    failures: list[tuple[str, str]] = field(default_factory=list)


def rename_files(folder: str) -> RenameReport:
    """扫描 folder 第一层，返回 RenameReport。"""
    report = RenameReport()
    files = [
        f for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS
    ]
    report.scanned = len(files)
    if not files:
        return report

    planned = {}
    for filename in files:
        name_without_ext, ext = os.path.splitext(filename)

        # 1. 无论有没有 [0001] 这种旧前缀，先把它扒掉，还原成最原始的名字
        raw_name = re.sub(r'^\[\d+\]\s*', '', name_without_ext)

        # 2. 从原始名字里找到真正的集数数字
        match = re.search(r'\d+', raw_name)
        if not match:
            continue  # 如果连原本名字里都没数字，就跳过

        ep_num = int(match.group())

        # 3. 把原始名字里的这个数字（以及前后的空格）删掉
        clean_name = re.sub(r'\s*\d+\s*', ' ', raw_name, count=1).strip()

        # 4. 组装新名字：全新的补零前缀 + 干净名字 + 后缀
        new_filename = f"[{ep_num:04d}] {clean_name}{ext}"

        # 如果清洗后发现名字没变，说明已经是最完美的状态了，跳过
        if filename == new_filename:
            continue

        planned[filename] = new_filename

    source_names = {os.path.normcase(name) for name in planned}
    destinations = set()
    for filename in list(planned):
        new_filename = planned[filename]
        normalized_new = os.path.normcase(new_filename)
        if normalized_new in destinations or (
            normalized_new != os.path.normcase(filename)
            and normalized_new not in source_names
            and os.path.exists(os.path.join(folder, new_filename))
        ):
            report.failures.append(
                (filename, f"目标文件名已存在或重复: {new_filename}")
            )
            del planned[filename]
            continue
        destinations.add(normalized_new)

    # 两阶段改名，避免源名与目标名互相覆盖。
    temp_paths = {}
    for filename, new_filename in planned.items():
        old_path = os.path.join(folder, filename)
        temp_path = old_path + ".ximalaya-renaming-tmp"
        suffix = 1
        while os.path.exists(temp_path):
            temp_path = f"{old_path}.ximalaya-renaming-tmp-{suffix}"
            suffix += 1
        try:
            os.rename(old_path, temp_path)
            temp_paths[filename] = (temp_path, new_filename)
        except Exception as e:
            report.failures.append((filename, str(e)))

    for filename, (temp_path, new_filename) in temp_paths.items():
        new_path = os.path.join(folder, new_filename)

        try:
            os.rename(temp_path, new_path)
            report.successes.append((filename, new_filename))
        except Exception as e:
            report.failures.append((filename, str(e)))

    return report
