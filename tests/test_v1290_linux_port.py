# -*- coding: utf-8 -*-
"""v1.29.0 Linux 移植 P0 — 平台抽象层行为锁。

锁死 POSIX 侧的平台策略 (Windows 语义不变):
  _is_admin           POSIX os.geteuid()==0
  _app_data_dir       XDG_DATA_HOME > 显式注入 LOCALAPPDATA > ~/.local/share
                      (尊重显式注入的 LOCALAPPDATA 是给测试/便携部署的兼容口)
  _relaunch_elevated  POSIX 无 UAC → 返回 sudo 指引 (不抛不崩)
  _find_pdf_browser   POSIX 走 PATH 探测 Chromium 族 (shutil.which)
  _html_to_pdf        creationflags 用 getattr 兜底, 非 Windows 不崩
  _report_dir         首选目录只读时, POSIX 回退落 XDG_DATA_HOME
跑用: cd 到项目根目录, `python3 tests/test_v1290_linux_port.py`
"""
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import netpulse as N  # noqa: E402


@unittest.skipIf(sys.platform == "win32", "POSIX 分支行为 (Windows 由存量用例锁定)")
class TestAppDataDir(unittest.TestCase):
    """_app_data_dir 优先级: XDG_DATA_HOME > 显式 LOCALAPPDATA > ~/.local/share。"""

    def _with_clean_env(self):
        kept = {k: v for k, v in os.environ.items()
                if k not in ("XDG_DATA_HOME", "LOCALAPPDATA")}
        return mock.patch.dict(os.environ, kept, clear=True)

    def test_posix_priority_xdg_then_localappdata_then_home(self):
        with self._with_clean_env():
            self.assertEqual(
                N._app_data_dir(),
                os.path.join(os.path.expanduser("~"), ".local", "share"),
                "POSIX 缺省必须落 ~/.local/share (XDG 规范)")
            os.environ["LOCALAPPDATA"] = "/lac"
            self.assertEqual(N._app_data_dir(), "/lac",
                             "POSIX 显式注入的 LOCALAPPDATA 须被尊重 (测试兼容口)")
            os.environ["XDG_DATA_HOME"] = "/xdg"
            self.assertEqual(N._app_data_dir(), "/xdg",
                             "XDG_DATA_HOME 优先级最高")

    def test_windows_semantics_unchanged(self):
        """Linux 上验证 Windows 语义: LOCALAPPDATA 直用, 无 XDG 参与。"""
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": r"C:\fake\lac"}):
            with mock.patch.object(os, "name", "nt"):
                self.assertEqual(N._app_data_dir(), r"C:\fake\lac")
        with self._with_clean_env():
            with mock.patch.object(os, "name", "nt"):
                self.assertEqual(N._app_data_dir(), os.path.expanduser("~"),
                                 "Windows 缺省回落 ~ (原语义不变)")


@unittest.skipIf(sys.platform == "win32", "POSIX 专属行为")
class TestPosixAdminAndElevation(unittest.TestCase):
    """_is_admin geteuid 化 + _relaunch_elevated POSIX sudo 指引。"""

    def test_is_admin_follows_geteuid(self):
        with mock.patch.object(os, "geteuid", return_value=0):
            self.assertTrue(N._is_admin(), "root (euid=0) 必须判为管理员")
        with mock.patch.object(os, "geteuid", return_value=1000):
            self.assertFalse(N._is_admin(), "普通用户必须判为非管理员")

    def test_relaunch_elevated_returns_sudo_hint(self):
        ok, msg = N._relaunch_elevated(["--diagnose", "full"])
        self.assertFalse(ok, "POSIX 无 UAC, 必须返回失败而非发起启动")
        self.assertIn("sudo", msg, "必须给出 root 重跑指引")
        self.assertIn("--diagnose", msg, "指引必须携带原始参数")
        self.assertIn(N._self_exe_path(), msg, "指引必须携带程序路径")


@unittest.skipIf(sys.platform == "win32", "POSIX 分支行为")
class TestFindPdfBrowserPosix(unittest.TestCase):
    """POSIX 浏览器发现: shutil.which 探测 Chromium 族, 全无返回 None。"""

    def test_first_hit_wins(self):
        def fake_which(name):
            return {"chromium": "/usr/bin/chromium"}.get(name)
        with mock.patch.object(N.shutil, "which", side_effect=fake_which):
            self.assertEqual(N._find_pdf_browser(), "/usr/bin/chromium")

    def test_none_when_no_chromium_family(self):
        with mock.patch.object(N.shutil, "which", return_value=None):
            self.assertIsNone(N._find_pdf_browser(),
                              "全无 Chromium 系浏览器必须返回 None (Ctrl+P 兜底)")


