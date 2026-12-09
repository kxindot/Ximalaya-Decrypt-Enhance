#!/bin/sh
# install.sh 冒烟测试：全程隔离 HOME / XDG 目录，绝不写入真实用户目录。
set -eu

REPO_ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)"
ORIGINAL_PATH="$PATH"
TMP_BASE="${TMPDIR:-/tmp}"
TMP_BASE="${TMP_BASE%/}"
TMP="$(mktemp -d "$TMP_BASE/xm-decrypt-smoke.XXXXXX")"
cleanup() { rm -rf "$TMP"; }
trap cleanup 0
trap 'exit 1' 1 2 15

HOME="$TMP/home"
XDG_DATA_HOME="$TMP/data"
XDG_BIN_HOME="$TMP/bin"
mkdir -p "$HOME" "$XDG_DATA_HOME" "$XDG_BIN_HOME"
export HOME XDG_DATA_HOME XDG_BIN_HOME
export PATH="$XDG_BIN_HOME:$ORIGINAL_PATH"
# 让 uv 的解释器与下载缓存也落在临时目录内，避免触碰真实 HOME。
export UV_PYTHON_INSTALL_DIR="$TMP/uv-python"
export UV_CACHE_DIR="$TMP/uv-cache"

INSTALL_ROOT="$XDG_DATA_HOME/xm-decrypt"
VENVS_DIR="$INSTALL_ROOT/venvs"
CURRENT="$INSTALL_ROOT/current"
COMMAND="$XDG_BIN_HOME/xm-decrypt"

note() { printf '== %s\n' "$*"; }
fail() {
    printf '失败：%s\n' "$*" >&2
    exit 1
}

check_version() {
    _version="$("$1" --version 2>/dev/null)" || fail "命令无法运行：$1"
    [ "$_version" = "xm-decrypt 1.0.7" ] || fail "版本输出不符：$_version"
}

assert_absent() {
    [ ! -e "$1" ] && [ ! -L "$1" ] || fail "路径不应存在：$1"
}

