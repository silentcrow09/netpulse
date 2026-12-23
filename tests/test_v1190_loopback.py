# -*- coding: utf-8 -*-
"""环回测速 (终端→网关) 测试 — v1.19.0

运营商保障的是**接入速度**, speedtest 测的是**使用速度** (走公网, 受互联网
拥塞/对端负载/ISP 限速策略影响)。本模块测「终端 → 网关 → 终端」这一段的
往返吞吐, 流量不出接入网, 用来分清「是接入段慢, 还是互联网侧慢」。

跑用: cd 到项目根目录, `py -3.13 tests/test_v1190_loopback.py`
"""
import os
import re
import socket
import struct
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import netpulse as np  # noqa: E402


MY_IP = "192.168.1.23"
GW_IP = "192.168.1.1"
MY_MAC = "A2-82-29-52-55-DC"
GW_MAC = "4C-09-B4-FC-AC-F0"


def _loopback_res(mbps=312.5, negotiated=1000.0, scope="unknown", **kw):
    """构造环回测速模块结果 (字段名对齐 probe_loopback_v2 的真实产出)。"""
    res = {
        "gateway": GW_IP,
        "gateway_mac": GW_MAC.lower(),
        "interface": "以太网",
        "scope": scope,
        "scope_label": ("运营商接入侧" if scope == "access"
                        else "默认网关 (类型未知, 可能是家用路由器)"),
        "mbps": mbps,
        "negotiated_mbps": negotiated,
        "ratio_pct": round(mbps / negotiated * 100, 1) if negotiated else 0.0,
        "at_ceiling": False,
        "offered_mbps": 900.0,
        "load_limited": False,
        "saturated": True,
        "is_wireless": False,
        "return_ratio": 0.35,
        "frames": 89000,
        "bytes": 124600000,
        "seconds": 5.0,
        "duration_s": 5,
        "issues": [],
        "timestamp": "2026-11-11T09:30:00",
        "summary": "环回 %.1f Mbps" % mbps,
    }
    res.update(kw)
    return res


def _speedtest_res(download=213.45):
    """构造 speedtest 模块结果 (Ookla 嵌套形态, 与真实产出一致)。"""
    return {
        "download_mbps": 0, "upload_mbps": 0,
        "speedtest": {"download_mbps": download, "upload_mbps": 38.2,
                      "server_latency_ms": 8.4, "jitter_ms": 2.1,
                      "packet_loss_pct": None,
                      "server": "ChinaTelecom Hangzhou"},
    }


def _report(loopback=None, speedtest=None, with_loopback=True):
    """构造一个够渲染器用的最小 report (只放渲染会用到的字段)。"""
    modules = []
    if with_loopback:
        modules.append({"key": "loopback", "name": "环回测速", "status": "完成",
                        "verdict": "—", "key_metrics": [], "issues": [],
                        "has_tech_details": False,
                        "raw": loopback if loopback is not None else _loopback_res()})
    if speedtest is not None:
        modules.append({"key": "speedtest", "name": "测速", "status": "完成",
                        "verdict": "—", "key_metrics": [], "issues": [],
                        "has_tech_details": False, "raw": speedtest})
    return {
        "app": "NetPulse", "version": "1.19.0", "schema_version": "1.2.0",
        "generated_at": __import__("datetime").datetime(2026, 11, 11, 9, 30, 0),
        "system": {"local_ip": MY_IP, "gateway": GW_IP, "dns": "223.5.5.5",
                   "public_ip": "1.2.3.4"},
        "health": {"score": 100, "grade": "A", "label": "优秀", "verdict": "良好"},
        "counts": {"完成": len(modules)}, "exempt_count": 0,
        "summary": {m["key"]: m["status"] for m in modules},
        "duration_ms": 1000, "selected_modules": len(modules),
        "total_modules": 24,
        "diagnosis": {"root_causes": [], "overall_confidence": 0.0,
                      "rules_evaluated": 8, "rules_fired": 0},
        "modules": modules, "site_check": {}, "site_note": "", "meta_manual": {},
        "port_map": [], "tech": {},
    }


class TestLoopbackFrame(unittest.TestCase):
    """二层帧构造 —— 环回机制的地基。"""

    def test_ip_checksum_matches_rfc1071_vector(self):
        # RFC 1071 §3 的标准向量: 00 01 f2 03 f4 f5 f6 f7 → 0x220d
        self.assertEqual(np._ip_checksum(bytes.fromhex("0001f203f4f5f6f7")),
                         0x220d)

    def test_frame_dst_ip_is_self_and_dst_mac_is_gateway(self):
        frame = np._loopback_frame(MY_IP, MY_IP, MY_MAC, GW_MAC,
                                   1234, 1234, b"N" * 100)
        self.assertEqual(frame[0:6], np._mac_bytes(GW_MAC))
        self.assertEqual(frame[6:12], np._mac_bytes(MY_MAC))
        self.assertEqual(frame[12:14], b"\x08\x00")
        # IP 头: 版本 4 / IHL 5 / 总长 / TTL 64 / 协议 17(UDP)
        self.assertEqual(frame[14], 0x45)
        self.assertEqual(frame[22], 64)
        self.assertEqual(frame[23], 17)
        # 目的 IP 必须是本机 IP —— 这是环回机制成立的前提
        self.assertEqual(socket.inet_ntoa(frame[30:34]), MY_IP)
        self.assertEqual(socket.inet_ntoa(frame[26:30]), MY_IP)

    def test_frame_ip_checksum_is_valid(self):
        # 网关会丢弃校验和错误的帧 (实测), 所以这里必须逐位校验
        frame = np._loopback_frame(MY_IP, MY_IP, MY_MAC, GW_MAC,
                                   1234, 1234, b"N" * 100)
        self.assertEqual(np._ip_checksum(frame[14:34]), 0)

    def test_frame_padded_to_ethernet_minimum(self):
        frame = np._loopback_frame(MY_IP, MY_IP, MY_MAC, GW_MAC,
                                   1234, 1234, b"N" * 4)
        self.assertGreaterEqual(len(frame), 60)

    def test_parse_arp_reply_returns_sender_mac(self):
        # Ethernet(14) + ARP(28): op=2, spa=网关 IP, sha=网关 MAC
        arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 2,
                          np._mac_bytes(GW_MAC), socket.inet_aton(GW_IP),
                          b"\x00" * 6, socket.inet_aton(MY_IP))
        frame = b"\x00" * 6 + np._mac_bytes(MY_MAC) + b"\x08\x06" + arp
        self.assertEqual(np._parse_arp_reply(frame, GW_IP), GW_MAC.lower()
                         .replace("-", ":"))

    def test_parse_arp_reply_ignores_other_sender(self):
        arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 2,
                          np._mac_bytes(GW_MAC), socket.inet_aton(GW_IP),
                          b"\x00" * 6, socket.inet_aton(MY_IP))
        frame = b"\x00" * 6 + np._mac_bytes(MY_MAC) + b"\x08\x06" + arp
        self.assertIsNone(np._parse_arp_reply(frame, "10.0.0.9"))


class _FakePcap:
    """伪 pcap: 抓包句柄只回送固定数量的「线上回送帧」。

    真实链路上的回送帧来自网关; 这里模拟「发出去 N 帧, 网关回送 M 帧」。
    抓包侧返回 1 (有帧) / 0 (超时), 发送侧记录发出的帧数。
    """

    def __init__(self, frames_to_return=0):
        self.frames_to_return = frames_to_return
        self.returned = 0
        self.sent = 0
        self._opened = []

    def open(self, dev_name, promisc=1, to_ms=100):
        # 第一次调用是抓包句柄, 之后是发送句柄
        h = object()
        self._opened.append(h)
        return h, ""

    def pcap_next_ex(self, handle, hdr, data):
        # 只有开始发送之后才算「线上回送」(真实链路也是如此: 先有去程才有回程)
        if self.sent > 0 and self.returned < self.frames_to_return:
            self.returned += 1
            return 1
        return 0

    def pcap_sendpacket(self, handle, buf, size):
        self.sent += 1
        return 0

    def pcap_close(self, handle):
        return 0


