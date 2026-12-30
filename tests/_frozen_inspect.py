# -*- coding: utf-8 -*-
"""PyInstaller 冻结产物的静态检查 (v1.29.6) —— CI「形态统一」闸。

**为什么需要它**: v1.29.2~v1.29.5 的官方 Linux 包不含 pywebview (GUI 退回
Chromium --app 浏览器窗口), 而本机 build_linux.sh 打出的含 pywebview (原生 GTK
窗口) —— 同一个产品两种形态, 而**没有任何测试发现**: 现有测试全是源码级,
产物的「装了什么」没人查。本脚本把「产物里必须有什么」变成可断言的闸。

**typecode 表** (PyInstaller `building/api.py` 的 xformdict, 别读错):
  's' = PYSOURCE(脚本) · 'm' = PYMODULE(已编译模块) · 'b' = EXTENSION/BINARY
  'z' = PYZ · **'x' = DATA(数据文件, 已打进产物)** · 'd' = DEPENDENCY
  · 'Z' = ZIPFILE
  —— **'x' 是 DATA, 不是「被排除」**。pywebview 的 js、gi 的 typelib 这类纯数据
  文件在 TOC 里就是 'x', 且**确实在产物里**。曾把 'x' 当成 excluded, 一路误判成
  「官方包没打包 webview 的 js / 官方包不是原生窗口」, 白折腾三轮 (2026-12-30)。
  判「有没有」要看条目在不在 TOC 里, 不是看 typecode。

检查项:
  1. **原生 GTK 壳**: 包内含 Gtk-3.0.typelib + libgtk-3.so.0 + pywebview 的 js
     (三者齐 = 原生窗口形态; 缺任一 = 退回浏览器形态)
  2. **输入法修复在包内**: 主脚本含 `_gui_linux_gtk_hook_env` (v1.29.5 的修复;
     缺 = 冻结包里输入法会被 PyInstaller 钩子架空, 只能打英文)

用法:
    python3 tests/_frozen_inspect.py dist/NetPulse-linux-x64
退出码 0 = 全过; 1 = 有缺项 (CI 红)。
"""
import os
import struct
import sys
import zlib

MAGIC = b"MEI\014\013\012\013\016"

# typecode → 人话 (只用于展示; 「有没有」的判据是条目在不在 TOC 里)
TYPE_NAMES = {b"s": "脚本", b"s1": "脚本", b"s2": "脚本", b"m": "模块",
              b"b": "二进制", b"x": "数据(DATA, 已打包)", b"d": "依赖",
              b"z": "PYZ", b"Z": "ZIP", b"a": "PKG", b"n": "符号链接"}

# 产物里必须有的东西 (原生 GTK 窗口形态)
REQUIRED_FILES = (
    "gi_typelibs/Gtk-3.0.typelib",   # GTK3 的 GObject introspection 类型库
    "libgtk-3.so.0",                 # GTK3 本体
    "webview/js/api.js",              # pywebview 的页面桥 → 原生窗口壳
)
# 主脚本里必须有的字符串 (v1.29.5 输入法修复)
REQUIRED_SCRIPT_STRINGS = (
    "_gui_linux_gtk_hook_env",       # 拆 PyInstaller 的 GTK_EXE_PREFIX 钩子
    "_gui_linux_gtk_hook_fix",
)


def _entries(blob):
    """解出 CArchive 的 TOC: [(name, dataoffset, csize, usize, compressed, type)]"""
    c = blob.rfind(MAGIC)
    if c < 0:
        raise SystemExit("✗ 不是 PyInstaller onefile 产物 (未找到 cookie)")
    magic, len_pkg, toc, toc_len, _pyver, _lib = struct.unpack(
        "!8sIIii64s", blob[c:c + 88])
    overlay = len(blob) - (len_pkg + (len(blob) - c - 88))
    data = blob[overlay + toc: overlay + toc + toc_len]
    out = []
    p = 0
    while p + 18 <= len(data):
        es, ep, cs, us, cf, ct = struct.unpack("!iIIIBc", data[p:p + 18])
        if es <= 0 or p + es > len(data):
            break
        out.append((data[p + 18:p + es].rstrip(b"\0").decode("utf-8", "replace"),
                    ep, cs, us, cf, ct))
        p += es
    return overlay, out


def _script_bytes(blob, overlay, entries):
    """取主脚本 (entry 名 'netpulse') 的解压后字节。"""
    best = None
    for name, ep, cs, us, cf, _ct in entries:
        if name in ("netpulse", "NetPulse", "__main__"):
            best = (ep, cs, cf)
            break
    if best is None:
        # 退化: 取所有 script 型里最大的
        cands = [(us, ep, cs, cf) for n, ep, cs, us, cf, _ct in entries
                 if n.endswith(".py") or n in ("netpulse",)]
        if not cands:
            return None
        _us, ep, cs, cf = max(cands)
        best = (ep, cs, cf)
    ep, cs, cf = best
    raw = blob[overlay + ep: overlay + ep + cs]
    if cf:
        raw = zlib.decompress(raw)
    return raw


def main():
    if len(sys.argv) < 2:
        print("用法: python3 tests/_frozen_inspect.py <产物路径>", file=sys.stderr)
        return 2
    path = sys.argv[1]
    if not os.path.isfile(path):
        print("✗ 产物不存在: %s" % path, file=sys.stderr)
        return 1
    blob = open(path, "rb").read()
    overlay, entries = _entries(blob)

    ok = True
    print("产物: %s (%.1f MB, %d 个归档条目)" % (
        path, len(blob) / 1048576.0, len(entries)))
    print("── 原生 GTK 窗口形态 ──")
    for want in REQUIRED_FILES:
        hit = None
        for n, _ep, _cs, _us, _cf, ct in entries:
            if want.lower() == n.lower():
                hit = ct
                break
        if hit is None:
            ok = False
            print("  ✗ 缺 %s (TOC 里没有这个条目 → 确实没进产物)" % want)
        else:
            print("  ✓ %s (%s)" % (want, TYPE_NAMES.get(hit, hit.decode())))
    if not any(n.startswith("webview/") for n, _e, _c, _u, _f, _t in entries):
        ok = False
        print("  ✗ 缺 webview/* —— 包内无 pywebview 的实际内容, "
              "GUI 会退回浏览器窗口")

    print("── 输入法修复在包内 ──")
    script = _script_bytes(blob, overlay, entries)
    if script is None:
        ok = False
        print("  ✗ 找不到主脚本")
    else:
        for want in REQUIRED_SCRIPT_STRINGS:
            hit = want.encode() in script
            ok = ok and hit
            print("  %s %s" % ("✓ 有" if hit else "✗ 缺", want))

    print("── 结论: %s ──" % ("全部通过" if ok else "有缺项"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
