# -*- coding: utf-8 -*-
"""判读口径横向修正测试 — v1.26.6

2026-11-30 Simon 实机反馈「58.3 Mbps · 协商 1000 Mbps · 已达本工具测量上限」
自相矛盾 → 环回测速已修 (v1.26.5)。本文件覆盖其余模块的**同类**判读口径缺陷,
共 21 条, 编号与 docs/judgement-audit-2026-11-30.md 一致:

  第 1 批 · 事实性错误 (12)
    M1  linkspeed is_wifi 靠字符串猜, 不用权威 media_type
    M2  linkspeed 档位 warn 区间不产 issue (绿徽章 + 无发现项)
    M3  dhcp 抢答写进 errors, determine_status 看不到
    M4  dhcp scapy+fallback 降级无提示
    M5  dhcp 一律建议「装 scapy」, 与事实矛盾
    M6  lan _issues_lan 不读 res["issues"] (橙徽章 + 空卡片)
    M7  wifi 干扰等级取全域最差信道, 与客户端当前信道无关
    M8  egress 把 Persistent Routes 行当默认路由 (真网关被标成假网关)
    M9  egress 结论恒说「检测到多外网出口」
    M10 egress 8 个 issue type 只覆盖 3 个的建议
    B1  speedtest 无 issues/assessment → 状态恒「完成」
    B2  speedtest 工具失败被写成「下载 0 Mbps 接近不可用」
    B3  bufferbloat 负载下全丢包 → 评级「A 优秀」
    B4  bufferbloat issues 是裸字符串 → 严重度丢失
    B7  iperf3 无 issues/assessment → 状态恒「完成」
  第 2 批 · 口径分裂 (9)
    M2  linkspeed 档位阈值与 issue 阈值同源 (见上)
    M4/M5 dhcp (见上)
    B5  bufferbloat bloat 边界三路打架
    B6  iperf3 UDP 固定发包率被当吞吐告警
    B8  gateway 抖动文案阈值与触发阈值不符
    B9  tcpcc 同一问题报两个并发级别
    X1  虚拟口判定三份关键字表
    X2  THRESHOLDS 四份死配置

跑用: cd 到项目根目录, `py -3.13 tests/test_v1266_judgement.py`
"""
import inspect
import os
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import netpulse as np  # noqa: E402


GW = "192.168.1.1"


# ── 工具 ────────────────────────────────────────────────────────────────

def _adapter(name="以太网", desc="Realtek PCIe GbE Family Controller",
             media="802.3", speed=100.0, virtual=False, status="Up"):
    return {"name": name, "description": desc, "status": status,
            "media_type": media, "link_speed": f"{speed} Mbps",
            "virtual": virtual}


class TestLinkspeed(unittest.TestCase):
    """M1 / M2 · 链路速率"""

    def _detect(self, adapters):
        with mock.patch.object(np, "get_network_adapters", return_value=adapters), \
             mock.patch.object(np, "run_ps", return_value=(0, "", "")), \
             mock.patch.object(np, "get_default_gateway", return_value=GW):
            return np.LinkSpeedDetector().detect()

    def test_m1_wifi_identified_by_media_type(self):
        """M1: MediaType=Native 802.11 的网卡必须判为 WiFi, 哪怕描述里没有 802.11。"""
        res = self._detect([_adapter(name="WLAN",
                                     desc="Intel(R) Wi-Fi 6E AX211 160MHz",
                                     media="Native 802.11", speed=866.7)])
        wifi = [a for a in res["adapters"] if a.get("is_wifi")]
        self.assertEqual(len(wifi), 1,
                         "AX211 的 MediaType 是 Native 802.11, 必须判为 WiFi")

    def test_m1_wired_not_misjudged_as_wifi(self):
        res = self._detect([_adapter(media="802.3", speed=1000.0)])
        self.assertFalse(res["adapters"][0]["is_wifi"])

    def test_m1_wifi_not_reported_as_wired(self):
        """M1 落地: WiFi 网卡不得出现在「有线」档位表述里。"""
        res = self._detect([_adapter(name="WLAN", desc="Intel(R) Wi-Fi 6E AX211 160MHz",
                                     media="Native 802.11", speed=866.7)])
        verdict = np._verdict_linkspeed(res) if hasattr(np, "_verdict_linkspeed") else ""
        text = verdict + json_text(res)
        self.assertNotIn("有线", text,
                         "WiFi 网卡不得被表述成「有线」档位偏低")

    def test_m2_low_tier_produces_issue(self):
        """M2: 千兆端口协商到百兆 → 档位 warn, 探针必须产 issue, 状态随之升。"""
        res = self._detect([_adapter(media="802.3", speed=100.0)])
        issues = res.get("issues") or []
        self.assertTrue(issues,
                        "档位偏低 (100 Mbps) 必须产 issue, 否则徽章绿着却没有发现项")
        self.assertEqual(np.determine_status(res), "警告",
                         "档位偏低时状态应为警告, 不是完成")

    def test_m2_ok_tier_no_issue(self):
        res = self._detect([_adapter(media="802.3", speed=1000.0)])
        self.assertFalse(res.get("issues"))
        self.assertEqual(np.determine_status(res), "完成")

    def test_m2_wifi_uses_wifi_threshold(self):
        """M2: WiFi 走 WiFi 阈值 (150) —— 72 Mbps 属档位偏低, 同样要产 issue。"""
        res = self._detect([_adapter(name="WLAN", desc="Intel(R) Wi-Fi 6E AX211",
                                     media="Native 802.11", speed=72.2)])
        self.assertTrue(res.get("issues"),
                        "72 Mbps 的 WiFi 低于 WiFi 正常档 (150), 属档位偏低, 应产 issue")


