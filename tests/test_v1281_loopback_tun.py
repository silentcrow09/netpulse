# -*- coding: utf-8 -*-
"""v1.28.1 回归: 环回测速默认出口是虚拟隧道网卡 (VPN/代理 TUN) 时的报错文案。

背景 (2026-12-15 实机): 本机 sing-box TUN 接管默认路由 (singbox_tun, Virtual=true,
MediaType=IP, MacAddress 为空, 172.18.0.1/172.18.0.2 metric 0) → 环回模块返回
None, 对外报「取不到默认路由出口 (本机是否有可用的默认网关?)」—— 实际默认网关
存在, 只是出口是虚拟隧道网卡不能二层注入, 误导现场。

覆盖:
  P1 _loopback_route_info(reason_out) 虚拟隧道无 MAC → 点名网卡 + 无 MAC + 退出 VPN
  P2 虚拟网卡有 MAC 也拒 (虚拟网卡不能二层注入), 文案不写「无 MAC」
  P3 物理网卡无 MAC → 单独文案「没有有效 MAC 地址」
  P4 正常物理出口: 返回 dict 不变, PS 脚本带 virtual=[bool]$a.Virtual
  P5 取不到 IP/网关: reason 维持旧通用文案
  P6 probe_loopback_v2: 把 reason 带进 error/metrics; 不出现旧误导文案
  P7 route_info 被 mock 成 None (无 reason) 时维持旧文案兜底
  P8 报告层 _verdict_loopback: "本次未测试 — <具体原因>"
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np

MY_IP = "172.18.0.1"
GW_IP = "172.18.0.2"
MY_MAC = "E4-A8-DF-C1-4B-A4"

TUN_JSON = (
    '{"gateway":"%s","if_index":66,"alias":"singbox_tun",'
    '"desc":"sing-tun Tunnel","mac":"","local_ip":"%s",'
    '"media_type":"IP","pppoe":false,"virtual":true,"mtu":9000,"dhcp":""}'
    % (GW_IP, MY_IP)
)
PHYS_JSON = (
    '{"gateway":"172.25.131.254","if_index":7,"alias":"以太网",'
    '"desc":"Realtek PCIe GbE Family Controller","mac":"%s",'
    '"local_ip":"172.25.131.131","media_type":"802.3","pppoe":false,'
    '"virtual":false,"mtu":1500,"dhcp":"Disabled"}' % MY_MAC
)


class TestRouteReason(unittest.TestCase):

    def test_virtual_tun_without_mac_names_adapter_and_vpn(self):
        reason = {}
        with mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps", return_value=(0, TUN_JSON, "")):
            route = np._loopback_route_info(reason)
        self.assertIsNone(route)
        msg = reason.get("msg") or ""
        self.assertIn("默认出口是虚拟隧道网卡「singbox_tun」", msg)
        self.assertIn("无 MAC", msg)
        self.assertIn("退出 VPN/代理", msg)
        self.assertNotIn("取不到默认路由出口", msg)

    def test_virtual_adapter_with_mac_still_rejected(self):
        js = TUN_JSON.replace('"mac":""', '"mac":"%s"' % MY_MAC)
        reason = {}
        with mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps", return_value=(0, js, "")):
            route = np._loopback_route_info(reason)
        self.assertIsNone(route)
        msg = reason.get("msg") or ""
        self.assertIn("虚拟网卡「singbox_tun」", msg)
        self.assertNotIn("无 MAC", msg)
        self.assertIn("退出 VPN/代理", msg)

    def test_physical_nic_without_mac_has_own_reason(self):
        js = PHYS_JSON.replace('"mac":"%s"' % MY_MAC, '"mac":""')
        reason = {}
        with mock.patch.object(np, "_get_local_ip_independent", return_value="172.25.131.131"), \
             mock.patch.object(np, "get_default_gateway", return_value="172.25.131.254"), \
             mock.patch.object(np, "run_ps", return_value=(0, js, "")):
            route = np._loopback_route_info(reason)
        self.assertIsNone(route)
        msg = reason.get("msg") or ""
        self.assertIn("「以太网」没有有效 MAC 地址", msg)

    def test_physical_route_ok_and_ps_probes_virtual_field(self):
        reason = {}
        with mock.patch.object(np, "_get_local_ip_independent", return_value="172.25.131.131"), \
             mock.patch.object(np, "get_default_gateway", return_value="172.25.131.254"), \
             mock.patch.object(np, "run_ps",
                               return_value=(0, PHYS_JSON, "")) as ps:
            route = np._loopback_route_info(reason)
        self.assertEqual(route["alias"], "以太网")
        self.assertEqual(route["mac"], MY_MAC)
        self.assertEqual(reason, {})
        script = ps.call_args.args[0]
        self.assertIn("virtual=[bool]$a.Virtual", script)

    def test_missing_ip_or_gateway_keeps_generic_message(self):
        reason = {}
        with mock.patch.object(np, "_get_local_ip_independent", return_value=None), \
             mock.patch.object(np, "get_local_ip", return_value=None), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP):
            route = np._loopback_route_info(reason)
        self.assertIsNone(route)
        self.assertEqual(reason.get("msg"), np._LOOPBACK_ROUTE_NONE_MSG)


class TestProbeSurfacesReason(unittest.TestCase):

    def test_probe_reports_tunnel_reason(self):
        with mock.patch.object(np, "_npcap_dll", return_value=mock.Mock()), \
             mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps", return_value=(0, TUN_JSON, "")):
            res = np.probe_loopback_v2(duration_s=1)
        self.assertIsNotNone(res.error)
        self.assertIn(np.LOOPBACK_NOT_RUN_MARK, res.error.message)
        self.assertIn("singbox_tun", res.error.message)
        self.assertIn("退出 VPN/代理", res.error.message)
        self.assertNotIn("本机是否有可用的默认网关", res.error.message)
        self.assertIn("singbox_tun", res.metrics.get("reason") or "")

    def test_probe_fallback_generic_when_mock_has_no_reason(self):
        with mock.patch.object(np, "_npcap_dll", return_value=mock.Mock()), \
             mock.patch.object(np, "_loopback_route_info", return_value=None):
            res = np.probe_loopback_v2(duration_s=1)
        self.assertIsNotNone(res.error)
        self.assertIn("取不到默认路由出口", res.error.message)


class TestVerdictShowsReason(unittest.TestCase):

    def test_verdict_includes_reason(self):
        res = {"error": "环回测速未执行: x",
               "reason": "默认出口是虚拟隧道网卡「singbox_tun」（无 MAC，无法做二层注入）；"
                         "请退出 VPN/代理（关闭 TUN 模式）后重测"}
        v = np._verdict_loopback(res)
        self.assertTrue(v.startswith("本次未测试 — "))
        self.assertIn("singbox_tun", v)


if __name__ == "__main__":
    unittest.main(verbosity=2)