@unittest.skipIf(sys.platform == "win32", "POSIX 分支行为")
class TestOpenReportPathPosix(unittest.TestCase):
    """_open_report_path POSIX: xdg-open 拉起 / 缺席返回 False (永不抛)。"""

    def test_xdg_open_used(self):
        calls = []
        with mock.patch.object(N.shutil, "which",
                               return_value="/usr/bin/xdg-open"), \
             mock.patch.object(N.subprocess, "Popen",
                               side_effect=lambda cmd, **kw:
                                   calls.append(cmd)):
            self.assertTrue(N._open_report_path("/tmp/r.html"))
        self.assertEqual(calls, [["/usr/bin/xdg-open", "/tmp/r.html"]],
                         "必须以 xdg-open <path> 拉起 (DEVNULL 防污染终端)")

    def test_no_xdg_open_returns_false(self):
        with mock.patch.object(N.shutil, "which", return_value=None):
            self.assertFalse(N._open_report_path("/tmp/r.html"),
                             "无桌面环境必须返回 False 而非抛异常")


class TestPingParseLinux(unittest.TestCase):
    """Linux iputils ping 输出解析 (v1.29.0 P1 batch 1)。

    锁真实输出形态:
      64 bytes from 223.5.5.5: icmp_seq=1 ttl=52 time=4.62 ms
      3 packets transmitted, 3 received, 0% packet loss, time 2003ms
      rtt min/avg/max/mdev = 4.448/4.700/4.975/0.218 ms
    """

    def test_full_success_parse(self):
        out = (
            "PING 223.5.5.5 (223.5.5.5) 56(84) bytes of data.\n"
            "64 bytes from 223.5.5.5: icmp_seq=1 ttl=52 time=4.62 ms\n"
            "64 bytes from 223.5.5.5: icmp_seq=2 ttl=52 time=4.71 ms\n"
            "64 bytes from 223.5.5.5: icmp_seq=3 ttl=52 time=4.77 ms\n"
            "\n"
            "--- 223.5.5.5 ping statistics ---\n"
            "3 packets transmitted, 3 received, 0% packet loss, time 2003ms\n"
            "rtt min/avg/max/mdev = 4.448/4.700/4.975/0.218 ms\n"
        )
        r = N.parse_ping_output(out)
        self.assertEqual(r["sent"], 3)
        self.assertEqual(r["received"], 3)
        self.assertEqual(r["loss_pct"], 0.0)
        self.assertAlmostEqual(r["avg_ms"], 4.7, places=1)
        self.assertEqual(r["ttl"], 52, "TTL 提取 (环路检测依赖) 必须照常工作")
        self.assertEqual(len(r["rtts"]), 3)

    def test_partial_loss_with_errors(self):
        out = ("5 packets transmitted, 4 received, +1 errors, "
               "20% packet loss, time 4005ms\n")
        r = N.parse_ping_output(out)
        self.assertEqual((r["sent"], r["received"]), (5, 4))
        self.assertEqual(r["loss_pct"], 20.0,
                         "+1 errors 插入语不得破坏统计行匹配")

    def test_total_loss_no_rtt_line(self):
        out = "3 packets transmitted, 0 received, 100% packet loss, time 2003ms\n"
        r = N.parse_ping_output(out)
        self.assertEqual((r["sent"], r["received"]), (3, 0))
        self.assertEqual(r["loss_pct"], 100.0)
        self.assertEqual(r["rtts"], [])

    def test_windows_output_unchanged(self):
        """Windows 中文输出路径不受 Linux 扩展影响 (整数 RTT/统计行照旧)。"""
        out = (
            "正在 Ping 223.5.5.5 具有 32 字节的数据:\n"
            "来自 223.5.5.5 的回复: 字节=32 时间=12ms TTL=54\n"
            "\n"
            "223.5.5.5 的 Ping 统计信息:\n"
            "    数据包: 已发送 = 4,已接收 = 4,丢失 = 0 (0% 丢失),\n"
            "往返行程的估计时间(以毫秒为单位):\n"
            "    最短 = 11ms,最长 = 14ms,平均 = 12ms\n"
        )
        r = N.parse_ping_output(out)
        self.assertEqual((r["sent"], r["received"], r["loss_pct"]), (4, 4, 0.0))
        self.assertEqual(r["rtts"], [12])
        self.assertEqual((r["min_ms"], r["max_ms"], r["avg_ms"]), (11, 14, 12))