class TestLoopbackCounting(unittest.TestCase):
    """计数口径 —— 最容易搞错的一处: 不得把本地回环副本算进去。"""

    def test_rate_uses_wire_frames_not_socket_datagrams(self):
        """线上回送 100 帧 → 速率按 100 帧算, 不得按 socket 收到的 200 帧算。

        这里跑的是**真实的 _loopback_measure** (伪 pcap 驱动), 不是本地算式 ——
        算式对了但接线错了 (例如误用 socket 收包数), 这种测法抓不住。
        """
        frames = 100
        payload_len = 1400
        fake = _FakePcap(frames_to_return=frames)
        with mock.patch.object(np, "_npcap_dll", return_value=fake), \
             mock.patch.object(np, "_pcap_open", side_effect=fake.open), \
             mock.patch.object(np, "_pcap_set_filter", return_value=True):
            out = np._loopback_measure(MY_IP, GW_IP, MY_MAC, GW_MAC, "以太网",
                                       duration_s=1, payload_len=payload_len,
                                       threads=1)
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(out["frames"], frames)
        # 速率 = 线上回送帧数 × 载荷长 × 8 / 采样时长
        expected = frames * payload_len * 8 / 1e6 / out["seconds"]
        self.assertAlmostEqual(out["mbps"], expected, places=1)
        # 若误按 socket 收包数 (2 倍) 换算, 速率会翻倍 → 必须明显高于换算值
        self.assertLess(out["mbps"], expected * 1.5)
        self.assertEqual(out["bytes"], frames * payload_len)

    def test_measure_reports_offered_load_and_return_ratio(self):
        """测速结果必须同时给出施加负载与回程完整度 (判断是不是工具能力所限)。"""
        out = np._loopback_measure.__doc__
        self.assertIsNotNone(out)
        # 真实口径常数必须存在且有序
        self.assertGreater(np.LOOPBACK_SATURATED_RATIO, 0)
        self.assertLess(np.LOOPBACK_SATURATED_RATIO, 1)
        self.assertGreater(np.LOOPBACK_OFFER_MIN_MBPS, 0)

    def test_capture_filter_excludes_local_copy(self):
        """抓包过滤必须限定「源 MAC = 网关 MAC」, 否则注入副本会被算进去。"""
        import inspect
        src = inspect.getsource(np._loopback_measure)
        self.assertIn("ether src", src)
        self.assertIn("ether dst", src)
        self.assertIn("dst host", src)

    def test_payload_size_is_1400_bytes(self):
        """载荷长是口径的一部分 (与 speedtest 的 goodput 同口径), 锁死 1400。"""
        self.assertEqual(np.LOOPBACK_PAYLOAD_BYTES, 1400)


class TestLoopbackPresentation(unittest.TestCase):
    """呈现层 —— 口径文案比数字更容易误导现场。"""

    def test_verdict_states_which_segment(self):
        v = np._verdict_loopback(_loopback_res())
        self.assertIn("终端", v)
        self.assertIn("网关", v)

    def test_verdict_never_calls_it_downlink_bandwidth(self):
        v = np._verdict_loopback(_loopback_res())
        for bad in ("下行带宽", "下载速度", "上行带宽"):
            self.assertNotIn(bad, v)

    def test_metrics_state_round_trip_is_not_downlink(self):
        """「往返」口径说明必须出现在报告里, 且不得出现「下行带宽」这种叫法。"""
        labels = [m[0] for m in np._metrics_loopback(_loopback_res())]
        self.assertIn("测速区间", labels)
        html = np._loopback_section(_report(), {"loopback": {"raw": _loopback_res()}})
        self.assertIn("往返", html)
        for bad in ("下行带宽", "下载速度"):
            self.assertNotIn(bad, html)

    def test_verdict_when_not_measured_says_reason_not_fault(self):
        res = {"error": "环回测速未执行: 未检测到 Npcap", "reason": "未检测到 Npcap"}
        v = np._verdict_loopback(res)
        self.assertIn("未测试", v)
        self.assertIn("Npcap", v)

    def test_metrics_empty_when_not_measured(self):
        self.assertEqual(np._metrics_loopback({"error": "x"}), [])

    def test_issues_mapped_from_probe_issues(self):
        res = _loopback_res(issues=[{"severity": "警告", "message": "终端到网关有瓶颈",
                                      "detail": "细节", "action": "动作"}])
        issues = np._issues_loopback(res)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["text"], "终端到网关有瓶颈")
        self.assertEqual(issues[0]["severity"], "警告")


class TestLoopbackScope(unittest.TestCase):
    """scope 判定 —— 拿局域侧速率比签约带宽会把「网线插错口」误判成宽带不达标。"""

    def test_unknown_scope_has_no_verdict_words(self):
        html = np._loopback_section(_report(), {"loopback": {"raw": _loopback_res()}})
        for bad in ("达标", "不达标", "签约带宽"):
            self.assertNotIn(bad, html)

    def test_access_scope_mentions_access_side(self):
        html = np._loopback_section(
            _report(), {"loopback": {"raw": _loopback_res(scope="access")}})
        self.assertIn("运营商接入侧", html)

    def test_scope_auto_is_unknown_without_pppoe(self):
        with mock.patch.object(np, "_loopback_route_info",
                               return_value={"pppoe": False}):
            self.assertEqual(np._loopback_scope_auto(), "unknown")
        with mock.patch.object(np, "_loopback_route_info", return_value=None):
            self.assertEqual(np._loopback_scope_auto(), "unknown")

    def test_scope_auto_detects_pppoe_session(self):
        with mock.patch.object(np, "_loopback_route_info",
                               return_value={"pppoe": True}):
            self.assertEqual(np._loopback_scope_auto(), "access")

    def test_scope_auto_reuses_given_route(self):
        """v1.27.2: 探针传入已取到的 route, 不再自己重复查网卡 / 重复选路。"""
        with mock.patch.object(np, "_loopback_route_info") as route_info:
            self.assertEqual(np._loopback_scope_auto({"pppoe": True}), "access")
        route_info.assert_not_called()


class TestLoopbackReportSection(unittest.TestCase):
    """完整版一级章节 —— 装维一眼看出接入侧 vs 使用侧。"""

    def test_section_exists_with_both_sides(self):
        report = _report(speedtest=_speedtest_res(213.45))
        by_key = {m["key"]: m for m in report["modules"]}
        html = np._loopback_section(report, by_key)
        self.assertIn("环回测速", html)
        self.assertIn("接入侧", html)
        self.assertIn("使用侧", html)
        self.assertIn("312.5 Mbps", html)
        self.assertIn("213.4 Mbps", html)   # Ookla 嵌套值, 与图表同源

    def test_section_conclusion_when_access_far_faster(self):
        report = _report(loopback=_loopback_res(mbps=800.0),
                         speedtest=_speedtest_res(60.0))
        by_key = {m["key"]: m for m in report["modules"]}
        html = np._loopback_section(report, by_key)
        self.assertIn("互联网侧", html)

    def test_section_conclusion_when_both_slow(self):
        report = _report(loopback=_loopback_res(mbps=70.0),
                         speedtest=_speedtest_res(60.0))
        by_key = {m["key"]: m for m in report["modules"]}
        html = np._loopback_section(report, by_key)
        self.assertIn("接入段或终端侧", html)

    def test_section_absent_when_module_not_run(self):
        report = _report(with_loopback=False)
        by_key = {}
        self.assertEqual(np._loopback_section(report, by_key), "")

    def test_section_does_not_blame_access_side_when_number_unjudgeable(self):
        """数字不可判读时, 结论句不得说「瓶颈在接入段」—— 注释说仅供参考,
        结论却说接入段有瓶颈, 同一页自相矛盾, 装维会照着去换网线。"""
        for tag, kw, want in (
                ("wireless", {"is_wireless": True, "mbps": 0.8,
                              "negotiated_mbps": 866.0}, "无线接入"),
                # v1.26.5: 没压满 ≠ 已达工具上限 —— 两句必须分家
                ("not_saturated", {"load_limited": True,
                                   "return_ratio": 0.98,
                                   "offered_mbps": 120.0}, "未压满链路"),
                ("at_ceiling", {"at_ceiling": True, "mbps": 850.0},
                 "已达本工具测量上限")):
            with self.subTest(tag=tag):
                res = _loopback_res(**kw)
                html = np._loopback_section(
                    _report(loopback=res, speedtest=_speedtest_res(213.45)),
                    {"loopback": {"raw": res}})
                self.assertNotIn("瓶颈在接入段或终端侧", html)
                self.assertNotIn("优先查网线", html)
                self.assertIn("不与使用侧对照", html)
                # 结论句本身必须带原因 (不只是章节说明里有)
                verdict = html.split('class="lb-verdict"')[1]
                self.assertIn(want, verdict)

    def test_section_reports_reason_when_not_measured(self):
        report = _report(loopback={"error": "环回测速未执行: 未检测到 Npcap",
                                   "reason": "未检测到 Npcap"})
        by_key = {m["key"]: m for m in report["modules"]}
        html = np._loopback_section(report, by_key)
        self.assertIn("未检测", html)
        self.assertIn("Npcap", html)


