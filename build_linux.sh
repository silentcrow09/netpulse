#!/usr/bin/env bash
# NetPulse Linux 构建脚本 (v1.29.0 起; v1.29.6 改为官方 Release 的**唯一** Linux 构建入口)
#
# 本脚本是 Linux 产物的唯一构建入口: 官方 Release (GitHub Actions 的 build-linux
# job) 与本地自测跑的是**同一个脚本**。此前 CI 在 release.yml 里内联了自己的
# PyInstaller 命令, 两处命令各写一份 → 必然漂移: v1.29.2~v1.29.5 的官方 Linux 包
# **不含 pywebview** (GUI 退回 Chromium --app 浏览器窗口), 而本机 build_linux.sh
# 打出的含 pywebview (原生 GTK 窗口) —— 同一个产品两种形态。
#
# 产物: dist/NetPulse-linux-x64 (单文件, 拷走即用)
#
# 依赖:
#   python3 >= 3.9   (Debian 13 自带 3.13)
#   pyinstaller      (pip install pyinstaller)
#   pywebview        (pip install pywebview)   ← 原生 GTK 窗口; 缺了会退回浏览器形态
#   PyGObject + GTK3 + WebKit2GTK (系统包, 见下方「依赖自检」给出的 apt 命令)
#   scapy (可选)     (apt install python3-scapy; 缺了只影响 DHCP 完整检测 / 二层抓包)
#
# 运行时依赖 (v1.29.6 起写明): 产物内含 GTK3 及其 typelib, 但 **WebKit2GTK 的
# typelib 与共享库来自宿主机** → 目标机需装:
#   Debian/Ubuntu: apt install gir1.2-webkit2-4.1 libwebkit2gtk-4.1-0
# (Ubuntu 22.04 及更早只有 webkit2gtk-4.0 → 那类机器只能走浏览器形态)
#
# 用法:
#   ./build_linux.sh                 # 用 python3
#   PY=/path/to/python3 ./build_linux.sh
set -euo pipefail
cd "$(dirname "$0")"

OUT_NAME="NetPulse-linux-x64"

# 可通过 PY=/path/to/python3 ./build_linux.sh 指定解释器 (默认 python3)
PY="${PY:-python3}"

echo "── 依赖自检 ──"
if ! $PY -c "import sys; assert sys.version_info >= (3, 9)" 2>/dev/null; then
    echo "✗ 需要 Python >= 3.9" >&2
    exit 1
fi
if ! $PY -m PyInstaller --version >/dev/null 2>&1; then
    echo "✗ 缺 pyinstaller: pip install pyinstaller (或 pip install --user pyinstaller)" >&2
    exit 1
fi

# 缺依赖 → 给出**可执行**的安装命令, 不只报缺什么
need_pkgs=()
# pywebview 决定 GUI 形态: 缺了构建出来的包只能开浏览器窗口, 与官方/本地形态不一致
if ! $PY -c "import webview" >/dev/null 2>&1; then
    need_pkgs+=("pywebview")
fi
# PyGObject + GTK3: pywebview 的 GTK 后端靠它; 缺了起不了原生窗口
if ! $PY -c "import gi; gi.require_version('Gtk', '3.0')" >/dev/null 2>&1; then
    need_pkgs+=("python3-gi libgtk-3-0")
fi
# WebKit2GTK 的 typelib 与共享库**不进包** (宿主提供), 宿主机必须有, 否则窗口起不来
# (Debian 13 的文件名是 WebKit2-4.1.typelib; 用通配避开发行版间的命名差异)
if ! ls /usr/lib/*/girepository-1.0/WebKit*-4.1.typelib >/dev/null 2>&1; then
    need_pkgs+=("gir1.2-webkit2-4.1")
fi
if [ ${#need_pkgs[@]} -gt 0 ]; then
    echo "✗ 缺依赖: ${need_pkgs[*]}" >&2
    echo "  Debian/Ubuntu 系统包:" >&2
    echo "    sudo apt install python3-gi python3-gi-cairo libgtk-3-0 gir1.2-webkit2-4.1" >&2
    echo "  pip 侧:" >&2
    echo "    $PY -m pip install pywebview pyinstaller" >&2
    exit 1
fi
echo "  ✓ python $($PY -V 2>&1 | cut -d' ' -f2) · pyinstaller $($PY -m PyInstaller --version 2>/dev/null | cut -d' ' -f2) · pywebview ✓ · GTK3 ✓ · WebKit2GTK ✓"

# speedtest (Ookla 官方 CLI): 目录被 gitignore, 仓库里没有; 有就打包, 没有就跳过
# (缺失时测速模块自动退回内置 HTTP 测速)
# 判据用 **ELF 魔数** 而不是「文件存在」: 本地 speedtest/ 里可能躺着占位脚本
# (如 `#!/bin/sh; exit 0`), 把它打进产物 → 测速拿到一个什么都不做的二进制,
# 报「测速失败」而读者以为是网络问题。占位文件一律跳过。
SPEEDTEST_ARGS=()
if [ -f "$PWD/speedtest/speedtest" ] \
   && [ "$(head -c 4 "$PWD/speedtest/speedtest" 2>/dev/null | od -An -tx1 | tr -d ' \n')" = "7f454c46" ]; then
    SPEEDTEST_ARGS=(--add-data "$PWD/speedtest/speedtest:speedtest")
    echo "  ✓ speedtest 已就位 ($(wc -c < speedtest/speedtest) bytes, ELF)"
else
    echo "  · speedtest/ 里没有可用的 ELF 二进制 → 不打包 (测速将走内置 HTTP 兜底)"
fi

echo "── 清理旧构建 ──"
rm -rf build/pyi-linux "dist/$OUT_NAME"

echo "── PyInstaller 单文件打包 ──"
# --specpath 会让 --add-data 相对路径按 spec 目录解析 → 路径一律写绝对
$PY -m PyInstaller --onefile --clean -y \
    --name "$OUT_NAME" \
    --distpath dist \
    --workpath build/pyi-linux \
    --specpath build/pyi-linux \
    --add-data "$PWD/netpulse.ico:." \
    ${SPEEDTEST_ARGS[@]+"${SPEEDTEST_ARGS[@]}"} \
    "$PWD/netpulse.py"

echo "── 完成 ──"
ls -lh "dist/$OUT_NAME"
echo "试跑: ./dist/$OUT_NAME --list"
echo "装到本机: install -m 755 dist/$OUT_NAME ~/.local/bin/netpulse"
