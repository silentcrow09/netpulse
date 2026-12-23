# -*- coding: utf-8 -*-
"""v1.27.0: 对端识别 (无 IP / 异网段) 验收用例。

覆盖 docs/spec.md M1–M4 与 docs/verify.md 场景 1–7:
  - LLDP / CDP 帧解析 (构造帧喂解析函数, 不依赖现场设备)
  - 设备类型关键词判定 (_DEVICE_TYPE_KEYWORDS) 与厂商角色倾向 (_VENDOR_ROLE)
  - _loopback_peer_label 四档 + scope 语义不变
  - 层 2 降级 (非管理员 / 无 Npcap / 窗口 0)
  - 层 3 默认关闭 + 私有地址一律不发
  - 多网段邻居不再被丢弃 (spec M1.6)
  - 报告呈现: 接入设备指标行 / 邻居明细表 / 自报文本转义 / 待办不新增条目

运行: py -3.13 -m unittest discover -s tests
"""
import ast
import ipaddress
import json
import os
import re
import struct
import sys
import unittest
from datetime import datetime
from unittest import mock

import inspect

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import netpulse as np  # noqa: E402


# ─────────────────────────── 构造二层帧 ───────────────────────────

def _mac_bytes(mac):
    return bytes(int(x, 16) for x in str(mac).replace("-", ":").split(":"))


def _eth(dst, src, ethertype, payload):
    return _mac_bytes(dst) + _mac_bytes(src) + ethertype + payload


def _lldp_tlv(t, value):
    # 802.1AB 的 TLV 头是 **2 字节**: 高 7 位类型 + 低 9 位长度
    # (scapy: BitEnumField('_type', ..., 7) + BitFieldLenField('_length', ..., 9))。
    return struct.pack("!H", (t << 9) | len(value)) + value


def _lldp_frame(system_name="", description="", mgmt_ip="",
                chassis="aa:bb:cc:dd:ee:01", src="aa:bb:cc:dd:ee:01",
                port_desc="", capabilities=None):
    body = _lldp_tlv(1, b"\x04" + _mac_bytes(chassis))      # Chassis ID (MAC)
    body += _lldp_tlv(2, b"\x07" + b"Gi1/0/1")               # Port ID (local)
    if port_desc:
        body += _lldp_tlv(4, port_desc.encode("utf-8"))       # Port Description
    body += _lldp_tlv(5, system_name.encode("utf-8"))        # System Name
    body += _lldp_tlv(6, description.encode("utf-8"))       # System Description
    if capabilities is not None:
        body += _lldp_tlv(7, struct.pack("!H", capabilities))  # Capabilities
    if mgmt_ip:
        # 802.1AB 管理地址: 地址串长度**含子类型那一字节** → IPv4 是 5
        # (scapy: adjust = 1 + len(address))。
        val = bytes([5, 1]) + bytes(int(x) for x in mgmt_ip.split("."))
        val += bytes([2]) + struct.pack("!I", 1) + bytes([0])  # iface + oid
        body += _lldp_tlv(8, val)                            # Management Address
    return _eth("01:80:c2:00:00:0e", src, b"\x88\xcc", body)


def _cdp_tlv(t, value):
    # CDP 的 length 字段**含 4 字节 type+len 头**
    # (Cisco 文档 / Wireshark packet-cdp.c / scapy CDPMsgGeneric)。
    return struct.pack("!HH", t, len(value) + 4) + value


def _cdp_frame(device_id="", platform="", port_id="", addr="",
               src="aa:bb:cc:dd:ee:02", software="", caps=None):
    """按**真实** CDP TLV 类型号构造帧 (与 scapy contrib/cdp.py 一致)。

    0x0001 Device ID / 0x0002 Addresses / 0x0003 Port ID / 0x0004 Capabilities
    0x0005 Software Version / 0x0006 Platform

    Addresses TLV 的值 = **4 字节地址个数 (!I)** + N 条 CDPAddrRecord
    (scapy: `CDPMsgAddr` = FieldLenField("naddr", fmt="!I") + PacketListField)。
    v1.27.0 初版按「记录序列」直接解析, 漏掉那 4 字节计数 —— 真实 CDP 帧的
    管理地址一条都取不到, 而用例是照实现造的, 成了自证式假覆盖。
    """
    body = _cdp_tlv(0x0001, device_id.encode("utf-8"))       # Device ID
    body += _cdp_tlv(0x0006, platform.encode("utf-8"))       # Platform (型号)
    body += _cdp_tlv(0x0003, port_id.encode("utf-8"))        # Port ID
    if software:
        body += _cdp_tlv(0x0005, software.encode("utf-8"))   # Software Version
    if caps is not None:
        body += _cdp_tlv(0x0004, struct.pack("!I", caps))     # Capabilities
    if addr:
        ip = bytes(int(x) for x in addr.split("."))
        # CDPAddrRecord: ptype(1) plen(1) proto(plen) addrlen(2) addr(addrlen)
        rec = b"\x01" + b"\x01" + b"\xcc" + struct.pack("!H", 4) + ip
        body += _cdp_tlv(0x0002, struct.pack("!I", 1) + rec)  # Addresses
    pdu = bytes([2, 180]) + struct.pack("!H", 0) + body
    snap = b"\xaa\xaa\x03" + b"\x00\x00\x0c" + b"\x20\x00"
    return _eth("01:00:0c:cc:cc:cc", src, b"\x90\x93", snap + pdu)


def _arp_frame(src_mac="aa:bb:cc:dd:ee:03", src_ip="192.168.1.20"):
    sha = _mac_bytes(src_mac)
    spa = bytes(int(x) for x in src_ip.split("."))
    arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1,
                      sha, spa, b"\x00" * 6, spa)
    return _eth("ff:ff:ff:ff:ff:ff", src_mac, b"\x08\x06", arp)


# ─────────────────────────── 场景 1 · 帧解析 ───────────────────────────

class TestLldpParse(unittest.TestCase):
    """verify 场景 4.1 / 4.2: LLDP 自报字段解析。"""

    def test_lldp_fields(self):
        rec = np._parse_lldp_frame(_lldp_frame(
            "S5720-28X", "H3C S5720-28X-SI Switch", "10.1.2.3"))
        self.assertIsNotNone(rec)
        self.assertEqual(rec["kind"], "lldp")
        self.assertEqual(rec["system_name"], "S5720-28X")
        self.assertEqual(rec["model"], "H3C S5720-28X-SI Switch")
        self.assertEqual(rec["port_id"], "Gi1/0/1")
        self.assertEqual(rec["mgmt_ip"], "10.1.2.3")
        self.assertEqual(rec["mac"], "aa:bb:cc:dd:ee:01")
        self.assertTrue(rec["evidence"], "自报信息必须带来源 (spec M5.2)")

    def test_lldp_port_description(self):
        rec = np._parse_lldp_frame(_lldp_frame("SW1", "x switch",
                                                port_desc="Uplink to Core"))
        self.assertEqual(rec["port_description"], "Uplink to Core")

    def test_lldp_capabilities(self):
        """TLV 7: bit2=bridge, bit4=router。"""
        rec = np._parse_lldp_frame(_lldp_frame("SW1", "x switch",
                                                capabilities=0x0014))
        self.assertIn("bridge", rec["capabilities"])
        self.assertIn("router", rec["capabilities"])

    def test_evidence_has_no_self_reported_text(self):
        """证据串会进属性值 —— 不得嵌自报文本 (spec M4.5)。"""
        rec = np._parse_lldp_frame(_lldp_frame("SECRET-SW", "SECRET-MODEL"))
        self.assertNotIn("SECRET-SW", rec["evidence"])
        self.assertNotIn("SECRET-MODEL", rec["evidence"])

    def test_lldp_without_mgmt_address(self):
        rec = np._parse_lldp_frame(_lldp_frame("SW1", "some switch"))
        self.assertEqual(rec["mgmt_ip"], "")

    def test_non_lldp_frame_returns_none(self):
        self.assertIsNone(np._parse_lldp_frame(_cdp_frame("x")))
        self.assertIsNone(np._parse_lldp_frame(b""))