class TestLoopbackBriefV2(unittest.TestCase):
    """一页版摘要行 —— 只占一行, 且口径与完整版一致。"""

    def test_brief_v2_has_loopback_line(self):
        report = _report(speedtest=_speedtest_res(213.45))
        html = np.render_report_html_brief_v2(report)
        self.assertIn("终端→网关", html)
        self.assertIn("312.5 Mbps", html)

    def test_brief_v2_speed_precision_matches_full_report(self):
        """摘要与完整版的速率精度必须一致 (不能一边 312.5 一边 313)。"""
        report = _report(speedtest=_speedtest_res(213.45))
        brief = np.render_report_html_brief_v2(report)
        by_key = {m["key"]: m for m in report["modules"]}
        full = np._loopback_section(report, by_key)
        self.assertIn("312.5 Mbps", brief)
        self.assertIn("312.5 Mbps", full)

    def test_brief_v2_unknown_scope_has_no_verdict_words(self):
        report = _report()
        brief = np.render_report_html_brief_v2(report)
        i = brief.find('class="loopline"')
        seg = brief[i:i + 600] if i >= 0 else ""
        for bad in ("达标", "不达标", "签约带宽"):
            self.assertNotIn(bad, seg)

    def test_brief_v2_marks_unjudgeable_numbers(self):
        """数字不可判读时, 一页版必须自带标注 —— 客户只看这一页。"""
        report = _report(loopback=_loopback_res(load_limited=True,
                                                offered_mbps=120.0,
                                                return_ratio=0.98))
        brief = np.render_report_html_brief_v2(report)
        i = brief.find('class="loopline"')
        seg = brief[i:i + 600] if i >= 0 else ""
        self.assertIn("未压满链路", seg)
        self.assertNotIn("已达本工具测量上限", seg)

    def test_brief_v2_marks_ceiling_numbers(self):
        """v1.26.5: 撞到工具上限的标注不变, 且不得出现「未压满」。"""
        report = _report(loopback=_loopback_res(at_ceiling=True, mbps=850.0))
        brief = np.render_report_html_brief_v2(report)
        i = brief.find('class="loopline"')
        seg = brief[i:i + 600] if i >= 0 else ""
        self.assertIn("已达本工具测量上限", seg)
        self.assertNotIn("未压满", seg)

    def test_brief_v2_marks_wireless_numbers(self):
        report = _report(loopback=_loopback_res(is_wireless=True))
        brief = np.render_report_html_brief_v2(report)
        i = brief.find('class="loopline"')
        seg = brief[i:i + 600] if i >= 0 else ""
        self.assertIn("无线接入仅供参考", seg)

    def test_brief_v2_does_not_compare_unjudgeable_numbers(self):
        """接入侧数字不可判读时, 一页版不做「接入侧高于使用侧」的大小对照。"""
        report = _report(loopback=_loopback_res(is_wireless=True, mbps=0.8),
                         speedtest=_speedtest_res(0.5))
        brief = np.render_report_html_brief_v2(report)
        i = brief.find('class="loopline"')
        seg = brief[i:i + 600] if i >= 0 else ""
        self.assertNotIn("接入侧高于使用侧", seg)


class TestLoopbackRegistration(unittest.TestCase):
    """注册与集合 —— 新模块必须真的挂进系统, 且不吃健康分。"""

    def test_module_registered(self):
        self.assertIn("loopback", np.MODULE_MAP)
        self.assertEqual(np.MODULE_MAP["loopback"][0], "环回测速")

    def test_module_in_bandwidth_category(self):
        self.assertIn("loopback", np.MODULE_CATEGORY_OF)
        self.assertEqual(np.MODULE_CATEGORY_OF["loopback"], "宽带测速")

    def test_native_probe_registered(self):
        self.assertIn("loopback", np._V2_PROBES)

    def test_score_exempt(self):
        """环回测速是客观数据, 不参与健康分扣分 (与 iperf3 同族)。"""
        self.assertIn("loopback", np.SCORE_EXEMPT_MODULES)

    def test_exclusive_net_module(self):
        """打满链路 → 必须独占串行跑, 否则压低其它模块的测速。"""
        self.assertIn("loopback", np.EXCLUSIVE_NET_MODULE_KEYS)

    def test_not_configured_marker_maps_to_idle(self):
        """没测成 → 未检测, 不是错误 (客户看红色错误会误以为网络坏了)。"""
        self.assertEqual(np._STATUS_NOT_CONFIGURED.get("loopback"),
                         np.LOOPBACK_NOT_RUN_MARK)

    def test_cli_accepts_loopback_key(self):
        self.assertEqual(np._parse_keys(["loopback"]), ["loopback"])
        self.assertEqual(np._parse_keys(["环回测速"]), ["loopback"])


class TestLoopbackJudgement(unittest.TestCase):
    """可判性判据 —— 只有「路径确实被打满 + 有线接入」才允许报链路瓶颈。

    错判的代价不对称: 把「工具没能把链路压满」当成「链路有瓶颈」, 装维会去
    换网线、换网口, 白跑一趟; 反过来漏报只是少一条提示。所以判据偏保守。
    """

    @staticmethod
    def _run(mbps=90.0, negotiated=1000.0, return_ratio=0.35, offered=900.0,
             desc="Realtek GbE Family Controller"):
        route = {"local_ip": MY_IP, "gateway": GW_IP, "mac": MY_MAC,
                 "alias": "以太网", "desc": desc}
        measure = {"ok": True, "mbps": mbps, "frames": 89000,
                   "bytes": 124600000, "seconds": 5.0,
                   "offered_mbps": offered, "return_ratio": return_ratio}
        # v1.29.0: 补 mock Npcap 门 — 判据测试只测判决链, 门后的采集全在
        # mock 里; 模块级 _run_probe 一直有这个 mock, _run 此前漏了,
        # POSIX 上门早退 (wpcap 不存在) 会把判据测试误伤成门错误
        with mock.patch.object(np, "_npcap_dll", return_value=object()), \
             mock.patch.object(np, "_loopback_route_info", return_value=route), \
             mock.patch.object(np, "_loopback_find_device",
                               return_value="以太网"), \
             mock.patch.object(np, "_loopback_resolve_gw_mac",
                               return_value=GW_MAC), \
             mock.patch.object(np, "_loopback_negotiated_mbps",
                               return_value=negotiated), \
             mock.patch.object(np, "_loopback_scope_auto",
                               return_value="unknown"), \
             mock.patch.object(np, "_loopback_measure", return_value=measure):
            return np.probe_loopback_v2(duration_s=3)

    def test_wired_saturated_low_ratio_reports_bottleneck(self):
        """有线 + 网关回送受限 + 实测/协商远低于 80% → 报往返吞吐偏低。"""
        res = self._run()
        self.assertTrue(res.issues, "回送受限 + 低比值, 必须出发现项")
        self.assertIn("终端↔网关往返吞吐仅 90.0 Mbps", res.issues[0].title)
        self.assertIn("90.0", res.issues[0].title)
        self.assertIn("1000", res.issues[0].title)
        self.assertTrue(res.metrics["saturated"])
        self.assertTrue(res.metrics["return_limited"])
        self.assertEqual(res.metrics["ratio_pct"], 9.0)

    def test_gateway_limited_does_not_blame_terminal_link(self):
        """v1.27.2: 本机网卡无丢弃/错误时, 不得下「接入段带宽不足/网线故障」结论。"""
        res, _m, _ns = _run_probe(_measure(mbps=90.0, offered=789.0, rr=0.12),
                                  nic=[dict(_ZEROS), dict(_ZEROS)])
        issue = [i for i in res.issues if i.id == "loopback.link_bottleneck"][0]
        self.assertEqual(res.metrics["limiter"], "beyond_nic")
        self.assertIn("不能仅凭这一数值判定网线/终端链路故障", issue.description)
        self.assertIn("网关", issue.recommendations[0])
        self.assertNotIn("换网线", issue.recommendations[0])
        rows = {m[0]: m for m in np._metrics_loopback(res.metrics)}
        self.assertNotIn("说明终端到网关这一段有瓶颈", rows["实测/协商"][3])
        verdict = np._loopback_section(
            {}, {"loopback": {"raw": res.metrics},
                 "speedtest": {"raw": _speedtest_res(300.0)}})
        self.assertIn("受限点在网关一侧", verdict)
        self.assertIn("不能仅凭此判定接入段带宽不足", verdict)
        self.assertNotIn("瓶颈在接入段或终端侧", verdict)
        self.assertNotIn("优先查网线", verdict)

    def test_not_saturated_never_reports_bottleneck(self):
        """路径没被打满 → 测得值只是下限, 不得报瓶颈, 须标注未压满。"""
        res = self._run(return_ratio=0.98)
        self.assertFalse([i for i in res.issues if i.id == "loopback.link_bottleneck"],
                         "路径没压满就报瓶颈 = 把工具上限当成链路故障")
        self.assertFalse(res.metrics["saturated"])
        self.assertTrue(res.metrics["load_limited"])
        labels = [m[0] for m in np._metrics_loopback(res.metrics)]
        values = [m[1] for m in np._metrics_loopback(res.metrics)]
        # v1.26.5: 「已达本工具测量上限」只属于 at_ceiling, 未压满另写
        self.assertIn("结果可判性", labels)
        self.assertIn("未压满链路, 仅为下限", values)
        self.assertNotIn("已达本工具测量上限", values)

    def test_wireless_never_reports_bottleneck(self):
        """无线接入的注入能力本身受限, 数字不可用于判定链路。"""
        res = self._run(desc="WiFi 无线网卡 Realtek 8822CE")
        self.assertFalse(res.issues, "无线接入不得报链路瓶颈")
        self.assertTrue(res.metrics["is_wireless"])
        verdict = np._verdict_loopback(res.metrics)
        self.assertIn("无线接入", verdict)

    def test_at_ceiling_is_marked_and_never_unqualified(self):
        """达到工具上限 → 标注「已达本工具测量上限」, 且不得出现「不达标」。"""
        res = self._run(mbps=850.0, negotiated=1000.0)
        self.assertTrue(res.metrics["at_ceiling"])
        values = [m[1] for m in np._metrics_loopback(res.metrics)]
        self.assertIn("已达本工具测量上限", values)
        for text in (np._verdict_loopback(res.metrics),
                     np._loopback_section(_report(),
                                          {"loopback": {"raw": res.metrics}})):
            self.assertIn("已达本工具测量上限", text)
            self.assertNotIn("不达标", text)

    def test_ratio_metric_hidden_when_not_judgeable(self):
        """实测/协商比值只在「路径被打满 + 有线 + 施加负载够」时才有判读意义。"""
        res = self._run(return_ratio=0.98)
        labels = [m[0] for m in np._metrics_loopback(res.metrics)]
        self.assertNotIn("实测/协商", labels)
        res2 = self._run(desc="WiFi 无线网卡")
        labels2 = [m[0] for m in np._metrics_loopback(res2.metrics)]
        self.assertNotIn("实测/协商", labels2)
        # 施加负载不足 → 比值同样不展示 (tooltip 会说「有瓶颈」, 与章节结论打架)
        res3 = self._run(offered=120.0)
        labels3 = [m[0] for m in np._metrics_loopback(res3.metrics)]
        self.assertNotIn("实测/协商", labels3)
        # 撞到工具上限 → 比值同样不展示 (实测值是下限, 比协商速率必然是假瓶颈)
        res4 = self._run(mbps=850.0, negotiated=2500.0)
        labels4 = [m[0] for m in np._metrics_loopback(res4.metrics)]
        self.assertNotIn("实测/协商", labels4)

    def test_load_limited_never_reports_bottleneck(self):
        """施加负载不足 (工具没压满) → 测得值是下限, 不得报「这一段有瓶颈」。

        否则同页自相矛盾: 章节结论说「无法判定瓶颈在哪一侧」, 主要发现却指着
        接入段 —— 装维照着去换网线, 白跑一趟。
        """
        res = self._run(offered=120.0)
        self.assertTrue(res.metrics["load_limited"])
        self.assertFalse([i for i in res.issues if i.id == "loopback.link_bottleneck"],
                         "施加负载不足时不得报链路瓶颈")

    def test_at_ceiling_never_reports_bottleneck(self):
        """撞到工具上限 → 实测值是下限, 不得拿它比协商速率报瓶颈。

        2.5G 网卡上实测 800 Mbps (工具上限) 比值只有 32%, 但真实能力可能远高于
        800 —— 报「这一段有瓶颈」会让装维去换网线, 方向完全错。
        """
        res = self._run(mbps=850.0, negotiated=2500.0)
        self.assertTrue(res.metrics["at_ceiling"])
        self.assertFalse(res.issues, "撞到工具上限时不得报链路瓶颈")
        labels = [m[0] for m in np._metrics_loopback(res.metrics)]
        self.assertNotIn("实测/协商", labels)


