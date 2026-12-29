# -*- coding: utf-8 -*-
"""现场检测报告「判断与论据一致性 / 内容完整性」回归 (v1.29.3 报告审核)。

覆盖审核中实测复现的问题:
  1. 明细表「重点指标」字段错配 (读 web.ttb_ms / nattype.type / proxy.detected 等不存在键
     → 整列空白, 开着代理也写「无」)。
  2. 海外 Ookla (valid=False) 时结论行写 Ookla 8 Mbps、指标行写国内 HTTP 268 Mbps 自相矛盾。
  3. headline 在 F 级/超时/重传 0%/丢包 22% 等场景写出「网络检测完成」「优秀」「未测到」。
  4. 主要发现只列根因忽略模块级异常 (D 级 58 分、下载 3.2 Mbps 不在主要发现), 并拿
     「豁免项显示异常」灰卡凑位; 根因建议把 CLI 命令截成半截给客户看。
"""
import datetime
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np


def _mk_report(modules, root_causes=None, health=None, plan="", site_check=None,
               summary=None, note=""):
    summary = summary or {m["key"]: m["status"] for m in modules}
    all_counts = {}
    for st in summary.values():
        all_counts[st] = all_counts.get(st, 0) + 1
    h = health or {"score": 100, "grade": "A", "label": "优秀", "verdict": "优秀"}
    return {
        "app": "NetPulse", "version": np.APP_VERSION, "schema_version": "1.2.0",
        "generated_at": datetime.datetime(2026, 12, 29, 9, 0, 0),
        "system": {"local_ip": "192.168.1.10", "gateway": "192.168.1.1"},
        "health": h, "counts": dict(all_counts), "exempt_count": 0,
        "summary": summary, "duration_ms": 120000,
        "selected_modules": len(modules), "total_modules": len(modules),
        "diagnosis": {"root_causes": root_causes or [], "overall_confidence": 0.5,
                      "rules_evaluated": 8, "rules_fired": len(root_causes or [])},
        "modules": modules, "site_check": site_check or {}, "site_note": note,
        "meta_manual": {"customer": "测试客户", "plan": plan, "tested_at": "2026-12-29 09:00"},
        "port_map": [], "tech": {"raw_results": {m["key"]: m.get("raw", {}) for m in modules}},
    }


def _mod(key, status="完成", raw=None, issues=None, verdict=None, name=None):
    raw = raw or {}
    v = verdict if verdict is not None else np.MODULE_PRESENTATION.get(
        key, {}).get("verdict_fn", lambda r: "")(raw)
    return {"key": key, "name": name or np.MODULE_MAP.get(key, (key, key))[0],
            "status": status, "verdict": v, "key_metrics": [],
            "issues": issues or [], "has_tech_details": False, "raw": raw}