class TestCdpParse(unittest.TestCase):
    """verify 场景 4.1: CDP 自报字段解析 (TLV 号按真实 CDP 规范)。"""

    def test_cdp_fields(self):
        rec = np._parse_cdp_frame(_cdp_frame(
            "switch01.example.com", "cisco WS-C2960", "GigabitEthernet0/1",
            "10.9.9.9"))
        self.assertIsNotNone(rec)
        self.assertEqual(rec["kind"], "cdp")
        self.assertEqual(rec["system_name"], "switch01.example.com")
        self.assertEqual(rec["model"], "cisco WS-C2960")
        self.assertEqual(rec["port_id"], "GigabitEthernet0/1")
        self.assertEqual(rec["mgmt_ip"], "10.9.9.9")
        self.assertTrue(rec["evidence"])

    def test_addresses_tlv_has_4byte_count_prefix(self):
        """回归 (v1.27.0 第三轮独立验证阻断项): Addresses TLV 的值 =
        **4 字节地址个数** + N 条记录 (scapy: CDPMsgAddr.naddr, fmt='!I')。

        初版按「记录序列」直接解析, 漏掉那 4 字节 —— 真实 CDP 帧的管理地址
        一条都取不到, 而用例又是照实现造帧, 成了自证式假覆盖。
        """
        rec = np._parse_cdp_frame(_cdp_frame("sw1", "cisco WS-C2960",
                                             "Gi0/1", "10.9.9.9"))
        self.assertEqual(rec["mgmt_ip"], "10.9.9.9")

    def test_addresses_tlv_without_count_prefix_returns_empty(self):
        """非标帧 (缺计数前缀) **不回落**: 如实返回空, 不编造地址。

        回落解析会把计数字节当成地址记录, 可能解析出一个假管理地址 ——
        「未取到」比「编一个」诚实。
        """
        rec = b"\x01" + b"\x01" + b"\xcc" + struct.pack("!H", 4) + \
            bytes([10, 9, 9, 8])
        self.assertEqual(np._cdp_parse_addresses(rec), "")
        self.assertEqual(np._cdp_parse_addresses(struct.pack("!I", 1) + rec),
                         "10.9.9.8")

    def test_cdp_tlv_length_includes_header(self):
        """回归 (v1.27.0 第四轮独立验证阻断项): CDP 的 length 字段**含 4 字节
        type+len 头** —— 值长度 = len - 4, 下一个 TLV 从 len 处开始。

        初版把 len 当值长度 → 每个 TLV 多读 4 字节, 真实帧的型号 / 端口名 /
        管理地址全部串味, 整帧解析失效。
        """
        frame = _cdp_frame("switch01.example.com", "cisco WS-C2960",
                           "GigabitEthernet0/1", "10.9.9.9")
        rec = np._parse_cdp_frame(frame)
        self.assertEqual(rec["system_name"], "switch01.example.com")
        self.assertEqual(rec["model"], "cisco WS-C2960")
        self.assertEqual(rec["port_id"], "GigabitEthernet0/1")
        self.assertEqual(rec["mgmt_ip"], "10.9.9.9")
        for v in (rec["system_name"], rec["model"], rec["port_id"]):
            self.assertNotIn("\x00", v, "TLV 值里混进了下一个 TLV 的头")

    def test_lldp_mgmt_address_length_includes_subtype(self):
        """回归 (v1.27.0 第四轮独立验证阻断项): 802.1AB 的「地址串长度」
        **含地址子类型那一字节** → IPv4 是 5, 地址长度 = slen - 1。
        """
        frame = _lldp_frame("SW1", "x switch", "10.1.2.3")
        rec = np._parse_lldp_frame(frame)
        self.assertEqual(rec["mgmt_ip"], "10.1.2.3")

    @unittest.skipUnless(
        __import__("importlib").util.find_spec("scapy") is not None,
        "本机没装 scapy, 跳过交叉验证")
    def test_cdp_frame_cross_checked_with_scapy(self):
        """用 **scapy 造一帧规范 CDP** 再喂本项目的解析器 —— 帧结构由第三方
        实现生成, 不再是「照着实现造帧」的自证式假覆盖 (AGENTS.md 明令)。
        """
        from scapy.layers.l2 import Ether
        from scapy.contrib.cdp import (CDPv2_HDR, CDPMsgDeviceID, CDPMsgAddr,
                                       CDPMsgPortID, CDPMsgPlatform,
                                       CDPAddrRecordIPv4)
        pkt = (Ether(src="aa:bb:cc:dd:ee:02", type=0x9093) /
               CDPv2_HDR(vers=2, ttl=180, cksum=0) /
               CDPMsgDeviceID(val=b"switch01.example.com") /
               CDPMsgAddr(addr=[CDPAddrRecordIPv4(addr="10.9.9.9")]) /
               CDPMsgPortID(iface=b"GigabitEthernet0/1") /
               CDPMsgPlatform(val=b"cisco WS-C2960"))
        rec = np._parse_cdp_frame(bytes(pkt))
        self.assertIsNotNone(rec, "scapy 造的规范帧必须能解析")
        self.assertEqual(rec["system_name"], "switch01.example.com")
        self.assertEqual(rec["mgmt_ip"], "10.9.9.9")
        self.assertEqual(rec["port_id"], "GigabitEthernet0/1")
        self.assertEqual(rec["model"], "cisco WS-C2960")

    @unittest.skipUnless(
        __import__("importlib").util.find_spec("scapy") is not None,
        "本机没装 scapy, 跳过交叉验证")
    def test_lldp_frame_cross_checked_with_scapy(self):
        """同上: LLDP 帧由 scapy 生成, 交叉验证 2 字节 TLV 头与管理地址解析。"""
        from scapy.layers.l2 import Ether
        from scapy.contrib.lldp import (LLDPDUChassisID, LLDPDUPortID,
                                        LLDPDUSystemName, LLDPDUSystemDescription,
                                        LLDPDUManagementAddress)
        mac = "aa:bb:cc:dd:ee:01"
        pkt = (Ether(src=mac, type=0x88cc) /
               LLDPDUChassisID(id=mac, subtype=4) /
               LLDPDUPortID(id="Gi1/0/1", subtype=7) /
               LLDPDUSystemName(system_name="SW1") /
               LLDPDUSystemDescription(description="x switch") /
               LLDPDUManagementAddress(management_address=bytes([10, 1, 2, 3]),
                                       management_address_subtype=1))
        rec = np._parse_lldp_frame(bytes(pkt))
        self.assertIsNotNone(rec, "scapy 造的规范帧必须能解析")
        self.assertEqual(rec["mgmt_ip"], "10.1.2.3")
        self.assertEqual(rec["system_name"], "SW1")
        self.assertEqual(rec["port_id"], "Gi1/0/1")
        self.assertEqual(rec["model"], "x switch")

    def test_cdp_port_name_is_not_taken_as_model(self):
        """回归: 初版把 0x0003 当 Platform、0x0004 当 Port ID, 端口名会当型号。"""
        rec = np._parse_cdp_frame(_cdp_frame(
            "dev", "cisco WS-C2960X", "GigabitEthernet0/1", "10.9.9.9"))
        self.assertEqual(rec["model"], "cisco WS-C2960X")
        self.assertEqual(rec["port_id"], "GigabitEthernet0/1")

    def test_cdp_software_version_and_capabilities(self):
        rec = np._parse_cdp_frame(_cdp_frame(
            "dev", "model", "port", software="Cisco IOS 15.2", caps=0x09))
        self.assertEqual(rec["software_version"], "Cisco IOS 15.2")
        self.assertIn("router", rec["capabilities"])
        self.assertIn("switch", rec["capabilities"])

    def test_cdp_capability_bits_match_spec(self):
        """回归 (v1.27.0 第五轮独立验证应修项): CDP 能力位图整体错位一位。

        规范 (scapy `scapy.contrib.cdp._cdp_capabilities`):
        0x01 Router / 0x02 TransparentBridge / 0x04 SourceRouteBridge /
        0x08 Switch / 0x10 Host / 0x20 IGMPCapable / 0x40 Repeater。
        初版把 0x04 当 Switch → 报告把交换机写成「host, repeater」。
        """
        got = np._cdp_capability_tokens(struct.pack("!I", 0x29))
        self.assertIn("router", got)
        self.assertIn("switch", got)
        self.assertIn("igmp capable", got)
        self.assertNotIn("host", got)
        self.assertNotIn("repeater", got)

    def test_lldp_capability_bits_match_spec(self):
        """LLDP 能力位按 802.1AB-2016: bit2 = MAC Bridge, bit4 = Router。"""
        got = np._lldp_capability_tokens(struct.pack("!HH", 0x0014, 0x0014))
        self.assertIn("mac bridge", got)
        self.assertIn("router", got)
        self.assertNotIn("telephone", got)

    def test_cdp_without_address(self):
        rec = np._parse_cdp_frame(_cdp_frame("dev", "model", "port"))
        self.assertEqual(rec["mgmt_ip"], "")

    def test_cdp_evidence_has_no_self_reported_text(self):
        rec = np._parse_cdp_frame(_cdp_frame("SECRET-DEVICE", "SECRET-MODEL",
                                             "SECRET-PORT"))
        self.assertNotIn("SECRET", rec["evidence"])

    def test_non_cdp_frame_returns_none(self):
        self.assertIsNone(np._parse_cdp_frame(_lldp_frame("x")))


