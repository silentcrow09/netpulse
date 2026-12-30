# -*- coding: utf-8 -*-
"""v1.28.0 桌面壳回归: pywebview 原生窗口 + 窗口几何 + 单实例 + 控制台兜底。

验证点:
  P1 几何: 保存/读取往返、非法 JSON/越界值丢弃、越界位置不采用、
     最大化时保留上次普通态几何
  P2 单实例: 拿锁成功 → 第二次失败 → 释放后可再拿 (唯一锁名, 不挡真实例)
  P3 webview 启动: 假 webview 模块驱动整条生命周期 — 忙碌时确认取消 →
     关闭被阻止; 确认 → 保存几何 + 关闭事件置位; 返回 "webview";
     窗口尺寸/文字可选中参数落位; 非主线程直接 "none"
  P4 _gui_wanted 无控制台兜底: _NO_CONSOLE=True 无参数 → 进 GUI;
     --cli/--json 仍不进
  P5 关窗确认文案: 盯障/诊断(含已测项数)/空闲三种
  P6 _ensure_console_stdio: 流缺失且接不回控制台 → 置 _NO_CONSOLE +
     devnull 流 (isatty False); 流完整时不动
  P7 _run_gui 单实例已存在 → 激活已有窗口, 不启动服务
"""
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np


class _FakeShown:
    def __init__(self, set_=False):
        self._set = set_

    def is_set(self):
        return self._set


class _FakeEvents:
    def __init__(self):
        self.shown = _FakeShown(False)
        self.closing = _FakeBus()
        self.closed = _FakeBus()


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


class _FakeWin:
    def __init__(self):
        self.events = _FakeEvents()
        self.width = 1180
        self.height = 680
        self.x = 100
        self.y = 80
        self.prompt_answer = True
        self.prompts = []
        self.destroyed = False
        # v1.29.1 关窗模型: closing 一律先返回 False 取消, 真正确认/销毁在
        # 后台线程做; fake 用这个事件让 start() 等到后台处理完再返回。
        self._close_done = threading.Event()

    def create_confirmation_dialog(self, title, message):
        self.prompts.append((title, message))
        self._close_done.set()
        return self.prompt_answer

    def destroy(self):
        # 真实后端会把 destroy 调度回 UI 线程, 再触发一次 closing (approved
        # 已置位 → 放行) → closed; fake 按同一契约回放。
        if self.events.closing.fire() is False:
            return
        self.destroyed = True
        self.events.closed.fire()
        self._close_done.set()


class TestGeometry(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="np_geom_")
        self.path = os.path.join(self.tmp, "gui-window.json")

    def tearDown(self):
        for p in (self.path, self.path + ".tmp"):
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.rmdir(self.tmp)
        except OSError:
            pass

    @unittest.skipIf(sys.platform != "win32",
                     "窗口几何 x/y 依赖 Win32 虚拟屏探测 (POSIX 返回 None)")
    def test_roundtrip_normal(self):
        win = _FakeWin()
        win.events.shown = _FakeShown(True)
        with mock.patch.object(np, "_gui_window_is_maximized", return_value=False), \
             mock.patch.object(np, "_gui_virtual_screen_bounds",
                               return_value=(0, 0, 1920, 1080)):
            self.assertTrue(np._gui_geometry_save(win, self.path))
        d = np._gui_geometry_load(self.path)
        self.assertEqual((d["width"], d["height"]), (1180, 680))
        self.assertEqual((d["x"], d["y"]), (100, 80))
        self.assertFalse(d.get("maximized", False))

    def test_not_shown_skips_save(self):
        win = _FakeWin()
        win.events.shown = _FakeShown(False)
        self.assertFalse(np._gui_geometry_save(win, self.path))
        self.assertFalse(os.path.exists(self.path))

    def test_invalid_json_returns_empty(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(np._gui_geometry_load(self.path), {})

    def test_out_of_range_size_dropped(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"width": 50, "height": 99999, "x": 10, "y": 10}, f)
        d = np._gui_geometry_load(self.path)
        self.assertNotIn("width", d)
        self.assertNotIn("height", d)

    def test_off_screen_position_dropped_keeps_size(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"width": 1180, "height": 680, "x": 9000, "y": 9000}, f)
        with mock.patch.object(np, "_gui_virtual_screen_bounds",
                               return_value=(0, 0, 1920, 1080)):
            d = np._gui_geometry_load(self.path)
        self.assertEqual((d["width"], d["height"]), (1180, 680))
        self.assertNotIn("x", d)
        self.assertNotIn("y", d)

    @unittest.skipIf(sys.platform != "win32",
                     "窗口几何 x/y 依赖 Win32 虚拟屏探测 (POSIX 返回 None)")
    def test_maximized_keeps_previous_normal_geometry(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"width": 1000, "height": 700, "x": 50, "y": 60}, f)
        win = _FakeWin()
        win.width, win.height = 1920, 1040   # 最大化后的尺寸: 不该覆盖普通态
        win.events.shown = _FakeShown(True)
        with mock.patch.object(np, "_gui_window_is_maximized", return_value=True):
            self.assertTrue(np._gui_geometry_save(win, self.path))
        d = np._gui_geometry_load(self.path)
        self.assertTrue(d.get("maximized"))
        self.assertEqual((d["width"], d["height"]), (1000, 700))
        self.assertEqual((d["x"], d["y"]), (50, 60))


