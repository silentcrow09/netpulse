# -*- coding: utf-8 -*-
"""v1.29.5: PyInstaller GTK 钩子架空输入法 —— 冻结包回归测试。

实机 (KDE/Wayland, 2026-12-30): v1.29.3 的 `_gui_linux_ime_env` 在冻结包上
无效 —— GTK_IM_MODULE=fcitx5 已补进进程环境, 但 GTK 进程里一个 IM 模块都没
加载 (im-fcitx5 / im-xim / im-ibus 全没有), get_context_id() ==
gtk-im-context-simple。根因: PyInstaller 的运行时钩子 pyi_rth_gtk 在冻结进程
里设 GTK_EXE_PREFIX=_MEIPASS, GTK3 据此去 <_MEIPASS>/lib/gtk-3.0/3.0.0/
immodules.cache 找模块表 (包里没有, strace 实证 ENOENT) → 模块表为空 →
GTK_IM_MODULE 设成什么都没用。应用环境 48 个变量留一法二分, 只有去掉
GTK_EXE_PREFIX 才恢复; 与包内库文件无关 (去掉 LD_LIBRARY_PATH 用系统库照样坏)。

本组测试锁:
  1. 钩子修正的纯函数: 钩子签名 (值 == _MEIPASS) 才删, 用户自设的值不动;
     非冻结运行不动环境; GTK_IM_MODULE_FILE 只在未显式设置且候选存在时补;
  2. 修正排在「显式设置 GTK_IM_MODULE → 尊重」的提前返回**之前** ——
     显式设置的模块名同样需要模块表才解析得到;
  3. **行为级回归** (真 GTK3, 子进程): 模拟冻结环境 (GTK_EXE_PREFIX 指向一个
     没有 immodules.cache 的目录) 下跑 `_gui_linux_ime_env()`, GTK 必须能把
     GTK_IM_MODULE 解析到对应模块而不是退到 gtk-im-context-simple。同一天平下
     先跑一遍**不修**的对照组, 证明模拟环境确实复现了故障 —— 否则修复组通过
     也是假覆盖。v1.29.2/1.29.3 的测试全是纯映射 + 源码级接线闸, 测不到冻结
     进程的运行时环境, 所以前两轮修复都是「源码运行验证通过、冻结包照样坏」。
"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np

MEIPASS = "/tmp/_MEIfake"
CACHE_REL = os.path.join("gtk-3.0", "3.0.0", "immodules.cache")


class TestGtkHookFixPure(unittest.TestCase):
    """_gui_linux_gtk_hook_fix(): 纯函数, 任何平台都可测。"""

    def test_hook_signature_removed(self):
        """钩子写入的值 == _MEIPASS → 从环境删除。"""
        fix = np._gui_linux_gtk_hook_fix({"GTK_EXE_PREFIX": MEIPASS}, MEIPASS,
                                         exists=lambda p: False)
        self.assertEqual(fix, {"GTK_EXE_PREFIX": None})

    def test_user_value_respected(self):
        """值不是钩子签名 → 用户自己设的 GTK_EXE_PREFIX, 不动。"""
        fix = np._gui_linux_gtk_hook_fix({"GTK_EXE_PREFIX": "/opt/gtk"},
                                         MEIPASS, exists=lambda p: False)
        self.assertNotIn("GTK_EXE_PREFIX", fix)

    def test_not_frozen_untouched(self):
        """非冻结运行 (无 _MEIPASS): 没有钩子, 即使变量在、候选在也不动环境。"""
        self.assertEqual(
            np._gui_linux_gtk_hook_fix({"GTK_EXE_PREFIX": "/x"}, None,
                                       exists=lambda p: True), {})

    def test_absent_prefix_not_added(self):
        """变量本来不在 → 不产生「删除」项 (修正集只含真正需要的变更)。"""
        fix = np._gui_linux_gtk_hook_fix({}, MEIPASS, exists=lambda p: False)
        self.assertEqual(fix, {})

    def test_cache_first_existing_candidate(self):
        """按候选顺序取第一个存在的宿主机模块表, 找到即停。"""
        seen = []

        def exists(path):
            seen.append(path)
            return path == os.path.join("/usr/lib64", CACHE_REL)

        fix = np._gui_linux_gtk_hook_fix({}, MEIPASS, exists=exists)
        self.assertEqual(fix, {"GTK_IM_MODULE_FILE":
                               os.path.join("/usr/lib64", CACHE_REL)})
        self.assertEqual(seen, [os.path.join(d, CACHE_REL)
                                for d in np._GTK_IMMODULES_CACHE_DIRS[:2]])

    def test_cache_none_found(self):
        """候选都不存在 → 不设 GTK_IM_MODULE_FILE (交给 GTK 自己的默认查找)。"""
        self.assertEqual(np._gui_linux_gtk_hook_fix({}, MEIPASS,
                                                    exists=lambda p: False), {})

    def test_cache_user_set_respected(self):
        """用户显式设置了 GTK_IM_MODULE_FILE → 尊重, 不覆写。"""
        fix = np._gui_linux_gtk_hook_fix({"GTK_IM_MODULE_FILE": "/my/cache"},
                                         MEIPASS, exists=lambda p: True)
        self.assertNotIn("GTK_IM_MODULE_FILE", fix)


@unittest.skipUnless(sys.platform == "linux", "GTK 钩子修正只在 Linux 生效")
class TestGtkHookEnvApplied(unittest.TestCase):
    """_gui_linux_ime_env(): 钩子修正在真实 os.environ 上的应用。"""

    def setUp(self):
        self._old = dict(os.environ)
        for k in ("GTK_EXE_PREFIX", "GTK_IM_MODULE", "GTK_IM_MODULE_FILE"):
            os.environ.pop(k, None)
        os.environ["GTK_EXE_PREFIX"] = MEIPASS
        self._orig_running = np._gui_linux_ime_running
        np._gui_linux_ime_running = lambda: set()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._old)
        np._gui_linux_ime_running = self._orig_running

    def test_applied_even_when_gtk_im_module_is_explicit(self):
        """显式设置了 GTK_IM_MODULE 也必须拆钩子 —— 模块名要靠模块表才解析得到。

        这是修在提前返回之后就会失效的那条路径 (用户设 GTK_IM_MODULE=fcitx 的
        机器上, v1.29.3 的修法与不修没有区别)。
        """
        os.environ["GTK_IM_MODULE"] = "fcitx"
        with mock.patch.object(sys, "_MEIPASS", MEIPASS, create=True):
            np._gui_linux_ime_env()
        # 断言环境用 get() 而不是 assertNotIn(..., os.environ): 后者失败时会把
        # 整个环境变量 (装维机上可能有 token) 倒进终端。
        self.assertIsNone(os.environ.get("GTK_EXE_PREFIX"))
        self.assertEqual(os.environ.get("GTK_IM_MODULE"), "fcitx")

    def test_applied_on_daemon_detection_path(self):
        """按守护进程补设模块名的常规路径同样先拆钩子。"""
        np._gui_linux_ime_running = lambda: {"fcitx5"}
        with mock.patch.object(sys, "_MEIPASS", MEIPASS, create=True):
            np._gui_linux_ime_env()
        self.assertIsNone(os.environ.get("GTK_EXE_PREFIX"))
        self.assertEqual(os.environ.get("GTK_IM_MODULE"), "fcitx5")

    def test_source_run_untouched(self):
        """非冻结运行没有钩子: GTK_EXE_PREFIX 不是 _MEIPASS 也照原样保留。"""
        os.environ["GTK_EXE_PREFIX"] = "/opt/gtk"
        with mock.patch.object(sys, "_MEIPASS", None, create=True):
            np._gui_linux_ime_env()
        self.assertEqual(os.environ.get("GTK_EXE_PREFIX"), "/opt/gtk")

    def test_cache_file_pointed_at_host_cache(self):
        with tempfile.TemporaryDirectory() as td:
            host_cache = os.path.join(td, CACHE_REL)
            os.makedirs(os.path.dirname(host_cache))
            open(host_cache, "w").close()
            with mock.patch.object(np, "_GTK_IMMODULES_CACHE_DIRS", (td,)), \
                    mock.patch.object(sys, "_MEIPASS", MEIPASS, create=True):
                np._gui_linux_ime_env()
            self.assertEqual(os.environ.get("GTK_IM_MODULE_FILE"), host_cache)

    def test_cache_file_not_set_when_no_candidate(self):
        with mock.patch.object(np, "_GTK_IMMODULES_CACHE_DIRS", ()), \
                mock.patch.object(sys, "_MEIPASS", MEIPASS, create=True):
            np._gui_linux_ime_env()
        self.assertIsNone(os.environ.get("GTK_IM_MODULE_FILE"))

    def test_user_cache_file_respected(self):
        os.environ["GTK_IM_MODULE_FILE"] = "/my/cache"
        with mock.patch.object(sys, "_MEIPASS", MEIPASS, create=True):
            np._gui_linux_ime_env()
        self.assertEqual(os.environ.get("GTK_IM_MODULE_FILE"), "/my/cache")

    def test_hook_fix_precedes_explicit_module_early_return(self):
        """源码级顺序闸: 拆钩子的调用必须排在提前返回之前。"""
        with open(os.path.join(ROOT, "netpulse.py"), encoding="utf-8") as f:
            src = f.read()
        body = src.split("def _gui_linux_ime_env(", 1)[1].split("\ndef ", 1)[0]
        code = body.split('"""', 2)[2]          # 去掉 docstring (里面也提到它)
        self.assertIn("_gui_linux_gtk_hook_env()", code)
        early_ret = code.index('if os.environ.get("GTK_IM_MODULE"):')
        self.assertLess(code.index("_gui_linux_gtk_hook_env()"), early_ret)