class TestArpDhcpParse(unittest.TestCase):
    def test_arp_source(self):
        rec = np._parse_arp_frame(_arp_frame())
        self.assertEqual(rec["kind"], "arp")
        self.assertEqual(rec["mac"], "aa:bb:cc:dd:ee:03")
        self.assertEqual(rec["ip"], "192.168.1.20")

    def test_l2_frame_dispatch(self):
        recs = np._parse_l2_frame(_arp_frame())
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["kind"], "arp")


# ─────────────────────── 场景 2 · 关键词与角色倾向 ───────────────────────

class TestDeviceType(unittest.TestCase):
    """verify 场景 4.2: device_type 由 _DEVICE_TYPE_KEYWORDS 判定。"""

    def test_keywords(self):
        self.assertEqual(np._device_type_from_text("H3C S5720 Switch"), "switch")
        self.assertEqual(np._device_type_from_text("家用路由器"), "router")
        self.assertEqual(np._device_type_from_text("Cisco Access Point"), "ap")
        self.assertEqual(np._device_type_from_text("ZTE OLT"), "olt")
        self.assertEqual(np._device_type_from_text("华为 BRAS"), "bras")
        self.assertEqual(np._device_type_from_text("unknown box"), "unknown")

    def test_wireless_router_is_router_not_ap(self):
        """强特征优先于弱特征 —— 否则「无线路由器」会被判成 AP。"""
        self.assertEqual(np._device_type_from_text("无线路由器"), "router")
        self.assertEqual(np._device_type_from_text("wireless router"), "router")

    def test_empty_text_is_unknown(self):
        self.assertEqual(np._device_type_from_text("", None, ""), "unknown")

    def test_word_boundary(self):
        """ASCII 关键字按词边界匹配, 不命中 volt 里的 olt。"""
        self.assertEqual(np._device_type_from_text("voltage sensor"), "unknown")

    def test_table_is_single_source(self):
        """判据只能有一处 —— 表里没有的写法落 unknown, 不猜。"""
        self.assertNotIn("ont", np._DEVICE_TYPE_KEYWORDS)
        self.assertNotIn("onu", np._DEVICE_TYPE_KEYWORDS)


class TestVendorRole(unittest.TestCase):
    """verify 场景 1.3: 厂商倾向只是倾向, 不是「对端是家用路由器」的结论。"""

    def test_consumer_and_enterprise(self):
        self.assertEqual(np._vendor_role("TP-Link"), "consumer")
        self.assertEqual(np._vendor_role("Xiaomi"), "consumer")
        self.assertEqual(np._vendor_role("Huawei"), "enterprise")
        self.assertEqual(np._vendor_role("华为技术有限公司"), "enterprise")

    def test_unknown(self):
        self.assertEqual(np._vendor_role(""), "unknown")
        self.assertEqual(np._vendor_role("SomeUnknownVendor"), "unknown")

    def test_longest_key_wins(self):
        """「小米科技」比「小米」长, 必须先命中长键。"""
        self.assertEqual(np._vendor_role("小米科技"), "consumer")


# ─────────────────── 场景 2 · 环回对端标签四档 ───────────────────

class TestPeerLabel(unittest.TestCase):
    """verify 场景 2.1–2.6: _loopback_peer_label 四档。"""

    def test_tier1_access(self):
        self.assertEqual(np._loopback_peer_label("access", {}),
                         "运营商接入侧（PPPoE 拨号会话确认）")

    def test_tier2_model(self):
        self.assertEqual(
            np._loopback_peer_label("unknown", {"model": "S5720", "vendor": "H3C"}),
            "默认网关（S5720，H3C）")

    def test_tier2_device_type(self):
        self.assertEqual(
            np._loopback_peer_label("unknown",
                                    {"device_type": "switch", "vendor": "H3C"}),
            "默认网关（交换机，H3C）")

    def test_tier3_consumer_tendency(self):
        lab = np._loopback_peer_label("unknown", {"vendor": "Xiaomi"})
        self.assertIn("疑似家用路由器", lab)
        self.assertIn("无型号证据", lab)
        self.assertIn("Xiaomi", lab)

    def test_tier4_legacy_text(self):
        self.assertEqual(np._loopback_peer_label("unknown", {}),
                         "默认网关 (类型未知, 可能是家用路由器)")

    def test_scope_is_not_rewritten(self):
        """spec M1.5: 新证据不得把 scope 改成 access。"""
        lab = np._loopback_peer_label("unknown", {"model": "BRAS 8000",
                                                  "vendor": "Huawei"})
        self.assertNotIn("PPPoE", lab)

    def test_enterprise_vendor_is_not_called_home_router(self):
        """厂商倾向 enterprise 不得推出「家用路由器」。

        回归 (v1.27.0 独立审查阻断项 3): 初版 enterprise 落到第 ④ 档旧文案
        「可能是家用路由器」, 同一行下面却摆着厂商证据, 自相矛盾。
        """
        lab = np._loopback_peer_label("unknown", {"vendor": "Huawei"})
        self.assertNotIn("疑似家用路由器", lab)
        self.assertNotIn("可能是家用路由器", lab)
        self.assertIn("厂商倾向企业级", lab)

    def test_unknown_role_vendor_not_called_home_router(self):
        lab = np._loopback_peer_label("unknown", {"vendor": "AcmeUnknown"})
        self.assertNotIn("家用路由器", lab)
        self.assertIn("AcmeUnknown", lab)

    def test_tier4_legacy_text_kept_when_no_vendor(self):
        """没有任何厂商证据时保持既有文案逐字不变。"""
        self.assertEqual(np._loopback_peer_label("unknown", {}),
                         "默认网关 (类型未知, 可能是家用路由器)")

    def test_scope_label_has_single_source(self):
        """回归: 初版在 metrics 之前又写了一次旧 scope_label, 把新标签盖掉。"""
        src = inspect.getsource(np.probe_loopback_v2)
        self.assertNotIn('scope_label = ("运营商接入侧"', src)
        self.assertIn("_loopback_peer_label(scope, peer)", src)

    def test_long_model_truncated(self):
        lab = np._loopback_peer_label("unknown", {"model": "X" * 200,
                                                  "vendor": "H3C"})
        self.assertIn("…", lab)
        self.assertLess(len(lab), 120)


