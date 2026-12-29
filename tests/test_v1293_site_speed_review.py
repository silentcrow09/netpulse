# -*- coding: utf-8 -*-
"""v1.29.3 现场检测审核修复回归测试。

覆盖:
- GUI 现场检测启用 Ookla 官方测速 (与终端 --site 同口径) 与自动选点
- Ookla 海外节点 (valid=False) 不参与本地宽带判档
- 签约带宽未达标 → 探针 issues / 模块状态同源 (不再只页面判、徽章仍绿)
- test_http 国内两源择优 (取较高值, 避免源侧限速误判为宽带不达标)
- 一页版 KPI 上行来源副标题与阈值文案同源
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import netpulse as np  # noqa: E402


class _Monitor:
    def __init__(self, *a, **k):
        pass

    def start(self):
        return True

    def wait_samples(self, *a, **k):
        return True

    def median_rtt(self, since=None):
        return 20.0

    def series_since(self, *a, **k):
        return []

    def stop(self):
        pass


def _detect(http=None, upload=None, ookla=None, plan_mbps=None):
    st = np.SpeedTester()
    http = http if http is not None else {"download_mbps": 300.0}
    upload = upload if upload is not None else {"upload_mbps": 30.0}
    with mock.patch.object(np, "LatencyMonitor", _Monitor), \
         mock.patch.object(st, "test_http", return_value=http), \
         mock.patch.object(st, "test_upload_domestic", return_value=upload), \
         mock.patch.object(st, "test_ookla", return_value=ookla):
        return st.detect(live_ui=False, plan_mbps=plan_mbps, use_speedtest_net=True)


class TestOoklaOverseaNotJudged(unittest.TestCase):
    """海外节点 (valid=False) 的跨境速率不得成为本地宽带判档依据。"""

    def test_oversea_ookla_falls_back_to_domestic_http(self):
        ok_oversea = {"download_mbps": 5.0, "upload_mbps": 1.0,
                      "valid": False, "server_country": "Germany"}
        down, up = np._speedtest_eff_rates(280.0, 30.0, ok_oversea)
        self.assertEqual(down, 280.0)
        self.assertEqual(up, 30.0)

    def test_oversea_ookla_only_is_not_measured(self):
        """HTTP 源全失败、只有海外 Ookla 测通 → 报「未取到有效测速结果」而非跨境低速率。"""
        ok_oversea = {"download_mbps": 5.0, "upload_mbps": 1.0, "valid": False}
        res = _detect(http={"error": "所有 HTTP 测速服务器均不可用或太慢"},
                      ookla=ok_oversea)
        self.assertFalse(res["measured"])
        self.assertNotIn("Ookla", res["summary"])
        self.assertFalse(np._metrics_speedtest(res) and
                         any("5.0 Mbps" in str(m) for m in np._metrics_speedtest(res)))

    def test_domestic_ookla_still_preferred(self):
        ok_cn = {"download_mbps": 420.0, "upload_mbps": 40.0, "valid": True}
        res = _detect(ookla=ok_cn)
        self.assertEqual(res["assessment"], "测速速率正常")
        self.assertIn("420", res["summary"])


class TestPlanSpeedCriterion(unittest.TestCase):
    """签约带宽达标判据下沉到探针 (判级口径: 探针状态与发现项同源)。"""

    def test_plan_unmet_produces_issue_and_warns(self):
        res = _detect(http={"download_mbps": 60.0}, plan_mbps=1000)
        types = [i.get("type") for i in res["issues"]]
        self.assertIn("plan_speed_low", types)
        self.assertNotEqual(np.determine_status(res), "完成")

    def test_plan_met_keeps_completed(self):
        # 300M 签约测出 280M (93%) → 达标, 无 plan_speed_low
        res = _detect(http={"download_mbps": 280.0}, plan_mbps=300)
        self.assertNotIn("plan_speed_low", [i.get("type") for i in res["issues"]])
        self.assertEqual(np.determine_status(res), "完成")

    def test_no_plan_keeps_legacy_behaviour(self):
        res = _detect(http={"download_mbps": 60.0}, plan_mbps=None)
        self.assertNotIn("plan_speed_low", [i.get("type") for i in res["issues"]])

    def test_pass_ratio_single_source(self):
        self.assertAlmostEqual(np.SPEEDTEST_PLAN_PASS_RATIO, 0.9, places=6)
        # 阈值恰好 90% 达标, 89% 不达标 (报告层与探针同判)
        self.assertTrue(300 * 0.9 <= 270)
        html_met = self._brief(plan="300M", down=270.0)
        self.assertIn("达标", html_met)
        html_unmet = self._brief(plan="300M", down=250.0)
        self.assertIn("未达标", html_unmet)

    def _brief(self, plan, down):
        rep = {"generated_at": "2026-12-29 09:00", "version": "v1.29.3",
               "health": {"score": 98, "grade": "A", "label": "网络良好"},
               "counts": {}, "summary": {}, "modules": [{
                   "key": "speedtest", "name": "测速", "status": "完成",
                   "verdict": "测速正常", "issues": [], "raw": {
                       "download_mbps": down, "upload_mbps": 30.0,
                       "measured": True}}],
               "meta_manual": {"customer": "测试客户", "plan": plan}}
        return np.render_report_html_brief_v2(rep)

    def test_brief_method_label_not_dash_when_upload_measured(self):
        html = self._brief(plan="300M", down=280.0)
        # fixture 未给 upload_method, 有上行值时副标题应给出实际来源而非「—」
        self.assertIn('<div class="delta">国内测速节点</div>', html)


class TestMultiSourceHttp(unittest.TestCase):
    """国内两源择优, 取较高值; 速率曲线取最优源那段。"""

    def test_picks_faster_of_two_domestic_sources(self):
        st = np.SpeedTester()
        calls = []

        def fake_multi(url, threads=4, target_bytes=0, overall_timeout=20,
                       max_duration=None, on_sample=None, series=None):
            calls.append(url)
            mbps = 80.0 if "tencent" in url else 260.0
            if series is not None:
                series.append((0.5, mbps))
            return {"download_mbps": mbps, "downloaded_mb": 80.0}

        series = []
        with mock.patch.object(np, "_download_speed_multi", side_effect=fake_multi):
            r = st.test_http(series=series)
        self.assertEqual(len(calls), 2)
        self.assertEqual(r["download_mbps"], 260.0)
        self.assertEqual(series, [(0.5, 260.0)])
        self.assertEqual(len(r["sources"]), 2)

    def test_oversea_fallback_only_when_both_domestic_fail(self):
        st = np.SpeedTester()
        calls = []

        def fake_multi(url, **kw):
            calls.append(url)
            if "cloudflare" in url:
                return {"download_mbps": 40.0, "downloaded_mb": 30.0}
            return None

        with mock.patch.object(np, "_download_speed_multi", side_effect=fake_multi):
            r = st.test_http()
        self.assertTrue(any("cloudflare" in c for c in calls))
        self.assertIn("海外", r.get("note", ""))


class TestGuiSiteEnablesOokla(unittest.TestCase):
    def setUp(self):
        self._saved = {k: np.SPEEDTEST_CONFIG.get(k) for k in
                       ("use_speedtest_net", "ookla_server_id", "node", "plan_mbps")}
        np.SPEEDTEST_CONFIG["node"] = None
        np.SPEEDTEST_CONFIG["plan_mbps"] = None

    def tearDown(self):
        for k, v in self._saved.items():
            np.SPEEDTEST_CONFIG[k] = v

    def test_start_site_turns_on_ookla_with_auto_server(self):
        np.SPEEDTEST_CONFIG["ookla_server_id"] = np.OOKLA_DEFAULT_SERVER_ID
        np.SPEEDTEST_CONFIG["use_speedtest_net"] = False
        s = np._GuiSession()
        np._GUI_RESET_FOR_TEST()

        class _DummyThread:
            def __init__(self, *a, **kw):
                pass

            def start(self):
                pass

        with mock.patch.object(np.threading, "Thread", _DummyThread):
            ok, err = s.start_site("测试客户", plan="300M")
        self.assertTrue(ok, err)
        self.assertTrue(np.SPEEDTEST_CONFIG["use_speedtest_net"])
        self.assertIsNone(np.SPEEDTEST_CONFIG["ookla_server_id"],
                          "未手动指定时应交给 Ookla 自动选本地节点")

    def test_start_site_restores_plan_mbps_after_run(self):
        np.SPEEDTEST_CONFIG["plan_mbps"] = None
        seen = []
        run = {"app": "NetPulse", "version": "x", "generated_at": "2026-12-29 09:00",
               "status": {}, "results": {"gateway": {"x": 1}}, "evidence": {},
               "keys": ["gateway"], "system": {}, "duration_ms": 1,
               "total_modules": 1}
        s = np._GuiSession()
        np._GUI_RESET_FOR_TEST()
        orig_rd = np.run_diagnostics

        def _rd(*a, **kw):
            seen.append(np.SPEEDTEST_CONFIG.get("plan_mbps"))
            np.LAST_RUN = dict(run)
            return run

        with mock.patch.object(np, "run_diagnostics", side_effect=_rd), \
             mock.patch.object(np, "_enrich_diagnosis_evidence",
                               side_effect=lambda d, r, e: d), \
             mock.patch.object(np, "diagnose", return_value=None), \
             mock.patch.object(np, "build_report", return_value=None):
            ok, err = s.start_site("测试客户", plan="300M")
            self.assertTrue(ok, err)
            s._thread.join(timeout=5)
        self.assertEqual(seen, [300.0])
        self.assertIsNone(np.SPEEDTEST_CONFIG.get("plan_mbps"),
                          "诊断结束后必须复原 plan_mbps, 不污染后续普通诊断")


if __name__ == "__main__":
    unittest.main()
