# -*- coding: utf-8 -*-
"""v1.27.3: 其余模块实机审查修复回归 (M1–M6).

覆盖:
  M1 Bufferbloat / 测速负载延迟改测外网目标 + 空闲基线未测到不判 A;
     「不可判读」判据传导到根因 / 证据 / 指标卡 / 一页版 (2026-12-16 审查补)
  M2 _default_route_if_mtu 复用 _loopback_route_info 单一来源
  M3 静态 IP (DHCP Disabled) 不再报「未收到 Offer, 结果不完整」
  M4 WiFi 0 BSSID 不再判「干扰等级: 正常」
  M5 代理检测仅在默认路由走虚拟网卡时警告隧道
  M6 --json 下缺 scapy 的提示改道 stderr, 不污染纯 JSON stdout
"""
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import netpulse as np  # noqa: E402

GW = "192.168.1.1"


class TestBufferbloatExternalTarget(unittest.TestCase):
    """M1: 负载延迟必须测外网目标, 不能 ping 网关 (否则恒 0ms → 永远 A)."""

    def _run(self, idle, loaded, calls=None):
        pings = [idle, loaded]

        def fake_ping(host, count=10, timeout=15):
            if calls is not None:
                calls.append(host)
            return pings.pop(0)

        with mock.patch.object(np, "ping_host", side_effect=fake_ping), \
             mock.patch.object(np, "_download_speed_test",
                               return_value={"downloaded_bytes": 8 * 1024 * 1024}), \
             mock.patch.object(np.time, "sleep", lambda *a: None):
            return np.BufferbloatTester().detect()

    def test_pings_external_target_not_gateway(self):
        calls = []
        ok_ping = {"avg_ms": 10, "jitter_ms": 1, "loss_pct": 0, "max_ms": 20}
        res = self._run(dict(ok_ping), dict(ok_ping), calls=calls)
        self.assertEqual(calls, [np.BUFFERBLOAT_TARGET, np.BUFFERBLOAT_TARGET])
        self.assertNotEqual(np.BUFFERBLOAT_TARGET, GW)
        self.assertEqual(res.get("target"), np.BUFFERBLOAT_TARGET)
        self.assertNotIn("gateway", res)

    def test_idle_baseline_unreachable_not_graded_excellent(self):
        idle = {"avg_ms": 0, "jitter_ms": 0, "loss_pct": 100, "max_ms": 0}
        loaded = {"avg_ms": 0, "jitter_ms": 0, "loss_pct": 0, "max_ms": 0}
        res = self._run(idle, loaded)
        grade = res.get("grade", "")
        self.assertNotIn("优秀", grade)
        self.assertIn("无法判定", grade)
        self.assertFalse(res.get("idle_ok"))
        self.assertTrue(any(i.get("type") == "idle_baseline_failed"
                            for i in res.get("issues") or []))
        self.assertEqual(np.determine_status(res), "警告")
        self.assertIn("无法评估", res.get("summary", ""))
        rows = {m[0]: m for m in np._metrics_bufferbloat(res)}
        self.assertEqual(rows["评级"][2], "err")
        self.assertTrue(np._issues_bufferbloat(res))

    def test_idle_baseline_failed_is_not_a_root_cause(self):
        """空闲基线没测到时, 负载下延迟不得被当成「延迟增加」。

        回归 (2026-12-16 审查): 模块判「无法判定」、徽章「警告」, 根因层却按
        loaded − 0 = 150ms 报 CRITICAL「Bufferbloat 严重 (等级 无法判定…)」;
        指标卡写「空闲延迟 0 ms / 延迟增加 +150 ms」, 一页版明细写「+150 ms」。
        """
        lost = {"sent": 10, "received": 0, "loss_pct": 100.0,
                "avg_ms": 0, "jitter_ms": 0, "max_ms": 0}
        high = {"sent": 15, "received": 15, "loss_pct": 0.0,
                "avg_ms": 150, "jitter_ms": 2, "max_ms": 160}
        res = self._run(lost, high)
        self.assertIsNone(np._rule_bufferbloat({"bufferbloat": res}))
        eids = [e.id for e in np._evidence_bufferbloat(res)]
        self.assertNotIn("bufferbloat.load.bloat_ms", eids)
        rows = {m[0]: m for m in np._metrics_bufferbloat(res)}
        self.assertEqual(rows["空闲延迟"][1], "未测到")
        self.assertEqual(rows["延迟增加"][1], "—")
        self.assertEqual(np._fmt_kpi_for_detail("bufferbloat", res), "无法评估")

    def test_loaded_link_unusable_is_not_a_root_cause(self):
        """负载下丢包 ≥50%: 模块判「无法判定 (负载下链路不可用)」, 根因同样不触发
        —— 残余应答的 avg 不是负载下延迟。"""
        ok = {"sent": 10, "received": 10, "loss_pct": 0.0,
              "avg_ms": 10, "jitter_ms": 1, "max_ms": 12}
        lossy = {"sent": 15, "received": 6, "loss_pct": 60.0,
                 "avg_ms": 250, "jitter_ms": 30, "max_ms": 300}
        res = self._run(ok, lossy)
        self.assertIn("无法判定", res.get("grade", ""))
        self.assertIsNone(np._rule_bufferbloat({"bufferbloat": res}))
        self.assertEqual(np._fmt_kpi_for_detail("bufferbloat", res), "无法评估")

    def test_unusable_predicate_single_source(self):
        """「不可判读」判据: 三种无法判定 + 坏值都算; 正常结果与旧结果不误伤。"""
        self.assertFalse(np._bufferbloat_unusable(
            {"idle_ok": True, "load_warning": False, "loaded_loss_pct": 0}))
        self.assertFalse(np._bufferbloat_unusable({}), "旧结果无 idle_ok 键, 口径不变")
        self.assertTrue(np._bufferbloat_unusable({"idle_ok": False}))
        self.assertTrue(np._bufferbloat_unusable({"load_warning": True}))
        self.assertTrue(np._bufferbloat_unusable({"loaded_loss_pct": 60}))
        self.assertTrue(np._bufferbloat_unusable({"loaded_loss_pct": "坏值"}))

    def test_speedtest_latency_monitor_uses_external_target(self):
        seen = {}

        class FakeMonitor:
            def __init__(self, target):
                seen["target"] = target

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

        st = np.SpeedTester()
        with mock.patch.object(np, "get_default_gateway", return_value=GW), \
             mock.patch.object(np, "LatencyMonitor", FakeMonitor), \
             mock.patch.object(st, "test_http", return_value={"download_mbps": 300.0}), \
             mock.patch.object(st, "test_upload_domestic", return_value={"error": "未测"}), \
             mock.patch.object(st, "test_ookla", return_value=None):
            res = st.detect(live_ui=False, save_report=False)
        self.assertEqual(seen.get("target"), np.BUFFERBLOAT_TARGET)
        self.assertEqual(res.get("latency_target"), np.BUFFERBLOAT_TARGET)