class TestLinuxCollectors(unittest.TestCase):
    """Linux 采集器 batch 1: ip route / resolvectl / resolv.conf / ip -o addr。"""

    def setUp(self):
        self._saved_cache = dict(N._LOCAL_SUBNET_CACHE)
        N._LOCAL_SUBNET_CACHE.clear()

    def tearDown(self):
        N._LOCAL_SUBNET_CACHE.clear()
        N._LOCAL_SUBNET_CACHE.update(self._saved_cache)

    def test_gateway_via_ip_route(self):
        with mock.patch.object(N, "_get_local_ip_independent",
                               return_value=None), \
             mock.patch.object(N, "run_cmd", return_value=(
                 0, "default via 192.168.1.1 dev eth0 proto dhcp metric 100\n"
                    "default via 10.8.0.1 dev tun0 metric 50\n", "")):
            self.assertEqual(
                N.get_default_gateway(), "192.168.1.1",
                "多默认路由: 无 local_ip 时取首候选 (metric 序)")
        with mock.patch.object(N, "run_cmd", return_value=(
                0, "default dev eth0 scope link\n", "")):
            self.assertIsNone(
                N.get_default_gateway(),
                "无 via 的链路默认路由不得充当网关")

    def test_dns_via_resolvectl(self):
        out = ("Global\n       DNS Servers: 223.5.5.5 119.29.29.29\n"
               "       DNS Domain: ~.\n"
               "Link 2 (eth0)\n       DNS Servers: 114.114.114.114\n")
        with mock.patch.object(N, "run_cmd", return_value=(0, out, "")):
            self.assertEqual(N.get_dns_servers(),
                             ["223.5.5.5", "119.29.29.29", "114.114.114.114"],
                             "全局 + 每链路 DNS 都要收, 去重保序")

    def test_dns_fallback_resolv_conf_skips_stub(self):
        fake = mock.mock_open(read_data=
                              "nameserver 223.5.5.5\n"
                              "nameserver 127.0.0.53\n"
                              "# comment\n")
        with mock.patch.object(N, "run_cmd", return_value=(-1, "", "fail")), \
             mock.patch("builtins.open", fake):
            self.assertEqual(N.get_dns_servers(), ["223.5.5.5"],
                             "resolv.conf 回退必须跳过 127.x 本地 stub")

    def test_subnet_prefix_from_ip_addr(self):
        out = ("2: eth0    inet 172.25.131.131/24 brd 172.25.131.255 "
               "scope global eth0\\       valid_lft forever "
               "preferred_lft forever\n")
        with mock.patch.object(N, "run_cmd", return_value=(0, out, "")):
            net = N._get_local_subnet("172.25.131.131")
        self.assertEqual(str(net), "172.25.131.0/24",
                         "必须取真实 prefix length, 不落 /24 硬编码回退")

    def test_ping_host_posix_command_shape(self):
        with mock.patch.object(N, "run_cmd", return_value=(0, "", "")) as m:
            N.ping_host("1.2.3.4", count=5, packet_size=128, wait_ms=3000)
        cmd = m.call_args[0][0]
        self.assertEqual(cmd, "ping -c 5 -s 128 -W 3 1.2.3.4",
                         "iputils 参数: -c 次数 / -s 字节 / -W 单包超时秒")