class TestDhcp(unittest.TestCase):
    """M3 / M4 / M5 · DHCP 检测"""

    def _detect(self, scapy_servers, current_dhcp="192.168.1.1",
                scapy_available=True):
        fallback = [{"source": "ipconfig", "server_ip": current_dhcp}] \
            if current_dhcp else []

        class D(np.DHCPDetector):
            def detect_scapy(self, timeout=10):
                if not scapy_available:
                    return [], "scapy 未安装"
                return scapy_servers, None

            def detect_fallback(self):
                return fallback

        with mock.patch.object(np, "get_default_gateway", return_value=GW), \
             mock.patch.object(np, "SCAPY_AVAILABLE", scapy_available):
            return D().detect()

    def test_m3_conflict_enters_issues(self):
        """M3: DHCP 抢答必须进 issues, 状态随之升, 不再写「正常」。"""
        res = self._detect([{"server_ip": "192.168.1.200"}], current_dhcp="192.168.1.1")
        self.assertTrue(res.get("dhcp_conflict"))
        issues = res.get("issues") or []
        self.assertTrue(any("抢答" in (i.get("message") or i.get("text") or "")
                            for i in issues),
                        "DHCP 抢答必须出现在 issues 里, 否则 determine_status 看不到")
        self.assertNotEqual(np.determine_status(res), "完成",
                            "检测到抢答时状态不应是「完成」")

    def test_m3_conflict_not_only_in_errors(self):
        res = self._detect([{"server_ip": "192.168.1.200"}], current_dhcp="192.168.1.1")
        self.assertFalse(any("抢答" in e for e in res.get("errors") or []),
                         "抢答只应在 issues, 不应留在 errors 里被当成信息级")

    def test_m4_fallback_method_has_hint(self):
        """M4: scapy 可用但没收到 Offer (scapy+fallback) 必须提示, 不能写「正常」。"""
        res = self._detect([], scapy_available=True)
        self.assertEqual(res.get("method"), "scapy+fallback")
        verdict = np._verdict_dhcp(res)
        self.assertNotIn("正常", verdict,
                         "完整检测没拿到结果时结论不能写「正常」")

    def test_m4_no_scapy_has_hint(self):
        res = self._detect([], scapy_available=False)
        self.assertEqual(res.get("method"), "ipconfig")
        self.assertIn("降级", np._verdict_dhcp(res))

    def test_m5_no_scapy_advice_only_when_needed(self):
        """M5: 抢答时不得再建议「安装 scapy」—— 抢答正是靠 scapy 检出的。"""
        res = self._detect([{"server_ip": "192.168.1.200"}], current_dhcp="192.168.1.1")
        items = np._issues_dhcp(res)
        for it in items:
            self.assertNotIn("安装 scapy", it.get("action") or "",
                             "已用 scapy 检出抢答, 不该再建议装 scapy")

    def test_m5_scapy_missing_advice_present(self):
        res = self._detect([], scapy_available=False)
        items = np._issues_dhcp(res)
        self.assertTrue(any("scapy" in (it.get("action") or "") for it in items),
                        "确实没装 scapy 时, 应给安装建议")