# ─────────────────── 场景 4 · 层 2 降级与窗口 ───────────────────

class TestL2Degrade(unittest.TestCase):
    """verify 场景 4.4 / 4.5 / 4.7 / 4.8: 层 2 降级与窗口开关。"""

    def test_not_admin_skipped_with_reason(self):
        with mock.patch.object(np, "_is_admin", return_value=False):
            ok, why = np._l2_available()
        self.assertFalse(ok)
        self.assertIn("管理员", why)

    def test_no_npcap_skipped_with_reason(self):
        with mock.patch.object(np, "_is_admin", return_value=True), \
                mock.patch.object(np, "_npcap_dll", return_value=None):
            ok, why = np._l2_available()
        self.assertFalse(ok)
        self.assertTrue(why, "降级必须说明原因")

    def test_window_env_override(self):
        with mock.patch.dict(os.environ, {"NP_L2_SNIFF_WINDOW": "5"}):
            self.assertEqual(np._l2_sniff_window(), 5)
        with mock.patch.dict(os.environ, {"NP_L2_SNIFF_WINDOW": "0"}):
            self.assertEqual(np._l2_sniff_window(), 0)

    def test_window_default(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("NP_L2_SNIFF_WINDOW", None)
            self.assertEqual(np._l2_sniff_window(), np._L2_SNIFF_WINDOW_DEFAULT)

    def test_window_invalid_falls_back_to_default(self):
        with mock.patch.dict(os.environ, {"NP_L2_SNIFF_WINDOW": "abc"}):
            self.assertEqual(np._l2_sniff_window(), np._L2_SNIFF_WINDOW_DEFAULT)

    def test_bpf_filter_covers_lldp_cdp(self):
        self.assertIn("0x88cc", np._L2_SNIFF_BPF)
        self.assertIn("0x9093", np._L2_SNIFF_BPF)


class TestNeighborMerge(unittest.TestCase):
    """spec M2.5 / M2.6 / M2.7: 邻居统一字段与设备类型、管理地址判定。"""

    def _merge(self, records):
        nets = [{"ip": "192.168.1.10", "prefix": 24,
                 "network": ipaddress.IPv4Network("192.168.1.0/24"),
                 "alias": "以太网"}]
        return np._merge_l2_neighbors(records, local_nets=nets)

    def test_lldp_wins_over_arp(self):
        recs = np._parse_l2_frame(_arp_frame(src_mac="aa:bb:cc:dd:ee:01")) \
            + np._parse_l2_frame(
                _lldp_frame("SW1", "H3C S5720 Switch", "10.9.9.9"))
        out = self._merge(recs)
        self.assertEqual(len(out), 1, "同一 MAC 应合并成一条")
        rec = out[0]
        self.assertEqual(rec["kind"], "lldp")
        self.assertEqual(rec["system_name"], "SW1")
        self.assertEqual(rec["device_type"], "switch")

    def test_mgmt_same_subnet(self):
        recs = np._parse_l2_frame(_lldp_frame("SW1", "x switch", "10.9.9.9"))
        out = self._merge(recs)
        self.assertIs(out[0]["mgmt_same_subnet"], False,
                      "异网段管理地址必须标成不同网段")
        recs = np._parse_l2_frame(_lldp_frame("SW1", "x switch", "192.168.1.9"))
        out = self._merge(recs)
        self.assertIs(out[0]["mgmt_same_subnet"], True)

    def test_field_set_is_uniform(self):
        """报告层按表格渲染 —— 字段集必须一致, 否则退回裸 JSON。"""
        recs = (np._parse_l2_frame(_arp_frame())
                + np._parse_l2_frame(_lldp_frame("SW1", "x switch")))
        out = self._merge(recs)
        for rec in out:
            self.assertEqual(set(rec.keys()), set(np._NEIGHBOR_FIELDS))

    def test_own_mac_excluded(self):
        recs = np._parse_l2_frame(_arp_frame(src_mac="aa:bb:cc:dd:ee:ff"))
        nets = [{"ip": "192.168.1.10", "prefix": 24,
                 "network": ipaddress.IPv4Network("192.168.1.0/24"),
                 "alias": "以太网"}]
        out = np._merge_l2_neighbors(recs, local_nets=nets,
                                     our_mac="aa:bb:cc:dd:ee:ff")
        self.assertEqual(out, [], "本机自己的帧不能算成邻居")


# ─────────────────── 场景 3 · 多网段邻居不再被丢弃 ───────────────────

class TestLanSubnetFilter(unittest.TestCase):
    """verify 场景 3.1–3.3: 子网过滤改按本机全部网段。"""

    ARP = ("  192.168.1.10           00-11-22-33-44-55     dynamic\n"
           "  172.20.1.7             00-11-22-33-44-66     dynamic\n"
           "  192.168.1.1            00-11-22-33-44-01     dynamic\n")

    def _detect(self):
        nets = [{"ip": "192.168.1.10", "prefix": 24,
                 "network": ipaddress.IPv4Network("192.168.1.0/24"),
                 "alias": "以太网"}]
        with mock.patch.object(np.os, "name", "nt"), \
                mock.patch.object(np, "run_cmd",
                                  return_value=(0, self.ARP, "")), \
                mock.patch.object(np, "get_local_ip",
                                  return_value="192.168.1.10"), \
                mock.patch.object(np, "get_default_gateway",
                                  return_value="192.168.1.1"), \
                mock.patch.object(np, "_get_local_subnet", return_value=None), \
                mock.patch.object(np, "_local_ipv4_networks",
                                  return_value=nets), \
                mock.patch.object(np, "_gateway_mac_via_neighbor",
                                  return_value=""), \
                mock.patch.object(np, "_l2_sniff_window", return_value=0), \
                mock.patch.object(np, "_oui_vendor_online", return_value=""):
            return np.LANDeviceScanner().detect()

    def test_other_subnet_entry_kept(self):
        res = self._detect()
        ips = [d["ip"] for d in res["devices"]]
        self.assertIn("172.20.1.7", ips, "异网段条目不再被静默丢弃")

    def test_other_subnet_entry_marked(self):
        res = self._detect()
        row = [d for d in res["devices"] if d["ip"] == "172.20.1.7"][0]
        self.assertEqual(row["segment"], "异网段")

    def test_local_entry_marked(self):
        res = self._detect()
        row = [d for d in res["devices"] if d["ip"] == "192.168.1.10"][0]
        self.assertEqual(row["segment"], "同网段")
        self.assertEqual(row["interface"], "以太网")

    def test_no_fault_for_other_subnet(self):
        """异网段不是故障 —— 不进 issues。"""
        res = self._detect()
        texts = [i.get("message", "") for i in res.get("issues") or []
                 if isinstance(i, dict)]
        self.assertFalse([t for t in texts if "异网段" in t])

    def test_peer_present_without_gateway_mac(self):
        """网关 MAC 两处都取不到时写「未取到」, 不编造厂商。"""
        arp = ("  192.168.1.10           00-11-22-33-44-55     dynamic\n")
        nets = [{"ip": "192.168.1.10", "prefix": 24,
                 "network": ipaddress.IPv4Network("192.168.1.0/24"),
                 "alias": "以太网"}]
        with mock.patch.object(np, "run_cmd", return_value=(0, arp, "")), \
                mock.patch.object(np, "get_local_ip",
                                  return_value="192.168.1.10"), \
                mock.patch.object(np, "get_default_gateway",
                                  return_value="192.168.1.1"), \
                mock.patch.object(np, "_get_local_subnet", return_value=None), \
                mock.patch.object(np, "_local_ipv4_networks",
                                  return_value=nets), \
                mock.patch.object(np, "_gateway_mac_via_neighbor",
                                  return_value=""), \
                mock.patch.object(np, "_l2_sniff_window", return_value=0), \
                mock.patch.object(np, "_oui_vendor_online", return_value=""):
            res = np.LANDeviceScanner().detect()
        peer = res.get("peer") or {}
        self.assertEqual(peer.get("mac"), "")
        self.assertEqual(peer.get("vendor"), "")
        self.assertIn("未取到网关 MAC", peer["evidence"])

    def test_peer_vendor_from_gateway_mac(self):
        """网关 MAC 走权威字段, 厂商由同一张 OUI 表出 (verify 1.2)。"""
        with mock.patch.object(np.os, "name", "nt"), \
                mock.patch.object(np, "run_cmd",
                                  return_value=(0, self.ARP, "")), \
                mock.patch.object(np, "get_local_ip",
                                  return_value="192.168.1.10"), \
                mock.patch.object(np, "get_default_gateway",
                                  return_value="192.168.1.1"), \
                mock.patch.object(np, "_get_local_subnet", return_value=None), \
                mock.patch.object(np, "_local_ipv4_networks",
                                  return_value=[]), \
                mock.patch.object(np, "_gateway_mac_via_neighbor",
                                  return_value="dc:21:32:11:22:33"), \
                mock.patch.object(np, "_l2_sniff_window", return_value=0), \
                mock.patch.object(np, "_oui_vendor_online", return_value=""):
            res = np.LANDeviceScanner().detect()
        peer = res.get("peer") or {}
        self.assertEqual(peer.get("mac"), "dc:21:32:11:22:33")
        self.assertEqual(peer.get("vendor"), np._oui_vendor("dc:21:32:11:22:33"))


# ─────────────────── 场景 5 · 层 3 默认关闭 ───────────────────

class TestPeerGeo(unittest.TestCase):
    """verify 场景 5.1–5.4: 公网归属默认关闭, 私有地址一律不发。"""

    def test_disabled_by_default(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("NP_PEER_GEO", None)
            self.assertFalse(np._peer_geo_enabled())
            with mock.patch.object(np, "get_ip_geo") as g:
                self.assertIsNone(np._peer_geo_lookup("8.8.8.8"))
                g.assert_not_called()

    def test_private_addresses_never_sent(self):
        with mock.patch.dict(os.environ, {"NP_PEER_GEO": "1"}), \
                mock.patch.object(np, "get_ip_geo") as g:
            for ip in ("192.168.1.1", "10.0.0.1", "172.16.0.1",
                       "169.254.1.1", "127.0.0.1", "224.0.0.1"):
                self.assertIsNone(np._peer_geo_lookup(ip))
            g.assert_not_called()

    def test_cgnat_range_is_not_public(self):
        """回归 (v1.27.0 独立审查应修 5): 100.64.0.0/10 是运营商 CGNAT 段,
        `is_private` 在 Python 3.13 里**不**包含它 —— 只判 is_private 会把
        CGNAT 地址当公网发出去。"""
        for ip in ("100.64.0.1", "100.127.255.254"):
            self.assertFalse(np._is_public_ipv4(ip))
        self.assertTrue(np._is_public_ipv4("8.8.8.8"))
        self.assertFalse(np._is_public_ipv4("192.0.2.1"))   # TEST-NET-1
        self.assertFalse(np._is_public_ipv4("198.18.0.1"))  # 基准测试段

    def test_cgnat_not_sent_even_when_enabled(self):
        with mock.patch.dict(os.environ, {"NP_PEER_GEO": "1"}), \
                mock.patch.object(np, "get_ip_geo") as g:
            self.assertIsNone(np._peer_geo_lookup("100.64.0.1"))
            g.assert_not_called()

    def test_public_address_sent_when_enabled(self):
        with mock.patch.dict(os.environ, {"NP_PEER_GEO": "1"}), \
                mock.patch.object(np, "get_ip_geo",
                                  return_value={"country": "美国"}) as g:
            np._peer_geo_lookup("8.8.8.8")
            g.assert_called_once_with("8.8.8.8")

    def test_offline_wins(self):
        with mock.patch.dict(os.environ, {"NP_PEER_GEO": "1"}), \
                mock.patch.object(np, "NETWORK_CONFIG", {"offline": True}), \
                mock.patch.object(np, "get_ip_geo") as g:
            self.assertIsNone(np._peer_geo_lookup("8.8.8.8"))
            g.assert_not_called()

    def test_disclosure_text(self):
        txt = np._peer_geo_disclosure(2)
        self.assertIn("2 个公网 IP", txt)
        self.assertIn("ipwho.is", txt)
        self.assertEqual(np._peer_geo_disclosure(0), "")


# ─────────────────── 场景 6 · 报告呈现 ───────────────────

def _neighbor(**kw):
    rec = {k: "" for k in np._NEIGHBOR_FIELDS}
    rec.update({"kind": "lldp", "mac": "aa:bb:cc:dd:ee:01", "vendor": "H3C",
                "device_type": "switch", "model": "S5720",
                "system_name": "SW1", "port_id": "Gi1",
                "mgmt_ip": "10.9.9.9", "mgmt_same_subnet": False,
                "evidence": "LLDP 自报"})
    rec.update(kw)
    return rec


class TestReportPresentation(unittest.TestCase):
    """verify 场景 6.1–6.7。"""

    def test_access_device_metric_row(self):
        res = {"devices": [], "device_count": 0,
               "neighbors": [_neighbor(), _neighbor(mac="aa:bb:cc:dd:ee:02",
                                                    model="")]}
        rows = [m for m in np._metrics_lan(res) if m[0] == "接入设备"]
        self.assertEqual(len(rows), 1, "接入设备指标只能有一条")
        self.assertEqual(rows[0][1], "2 个（型号识别 1 个）")

    def test_no_metric_row_when_nothing_captured(self):
        """「未捕获到」≠「没有」 —— 没有邻居时不显示这条指标。"""
        res = {"devices": [], "device_count": 0, "neighbors": []}
        rows = [m for m in np._metrics_lan(res) if m[0] == "接入设备"]
        self.assertEqual(rows, [])

    def test_metric_row_does_not_list_devices(self):
        res = {"devices": [], "device_count": 0,
               "neighbors": [_neighbor(system_name="SECRET-SW")]}
        rows = [m for m in np._metrics_lan(res) if m[0] == "接入设备"]
        self.assertNotIn("SECRET-SW", rows[0][1],
                         "指标行只给数字, 明细进技术附录")

    def test_neighbors_table_uses_header_map(self):
        html = np._render_lan_neighbors_table([_neighbor()])
        self.assertIn("设备类型", html)
        self.assertIn("管理地址", html)
        self.assertIn("否", html)          # mgmt_same_subnet=False → 否
        self.assertNotIn("False", html)

    def test_self_reported_text_escaped(self):
        hostile = '"><script>alert(1)</script>'
        html = np._render_lan_neighbors_table(
            [_neighbor(model=hostile, system_name=hostile)])
        self.assertNotIn("<script>", html)
        self.assertNotIn('"><script', html)
        self.assertIn("&lt;script&gt;", html)

    def test_loopback_peer_row_uses_scope_label(self):
        res = {"mbps": 300.0, "scope_label": "默认网关（路由器，H3C）",
               "peer": {"evidence": "二层通告自报 (lldp)"}}
        rows = [m for m in np._metrics_loopback(res) if m[0] == "对端"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "默认网关（路由器，H3C）")
        self.assertIn("自报", rows[0][3])

    def test_peer_row_title_excludes_self_reported_text(self):
        """指标值含自报型号时, title 属性里不得带它 (spec M4.5)。"""
        res = {"mbps": 300.0, "scope_label": "默认网关（SECRETMODEL，H3C）",
               "peer": {"model": "SECRETMODEL", "system_name": "SECRETSW",
                        "evidence": "二层通告自报 (lldp)"}}
        rows = [m for m in np._metrics_loopback(res) if m[0] == "对端"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]), 5, "对端指标应带 title 覆盖串")
        self.assertNotIn("SECRET", rows[0][4])
        self.assertNotIn("SECRET", rows[0][3], "hint 里也不得有自报文本")

    def test_disclosure_not_in_todo_list(self):
        """spec M4.4: 识别类信息不进待办清单 (需关注条数)。"""
        modules = [{
            "name": "LAN 设备扫描", "status": "完成",
            "issues": np._issues_lan({
                "devices": [{"ip": "192.168.1.10", "mac": "aa:bb:cc:dd:ee:01",
                             "vendor": "H3C"}],
                "device_count": 1,
                "neighbors": [],
                "disclosures": ["采样窗口 30 秒内未捕获到二层通告 "
                                "(不代表没有接入设备; 交换机 LLDP 周期通常 30 秒, "
                                "可调大窗口重试)"],
            }),
        }]
        data = np._todo_issues_data(modules)
        self.assertEqual(data["need_cnt"], 0, "披露不是待办条目")
        self.assertEqual(data["info_cnt"], 1, "披露按信息级可见")

    def test_lan_disclosure_never_says_no_devices(self):
        """spec M2.8 / M5.3: 未捕获到不能写成「无接入设备」。"""
        res = {"devices": [], "device_count": 0, "neighbors": [],
               "disclosures": ["采样窗口 30 秒内未捕获到二层通告 "
                               "(不代表没有接入设备; 交换机 LLDP 周期通常 30 秒, "
                               "可调大窗口重试)"]}
        blob = " ".join(i["text"] for i in np._issues_lan(res))
        self.assertNotIn("无接入设备", blob)


