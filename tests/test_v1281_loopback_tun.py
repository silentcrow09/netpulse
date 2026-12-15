# -*- coding: utf-8 -*-
"""v1.28.1 回归: 环回测速默认出口是虚拟隧道网卡 (VPN/代理 TUN) 时的报错文案。

背景 (2026-12-15 实机): 本机 sing-box TUN 接管默认路由 (singbox_tun, Virtual=true,
MediaType=IP, MacAddress 为空, 172.18.0.1/172.18.0.2 metric 0) → 环回模块返回
None, 对外报「取不到默认路由出口 (本机是否有可用的默认网关?)」—— 实际默认网关
存在, 只是出口是虚拟隧道网卡不能二层注入, 误导现场。

契约 (2026-12-16 修订): `_loopback_route_info()` 对虚拟出口**照样返回 route
dict** (`virtual=True`, MAC 可能为空) —— 它就是默认出口, Proxy 的「流量走隧道」
警告要靠它的别名。v1.28.1 初版在这里直接返回 None, 导致默认路由被 TUN 接管时
Proxy 拿不到出口别名, 「隧道链路」警告失效, 只剩 info「未能确认」(同机实机
复现)。能不能做二层注入改由 `probe_loopback_v2` 判
(`_loopback_virtual_egress_reason`)。

覆盖:
  P1 虚拟隧道无 MAC: route dict 带回 (virtual=True, mac 空); 原因文案点名网卡 +
     无 MAC + 退出 VPN
  P2 虚拟网卡有 MAC: route dict 照样带回 (mac 原样); 探针仍拒绝, 文案不写「无 MAC」
  P3 物理网卡无 MAC: 仍返回 None, 单独文案「没有有效 MAC 地址」
  P4 正常物理出口: 返回 dict 不变 (virtual=False), PS 脚本带 virtual=[bool]$a.Virtual
  P5 取不到 IP/网关: reason 维持旧通用文案
  P6 probe_loopback_v2: 虚拟出口把原因写进 error/metrics; 不出现旧误导文案
  P7 route_info 被 mock 成 None (无 reason) 时维持旧文案兜底
  P8 报告层 _verdict_loopback: "本次未测试 — <具体原因>"
  P9 消费方: Proxy 对 TUN 出口恢复 warning「默认路由走虚拟/VPN 网卡」;
     `_default_route_if_mtu()` / `_dhcp_status_on_egress()` / LAN 二层嗅探对
     虚拟出口按「取不到」降级 (TUN 的 NlMtu 9000 / Dhcp=Disabled 不代表物理链路)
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


def _route_for(json_str, ip, gw):
    """跑真实的 `_loopback_route_info()`, 只把系统查询换成固定应答。"""
    with mock.patch.object(np, "_get_local_ip_independent", return_value=ip), \
         mock.patch.object(np, "get_default_gateway", return_value=gw), \
         mock.patch.object(np, "run_ps", return_value=(0, json_str, "")):
        return np._loopback_route_info()


def _tun_route(json_str=TUN_JSON):
    return _route_for(json_str, MY_IP, GW_IP)


class TestRouteReason(unittest.TestCase):

    def test_virtual_tun_without_mac_names_adapter_and_vpn(self):
        reason = {}
        with mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps", return_value=(0, TUN_JSON, "")):
            route = np._loopback_route_info(reason)
        self.assertIsNotNone(route, "虚拟出口仍是默认出口, 必须带回 route dict")
        self.assertTrue(route["virtual"])
        self.assertEqual(route["alias"], "singbox_tun")
        self.assertEqual(route["mac"], "")
        self.assertEqual(reason, {}, "虚拟出口不是选路失败, 不写失败原因")
        msg = np._loopback_virtual_egress_reason(route)
        self.assertIn("默认出口是虚拟隧道网卡「singbox_tun」", msg)
        self.assertIn("无 MAC", msg)
        self.assertIn("退出 VPN/代理", msg)
        self.assertNotIn("取不到默认路由出口", msg)

    def test_virtual_adapter_with_mac_still_rejected(self):
        js = TUN_JSON.replace('"mac":""', '"mac":"%s"' % MY_MAC)
        route = _tun_route(js)
        self.assertTrue(route["virtual"])
        self.assertEqual(route["mac"], MY_MAC)
        msg = np._loopback_virtual_egress_reason(route)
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
        self.assertFalse(route["virtual"])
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

    def test_probe_rejects_virtual_adapter_with_mac(self):
        """有 MAC 的虚拟网卡同样不能环回注入: 不得带着它的 MAC 往下找设备。"""
        js = TUN_JSON.replace('"mac":""', '"mac":"%s"' % MY_MAC)
        with mock.patch.object(np, "_npcap_dll", return_value=mock.Mock()), \
             mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps", return_value=(0, js, "")), \
             mock.patch.object(np, "_loopback_find_device") as find:
            res = np.probe_loopback_v2(duration_s=1)
        find.assert_not_called()
        self.assertIn("虚拟网卡「singbox_tun」", res.error.message)
        self.assertNotIn("无 MAC", res.error.message)
        self.assertIn("singbox_tun", res.metrics.get("reason") or "")

    def test_probe_physical_route_without_mac_keeps_its_own_reason(self):
        """物理出口无 MAC 仍是选路失败 (返回 None), 原因由选路层带回。"""
        js = PHYS_JSON.replace('"mac":"%s"' % MY_MAC, '"mac":""')
        with mock.patch.object(np, "_npcap_dll", return_value=mock.Mock()), \
             mock.patch.object(np, "_get_local_ip_independent",
                               return_value="172.25.131.131"), \
             mock.patch.object(np, "get_default_gateway",
                               return_value="172.25.131.254"), \
             mock.patch.object(np, "run_ps", return_value=(0, js, "")):
            res = np.probe_loopback_v2(duration_s=1)
        self.assertIn("「以太网」没有有效 MAC 地址", res.error.message)


class TestVirtualEgressConsumers(unittest.TestCase):
    """P9: 虚拟出口照常带回后, 各消费方的口径不得回退。"""

    VPNS = [{"name": "singbox_tun", "description": "sing-tun Tunnel",
             "status": "Up"},
            {"name": "VirtualBox Host-Only Network",
             "description": "VirtualBox Host-Only Ethernet Adapter", "status": "Up"}]

    def test_mtu_and_dhcp_degrade_for_virtual_egress(self):
        # TUN 的 NlMtu 常配 9000、Dhcp=Disabled: 既不是物理链路 MTU, 也不说明
        # 局域网没有 DHCP 服务器 —— 两处都按「取不到」处理。
        route = _tun_route(TUN_JSON.replace('"dhcp":""', '"dhcp":"Disabled"'))
        self.assertEqual((route["mtu"], route["dhcp"]), (9000, "Disabled"))
        with mock.patch.object(np, "_loopback_route_info", return_value=route):
            self.assertEqual(np._default_route_if_mtu(), (None, ""))
            self.assertEqual(np._dhcp_status_on_egress(), "unknown")

    def test_physical_egress_still_feeds_mtu_and_dhcp(self):
        """虚拟口的降级不得波及物理出口 (对照组)。"""
        route = _route_for(PHYS_JSON, "172.25.131.131", "172.25.131.254")
        with mock.patch.object(np, "_loopback_route_info", return_value=route):
            self.assertEqual(np._default_route_if_mtu(), (1500, "以太网"))
            self.assertEqual(np._dhcp_status_on_egress(), "disabled")

    def test_proxy_warns_tunnel_when_tun_is_egress(self):
        """默认路由被 TUN 接管 → Proxy 必须 warning「默认路由走虚拟/VPN 网卡」。

        v1.28.1 初版选路函数对 TUN 返回 None, Proxy 拿不到出口别名, 只能给
        info「未能确认」(同机实机: singbox_tun 接管默认路由, 徽章却是绿的)。
        这里不 mock 选路函数 —— 跑真实的 `_loopback_route_info()`。
        """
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
             mock.patch.object(det, "_read_vpn_adapters", return_value=self.VPNS), \
             mock.patch.object(np, "_get_local_ip_independent", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "run_ps", return_value=(0, TUN_JSON, "")):
            res = det.detect()
        self.assertEqual(res.get("egress_interface"), "singbox_tun")
        self.assertTrue(res.get("vpn_affects_egress"))
        vpn_issues = [i for i in res["issues"] if i.get("type") == "vpn_adapter"]
        self.assertEqual(len(vpn_issues), 1)
        self.assertEqual(vpn_issues[0]["severity"], "warning")
        self.assertIn("默认路由走虚拟/VPN 网卡 singbox_tun", vpn_issues[0]["message"])
        self.assertEqual(np.determine_status(res), "警告")
        rows = {m[0]: m for m in np._metrics_proxy(res)}
        self.assertEqual(rows["VPN/虚拟网卡"][2], "warn")

    def test_lan_l2_sniff_skipped_on_virtual_egress(self):
        """LAN 模块不得在隧道设备上白嗅一整个采样窗口, 原因单独写。"""
        import ipaddress
        nets = [{"ip": MY_IP, "prefix": 24,
                 "network": ipaddress.IPv4Network("172.18.0.0/24"),
                 "alias": "singbox_tun"}]
        with mock.patch.object(np, "run_cmd", return_value=(0, "", "")), \
             mock.patch.object(np, "get_local_ip", return_value=MY_IP), \
             mock.patch.object(np, "get_default_gateway", return_value=GW_IP), \
             mock.patch.object(np, "_get_local_subnet", return_value=None), \
             mock.patch.object(np, "_local_ipv4_networks", return_value=nets), \
             mock.patch.object(np, "_gateway_mac_via_neighbor", return_value=""), \
             mock.patch.object(np, "_l2_sniff_window", return_value=1), \
             mock.patch.object(np, "_l2_available", return_value=(True, "")), \
             mock.patch.object(np, "_loopback_route_info", return_value=_tun_route()), \
             mock.patch.object(np, "_loopback_find_device", return_value="tun0") as find, \
             mock.patch.object(np, "_l2_collect") as collect:
            res = np.LANDeviceScanner().detect()
        find.assert_not_called()
        collect.assert_not_called()
        self.assertFalse(res["l2"]["l2_enabled"])
        self.assertIn("虚拟网卡", res["l2"]["l2_reason"])
        self.assertNotIn("不在 Npcap 设备列表里", res["l2"]["l2_reason"])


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
