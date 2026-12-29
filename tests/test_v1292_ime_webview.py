# -*- coding: utf-8 -*-
"""v1.29.2 追补: pywebview/WebKitGTK 主窗口的 Linux 输入法修复回归测试。

v1.29.2 原修复 (`_gui_linux_ime_args` 的 --ozone-platform=x11) 只挂在浏览器
**降级路径**上; 而 Linux 主窗口是 pywebview/WebKitGTK —— pywebview 起得来时
那条路径根本不执行。GTK 窗口的输入法走 GTK IM 模块选择链路, 与 Chromium 启动
参数无关。KDE/Wayland 实机 (2026-12-29): GTK_IM_MODULE 未设置时 GTK3 退到
xim, 而 XMODIFIERS=@im=fcitx 指向的 XIM 服务器不在跑 (会话活着的是 ibus) →
只能英文; 同会话 Qt 应用正常 → 「只有这个应用切不了输入法」。

本组测试锁:
  1. 守护进程名 → GTK IM 模块名的映射 (fcitx5 → fcitx → ibus, 无匹配不动);
  2. /proc 扫描失败安全 (空集合, 不抛、不设环境);
  3. 用户显式设置的 GTK_IM_MODULE 被尊重;
  4. 两条启动路径 (webview 主路径 + browser 降级路径) 真的调用它 ——
     否则又修在没人走的路上 (v1.29.2 初版正是栽在这一条)。
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np


class TestImeModuleMapping(unittest.TestCase):
    """_gui_linux_ime_module(): 纯映射, 任何平台都可测。"""

    def test_fcitx5_daemon(self):
        self.assertEqual(np._gui_linux_ime_module({"fcitx5"}), "fcitx5")

    def test_fcitx4_daemon_maps_fcitx(self):
        """fcitx4 时代的守护进程名 fcitx → 模块 fcitx (im-fcitx5.so 的别名)。"""
        self.assertEqual(np._gui_linux_ime_module({"fcitx"}), "fcitx")

    def test_ibus_daemon(self):
        self.assertEqual(np._gui_linux_ime_module({"ibus-daemon"}), "ibus")

    def test_fcitx5_wins_over_ibus(self):
        """双活时 fcitx5 优先 —— ibus 常被桌面默认拉起, fcitx5 是有意启动的。"""
        self.assertEqual(np._gui_linux_ime_module({"fcitx5", "ibus-daemon"}),
                         "fcitx5")

    def test_no_daemon_returns_none(self):
        """没有任何输入法守护进程 → None (调用方不动环境)。"""
        self.assertIsNone(np._gui_linux_ime_module(
            {"systemd", "kded5", "plasmashell"}))

    def test_ibus_xim_bridge_alone_does_not_match(self):
        """ibus-x11 (XIM 桥) 不是守护进程判定名 —— 判据唯一来源是表。"""
        self.assertIsNone(np._gui_linux_ime_module({"ibus-x11"}))


class TestImeProcScan(unittest.TestCase):
    """_gui_linux_ime_running(): 真实扫描 + 失败安全。"""

    def test_real_scan_returns_set(self):
        """/proc 可读的机器上返回集合; 至少能看见自己 (python)。"""
        running = np._gui_linux_ime_running()
        self.assertIsInstance(running, set)
        self.assertTrue(running, "本进程必然在 /proc 里, 扫描不应为空")

    def test_scan_failure_is_safe(self):
        """/proc 缺失/权限 → 空集合, 不抛。"""
        with mock.patch("os.listdir", side_effect=OSError("denied")):
            self.assertEqual(np._gui_linux_ime_running(), set())


@unittest.skipUnless(sys.platform == "linux", "IME 环境补设只在 Linux 生效")
class TestImeEnv(unittest.TestCase):
    """_gui_linux_ime_env(): 按活着的输入法守护进程补设 GTK_IM_MODULE。"""

    def setUp(self):
        self._old = dict(os.environ)
        self._orig_running = np._gui_linux_ime_running
        os.environ.pop("GTK_IM_MODULE", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._old)
        np._gui_linux_ime_running = self._orig_running

    def test_ibus_daemon_sets_ibus(self):
        """KDE/Wayland 实机场景: fcitx5 装而未启、活的是 ibus → 补 ibus。"""
        np._gui_linux_ime_running = lambda: {"ibus-daemon", "ibus-x11"}
        np._gui_linux_ime_env()
        self.assertEqual(os.environ.get("GTK_IM_MODULE"), "ibus")

    def test_fcitx5_daemon_sets_fcitx5(self):
        np._gui_linux_ime_running = lambda: {"fcitx5"}
        np._gui_linux_ime_env()
        self.assertEqual(os.environ.get("GTK_IM_MODULE"), "fcitx5")

    def test_no_daemon_env_untouched(self):
        """没东西可补时不动环境 —— 强设反而破坏默认行为。"""
        np._gui_linux_ime_running = lambda: set()
        np._gui_linux_ime_env()
        self.assertIsNone(os.environ.get("GTK_IM_MODULE"))

    def test_explicit_env_respected(self):
        """用户显式设置 GTK_IM_MODULE → 尊重, 不覆写 (同 NETPULSE_CHROME_OZONE)。"""
        os.environ["GTK_IM_MODULE"] = "fcitx"
        np._gui_linux_ime_running = lambda: {"ibus-daemon"}
        np._gui_linux_ime_env()
        self.assertEqual(os.environ.get("GTK_IM_MODULE"), "fcitx")


class TestLaunchPathsWireImeEnv(unittest.TestCase):
    """两条启动路径都必须调用 _gui_linux_ime_env —— 源码级闸。"""

    def test_webview_launch_calls_ime_env(self):
        """主窗口路径 (用户实见的窗口) 必须调用; v1.29.2 初版正是修在别处。"""
        body = self._body("def _gui_launch_webview(")
        self.assertIn("_gui_linux_ime_env()", body)

    def test_browser_launch_calls_ime_env(self):
        """浏览器降级路径同样调用 (Chromium X11 也消费 GTK_IM_MODULE)。"""
        body = self._body("def _gui_launch_browser(")
        self.assertIn("_gui_linux_ime_env()", body)

    @staticmethod
    def _body(def_head):
        src = open(os.path.join(ROOT, "netpulse.py"), encoding="utf-8").read()
        return src.split(def_head, 1)[1].split("\ndef ", 1)[0]


if __name__ == "__main__":
    unittest.main()