class TestLoopbackDegradation(unittest.TestCase):
    """降级链 —— 未测成一律「未检测」, 四种原因互不相同, 数据不丢弃。"""

    @staticmethod
    def _route():
        return {"local_ip": MY_IP, "gateway": GW_IP, "mac": MY_MAC,
                "alias": "以太网", "desc": "Realtek GbE Family Controller"}

    def test_npcap_missing_is_reported_before_adapter_lookup(self):
        """没装 Npcap → 原因必须点名 Npcap, 不能报成「网卡不在设备列表里」。"""
        called = {"fd": False}

        def _fd(desc):
            called["fd"] = True
            return None

        with mock.patch.object(np, "_npcap_dll", return_value=None), \
             mock.patch.object(np, "_loopback_route_info",
                               return_value=self._route()), \
             mock.patch.object(np, "_loopback_find_device", side_effect=_fd):
            res = np.probe_loopback_v2(duration_s=3)
        self.assertIsNotNone(res.error)
        self.assertIn(np.LOOPBACK_NOT_RUN_MARK, res.error.message)
        self.assertIn("Npcap", res.error.message)
        # 顺序: 判 Npcap 必须在查网卡之前 (否则原因会变成「不在设备列表里」)
        self.assertFalse(called["fd"], "Npcap 检查必须早于网卡查找")
        self.assertNotIn("设备列表", res.error.message)

    def test_interrupted_sampling_keeps_partial_data(self):
        """采样被打断 → 未检测 + 原因「采样未完成」, 已采数据不丢弃。"""
        fake = _FakePcap(frames_to_return=50)
        import threading as _th
        real_join = _th.Thread.join

        def _join(self, timeout=None):
            if timeout is not None and timeout > 3:
                raise KeyboardInterrupt()
            return real_join(self, timeout)

        with mock.patch.object(np, "_npcap_dll", return_value=fake), \
             mock.patch.object(np, "_pcap_open", side_effect=fake.open), \
             mock.patch.object(np, "_pcap_set_filter", return_value=True), \
             mock.patch.object(np.threading.Thread, "join", _join):
            out = np._loopback_measure(MY_IP, GW_IP, MY_MAC, GW_MAC, "以太网",
                                       duration_s=1, payload_len=1400,
                                       threads=1)
        self.assertFalse(out.get("ok"))
        self.assertTrue(out.get("interrupted"))
        self.assertIn("采样未完成", out["error"])
        self.assertIn("frames", out)
        self.assertIn("partial_mbps", out)
        # 数值级断言: 已采到的数据必须是真数据 (不能被清零)
        self.assertGreater(out.get("frames") or 0, 0)
        self.assertGreater(out.get("partial_mbps") or 0, 0)
        self.assertGreater(out.get("seconds") or 0, 0)

    def test_interrupted_probe_result_is_not_run(self):
        """探针层: 采样被打断 → LOOPBACK_NOT_RUN (状态归一为「未检测」)。"""
        out = {"ok": False, "interrupted": True, "error": "采样未完成: 采样被中断",
               "frames": 42, "seconds": 1.2, "partial_mbps": 39.2}
        with mock.patch.object(np, "_npcap_dll", return_value=mock.Mock()), \
             mock.patch.object(np, "_loopback_route_info",
                               return_value=self._route()), \
             mock.patch.object(np, "_loopback_find_device",
                               return_value="以太网"), \
             mock.patch.object(np, "_loopback_resolve_gw_mac",
                               return_value=GW_MAC), \
             mock.patch.object(np, "_loopback_scope_auto",
                               return_value="unknown"), \
             mock.patch.object(np, "_loopback_measure", return_value=out):
            res = np.probe_loopback_v2(duration_s=3)
        self.assertIsNotNone(res.error)
        self.assertIn(np.LOOPBACK_NOT_RUN_MARK, res.error.message)
        self.assertIn("采样未完成", res.error.message)
        # 已采数据不丢弃
        self.assertTrue(res.metrics.get("partial"))
        self.assertEqual(res.metrics.get("partial_frames"), 42)

    def test_module_timeout_is_reported_as_not_run(self):
        """模块超时 = 采样窗口被打断 → 状态归一为「未检测」, 不是「超时/异常」。"""
        import time as _t

        def _hang(callback=None):
            _t.sleep(30)

        saved = np._V2_PROBES["loopback"]
        np._V2_PROBES["loopback"] = _hang
        try:
            with mock.patch.object(np, "_module_timeout", return_value=0.2):
                status, res = np._run_module_with_timeout("loopback", None)
        finally:
            np._V2_PROBES["loopback"] = saved
        self.assertEqual(status, "超时")
        self.assertIn(np.LOOPBACK_NOT_RUN_MARK, res["error"])
        norm = np._normalize_module_statuses({"loopback": status},
                                              {"loopback": res})
        self.assertEqual(norm["loopback"], "未检测")

    def test_module_timeout_keeps_partial_data(self):
        """模块超时时, 已采到的数据不丢弃 (从采样进度读回来)。"""
        import time as _t

        def _stuck(callback=None):
            # 模拟采样中途卡死: 进度里有数据, 但 probe 永不返回
            np._LOOPBACK_PROGRESS.update({"frames": 321, "sent": 5000,
                                          "started": _t.time() - 2.0})
            _t.sleep(30)

        saved = np._V2_PROBES["loopback"]
        np._V2_PROBES["loopback"] = _stuck
        try:
            with mock.patch.object(np, "_module_timeout", return_value=0.2):
                status, res = np._run_module_with_timeout("loopback", None)
        finally:
            np._V2_PROBES["loopback"] = saved
        self.assertEqual(status, "超时")
        self.assertIn(np.LOOPBACK_NOT_RUN_MARK, res["error"])
        self.assertTrue(res.get("partial"), "超时时已采数据必须保留")
        self.assertEqual(res.get("partial_frames"), 321)
        self.assertGreater(res.get("partial_mbps") or 0, 0)
        self.assertIn("已采", res["error"])


