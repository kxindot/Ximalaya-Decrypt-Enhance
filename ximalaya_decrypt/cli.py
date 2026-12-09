import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__, core, rename_core


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def _option_args(argv: list[str]) -> list[str]:
    return argv[:argv.index("--")] if "--" in argv else list(argv)


def _json_requested(argv: list[str]) -> bool:
    return "--json" in _option_args(argv)


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _zero_summary() -> dict:
    return {"total": 0, "success": 0, "failed": 0}


def _envelope(command: str, error, summary: dict, files: list, output_dir=None, directory=None) -> dict:
    payload = {
        "command": command,
        "version": __version__,
        "error": error,
        "summary": summary,
        "files": files,
    }
    if command == "decrypt":
        payload["output_dir"] = output_dir
    else:
        payload["directory"] = directory
    return payload


def build_decrypt_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="xm-decrypt",
        description="解密喜马拉雅 XM 文件",
        epilog="子命令: xm-decrypt rename <目录>",
    )
    parser.add_argument("path", help=".xm 文件或目录")
    parser.add_argument("-o", "--output", default=None, help="输出目录")
    parser.add_argument("--rename", action="store_true", help="按 XM 集数生成前缀")
    parser.add_argument("--recursive", action="store_true", help="递归处理子目录")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--quiet", action="store_true", help="抑制非错误输出")
    parser.add_argument(
        "--version",
        action="version",
        version=f"xm-decrypt {__version__}",
        help="显示版本号",
    )
    return parser


def build_rename_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="xm-decrypt rename", description="整理音频文件名")
    parser.add_argument("directory", help="音频目录")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--recursive", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("-o", "--output", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--rename", action="store_true", help=argparse.SUPPRESS)
    return parser


def _global_error(args, message, output_dir=None) -> int:
    print(f"xm-decrypt: error: {message}", file=sys.stderr)
    if args.json:
        _print_json(
            _envelope(
                "decrypt",
                message,
                _zero_summary(),
                [],
                output_dir=str(output_dir) if output_dir else None,
            )
        )
    return 2


def _resolve_output_dir(args) -> Path:
    return (Path(args.output) if args.output else Path.cwd() / "output").resolve()


def _run_decrypt(args) -> int:
    raw_path = Path(args.path)
    if not raw_path.exists():
        return _global_error(args, f"路径不存在: {args.path}")
    if not os.access(raw_path, os.R_OK):
        return _global_error(args, f"路径不可读: {args.path}")
    is_directory = raw_path.is_dir()
    if not is_directory and not raw_path.is_file():
        return _global_error(args, f"路径既不是普通文件也不是目录: {args.path}")
    path = raw_path.resolve()

    if is_directory:
        try:
            candidates = path.rglob("*.xm") if args.recursive else path.glob("*.xm")
            files = sorted(p for p in candidates if p.is_file())
        except OSError as exc:
            return _global_error(args, f"目录无法遍历: {path}: {exc}")
    else:
        files = [path]

    if not files:
        output_dir = _resolve_output_dir(args)
        if not args.json and not args.quiet:
            print("未找到待处理的 .xm 文件")
        if args.json:
            _print_json(
                _envelope(
                    "decrypt",
                    None,
                    _zero_summary(),
                    [],
                    output_dir=str(output_dir),
                )
            )
        return 0

    output_dir = _resolve_output_dir(args)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return _global_error(args, f"无法创建输出目录: {output_dir}: {exc}", output_dir)
    if not output_dir.is_dir() or not os.access(output_dir, os.W_OK):
        return _global_error(args, f"输出目录不可写: {output_dir}", output_dir)

    try:
        core.validate_wasm()
    except Exception as exc:
        return _global_error(args, f"wasm 校验失败: {exc}", output_dir)

    records: list[dict] = []
    success = 0
    failed = 0
    total = len(files)
    for index, file in enumerate(files, 1):
        if not args.json and not args.quiet:
            print(f"[{index}/{total}] 解密: {file}")
        try:
            output = core.decrypt_xm_file(str(file), str(output_dir), args.rename)
        except Exception as exc:
            failed += 1
            records.append(
                {
                    "input": str(file.resolve()),
                    "output": None,
                    "status": "failed",
                    "error": str(exc),
                }
            )
            print(f"xm-decrypt: 解密失败: {file}: {exc}", file=sys.stderr)
        else:
            success += 1
            output_path = str(Path(output).resolve())
            records.append(
                {
                    "input": str(file.resolve()),
                    "output": output_path,
                    "status": "success",
                    "error": None,
                }
            )
            if not args.json and not args.quiet:
                print(f"     -> {output_path}")

    summary = {"total": total, "success": success, "failed": failed}
    if args.json:
        _print_json(
            _envelope(
                "decrypt",
                None,
                summary,
                records,
                output_dir=str(output_dir),
            )
        )
    elif not args.quiet:
        print(f"完成: 共 {total} 个文件，成功 {success} 个，失败 {failed} 个")
    return 1 if failed else 0


