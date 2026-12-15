# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all

# NETPULSE_ARCH=x86 (GitHub Actions / 手动) 时构建 32 位版:
# 产物 NetPulse_x86.exe, 不打包 speedtest.exe — Ookla 官方无 win32 版,
# 内置 HTTP 多连接测速不受影响, --speedtest-net 对照测速自动降级跳过
IS_X86 = os.environ.get('NETPULSE_ARCH', '') == 'x86'

# EXE 图标 (C 方案「结论仪表」): 与 GUI favicon / 顶栏 .g-mark 同源,
# 由 tests/_make_favicon.py --out netpulse.ico 生成 (7 尺寸 PNG-in-ICO)。
# SPECPATH 是 PyInstaller 注入的 spec 目录; build_exe.ps1 带 --specpath build
# 时它指向 build/, 所以再用 cwd (仓库根) 兜底一次。文件缺失就传 None 退回
# 默认图标 —— 图标是资产不是依赖, 不能因为它让打包失败。
_icon_paths = [os.path.join(os.getcwd(), 'netpulse.ico')]
_spec_dir = globals().get('SPECPATH')
if _spec_dir:
    _icon_paths.insert(0, os.path.join(_spec_dir, 'netpulse.ico'))
_ICON = next((p for p in _icon_paths if os.path.isfile(p)), None)

datas = [] if IS_X86 else [('speedtest/speedtest.exe', 'speedtest')]
# v1.28.0: 桌面窗口图标 —— pywebview 的 winforms 后端用 Icon(path) 设窗口/
# 任务栏图标; 打包后从 sys._MEIPASS\netpulse.ico 取 (与 EXE 图标同源)。
datas += [('netpulse.ico', '.')]
binaries = []
hiddenimports = ['scapy.all']
tmp_ret = collect_all('scapy')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

if not IS_X86:
    # v1.28.0: 原生窗口壳 (pywebview → WebView2)。x86 版面向 Win7, WebView2
    # 已停止支持且 pythonnet 3.x 需 Python>=3.11, x86 构建不打包它 ——
    # 运行时 import 失败自动回落浏览器窗口模式 (功能不丢)。
    # pywebview / pythonnet 自带 PyInstaller hook dirs, 收集 webview 即可。
    try:
        import webview as _webview  # noqa: F401
    except Exception as _e:   # 打包期就拦住, 免得发出"看似正常但没壳"的 Release
        raise SystemExit("x64 打包需要 pywebview (pip install pywebview): %r" % (_e,))
    hiddenimports.append('webview')


a = Analysis(
    ['netpulse.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['cryptography', 'tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='NetPulse_x86' if IS_X86 else 'NetPulse',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    # v1.28.0: 窗口化构建 (双击不再先弹控制台黑框)。CLI 输出由
    # _ensure_console_stdio 从终端启动时接回祖先控制台 / 保持重定向管道。
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_ICON,
)