class TestDetailKpiFields(unittest.TestCase):
    """明细表「重点指标」列必须用探针真实字段, 不允许整列空白或张冠李戴。"""

    def test_real_field_keys_produce_metrics(self):
        cases = {
            "dns": ({"current_avg_ms": 5.7, "avg_time_ms": 15.2}, "5.7"),
            "web": ({"avg_ttfb_ms": 47.2, "ok_count": 3}, "47"),
            "mtu": ({"path_mtus": [{"target": "223.5.5.5", "path_mtu": 1500},
                                   {"target": "1.1.1.1", "path_mtu": 1480}]}, "1480"),
            "nattype": ({"nat_behavior": "EIM(锥形)"}, "EIM"),
            "ipv6": ({"has_global_ipv6": False, "ipv6_connectivity": False}, "无原生"),
            "loop": ({"loop_detected": False}, "无环路"),
            "arp": ({"total_entries": 12}, "12"),
            "external": ({"avg_rtt_ms": 13.2, "avg_loss_pct": 0}, "13.2"),
            "tcp": ({"total": 89}, "89"),
            "loopback": ({"mbps": 924.6}, "924.6"),
            "linkspeed": ({"adapters": [{"status": "Up", "speed_mbps": 1000},
                                        {"status": "Up", "speed_mbps": 100}]}, "100"),
            "dhcp": ({"servers": [{"ip": "192.168.1.1"}], "method": "scapy"}, "1 个"),
            "proxy": ({"wininet": {"proxy_enable": False}, "proxy_source": "none"}, "关"),
        }
        for key, (raw, expect_sub) in cases.items():
            with self.subTest(key=key):
                got = np._fmt_kpi_for_detail(key, raw)
                self.assertTrue(got, f"{key} 重点指标不应为空")
                self.assertIn(expect_sub, got)

    def test_proxy_enabled_never_reported_as_off(self):
        raw = {"wininet": {"proxy_enable": True, "proxy_endpoint": "127.0.0.1:7890"},
               "proxy_source": "wininet"}
        got = np._fmt_kpi_for_detail("proxy", raw)
        self.assertNotEqual(got, "关")
        self.assertIn("7890", got)

    def test_speedtest_measured_false_shows_unmeasured(self):
        got = np._fmt_kpi_for_detail("speedtest", {"download_mbps": 0.0, "measured": False})
        self.assertEqual(got, "未测到")

    def test_detail_row_untested_status_not_dash(self):
        rep = _mk_report([_mod("loopback", "未检测", {"error": "未检测到 Npcap"})])
        html = np.render_report_html_brief_v2(rep)
        self.assertIn('<span class="stat na">未检测</span>', html)


class TestVerdictOoklaConsistency(unittest.TestCase):
    def test_oversea_ookla_not_main_verdict(self):
        raw = {
            "download_mbps": 268.4, "upload_mbps": 35.6, "measured": True,
            "summary": "下行 268.4 Mbps / 上行 35.6 Mbps",
            "speedtest": {"download_mbps": 8.3, "upload_mbps": 1.2, "valid": False,
                          "server_cc": "US", "server": "US Node", "server_latency_ms": 180},
        }
        v = np._verdict_speedtest(raw)
        m = np._metrics_speedtest(raw)
        self.assertNotIn("Ookla 官方测速: ↓8.3", v)
        self.assertIn("268.4", v)
        # 结论主速率与指标行下载值一致 (268.4)
        labels = [x[0] for x in m]
        self.assertIn("测速方式", labels)
        self.assertIn("国内HTTP+上行", [x[1] for x in m])


class TestBriefV2JudgementConsistency(unittest.TestCase):
    def test_f_score_timeouts_not_network_complete(self):
        mods = [_mod(f"m{i}", "超时", {"error": "超时"}, name=f"模块{i}") for i in range(5)]
        rep = _mk_report(mods, health={"score": 36, "grade": "F", "label": "严重", "verdict": "严重"})
        html = np.render_report_html_brief_v2(rep)
        self.assertNotIn('<div class="head">网络检测完成</div>', html)
        self.assertIn("超时", html)

    def test_retrans_zero_and_threshold_same_source(self):
        # 0.0% 必须显示 0.0% 和「正常」, 不能显示「— / 未测到」
        r0 = _mod("tcpstats", "完成", {"retrans_rate_pct": 0.0})
        h0 = np.render_report_html_brief_v2(_mk_report([r0]))
        m0 = re.search(r'<div class="label">TCP 重传率</div>(.*?)</div></div>', h0, re.S)
        self.assertIsNotNone(m0)
        self.assertIn("0.0", m0.group(1))
        self.assertIn("正常", m0.group(1))

        # 1.5% >= THRESHOLDS warn(1%) → 卡片必须显示「偏高」, 不能与模块警告口径打架
        r15 = _mod("tcpstats", "警告", {"retrans_rate_pct": 1.5})
        h15 = np.render_report_html_brief_v2(_mk_report([r15]))
        m15 = re.search(r'<div class="label">TCP 重传率</div>(.*?)</div></div>', h15, re.S)
        self.assertIn("偏高", m15.group(1))
        self.assertNotIn("正常 (", m15.group(1))

    def test_gateway_loss_22pct_not_labeled_excellent(self):
        m = _mod("gateway", "异常", {"ping": {"avg_ms": 2.1, "loss_pct": 22.0}})
        html = np.render_report_html_brief_v2(_mk_report([m]))
        self.assertNotIn("优秀(&lt;10ms) · 丢包 22.0%", html)
        self.assertIn("延迟很低", html)

    def test_zero_download_unmet_not_complete(self):
        s = _mod("speedtest", "异常", {"download_mbps": 0.0, "upload_mbps": 0.0,
                                       "measured": True, "speedtest": None})
        html = np.render_report_html_brief_v2(_mk_report([s], plan="300M"))
        self.assertIn("未达标", html)
        self.assertNotIn('<div class="head">网络检测完成</div>', html)

    def test_grade_text_color_matches_score_color(self):
        rep = _mk_report([_mod("gateway")], health={"score": 20, "grade": "F",
                                                    "label": "严重", "verdict": "严重"})
        html = np.render_report_html_brief_v2(rep)
        self.assertIn('<div class="grade" style="color:#b3261e">F 级 · 严重</div>', html)