class TestSingleInstance(unittest.TestCase):
    """单实例锁: 拿锁 → 第二次失败 → 释放后可再拿。

    **锁目录必须隔离** (v1.29.5 修): POSIX 分支用固定锁文件
    (<应用数据目录>/NetPulse/gui.lock), 只有 Windows 的命名互斥体才认 `name`
    参数 —— 测试传的 `name` 在 POSIX 上毫无作用, 于是测试与**正在运行的真实
    实例**抢同一把锁: 用户开着 GUI 跑测试时本组必红 (2026-12-30 实机撞到;
    v1.29.4 源码上同样红, 与输入法修复无关)。把状态目录指到临时目录, 测试与
    真实例各锁各的 —— 这也正是本文件 docstring 写的「不挡真实例」。
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="np_lock_")
        self._patch = mock.patch.object(np, "_gui_state_dir", return_value=self.tmp)
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def tearDown(self):
        np._gui_release_single_instance()

    def test_second_acquire_fails_then_release(self):
        name = "Local\\NetPulse.Test.Single.%d" % os.getpid()
        try:
            self.assertTrue(np._gui_acquire_single_instance(name))
            self.assertFalse(np._gui_acquire_single_instance(name))
            np._gui_release_single_instance()
            self.assertTrue(np._gui_acquire_single_instance(name))
        finally:
            np._gui_release_single_instance()

    def test_lock_file_is_not_the_real_one(self):
        """锁必须落在隔离目录里, 不得碰到真实实例的 gui.lock。"""
        np._gui_acquire_single_instance("Local\\NetPulse.Test.Iso")
        try:
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, "gui.lock")))
            real_dir = os.path.join(np._app_data_dir(), "NetPulse")
            self.assertNotEqual(
                os.path.realpath(self.tmp), os.path.realpath(real_dir))
        finally:
            np._gui_release_single_instance()

    def test_release_idempotent(self):
        np._gui_release_single_instance()
        np._gui_release_single_instance()


class _FakeWebview:
    def __init__(self, win):
        self.win = win
        self.created_kwargs = None
        self.start_kwargs = None
        self.want_close_result = None

        outer = self

        class _W:
            def create_window(self, **kwargs):
                outer.created_kwargs = kwargs
                return win

            def start(self, **kwargs):
                outer.start_kwargs = kwargs
                win.events.shown = _FakeShown(True)
                res = win.events.closing.fire()
                if res is False:
                    # v1.29.1: 这一次 closing 被取消, 后台线程随后做几何保存 /
                    # 确认弹层 / destroy(再触发 closing 放行); 等后台处理完
                    # 才让 start 返回, 与真实 UI 线程的生命周期对齐。
                    win._close_done.wait(timeout=5)
                    return 0
                win.events.closed.fire()
                return 1

        self.api = _W()

    def install(self):
        self._mod = self.api
        return mock.patch.dict(sys.modules, {"webview": self.api})


class TestWebviewLaunch(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="np_wv_")
        self.geom_path = os.path.join(self.tmp, "gui-window.json")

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

    def test_non_main_thread_returns_none(self):
        res = {}
        t = threading.Thread(
            target=lambda: res.setdefault("how", np._gui_launch_webview("http://x/")))
        t.start()
        t.join(timeout=5)
        self.assertEqual(res.get("how"), "none")

    def test_lifecycle_idle_close(self):
        win = _FakeWin()
        fw = _FakeWebview(win)
        evt = threading.Event()
        with fw.install(), \
             mock.patch.object(np, "_gui_geometry_load", return_value={}), \
             mock.patch.object(np, "_gui_geometry_path", return_value=self.geom_path), \
             mock.patch.object(np, "_gui_window_is_maximized", return_value=False), \
             mock.patch.object(np, "_gui_icon_path", return_value=None), \
             mock.patch.object(np, "_gui_tray_create", return_value=None), \
             mock.patch.object(np, "_gui_posix_install_show_handler",
                               return_value=False), \
             mock.patch.object(np, "_gui_virtual_screen_bounds",
                               return_value=(0, 0, 1920, 1080)):
            how = np._gui_launch_webview(
                "http://127.0.0.1:1/?t=x", shutdown_evt=evt,
                session=None, monitor=None)
        self.assertEqual(how, "webview")
        self.assertTrue(evt.is_set())
        self.assertTrue(os.path.exists(self.geom_path))
        kw = fw.created_kwargs
        exp_h = np._GUI_WINDOW_DEFAULT_SIZE[1] + (
            np._GUI_WEBVIEW_TITLEBAR_H if sys.platform == "win32" else 0)
        self.assertEqual(kw["title"], np._GUI_WINDOW_TITLE)
        self.assertEqual((kw["width"], kw["height"]), (1180, exp_h))
        self.assertTrue(kw["text_select"])
        self.assertNotIn("maximized", kw)
        self.assertEqual(win.prompts, [])

    def test_lifecycle_busy_cancel_keeps_window(self):
        win = _FakeWin()
        win.prompt_answer = False
        fw = _FakeWebview(win)
        evt = threading.Event()
        session = mock.MagicMock()
        session.is_running.return_value = True
        session.snapshot.return_value = {"done": 3}
        with fw.install(), \
             mock.patch.object(np, "_gui_geometry_load", return_value={}), \
             mock.patch.object(np, "_gui_geometry_path", return_value=self.geom_path), \
             mock.patch.object(np, "_gui_window_is_maximized", return_value=False), \
             mock.patch.object(np, "_gui_icon_path", return_value=None), \
             mock.patch.object(np, "_gui_tray_create", return_value=None), \
             mock.patch.object(np, "_gui_posix_install_show_handler",
                               return_value=False):
            how = np._gui_launch_webview(
                "http://127.0.0.1:1/?t=x", shutdown_evt=evt,
                session=session, monitor=None)
        self.assertEqual(how, "webview")
        self.assertFalse(evt.is_set())
        self.assertFalse(os.path.exists(self.geom_path))
        self.assertEqual(len(win.prompts), 1)
        self.assertIn("3 项", win.prompts[0][1])

    def test_lifecycle_maximized_restored_from_geometry(self):
        win = _FakeWin()
        fw = _FakeWebview(win)
        with fw.install(), \
             mock.patch.object(np, "_gui_geometry_load",
                               return_value={"width": 1000, "height": 700,
                                             "x": 10, "y": 20,
                                             "maximized": True}), \
             mock.patch.object(np, "_gui_geometry_path", return_value=self.geom_path), \
             mock.patch.object(np, "_gui_window_is_maximized", return_value=True), \
             mock.patch.object(np, "_gui_icon_path", return_value=None), \
             mock.patch.object(np, "_gui_tray_create", return_value=None), \
             mock.patch.object(np, "_gui_posix_install_show_handler",
                               return_value=False):
            np._gui_launch_webview("http://127.0.0.1:1/?t=x",
                                   shutdown_evt=threading.Event())
        kw = fw.created_kwargs
        self.assertEqual((kw["width"], kw["height"]), (1000, 700))
        self.assertEqual((kw["x"], kw["y"]), (10, 20))
        self.assertTrue(kw["maximized"])


class TestGuiWantedNoConsole(unittest.TestCase):

    class _A:
        def __init__(self, **kw):
            self.gui = kw.get("gui", False)
            self.cli = kw.get("cli", False)
            self.json = kw.get("json", False)

    def test_no_console_defaults_to_gui(self):
        with mock.patch.object(np, "_NO_CONSOLE", True):
            self.assertTrue(np._gui_wanted(self._A(), False))
            self.assertFalse(np._gui_wanted(self._A(cli=True), False))
            self.assertFalse(np._gui_wanted(self._A(json=True), False))

    def test_with_console_unchanged(self):
        with mock.patch.object(np, "_NO_CONSOLE", False):
            self.assertFalse(np._gui_wanted(self._A(), False))
            self.assertTrue(np._gui_wanted(self._A(), True))


class TestBusyCloseMessage(unittest.TestCase):

    def test_idle_empty(self):
        s = mock.MagicMock()
        s.is_running.return_value = False
        m = mock.MagicMock()
        m.is_running.return_value = False
        self.assertEqual(np._gui_busy_close_message(s, m), "")

    def test_monitor_running(self):
        s = mock.MagicMock()
        s.is_running.return_value = False
        m = mock.MagicMock()
        m.is_running.return_value = True
        self.assertIn("盯障", np._gui_busy_close_message(s, m))

    def test_session_running_includes_done_count(self):
        s = mock.MagicMock()
        s.is_running.return_value = True
        s.snapshot.return_value = {"done": 5}
        m = mock.MagicMock()
        m.is_running.return_value = False
        msg = np._gui_busy_close_message(s, m)
        self.assertIn("5 项", msg)


class TestConsoleStdio(unittest.TestCase):

    @unittest.skipIf(sys.platform != "win32",
                     "控制台接回 (_attach_parent_console/WriteConsoleW) 仅 Windows 语义")
    def test_missing_streams_and_no_attach_sets_no_console(self):
        old_out, old_err, old_in = sys.stdout, sys.stderr, sys.stdin
        old_flag = np._NO_CONSOLE
        try:
            np._NO_CONSOLE = False
            sys.stdout = sys.stderr = sys.stdin = None
            with mock.patch.object(np, "_attach_parent_console", return_value=False):
                np._ensure_console_stdio()
            self.assertTrue(np._NO_CONSOLE)
            self.assertIsNotNone(sys.stdout)
            self.assertFalse(sys.stdout.isatty())
            self.assertFalse(sys.stderr.isatty())
            self.assertFalse(sys.stdin.isatty())
        finally:
            sys.stdout, sys.stderr, sys.stdin = old_out, old_err, old_in
            np._NO_CONSOLE = old_flag

    def test_valid_streams_untouched(self):
        old_flag = np._NO_CONSOLE
        out, err, inp = sys.stdout, sys.stderr, sys.stdin
        try:
            np._NO_CONSOLE = False
            with mock.patch.object(np, "_attach_parent_console",
                                   side_effect=AssertionError("不该调用")):
                np._ensure_console_stdio()
            self.assertIs(sys.stdout, out)
            self.assertIs(sys.stderr, err)
            self.assertIs(sys.stdin, inp)
            self.assertFalse(np._NO_CONSOLE)
        finally:
            np._NO_CONSOLE = old_flag


class TestRunGuiSingleInstance(unittest.TestCase):

    def test_existing_instance_activates_and_returns(self):
        np._GUI_RESET_FOR_TEST()
        try:
            with mock.patch.object(np, "_gui_acquire_single_instance",
                                   return_value=False), \
                 mock.patch.object(np, "_gui_activate_existing_window") as act, \
                 mock.patch.object(np, "_run_gui_main") as inner, \
                 mock.patch("builtins.print"):
                np._run_gui()
            act.assert_called_once()
            inner.assert_not_called()
            self.assertIsNone(np._GUI_SINGLE_RELEASE)
        finally:
            np._GUI_RESET_FOR_TEST()


if __name__ == "__main__":
    unittest.main(verbosity=2)