class TestDns(unittest.TestCase):
    """C-04 / C-05 / C-07 · DNS 检测"""

    def _detect(self, system_dns, query_results=None):
        query_results = query_results or {}

        def fake_query(dns_ip, domain, timeout=2.5):
            return query_results.get((dns_ip, domain), (None, 2500))

        with mock.patch.object(np, "get_dns_servers",
                               return_value=list(system_dns)), \
             mock.patch.object(np, "_dns_query", side_effect=fake_query), \
             mock.patch.object(np, "run_ps", return_value=(0, "", "")):
            return np.DNSTester().detect()

    def test_c04_no_system_dns_not_normal(self):
        """C-04: 系统 DNS 为空 (没取到) 不得判「正常」。"""
        res = self._detect([])
        self.assertNotEqual(res.get("assessment"), "正常",
                            "未取到系统 DNS 时不得判正常")
        self.assertTrue(res.get("issues"),
                        "未取到系统 DNS 必须产出发现项")
        self.assertNotEqual(np.determine_status(res), "完成",
                            "未取到系统 DNS 时状态不应是「完成」")

    def test_c04_verdict_says_not_detected(self):
        res = self._detect([])
        self.assertIn("未检测到", np._verdict_dns(res))

    def test_c05_all_fail_avg_is_none_not_zero(self):
        """C-05: 全部失败时平均响应是「没测到」(None), 不是 0.0 ms。"""
        res = self._detect(["223.5.5.5"])
        self.assertIsNone(res.get("current_avg_ms"),
                          "全部失败时 current_avg_ms 应为 None, 不是 0")
        for s in res.get("per_server") or []:
            if s.get("dns_server") == "223.5.5.5":
                self.assertIsNone(s.get("avg_ms"),
                                  "不可用的 DNS 服务器不应显示 0.0 ms")

    def test_c05_metric_card_shows_dash_not_zero(self):
        res = self._detect(["223.5.5.5"])
        metrics = np._metrics_dns(res)
        avg_card = [m for m in metrics if m[0] == "当前 DNS 平均"]
        self.assertTrue(avg_card)
        self.assertNotIn("0.0 ms", avg_card[0][1],
                         "没测到时指标卡不得显示「0.0 ms」")
        self.assertEqual(avg_card[0][2], "err",
                         "没测到时指标卡应标红, 不是绿色")

    def test_c07_threshold_single_source(self):
        """C-07: 「慢」的阈值取自 THRESHOLDS, 报告层与徽章同一处。"""
        src = inspect.getsource(np)
        self.assertIn('THRESHOLDS["dns"]["avg_time_ms"]', src,
                      "DNS 慢判定必须读 THRESHOLDS")
        # 报告层不得再硬编码 100ms / 50ms 判慢
        m = inspect.getsource(np._issues_dns)
        self.assertNotIn("cur_avg > 100", m,
                         "报告层不得硬编码 100ms 判慢")
        self.assertNotIn("max(50.0,", m,
                         "报告层不得硬编码 50ms 判慢")

    def test_c08_hijack_advice_not_fixed_public_dns(self):
        """C-08: 劫持条目的建议不得写死「改用 AliDNS」。"""
        res = {"dns_hijack": True, "system_dns": ["223.5.5.5"],
               "current_avg_ms": 10.0, "current_success_count": 4,
               "current_total_count": 4, "success_count": 24,
               "total_count": 24, "per_server": [], "issues": []}
        items = np._issues_dns(res)
        for it in items:
            self.assertNotIn("改用 AliDNS", it.get("action", ""),
                             "劫持场景写死「改用公共 DNS」不成立")
            self.assertNotIn("无需更换", it.get("text", ""),
                             "劫持场景不该同时说「无需更换」")