class TestFullReportEscaping(unittest.TestCase):
    """verify 场景 6.5: 自报文本不得泄漏成可执行脚本, 也不得进属性值。"""

    def setUp(self):
        self._saved = np.LAST_RUN

    def tearDown(self):
        np.LAST_RUN = self._saved

    def _run(self, hostile):
        peer = {"ip": "192.168.1.1", "mac": "aa:bb:cc:dd:ee:02",
                "vendor": "H3C", "vendor_role": "enterprise", "model": hostile,
                "device_type": "switch", "system_name": hostile,
                "port_id": "Gi1/0/1", "mgmt_ip": "192.168.1.1",
                "mgmt_same_subnet": True,
                "evidence": "二层通告自报 (lldp)"}
        np.LAST_RUN = {
            "app": "NetPulse", "version": np.APP_VERSION,
            "generated_at": datetime.now(),
            "status": {"lan": "完成", "loopback": "完成"},
            "results": {
                "lan": {
                    "local_ip": "192.168.1.10", "gateway": "192.168.1.1",
                    "subnet": "192.168.1.0/24", "device_count": 0,
                    "devices": [], "neighbors": [_neighbor(model=hostile,
                                                           system_name=hostile)],
                    "peer": peer, "peer_geo": {}, "l2": {}, "issues": [],
                    "disclosures": [], "assessment": "x", "summary": "x",
                },
                "loopback": {
                    "gateway": "192.168.1.1", "gateway_mac": "aa:bb:cc:dd:ee:02",
                    "interface": "以太网", "scope": "unknown",
                    "scope_label": "默认网关（%s，H3C）" % hostile,
                    "peer": peer, "disclosures": [],
                    "mbps": 312.5, "negotiated_mbps": 1000.0, "ratio_pct": 31.3,
                    "at_ceiling": False, "offered_mbps": 900.0,
                    "load_limited": False, "saturated": True,
                    "is_wireless": False, "return_ratio": 0.35, "frames": 89000,
                    "bytes": 124600000, "seconds": 5.0, "duration_s": 5,
                    "issues": [], "timestamp": "", "summary": "x",
                }},
            "keys": ["lan", "loopback"], "duration_ms": 5, "total_modules": 24,
            "system": {"hostname": "PC-01", "local_ip": "192.168.1.10",
                       "gateway": "192.168.1.1", "dns": "223.5.5.5",
                       "public_ip": "1.2.3.4", "geo": "", "asn": ""},
        }
        return np.render_report_html_customer(np.build_report())

    def test_no_script_execution(self):
        hostile = '"><script>alert(1)</script>'
        html = self._run(hostile)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_self_reported_text_not_in_any_attribute(self):
        """spec M4.5: 自报文本 (型号/系统名/端口名) 只进文本节点, 不进属性值。

        回归 (v1.27.0 独立审查应修 4): 指标卡的 title / data-hint 里带过
        peer.evidence, 而 evidence 原文嵌着设备自报的系统名。
        """
        hostile = "SECRETMODEL"
        html = self._run(hostile)
        # 单引号与双引号两种属性写法都要查 (报告里两种都有)
        attrs = re.findall(r"(?:title|data-hint|href|value)='([^']*)'", html)
        attrs += re.findall(r'(?:title|data-hint|href|value)="([^"]*)"', html)
        for a in attrs:
            self.assertNotIn(hostile, a,
                             "自报文本漏进了属性值: %s" % a[:120])

    def test_self_reported_text_visible_as_text(self):
        hostile = "SECRETMODEL"
        html = self._run(hostile)
        self.assertIn(hostile, html, "自报文本应当仍然可见 (文本节点)")