case "$HOME" in
    "$TMP"/*) ;;
    *) fail "HOME 未被隔离：$HOME" ;;
esac

# ---- 首次安装 -----------------------------------------------------------
note "首次安装（隔离 HOME/XDG）"
sh "$REPO_ROOT/install.sh" >"$TMP/install.out" 2>"$TMP/install.err" \
    || { cat "$TMP/install.err" >&2; fail "首次安装失败"; }
check_version "$COMMAND"
[ -L "$CURRENT" ] || fail "current 不是符号链接：$CURRENT"
case "$(readlink "$CURRENT")" in
    "$VENVS_DIR"/*) ;;
    *) fail "current 未指向版本化环境：$(readlink "$CURRENT")" ;;
esac
[ "$(readlink "$COMMAND")" = "$CURRENT/bin/xm-decrypt" ] \
    || fail "命令未指向 current/bin/xm-decrypt：$(readlink "$COMMAND")"
for rc in .zshrc .bashrc .profile; do
    assert_absent "$HOME/$rc"
done
old_target="$(readlink "$CURRENT")"

# ---- 重复安装（升级幂等） ----------------------------------------------
note "重复安装"
sh "$REPO_ROOT/install.sh" >"$TMP/reinstall.out" 2>"$TMP/reinstall.err" \
    || { cat "$TMP/reinstall.err" >&2; fail "重复安装失败"; }
check_version "$COMMAND"
[ "$(find "$XDG_BIN_HOME" -mindepth 1 -maxdepth 1 -name xm-decrypt | wc -l | tr -d ' ')" = "1" ] \
    || fail "命令目录出现多个 xm-decrypt"
[ "$(find "$VENVS_DIR" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')" = "1" ] \
    || fail "升级后旧版本环境未清理"
new_target="$(readlink "$CURRENT")"
[ "$new_target" != "$old_target" ] || fail "升级后 current 未切换"
assert_absent "$old_target"

# ---- 卸载 ---------------------------------------------------------------
note "卸载"
touch "$HOME/audio.m4a"
sh "$REPO_ROOT/install.sh" --uninstall >"$TMP/uninstall.out" 2>"$TMP/uninstall.err" \
    || { cat "$TMP/uninstall.err" >&2; fail "卸载失败"; }
assert_absent "$COMMAND"
assert_absent "$CURRENT"
assert_absent "$INSTALL_ROOT"
[ -f "$HOME/audio.m4a" ] || fail "卸载删除了用户音频"
sh "$REPO_ROOT/install.sh" --uninstall >/dev/null 2>&1 \
    || fail "重复卸载未返回 0"
for rc in .zshrc .bashrc .profile; do
    assert_absent "$HOME/$rc"
done

# ---- PATH 指引（安装仍成功退出 0） -------------------------------------
note "PATH 未配置场景"
P_HOME="$TMP/path-home"
P_DATA="$TMP/path-data"
P_BIN="$TMP/path-bin"
mkdir -p "$P_HOME" "$P_DATA" "$P_BIN"
if ! path_out="$(HOME="$P_HOME" XDG_DATA_HOME="$P_DATA" XDG_BIN_HOME="$P_BIN" \
    PATH="$ORIGINAL_PATH" sh "$REPO_ROOT/install.sh" 2>"$TMP/path.err")"; then
    cat "$TMP/path.err" >&2
    fail "PATH 未配置时安装应成功"
fi
case "$path_out" in
    *'export PATH='*) ;;
    *) fail "安装输出缺少 PATH 指引：$path_out" ;;
esac
check_version "$P_BIN/xm-decrypt"
HOME="$P_HOME" XDG_DATA_HOME="$P_DATA" XDG_BIN_HOME="$P_BIN" \
    PATH="$ORIGINAL_PATH" sh "$REPO_ROOT/install.sh" --uninstall >/dev/null 2>&1 \
    || fail "PATH 场景卸载失败"

# ---- Python <3.10 且无 uv：失败并给指引 --------------------------------
note "Python <3.10 且无 uv"
FAKE="$TMP/fake"
mkdir -p "$FAKE"
printf '#!/bin/sh\nexit 1\n' >"$FAKE/python3"
chmod +x "$FAKE/python3"
N_HOME="$TMP/no-uv-home"
N_DATA="$TMP/no-uv-data"
N_BIN="$TMP/no-uv-bin"
mkdir -p "$N_HOME" "$N_DATA" "$N_BIN"
if HOME="$N_HOME" XDG_DATA_HOME="$N_DATA" XDG_BIN_HOME="$N_BIN" \
    PATH="$FAKE:/usr/bin:/bin" sh "$REPO_ROOT/install.sh" >"$TMP/no-uv.out" 2>"$TMP/no-uv.err"; then
    fail "Python <3.10 且无 uv 时应失败"
fi
grep -q 'Python 3.10+' "$TMP/no-uv.err" || fail "失败信息缺少 Python 3.10+ 指引"
assert_absent "$N_BIN/xm-decrypt"
assert_absent "$N_DATA/xm-decrypt/current"
[ -z "$(find "$N_DATA/xm-decrypt/venvs" -mindepth 1 -maxdepth 1 2>/dev/null)" ] \
    || fail "失败后临时环境未清理"

# ---- Python <3.10 + uv：正常安装走 uv 路径 -----------------------------
note "Python <3.10 + uv 成功路径"
if python3 -c 'import sys; raise SystemExit(0 if sys.version_info < (3, 10) else 1)'; then
    command -v uv >/dev/null 2>&1 || fail "本机 Python <3.10 且缺少 uv，无法覆盖 uv 路径"
    sh "$REPO_ROOT/install.sh" >"$TMP/uv.out" 2>"$TMP/uv.err" \
        || { cat "$TMP/uv.err" >&2; fail "uv 路径安装失败"; }
    check_version "$COMMAND"
    "$CURRENT/bin/python" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' \
        || fail "uv 路径未获得兼容解释器"
    printf '   系统 python3 低于 3.10，uv 获取的解释器：%s\n' "$("$CURRENT/bin/python" --version 2>&1)"
else
    printf '   提示：本机 python3 已为 3.10+，uv 专项路径未单独触发；常规安装由 pip 路径覆盖。\n'
    sh "$REPO_ROOT/install.sh" >"$TMP/uv.out" 2>"$TMP/uv.err" \
        || { cat "$TMP/uv.err" >&2; fail "安装失败"; }
    check_version "$COMMAND"
fi

# ---- 冒烟失败回滚：fresh 不暴露命令 ------------------------------------
note "冒烟失败回滚"
BROKEN="$TMP/broken-repo"
mkdir -p "$BROKEN"
cp -R "$REPO_ROOT/." "$BROKEN/"
rm -rf "$BROKEN/.git"
printf '\nraise RuntimeError("smoke failure")\n' >>"$BROKEN/ximalaya_decrypt/cli.py"
B_HOME="$TMP/broken-home"
B_DATA="$TMP/broken-data"
B_BIN="$TMP/broken-bin"
mkdir -p "$B_HOME" "$B_DATA" "$B_BIN"
if HOME="$B_HOME" XDG_DATA_HOME="$B_DATA" XDG_BIN_HOME="$B_BIN" \
    PATH="$B_BIN:$ORIGINAL_PATH" sh "$BROKEN/install.sh" >"$TMP/broken.out" 2>"$TMP/broken.err"; then
    fail "冒烟校验失败时安装应返回非 0"
fi
grep -q '冒烟校验失败' "$TMP/broken.err" || fail "失败原因不是冒烟校验"
assert_absent "$B_BIN/xm-decrypt"
assert_absent "$B_DATA/xm-decrypt/current"
[ -z "$(find "$B_DATA/xm-decrypt/venvs" -mindepth 1 -maxdepth 1 2>/dev/null)" ] \
    || fail "冒烟失败后临时环境未清理"

# ---- 升级失败保留旧版 ---------------------------------------------------
note "升级失败保留旧版"
upgrade_old_target="$(readlink "$CURRENT")"
if UV_INDEX_URL=http://127.0.0.1:9/simple \
    PIP_INDEX_URL=http://127.0.0.1:9/simple \
    UV_NO_CACHE=1 \
    sh "$REPO_ROOT/install.sh" >"$TMP/upgrade.out" 2>"$TMP/upgrade.err"; then
    fail "依赖索引不可达时升级应失败"
fi
grep -q '安装依赖失败' "$TMP/upgrade.err" || fail "升级失败原因不是依赖安装"
[ "$(readlink "$CURRENT")" = "$upgrade_old_target" ] || fail "升级失败后 current 被切换"
[ -d "$upgrade_old_target" ] || fail "升级失败后旧环境被删除"
check_version "$COMMAND"
[ "$(find "$VENVS_DIR" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')" = "1" ] \
    || fail "升级失败后新增环境未清理"

# ---- 空格 / 非 ASCII / ! 路径 ------------------------------------------
note "空格 / 非 ASCII / ! 路径"
W_HOME="$TMP/weird-home"
W_DATA="$TMP/data dir!非ASCII"
W_BIN="$TMP/bin dir!非ASCII"
mkdir -p "$W_HOME" "$W_DATA" "$W_BIN"
HOME="$W_HOME" XDG_DATA_HOME="$W_DATA" XDG_BIN_HOME="$W_BIN" \
    PATH="$W_BIN:$ORIGINAL_PATH" sh "$REPO_ROOT/install.sh" >"$TMP/weird.out" 2>"$TMP/weird.err" \
    || { cat "$TMP/weird.err" >&2; fail "特殊字符路径安装失败"; }
check_version "$W_BIN/xm-decrypt"
[ -L "$W_DATA/xm-decrypt/current" ] || fail "特殊字符路径下 current 缺失"
HOME="$W_HOME" XDG_DATA_HOME="$W_DATA" XDG_BIN_HOME="$W_BIN" \
    PATH="$W_BIN:$ORIGINAL_PATH" sh "$REPO_ROOT/install.sh" --uninstall >/dev/null 2>&1 \
    || fail "特殊字符路径卸载失败"
assert_absent "$W_BIN/xm-decrypt"
assert_absent "$W_DATA/xm-decrypt/current"

# ---- --help -------------------------------------------------------------
note "--help"
[ -x "$REPO_ROOT/install.sh" ] || fail "install.sh 缺少可执行位"
help_out="$("$REPO_ROOT/install.sh" --help)" || fail "--help 退出码非 0"
case "$help_out" in
    *用法*) ;;
    *) fail "--help 未输出用法：$help_out" ;;
esac

printf '全部通过：install_smoke\n'
