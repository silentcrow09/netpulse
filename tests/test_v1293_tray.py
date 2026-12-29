# -*- coding: utf-8 -*-
"""v1.29.3 Linux 托盘 + 关窗转后台回归测试。

用户诉求 (KDE 桌面, 2026-12-29): 「NetPulse 为什么不像其他程序一样在状态栏
显示, 直观看得到后台在跑」。实现: AyatanaAppIndicator3 → StatusNotifierItem
(Plasma 6 原生渲染); × = 收进托盘 (诊断/盯障不打断), 真退出唯一入口是托盘
菜单「退出」; 二次启动经锁文件 pid + SIGUSR1 唤回窗口 (POSIX 老激活是空操作)。

硬契约:
  1. **无托盘绝不关窗转后台** —— 托盘创建失败 (_gui_tray_create → None) 时
     × 必须维持 v1.29.1 关窗确认流, 否则程序变隐形僵尸无路可退;
  2. 托盘「退出」忙态复用既有确认流 (_ask_and_maybe_close), 不硬杀;
  3. 托盘相关 pywebview 调用全在后台线程/UI 线程安全路径 (hide/show/
     restore 都是 idle_add 火忘式, 不走「调度回 UI 线程 + 等信号量」的那批)。
"""
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np


# ── 假件: 与 test_v1280_desktop_shell 同一契约, 另加 hide 生命周期 ──

class _FakeShown:
    def __init__(self, set_=False):
        self._set = set_

    def is_set(self):
        return self._set


class _FakeBus:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, fn):
        self.handlers.append(fn)
        return self

    def fire(self):
        result = None
        for fn in self.handlers:
            result = fn()
        return result


class _FakeEvents:
    def __init__(self):
        self.shown = _FakeShown(False)
        self.closing = _FakeBus()
        self.closed = _FakeBus()


class _FakeWin:
    """托盘生命周期专用: hide() 落痕迹 + 收尾事件 (真实后端 hide 是 idle_add)。"""

    def __init__(self):
        self.events = _FakeEvents()
        self.width, self.height = 1180, 680
        self.x, self.y = 100, 80
        self.prompt_answer = True
        self.prompts = []
        self.hides = 0
        self.shows = 0
        self.destroyed = False
        self._done = threading.Event()

    def create_confirmation_dialog(self, title, message):
        self.prompts.append((title, message))
        self._done.set()
        return self.prompt_answer

    def hide(self):
        self.hides += 1
        self._done.set()             # × 收托盘路径: 后台处理完的信号

    def show(self):
        self.shows += 1

    def restore(self):
        pass

    def destroy(self):
        # 真实后端: destroy → delete-event → closing (approved 放行) → closed
        if self.events.closing.fire() is False:
            return
        self.destroyed = True
        self.events.closed.fire()
        self._done.set()


class _FakeWebview:
    def __init__(self, win):
        outer = self

        class _W:
            def create_window(self, **kwargs):
                return win

            def start(self, **kwargs):
                win.events.shown = _FakeShown(True)
                res = win.events.closing.fire()
                if res is False:
                    # closing 被取消: 收托盘 / 确认弹层 / destroy 都在后台,
                    # 等落定再返回 (与真实 UI 线程生命周期对齐)
                    win._done.wait(timeout=5)
                    return 0
                win.events.closed.fire()
                win._done.set()
                return 1

        self.api = _W()

    def install(self):
        return mock.patch.dict(sys.modules, {"webview": self.api})