class TestDhcpStaticIp(unittest.TestCase):
    """M3: 静态 IP (DHCP Disabled) 不应报「未收到 Offer, 结果不完整」."""

    def test_status_helper(self):
        for val, want in (("Disabled", "disabled"), ("Enabled", "enabled"),
                          ("", "unknown"), (None, "unknown"), ("Weird", "unknown")):
            with mock.patch.object(np, "_loopback_route_info",
                                   return_value={"dhcp": val}):
                self.assertEqual(np._dhcp_status_on_egress(), want, val)
        with mock.patch.object(np, "_loopback_route_info", return_value=None):
            self.assertEqual(np._dhcp_status_on_egress(), "unknown")

    def test_static_ip_skips_scapy_and_no_warning(self):
        class D(np.DHCPDetector):
            called = False

            def detect_scapy(self, timeout=10):
                self.called = True
                return [], None

        det = D()
        with mock.patch.object(np, "_dhcp_status_on_egress", return_value="disabled"):
            res = det.detect()
        self.assertFalse(det.called, "静态 IP 不应再发 Discover 抓 Offer")
        self.assertEqual(res.get("method"), "static")
        self.assertEqual(res.get("issues"), [])
        self.assertEqual(np.determine_status(res), "完成")
        self.assertIn("静态 IP", np._verdict_dhcp(res))
        self.assertIn("未启用 DHCP", res.get("summary", ""))
        self.assertEqual(np._issues_dhcp(res), [])

    def test_enabled_still_runs_scapy(self):
        class D(np.DHCPDetector):
            called = False

            def detect_scapy(self, timeout=10):
                self.called = True
                return [], None

            def detect_fallback(self):
                return []

        det = D()
        with mock.patch.object(np, "SCAPY_AVAILABLE", True), \
             mock.patch.object(np, "_dhcp_status_on_egress", return_value="enabled"):
            res = det.detect()
        self.assertTrue(det.called)
        self.assertNotEqual(res.get("method"), "static")


class TestWifiNoScan(unittest.TestCase):
    """M4: 0 个 BSSID (无线关闭/扫描失败) 不能判「干扰等级: 正常」."""

    def _detect(self, nets):
        with mock.patch.object(np, "get_wifi_networks", return_value=nets), \
             mock.patch.object(np, "run_cmd", return_value=(0, "", "")):
            return np.WiFiAnalyzer().detect()

    def test_zero_bssid_is_not_normal(self):
        res = self._detect([])
        self.assertEqual(res.get("overall_interference"), "未检测")
        self.assertEqual(res.get("env_interference"), "未检测")
        self.assertNotIn("正常", res.get("summary", ""))
        self.assertIn("无法评估", res.get("summary", ""))
        self.assertTrue(any(i.get("type") == "wifi_not_scanned"
                            for i in res.get("issues") or []))
        self.assertEqual(np.determine_status(res), "完成")
        self.assertIn("无法评估", np._verdict_wifi(res))
        self.assertEqual(np._metrics_wifi(res), [])
        self.assertEqual(np._evidence_wifi(res), [])

    def test_scanned_networks_still_graded(self):
        nets = [{"ssid": "Mine",
                 "bssids": [{"bssid": "aa:bb:cc:dd:ee:ff", "channel": 6,
                             "signal": 80}]}]
        res = self._detect(nets)
        self.assertEqual(res.get("overall_interference"), "正常")
        self.assertFalse(any(i.get("type") == "wifi_not_scanned"
                             for i in res.get("issues") or []))


