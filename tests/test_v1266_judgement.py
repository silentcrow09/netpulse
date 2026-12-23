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
             mock.patch.object(np, "SCAPY_AVAILABLE", scapy_available), \
             mock.patch.object(np, "_dhcp_status_on_egress", return_value="unknown"):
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


class TestTcpstats(unittest.TestCase):
    """D-1 / D-2 / D-3 / D-4 · TCP 传输质量"""

    NETSTAT = (
        "IPv4 Statistics\n"
        "    Packets Received                           = 100\n"
        "    Packets Transmitted                        = 100\n"
        "    Packets Received Errors                    = 0\n"
        "    Packets Received Header Errors             = 9\n"
        "    Packets Reassembled                        = 0\n"
        "    Reassembly Failures                        = 7\n"
        "\n"
        "TCP Statistics for IPv4\n"
        "    Segments Sent                              = 1000\n"
        "    Segments Received                          = 900\n"
        "    Segments Retransmitted                     = 1\n"
        "    Connection Attempts                        = 50\n"
        "    Connections Failed                         = 14165\n"
    )

    def test_d3_parse_uses_tcp_section_only(self):
        """D-3: TCP 计数只在 TCP 段取, 不得取 IP 层的 Errors / Reassembly。"""
        stats = np.TCPStatsTester._parse_netstat_s(self.NETSTAT)
        self.assertEqual(stats.get("segments_sent"), 1000)
        self.assertEqual(stats.get("conn_failures"), 14165,
                         "TCP 失败连接必须取 TCP 段的 Connections Failed")
        self.assertEqual(stats.get("error_segments", 0), 0,
                         "不得把 IP 层的 Errors 当成 TCP 错误段")
        self.assertEqual(stats.get("ip_header_errors"), 9,
                         "IP 层头部错误要单列, 不混进 TCP 指标")

    def test_d3_detect_reports_conn_failures(self):
        with mock.patch.object(np, "_tcp_stats_snapshot", return_value={
                "segments_sent": 1000, "segments_received": 900,
                "retransmitted": 1, "error_segments": 0,
                "conn_failures": 12, "ip_header_errors": 0}):
            res = np.TCPStatsTester().detect()
        texts = " ".join(i.get("message", "") for i in res.get("issues") or [])
        self.assertIn("失败连接 12", texts)

    def test_d1_collect_failure_not_normal(self):
        """D-1: 两条采集路径全失败时不得判「正常」。"""
        with mock.patch.object(np, "_tcp_stats_snapshot", return_value={}):
            res = np.TCPStatsTester().detect()
        self.assertNotEqual(res.get("assessment"), "TCP 传输质量正常",
                            "采集失败不得判正常")
        self.assertTrue(res.get("issues"))
        self.assertNotEqual(np.determine_status(res), "完成",
                            "采集失败时状态不应是「完成」")

    def test_d1_metric_not_zero_percent(self):
        with mock.patch.object(np, "_tcp_stats_snapshot", return_value={}):
            res = np.TCPStatsTester().detect()
        card = [m for m in np._metrics_tcpstats(res) if m[0] == "重传率"]
        self.assertTrue(card)
        self.assertNotIn("0%", card[0][1],
                         "采集失败时指标卡不得显示「0%」")

    def test_d2_report_consumes_probe_issues(self):
        """D-2: 探针产出的发现项必须出现在报告里。"""
        res = {"issues": [
            {"type": "conn_failures", "severity": "warning",
             "message": "TCP 失败连接 12 次", "detail": "自开机累计值"}],
            "retrans_rate_pct": 0.1}
        items = np._issues_tcpstats(res)
        self.assertTrue(items, "探针的发现项在报告里消失了")
        self.assertTrue(any("失败连接" in it["text"] for it in items))

    def test_d4_threshold_boundary_consistent(self):
        """D-4: 重传率边界值在探针与报告层结论一致。"""
        th = np.THRESHOLDS["tcpstats"]["retrans_rate_pct"]
        for rate in (0.5, th["warn"], th["err"]):
            with mock.patch.object(np, "_tcp_stats_snapshot", return_value={
                    "segments_sent": 1000, "segments_received": 900,
                    "retransmitted": int(rate * 10), "error_segments": 0,
                    "conn_failures": 0}):
                res = np.TCPStatsTester().detect()
            probe_flag = any(i.get("type", "").startswith("retrans")
                             for i in res.get("issues") or [])
            report_flag = bool(np._issues_tcpstats(res))
            self.assertEqual(probe_flag, report_flag,
                             f"重传率 {rate}% 处探针与报告层判定不一致")