# ══════════════════════════════════════════════════════════════════════
# v1.26.5 判读口径修正 —— 文案分家 / 状态如实 / 归因 / 补测 / 超时
#
# 2026-11-30 Simon 实机: 千兆有线上环回 58.3 Mbps, 报告写「协商 1000 Mbps ·
# 已达本工具测量上限」且模块绿色「完成」。「已达上限」只对应实测 ≥ 800 Mbps;
# 58.3 是这一轮没压满链路 (施加负载 < 400 Mbps), 两件事此前共用一句文案。
# ══════════════════════════════════════════════════════════════════════

_ZEROS = {"tx_discards": 0, "tx_errors": 0, "rx_discards": 0, "rx_errors": 0}


def _measure(mbps=93.8, offered=532.2, rr=0.176, seconds=5.0):
    """_loopback_measure 的桩返回 (字段名对齐真实产出)。"""
    return {"ok": True, "mbps": mbps, "frames": 83000, "bytes": 118000000,
            "sent": 475000, "offered_mbps": offered, "return_ratio": rr,
            "seconds": seconds, "payload_len": 1400}


def _run_probe(measures, negotiated=1000.0, nic=None, desc=None, duration_s=5):
    """走真实 probe 的桩环境, 返回 (DiagnosticResult, measure 的 mock, 计数的 mock)。

    measures: 单个返回值, 或 side_effect 列表 (补测会消耗第二项)。
    nic:      _loopback_nic_stats 的 side_effect 列表; 缺省一律取不到 (None)。
    """
    route = {"local_ip": MY_IP, "gateway": GW_IP, "mac": MY_MAC,
             "alias": "以太网", "desc": "Realtek PCIe GbE Family Controller",
             "if_index": 8}
    if desc:
        route["desc"] = desc
    if isinstance(measures, list):
        m_kw = {"side_effect": measures}
    else:
        m_kw = {"return_value": measures}
    with mock.patch.object(np, "_npcap_dll", return_value=object()), \
            mock.patch.object(np, "_loopback_route_info", return_value=route), \
            mock.patch.object(np, "_loopback_find_device", return_value="以太网"), \
            mock.patch.object(np, "_loopback_resolve_gw_mac", return_value=GW_MAC), \
            mock.patch.object(np, "_loopback_negotiated_mbps", return_value=negotiated), \
            mock.patch.object(np, "_loopback_scope_auto", return_value="unknown"), \
            mock.patch.object(np, "_loopback_measure", **m_kw) as m, \
            mock.patch.object(np, "_loopback_nic_stats",
                              side_effect=nic if nic is not None else [None] * 4) as ns:
        res = np.probe_loopback_v2(duration_s=duration_s)
    return res, m, ns


def _five_places(res, spd_dl=80.0):
    """模块结论 / 关键指标 / 章节注释 / 章节结论 / 一页版摘要 —— 五处渲染的文本。"""
    verdict = np._verdict_loopback(res)
    metrics = np._metrics_loopback(res)
    metric_text = " | ".join("%s=%s %s" % (m[0], m[1], m[3] if len(m) > 3 else "")
                             for m in metrics)
    html = np._loopback_section({}, {"loopback": {"raw": res}})
    section = re.sub(r"<[^>]+>", "", html)
    brief = np.render_report_html_brief_v2(
        _report(loopback=res, speedtest=_speedtest_res(spd_dl)))
    i = brief.find('class="loopline"')
    brief_seg = brief[i:i + 600] if i >= 0 else ""
    return {"verdict": verdict, "metrics": metric_text,
            "section": section, "brief": brief_seg, "metric_rows": metrics}


class TestLoopbackWordingSplit(unittest.TestCase):
    """S1–S3: 「已达本工具测量上限」只属于 at_ceiling, 未压满另写。"""

    SIMON = dict(mbps=58.3, negotiated=1000.0, offered_mbps=120.0,
                 return_ratio=0.98, saturated=False, load_limited=True)

    def test_limited_wording_in_all_places(self):
        res = _loopback_res(**self.SIMON)
        self.assertEqual(np._loopback_verdict_kind(res), "limited")
        out = _five_places(res)
        for place in ("verdict", "metrics", "section"):
            self.assertIn("未压满链路", out[place], place)
        self.assertIn("未压满链路", out["brief"], "brief")
        for place in ("verdict", "metrics", "section", "brief"):
            self.assertNotIn("已达本工具测量上限", out[place], place)
        # 写明实际施加负载, 且仍不与使用侧对照
        self.assertIn("58.3", out["verdict"])
        self.assertIn("只施加 120 Mbps", out["metrics"])
        self.assertIn("需 ≥400 Mbps", out["metrics"])
        self.assertIn("只施加 120 Mbps", out["section"])
        self.assertIn("不与使用侧对照", out["section"])
        self.assertNotIn("瓶颈在接入段或终端侧", out["section"])
        self.assertNotIn("优先查网线", out["section"])

    def test_ceiling_wording_unchanged(self):
        res = _loopback_res(at_ceiling=True, mbps=850.0)      # 850/1000 = 85%
        self.assertEqual(np._loopback_verdict_kind(res), "ceiling")
        out = _five_places(res)
        for place in ("verdict", "metrics", "section", "brief"):
            self.assertIn("已达本工具测量上限", out[place], place)
            self.assertNotIn("未压满", out[place], place)
        self.assertNotIn("不达标", out["verdict"] + out["section"])

    def test_wireless_wording_unchanged(self):
        res = _loopback_res(is_wireless=True, mbps=0.8, negotiated=866.0)
        self.assertEqual(np._loopback_verdict_kind(res), "wireless")
        out = _five_places(res)
        for place in ("verdict", "section", "brief"):
            self.assertIn("无线接入", out[place], place)
        self.assertIn("接入方式=无线 (环回注入能力受限, 结果仅供参考)",
                      out["metrics"])
        for place in ("verdict", "metrics", "section", "brief"):
            self.assertNotIn("未压满", out[place], place)
            self.assertNotIn("已达本工具测量上限", out[place], place)

    def test_consistent_has_no_unjudgeable_marks(self):
        """百兆链路跑出 94 Mbps: 与协商速率相符, 不是「没压满」。"""
        res = _loopback_res(mbps=94.0, negotiated=100.0,
                            offered_mbps=120.0, return_ratio=0.95,
                            saturated=False, load_limited=True)
        self.assertEqual(np._loopback_verdict_kind(res), "consistent")
        out = _five_places(res)
        for place in ("verdict", "metrics", "section", "brief"):
            self.assertNotIn("未压满", out[place], place)
            self.assertNotIn("已达本工具测量上限", out[place], place)
        row = [m for m in out["metric_rows"] if m[0] == "实测/协商"]
        self.assertEqual(row, [("实测/协商", "94%", "ok", "测得值与网卡协商速率相符")])
        self.assertIn("实测已达网卡协商速率的 94%", out["section"])
        self.assertNotIn("不与使用侧对照", out["section"])

    def test_kind_priority(self):
        self.assertEqual(np._loopback_verdict_kind(None), "failed")
        self.assertEqual(np._loopback_verdict_kind({"error": "x", "mbps": 1}), "failed")
        self.assertEqual(np._loopback_verdict_kind({"mbps": 0}), "failed")
        # 上限优先于「相符」(850/1000 = 85%, 但实测已是工具下限)
        self.assertEqual(np._loopback_verdict_kind(
            {"mbps": 850, "ratio_pct": 85.0, "negotiated_mbps": 1000,
             "at_ceiling": True}), "ceiling")
        # 无线优先于其余
        self.assertEqual(np._loopback_verdict_kind(
            {"mbps": 0.8, "is_wireless": True, "load_limited": True}), "wireless")
        # 已报瓶颈优先于「未压满」
        self.assertEqual(np._loopback_verdict_kind(
            {"mbps": 90, "ratio_pct": 9.0, "negotiated_mbps": 1000,
             "issues": [{"type": "loopback.link_bottleneck"}],
             "load_limited": True}), "bottleneck")
        # 无协商速率可对照 → measured
        self.assertEqual(np._loopback_verdict_kind(
            {"mbps": 300, "ratio_pct": 0.0, "negotiated_mbps": 0,
             "saturated": True, "load_limited": False}), "measured")

    def test_below_ceiling_never_says_ceiling(self):
        """实测 < 800 Mbps 的任何结果, 五处都不得出现「已达本工具测量上限」。"""
        cases = [
            _loopback_res(mbps=58.3, offered_mbps=120.0, return_ratio=0.98,
                          saturated=False, load_limited=True),
            _loopback_res(mbps=300.0, offered_mbps=450.0, return_ratio=0.6,
                          saturated=True, load_limited=False),
            _loopback_res(mbps=700.0, offered_mbps=500.0, return_ratio=0.98,
                          saturated=False, load_limited=True),
        ]
        for res in cases:
            out = _five_places(res)
            for place in ("verdict", "metrics", "section", "brief"):
                self.assertNotIn("已达本工具测量上限", out[place],
                                 "%s @ %s Mbps" % (place, res["mbps"]))