class TestArpRoute(unittest.TestCase):
    """C-03 / C-09 / C-10 / C-11 · ARP 与路由表"""

    ROUTE_OUT = (
        "===========================================================================\n"
        "IPv4 Route Table\n"
        "===========================================================================\n"
        "Active Routes:\n"
        "Network Destination        Netmask          Gateway       Interface  Metric\n"
        "          0.0.0.0          0.0.0.0   172.25.131.254   172.25.131.131    281\n"
        "          0.0.0.0          0.0.0.0  25.255.255.254  192.168.193.104  10034\n"
        "===========================================================================\n"
    )

    ALIAS = {"172.25.131.131": "以太网",
             "192.168.193.104": "ZeroTier One [9f77fc393e225015]"}

    def _route(self):
        def fake_run(cmd, *a, **k):
            return 0, self.ROUTE_OUT, ""
        with mock.patch.object(np, "run_cmd", side_effect=fake_run), \
             mock.patch.object(np, "_iface_alias_by_ip", return_value=dict(self.ALIAS)):
            return np.RouteTableAnalyzer().detect()

    def _arp(self, arp_out, gateway="172.25.131.254"):
        def fake_run(cmd, *a, **k):
            if "arp" in cmd:
                return 0, arp_out, ""
            return 0, "", ""
        with mock.patch.object(np, "run_cmd", side_effect=fake_run), \
             mock.patch.object(np, "get_default_gateway", return_value=gateway):
            return np.ARPAnalyzer().detect()

    def test_c03_vpn_placeholder_not_counted_as_real_route(self):
        """C-03: VPN 占位路由要能识别 (route print 的 Interface 列是 IP)。"""
        res = self._route()
        issues = res.get("issues") or []
        for i in issues:
            self.assertNotEqual(i.get("type"), "multiple_default",
                                "VPN 占位路由被当成了多条真实默认路由")
        summary = res.get("summary", "")
        self.assertNotIn("多条默认路由", summary,
                         "VPN 占位路由导致误报多条默认路由")

    def test_c03_alias_map_used(self):
        """C-03: 判定必须走 IP→接口别名映射, 不是直接拿 IP 匹配关键字。"""
        self.assertTrue(callable(np._iface_alias_by_ip))
        m = np._iface_alias_by_ip()
        self.assertIsInstance(m, dict)

    def test_c09_arp_summary_not_count_info_as_problem(self):
        """C-09: ARP summary 只数真实问题, info 级不算。"""
        arp_out = (
            "Interface: 172.25.131.131 --- 0x2\n"
            "  Internet Address      Physical Address      Type\n"
            "  172.25.131.254        4c-09-b4-fc-ac-f0     dynamic\n"
        )
        res = self._arp(arp_out)
        # 构造一个纯 info 的 issue 场景: 网关 MAC 被多个 IP 使用
        arp_out2 = (
            "Interface: 172.25.131.131 --- 0x2\n"
            "  Internet Address      Physical Address      Type\n"
            "  172.25.131.254        4c-09-b4-fc-ac-f0     dynamic\n"
            "  172.25.131.10         4c-09-b4-fc-ac-f0     dynamic\n"
            "  172.25.131.11         4c-09-b4-fc-ac-f0     dynamic\n"
            "  172.25.131.12         4c-09-b4-fc-ac-f0     dynamic\n"
        )
        res2 = self._arp(arp_out2)
        n_real = np._count_real_issues(res2.get("issues") or [])
        self.assertNotIn(f"{len(res2.get('issues') or [])} 个问题",
                         res2.get("summary", ""),
                         "summary 不得把 info 级条目算成问题")

    def test_c10_arp_action_matches_issue_type(self):
        """C-10: ARP 建议按 issue 类型给, 不得一律写「检查 ARP 欺骗」。"""
        res = {"issues": [
            {"type": "gateway_arp_missing", "severity": "warning",
             "message": "ARP 表中未找到网关 172.25.131.254 的条目",
             "detail": "可能尚未与网关通信，或 ARP 缓存已过期"}]}
        items = np._issues_arp(res)
        self.assertTrue(items)
        action = items[0].get("action") or ""
        self.assertNotIn("ARP 欺骗", action,
                         "缓存过期类问题的建议不得指向 ARP 欺骗")
        self.assertTrue(action, "真实问题必须给出建议")

    def test_c11_route_summary_not_count_info_as_problem(self):
        res = self._route()
        self.assertNotIn(f"{len(res.get('issues') or [])} 个问题",
                         res.get("summary", ""),
                         "summary 不得把 info 级条目算成问题")


class TestLan(unittest.TestCase):
    """M6 · LAN 设备扫描"""

    def test_m6_issues_lan_consumes_probe_issues(self):
        """M6: 探针产出的 issues 必须被报告层渲染出来。"""
        res = {"device_count": 3,
               "devices": [{"mac": "AA-BB-CC-DD-EE-01", "vendor": "X"},
                           {"mac": "AA-BB-CC-DD-EE-02", "vendor": "X"},
                           {"mac": "AA-BB-CC-DD-EE-03", "vendor": "X"}],
               "issues": [{"severity": "warning",
                           "message": "网关 192.168.1.1 未出现在扫描结果中, 可能隔离或离线"}]}
        items = np._issues_lan(res)
        self.assertTrue(items, "探针的 issue 必须在卡片里显示出来")
        self.assertTrue(any("网关" in it["text"] for it in items))

    def test_m6_severity_preserved(self):
        res = {"device_count": 1, "devices": [{"mac": "A", "vendor": "X"}],
               "issues": [{"severity": "critical", "message": "严重问题"}]}
        items = np._issues_lan(res)
        self.assertTrue(items)
        self.assertIn(items[0]["severity"], ("异常", "警告"))

    def test_m6_unknown_vendor_is_info_not_warning(self):
        """M6: 「厂商未知」是信息级事实, 不应升状态。"""
        res = {"device_count": 2,
               "devices": [{"mac": "A", "vendor": ""}, {"mac": "B", "vendor": ""}],
               "issues": []}
        self.assertEqual(np.determine_status(res), "完成",
                         "厂商未知不该让模块变成警告")

    def test_m6_empty_scan_still_reported(self):
        res = {"device_count": 0, "devices": [], "issues": []}
        items = np._issues_lan(res)
        self.assertTrue(any("未扫描到" in it["text"] for it in items))