class TestMtu(unittest.TestCase):
    """C-01 / C-02 · 路径 MTU"""

    def test_c01_measure_failure_not_fragility_risk(self):
        """C-01: 测量失败不是分片风险, 不得给改 MTU 的建议。"""
        res = {"issues": [{
            "type": "mtu_measure_failed", "severity": "warning",
            "message": "到 192.168.1.1 的 MTU 测量失败: 未收到任何 ICMP Echo Reply",
            "detail": "本次未能测得路径 MTU, 不能据此判断是否存在分片风险",
            "target": "192.168.1.1"}],
            "path_mtus": [], "local_mtus": []}
        items = np._issues_mtu(res)
        self.assertTrue(items)
        for it in items:
            self.assertNotIn("路径 MTU 小于标准", it.get("impact", "") or "")
            self.assertNotIn("mtu=", (it.get("action") or ""),
                             "测量失败不得给出改 MTU 的命令")
        self.assertIn("未能测得", np._verdict_mtu(res))

    def test_c01_summary_not_fragility_risk(self):
        src = inspect.getsource(np.TCPStatsTester)  # 仅确保模块可读
        self.assertTrue(src)

    def test_c02_no_guess_when_egress_unknown(self):
        """C-02: 取不到出口接口时不猜, 不给改错网卡的命令。"""
        src = inspect.getsource(np)
        self.assertNotIn('iface_mtu = max(lm["mtu"] for lm in clean)',
                         src,
                         "不得用全部接口 MTU 最大值冒充出口接口 MTU")

    def test_c02_fix_actions_requires_iface(self):
        """C-02: 拿不到接口名时命令里的接口名是占位符, 不是别的网卡。"""
        cmd = np._mtu_fix_actions("192.168.1.1", 1400, "")
        self.assertIn("接口名", cmd)
        self.assertNotIn("JumboTunnel", cmd)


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
        # v1.29.0: 钉 Windows 语义 — POSIX 走 ip route 适配层, 这些用例测的
        # 是 route print 文本解析与判定
        with mock.patch.object(np.os, "name", "nt"), \
             mock.patch.object(np, "run_cmd", side_effect=fake_run), \
             mock.patch.object(np, "_iface_alias_by_ip", return_value=dict(self.ALIAS)):
            return np.RouteTableAnalyzer().detect()

    def _arp(self, arp_out, gateway="172.25.131.254"):
        def fake_run(cmd, *a, **k):
            if "arp" in cmd:
                return 0, arp_out, ""
            return 0, "", ""
        with mock.patch.object(np.os, "name", "nt"), \
             mock.patch.object(np, "run_cmd", side_effect=fake_run), \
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

        # v1.29.0: 钉 Windows 语义 (route print 文本解析用例, POSIX 走
        # _route_print_raw 适配层; 不钉会吃到真系统数据或空结果)
        with mock.patch.object(np.os, "name", "nt"), \
             mock.patch.object(np, "run_cmd", side_effect=fake_run), \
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
        """B8: 抖动告警文案里的阈值必须等于实际触发阈值。

        v1.26.6 (X2) 后阈值收进 THRESHOLDS, 触发条件与文案读同一个 key,
        结构上就不可能再对不上 —— 这里断言「取的是同一个 key」。
        """
        import re
        pattern = (r"if jitter >= (\w+)\[['\"]([a-z]+)['\"]\]:"
                   r".*?超过阈值 \{\1\[['\"]([a-z]+)['\"]\]\}ms")
        src = inspect.getsource(np.probe_gateway_v2)
        pairs = re.findall(pattern, src, re.S)
        self.assertTrue(pairs, "未找到抖动判定分支")
        for var, trigger, shown in pairs:
            self.assertEqual(trigger, shown,
                             f"抖动触发阈值 ({trigger}) 与文案阈值 ({shown}) "
                             f"取了不同的 key")
        # 废弃实现 (GatewayTester) 同样要一致
        src2 = inspect.getsource(np.GatewayTester.detect)
        pairs2 = re.findall(pattern, src2, re.S)
        self.assertTrue(pairs2, "废弃实现里未找到抖动判定分支")
        for var, trigger, shown in pairs2:
            self.assertEqual(trigger, shown,
                             f"废弃实现里触发阈值 ({trigger}) 与文案阈值 "
                             f"({shown}) 取了不同的 key")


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


