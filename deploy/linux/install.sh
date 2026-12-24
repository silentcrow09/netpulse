#!/usr/bin/env bash
# NetPulse Linux 用户级安装 (v1.29.0) — 与 deploy/install.ps1 (Windows) 对应
#
# 用法: 先构建 (./build_linux.sh), 再:
#   ./deploy/linux/install.sh [dist/NetPulse 路径]
#
# 安装内容 (全部用户级, 无需 sudo):
#   ~/.local/bin/netpulse          单文件可执行
#   ~/.local/share/icons/hicolor/256x256/apps/netpulse.png   图标 (best effort)
#   ~/.local/share/applications/netpulse.desktop             桌面项
#   报告/状态目录: 首次运行按 XDG 落 ~/.local/share/NetPulse/
#
# 卸载:
#   rm ~/.local/bin/netpulse \
#      ~/.local/share/applications/netpulse.desktop \
#      ~/.local/share/icons/hicolor/256x256/apps/netpulse.png
#   update-desktop-database ~/.local/share/applications 2>/dev/null

set -euo pipefail
BIN_SRC="${1:-dist/NetPulse}"

if [ ! -x "$BIN_SRC" ]; then
    echo "✗ 找不到可执行 $BIN_SRC — 先跑 ./build_linux.sh" >&2
    exit 1
fi

BIN_DST="$HOME/.local/bin"
APP_DST="$HOME/.local/share/applications"
ICO_DST="$HOME/.local/share/icons/hicolor/256x256/apps"
mkdir -p "$BIN_DST" "$APP_DST" "$ICO_DST"

echo "── 安装可执行 ──"
install -m 755 "$BIN_SRC" "$BIN_DST/netpulse"
echo "  $BIN_DST/netpulse"

echo "── 安装图标 (best effort) ──"
# netpulse.ico 内含 PNG 帧; 用 python3 (stdlib 解析 ICO 目录) 抽最大帧
if python3 - "$PWD/netpulse.ico" "$ICO_DST/netpulse.png" <<'PYEOF'
import struct, sys
src, dst = sys.argv[1], sys.argv[2]
data = open(src, "rb").read()
if data[:4] != b"\x00\x00\x01\x00":
    sys.exit(1)                     # 不是 ICO
count = struct.unpack("<H", data[4:6])[0]
best = None
for i in range(count):
    off = 6 + i * 16
    w, h, _, _, planes, bpp, size, offset = struct.unpack(
        "<BBBBHHII", data[off:off + 16])
    if data[offset:offset + 4] == b"\x89PNG" and \
            (best is None or w * h > best[0]):
        best = (w * h, data[offset:offset + size])
if not best:
    sys.exit(1)
open(dst, "wb").write(best[1])
PYEOF
then
    echo "  $ICO_DST/netpulse.png"
else
    echo "  ⚠ 图标提取失败, 桌面项用默认图标 (不影响功能)"
    rm -f "$ICO_DST/netpulse.png"
fi

echo "── 安装桌面项 ──"
sed "s|^Exec=.*|Exec=$BIN_DST/netpulse --gui|" \
    "$(dirname "$0")/netpulse.desktop" > "$APP_DST/netpulse.desktop"
echo "  $APP_DST/netpulse.desktop"

command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database "$APP_DST" 2>/dev/null || true

echo "── 完成 ──"
echo "启动: 应用菜单「NetPulse」或终端 netpulse --gui"
echo "PATH 提示: 若 netpulse 不在 PATH, 确认 ~/.local/bin 已入 PATH"