class TestWifi(unittest.TestCase):
    """M7 · WiFi 分析"""

    def _detect(self, nets, current_channel=6):
        def fake_run(cmd, *a, **k):
            if "netsh" in cmd and "interfaces" in cmd:
                return 0, (f"Name                   : WLAN\n"
                           f"Channel                : {current_channel}\n"
                           f"SSID                   : Mine\n"), ""
            return 0, "", ""

        with mock.patch.object(np, "get_wifi_networks", return_value=nets), \
             mock.patch.object(np, "run_cmd", side_effect=fake_run):
            return np.WiFiAnalyzer().detect()

    @staticmethod
    def _crowd(ch, n, band_ssid="Crowd"):
        return {"ssid": band_ssid,
                "bssids": [{"bssid": f"aa:bb:cc:00:00:{i:02d}", "channel": ch,
                            "signal": 70} for i in range(n)]}

    def test_m7_current_channel_grade_not_global_worst(self):
        """M7: 客户端在干扰轻微的信道上, 不得报「严重干扰」。"""
        nets = [self._crowd(1, 8),
                {"ssid": "Mine", "bssids": [{"bssid": "dd:ee:ff:00:00:01",
                                            "channel": 6, "signal": 80}]}]
        res = self._detect(nets, current_channel=6)
        self.assertNotIn("严重", res.get("overall_interference", ""),
                         "客户端信道只有轻微干扰, 不得判「严重干扰」")
        self.assertNotEqual(np.determine_status(res), "异常",
                            "误报的严重干扰会让模块异常并扣 20 分")

    def test_m7_grade_and_advice_same_band(self):
        """M7: 建议信道必须与当前频段一致, 且不能等于客户端当前信道。"""
        nets = [self._crowd(1, 8),
                {"ssid": "Mine", "bssids": [{"bssid": "dd:ee:ff:00:00:01",
                                            "channel": 6, "signal": 80}]}]
        res = self._detect(nets, current_channel=6)
        cur = res.get("current_channel")
        summary = res.get("summary", "")
        verdict = np._verdict_wifi(res)
        for text in (summary, verdict):
            import re as _re
            for m in _re.finditer(r"建议\s*(?:2\.4G|5G)?\s*信道[: ]\s*(\d+)", text):
                self.assertNotEqual(int(m.group(1)), cur,
                                    "不能建议换到自己当前所在的信道")


class TestEgress(unittest.TestCase):
    """M8 / M9 / M10 · 多出口检测"""

    ROUTE_WITH_PERSISTENT = (
        "===========================================================================\n"
        "Active Routes:\n"
        "Network Destination        Netmask          Gateway       Interface  Metric\n"
        "          0.0.0.0          0.0.0.0   172.25.131.254   172.25.131.131    281\n"
        "          0.0.0.0          0.0.0.0  25.255.255.254  192.168.193.104  10034\n"
        "===========================================================================\n"
        "Persistent Routes:\n"
        "  Network Address          Netmask  Gateway Address  Metric\n"
        "          0.0.0.0          0.0.0.0   172.25.131.254  Default\n"
        "===========================================================================\n"
    )

    def _detect(self, route_out=None):
        out = route_out if route_out is not None else self.ROUTE_WITH_PERSISTENT

        def fake_run(cmd, *a, **k):
            if "route print" in cmd:
                return 0, out, ""
            return 0, "", ""

        with mock.patch.object(np, "run_cmd", side_effect=fake_run), \
             mock.patch.object(np, "parse_tracert_output", return_value=[]), \
             mock.patch.object(np, "ping_host", return_value={
                 "avg_ms": 10, "jitter_ms": 1, "loss_pct": 0, "max_ms": 20,
                 "min_ms": 8, "success_rate": 100}):
            return np.MultiEgressDetector().detect()

    def test_m8_persistent_route_not_a_default_route(self):
        """M8: route print 的 Persistent Routes 行不得计入默认路由。"""
        res = self._detect()
        routes = res.get("default_routes") or []
        for r in routes:
            self.assertNotEqual(str(r.get("interface", "")).lower(), "default",
                                "Persistent Routes 行被当成了默认路由")

    def test_m8_real_gateway_not_marked_fake(self):
        """M8: 真网关不得出现在「VPN 占位路由」里。"""
        res = self._detect()
        real = [r for r in (res.get("default_routes") or [])
                if not np._is_known_fake_gateway(r.get("gateway", ""))
                and not np._is_vpn_interface(r.get("interface", ""))]
        self.assertTrue(any(r.get("gateway") == "172.25.131.254" for r in real),
                        "真网关 172.25.131.254 必须在真实默认路由里")

    def test_m8_same_parser_as_default_gateway(self):
        """M8: 解析规则必须与 get_default_gateway 一致 (≥5 列)。"""
        src = inspect.getsource(np.MultiEgressDetector.detect)
        self.assertNotIn('len(parts) >= 4 and parts[0] == "0.0.0.0"',
                         src,
                         "默认路由解析不得再用 ≥4 列 (会把 Persistent Routes 行算进去)")

    def test_m9_verdict_reflects_issue_nature(self):
        """M9: 结论句不得对任何问题都说「多外网出口」。"""
        res = {"default_routes": [{"destination": "0.0.0.0", "mask": "0.0.0.0",
                                   "gateway": "192.168.1.1", "interface": "以太网",
                                   "metric": "1"}],
               "issues": [{"type": "all_first_hops_timed_out", "severity": "warning",
                           "message": "到 223.5.5.5 的第一跳无响应",
                           "detail": "可能是 ICMP 被过滤"}]}
        verdict = np._verdict_egress(res)
        self.assertNotIn("多外网出口", verdict,
                         "ICMP 被过滤不是多出口, 结论不能说「检测到多外网出口」")

    def test_m9_multiple_routes_still_says_multiple(self):
        res = {"default_routes": [
            {"gateway": "192.168.1.1", "interface": "以太网", "metric": "1"},
            {"gateway": "10.0.0.1", "interface": "以太网2", "metric": "2"}],
            "issues": [{"type": "multiple_default_routes", "severity": "warning",
                        "message": "检测到多个默认路由"}]}
        self.assertIn("多外网出口", np._verdict_egress(res))

    def test_m10_all_issue_types_have_action(self):
        """M10: 每个非 info 级 issue type 都要有对应建议。"""
        types = ["multiple_default_routes", "multiple_default",
                 "vpn_detected", "all_first_hops_timed_out",
                 "some_first_hops_timed_out", "multiple_first_hops",
                 "egress_failure", "fake_gateway_present"]
        for t in types:
            res = {"default_routes": [], "issues": [
                {"type": t, "severity": "warning", "message": f"msg {t}",
                 "detail": "detail"}]}
            items = np._issues_egress(res)
            self.assertTrue(items, f"issue type {t} 未被渲染")
            action = items[0].get("action") or ""
            self.assertNotIn("联系网络管理员确认多出口配置", action,
                             f"issue type {t} 落到了通用默认建议, 与问题性质不符")