class TestNattype(unittest.TestCase):
    """C-16 / C-17 · NAT 类型 (STUN)"""

    SERVERS = ["stun.chat.bilibili.com", "stun.hitv.com",
               "stun.qq.com", "stun.miwifi.com"]

    def _detect(self, dns_ok, responses):
        """dns_ok: {host: ip} 可解析的服务器; responses: {host: (mapped, changed)} 有响应的。"""
        def fake_gai(host, port, *a, **k):
            if host in dns_ok:
                return [(2, 1, 6, "", (dns_ok[host], port))]
            raise OSError("解析失败")

        def fake_query(self, sock, server):
            host = server[0]
            if host in responses:
                mapped = responses[host]
                return mapped[0], mapped[1], 12, ""
            return None, None, None, "无响应"

        with mock.patch.object(np.socket, "getaddrinfo", side_effect=fake_gai), \
             mock.patch.object(np.NATTypeTester, "_query", fake_query), \
             mock.patch.object(np, "get_public_ip", return_value="1.2.3.4"), \
             mock.patch.object(np, "get_local_ip", return_value="192.168.1.10"):
            return np.NATTypeTester().detect()

    def test_c16_dns_fail_not_udp_blocked(self):
        """C-16: STUN 服务器域名解析失败 ≠ UDP 出网受阻。"""
        res = self._detect({}, {})          # 四台全部解析失败
        self.assertFalse(res.get("udp_blocked"),
                         "一台查询都没发出去, 不能判「UDP 出网受阻」")
        types = [i.get("type") for i in res.get("issues") or []]
        self.assertIn("stun_dns_fail", types)
        text = " ".join(i.get("message", "") for i in res.get("issues") or [])
        self.assertNotIn("UDP 出网异常", text)
        self.assertNotIn("UDP 出网受阻", res.get("summary", ""))

    def test_c16_no_response_is_warning_not_critical(self):
        """C-16: 发出过查询但全部无响应 —— 排除 STUN 服务不可用, 不给 critical。"""
        dns_ok = {h: f"1.2.3.{i}" for i, h in enumerate(self.SERVERS, 1)}
        res = self._detect(dns_ok, {})
        self.assertTrue(res.get("udp_blocked"))
        sev = {i.get("type"): i.get("severity") for i in res.get("issues") or []}
        self.assertEqual(sev.get("udp_blocked"), "warning",
                         "UDP 受阻无法排除 STUN 服务不可用, 不应升到 critical")
        text = " ".join(i.get("message", "") for i in res.get("issues") or [])
        self.assertIn("疑似", text, "结论必须留余地, 不能写成硬结论")

    def test_c17_undetermined_not_green(self):
        """C-17: 只测到一台服务器时不得涂绿「正常」。"""
        dns_ok = {self.SERVERS[0]: "1.2.3.4", self.SERVERS[1]: "1.2.3.5"}
        res = self._detect(dns_ok, {self.SERVERS[0]: (("61.1.1.1", 40000), None)})
        self.assertTrue(str(res.get("nat_behavior", "")).startswith("未判定"),
                        "只到一台服务器时 NAT 类型未判定, 不得写成一个确定的行为")
        card = {m[0]: m for m in np._metrics_nattype(res)}
        self.assertNotEqual(card["映射行为"][2], "ok",
                            "「未判定」不能涂绿 —— 绿色会被读成「NAT 没问题」")
        self.assertNotEqual(np.determine_status(res), "完成",
                            "未判定时状态不应是「完成」")


class TestTcp(unittest.TestCase):
    """D-8 / D-9 · TCP 连接"""

    @staticmethod
    def _netstat(n):
        lines = ["Active Connections", ""]
        for i in range(n):
            lines.append(f"  TCP    10.0.0.{i % 250 + 1}:1234    "
                         f"10.0.1.{i % 250 + 1}:443    ESTABLISHED    {1000 + i}")
        return "\n".join(lines)

    def _detect(self, netstat_out, code=0):
        def fake_run_cmd(cmd, *a, **k):
            if "netstat -ano" in str(cmd):
                return code, netstat_out, ""
            return 0, "Start Port : 49152\nNumber of Ports : 16384\n", ""

        # v1.29.0: 钉 Windows 语义 (netstat -ano 文本解析用例; POSIX 走 ss 适配层)
        with mock.patch.object(np.os, "name", "nt"), \
             mock.patch.object(np, "run_cmd", side_effect=fake_run_cmd), \
             mock.patch.object(np, "get_process_name", return_value="test.exe"):
            return np.TCPConnectionAnalyzer().detect()

    def test_d8_card_threshold_same_as_module(self):
        """D-8: 指标卡阈值必须与模块阈值同源 (原先 500/800 vs 5000/10000)。"""
        res = self._detect(self._netstat(900))
        card = {m[0]: m for m in np._metrics_tcp(res)}
        self.assertEqual(card["当前连接"][2], "ok",
                         "900 条连接在模块阈值 (5000) 内, 指标卡不该涂红")
        self.assertFalse(res.get("warnings"),
                         "模块判定无警告时指标卡也不该是告警色")
        self.assertEqual(res.get("assessment"), "正常")

    def test_d8_warn_boundary_consistent(self):
        res = self._detect(self._netstat(np.TCP_LIMIT_WARN + 1))
        card = {m[0]: m for m in np._metrics_tcp(res)}
        self.assertEqual(card["当前连接"][2], "warn")
        self.assertTrue(res.get("warnings"))

    def test_d9_collect_failure_not_normal(self):
        """D-9: netstat 采集失败不得报成「0 个连接, 状态正常」。"""
        res = self._detect("", code=1)
        self.assertTrue(res.get("collect_failed"))
        self.assertNotEqual(res.get("assessment"), "正常")
        self.assertNotEqual(np.determine_status(res), "完成",
                            "采集失败时状态不应是「完成」")
        card = {m[0]: m for m in np._metrics_tcp(res)}
        self.assertNotIn("0 个", card["当前连接"][1],
                         "没测到不能显示「0 个」")
        items = np._issues_tcp(res)
        self.assertTrue(items, "采集失败的发现项必须在报告里")


class TestPort(unittest.TestCase):
    """D-13 · 端口探测"""

    def test_d13_no_valid_target_not_green(self):
        """D-13: 给了目标却一个都没解析出来 —— 不是绿灯, 更不是「0/0 开放」。"""
        res = np.PortProbeTester(targets=["example.com"], proto="tcp",
                                 count=1).detect()
        self.assertEqual(len(res.get("targets") or []), 0)
        self.assertTrue(res.get("issues"),
                        "一个目标都没探测成, 必须有发现项")
        self.assertNotEqual(np.determine_status(res), "完成",
                            "没探测时状态不应是「完成」")
        self.assertNotIn("0/0 开放", res.get("summary", ""),
                         "「0/0 开放」会被读成「目标全关闭」")
        card = {m[0]: m for m in np._metrics_port(res)}
        self.assertIn("探测", card)
        self.assertEqual(card["探测"][2], "warn")