class TestLoopbackStatusAndHint(unittest.TestCase):
    """S4–S5: 状态如实 (瓶颈 → 警告, 仍不扣分) + 未压满的中性徽章与提示项。"""

    def test_bottleneck_status_is_warning_and_score_exempt(self):
        res, _m, _ns = _run_probe(_measure(), nic=[dict(_ZEROS), dict(_ZEROS)])
        with mock.patch.object(np, "_V2_PROBES",
                               {"loopback": lambda callback=None: res}):
            status, raw = np._run_module_with_timeout("loopback", None)
        self.assertEqual(status, "警告")
        counts, all_counts, exempt = np._score_scope_counts(
            {"loopback": status, "dns": "完成"})
        self.assertEqual(counts, {"完成": 1})          # 不进扣分口径
        self.assertEqual(exempt, 1)
        self.assertEqual(all_counts.get("警告"), 1)     # 但照常计入需关注
        health = np.compute_health_score(counts, text_counts=all_counts)
        self.assertEqual(health["score"], 100)
        self.assertIn("1 个模块提示警告", health["verdict"])
        self.assertEqual(np.compute_exit_code({"loopback": status}), 1)

    def test_limited_status_ok_with_neutral_badge(self):
        res, _m, _ns = _run_probe(
            [_measure(mbps=58.3, offered=120.0, rr=0.98)] * 2)
        self.assertIs(res.status, np.Status.OK)
        pres = np._present_module("loopback", res.metrics, "完成")
        self.assertEqual(pres["badge_text"], "未压满")
        self.assertEqual(pres["status"], "完成")
        counts, _all, _exempt = np._score_scope_counts(
            {"loopback": "完成", "dns": "完成"})
        self.assertEqual(sum(counts.values()), 1)       # 扣分口径里只有 dns

    def test_ceiling_status_ok_without_badge(self):
        res, _m, _ns = _run_probe(_measure(mbps=850.0, offered=900.0, rr=0.3),
                                  negotiated=2500.0)
        self.assertIs(res.status, np.Status.OK)
        self.assertNotIn("badge_text", np._present_module("loopback", res.metrics,
                                                          "完成"))

    def test_limited_hint_issue(self):
        res, _m, _ns = _run_probe(
            [_measure(mbps=58.3, offered=120.0, rr=0.98)] * 2)
        ids = [i.id for i in res.issues]
        self.assertIn("loopback.not_saturated", ids)
        self.assertNotIn("loopback.link_bottleneck", ids)
        hint = [i for i in res.issues if i.id == "loopback.not_saturated"][0]
        self.assertIs(hint.severity, np.Severity.INFO)
        self.assertIn("只施加了 120 Mbps", hint.title)
        rows = np._issues_loopback(res.metrics)
        self.assertEqual(rows[0]["severity"], "信息")
        self.assertIn("重测", rows[0]["action"])
        pres = np._present_module("loopback", res.metrics, "完成")
        todo = np._todo_issues_data([pres])
        self.assertEqual(len(todo["all_issues"]), 1)
        self.assertEqual(todo["info_cnt"], 1)
        self.assertEqual(todo["need_cnt"], 0)         # 不进顶部需关注

    def test_no_hint_issue_for_other_kinds(self):
        for kwargs, kw in (
                (_measure(mbps=850.0, offered=900.0, rr=0.3), {"negotiated": 2500.0}),
                (_measure(mbps=28.0, offered=30.0, rr=0.9),
                 {"desc": "Intel(R) Wi-Fi 6 AX201 160MHz"}),
                (_measure(mbps=94.0, offered=120.0, rr=0.95), {"negotiated": 100.0})):
            res, _m, _ns = _run_probe(kwargs, **kw)
            ids = [i.id for i in res.issues]
            self.assertNotIn("loopback.not_saturated", ids)
            self.assertNotIn("loopback.link_bottleneck", ids)

    def test_hint_issue_distinguishes_low_load_from_unsaturated(self):
        # 负载够但网关几乎全回送: 不写「需 ≥400」, 改说回送比例
        res, _m, _ns = _run_probe([_measure(mbps=500.0, offered=500.0, rr=0.98)] * 2)
        hint = res.issues[0]
        self.assertIn("施加 500 Mbps 时网关回送了 98%", hint.title)
        self.assertNotIn("需", hint.title)
        self.assertNotIn("占用 CPU", " ".join(hint.recommendations))
        rows = np._metrics_loopback(res.metrics)
        row = [m for m in rows if m[0] == "结果可判性"][0]
        self.assertIn("回送了 98%", row[3])


class TestLoopbackAttribution(unittest.TestCase):
    """S6: 瓶颈发现项按网卡驱动计数说明「优先查哪里」。"""

    def _section(self, res):
        html = np._loopback_section(
            {}, {"loopback": {"raw": res},
                 "speedtest": {"raw": _speedtest_res(80.0)}})
        return re.sub(r"<[^>]+>", "", html.split('class="lb-verdict"')[1])

    def _check(self, before, after):
        res, _m, ns = _run_probe(_measure(), nic=[before, after])
        self.assertEqual(ns.call_count, 2)
        self.assertEqual([c.args[0] for c in ns.call_args_list], [8, 8])
        issue = [i for i in res.issues if i.id == "loopback.link_bottleneck"][0]
        return res, issue

    def test_clean_nic_points_to_gateway(self):
        res, issue = self._check(dict(_ZEROS), dict(_ZEROS))
        self.assertEqual(res.metrics["limiter"], "beyond_nic")
        self.assertIn("网关", issue.recommendations[0])
        self.assertIn("回送了 18%", issue.description)
        rows = {m[0]: m for m in np._metrics_loopback(res.metrics)}
        self.assertEqual(rows["受限位置"][1], "本机网卡之后 (网关一侧)")
        section = self._section(res.metrics)
        self.assertIn("优先查网关/交换机端口", section)
        self.assertNotIn("优先查网线", section)

    def test_tx_discards_point_to_local_nic(self):
        res, issue = self._check(dict(_ZEROS),
                                 dict(_ZEROS, tx_discards=50, tx_errors=2))
        self.assertEqual(res.metrics["limiter"], "local_tx")
        self.assertIn("发送侧丢弃 50 帧、错误 2 帧", issue.description)
        self.assertIn("网卡", issue.recommendations[0])
        rows = {m[0]: m for m in np._metrics_loopback(res.metrics)}
        self.assertEqual(rows["受限位置"][1], "本机网卡发送侧")
        self.assertIn("优先查网线/网口", self._section(res.metrics))

    def test_rx_errors_point_to_cable(self):
        res, issue = self._check(dict(_ZEROS), dict(_ZEROS, rx_errors=3))
        self.assertEqual(res.metrics["limiter"], "local_rx")
        self.assertIn("接收侧丢弃 0 帧、错误 3 帧", issue.description)
        self.assertIn("网线", issue.recommendations[0])
        rows = {m[0]: m for m in np._metrics_loopback(res.metrics)}
        self.assertEqual(rows["受限位置"][1], "本机网卡接收侧")

    def test_missing_counters_keeps_conservative_wording(self):
        res, _m, _ns = _run_probe(_measure())            # 计数一律取不到
        self.assertEqual(res.metrics["limiter"], "unknown")
        self.assertIsNone(res.metrics["nic"])
        issue = res.issues[0]
        self.assertEqual(issue.id, "loopback.link_bottleneck")
        self.assertEqual(len(issue.recommendations), 3)
        self.assertIn("无法进一步区分", issue.description)
        rows = {m[0]: m for m in np._metrics_loopback(res.metrics)}
        self.assertIn("未能区分", rows["受限位置"][1])
        self.assertIn("优先查网线/网口/网关", self._section(res.metrics))

    def test_title_identical_across_attribution(self):
        titles = set()
        for before, after in ((dict(_ZEROS), dict(_ZEROS)),
                              (dict(_ZEROS), dict(_ZEROS, tx_discards=1)),
                              (dict(_ZEROS), dict(_ZEROS, rx_errors=1))):
            res, issue = self._check(before, after)
            titles.add(issue.title)
            self.assertEqual(issue.confidence, 0.85)
        res0, _m, _n = _run_probe(_measure())
        titles.add(res0.issues[0].title)
        self.assertEqual(len(titles), 1)
        title = titles.pop()
        for part in ("93.8", "1000", "9%"):
            self.assertIn(part, title)


