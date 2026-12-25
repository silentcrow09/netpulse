#!/usr/bin/env bash
# NetPulse Linux 构建脚本 (v1.29.0) — 与 build_exe.ps1 (Windows) 对应
#
# 依赖:
#   python3 (>=3.9)
#   pyinstaller   — pip install pyinstaller (或 apt 无包时走 pip)
#   scapy(可选)   — apt install python3-scapy (DHCP 完整检测/二层抓包需 root)
#
# 产物: dist/NetPulse (单文件, 拷走即用)
#
# 运行时说明:
#   - GUI: 有 pywebview(GTK) 时原生窗口; 否则自动回落 Chromium --app /
#     默认浏览器 (无需额外安装)
#   - Ookla 测速: 把官方 CLI 二进制命名为 speedtest 放本目录 speedtest/ 下
#     (或 PATH), 缺失时自动用内置 HTTP 测速
#   - iperf3: 系统包管理器安装 (apt install iperf3), 不自动下载
#   - 报告目录: 程序所在目录/reports/, 只读安装位置回退 XDG_DATA_HOME

set -euo pipefail
cd "$(dirname "$0")"

# 可通过 PY=/path/to/python3 ./build_linux.sh 指定解释器 (默认 python3)
PY="${PY:-python3}"
if ! $PY -c "import sys; assert sys.version_info >= (3, 9)" 2>/dev/null; then
    echo "✗ 需要 Python >= 3.9" >&2
    exit 1
fi

if ! $PY -m PyInstaller --version >/dev/null 2>&1; then
    echo "✗ 缺 pyinstaller: pip install pyinstaller (或 pip install --user pyinstaller)" >&2
    exit 1
fi

echo "── 清理旧构建 ──"
rm -rf build/pyi-linux dist/NetPulse

echo "── PyInstaller 单文件打包 ──"
# --specpath 会让 --add-data 相对路径按 spec 目录解析, 这里用绝对路径
$PY -m PyInstaller --onefile --clean -y \
    --name NetPulse \
    --distpath dist \
    --workpath build/pyi-linux \
    --specpath build/pyi-linux \
    --add-data "$PWD/netpulse.ico:." \
    netpulse.py

echo "── 完成 ──"
ls -lh dist/NetPulse
echo "试跑: ./dist/NetPulse --list"
