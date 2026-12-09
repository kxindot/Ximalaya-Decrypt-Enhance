#!/bin/sh
# xm-decrypt 用户级安装器：安装到 XDG 目录，不修改 shell 启动文件。
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)"
REPO_ROOT="$SCRIPT_DIR"
INSTALL_ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/xm-decrypt"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
VENVS_DIR="$INSTALL_ROOT/venvs"
CURRENT="$INSTALL_ROOT/current"
COMMAND="$BIN_DIR/xm-decrypt"

usage() {
    cat <<'EOF'
用法：sh install.sh [--help|--uninstall]
  默认         安装或升级 xm-decrypt
  --help, -h   显示帮助
  --uninstall  卸载命令与隔离环境
EOF
}

fail() { printf '错误: %s\n' "$*" >&2; exit 1; }

python_ok() {
    command -v python3 >/dev/null 2>&1 || return 1
    python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'
}

install_main() {
    mkdir -p "$VENVS_DIR" "$BIN_DIR"
    venv_dir="$(mktemp -d "$VENVS_DIR/venv.XXXXXX")"
    success=0
    current_new=0
    cleanup() {
        if [ "$success" -ne 1 ]; then
            rm -rf "$venv_dir"
            [ "$current_new" -ne 1 ] || rm -f "$CURRENT.new"
        fi
    }
    trap cleanup 0
    trap 'exit 1' 1 2 15

    if python_ok; then
        python3 -m venv "$venv_dir" || fail "创建 Python 环境失败；请确认 python3 -m venv 可用"
        "$venv_dir/bin/python" -m pip install "$REPO_ROOT" || fail "安装依赖失败；请检查网络 / PyPI 访问后重试"
    elif command -v uv >/dev/null 2>&1; then
        uv venv --python 3.12 "$venv_dir" || fail "uv 无法获取 Python 3.12；请检查网络或安装 Python 3.10+ 后重试"
        uv pip install --python "$venv_dir/bin/python" "$REPO_ROOT" || fail "安装依赖失败；请检查网络 / PyPI 访问后重试"
    else
        fail "系统 Python 低于 3.10，且未找到 uv；请安装 Python 3.10+ 或 uv 后重试"
    fi

    # 新环境先通过版本冒烟，成功后才允许切换 current。
    "$venv_dir/bin/xm-decrypt" --version >/dev/null || fail "安装后冒烟校验失败；未切换命令，请检查安装日志"

    if [ -e "$COMMAND" ] || [ -L "$COMMAND" ]; then
        target="$(readlink "$COMMAND" 2>/dev/null || true)"
        case "$target" in
            "$INSTALL_ROOT"/*|"$CURRENT"/*) ;;
            *) fail "命令已存在且不指向本安装器：$COMMAND" ;;
        esac
    fi

    old_target=""
    if [ -L "$CURRENT" ]; then
        old_target="$(readlink "$CURRENT")"
    fi
    ln -sfn "$venv_dir" "$CURRENT.new"
    current_new=1
    # 目标为「指向目录的符号链接」时，mv 会把源移入其内部；先移除旧链接，
    # 再让 mv 以 rename 语义把 CURRENT.new 原子换到 CURRENT。
    rm -f "$CURRENT"
    if ! mv -f "$CURRENT.new" "$CURRENT"; then
        [ -n "$old_target" ] && ln -sfn "$old_target" "$CURRENT" || true
        fail "切换 current 失败；请检查 $INSTALL_ROOT 的权限后重试"
    fi
    if [ ! -L "$COMMAND" ]; then
        ln -sfn "$CURRENT/bin/xm-decrypt" "$COMMAND" || { rm -f "$CURRENT"; fail "创建命令符号链接失败；请检查 $BIN_DIR 的权限"; }
    fi

    success=1
    trap - 0 1 2 15
    find "$VENVS_DIR" -mindepth 1 -maxdepth 1 -type d ! -path "$venv_dir" -exec rm -rf {} + 2>/dev/null || true

    case ":$PATH:" in
        *":$BIN_DIR:"*) ;;
        *) printf '提示：%s 不在 PATH，请执行 export PATH="%s:$PATH"\n' "$BIN_DIR" "$BIN_DIR" ;;
    esac
    printf '安装完成：%s\n' "$COMMAND"
}

uninstall_main() {
    if [ -L "$COMMAND" ]; then
        target="$(readlink "$COMMAND")"
        case "$target" in
            "$INSTALL_ROOT"/*) rm -f "$COMMAND" ;;
            *) printf '警告：%s 不指向本安装器，跳过\n' "$COMMAND" >&2 ;;
        esac
    fi
    rm -f "$CURRENT"
    rm -rf "$VENVS_DIR"
    rmdir "$INSTALL_ROOT" 2>/dev/null || true
    printf '卸载完成\n'
}

case "${1:-}" in
    --help|-h) usage ;;
    --uninstall) uninstall_main ;;
    "") install_main ;;
    *) fail "未知参数：$1（可用 --help / --uninstall）" ;;
esac