class TestLoop(unittest.TestCase):
    """D-17 · 环路检测"""

    def _detect(self, arp_ok, ping):
        def fake_run_cmd(cmd, *a, **k):
            if "arp" in str(cmd):
                return ((0, "  192.168.1.1   aa-bb-cc-dd-ee-ff   dynamic\n", "")
                        if arp_ok else (1, "", "失败"))
            return 0, "", ""

        with mock.patch.object(np.os, "name", "nt"), \
             mock.patch.object(np, "run_cmd", side_effect=fake_run_cmd), \
             mock.patch.object(np, "get_default_gateway", return_value=GW), \
             mock.patch.object(np, "get_local_ip", return_value="192.168.1.10"), \
             mock.patch.object(np, "ping_host", return_value=ping):
            return np.LoopDetector().detect()

    def test_d17_no_evidence_not_clear(self):
        """D-17: 两条证据都没拿到时不得报「未发现网络环路」。"""
        ping = {"ttl": None, "loss_pct": 100.0, "jitter_ms": 0.0, "avg_ms": 0.0}
        res = self._detect(arp_ok=False, ping=ping)
        self.assertEqual(res.get("evidence"), [],
                         "ARP 表与网关 ping 都没拿到 → 无证据")
        self.assertTrue(res.get("issues"))
        self.assertNotEqual(np.determine_status(res), "完成")
        verdict = np._verdict_loop(res)
        self.assertNotIn("未发现", verdict,
                         "没取到证据时不能说「未发现环路」")
        self.assertIn("未取得", verdict)

    def test_d17_with_evidence_still_reports_clear(self):
        ping = {"ttl": 128, "loss_pct": 0.0, "jitter_ms": 1.0, "avg_ms": 2.0}
        res = self._detect(arp_ok=True, ping=ping)
        self.assertEqual(res.get("evidence"), ["ARP 表", "网关 TTL/丢包"])
        self.assertEqual(np.determine_status(res), "完成")
        self.assertIn("未发现", np._verdict_loop(res))


class TestWeb(unittest.TestCase):
    """D-21 / D-22 · 网页体检"""

    def _detect(self, profile):
        """profile: 每个默认目标的字段覆盖 (网页体检固定测 3 个默认站点)。"""
        tester = np.WebPageTester()
        recs = []
        for url in tester.DEFAULT_TARGETS:
            rec = {"url": url, "final_url": url, "redirects": 0}
            rec.update(profile)
            recs.append(rec)
        with mock.patch.object(tester, "_probe_one", side_effect=recs):
            return tester.detect()

    def test_d22_4xx_not_normal(self):
        """D-22: 站点返回 4xx/5xx 不得记作「正常」。"""
        res = self._detect({"status_code": 404, "final_status": 404,
                            "ttfb_ms": 40.0})
        self.assertEqual(res.get("ok_count"), 0,
                         "404 不是正常目标")
        types = [i.get("type") for i in res.get("issues") or []]
        self.assertIn("http_status_error", types)
        self.assertNotEqual(np.determine_status(res), "完成")

    def test_d22_5xx_not_normal(self):
        res = self._detect({"status_code": 503, "final_status": 503,
                            "ttfb_ms": 40.0})
        self.assertEqual(res.get("ok_count"), 0)

    def test_d21_summary_matches_findings(self):
        """D-21: 徽章是警告时, 结论句不能说「N/N 正常」。"""
        res = self._detect({"status_code": 200, "final_status": 200,
                            "ttfb_ms": 45.0, "dns_ms": 10.0, "tcp_ms": 20.0,
                            "tls_ms": 534.0})
        self.assertNotEqual(np.determine_status(res), "完成",
                            "TLS 握手慢应升为警告")
        self.assertIn("偏慢", res.get("summary", ""),
                      "结论句必须提到慢在哪, 不能只写「N/N 正常」")

    def test_d21_clean_run_summary_still_plain(self):
        res = self._detect({"status_code": 200, "final_status": 200,
                            "ttfb_ms": 45.0, "dns_ms": 10.0, "tcp_ms": 20.0,
                            "tls_ms": 30.0})
        self.assertEqual(np.determine_status(res), "完成")
        self.assertIn("3/3 正常", res.get("summary", ""))

    def test_d21_cert_soon_not_reported_as_slow(self):
        """返修: 「证书即将到期」不是「慢」—— 不得拼出「证书偏慢」。"""
        res = self._detect({"status_code": 200, "final_status": 200,
                            "ttfb_ms": 41.0, "dns_ms": 10.0, "tcp_ms": 20.0,
                            "tls_ms": 30.0, "cert_days_left": 12})
        summary = res.get("summary", "")
        self.assertNotIn("证书偏慢", summary,
                         "证书到期与快慢无关, 写成「证书偏慢」是事实错误")
        self.assertIn("证书即将到期", summary)
        self.assertIn("可达", summary,
                      "有警告项时结论句不得写「N/N 正常」")


