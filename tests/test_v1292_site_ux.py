# -*- coding: utf-8 -*-
"""v1.29.2 现场检测 UX 与 Linux 输入法修复的回归测试。

覆盖本次修的 8 处:
  P1 Linux 输入法: --ozone-platform=x11 (Wayland 下 Chromium 原生 IME 只支持
     text-input-v1, 仅 weston 实现 → GNOME 下彻底无输入法)
  P2 签约带宽归一化: 300 / 300兆 / 1G 等现场常见写法 (原先报告写「未填写」)
  P3 一页报告多项待整改不再丢失 (原先只保留最后一项)
  P4 完整版报告含现场信息 (原先一个字段都没有)
  P5 步骤条是活的 (原先永远停在第 1 步)
  P6 禁用按钮有视觉区分 (原先满血藏蓝)
  P7 返回入口显眼 + 核对面板有出口
  P8 GUI 报告口径与文件版一致 + meta_manual 不泄漏英文键名
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np


class TestLinuxIme(unittest.TestCase):
    """P1: Linux 中文输入法 (用户主诉: 只能英文输入)。"""

    def test_posix_with_display_gets_x11(self):
        """有 DISPLAY (XWayland 可用) → 强制 x11 后端, 走 XIM/GTK IM 模块。"""
        old = dict(os.environ)
        try:
            os.environ.pop("NETPULSE_CHROME_OZONE", None)
            os.environ["DISPLAY"] = ":0"
            args = np._gui_linux_ime_args()
            self.assertIn("--ozone-platform=x11", args)
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_no_display_no_override(self):
        """纯 Wayland 无 XWayland → 追加 x11 会起不来窗口, 不加。"""
        old = dict(os.environ)
        try:
            os.environ.pop("NETPULSE_CHROME_OZONE", None)
            os.environ.pop("DISPLAY", None)
            self.assertEqual(np._gui_linux_ime_args(), [])
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_user_override_wins(self):
        """用户显式指定后端 → 尊重, 不覆写 (留后门给特殊环境)。"""
        old = dict(os.environ)
        try:
            os.environ["NETPULSE_CHROME_OZONE"] = "wayland"
            self.assertEqual(np._gui_linux_ime_args(),
                             ["--ozone-platform=wayland"])
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_browser_launch_passes_ime_args(self):
        """启动参数真的带上了 IME 修复 —— 否则函数写了也没人调。"""
        src = open(os.path.join(ROOT, "netpulse.py"), encoding="utf-8").read()
        self.assertIn("args += _gui_linux_ime_args()", src)

    def test_page_has_composition_handlers(self):
        """页面层 IME 保护: 组字中不允许提交 (否则客户名写进报告的是拼音)。"""
        html = np._gui_page()
        self.assertIn("compositionstart", html)
        self.assertIn("compositionend", html)
        self.assertIn("state.composing", html)


class TestPlanNorm(unittest.TestCase):
    """P2: 签约带宽归一化 (原先「300」「300兆」「1G」→ 报告写「未填写」)。"""

    def test_common_field_writings(self):
        for raw, want in [("300M", "300M"), ("300", "300M"),
                          ("300 Mbps", "300M"), ("300兆", "300M"),
                          ("300M宽带", "300M"), ("1G", "1000M"),
                          ("1Gbps", "1000M"), ("2.5G", "2500M")]:
            got, err = np._gui_norm_plan(raw)
            self.assertIsNone(err, "%r 应被接受" % raw)
            self.assertEqual(got, want, "%r 归一化不对" % raw)

    def test_empty_allowed(self):
        """空 = 不做达标判定 (报告只报实测值)。"""
        self.assertEqual(np._gui_norm_plan(""), ("", None))
        self.assertEqual(np._gui_norm_plan(None), ("", None))

    def test_invalid_rejected(self):
        for raw in ("abc", "-5", "0"):
            got, err = np._gui_norm_plan(raw)
            self.assertIsNotNone(err, "%r 应被拒绝" % raw)
            self.assertIsNone(got)


class TestSiteReportData(unittest.TestCase):
    """P3 / P4: 现场数据在报告里不能丢。"""

    def _report(self, checks, note="备注"):
        run = {"app": "NetPulse", "version": "1.29.2",
               "generated_at": np.datetime.now(),
               "status": {"gateway": "完成"}, "results": {"gateway": {"x": 1}},
               "evidence": {}, "keys": ["gateway"], "system": {},
               "duration_ms": 1, "total_modules": 1}
        np.LAST_RUN = dict(run)
        return np.build_report(site_check=checks,
                               meta_manual={"customer": "张伟·幸福小区3-502",
                                            "tested_at": "2026-12-28 18:00",
                                            "plan": "300M"},
                               site_note=note)

    def test_brief_v2_keeps_all_bad_rows(self):
        """P3: 多项待整改 → 一页报告里全部列出 (原先只留最后一项)。"""
        rep = self._report({"power_ups": "无 UPS 备用",
                             "temp_humidity": "无空调",
                             "cable_label": "无标签",
                             "onu_led": "正常（PON 常亮）"})
        html = np.render_report_html_brief_v2(rep)
        self.assertEqual(html.count("[待整改]"), 3,
                         "3 项待整改应全部出现在一页报告里")
        for nm in ("机柜供电与 UPS", "机房温湿度", "线缆整理与标签"):
            self.assertIn(nm, html, "%s 应在待整改清单里" % nm)

    def test_full_report_has_site_info(self):
        """P4: 完整版报告原先一个现场字段都没有 → 专家会诊拿不到现场输入。"""
        rep = self._report({"power_ups": "正常"}, "机房温控良好")
        html = np.render_report_html_customer(rep)
        self.assertIn('id="site-info"', html, "完整版应含现场检测信息区块")
        self.assertIn("张伟", html, "完整版应含客户名")
        self.assertIn("机房温控良好", html, "完整版应含现场备注")
        for it in np.SITE_CHECK_ITEMS:
            self.assertIn(it["label"], html, "%s 应在完整版里" % it["label"])

    def test_full_report_no_empty_block_for_normal_run(self):
        """非现场流程的报告 → 不塞空的现场区块。"""
        run = {"app": "NetPulse", "version": "1.29.2",
               "generated_at": np.datetime.now(), "status": {},
               "results": {"gateway": {"x": 1}}, "evidence": {},
               "keys": ["gateway"], "system": {}, "duration_ms": 1,
               "total_modules": 1}
        np.LAST_RUN = dict(run)
        html = np.render_report_html_customer(np.build_report())
        self.assertNotIn('id="site-info"', html)

    def test_gui_view_manual_keys_are_chinese(self):
        """P8: meta_manual 的内部英文字段名不得泄漏给技术员/客户。"""
        run = {"app": "NetPulse", "version": "1.29.2",
               "generated_at": np.datetime.now(), "status": {},
               "results": {"gateway": {"x": 1}}, "evidence": {},
               "keys": ["gateway"], "system": {}, "duration_ms": 1,
               "total_modules": 1}
        np.LAST_RUN = dict(run)
        rep = np.build_report(
            meta_manual={"customer": "张伟", "tested_at": "2026-12-28 18:00",
                         "plan": "300M"})
        view = np._gui_report_view(rep)
        manual = view.get("site", {}).get("manual")
        self.assertTrue(manual, "应有手输信息")
        labels = [p[0] for p in manual]
        for cn in ("客户名称", "检测时间", "签约带宽"):
            self.assertIn(cn, labels)
        for en in ("customer", "tested_at", "plan"):
            self.assertNotIn(en, labels)

    def test_gui_view_shows_all_six_items(self):
        """P8: 屏幕版与文件版口径一致 —— 未勾选的项也显示「未检查」。"""
        run = {"app": "NetPulse", "version": "1.29.2",
               "generated_at": np.datetime.now(), "status": {},
               "results": {"gateway": {"x": 1}}, "evidence": {},
               "keys": ["gateway"], "system": {}, "duration_ms": 1,
               "total_modules": 1}
        np.LAST_RUN = dict(run)
        rep = np.build_report(site_check={"power_ups": "正常"})
        view = np._gui_report_view(rep)
        items = view.get("site", {}).get("items")
        self.assertEqual(len(items), len(np.SITE_CHECK_ITEMS),
                         "屏幕版应显示全部 6 项 (含未检查)")


class TestSitePageUx(unittest.TestCase):
    """P5 / P6 / P7: 页面层 UX。"""

    def setUp(self):
        self.html = np._gui_page()

    def test_steps_bar_is_live(self):
        """P5: 步骤条原先零 JS 写入 → 永远停在第 1 步。"""
        self.assertIn("function setStep(", self.html)
        self.assertIn("setStep(3)", self.html)   # 进核对面板
        self.assertIn("setStep(4)", self.html)   # 产出报告
        self.assertIn("setStep(2)", self.html)   # 自动诊断

    def test_steps_done_style_exists(self):
        """P5: 有「已完成」态的 CSS (原先只有 on 一个状态)。"""
        self.assertRegex(self.html, r"\.g-steps>i\.done")
        self.assertRegex(self.html, r"\.g-steps \.ln\.done")

    def test_steps_bar_outside_wizard(self):
        """P5: 步骤条原先在向导卡内 → 进核对面板时整个消失。"""
        m = re.search(r'id="site-steps"[^>]*>', self.html)
        self.assertTrue(m)
        # 步骤条必须在 #site-wizard 之前 (共用层, 两面板都可见)
        self.assertLess(self.html.index('id="site-steps"'),
                        self.html.index('id="site-wizard"'))

    def test_disabled_button_has_style(self):
        """P6: 禁用按钮原先满血藏蓝, 用户看不出它被禁用。"""
        self.assertRegex(self.html, r"\.g-btn:disabled")

    def test_back_button_is_prominent(self):
        """P7: 返回按钮原先是 12.5px 灰字 (对比度 2.6:1), 无箭头。"""
        self.assertIn("btn-site-back", self.html)
        self.assertIn("← 返回主页", self.html)
        self.assertRegex(self.html, r'id="btn-site-back" class="g-link2"')

    def test_check_panel_has_exit(self):
        """P7: 核对面板原先没有任何退出出口 (客户名填错只能重跑 5–10 分钟)。"""
        self.assertIn("btn-site-check-back", self.html)

    def test_inputs_disable_spellcheck(self):
        """中文客户名不该带红色拼写波浪线; 且不许自动填上一单的客户名。"""
        for i in ("site-cust", "site-plan", "site-note"):
            m = re.search(r'id="%s"[^>]*>' % i, self.html)
            self.assertTrue(m, "找不到 #%s" % i)
            self.assertIn('spellcheck="false"', m.group(0), "#%s 应关拼写检查" % i)
            self.assertIn('autocomplete="off"', m.group(0), "#%s 应关自动填充" % i)

    def test_note_is_textarea_with_counter(self):
        """现场备注是长文本, 单行 input 装不下。"""
        self.assertRegex(self.html, r'<textarea id="site-note"')
        self.assertIn('id="site-note-count"', self.html)

    def test_busy_state_shows_real_reason(self):
        """409 busy 返回的是 {reason:"busy"} 没有 err → 原先一律显示「启动失败」。"""
        self.assertIn("已有诊断进行中", self.html)
        self.assertIn("已有其他任务进行中", self.html)

    def test_posts_have_catch(self):
        """网络失败时原先无 .catch → 页面毫无反馈, 用户以为程序卡死。"""
        self.assertRegex(self.html, r"无法连接后台服务")

    def test_partial_failure_not_silent(self):
        """PDF 生成失败 (无 Chromium) 是最常见的部分失败, 原先静默吞掉。"""
        self.assertIn("部分交付物生成失败", self.html)


class TestMenuNumbering(unittest.TestCase):
    """「选项 6」编号错误: 客户交付物上不该出现终端菜单键位。"""

    def test_site_is_menu_key_5_not_6(self):
        """事实依据: 终端工具区键位 = 5 现场检测 / 6 持续盯障 / 7 高级 / A 管理。

        v1.26.0 场景区腾出键位后重排 (原 6/7/9/A → 现 5/6/7/A), 报告模板沿用了
        重排前的旧编号 —— 客户按 6 去找却找不到入口。
        """
        items = dict((k, n) for k, n, _d in np._SCENE_TOOL_ITEMS)
        self.assertEqual(items.get("5"), "现场检测",
                         "现场检测应是菜单 [5]")
        self.assertEqual(items.get("6"), "持续盯障",
                         "[6] 是持续盯障, 不是现场检测")
        self.assertNotEqual(items.get("6"), "现场检测",
                            "[6] 绝不能是现场检测")

    def test_brief_v2_has_no_menu_numbering(self):
        """一页客户报告里不得出现「选项 N」这类终端菜单编号。"""
        run = {"app": "NetPulse", "version": "1.29.2",
               "generated_at": np.datetime.now(), "status": {},
               "results": {"gateway": {"x": 1}}, "evidence": {},
               "keys": ["gateway"], "system": {}, "duration_ms": 1,
               "total_modules": 1}
        np.LAST_RUN = dict(run)
        rep = np.build_report(
            meta_manual={"customer": "张伟", "tested_at": "2026-12-28 18:00",
                         "plan": "300M"})
        html = np.render_report_html_brief_v2(rep)
        self.assertNotIn("选项 6", html, "客户交付物不应出现旧编号「选项 6」")
        self.assertNotRegex(html, r"选项\s*\d",
                            "客户交付物不应出现任何终端菜单编号")
        self.assertIn("现场检测报告", html, "仍应标明是现场检测报告")


class TestSiteWizardFlow(unittest.TestCase):

    def test_plan_normalized_on_start(self):
        s = np._GuiSession()
        ok, err = s.start_site("测试客户", tested_at="2026-12-28 18:00",
                               plan="300兆")
        self.assertTrue(ok, err)
        self.assertEqual(s._site["plan"], "300M")

    def test_invalid_plan_rejected_before_start(self):
        """非法带宽必须在 _begin 之前拒 —— 否则会话卡在「在跑」上。"""
        s = np._GuiSession()
        ok, err = s.start_site("测试客户", tested_at="2026-12-28 18:00",
                               plan="abc")
        self.assertFalse(ok)
        self.assertTrue(err)
        self.assertEqual(s.snapshot()["phase"], "idle")

    def test_terminal_site_normalizes_plan(self):
        """终端 --site 也必须归一化 —— 原先把原文直接传报告层, 报告层正则强制要
        M/MBS 后缀 → 现场写「300兆」会被判「未填写签约带宽」且不做达标判定。
        GUI 与终端共用 _gui_norm_plan 这一处判据, 不另立第二套。"""
        src = open(os.path.join(ROOT, "netpulse.py"), encoding="utf-8").read()
        # run_site_visit 里必须调用 _gui_norm_plan 并把归一化结果回写
        body = src.split("def run_site_visit(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("_gui_norm_plan(plan)", body,
                      "终端现场检测应调用 _gui_norm_plan 归一化签约带宽")
        self.assertIn("plan = plan_norm", body,
                      "归一化结果必须回写到 plan, 否则报告层拿到的仍是原文")


if __name__ == "__main__":
    unittest.main()