def _wait_until(cond, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cond():
            return True
        time.sleep(0.05)
    return False


class TestTrayBranch(unittest.TestCase):
    """托盘可用时: × = 收进托盘, 不销毁不退出。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="np_tray_")
        self.geom_path = os.path.join(self.tmp, "gui-window.json")
        self.win = _FakeWin()
        self.fw = _FakeWebview(self.win)
        self.captured = {}

        def _capture_tray(icon, on_show, on_quit):
            self.captured["on_show"] = on_show
            self.captured["on_quit"] = on_quit
            return object()              # 非 None = 托盘可用

        self._patches = [
            self.fw.install(),
            mock.patch.object(np, "_gui_geometry_load", return_value={}),
            mock.patch.object(np, "_gui_geometry_path", return_value=self.geom_path),
            mock.patch.object(np, "_gui_window_is_maximized", return_value=False),
            mock.patch.object(np, "_gui_icon_path", return_value=None),
            mock.patch.object(np, "_gui_tray_create", side_effect=_capture_tray),
            mock.patch.object(np, "_gui_posix_install_show_handler",
                              return_value=False),
            mock.patch.object(np, "_gui_virtual_screen_bounds",
                              return_value=(0, 0, 1920, 1080)),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patches])

    def tearDown(self):
        for p in (self.geom_path, self.geom_path + ".tmp"):
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(self.tmp)
        except OSError:
            pass

    def test_close_hides_to_tray_keeps_running(self):
        """× → 隐藏不销毁; 退出事件不置位; 几何落盘。"""
        evt = threading.Event()
        how = np._gui_launch_webview("http://127.0.0.1:1/?t=x",
                                     shutdown_evt=evt)
        self.assertEqual(how, "webview")
        self.assertEqual(self.win.hides, 1)
        self.assertFalse(self.win.destroyed, "× 不该销毁窗口")
        self.assertFalse(evt.is_set(), "收托盘不是退出")
        self.assertTrue(_wait_until(lambda: os.path.exists(self.geom_path)),
                        "收托盘时也应落盘几何")

    def test_tray_show_restores_window(self):
        """托盘「显示主窗口」: show + restore, 不产生销毁。"""
        np._gui_launch_webview("http://127.0.0.1:1/?t=x",
                               shutdown_evt=threading.Event())
        self.captured["on_show"]()
        self.assertGreaterEqual(self.win.shows, 1)

    def test_tray_quit_idle_destroys(self):
        """托盘「退出」(空闲) → 真退出: 销毁 + 退出事件。"""
        evt = threading.Event()
        np._gui_launch_webview("http://127.0.0.1:1/?t=x", shutdown_evt=evt)
        self.captured["on_quit"]()
        self.assertTrue(self._done_or(evt), "空闲退出应销毁并置退出事件")
        self.assertTrue(self.win.destroyed)
        self.assertTrue(evt.is_set())

    def _done_or(self, evt):
        return self.win._done.wait(3) and evt.wait(0.2)

    def test_tray_quit_busy_asks_first(self):
        """托盘「退出」(忙) → 先确认; 确认才退, 取消留下。"""
        evt = threading.Event()
        session = mock.MagicMock()
        session.is_running.return_value = True
        session.snapshot.return_value = {"done": 3}
        np._gui_launch_webview("http://127.0.0.1:1/?t=x",
                               shutdown_evt=evt, session=session)
        self.captured["on_quit"]()
        self.assertTrue(_wait_until(lambda: len(self.win.prompts) == 1),
                        "忙态退出应先弹确认")
        self.assertGreaterEqual(self.win.shows, 1, "确认框在页面/窗口里, 应先亮窗")
        self.assertIn("3 项", self.win.prompts[0][1])
        # 确认 → 退出 (_done 在弹框时就已置位, 必须轮询销毁结果)
        self.assertTrue(_wait_until(lambda: self.win.destroyed),
                        "确认后应真退出")
        self.assertTrue(evt.wait(0.5))

    def test_tray_quit_busy_cancelled_stays(self):
        """托盘「退出」(忙) → 取消 → 不销毁不退出。"""
        evt = threading.Event()
        self.win.prompt_answer = False
        session = mock.MagicMock()
        session.is_running.return_value = True
        session.snapshot.return_value = {"done": 3}
        np._gui_launch_webview("http://127.0.0.1:1/?t=x",
                               shutdown_evt=evt, session=session)
        self.captured["on_quit"]()
        self.assertTrue(_wait_until(lambda: len(self.win.prompts) == 1))
        self.assertFalse(self.win.destroyed)
        self.assertFalse(evt.is_set())


class TestTrayDegradation(unittest.TestCase):
    """托盘不可用 → v1.29.1 关窗确认流原样 (降级硬契约)。"""

    def test_tray_create_platform_gate(self):
        """非 Linux 一律 None (Windows 托盘未实现, 不允许走关窗转后台)。"""
        with mock.patch("sys.platform", "darwin"):
            self.assertIsNone(np._gui_tray_create(None, lambda: None,
                                                  lambda: None))

    def test_no_tray_idle_close_still_exits(self):
        """_gui_tray_create → None: × = v1.29.1 空闲直接退出。"""
        win = _FakeWin()
        fw = _FakeWebview(win)
        evt = threading.Event()
        tmp = tempfile.mkdtemp(prefix="np_traydg_")
        try:
            with fw.install(), \
                 mock.patch.object(np, "_gui_geometry_load", return_value={}), \
                 mock.patch.object(np, "_gui_geometry_path",
                                   return_value=os.path.join(tmp, "g.json")), \
                 mock.patch.object(np, "_gui_window_is_maximized",
                                   return_value=False), \
                 mock.patch.object(np, "_gui_icon_path", return_value=None), \
                 mock.patch.object(np, "_gui_tray_create", return_value=None), \
                 mock.patch.object(np, "_gui_posix_install_show_handler",
                                   return_value=False):
                how = np._gui_launch_webview("http://127.0.0.1:1/?t=x",
                                             shutdown_evt=evt)
            self.assertEqual(how, "webview")
            self.assertEqual(win.hides, 0, "无托盘时不许把窗口藏起来")
            self.assertTrue(win.destroyed)
            self.assertTrue(evt.is_set())
        finally:
            try:
                os.rmdir(tmp)
            except OSError:
                pass


class TestActivation(unittest.TestCase):
    """二次启动激活: 锁文件带 pid + /proc 验明正身才发 SIGUSR1。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="np_act_")
        self._patch = mock.patch.object(np, "_gui_state_dir", return_value=self.tmp)
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def tearDown(self):
        try:
            os.rmdir(self.tmp)
        except OSError:
            pass

    def _lock_pid(self, pid):
        with open(os.path.join(self.tmp, "gui.lock"), "w", encoding="utf-8") as f:
            f.write(str(pid))

    @unittest.skipUnless(sys.platform == "linux", "POSIX 锁文件语义")
    def test_acquire_writes_pid(self):
        self.assertTrue(np._gui_acquire_single_instance())
        try:
            with open(os.path.join(self.tmp, "gui.lock"),
                      encoding="utf-8") as f:
                self.assertEqual(int(f.read().strip()), os.getpid())
        finally:
            np._gui_release_single_instance()

    def test_activate_guards(self):
        """自己的 pid / 无关进程 pid / 垃圾内容 → 都不激活。"""
        self._lock_pid(os.getpid())                  # 自己
        self.assertFalse(np._gui_activate_existing_window())
        self._lock_pid(1)                            # init, cmdline 无 netpulse
        self.assertFalse(np._gui_activate_existing_window())
        self._lock_pid("not-a-pid")                  # 垃圾
        self.assertFalse(np._gui_activate_existing_window())
        self._lock_pid(999999)                       # 不存在的 pid
        self.assertFalse(np._gui_activate_existing_window())

    def test_lock_file_missing_returns_false(self):
        self.assertFalse(np._gui_activate_existing_window())