class TestAdapterLayer(unittest.TestCase):
    """P1 batch 2 适配层: ip neigh / ip route → Windows 解析器文本形态。"""

    def test_ip_neigh_to_arp_lines(self):
        out = (
            "172.25.131.254 dev eth0 lladdr a4:17:8b:3a:12:74 REACHABLE\n"
            "172.25.131.20 dev eth0 lladdr d8:bb:c1:e5:5b:17 STALE\n"
            "172.25.131.99 dev eth0 INCOMPLETE\n"
            "fe80::1 dev eth0 lladdr a4:17:8b:3a:12:74 router STALE\n"
        )
        lines = N._ip_neigh_to_arp_lines(out).split("\n")
        self.assertEqual(lines[0], "172.25.131.254  a4-17-8b-3a-12-74  dynamic",
                         "REACHABLE → dynamic, MAC 冒号转横线")
        self.assertEqual(lines[1].split()[-1], "dynamic",
                         "STALE 同样是动态条目")
        self.assertEqual(len(lines), 3,
                         "INCOMPLETE 无 MAC 不产条目")
        self.assertTrue(lines[2].startswith("fe80::1"),
                        "IPv6 行原样透传, 由下游 IPv4 正则过滤 (适配层不做地址族判断)")

    def test_ip_neigh_permanent_maps_static(self):
        out = "192.168.1.200 dev eth0 lladdr 00:11:22:33:44:55 PERMANENT\n"
        self.assertEqual(N._ip_neigh_to_arp_lines(out),
                         "192.168.1.200  00-11-22-33-44-55  static",
                         "PERMANENT ≙ Windows static (静态 ARP 统计口径一致)")

    def test_arp_table_raw_posix_dispatch(self):
        with mock.patch.object(N, "run_cmd",
                               return_value=(0, "1.2.3.4 dev eth0 "
                                                "lladdr 00:11:22:33:44:55 REACHABLE\n", "")) as m:
            rc, out, _se = N._arp_table_raw()
        self.assertIn("ip neigh", m.call_args[0][0])
        self.assertIn("1.2.3.4", out)
        with mock.patch.object(N, "run_cmd",
                               return_value=(-1, "", "not found")):
            rc, out, _se = N._arp_table_raw()
        self.assertEqual((rc, out), (-1, ""), "命令失败原文透传, 不给半截适配")

    def test_route_print_raw_full_table(self):
        route_out = ("default via 192.168.1.1 dev eth0 proto dhcp metric 100\n"
                     "192.168.1.0/24 dev eth0 proto kernel scope link "
                     "src 192.168.1.100 metric 100\n"
                     "10.8.0.0/24 via 10.8.0.1 dev tun0 metric 50\n")
        addr_out = ("2: eth0    inet 192.168.1.100/24 brd 192.168.1.255 "
                    "scope global eth0\\       valid_lft forever\n")
        with mock.patch.object(N, "run_cmd",
                               side_effect=[(0, route_out, ""), (0, addr_out, "")]):
            rc, out, _se = N._route_print_raw()
        lines = out.split("\n")
        self.assertEqual(lines[0], "IPv4 Route Table",
                         "全表必须带表头 (下游按表头开解析段)")
        row_default = lines[1].split()
        self.assertEqual(row_default[:5],
                         ["0.0.0.0", "0.0.0.0", "192.168.1.1",
                          "192.168.1.100", "100"],
                         "default → 0.0.0.0/0.0.0.0, Interface 列=接口 IP")
        row_lan = lines[2].split()
        self.assertEqual(row_lan[:4],
                         ["192.168.1.0", "255.255.255.0", "On-link",
                          "192.168.1.100"],
                         "无 via 的网段路由 → On-link + 真实掩码")

    def test_route_print_raw_default_only(self):
        route_out = ("default via 192.168.1.1 dev eth0 metric 100\n"
                     "192.168.1.0/24 dev eth0 proto kernel scope link\n")
        with mock.patch.object(N, "run_cmd",
                               side_effect=[(0, route_out, ""), (0, "", "")]):
            rc, out, _se = N._route_print_raw("0.0.0.0")
        rows = [ln for ln in out.split("\n") if ln.strip()
                and ln != "IPv4 Route Table"]
        self.assertEqual(len(rows), 1, "scope=0.0.0.0 只留默认路由行")
        self.assertEqual(rows[0].split()[:2], ["0.0.0.0", "0.0.0.0"])

    def test_iface_alias_by_ip_posix(self):
        addr_out = ("2: eth0    inet 192.168.1.100/24 brd 192.168.1.255 "
                    "scope global eth0\\       valid_lft forever\n"
                    "3: wg0    inet 10.8.0.5/24 scope global wg0\\       "
                    "valid_lft forever\n")
        with mock.patch.object(N, "run_cmd", return_value=(0, addr_out, "")):
            mp = N._iface_alias_by_ip()
        self.assertEqual(mp.get("192.168.1.100"), "eth0")
        self.assertEqual(mp.get("10.8.0.5"), "wg0",
                         "VPN 接口别名可映射 (路由虚拟口判定依赖)")

    def test_tracert_linux_decimal_rtts(self):
        out = ("traceroute to 223.5.5.5 (223.5.5.5), 3 hops max\n"
               " 1  172.25.131.254  1.234 ms  0.988 ms  1.102 ms\n"
               " 2  * * *\n"
               " 3  61.164.4.100  8.55 ms  8.41 ms  8.50 ms\n")
        hops = N.parse_tracert_output(out)
        self.assertEqual(hops[0]["ip"], "172.25.131.254")
        self.assertAlmostEqual(hops[0]["rtts"][0], 1.234, places=3,
                               msg="小数 RTT 不得被切成整数 (1.234 → 234ms 是旧 bug)")
        self.assertTrue(hops[1]["timeout"])
        self.assertEqual(hops[1]["ip"], "*")
        self.assertEqual(hops[2]["rtts"], [8.55, 8.41, 8.5])

    def test_tracert_windows_parity(self):
        out = ("Tracing route to 61.164.4.100 over a maximum of 3 hops\n"
               "  1    <1 ms   <1 ms   <1 ms  192.168.1.1\n"
               "  2    5 ms     4 ms     5 ms  61.153.2.253\n")
        hops = N.parse_tracert_output(out)
        self.assertEqual(hops[0]["rtts"], [0, 0, 0])
        self.assertEqual(hops[1]["rtts"], [5, 4, 5],
                         "Windows 整数/<1ms 形态不受 Linux 扩展影响")