class TestSpeedtest(unittest.TestCase):
    """B1 / B2 · 宽带测速"""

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

    def _detect(self, http, upload=None, ookla=None):
        st = np.SpeedTester()
        with mock.patch.object(np, "get_default_gateway", return_value=GW), \
             mock.patch.object(np, "LatencyMonitor", self._Monitor), \
             mock.patch.object(st, "test_http", return_value=http), \
             mock.patch.object(st, "test_upload_domestic",
                               return_value=upload if upload is not None
                               else {"error": "未测"}), \
             mock.patch.object(st, "test_ookla",
                               return_value=ookla if ookla is not None else None):
            return st.detect(live_ui=False)

    def test_b1_results_carry_issues_and_assessment(self):
        """B1: speedtest 必须产出 issues 与 assessment, 状态由数据决定。"""
        res = self._detect({"download_mbps": 5.0})
        self.assertIn("issues", res, "speedtest 结果缺 issues")
        self.assertIn("assessment", res, "speedtest 结果缺 assessment")

    def test_b1_low_rate_is_not_completed(self):
        res = self._detect({"download_mbps": 5.0})
        self.assertNotEqual(np.determine_status(res), "完成",
                            "下载 5 Mbps 不该是「完成」+ 健康分 100")

    def test_b1_good_rate_completed(self):
        res = self._detect({"download_mbps": 300.0})
        self.assertEqual(np.determine_status(res), "完成")

    def test_b2_tool_failure_not_reported_as_zero_speed(self):
        """B2: 工具失败不得报成「下载速率仅 0 Mbps, 接近不可用」。"""
        res = self._detect({"error": "所有测速源均失败"})
        items = np._issues_speedtest(res)
        for it in items:
            self.assertNotIn("接近不可用", it.get("text", ""),
                             "工具失败被当成了链路结论")
            self.assertNotIn("仅 0 Mbps", it.get("text", ""),
                             "工具失败被当成了 0 Mbps 链路结论")

    def test_b2_real_zero_speed_still_reported(self):
        """B2 反向: 真的测到 0 Mbps 仍要报 (区分「没测到」与「测到是 0」)。"""
        res = {"download_mbps": 0.0, "upload_mbps": None}
        items = np._issues_speedtest(res)
        self.assertTrue(any("不可用" in it["text"] for it in items),
                        "真测到 0 Mbps 应照常报出")