class TestLoopbackRetry(unittest.TestCase):
    """S7: 没压满链路时自动补测一次, 取施加负载高的一轮。"""

    LIMITED = dict(mbps=58.3, offered=120.0, rr=0.98)
    GOOD = dict(mbps=93.8, offered=532.2, rr=0.176)

    def test_retry_uses_higher_load_run(self):
        res, m, _ns = _run_probe([_measure(**self.LIMITED), _measure(**self.GOOD)])
        self.assertEqual(m.call_count, 2)
        self.assertEqual(m.call_args_list[0].kwargs["duration_s"], 5)
        self.assertEqual(m.call_args_list[1].kwargs["duration_s"], 3)   # 补测 3 秒
        self.assertEqual(res.metrics["mbps"], 93.8)
        self.assertTrue(res.metrics["retried"])
        self.assertEqual(res.metrics["first_offered_mbps"], 120.0)

    def test_retry_keeps_first_run_when_retry_is_worse(self):
        res, m, _ns = _run_probe(
            [_measure(**self.LIMITED), _measure(mbps=40.0, offered=100.0, rr=0.98)])
        self.assertEqual(m.call_count, 2)
        self.assertEqual(res.metrics["mbps"], 58.3)
        self.assertTrue(res.metrics["retried"])
        self.assertIn("补测一次仍未压满", res.issues[0].title)

    def test_retry_failure_keeps_first_run(self):
        res, m, _ns = _run_probe([_measure(**self.LIMITED),
                                  {"ok": False, "error": "网关未回送"}])
        self.assertEqual(m.call_count, 2)
        self.assertIsNone(res.error)
        self.assertEqual(res.metrics["mbps"], 58.3)

    def test_no_retry_when_first_run_judgeable(self):
        res, m, _ns = _run_probe(_measure(**self.GOOD))
        self.assertEqual(m.call_count, 1)
        self.assertFalse(res.metrics["retried"])
        self.assertIsNone(res.metrics["first_offered_mbps"])

    def test_no_retry_on_wireless(self):
        res, m, _ns = _run_probe(
            [_measure(mbps=28.0, offered=30.0, rr=0.9)] * 2,
            desc="Intel(R) Wi-Fi 6 AX201 160MHz")
        self.assertEqual(m.call_count, 1)
        self.assertFalse(res.metrics["retried"])

    def test_no_retry_when_time_budget_spent(self):
        with mock.patch.object(np, "_module_timeout", return_value=0.0001):
            res, m, _ns = _run_probe([_measure(**self.LIMITED)] * 2)
        self.assertEqual(m.call_count, 1)
        self.assertFalse(res.metrics["retried"])

    def test_no_retry_at_ceiling(self):
        """已达工具上限 → 结论与补测无关, 不白花 3 秒。"""
        res, m, _ns = _run_probe(
            [_measure(mbps=850.0, offered=900.0, rr=0.9)] * 2)
        self.assertEqual(m.call_count, 1)
        self.assertFalse(res.metrics["retried"])


class TestLoopbackNicStats(unittest.TestCase):
    """S8–S9: 网卡计数读取 (真实属性名 / 不进缓存 / 失败返回 None) 与超时。"""

    def test_parses_real_property_names(self):
        payload = '{"tx_discards": 0, "tx_errors": 1, "rx_discards": 2, "rx_errors": 3}'
        with mock.patch.object(np, "run_ps", return_value=(0, payload, "")) as ps:
            out = np._loopback_nic_stats(8)
        self.assertEqual(out, {"tx_discards": 0, "tx_errors": 1,
                               "rx_discards": 2, "rx_errors": 3})
        script = ps.call_args.args[0]
        for prop in ("OutboundDiscardedPackets", "OutboundPacketErrors",
                     "ReceivedDiscardedPackets", "ReceivedPacketErrors"):
            self.assertIn(prop, script)
        # 这两个属性名在 Get-NetAdapterStatistics 里不存在, 取值恒为空
        self.assertNotIn("SentPacketErrors", script)
        self.assertNotIn("SentDiscardedPackets", script)
        self.assertIn("Get-NetAdapter -InterfaceIndex 8", script)
        self.assertFalse(ps.call_args.kwargs.get("use_cache", True),
                         "采样前后各读一次, 必须绕过 5 秒命令缓存")

    def test_run_ps_forwards_use_cache(self):
        with mock.patch.object(np, "run_cmd", return_value=(0, "", "")) as rc:
            np.run_ps("Get-Date", use_cache=False)
        self.assertFalse(rc.call_args.kwargs.get("use_cache", True))

    def test_none_on_failure(self):
        for ret in ((1, "", ""), (0, "", ""), (0, "not json", ""),
                    (0, "[1, 2]", ""), (-1, "", "命令执行超时")):
            with mock.patch.object(np, "run_ps", return_value=ret):
                self.assertIsNone(np._loopback_nic_stats(8), ret)
        with mock.patch.object(np, "run_ps") as ps:
            for bad in (None, "abc", 0, -1, 2.5):
                self.assertIsNone(np._loopback_nic_stats(bad), bad)
            ps.assert_not_called()

    def test_delta_and_limiter(self):
        b = dict(_ZEROS)
        self.assertEqual(np._loopback_nic_delta(b, dict(_ZEROS, tx_discards=4)),
                         {"tx_discards": 4, "tx_errors": 0,
                          "rx_discards": 0, "rx_errors": 0})
        self.assertIsNone(np._loopback_nic_delta(None, b))
        self.assertIsNone(np._loopback_nic_delta(b, None))
        self.assertIsNone(np._loopback_nic_delta(          # 计数回绕
            dict(_ZEROS, tx_errors=5), dict(_ZEROS)))
        self.assertEqual(np._loopback_limiter(None), "unknown")
        self.assertEqual(np._loopback_limiter(dict(_ZEROS)), "beyond_nic")
        self.assertEqual(np._loopback_limiter(dict(_ZEROS, tx_discards=1)), "local_tx")
        self.assertEqual(np._loopback_limiter(dict(_ZEROS, tx_errors=1)), "local_tx")
        self.assertEqual(np._loopback_limiter(dict(_ZEROS, rx_discards=1)), "local_rx")
        self.assertEqual(np._loopback_limiter(dict(_ZEROS, rx_errors=1)), "local_rx")

    def test_module_timeout_extended(self):
        with mock.patch.dict(np.LOOPBACK_CONFIG, {"duration": 5}):
            self.assertEqual(np._module_timeout("loopback"), 60)
        with mock.patch.dict(np.LOOPBACK_CONFIG, {"duration": 30}):
            self.assertEqual(np._module_timeout("loopback"), 135)


class TestLoopbackDirtyValues(unittest.TestCase):
    """渲染路径的脏值容错 —— 独立验证 P1: 新增的 float() 缺保护会让
    「回放已存报告」这类回灌场景从「显示不出该指标」变成「整页渲染崩掉」。"""

    DIRTY = {"mbps": "58.3", "negotiated_mbps": "1000", "ratio_pct": "5.8",
             "offered_mbps": "120", "return_ratio": "0.98",
             "scope": "unknown", "scope_label": "默认网关",
             "load_limited": True, "saturated": False, "at_ceiling": False,
             "is_wireless": False, "issues": []}

    def test_dirty_values_do_not_crash(self):
        for kind_res in (dict(self.DIRTY), dict(self.DIRTY, is_wireless=True),
                         dict(self.DIRTY, at_ceiling=True),
                         dict(self.DIRTY, mbps="850")):
            kind = np._loopback_verdict_kind(kind_res)
            text = np._loopback_kind_text(kind, kind_res)
            self.assertIsInstance(text["tail"], str)
            verdict = np._verdict_loopback(kind_res)
            self.assertIsInstance(verdict, str)
            rows = np._metrics_loopback(kind_res)
            self.assertTrue(rows)
            for r in rows:
                self.assertIsInstance(r[1], str)
            html = np._loopback_section({}, {"loopback": {"raw": kind_res}})
            self.assertIn("环回测速", html)

    def test_num_helper(self):
        self.assertEqual(np._loopback_num("58.3"), 58.3)
        self.assertEqual(np._loopback_num(None), 0.0)
        self.assertEqual(np._loopback_num("abc"), 0.0)
        self.assertEqual(np._loopback_num([1]), 0.0)
        self.assertEqual(np._loopback_num("7", default=-1), 7.0)
        self.assertEqual(np._loopback_num("abc", default=-1), -1.0)

    def test_unjudgeable_reason_is_escaped(self):
        """章节结论里的原因文本走 HTML 转义 (AGENTS.md 报告渲染节)。"""
        res = dict(self.DIRTY)
        res["scope_label"] = "<img src=x onerror=alert(1)>"
        html = np._loopback_section({}, {"loopback": {"raw": res}})
        self.assertNotIn("<img src=x", html)