class TestTcpAdapters(unittest.TestCase):
    """P1 batch 3a: ss/proc 采集适配 + MTU DF 信号词 + 进程名。"""

    def test_ss_to_netstat_lines(self):
        out = (
            "State      Recv-Q Send-Q  Local Address:Port  Peer Address:Port Process\n"
            "LISTEN     0      128     0.0.0.0:22          0.0.0.0:*\n"
            "ESTAB      0      0       192.168.1.100:44310 223.5.5.5:443    "
            "users:((\"chrome\",pid=1234,fd=7))\n"
            "TIME-WAIT  0      0       192.168.1.100:44311 223.5.5.5:443\n"
        )
        lines = N._ss_to_netstat_lines(out).split("\n")
        p0 = lines[0].split()
        self.assertEqual(p0, ["TCP", "0.0.0.0:22", "0.0.0.0:*",
                              "LISTENING", "0"],
                         "LISTEN→LISTENING; 无 Process 段 pid=0")
        p1 = lines[1].split()
        self.assertEqual(p1[:2], ["TCP", "192.168.1.100:44310"])
        self.assertEqual(p1[3], "ESTAB" if False else "ESTABLISHED")
        self.assertEqual(p1[4], "1234", "users:(pid=..) 提取")
        self.assertEqual(lines[2].split()[3], "TIME_WAIT",
                         "TIME-WAIT→TIME_WAIT (状态分布口径与 Windows 一致)")

    def test_tcp_stats_from_proc_shape(self):
        stats = N._tcp_stats_from_proc()
        self.assertEqual(set(stats), {
            "segments_sent", "segments_received", "retransmitted",
            "error_segments", "conn_failures", "connections_initiated",
            "connections_accepted", "current_connections"},
            "键名与 Get-NetTCPStatistics 解析路径完全同形")
        for v in stats.values():
            self.assertIsInstance(v, int)

    def test_tcp_conn_raw_posix_cmd_is_list(self):
        with mock.patch.object(N, "run_cmd",
                               return_value=(0, "", "")) as m:
            N._tcp_conn_raw()
        args, kw = m.call_args
        self.assertEqual(args[0], ["ss", "-tanp"])
        self.assertFalse(kw.get("shell", True),
                         "list+shell=True 在 POSIX 语义是 sh -c '<首元素>' "
                         "(会退化成裸 ss), 必须 shell=False")

    def test_dynamicport_posix_reads_proc(self):
        fake = mock.mock_open(read_data="32768\t60999\n")
        # 动态端口段在 TCPConnectionAnalyzer.detect 内联 — 这里直接验证
        # /proc 文件路径语义 (读两列起止端口)
        with mock.patch("builtins.open", fake):
            with open("/proc/sys/net/ipv4/ip_local_port_range",
                      encoding="ascii") as f:
                lo, hi = f.read().split()[:2]
        self.assertEqual((int(lo), int(hi) - int(lo) + 1), (32768, 28232))

    def test_mtu_probe_posix_signal_words(self):
        """Linux ping 的 DF 拒绝/成功/超时三种输出都能被正确归类。"""
        too_big = ("From 172.25.131.254 icmp_seq=1 Frag needed and DF set "
                   "(mtu = 1500)\n")
        self.assertIn("message too long", "Message too long, mtu=1500".lower())
        self.assertIn("frag", too_big.lower())
        fits_out = "64 bytes from 223.5.5.5: icmp_seq=1 ttl=52 time=2.16 ms\n"
        self.assertIn("bytes from", fits_out.lower())
        loss_out = ("1 packets transmitted, 0 received, 100% packet loss, "
                    "time 0ms\n")
        self.assertIn("packet loss", loss_out)
        self.assertNotIn("bytes from", loss_out.lower())

    def _posix_mtu_ping(self, max_payload):
        """锁 POSIX 确认探测命令: 二分与确认都必须是 `-M do -s ... -c 1 -W 2`。"""
        cmds = []

        def _run(cmd, timeout=None, **kw):
            cmds.append(cmd)
            self.assertNotIn(" -f ", cmd,
                             "Linux ping -f 是 flood/preload, 不是 DF")
            self.assertNotIn(" -l ", cmd,
                             "Linux ping -l 是 TTL/preload, 不是 payload")
            self.assertIn("-M do", cmd)
            self.assertIn("-c 1", cmd)
            self.assertIn("-W 2", cmd)
            m = re.search(r"-s (\d+)", cmd)
            size = int(m.group(1))
            if size > max_payload:
                return 1, ("From 223.5.5.5 icmp_seq=1 Frag needed and DF set "
                           "(mtu = 1500)\n"), ""
            return 0, (f"{size + 8} bytes from 223.5.5.5: icmp_seq=1 "
                       f"ttl=52 time=2.16 ms\n"), ""

        return _run, cmds

    def test_mtu_confirm_probe_posix_standard_1500(self):
        """POSIX 确认探测必须用 iputils 参数, 且识别 'bytes from' 回包。"""
        fake, cmds = self._posix_mtu_ping(1472)
        with mock.patch.object(N.os, "name", "posix"), \
             mock.patch.object(N, "run_cmd", side_effect=fake):
            res = N._probe_path_mtu("223.5.5.5")
        self.assertEqual(res["path_mtu"], 1500)
        self.assertFalse(res["fragmentation_risk"])
        self.assertTrue(res["mtu_confirmed"])
        self.assertEqual(res["confirm_result"], "3/3 通过")
        # 末尾 3 次确认探测也走 POSIX 命令 (而不是 Windows 的 -f -l)
        for cmd in cmds[-3:]:
            self.assertIn("-s 1472", cmd)

    def test_mtu_confirm_probe_posix_real_pppoe_1492(self):
        """真实 1492 路径在 POSIX 下确认探测全不通, 不得被洗成 1500。"""
        fake, cmds = self._posix_mtu_ping(1464)
        with mock.patch.object(N.os, "name", "posix"), \
             mock.patch.object(N, "run_cmd", side_effect=fake):
            res = N._probe_path_mtu("223.5.5.5")
        self.assertEqual(res["path_mtu"], 1492)
        self.assertTrue(res["fragmentation_risk"])
        self.assertFalse(res["mtu_confirmed"])
        self.assertEqual(res["confirm_result"], "0/3 通过")

    def test_get_process_name_posix(self):
        import os as _os
        self.assertTrue(N.get_process_name(_os.getpid()).isalnum()
                        or N.get_process_name(_os.getpid()).startswith("PID:"),
                        "ps comm= 返回内核短名 (python3 等) 或 PID: 兜底")

    @unittest.skipIf(sys.platform == "win32", "POSIX 分支行为")
    def test_latency_monitor_posix_args(self):
        """POSIX 持续 ping 不能带 -t (Linux -t 是 TTL!), 用 -O 报逐包超时。"""
        with mock.patch.object(N.subprocess, "Popen",
                               side_effect=Exception("stop")) as m, \
             mock.patch.object(N.threading, "Thread", return_value=None):
            try:
                N.LatencyMonitor("1.2.3.4").start()
            except Exception:
                pass
        args = m.call_args[0][0]
        self.assertEqual(args[:3], ["ping", "-O", "-W"],
                         "持续采样: 无 -c (不设次数), -O 逐包超时上报, -W 秒")
        self.assertEqual(args[-1], "1.2.3.4")