# 子进程探针: 真 GTK3 里问「GTK_IM_MODULE 现在解析到哪个模块」。不需要显示器
# (模块表查找只读文件, 不连 X/Wayland)。
_PROBE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
import netpulse as np
try:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
except Exception:
    print("NOGI")
    raise SystemExit(0)
if sys.argv[2] == "fixed":
    sys._MEIPASS = os.environ["GTK_EXE_PREFIX"]    # 模拟冻结进程的钩子签名
    np._gui_linux_ime_env()
print(Gtk.IMMulticontext().get_context_id())
'''


@unittest.skipUnless(sys.platform == "linux", "需要 Linux 上的 PyGObject + GTK3")
class TestRealGtkResolvesModule(unittest.TestCase):
    """行为级回归: 冻结环境 + 源码运行本应用的环境修正 → 真 GTK 的解析结果。"""

    def _resolve(self, tmp_meipass, apply_fix):
        env = dict(os.environ)
        for k in ("GTK_IM_MODULE", "GTK_IM_MODULE_FILE"):
            env.pop(k, None)
        env["GTK_EXE_PREFIX"] = tmp_meipass      # 钩子签名: 指向解包目录
        env["GTK_IM_MODULE"] = "xim"              # im-xim.so 随 GTK3 本体安装, 任何机器都有
        r = subprocess.run(
            [sys.executable, "-c", _PROBE, ROOT, "fixed" if apply_fix else "asis"],
            env=env, capture_output=True, text=True, timeout=120)
        lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
        if not lines:
            self.skipTest("GTK 探针无输出: rc=%s %s" % (r.returncode, r.stderr[-300:]))
        return lines[-1]

    def test_frozen_env_resolves_module_after_fix(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._resolve(td, apply_fix=False)
            if control == "NOGI":
                self.skipTest("本机无 PyGObject / GTK3 typelib, 跳过行为级用例")
            # 对照组: 模拟的冻结环境必须复现故障, 否则下面的通过是假覆盖
            self.assertEqual(control, "gtk-im-context-simple",
                             "模拟冻结环境未复现故障 (GTK 不再按 GTK_EXE_PREFIX 找模块表? "
                             "前提已变, 请复核本用例)")
            self.assertEqual(self._resolve(td, apply_fix=True), "xim",
                             "冻结环境下 GTK 仍解析不到 GTK_IM_MODULE 指定的模块")


if __name__ == "__main__":
    unittest.main()