class TestProxyVpnEgress(unittest.TestCase):
    """M5: 只有默认路由走虚拟网卡才警告隧道链路."""

    VPB = [{"name": "VirtualBox Host-Only Network",
            "description": "VirtualBox Host-Only Ethernet Adapter", "status": "Up"},
           {"name": "et-svc", "description": "et-svc Tunnel", "status": "Up"}]

    def _detect(self, egress, vpns=None):
        det = np.ProxyDetector()
        with mock.patch.object(det, "_read_wininet",
                               return_value={"proxy_enable": False,
                                             "proxy_endpoint": None,
                                             "auto_config_url": None}), \
             mock.patch.object(det, "_read_winhttp", return_value={}), \
             mock.patch.object(det, "_read_env", return_value={}), \
             mock.patch.object(det, "_read_hosts",
                               return_value={"total_entries": 0, "hijacked": [],
                                             "suspicious": [], "software_maps": [],
                                             "suppressed": 0}), \
             mock.patch.object(det, "_read_vpn_adapters",
                               return_value=self.VPB if vpns is None else vpns), \
             mock.patch.object(np, "_loopback_route_info",
                               return_value={"alias": egress} if egress else None):
            return det.detect()

    def test_physical_egress_downgrades_to_info(self):
        res = self._detect("以太网")
        vpn_issues = [i for i in res["issues"] if i.get("type") == "vpn_adapter"]
        self.assertEqual(len(vpn_issues), 1)
        self.assertEqual(vpn_issues[0]["severity"], "info")
        self.assertIn("未占用出口", vpn_issues[0]["message"])
        self.assertEqual(np.determine_status(res), "完成")
        rows = {m[0]: m for m in np._metrics_proxy(res)}
        self.assertEqual(rows["VPN/虚拟网卡"][2], "ok")
        self.assertFalse(res.get("vpn_affects_egress"))

    def test_virtual_egress_keeps_warning(self):
        res = self._detect("et-svc")
        vpn_issues = [i for i in res["issues"] if i.get("type") == "vpn_adapter"]
        self.assertEqual(vpn_issues[0]["severity"], "warning")
        self.assertIn("默认路由走虚拟/VPN 网卡", vpn_issues[0]["message"])
        self.assertTrue(res.get("vpn_affects_egress"))
        self.assertEqual(np.determine_status(res), "警告")

    def test_no_vpn_no_route_lookup(self):
        det = np.ProxyDetector()
        with mock.patch.object(det, "_read_wininet",
                               return_value={"proxy_enable": False,
                                             "proxy_endpoint": None,
                                             "auto_config_url": None}), \
             mock.patch.object(det, "_read_winhttp", return_value={}), \
             mock.patch.object(det, "_read_env", return_value={}), \
             mock.patch.object(det, "_read_hosts",
                               return_value={"total_entries": 0, "hijacked": [],
                                             "suspicious": [], "software_maps": [],
                                             "suppressed": 0}), \
             mock.patch.object(det, "_read_vpn_adapters", return_value=[]), \
             mock.patch.object(np, "_loopback_route_info") as route:
            det.detect()
        route.assert_not_called()


class TestJsonScapyPurity(unittest.TestCase):
    """M6: --json 下缺 scapy 的提示不得写进 stdout."""

    def test_warning_goes_to_stderr_not_stdout(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(np, "_ensure_scapy", return_value=False), \
             mock.patch.object(np, "FORCE_NO_SCAPY", False), \
             mock.patch.object(np, "SCAPY_AVAILABLE", False), \
             mock.patch.object(np, "SCAPY_OFFER_STATE",
                               np.SCAPY_OFFER_STATE_NEVER):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                np._precheck_dhcp_scapy(["dhcp"], as_json=True)
        self.assertEqual(out.getvalue(), "", "stdout 不得混入提示文本")
        self.assertIn("scapy 未安装", err.getvalue())

    def test_available_scapy_skips_install_prompt(self):
        with mock.patch.object(np, "_ensure_scapy", return_value=True), \
             mock.patch.object(np, "SCAPY_AVAILABLE", True), \
             mock.patch.object(np, "ensure_scapy") as ens:
            np._precheck_dhcp_scapy(["dhcp"], as_json=True)
        ens.assert_not_called()

    def test_non_dhcp_keys_no_precheck(self):
        with mock.patch.object(np, "_ensure_scapy") as es:
            np._precheck_dhcp_scapy(["wifi"], as_json=True)
        es.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
