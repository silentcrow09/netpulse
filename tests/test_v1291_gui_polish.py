# -*- coding: utf-8 -*-
"""v1.29.1 GUI 收口行为锁 — 现场检测时间归一化 / 设计语言确认弹层 / 关窗回调。

锁死上一轮 Linux 实机收尾新增的几处「判据只此一处」契约:
  P1 _gui_norm_tested_at: 文本框时间归一化与宽容格式, 非法给统一文案
  P2 start_site: 时间校验必须在 _begin 之前 (非法不把会话卡在 running)
  P3 _gui_meta / _gui_page: 机房核对三态分段按钮的 bad 列表服务端下发;
     通用确认弹层与原生壳关窗入口同源; 页面无引擎原生 confirm/datetime-local
  P4 _gui_close_ask_script: 文案走 JSON 字面量, 页面缺入口时抛错回落原生对话框
  P5 _GuiHandler.close_request: 必须是 staticmethod (绑成方法会 TypeError),
     且测试重置 / 起服务时清零, 不残留旧窗口回调
"""
import json
import os
import re
import sys
import unittest
from datetime import datetime
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np  # noqa: E402


class TestNormTestedAt(unittest.TestCase):

    def test_empty_means_now_at_begin(self):
        self.assertEqual(np._gui_norm_tested_at(""), ("", None))
        self.assertEqual(np._gui_norm_tested_at("   "), ("", None))
        self.assertEqual(np._gui_norm_tested_at(None), ("", None))

    def test_standard_and_tolerant_formats(self):
        cases = [
            ("2026-12-24 09:30", "2026-12-24 09:30"),
            ("2026/12/24 9:5", "2026-12-24 09:05"),
            ("2026.12.24T09:30:00", "2026-12-24 09:30"),
        ]
        for raw, want in cases:
            self.assertEqual(np._gui_norm_tested_at(raw), (want, None), raw)
        # 仅日期: 时分按当前补 (允许跨分钟边界的 1 分钟误差)
        val, err = np._gui_norm_tested_at("2026-12-24")
        self.assertIsNone(err)
        self.assertTrue(val.startswith("2026-12-24 "), val)
        got = datetime.strptime(val, "%Y-%m-%d %H:%M")
        # 只比较时分: 日期是入参里写死的 2026-12-24, 与「今天」无关 (原断言直接
        # 跟 datetime.now() 相减, 非 12-24 当天跑必失败, 2026-12-29 实测差 5 天)。
        now = datetime.now().replace(second=0, microsecond=0)
        diff_min = abs((got.hour * 60 + got.minute) - (now.hour * 60 + now.minute))
        self.assertTrue(diff_min <= 1 or diff_min >= 1438, val)

    def test_invalid_returns_single_error_text(self):
        for raw in ("2026-02-30 10:00", "2026-12-24 25:00",
                    "2026-12-24 09:60", "abc", "2026-12-24 09:xx",
                    "12-24 09:30"):
            val, err = np._gui_norm_tested_at(raw)
            self.assertIsNone(val, raw)
            self.assertEqual(err, np._GUI_TESTED_AT_BAD, raw)


class TestSiteStartTimeGuard(unittest.TestCase):

    def setUp(self):
        np._GUI_RESET_FOR_TEST()

    def tearDown(self):
        np._GUI_RESET_FOR_TEST()

    def test_bad_time_does_not_stick_session_running(self):
        s = np._GuiSession()
        with mock.patch.object(np, "run_diagnostics",
                               side_effect=AssertionError("不该启动诊断")):
            ok, err = s.start_site("张伟", tested_at="2026-02-30 09:30")
        self.assertFalse(ok)
        self.assertEqual(err, np._GUI_TESTED_AT_BAD)
        self.assertFalse(s.is_running(), "非法时间不得把会话卡在「在跑」上")


class TestGuiMetaAndPage(unittest.TestCase):

    def test_site_items_bad_from_single_source(self):
        items = np._gui_meta()["site_items"]
        self.assertEqual(len(items), len(np.SITE_CHECK_ITEMS))
        for meta, src in zip(items, np.SITE_CHECK_ITEMS):
            self.assertEqual(meta["key"], src["key"])
            self.assertEqual(meta["bad"], list(src.get("bad") or []))

    def test_confirm_modal_and_seg_anchors(self):
        page = np._gui_page()
        self.assertIn('id="np-confirm-overlay"', page)
        self.assertIn('id="np-confirm-cancel"', page)
        self.assertIn('id="np-confirm-ok"', page)
        self.assertIn("window.__npCloseAsk", page)
        self.assertIn(".seg{", page)
        self.assertIn("on-bad", page)
        self.assertIn("on-na", page)
        self.assertIn('id="site-time" class="g-input num" type="text"', page)
        self.assertNotIn('type="datetime-local"', page,
                         "原生日历控件样式与设计语言不符")
        self.assertNotIn("confirm(", page,
                         "不得残留引擎原生 confirm(")


class TestCloseAskScript(unittest.TestCase):

    def test_json_literal_escaped_and_ascii_only(self):
        msg = '诊断仍在进行，已测完 3 项 · "引号" \\ 反斜杠'
        script = np._gui_close_ask_script(msg)
        self.assertTrue(script.startswith("(function(){"))
        self.assertIn("np-close-ask-unavailable", script,
                      "页面缺入口必须抛错才能回落原生对话框")
        m = re.search(r"window\.__npCloseAsk\((\{.*\})\);", script)
        self.assertIsNotNone(m, script)
        payload = json.loads(m.group(1))
        self.assertEqual(payload["message"], msg)
        self.assertTrue(script.isascii(),
                        "文案经 ensure_ascii 字面量入页, 避免内联脚本编码问题")


class TestCloseRequestBinding(unittest.TestCase):

    def test_staticmethod_and_reset(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import test_v1280_desktop_shell as shell
        np._GUI_RESET_FOR_TEST()
        try:
            self.assertIsNone(np._GuiHandler.close_request)
            win = shell._FakeWin()
            fw = shell._FakeWebview(win)
            with fw.install(), \
                 mock.patch.object(np, "_gui_geometry_load", return_value={}), \
                 mock.patch.object(np, "_gui_geometry_path", return_value="/tmp/np-gui.json"), \
                 mock.patch.object(np, "_gui_geometry_save", return_value=False), \
                 mock.patch.object(np, "_gui_window_is_maximized", return_value=False), \
                 mock.patch.object(np, "_gui_icon_path", return_value=None), \
                 mock.patch.object(np, "_gui_virtual_screen_bounds",
                                   return_value=(0, 0, 1920, 1080)):
                how = np._gui_launch_webview("http://127.0.0.1:1/?t=x")
            self.assertEqual(how, "webview")
            self.assertIsInstance(np._GuiHandler.__dict__["close_request"],
                                  staticmethod,
                                  "普通函数会绑成方法, 调用时多传 self 抛 TypeError")
            # 按 HTTP 处理器实例的描述符协议取用: staticmethod 不带 self
            probe = []
            np._GuiHandler.close_request = staticmethod(lambda: probe.append(1))
            np._GuiHandler.__dict__["close_request"].__get__(object())()
            self.assertEqual(probe, [1])
            np._GUI_RESET_FOR_TEST()
            self.assertIsNone(np._GuiHandler.close_request)
        finally:
            np._GUI_RESET_FOR_TEST()


if __name__ == "__main__":
    unittest.main(verbosity=2)