class TestSchemaContract(unittest.TestCase):
    """verify 场景 7.1 / 7.2: 新字段已进 schema, 字段名与实现同源。"""

    SCHEMA_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "schema", "netpulse-result-v1.2.json")

    NEW_LAN_FIELDS = ("neighbors", "peer", "peer_geo", "l2")
    NEW_LOOPBACK_FIELDS = ("peer", "disclosures")

    def _raw(self):
        with open(self.SCHEMA_PATH, encoding="utf-8") as f:
            schema = json.load(f)
        return schema["properties"]["tech"]["properties"]["raw_results"]

    def test_lan_new_fields_declared(self):
        lan = self._raw()["properties"]["lan"]["properties"]
        for f in self.NEW_LAN_FIELDS:
            self.assertIn(f, lan, "lan 新字段未进 schema: %s" % f)

    def test_neighbor_field_set_declared(self):
        nb = (self._raw()["properties"]["lan"]["properties"]["neighbors"]
              ["items"]["properties"])
        for f in np._NEIGHBOR_FIELDS:
            self.assertIn(f, nb, "邻居字段未进 schema: %s" % f)

    def test_loopback_new_fields_declared(self):
        lb = self._raw()["properties"]["loopback"]["properties"]
        for f in self.NEW_LOOPBACK_FIELDS:
            self.assertIn(f, lb, "loopback 新字段未进 schema: %s" % f)

    def test_schema_root_still_forbids_unknown_fields(self):
        with open(self.SCHEMA_PATH, encoding="utf-8") as f:
            schema = json.load(f)
        self.assertIs(schema.get("additionalProperties"), False)