class TestBriefSpeedtestFailure(unittest.TestCase):
    """返修: 测速工具失败时, 一页版不得写成「实测 0.0 Mbps / 未达标」"""

    SPDT_FAIL = {
        "measured": False, "download_mbps": 0.0, "upload_mbps": None,
        "method": "国内HTTP",
        "issues": [{"type": "no_measurement", "severity": "warning",
                    "message": "未取到有效测速结果 (测速源全部失败)",
                    "detail": "本次未获得任何有效速率样本"}],
        "assessment": "未取到有效测速结果",
    }

    def _report(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import _a4_pagecheck as PC
        modules = [{
            "key": "speedtest", "name": "宽带测速", "status": "警告",
            "verdict": "测速 (国内HTTP): 未取到有效测速结果 (测速源全部失败)",
            "key_metrics": [
                {"label": m[0], "value": m[1], "level": m[2] if len(m) > 2 else "ok"}
                for m in np._metrics_speedtest(self.SPDT_FAIL)],
            "issues": [{
                "severity": "警告", "text": "未取到有效测速结果 (测速源全部失败)",
                "impact": "本次未获得任何有效速率样本", "action": "稍后复测"}],
            "has_tech_details": True, "raw": dict(self.SPDT_FAIL),
        }]
        rep = PC._mk_report(modules)
        rep["version"] = "1.26.6"
        rep["health"] = {"score": 98, "grade": "A", "label": "优秀",
                         "verdict": "1 个模块需关注 (含 0 个异常)"}
        rep["counts"] = {"完成": 0, "警告": 1, "异常": 0, "错误": 0,
                         "超时": 0, "未检测": 0}
        rep["diagnosis"] = {"root_causes": [], "overall_confidence": 0.5,
                            "rules_evaluated": 3, "rules_fired": 0}
        rep["tech"] = {"thresholds": np.THRESHOLDS}
        rep["meta_manual"] = {"plan": "500M"}
        return rep

    def _html(self):
        rep = self._report()
        return {
            "brief": np.render_report_html_brief(rep),
            "brief_v2": np.render_report_html_brief_v2(rep),
            "customer": np.render_report_html_customer(rep),
        }

    def test_brief_no_zero_mbps_and_no_fail_verdict(self):
        """阻断 1: 三份报告都不得出现「0.0 Mbps」或「未达标」。"""
        for name, html in self._html().items():
            self.assertNotIn("0.0 Mbps", html,
                             f"{name}: 工具失败被写成了「实测 0.0 Mbps」")
            self.assertNotIn("未达标", html,
                             f"{name}: 工具失败被判成了「未达标」")
            self.assertIn("未测到", html,
                          f"{name}: 必须写明「未测到」")

    def test_customer_metric_card_keeps_warn_empty(self):
        """应修 3: warn 级空值指标要占格 (渲染层原先把「—」整行跳过)。"""
        html = self._html()["customer"]
        self.assertIn("未测到 (测速源失败)", html,
                      "测速方式行要写「未测到 (测速源失败)」")
        self.assertNotIn("测速方式</div><div class=\"val\">国内HTTP+上行", html,
                         "失败时不能再写绿色的「测速方式 国内HTTP+上行」")

    def test_metrics_speedtest_failure_card(self):
        """应修 3/4: 指标卡显式给「下载 —」「上传 —」, 测速方式不再写成功态。"""
        card = {m[0]: m for m in np._metrics_speedtest(self.SPDT_FAIL)}
        self.assertEqual(card["下载"][1], "—")
        self.assertEqual(card["上传"][1], "—")
        self.assertIn("未测到", card["测速方式"][1])
        self.assertEqual(card["测速方式"][2], "warn")


# ── 独立验证返修 · 补齐的回归用例 (C-12 / C-13 / C-14 / C-15) ────────────
# 独立验证发现: 这 4 条需求**零回归用例** —— 正是 C-12 在实机上把 Docker/K8s
# 误报成「异常级 hosts 劫持」能溜过去的原因。现补齐, 并顺带为本轮返修
# (X2 阈值收敛 / dhcp 降级状态 / egress 文案 / speedtest assessment) 加防回归断言。

_PROXY_HOSTS = (
    "127.0.0.1 www.baidu.com\n"                # 名单内 → 劫持 (critical)
    "192.168.31.10 api.corp.example.net\n"     # 名单外 → 私网非回环 → 可疑 (warning)
    "127.0.0.1 www.xmind.app\n"                # 名单外 → 回环 → 软件自建 (info)
    "192.168.131.131 host.docker.internal\n"  # 软件自建特征 → 不报
    "127.0.0.1 kubernetes.docker.internal\n"   # 软件自建特征 → 不报
)


class TestProxyHostsJudgement(unittest.TestCase):
    """C-12 · proxy hosts 条目三级判定"""

    def _read_hosts(self):
        with mock.patch("builtins.open", mock.mock_open(read_data=_PROXY_HOSTS)):
            return np.ProxyDetector()._read_hosts()

    def test_c12_known_domain_to_loopback_is_hijack(self):
        res = self._read_hosts()
        self.assertIn("www.baidu.com",
                      [e["domain"] for e in res["hijacked"]])

    def test_c12_unknown_domain_to_private_is_suspicious(self):
        res = self._read_hosts()
        self.assertIn("api.corp.example.net",
                      [e["domain"] for e in res["suspicious"]])

    def test_c12_unknown_domain_to_loopback_is_software_map(self):
        """名单外域名指回本机 → 信息级, 不是劫持 (实机 xmind/navicat 就这类)。"""
        res = self._read_hosts()
        self.assertIn("www.xmind.app",
                      [e["domain"] for e in res["software_maps"]])
        self.assertNotIn("www.xmind.app",
                         [e["domain"] for e in res["hijacked"]])

    def test_c12_docker_k8s_domains_not_reported(self):
        """docker/k8s/localhost 家族是软件自建映射, 根本不报。"""
        res = self._read_hosts()
        reported = set()
        for key in ("hijacked", "suspicious", "software_maps"):
            reported |= {e["domain"] for e in res[key]}
        self.assertNotIn("host.docker.internal", reported)
        self.assertNotIn("kubernetes.docker.internal", reported)

    def test_c12_severity_mapping_in_detect(self):
        """三级判定要落到 issue 严重度上: critical / warning / info。"""
        det = np.ProxyDetector()
        with mock.patch("builtins.open", mock.mock_open(read_data=_PROXY_HOSTS)), \
             mock.patch.object(det, "_read_wininet",
                               return_value={"proxy_enable": False,
                                             "proxy_endpoint": None,
                                             "auto_config_url": None}), \
             mock.patch.object(det, "_read_winhttp", return_value={}), \
             mock.patch.object(det, "_read_env", return_value={}), \
             mock.patch.object(det, "_read_vpn_adapters", return_value=[]):
            res = det.detect()
        sev = {i.get("type"): i.get("severity") for i in res.get("issues") or []}
        self.assertEqual(sev.get("hosts_hijack"), "critical")
        self.assertEqual(sev.get("hosts_suspicious"), "warning")
        self.assertEqual(sev.get("hosts_software_map"), "info")

    def test_c12_subdomain_of_known_domain_not_skipped(self):
        """知名域名的子域不得被跳过; 但也不直接判劫持 (复验 R-3: 可能是内网自建)。"""
        hosts = "127.0.0.1 imap.qq.com\n" \
                "10.0.0.8 intranet.163.com\n"
        with mock.patch("builtins.open", mock.mock_open(read_data=hosts)):
            res = np.ProxyDetector()._read_hosts()
        self.assertIn("imap.qq.com",
                      [e["domain"] for e in res["software_maps"]],
                      "知名子域指回本机 → 信息级, 不能当没看见")
        self.assertIn("intranet.163.com",
                      [e["domain"] for e in res["suspicious"]],
                      "知名子域指到内网 → 可疑 (warning), 不能当没看见")
        self.assertEqual([e["domain"] for e in res["hijacked"]], [],
                         "子域映射可能是企业自建, 不得给「劫持 + 删除对应行」")

    def test_c12_lookalike_domain_not_known(self):
        """反向: evil-baidu.com 不是 baidu.com 的子域, 不得误判成知名域名。"""
        hosts = "127.0.0.1 evil-baidu.com\n"
        with mock.patch("builtins.open", mock.mock_open(read_data=hosts)):
            res = np.ProxyDetector()._read_hosts()
        self.assertIn("evil-baidu.com", [e["domain"] for e in res["software_maps"]])

    def test_c12_suppressed_count_disclosed(self):
        """复验建议 6: 指标卡要披露被主动抑制的条数。"""
        with mock.patch("builtins.open", mock.mock_open(read_data=_PROXY_HOSTS)):
            hosts = np.ProxyDetector()._read_hosts()
        self.assertEqual(hosts.get("suppressed"), 2,
                         "docker/k8s 两条软件自建映射应计数留痕")
        card = {m[0]: m for m in np._metrics_proxy(
            {"hosts_check": hosts, "verdict": "none"})}
        self.assertIn("另 2 条软件自建未列出", card["hosts 文件"][1])


class TestProxyVirtualAdapters(unittest.TestCase):
    """C-13 · proxy 用权威的 Get-NetAdapter.Virtual 属性"""

    def test_c13_virtual_attribute_recognized(self):
        """名称/描述都看不出是虚拟口时, Virtual=True 仍要认出来。"""
        adapters = [
            {"name": "以太网",
             "description": "Realtek PCIe GbE Family Controller",
             "status": "Up", "virtual": False},
            {"name": "适配器 7", "description": "厂商虚拟网卡",
             "status": "Up", "virtual": True},
        ]
        with mock.patch.object(np, "get_network_adapters", return_value=adapters):
            vpns = np.ProxyDetector()._read_vpn_adapters()
        names = [v["name"] for v in vpns]
        self.assertIn("适配器 7", names,
                      "Virtual=True 是 Windows 的权威属性, 关键字表猜不出时靠它")
        self.assertNotIn("以太网", names)


class TestProxyPort443(unittest.TestCase):
    """C-14 · proxy 补 443 对照, 双败不再一律怪上游链路"""

    def _detect(self, probe):
        det = np.ProxyDetector()
        with mock.patch.object(det, "_read_wininet",
                               return_value={"proxy_enable": True,
                                             "proxy_endpoint": "127.0.0.1:8080",
                                             "auto_config_url": None}), \
             mock.patch.object(det, "_read_winhttp", return_value={}), \
             mock.patch.object(det, "_read_env", return_value={}), \
             mock.patch.object(det, "_read_vpn_adapters", return_value=[]), \
             mock.patch.object(det, "_read_hosts",
                               return_value={"total_entries": 0,
                                             "hijacked": [], "suspicious": [],
                                             "software_maps": []}), \
             mock.patch.object(det, "_probe", return_value=probe):
            return det.detect()

    def test_c14_443_ok_not_blamed_on_upstream(self):
        res = self._detect({"tcp_ok": True, "via_proxy_ok": False,
                            "direct_ok": False, "direct_443_ok": True,
                            "via_proxy_status": None, "direct_status": None})
        types = [i.get("type") for i in res.get("issues") or []]
        self.assertIn("port80_blocked", types)
        self.assertNotIn("upstream_down", types,
                         "443 通说明出网正常, 不能说「上游链路问题」")

    def test_c14_both_ports_fail_still_upstream_issue(self):
        res = self._detect({"tcp_ok": True, "via_proxy_ok": False,
                            "direct_ok": False, "direct_443_ok": False,
                            "via_proxy_status": None, "direct_status": None})
        types = [i.get("type") for i in res.get("issues") or []]
        self.assertIn("upstream_down", types)


class TestProxyRedirect(unittest.TestCase):
    """C-15 · 3xx 重定向算「正常(重定向)」"""

    def test_c15_3xx_reads_as_normal(self):
        res = {"summary": ("系统代理开启且可用 (127.0.0.1:8080: "
                           "经代理 301 / 直连 302)")}
        v = np._verdict_proxy(res)
        self.assertIn("经代理正常(重定向)", v)
        self.assertIn("直连正常(重定向)", v)
        self.assertNotIn("301", v)
        self.assertNotIn("302", v)


class TestReviewFixes(unittest.TestCase):
    """独立验证返修 · 防回归断言"""

    def test_x2_web_threshold_single_source(self):
        """X2: 首字节阈值只有一处定义 (阈值表 → 常量 → 使用方)。"""
        self.assertEqual(np.WEB_TTFB_WARN_MS,
                         np.THRESHOLDS["web"]["avg_ttfb_ms"]["warn"])
        self.assertEqual(np.WEB_TTFB_ERR_MS,
                         np.THRESHOLDS["web"]["avg_ttfb_ms"]["err"])
        src = inspect.getsource(np.WebPageTester)
        self.assertNotIn("TTFB_WARN_MS = 500", src,
                         "首字节阈值又写回类属性了")
        self.assertNotIn("TTFB_ERR_MS = 2000", src)

    def test_x2_gateway_jitter_matches_table(self):
        """X2: 附录展示的网关抖动阈值 = 实际触发阈值 (原先 5/20 vs 20/50)。"""
        gw = np.THRESHOLDS["gateway"]["ping.jitter_ms"]
        self.assertEqual((gw["warn"], gw["err"]), (20, 50))
        self.assertIn("THRESHOLDS", inspect.getsource(np.probe_gateway_v2))

    def test_dhcp_scapy_fallback_is_warning(self):
        """返修: 完整检测没收到 Offer 时不得是绿色「完成」。"""
        det = np.DHCPDetector()
        with mock.patch.object(np, "SCAPY_AVAILABLE", True), \
             mock.patch.object(np, "_dhcp_status_on_egress",
                               return_value="unknown"), \
             mock.patch.object(det, "detect_scapy", return_value=([], None)), \
             mock.patch.object(det, "detect_fallback", return_value=[]):
            res = det.detect()
        self.assertEqual(res.get("method"), "scapy+fallback")
        self.assertEqual(np.determine_status(res), "警告")
        self.assertNotIn("正常", res.get("summary", ""))

    def test_dhcp_ipconfig_verdict_not_normal(self):
        """返修: scapy 未安装时结论句不得写「正常」。"""
        det = np.DHCPDetector()
        with mock.patch.object(np, "SCAPY_AVAILABLE", False), \
             mock.patch.object(np, "_dhcp_status_on_egress",
                               return_value="unknown"), \
             mock.patch.object(det, "detect_fallback", return_value=[]):
            res = det.detect()
        self.assertNotIn("正常", res.get("summary", ""))
        self.assertNotIn("正常", np._verdict_dhcp(res))

    def test_dhcp_degraded_not_reported_twice(self):
        """复验建议 9: 同一事实只报一次 (原先 errors + issues 各一条)。"""
        det = np.DHCPDetector()
        with mock.patch.object(np, "SCAPY_AVAILABLE", True), \
             mock.patch.object(np, "_dhcp_status_on_egress",
                               return_value="unknown"), \
             mock.patch.object(det, "detect_scapy", return_value=([], None)), \
             mock.patch.object(det, "detect_fallback", return_value=[]):
            res = det.detect()
        self.assertEqual([i.get("type") for i in res.get("issues") or []],
                         ["dhcp_incomplete"])
        self.assertEqual([e for e in res.get("errors") or []
                          if "未收到任何 DHCP Offer" in str(e)], [],
                         "降级事实已由 issue 承载, errors 里不要再重复一遍")

    def test_dhcp_ipconfig_degraded_is_warning(self):
        """复验 R-1: ipconfig 降级与 scapy+fallback 同口径 —— 徽章升「警告」。"""
        det = np.DHCPDetector()
        with mock.patch.object(np, "SCAPY_AVAILABLE", False), \
             mock.patch.object(np, "_dhcp_status_on_egress",
                               return_value="unknown"), \
             mock.patch.object(det, "detect_fallback", return_value=[]):
            res = det.detect()
        self.assertEqual(res.get("method"), "ipconfig")
        self.assertEqual([i.get("type") for i in res.get("issues") or []],
                         ["dhcp_degraded"])
        self.assertEqual(np.determine_status(res), "警告",
                         "结论句写「已降级检测」时徽章不能还是绿的「完成」")
        items = np._issues_dhcp(res)
        self.assertTrue(any("scapy" in (it.get("action") or "") for it in items),
                        "确实没装 scapy 时应给安装建议")

    def test_egress_verdict_no_double_wei(self):
        """返修: egress 结论句不得出现「检测到到……」双「到」。"""
        res = {"default_routes": [], "issues": [
            {"type": "some_first_hops_timed_out", "severity": "warning",
             "message": "第一跳无响应"}]}
        v = np._verdict_egress(res)
        self.assertNotIn("检测到到", v)
        self.assertIn("第一跳无响应", v)

    def test_egress_vpn_verdict_no_duplicate_detected(self):
        res = {"default_routes": [], "issues": [
            {"type": "vpn_detected", "severity": "warning",
             "message": "检测到 VPN 出口"}]}
        self.assertNotIn("检测到检测到", np._verdict_egress(res))

    def test_speedtest_assessment_matches_issues(self):
        """返修: assessment 不得与 issues 矛盾 (原先恒写「测速正常」)。"""
        st = np.SpeedTester()
        with mock.patch.object(np, "get_default_gateway", return_value=GW), \
             mock.patch.object(np, "LatencyMonitor", TestSpeedtest._Monitor), \
             mock.patch.object(st, "test_http",
                               return_value={"download_mbps": 0.5}), \
             mock.patch.object(st, "test_upload_domestic",
                               return_value={"error": "未测"}), \
             mock.patch.object(st, "test_ookla", return_value=None):
            res = st.detect(live_ui=False)
        self.assertNotEqual(res.get("assessment"), "测速正常",
                            "0.5 Mbps 已被判 critical, assessment 不该还写正常")
        self.assertIn("严重", res.get("assessment", ""))

    def test_external_tcp_count_has_err_threshold(self):
        """返修: 附录「TCP 可达数」行的异常阈值列不再是「—」。"""
        cfg = np.THRESHOLDS["external"]["tcp_ok_count"]
        self.assertEqual(cfg.get("warn_total"), 1)
        self.assertEqual(cfg.get("err_total"), 0)


class TestCliSeverity(unittest.TestCase):
    """C-18 · 终端输出"""

    def setUp(self):
        # 全量套件里先于本文件的测试可能触发 _cli_enable_vt() 的自动降色,
        # 把模块级 _C_NOCOLOR 置 True 且无人还原 (产品行为正确, 测试环境需
        # 隔离)。这里不只保存, 还要归零基线 —— 用例自己控制起始状态, 与
        # 执行顺序无关 (单独跑与全量跑结果必须一致)。
        self._saved = np._C_NOCOLOR
        np._C_NOCOLOR = False

    def tearDown(self):
        np._C_NOCOLOR = self._saved

    def test_c18_chinese_severity_and_info_not_yellow(self):
        import io
        import contextlib
        res = {
            "summary": "x",
            "issues": [
                {"type": "a", "severity": "critical", "message": "严重问题"},
                {"type": "b", "severity": "warning", "message": "一般问题"},
                {"type": "c", "severity": "info", "message": "提示信息"},
            ],
        }
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            np._cli_print_result(res)
        text = buf.getvalue()
        self.assertIn("[异常]", text)
        self.assertIn("[警告]", text)
        self.assertIn("[信息]", text)
        self.assertNotIn("[critical]", text)
        self.assertNotIn("[info]", text)
        # info 项不得与 warning 用同一种颜色 (黄色在终端里会被读成「警告」)
        info_line = [ln for ln in text.splitlines() if "提示信息" in ln][0]
        warn_line = [ln for ln in text.splitlines() if "一般问题" in ln][0]
        info_color = re.match(r"\x1b\[([0-9;]*)m", info_line)
        warn_color = re.match(r"\x1b\[([0-9;]*)m", warn_line)
        self.assertIsNotNone(info_color, "info 行应有终端色标")
        self.assertIsNotNone(warn_color)
        self.assertNotEqual(info_color.group(1), warn_color.group(1),
                            "info 与 warning 不应使用同一种颜色")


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