class TestBufferbloat(unittest.TestCase):
    """B3 / B4 / B5 · Bufferbloat"""

    def _detect(self, idle_ping, loaded_ping, load_bytes=64 * 1024 * 1024):
        pings = [idle_ping, loaded_ping]

        def fake_ping(gateway, count=10, timeout=15):
            return pings.pop(0) if pings else idle_ping

        def fake_dl(url, target_bytes=None, overall_timeout=None, callback=None):
            return {"downloaded_bytes": load_bytes // 8}

        with mock.patch.object(np, "get_default_gateway", return_value=GW), \
             mock.patch.object(np, "ping_host", side_effect=fake_ping), \
             mock.patch.object(np, "_download_speed_test", side_effect=fake_dl), \
             mock.patch.object(np.time, "sleep", lambda *a: None):
            return np.BufferbloatTester().detect()

    def test_b3_full_loss_not_graded_excellent(self):
        """B3: 负载下 100% 丢包不得判「A (优秀)」。"""
        res = self._detect(
            {"avg_ms": 10, "jitter_ms": 1, "loss_pct": 0, "max_ms": 20},
            {"avg_ms": 0, "jitter_ms": 0, "loss_pct": 100, "max_ms": 0})
        grade = res.get("grade") or res.get("bufferbloat_grade") or ""
        self.assertNotIn("优秀", grade,
                         "负载下全丢包说明负载期链路不可用, 不得判「优秀」")
        self.assertTrue(res.get("issues"), "负载下全丢包必须产出发现项")

    def test_b4_issues_are_dicts_with_severity(self):
        """B4: issues 必须是带 severity 的 dict, 严重度不能在传递中丢失。"""
        res = self._detect(
            {"avg_ms": 10, "jitter_ms": 1, "loss_pct": 0, "max_ms": 20},
            {"avg_ms": 250, "jitter_ms": 30, "loss_pct": 0, "max_ms": 300})
        issues = res.get("issues") or []
        self.assertTrue(issues)
        for i in issues:
            self.assertIsInstance(i, dict, f"issue 必须是 dict, 实际 {type(i)}")
            self.assertIn(i.get("severity"), ("warning", "critical", "info"),
                          "issue 必须带英文 severity")

    def test_b4_critical_bloat_raises_status(self):
        """B4: 探针自述「严重」时状态必须是异常, 不是警告。"""
        res = self._detect(
            {"avg_ms": 10, "jitter_ms": 1, "loss_pct": 0, "max_ms": 20},
            {"avg_ms": 250, "jitter_ms": 30, "loss_pct": 0, "max_ms": 300})
        self.assertEqual(np.determine_status(res), "异常",
                         "探针写「严重 Bufferbloat」时状态应为异常")

    def test_b5_boundary_consistent(self):
        """B5: bloat=30 在探针 / 报告层 / 根因三处行为一致。"""
        res = self._detect(
            {"avg_ms": 10, "jitter_ms": 1, "loss_pct": 0, "max_ms": 20},
            {"avg_ms": 40, "jitter_ms": 3, "loss_pct": 0, "max_ms": 45})
        probe_flag = bool(res.get("issues"))
        report_flag = bool(np._issues_bufferbloat(res))
        self.assertEqual(probe_flag, report_flag,
                         "bloat=30 时探针与报告层判定不一致")
        root_flag = bool(np._rule_bufferbloat({"bufferbloat": res}))
        self.assertEqual(report_flag, root_flag,
                         "bloat=30 时报告层与根因规则判定不一致")


class TestIperf3(unittest.TestCase):
    """B6 / B7 · iperf3"""

    def _detect(self, down, up, udp=False):
        st = np.Iperf3Tester()
        with mock.patch.object(st, "_find_iperf3", return_value=r"C:\iperf3.exe"), \
             mock.patch.object(st, "_run_one_direction",
                               side_effect=[down, up]):
            return st.detect(server="1.2.3.4", udp=udp)

    def test_b7_results_carry_issues_and_assessment(self):
        res = self._detect({"bitrate_mbps": 5.0}, {"bitrate_mbps": 4.0})
        self.assertIn("issues", res, "iperf3 结果缺 issues")
        self.assertIn("assessment", res, "iperf3 结果缺 assessment")

    def test_b7_low_throughput_not_completed(self):
        res = self._detect({"bitrate_mbps": 2.0}, {"bitrate_mbps": 2.0})
        self.assertNotEqual(np.determine_status(res), "完成",
                            "到服务器 2 Mbps 不该是「完成」")

    def test_b7_one_side_failure_not_completed(self):
        res = self._detect({"bitrate_mbps": 100.0}, {"error": "连接被拒绝"})
        self.assertNotEqual(np.determine_status(res), "完成",
                            "上传方向失败时状态不应是「完成」")

    def test_b6_udp_no_throughput_alert(self):
        """B6: UDP 固定 1 Mbps 发包率, 不得报成吞吐告警。"""
        res = {"udp": True, "download_mbps": 1.0, "upload_mbps": 1.0,
               "download_jitter_ms": 3.0, "upload_jitter_ms": 4.0,
               "download_loss_pct": 0.0, "upload_loss_pct": 0.0}
        items = np._issues_iperf3(res)
        for it in items:
            self.assertNotIn("吞吐仅", it.get("text", ""),
                             "UDP 模式的固定发包率被当成了吞吐告警")

    def test_b6_tcp_low_throughput_still_reported(self):
        res = {"udp": False, "download_mbps": 1.0, "upload_mbps": 1.0}
        items = np._issues_iperf3(res)
        self.assertTrue(any("吞吐" in it["text"] for it in items),
                        "TCP 模式下低吞吐仍要报")


class TestGateway(unittest.TestCase):
    """B8 · 网关探测"""

    def test_b8_jitter_text_matches_threshold(self):
        """B8: 抖动告警文案里的阈值必须等于实际触发阈值。"""
        import re
        src = inspect.getsource(np.probe_gateway_v2)
        # 断言: 每个抖动分支的触发阈值与文案阈值一致
        branches = re.findall(
            r"if jitter >= (\d+):.*?title=f\"网关抖动 \{jitter\}ms 超过阈值 (\d+)ms\"",
            src, re.S)
        self.assertTrue(branches, "未找到抖动判定分支")
        for trigger, shown in branches:
            self.assertEqual(trigger, shown,
                             f"抖动触发阈值 {trigger}ms 与文案阈值 {shown}ms 不一致")
        # 废弃实现 (GatewayTester) 同样要一致
        src2 = inspect.getsource(np.GatewayTester.detect)
        branches2 = re.findall(
            r"if jitter >= (\d+):.*?网关抖动 \{jitter\}ms 超过阈值 (\d+)ms",
            src2, re.S)
        for trigger, shown in branches2:
            self.assertEqual(trigger, shown,
                             f"废弃实现里触发阈值 {trigger}ms 与文案阈值 {shown}ms 不一致")


class TestTcpcc(unittest.TestCase):
    """B9 · TCP 并发能力"""

    def _res(self):
        return {"levels": [
            {"level": 800, "success_rate": 100, "p95_ms": 900},
            {"level": 1600, "success_rate": 100, "p95_ms": 2200},
            {"level": 3200, "success_rate": 100, "p95_ms": 400},
        ], "summary": "TCP 并发能力 3200"}

    def test_b9_single_level_reported(self):
        """B9: 同一问题只报一个并发级别, 探针与结论取同一级别。"""
        res = self._res()
        verdict = np._verdict_tcpcc(res)
        levels = re_levels(verdict)
        self.assertEqual(len(levels), 1,
                         f"结论里出现了多个并发级别: {levels}")
        self.assertEqual(levels[0], 1600,
                         "结论应取最高并发级别里 p95 超标的那条")


class TestSingleSource(unittest.TestCase):
    """X1 / X2 · 单一来源"""

    def test_x1_virtual_iface_keywords_unified(self):
        """X1: 虚拟口关键字表不得再有互不相同的多份。"""
        src = inspect.getsource(np)
        tables = re.findall(r"^_?\w*VIRTUAL\w*_KEYWORDS\s*=\s*\(", src, re.M)
        self.assertLessEqual(
            len(tables), 1,
            f"仍存在多份虚拟口关键字表: {tables}")

    def test_x1_same_interface_same_verdict(self):
        """X1: 同一接口名在三处判定结论必须一致。"""
        for name in ("ZeroTier One [9f77fc]", "vEthernet (WSL)", "以太网"):
            a = np._is_vpn_interface(name)
            b = np._is_virtual_iface(name)
            self.assertEqual(a, b,
                             f"接口 {name!r} 在两处判定结论不一致 "
                             f"(vpn={a}, virtual={b})")

    def test_x2_no_dead_threshold_config(self):
        """X2: THRESHOLDS 里不得留无人读取的配置段。"""
        src = inspect.getsource(np)
        dead = []
        for key in ("speedtest", "bufferbloat", "tcpcc", "external"):
            seg = np.THRESHOLDS.get(key)
            if not isinstance(seg, dict):
                continue
            for sub, val in seg.items():
                if not isinstance(val, dict):
                    continue
                for k2 in val:
                    # 阈值键名出现在源码里 (除 THRESHOLDS 定义本身) 即为被读取
                    if src.count(k2) <= 1:
                        dead.append(f"{key}.{sub}.{k2}")
        self.assertEqual(dead, [],
                         f"THRESHOLDS 里这些配置无人读取: {dead}")


# ── 小工具 ──────────────────────────────────────────────────────────────

def json_text(res):
    import json
    try:
        return json.dumps(res, ensure_ascii=False, default=str)
    except Exception:
        return str(res)


def re_levels(text):
    import re
    return [int(x) for x in re.findall(r"并发\s*[≥>]?\s*(\d+)", text or "")]


if __name__ == "__main__":
    unittest.main(verbosity=2)