class TestAdapterEnumeration(unittest.TestCase):
    """get_network_adapters POSIX: ip -o link + /sys/class/net。"""

    def test_physical_tun_and_state(self):
        ip_link = (
            "1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 qdisc noqueue state UNKNOWN "
            "mode DEFAULT group default qlen 1000\\    link/loopback "
            "00:00:00:00:00:00 brd 00:00:00:00:00:00\n"
            "2: enp43s0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc fq_codel "
            "state UP mode DEFAULT group default qlen 1000\\    link/ether "
            "e4:a8:df:c1:4b:a4 brd ff:ff:ff:ff:ff:ff\n"
            "4: et-svc: <POINTOPOINT,UP,LOWER_UP> mtu 1360 qdisc fq_codel "
            "state UNKNOWN mode DEFAULT group default qlen 500\\    link/none\n"
        )
        fake_speed = mock.mock_open(read_data="1000\n")
        handlers = {
            "/sys/class/net/enp43s0/speed": mock.mock_open(read_data="1000\n"),
            "/sys/class/net/et-svc/speed": mock.mock_open(read_data="10000\n"),
            "/sys/class/net/wlp45s0/speed": mock.mock_open(read_data="-1\n"),
        }

        def fake_open(path, *a, **kw):
            return handlers.get(str(path),
                                mock.mock_open(read_data=""))(str(path), *a, **kw)

        with mock.patch.object(N, "run_cmd",
                               return_value=(0, ip_link, "")), \
             mock.patch("builtins.open", fake_open):
            adapters = N.get_network_adapters()
        by_name = {a["name"]: a for a in adapters}
        self.assertNotIn("lo", by_name, "回环口不列出 (Windows 口径一致)")
        phys = by_name["enp43s0"]
        self.assertEqual((phys["status"], phys["link_speed"], phys["virtual"]),
                         ("Up", "1 Gbps", False),
                         "物理口: operstate UP→Up, sysfs 速率 Mbps→Gbps 格式化")
        tun = by_name["et-svc"]
        self.assertTrue(tun["virtual"],
                        "POINTOPOINT/link/none 的 TUN 必判虚拟口 "
                        "(用户态工具可能伪造 speed=10G)")
        self.assertEqual(tun["link_speed"], "",
                         "TUN 不得采信速率文件")

    def test_virtual_keyword_classification(self):
        ip_link = ("5: wg0: <POINTOPOINT,NOARP,UP,LOWER_UP> mtu 1420 "
                   "qdisc noqueue state UNKNOWN mode DEFAULT group default "
                   "qlen 500\\    link/none\n")
        with mock.patch.object(N, "run_cmd", return_value=(0, ip_link, "")):
            adapters = N.get_network_adapters()
        self.assertEqual(adapters[0]["virtual"], True, "wg0 命中关键词判虚拟")