class TestRedaction(unittest.TestCase):
    """verify 场景 7.3: 新字段里的 MAC 与设备系统名在调试包里要打码。"""

    def test_neighbor_fields_are_redacted(self):
        raw = {"neighbors": [_neighbor(system_name="SW-ACCESS-01",
                                       mac="aa:bb:cc:dd:ee:01")],
               "peer": {"mac": "aa:bb:cc:dd:ee:02", "system_name": "GW-01"}}
        out = np._redact_dict(raw)
        nb = out["neighbors"][0]
        self.assertEqual(nb["mac"], "XX:XX:XX:XX:XX:XX")
        self.assertEqual(nb["system_name"], "host-REDACTED")
        self.assertEqual(out["peer"]["mac"], "XX:XX:XX:XX:XX:XX")
        self.assertEqual(out["peer"]["system_name"], "host-REDACTED")


# ═══════════════ 第二轮独立验证返修的回归锁 ═══════════════

def _vlan_eth(dst, src, inner_ethertype, payload, vid=100):
    """带 802.1Q 标签的以太网帧 (标签在 ethertype 之后)。"""
    tag = struct.pack("!H", vid) + inner_ethertype
    return _eth(dst, src, b"\x81\x00", tag + payload)


def _dhcp_payload(src_ip="192.168.1.50", sport=68):
    ip = bytearray(20)
    ip[0] = 0x45                      # version 4, IHL 5
    ip[9] = 17                        # protocol = UDP
    ip[12:16] = bytes(int(x) for x in src_ip.split("."))
    udp = struct.pack("!HHHH", sport, 67, 8, 0)
    return bytes(ip) + udp + b"\x00" * 8


class TestReportSingleSourcePeerLabel(unittest.TestCase):
    """回归 (v1.27.0 第二轮独立验证阻断项): 报告层不得有第二份对端条件表达式。

    原先环回章节硬编码「默认网关类型未知, 可能是家用路由器」, 于是同一页会
    同时出现「默认网关（S5720, Huawei）」与「可能是家用路由器」两句自相矛盾
    的文案 (AGENTS.md: 对端标签只有一个来源)。
    """

    def _section(self, scope_label):
        lb = {"gateway": "192.168.1.1", "gateway_mac": "aa:bb:cc:dd:ee:01",
              "interface": "以太网", "scope": "unknown",
              "scope_label": scope_label,
              "mbps": 300.0, "negotiated_mbps": 1000.0, "ratio_pct": 30.0,
              "at_ceiling": False, "offered_mbps": 900.0,
              "load_limited": False, "saturated": False, "is_wireless": False,
              "return_ratio": 0.3, "frames": 89000, "bytes": 124600000,
              "seconds": 5.0, "duration_s": 5, "issues": [],
              "timestamp": "2026-12-02T10:00:00",
              "summary": "环回 300.0 Mbps (终端→网关, 对端 %s)" % scope_label}
        by_key = {"loopback": {"raw": lb},
                  "speedtest": {"raw": {"download_mbps": 500.0}}}
        return np._loopback_section({}, by_key)

    def test_section_source_has_no_hardcoded_peer_text(self):
        """函数里的**字符串常量**不得含旧文案 —— 注释里解释历史可以留。"""
        tree = ast.parse(inspect.getsource(np._loopback_section))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn("可能是家用路由器", node.value,
                                 "报告层不得自写对端条件表达式")
        src = inspect.getsource(np._loopback_section)
        self.assertIn("scope_label", src,
                      "报告层必须消费 scope_label (唯一来源)")

    def test_section_uses_scope_label(self):
        html = self._section("默认网关（S5720，Huawei）")
        self.assertIn("S5720", html)
        self.assertNotIn("可能是家用路由器", html)

    def test_section_keeps_legacy_text_when_no_evidence(self):
        html = self._section("默认网关 (类型未知, 可能是家用路由器)")
        self.assertIn("可能是家用路由器", html,
                      "完全无厂商证据时旧文案逐字保留")


class TestLanL2VendorSupplement(unittest.TestCase):
    """回归 (v1.27.0 第二轮独立验证应修项 2): 二层邻居的厂商补查不再是死代码。

    原先补查跑在嗅探线程 join 之前, 那时 l2["neighbors"] 还是空表。
    """

    ARP = "  192.168.1.10           00-11-22-33-44-55     dynamic\n"

    def _neighbor(self, mac="aa:bb:cc:11:22:33", mgmt_ip="1.2.3.4"):
        rec = {k: "" for k in np._NEIGHBOR_FIELDS}
        rec.update({"kind": "lldp", "mac": mac, "vendor": "",
                    "device_type": "switch", "mgmt_ip": mgmt_ip,
                    "mgmt_same_subnet": False})
        return rec

    def test_join_precedes_vendor_supplement(self):
        src = inspect.getsource(np.LANDeviceScanner.detect)
        self.assertLess(src.index("l2_thread.join"),
                        src.index("unknown_ouis = {}"),
                        "必须先 join 收二层邻居, 再做厂商补查")

    def _detect(self, neighbors, geo=False, geo_calls=None):
        nets = [{"ip": "192.168.1.10", "prefix": 24,
                 "network": ipaddress.IPv4Network("192.168.1.0/24"),
                 "alias": "以太网"}]
        sniff = {"ok": True, "frames": 3, "neighbors": neighbors,
                 "window_s": 1}
        with mock.patch.object(np.os, "name", "nt"), \
                mock.patch.object(np, "run_cmd",
                                  return_value=(0, self.ARP, "")), \
                mock.patch.object(np, "get_local_ip",
                                  return_value="192.168.1.10"), \
                mock.patch.object(np, "get_default_gateway",
                                  return_value="192.168.1.1"), \
                mock.patch.object(np, "_get_local_subnet", return_value=None), \
                mock.patch.object(np, "_local_ipv4_networks",
                                  return_value=nets), \
                mock.patch.object(np, "_gateway_mac_via_neighbor",
                                  return_value=""), \
                mock.patch.object(np, "_l2_sniff_window", return_value=1), \
                mock.patch.object(np, "_l2_available", return_value=(True, "")), \
                mock.patch.object(np, "_loopback_route_info",
                                  return_value={"desc": "以太网", "mac": ""}), \
                mock.patch.object(np, "_loopback_find_device",
                                  return_value="eth0"), \
                mock.patch.object(np, "_l2_collect", return_value=sniff), \
                mock.patch.object(np, "_oui_vendor_online",
                                  return_value="TESTVENDOR"):
            ctx = mock.patch.object(np, "_peer_geo_enabled",
                                    return_value=geo)
            with ctx:
                if geo_calls is not None:
                    with mock.patch.object(np, "_peer_geo_lookup",
                                           side_effect=geo_calls):
                        return np.LANDeviceScanner().detect()
                return np.LANDeviceScanner().detect()

    def test_l2_neighbor_vendor_filled(self):
        res = self._detect([self._neighbor()])
        self.assertEqual(res["neighbors"][0]["vendor"], "TESTVENDOR",
                         "二层邻居的厂商补查必须真的触发")

    def test_peer_geo_counts_unique_ips(self):
        """同一管理地址出现两次 → 只查一次, 披露的 IP 个数不虚报。"""
        calls = []

        def _lookup(ip):
            calls.append(ip)
            return {"country": "中国", "region": "", "city": "", "isp": "ISP"}

        res = self._detect([self._neighbor(mac="aa:bb:cc:11:22:33",
                                            mgmt_ip="1.2.3.4"),
                            self._neighbor(mac="aa:bb:cc:11:22:34",
                                            mgmt_ip="1.2.3.4")],
                           geo=True, geo_calls=_lookup)
        self.assertEqual(len(calls), 1, "同一 IP 只应查一次")
        disc = " ".join(res.get("disclosures") or [])
        self.assertIn("1 个公网 IP", disc)