class TestBriefV2FindingsMerge(unittest.TestCase):
    def test_critical_module_issue_beats_medium_rootcause(self):
        """D 级 58 分、下载 3.2M 异常必须进主要发现, 不能被 medium 根因+豁免卡挤掉。"""
        s_mod = _mod("speedtest", "异常",
                     {"download_mbps": 3.2, "upload_mbps": 10, "measured": True},
                     issues=[{"severity": "异常", "text": "下载速率仅 3.2 Mbps, 接近不可用",
                              "impact": "基本无法正常上网", "action": "查网线八芯协商"}])
        rc = {"id": "tcp_retrans", "title": "TCP 重传率偏高", "severity": "medium",
              "description": "重传高", "recommendations": ["1. 复测确认口径: netpulse --monitor 600 (开启观察)"],
              "affected_modules": ["tcpstats"], "evidence_ids": []}
        t_mod = _mod("tcpstats", "警告", {"retrans_rate_pct": 6.5}, name="TCP 传输质量")
        rep = _mk_report([s_mod, t_mod], root_causes=[rc],
                         health={"score": 58, "grade": "D", "label": "欠佳", "verdict": "欠佳"},
                         plan="300M")
        html = np.render_report_html_brief_v2(rep)
        titles = re.findall(r'<span class="ttl">(.*?)</span>', html)
        self.assertTrue(titles)
        self.assertIn("下载速率仅 3.2 Mbps", titles[0])
        self.assertNotIn("豁免项显示异常", html)
        # 建议不得给客户看半截 netpulse CLI 命令
        acts = re.findall(r'<div class="act"><span class="lbl">整改建议</span>\s*(.*?)</div>', html, re.S)
        for a in acts:
            self.assertNotIn("netpulse --", a)
            self.assertLessEqual(len(a), np._BRIEF_CLIP["advice"] + 1)

    def test_site_bad_items_surfaced_in_findings(self):
        rep = _mk_report([_mod("gateway")],
                         site_check={"power_ups": "无 UPS 备用", "temp_humidity": "温度偏高"})
        html = np.render_report_html_brief_v2(rep)
        self.assertIn("机房环境 2 项待整改", html)
        self.assertNotIn("本次网络指标实测未发现明确故障。", html)

    def test_no_unclosed_bracket_or_protocol_in_title(self):
        w = _mod("web", "警告", {}, issues=[{"severity": "警告",
                                            "text": "证书即将到期 (https://www.baidu.com, 剩 26.1 天)",
                                            "impact": "", "action": "关注证书续期"}])
        html = np.render_report_html_brief_v2(_mk_report([w]))
        titles = re.findall(r'<span class="ttl">(.*?)</span>', html)
        self.assertTrue(titles)
        self.assertNotIn("https", titles[0])
        self.assertEqual(titles[0].count("("), titles[0].count(")"))


class TestFullReportPrintCss(unittest.TestCase):
    def test_print_css_expands_details_content(self):
        rep = _mk_report([_mod("gateway")])
        html = np.render_report_html_customer(rep)
        self.assertIn("details::details-content", html)
        self.assertIn("@media print", html)


if __name__ == "__main__":
    unittest.main()