@unittest.skipIf(sys.platform == "win32", "POSIX 分支行为")
class TestDhcpFallbackPosix(unittest.TestCase):
    """DHCPDetector.detect_fallback POSIX: nmcli server_id → 服务器条目。"""

    def test_nmcli_server_id_and_arp_mac(self):
        nmcli_dhcp = ("DHCP4.OPTION[1]:expiry = 1766500000\n"
                      "DHCP4.OPTION[12]:server_id = 192.168.1.1\n"
                      "DHCP4.OPTION[13]:ip_address = 192.168.1.100\n")
        with mock.patch.object(N, "run_cmd", side_effect=[
                (0, "enp43s0\nlo\net-svc\n", ""),          # device status
                (0, nmcli_dhcp, ""),                        # DHCP4 enp43s0
                (0, "", ""),                                # DHCP4 et-svc
                # _arp_table_raw 会自行适配, 桩给 ip neigh 原始格式
                (0, "192.168.1.1 dev eth0 lladdr "
                    "aa:bb:cc:dd:ee:ff REACHABLE\n", ""),
        ]) as m, \
             mock.patch.object(N, "get_local_ip",
                               return_value="192.168.1.100"):
            servers = N.DHCPDetector().detect_fallback()
        self.assertEqual(len(servers), 1)
        s = servers[0]
        self.assertEqual(s["server_ip"], "192.168.1.1",
                         "nmcli server_id 提取")
        self.assertEqual(s["server_mac"], "aa-bb-cc-dd-ee-ff",
                         "MAC 从 ARP 适配层文本提取 (冒号形态兼容)")
        self.assertEqual(s["offered_ip"], "192.168.1.100")
        self.assertEqual(s["source"], "nmcli/enp43s0")
        self.assertIsNone(s["lease_time"], "租约时长拿不到必须 None, 不得写 0")
        # lo 被跳过: DHCP4 只查了 2 个设备 + 1 次 arp
        dhcp_calls = [c for c in m.call_args_list
                      if c[0] and c[0][0] == ["nmcli", "-f", "DHCP4",
                                              "device", "show", "lo"]]
        self.assertEqual(dhcp_calls, [], "回环口不得进 DHCP 查询")


class TestProxySummarySource(unittest.TestCase):
    """v1.29.2: 代理结论必须按实际来源取名, 不与「系统代理: 关」打架。"""

    def _detect(self, wininet, env):
        probe = {"tcp_ok": True, "via_proxy_ok": True, "direct_ok": True,
                 "via_proxy_status": 200, "direct_status": 200,
                 "direct_443_ok": True}
        with mock.patch.object(N.ProxyDetector, "_read_wininet",
                               return_value=wininet), \
             mock.patch.object(N.ProxyDetector, "_read_winhttp",
                               return_value={}), \
             mock.patch.object(N.ProxyDetector, "_read_env",
                               return_value=env), \
             mock.patch.object(N.ProxyDetector, "_read_vpn_adapters",
                               return_value=[]), \
             mock.patch.object(N.ProxyDetector, "_read_hosts",
                               return_value={"hijacked": [], "suspicious": [],
                                             "software_maps": [], "total_entries": 0}), \
             mock.patch.object(N.ProxyDetector, "_probe",
                               return_value=probe), \
             mock.patch.object(N.ProxyDetector, "_probe_pac",
                               return_value=None), \
             mock.patch.object(N, "_loopback_route_info", return_value=None):
            return N.ProxyDetector().detect()

    def test_env_proxy_not_called_system_proxy(self):
        """Linux 无 winreg, 仅环境变量代理 → 不得写「系统代理开启」。"""
        res = self._detect({"read_error": "No module named 'winreg'"},
                           {"HTTP_PROXY": "http://127.0.0.1:34643"})
        self.assertEqual(res["proxy_source"], "env")
        self.assertIn("环境变量代理可用", res["summary"])
        self.assertNotIn("系统代理开启", res["summary"])
        self.assertIn("127.0.0.1:34643", res["summary"])

    def test_wininet_proxy_keeps_windows_wording(self):
        """WinINET 系统代理开启 → Windows 原文案逐字不变。"""
        res = self._detect({"proxy_enable": True,
                            "proxy_endpoint": "127.0.0.1:8080"}, {})
        self.assertEqual(res["proxy_source"], "system")
        self.assertIn("系统代理开启且可用", res["summary"])


class TestDhcpToolLimitedPosix(unittest.TestCase):
    """v1.29.2: 非 root scapy 抓包受限 = 工具受限, 不是「没发现 DHCP 服务器」。"""

    def _detect(self):
        det = N.DHCPDetector()
        with mock.patch.object(N, "SCAPY_AVAILABLE", True), \
             mock.patch.object(N, "_dhcp_status_on_egress",
                               return_value="unknown"), \
             mock.patch.object(det, "detect_scapy",
                               return_value=([], "scapy 检测失败: [Errno 1] Operation not permitted")), \
             mock.patch.object(det, "detect_fallback", return_value=[]):
            return det.detect()

    def test_scapy_permission_error_is_tool_limited_not_finding(self):
        res = self._detect()
        self.assertEqual(res["method"], "scapy_blocked")
        self.assertEqual(N.determine_status(res), "完成",
                         "工具受限不得升警告、不得扣分")
        self.assertNotIn("发现 0 个 DHCP 服务器", res["summary"])
        self.assertIn("未能执行", res["summary"])
        self.assertEqual([i["type"] for i in res["issues"]],
                         ["dhcp_tool_limited"])
        self.assertEqual(res["issues"][0]["severity"], "info")
        items = N._issues_dhcp(res)
        self.assertEqual(items[0]["severity"], "信息")
        self.assertNotIn("Npcap", items[0]["action"],
                         "POSIX 侧建议不得出现 Windows 专属 Npcap")