class TestWiring(unittest.TestCase):
    """源码级接线闸 —— 哪一步没接上, 这一版托盘就是摆设。"""

    def test_webview_launch_wires_tray_and_handler(self):
        body = self._body("def _gui_launch_webview(")
        self.assertIn("tray = _gui_tray_create(", body)
        self.assertIn("_gui_posix_install_show_handler(_tray_show)", body)
        self.assertIn("_bg(_hide_to_tray)", body)

    def test_closing_gates_on_tray_availability(self):
        """降级闸: _on_closing 必须「托盘可用才收后台」。"""
        body = self._body("def _on_closing(")
        self.assertIn("if tray is not None:", body)

    def test_run_gui_ignores_sigusr1_before_any_window(self):
        """内核对 SIGUSR1 默认处置是终止 —— 没接管的形态 (浏览器回落) 必须
        先置忽略, 激活码不能误杀。"""
        body = self._body("def _run_gui(")
        self.assertIn("signal.SIGUSR1", body)
        self.assertIn("signal.SIG_IGN", body)

    def test_tray_quit_reuses_existing_confirm_flow(self):
        """托盘忙态退出不许另写一套确认 —— 复用 _ask_and_maybe_close。"""
        body = self._body("def _tray_quit(")
        self.assertIn("_ask_and_maybe_close(msg)", body)
        self.assertIn("_gui_busy_close_message(session, monitor)", body)

    @staticmethod
    def _body(def_head):
        src = open(os.path.join(ROOT, "netpulse.py"), encoding="utf-8").read()
        return src.split(def_head, 1)[1].split("\ndef ", 1)[0]


if __name__ == "__main__":
    unittest.main()