def _rename_global_error(args, message, directory=None) -> int:
    print(f"xm-decrypt: error: {message}", file=sys.stderr)
    if args.json:
        _print_json(
            _envelope(
                "rename",
                message,
                _zero_summary(),
                [],
                directory=str(directory) if directory else None,
            )
        )
    return 2


def _run_rename(args) -> int:
    raw_dir = Path(args.directory)
    if not raw_dir.exists():
        return _rename_global_error(args, f"目录不存在: {args.directory}")
    if not os.access(raw_dir, os.R_OK):
        return _rename_global_error(
            args, f"目录不可读: {args.directory}", raw_dir.resolve()
        )
    if not raw_dir.is_dir():
        return _rename_global_error(
            args, f"路径不是目录: {args.directory}", raw_dir.resolve()
        )
    directory = raw_dir.resolve()

    try:
        report = rename_core.rename_files(str(directory))
    except OSError as exc:
        return _rename_global_error(args, f"目录无法遍历: {directory}: {exc}", directory)

    if report.scanned == 0 or (not report.successes and not report.failures):
        if not args.json and not args.quiet:
            print("没有可处理的音频文件")
        if args.json:
            _print_json(
                _envelope(
                    "rename",
                    None,
                    _zero_summary(),
                    [],
                    directory=str(directory),
                )
            )
        return 0

    records: list[dict] = []
    for old, new in report.successes:
        input_path = str((directory / old).resolve())
        output_path = str((directory / new).resolve())
        records.append(
            {
                "input": input_path,
                "output": output_path,
                "status": "success",
                "error": None,
            }
        )
        if not args.json and not args.quiet:
            print(f"改名: {input_path} -> {output_path}")
    for old, reason in report.failures:
        input_path = str((directory / old).resolve())
        records.append(
            {
                "input": input_path,
                "output": None,
                "status": "failed",
                "error": reason,
            }
        )
        print(f"xm-decrypt: 改名失败: {input_path}: {reason}", file=sys.stderr)

    success = len(report.successes)
    failed = len(report.failures)
    summary = {"total": success + failed, "success": success, "failed": failed}
    if args.json:
        _print_json(
            _envelope(
                "rename",
                None,
                summary,
                records,
                directory=str(directory),
            )
        )
    elif not args.quiet:
        print(f"完成: 共 {summary['total']} 个文件，成功 {success} 个，失败 {failed} 个")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = _option_args(argv)
    if "--version" in opts:
        print(f"xm-decrypt {__version__}")
        return 0
    if argv and argv[0] == "rename":
        rename_argv = argv[1:]
        rename_opts = _option_args(rename_argv)
        if "-h" in rename_opts or "--help" in rename_opts:
            build_rename_parser().print_help()
            return 0
        try:
            args = build_rename_parser().parse_args(rename_argv)
        except _UsageError as exc:
            build_rename_parser().print_usage(sys.stderr)
            print(f"xm-decrypt: error: {exc}", file=sys.stderr)
            if _json_requested(rename_argv):
                _print_json(
                    _envelope(
                        "rename",
                        str(exc),
                        _zero_summary(),
                        [],
                        directory=None,
                    )
                )
            return 2
        if args.recursive or args.output is not None or args.rename:
            message = "--recursive / --output / --rename 不适用于 rename 子命令"
            print(f"xm-decrypt: error: {message}", file=sys.stderr)
            if _json_requested(rename_argv):
                _print_json(
                    _envelope(
                        "rename",
                        message,
                        _zero_summary(),
                        [],
                        directory=None,
                    )
                )
            return 2
        return _run_rename(args)
    if "-h" in opts or "--help" in opts:
        build_decrypt_parser().print_help()
        return 0
    if not argv:
        build_decrypt_parser().print_usage(sys.stderr)
        return 2

    parser = build_decrypt_parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        parser.print_usage(sys.stderr)
        print(f"xm-decrypt: error: {exc}", file=sys.stderr)
        if _json_requested(argv):
            _print_json(
                _envelope(
                    "decrypt",
                    str(exc),
                    _zero_summary(),
                    [],
                    output_dir=None,
                )
            )
        return 2
    return _run_decrypt(args)


if __name__ == "__main__":
    raise SystemExit(main())