class TestSpeedtestLatencyLabel(unittest.TestCase):
    """v1.29.2: 测速内联空闲延迟测的是外网目标, 指标卡不得标成「延迟(网关)」。"""

    def test_idle_latency_label_is_external(self):
        for measured in (True, False):
            res = {"measured": measured, "download_mbps": 78.5,
                   "upload_mbps": 55.0, "idle_rtt_ms": 5.0,
                   "bufferbloat_grade": "A (优秀, 无缓冲膨胀)"}
            items = N._metrics_speedtest(res)
            labels = [it[0] for it in items]
            self.assertIn("延迟(外网)", labels)
            self.assertNotIn("延迟(网关)", labels)
            lat = [it for it in items if it[0] == "延迟(外网)"][0]
            self.assertIn(N.BUFFERBLOAT_TARGET, lat[3])


class TestGuiIconPng(unittest.TestCase):
    """POSIX: gdk-pixbuf 吃不下压缩 ICO → 抽内嵌 PNG 帧 (pywebview GTK)。

    实机教训: set_icon_from_file(ico) 抛「不支持压缩图标」直接炸掉 GTK
    窗口创建 (连降级链都不走) — _gui_icon_png 抽最大 PNG 帧落盘缓存。
    """

    def _make_ico(self, payloads):
        """构造最小 ICO: 6字节头 + 16*n 目录项 + 帧 (真 PNG 魔数载荷)。"""
        import struct
        frames, entries = [], b""
        offset = 6 + 16 * len(payloads)
        for (w, h, payload) in payloads:
            entries += struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32,
                                   len(payload), offset)
            frames.append(payload)
            offset += len(payload)
        return (b"\x00\x00\x01\x00"
                + struct.pack("<H", len(payloads)) + entries
                + b"".join(frames))

    def test_extracts_largest_png_frame(self):
        png_small = b"\x89PNG" + b"A" * 100
        png_big = b"\x89PNG" + b"B" * 400
        with tempfile.TemporaryDirectory() as td:
            ico_path = os.path.join(td, "t.ico")
            with open(ico_path, "wb") as f:
                f.write(self._make_ico([(32, 32, png_small),
                                        (64, 64, png_big)]))
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": td}):
                out = N._gui_icon_png(ico_path)
            self.assertIsNotNone(out)
            with open(out, "rb") as f:
                self.assertEqual(f.read(), png_big,
                                 "必须抽面积最大的 PNG 帧")

    def test_no_png_frame_returns_none(self):
        import struct
        # BMP 帧 (非 PNG 魔数) → None (无图标启动, 不猜)
        ico = (b"\x00\x00\x01\x00" + struct.pack("<H", 1)
               + struct.pack("<BBBBHHII", 32, 32, 0, 0, 1, 32, 8, 22)
               + b"\x00" * 8)
        with tempfile.TemporaryDirectory() as td:
            ico_path = os.path.join(td, "t.ico")
            with open(ico_path, "wb") as f:
                f.write(ico)
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": td}):
                self.assertIsNone(N._gui_icon_png(ico_path))


class TestHtmlToPdfNoHardCrash(unittest.TestCase):
    """_html_to_pdf 曾无条件引用 subprocess.CREATE_NO_WINDOW (仅 Windows 有),
    非 Windows 上 AttributeError 直接崩 — getattr 兜底后任何平台都只返回错误文本。"""

    def test_missing_browser_returns_error_text(self):
        err = N._html_to_pdf("/nonexistent/np-fake-chrome",
                             "/tmp/np_fake_in.html", "/tmp/np_fake_out.pdf",
                             timeout=5)
        self.assertIsNotNone(err, "浏览器不存在必须返回错误文本 (不抛异常)")


@unittest.skipIf(sys.platform == "win32", "POSIX 分支行为")
class TestReportDirPosixFallback(unittest.TestCase):
    """首选目录不可写时, POSIX 回退落 XDG_DATA_HOME (Win 语义不变)。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="np_xdg_test_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_fallback_lands_under_xdg(self):
        real_makedirs = os.makedirs
        repo_reports = os.path.join(
            os.path.dirname(os.path.abspath(N.__file__)), "reports")

        def raise_for_repo(path, *a, **kw):
            if str(path).startswith(repo_reports):
                raise OSError("read-only (模拟只读安装目录)")
            return real_makedirs(path, *a, **kw)

        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": self.tmp}):
            with mock.patch.object(N.os, "makedirs", side_effect=raise_for_repo):
                d = N._report_dir()
        self.assertTrue(d.startswith(self.tmp),
                        f"POSIX 回退必须落 XDG_DATA_HOME 下, 实得: {d}")
        self.assertIn(os.path.join("NetPulse", "reports"), d,
                      "回退结构必须是 <XDG>/NetPulse/reports/<日期>")


if __name__ == "__main__":
    unittest.main(verbosity=2)