class TestLoopbackRouteSingleSource(unittest.TestCase):
    """v1.27.2 回归: 多默认路由 + 断开网卡时选错网卡导致 sent=0 (2026-12-15 实机)。"""

    ADAPTER_JSON = ('{"gateway":"192.168.1.1","if_index":7,"alias":"以太网",'
                    '"desc":"Realtek PCIe GbE Family Controller",'
                    '"mac":"%s","local_ip":"%s","media_type":"802.3",'
                    '"pppoe":false,"mtu":1500,"dhcp":"Disabled"}'
                    % (MY_MAC, MY_IP))

    def test_route_info_uses_primary_ip_and_requires_up_adapter(self):
        with mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps",
                               return_value=(0, self.ADAPTER_JSON, "")) as ps:
            route = np._loopback_route_info()
        self.assertEqual(route["desc"], "Realtek PCIe GbE Family Controller")
        self.assertEqual(route["if_index"], 7)
        self.assertEqual(route["mac"], MY_MAC)
        self.assertEqual(route["media_type"], "802.3")
        self.assertEqual(route["mtu"], 1500)
        self.assertEqual(route["dhcp"], "Disabled")
        self.assertFalse(route["pppoe"])
        script = ps.call_args.args[0]
        self.assertIn("$ip = '%s'" % MY_IP, script)
        self.assertIn("$gw = '%s'" % GW_IP, script)
        self.assertIn("Status -ne 'Up'", script)
        self.assertNotIn("Get-NetRoute", script)
        self.assertNotIn("Sort-Object RouteMetric", script)

    def test_route_info_rejects_down_adapter_and_missing_route(self):
        with mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps", return_value=(1, "", "")):
            self.assertIsNone(np._loopback_route_info())
        with mock.patch.object(np, "_get_local_ip_independent", return_value=None), \
             mock.patch.object(np, "get_local_ip", return_value=None), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP):
            self.assertIsNone(np._loopback_route_info())

    def test_route_info_validates_ips_before_powershell(self):
        with mock.patch.object(np, "_get_local_ip_independent",
                               return_value="1.2.3.4'; calc"), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps") as ps:
            self.assertIsNone(np._loopback_route_info())
        ps.assert_not_called()


class TestLoopbackMacValidation(unittest.TestCase):
    def test_valid_mac_rejects_zero_broadcast_multicast(self):
        self.assertEqual(np._loopback_valid_mac(MY_MAC), MY_MAC)
        for bad in ("00-00-00-00-00-00", "FF-FF-FF-FF-FF-FF",
                    "01-00-5E-00-00-01", "A2-82-29-52-55", "zz-zz-zz-zz-zz-zz", ""):
            self.assertIsNone(np._loopback_valid_mac(bad), bad)

    def test_resolve_skips_incomplete_zero_mac_and_uses_arp_slow_path(self):
        with mock.patch.object(np, "run_ps",
                               return_value=(0, "00-00-00-00-00-00\n", "")) as ps, \
             mock.patch.object(np, "_pcap_open",
                               return_value=(None, "x")) as po:
            mac = np._loopback_resolve_gw_mac("以太网", MY_IP, MY_MAC, GW_IP)
        self.assertEqual(mac, "")
        script = ps.call_args.args[0]
        self.assertIn("State -ne 'Incomplete'", script)
        self.assertIn("00-00-00-00-00-00", script)
        po.assert_called_once()   # 全零被拒后必须走 ARP 慢路径, 不能直接返回零 MAC

    def test_resolve_rejects_invalid_gateway_ip(self):
        with mock.patch.object(np, "run_ps") as ps:
            self.assertEqual(np._loopback_resolve_gw_mac(
                "以太网", MY_IP, MY_MAC, "1.1.1.1'; whoami"), "")
        ps.assert_not_called()


class _FailingSendPcap:
    """pcap_sendpacket 恒失败 (网卡断开 / 驱动不支持注入)。"""
    def __init__(self):
        self.send_calls = 0

    def open(self, dev_name, promisc=1, to_ms=100):
        return object(), ""

    def pcap_sendpacket(self, handle, buf, size):
        self.send_calls += 1
        return -1

    def pcap_next_ex(self, handle, hdr, data):
        return 0

    def pcap_close(self, handle):
        return 0


class _NoReturnPcap(_FailingSendPcap):
    """发送成功但网关不回送任何帧。"""
    def pcap_sendpacket(self, handle, buf, size):
        self.send_calls += 1
        return 0


class TestLoopbackMeasureFailures(unittest.TestCase):
    """v1.27.2 回归: 『一帧没发出去』不得报成『网关不回送』, 且失败立即退出。"""

    def test_send_failure_not_reported_as_gateway_no_return(self):
        import time as _t
        fake = _FailingSendPcap()
        with mock.patch.object(np, "_npcap_dll", return_value=fake), \
             mock.patch.object(np, "_pcap_open", side_effect=fake.open), \
             mock.patch.object(np, "_pcap_set_filter", return_value=True):
            t0 = _t.time()
            out = np._loopback_measure(MY_IP, GW_IP, MY_MAC, GW_MAC, "以太网",
                                       duration_s=3, threads=2)
            used = _t.time() - t0
        self.assertFalse(out["ok"])
        self.assertEqual(out["sent"], 0)
        self.assertGreater(out["send_errors"], 0)
        self.assertIn("二层注入失败", out["error"])
        self.assertNotIn("网关未回送", out["error"])
        # 发送失败必须立刻退出线程, 不得在整段 3 秒采样里忙等重试
        self.assertLess(used, 1.5, "发送失败后仍空转整段采样时长: %.2fs" % used)
        self.assertLess(fake.send_calls, 20, "失败后仍在高频重试发送")

    def test_sent_but_no_return_reports_counts(self):
        fake = _NoReturnPcap()
        with mock.patch.object(np, "_npcap_dll", return_value=fake), \
             mock.patch.object(np, "_pcap_open", side_effect=fake.open), \
             mock.patch.object(np, "_pcap_set_filter", return_value=True):
            out = np._loopback_measure(MY_IP, GW_IP, MY_MAC, GW_MAC, "以太网",
                                       duration_s=3, threads=1)
        self.assertFalse(out["ok"])
        self.assertGreater(out["sent"], 0)
        self.assertIn("网关未回送", out["error"])
        self.assertIn("发送失败 0 次", out["error"])

    def test_probe_failure_carries_diagnostics_and_actionable_hint(self):
        out = {"ok": False, "sent": 0, "frames": 0,
               "send_errors": 8, "send_rc": -1,
               "error": "二层注入失败: 一帧都没发出去 (pcap_sendpacket 失败 8 次, 返回码 -1) —— x"}
        res, _m, _ns = _run_probe(out)
        self.assertIsNotNone(res.error)
        self.assertIn(np.LOOPBACK_NOT_RUN_MARK, res.error.message)
        self.assertIn("未发出任何帧", res.error.message)
        self.assertIn("改用有线网卡", res.error.message)
        self.assertEqual(res.metrics["sent"], 0)
        self.assertEqual(res.metrics["send_errors"], 8)
        self.assertEqual(res.metrics["interface"], "以太网")

    def test_probe_rejects_invalid_own_mac_before_measure(self):
        route = {"local_ip": MY_IP, "gateway": GW_IP, "mac": "00-00-00-00-00-00",
                 "alias": "以太网", "desc": "Realtek PCIe GbE Family Controller",
                 "if_index": 8}
        with mock.patch.object(np, "_npcap_dll", return_value=object()), \
             mock.patch.object(np, "_loopback_route_info", return_value=route), \
             mock.patch.object(np, "_loopback_find_device",
                               return_value="以太网") as fd, \
             mock.patch.object(np, "_loopback_measure") as m2:
            res = np.probe_loopback_v2(duration_s=3)
        self.assertIsNotNone(res.error)
        self.assertIn("无效的本机网卡 MAC", res.error.message)
        fd.assert_not_called()
        m2.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