class TestOnlineOuiHonesty(unittest.TestCase):
    """回归 (v1.27.0 第二轮独立验证应修项 3): 不得写未经核实的断言。

    原先只看「本轮是否发出过补查请求」, 前缀命中缓存时不发请求, 却被写成
    「未启用在线补查」—— 实际是「查过但未收录」。
    """

    SRC_PATH = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "netpulse.py")

    @classmethod
    def _string_constants(cls):
        # 只解析 probe_loopback_v2 这个函数 (整文件 3 万多行, 解析一遍要好几秒)。
        if getattr(cls, "_consts", None) is None:
            tree = ast.parse(inspect.getsource(np.probe_loopback_v2))
            cls._consts = [n.value for n in ast.walk(tree)
                           if isinstance(n, ast.Constant)
                           and isinstance(n.value, str)]
        return cls._consts

    def test_no_unverified_claim_in_code(self):
        for s in self._string_constants():
            self.assertNotIn("未启用在线补查", s,
                             "不得把「本轮没发请求」写成「未启用在线补查」")

    def test_distinguishes_disabled_from_not_listed(self):
        blob = "\n".join(self._string_constants())
        self.assertIn("在线补查已关闭", blob)
        self.assertIn("在线补查也未返回", blob)


class TestVlanAwareBroadcastFrames(unittest.TestCase):
    """回归 (v1.27.0 第二轮独立验证建议项 4): ARP/DHCP 也要剥 VLAN 标签。"""

    def test_vlan_arp_frame(self):
        sha = _mac_bytes("aa:bb:cc:dd:ee:03")
        spa = bytes(int(x) for x in "192.168.1.20".split("."))
        arp = struct.pack("!HHBBH6s4s6s4s", 1, 0x0800, 6, 4, 1,
                          sha, spa, b"\x00" * 6, spa)
        frame = _vlan_eth("ff:ff:ff:ff:ff:ff", "aa:bb:cc:dd:ee:03",
                          b"\x08\x06", arp)
        rec = np._parse_arp_frame(frame)
        self.assertIsNotNone(rec, "带 VLAN 标签的 ARP 帧不能漏采")
        self.assertEqual(rec["ip"], "192.168.1.20")
        self.assertEqual(rec["mac"], "aa:bb:cc:dd:ee:03")

    def test_vlan_dhcp_frame(self):
        frame = _vlan_eth("ff:ff:ff:ff:ff:ff", "aa:bb:cc:dd:ee:04",
                          b"\x08\x00", _dhcp_payload("192.168.1.50"))
        rec = np._parse_dhcp_frame(frame)
        self.assertIsNotNone(rec, "带 VLAN 标签的 DHCP 帧不能漏采")
        self.assertEqual(rec["ip"], "192.168.1.50")
        self.assertEqual(rec["mac"], "aa:bb:cc:dd:ee:04")

    def test_non_arp_frame_returns_none(self):
        self.assertIsNone(np._parse_arp_frame(_lldp_frame("SW1")))


class TestL2SniffLoop(unittest.TestCase):
    """抓包主循环 (`_l2_sniff`) 的自动化覆盖。

    此前所有用例都 mock 到 `_l2_collect` 为止, 抓包循环 (打开网卡 / 设 BPF /
    读帧 / 到窗口截止) 没有任何用例 —— 那是层 2 的心脏, 必须自己走一遍。
    """

    class _FakeDll:
        def __init__(self):
            self.closed = []

        def pcap_close(self, handle):
            self.closed.append(handle)

    class _FakeClock:
        """按预设序列返回时间: 让窗口在两轮内到期 (用例不真等)。"""

        def __init__(self, seq):
            self.seq = list(seq)
            self.i = 0

        def __call__(self):
            v = self.seq[min(self.i, len(self.seq) - 1)]
            self.i += 1
            return v

    def _run(self, frames, filter_ok=True, open_ok=True):
        dll = self._FakeDll()
        with mock.patch.object(np, "_pcap_open",
                               return_value=(("H", "") if open_ok else (None, "打不开"))), \
                mock.patch.object(np, "_npcap_dll", return_value=dll), \
                mock.patch.object(np, "_pcap_set_filter",
                                  return_value=filter_ok), \
                mock.patch.object(np, "_pcap_read", side_effect=frames), \
                mock.patch.object(np.time, "time",
                                  self._FakeClock([0, 0, 100])):
            return np._l2_sniff("eth0", 1), dll

    def test_frames_are_parsed_into_neighbors(self):
        res, dll = self._run([_lldp_frame("SW1", "x switch"), b""])
        self.assertTrue(res["ok"])
        self.assertEqual(res["frames"], 1)
        self.assertEqual(len(res["neighbors"]), 1)
        self.assertEqual(res["neighbors"][0]["system_name"], "SW1")
        self.assertEqual(dll.closed, ["H"], "抓包句柄必须关闭")

    def test_open_failure_is_reported(self):
        res, _ = self._run([], open_ok=False)
        self.assertFalse(res["ok"])
        self.assertIn("打不开", res["error"])

    def test_filter_failure_is_reported(self):
        res, _ = self._run([], filter_ok=False)
        self.assertFalse(res["ok"])
        self.assertIn("过滤器", res["error"])


class TestVendorShortForm(unittest.TestCase):
    """回归 (v1.27.0 第二轮独立验证建议项 6): 厂商串不套两层括号。"""

    def test_strips_full_width_parenthetical(self):
        self.assertEqual(np._vendor_short("HUAWEI TECHNOLOGIES CO.,LTD（华为）"),
                         "HUAWEI TECHNOLOGIES CO.,LTD")

    def test_strips_half_width_parenthetical(self):
        self.assertEqual(np._vendor_short("Acme (China)"), "Acme")

    def test_keeps_plain_vendor(self):
        self.assertEqual(np._vendor_short("H3C"), "H3C")
        self.assertEqual(np._vendor_short(""), "")

    def test_label_has_no_nested_parenthesis(self):
        lab = np._loopback_peer_label(
            "unknown", {"vendor": "HUAWEI TECHNOLOGIES CO.,LTD（华为）"})
        self.assertIn("厂商倾向企业级", lab)
        self.assertNotIn("（华为）", lab)


class TestLoopbackDisclosurePlacement(unittest.TestCase):
    """环回模块的隐私披露: 不进发现项/待办, 但客户报告里要看得见。

    披露若进发现项 → 进待办清单 → 等于给客户多列一条「要处理的事」,
    违反 spec M4.4「待办清单不新增条目」; 但披露本身不能丢。
    """

    RES = {"issues": [{"severity": "信息",
                       "message": "环回测速只施加了 120 Mbps",
                       "detail": "", "action": "调大 --loopback-duration 重测"}],
           "disclosures": ["网关厂商经 mac.bmcx.com 在线补查 (只发网关 MAC 地址)"]}

    def test_disclosure_is_not_a_finding_row(self):
        rows = np._issues_loopback(self.RES)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], "环回测速只施加了 120 Mbps")
        self.assertNotIn("mac.bmcx.com", " ".join(r["text"] for r in rows))

    def test_disclosure_not_in_todo(self):
        pres = np._present_module("loopback", self.RES, "完成")
        todo = np._todo_issues_data([pres])
        self.assertEqual(len(todo["all_issues"]), 1)
        self.assertEqual(todo["need_cnt"], 0)

    def test_disclosure_visible_in_loopback_section(self):
        html = np._loopback_section({}, {"loopback": {"raw": self.RES}})
        self.assertIn("mac.bmcx.com", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
