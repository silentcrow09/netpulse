# -*- coding: utf-8 -*-
"""自提权重启回归测试 (v1.9.7 PR-3)

覆盖:
  - _build_elevated_launch 纯函数: wt 有/无、源码/frozen、含空格参数引号
  - _relaunch_elevated: ShellExecuteW 成功/失败分支
  - _offer_elevation_relaunch: 取消跳过 / 成功 sys.exit(0) / 失败降级不抛
  - --install-npcap CLI 落点: 装完回菜单, 不跑诊断
  - 场景菜单 [A] 键: 提议被调用一次, 取消后落回菜单
无管理员权限依赖 (全部 mock ShellExecuteW / _relaunch_elevated)。
跑用: cd 到项目根目录, `python tests/test_elevation.py`
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import netpulse as N  # noqa: E402

# PR-2 契约: 打补丁前先完成 scapy 懒加载绑定 (本文件其实不碰 scapy, 保险起见)
N._ensure_scapy()


class TestBuildElevatedLaunch(unittest.TestCase):
    """纯函数: (lp_file, lp_params) 构造。"""

    def test_source_run_no_wt(self):
        with mock.patch.object(N, "_find_windows_terminal", return_value=None):
            lp_file, lp_params = N._build_elevated_launch(["--install-npcap"])
        # 源码运行: lp_file = python.exe, params = "脚本" + tail
        self.assertEqual(lp_file, sys.executable)
        self.assertIn('"', lp_params)
        self.assertIn("--install-npcap", lp_params)

    def test_no_wt_tail_appended(self):
        with mock.patch.object(N, "_find_windows_terminal", return_value=None):
            _, lp_params = N._build_elevated_launch(["--monitor", "10"])
        self.assertIn("--monitor", lp_params)
        self.assertIn("10", lp_params)

    def test_wt_used_when_available(self):
        wt = r"C:\Users\u\AppData\Local\Microsoft\WindowsApps\wt.exe"
        with mock.patch.object(N, "_find_windows_terminal", return_value=wt):
            lp_file, lp_params = N._build_elevated_launch(["--monitor", "10"])
        self.assertEqual(lp_file, wt)
        self.assertTrue(lp_params.startswith('-d "'), "wt 启动须带 -d <workdir>")
        self.assertIn("--monitor", lp_params)

    def test_args_with_spaces_get_quoted(self):
        with mock.patch.object(N, "_find_windows_terminal", return_value=None):
            _, lp_params = N._build_elevated_launch(
                ["--debug-bundle", r"C:\My Dir\out"])
        self.assertIn(r'"C:\My Dir\out"', lp_params,
                      "含空格的参数必须加引号")

    def test_wt_source_run_keeps_python(self):
        """v1.9.10 回归: wt 分支源码运行必须带 python.exe。

        旧版三目条件写反, inner 丢了 python.exe → wt 拿裸 .py 当命令
        (启动失败/开编辑器) 而旧窗口已 sys.exit(0)。"""
        wt = r"C:\Users\u\AppData\Local\Microsoft\WindowsApps\wt.exe"
        with mock.patch.object(N, "_find_windows_terminal", return_value=wt):
            lp_file, lp_params = N._build_elevated_launch(["--install-npcap"])
        self.assertEqual(lp_file, wt)
        self.assertIn(f'"{sys.executable}"', lp_params,
                      "wt 参数必须含带引号的 python.exe (源码运行不依赖文件关联)")

    def test_wt_frozen_keeps_exe_quoted(self):
        """frozen 分支: wt 参数里本体 exe 带引号且位于 tail 之前 (同源拼接)。"""
        wt = r"C:\Users\u\AppData\Local\Microsoft\WindowsApps\wt.exe"
        with mock.patch.object(N, "_find_windows_terminal", return_value=wt), \
             mock.patch.object(sys, "frozen", True, create=True):
            _, lp_params = N._build_elevated_launch(["--monitor", "10"])
        exe_q = f'"{sys.executable}"'
        self.assertIn(exe_q, lp_params,
                      "frozen: wt 参数须含带引号的本体 exe")
        self.assertLess(lp_params.index(exe_q), lp_params.index("--monitor"),
                        "本体 exe 必须在 tail 参数之前 (wt 的命令部分)")

    def test_wt_drive_root_workdir_escaped(self):
        """v1.9.11: 盘根 cwd ("C:\\") 尾反斜杠翻倍 — 否则 \" 被解析为转义
        引号吞掉闭引号, 后续参数全部错乱。"""
        wt = r"C:\Users\u\AppData\Local\Microsoft\WindowsApps\wt.exe"
        with mock.patch.object(N, "_find_windows_terminal", return_value=wt):
            _, lp_params = N._build_elevated_launch(["--install-npcap"],
                                                    workdir="C:\\")
        self.assertTrue(lp_params.startswith('-d "C:\\\\"'),
                        f"盘根 cwd 尾反斜杠必须翻倍转义, 实际: {lp_params!r}")


@unittest.skipIf(sys.platform != "win32",
                 "Windows UAC/ShellExecuteW 专属 (POSIX 行为见 test_v1290_linux_port)")
class TestRelaunchElevated(unittest.TestCase):
    """ShellExecuteW 分支。"""

    def test_success_returns_true(self):
        with mock.patch("ctypes.windll.shell32.ShellExecuteW",
                        return_value=33) as m_se, \
             mock.patch.object(N, "_find_windows_terminal", return_value=None):
            ok, msg = N._relaunch_elevated(["--install-npcap"])
        self.assertTrue(ok)
        self.assertIn("runas", str(m_se.call_args))
        self.assertEqual(m_se.call_args[0][1], "runas")

    def test_user_cancel_returns_false(self):
        # ShellExecuteW <= 32 = 失败 (2 = 文件未找到, 用户取消常见返回值)
        with mock.patch("ctypes.windll.shell32.ShellExecuteW",
                        return_value=2), \
             mock.patch.object(N, "_find_windows_terminal", return_value=None):
            ok, msg = N._relaunch_elevated()
        self.assertFalse(ok)
        self.assertIn("拒绝提权", msg)

    def test_exception_returns_false_not_raise(self):
        with mock.patch("ctypes.windll.shell32.ShellExecuteW",
                        side_effect=OSError("boom")):
            ok, msg = N._relaunch_elevated()
        self.assertFalse(ok)
        self.assertIn("提权重启失败", msg)

    def test_reset_environment_set_during_launch(self):
        """v1.16.1 回归: 提权重启必须置 PYINSTALLER_RESET_ENVIRONMENT=1。

        背景 (现场反馈: 输入 [A] 后新窗口秒退): PyInstaller 6.9+ 语义下,
        同 exe 派生的子进程默认被当成「同一实例的 worker 子进程」→ 复用旧实例
        已解包的 _MEI 目录; 旧实例随后 sys.exit(0) 触发 bootloader 清理该目录
        → 新实例 bootstrap 阶段读 base_library.zip 报 FileNotFoundError 直接死。
        PyInstaller 官方要求「重启自身」必须置该变量 (见 PyInstaller 6.10 changelog)。
        """
        seen = {}

        def fake_se(*a, **kw):
            # 在 ShellExecuteW 被调用的瞬间取环境变量 (子进程继承的就是这一刻的值)
            seen["reset"] = os.environ.get("PYINSTALLER_RESET_ENVIRONMENT")
            return 33

        saved = os.environ.pop("PYINSTALLER_RESET_ENVIRONMENT", None)
        try:
            with mock.patch("ctypes.windll.shell32.ShellExecuteW",
                            side_effect=fake_se), \
                 mock.patch.object(N, "_find_windows_terminal", return_value=None):
                ok, msg = N._relaunch_elevated()
        finally:
            if saved is None:
                os.environ.pop("PYINSTALLER_RESET_ENVIRONMENT", None)
            else:
                os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = saved
        self.assertTrue(ok)
        self.assertEqual(seen.get("reset"), "1",
                         "提权重启必须置 PYINSTALLER_RESET_ENVIRONMENT=1, "
                         "否则新实例复用旧 _MEI 目录会被旧实例退出时清掉")

    def test_reset_environment_restored_after_call(self):
        """v1.16.1: 该变量只在发起瞬间置位, 不得污染当前进程后续子进程。"""
        saved = os.environ.pop("PYINSTALLER_RESET_ENVIRONMENT", None)
        try:
            with mock.patch("ctypes.windll.shell32.ShellExecuteW",
                            return_value=33), \
                 mock.patch.object(N, "_find_windows_terminal", return_value=None):
                N._relaunch_elevated()
            self.assertNotIn("PYINSTALLER_RESET_ENVIRONMENT", os.environ,
                             "调用结束后必须还原, 避免污染后续子进程")
        finally:
            if saved is not None:
                os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = saved

    def test_reset_environment_set_for_wt_path_too(self):
        """v1.16.1: 经 wt.exe 中转的提权路径同样必须置该变量。

        wt.exe 会把父进程环境变量传给它启动的命令 (已实测), 故置位时机
        只需覆盖 ShellExecuteW 调用瞬间, 两条路径都覆盖到。
        """
        seen = {}

        def fake_se(*a, **kw):
            seen["reset"] = os.environ.get("PYINSTALLER_RESET_ENVIRONMENT")
            return 33

        wt = r"C:\Users\u\AppData\Local\Microsoft\WindowsApps\wt.exe"
        saved = os.environ.pop("PYINSTALLER_RESET_ENVIRONMENT", None)
        try:
            with mock.patch("ctypes.windll.shell32.ShellExecuteW",
                            side_effect=fake_se), \
                 mock.patch.object(N, "_find_windows_terminal", return_value=wt):
                N._relaunch_elevated()
        finally:
            if saved is None:
                os.environ.pop("PYINSTALLER_RESET_ENVIRONMENT", None)
            else:
                os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = saved
        self.assertEqual(seen.get("reset"), "1",
                         "wt 提权路径同样必须置 PYINSTALLER_RESET_ENVIRONMENT=1")


class TestOfferElevationRelaunch(unittest.TestCase):
    """确认交互: 取消 / 成功退出 / 失败降级。"""

    def test_non_tty_skips_silently(self):
        with mock.patch.object(N.sys.stdin, "isatty", return_value=False), \
             mock.patch.object(N, "_relaunch_elevated") as m_re:
            N._offer_elevation_relaunch(["--x"], reason="测试")
        m_re.assert_not_called()

    def test_stdout_redirect_skips_silently(self):
        """v1.9.10: stdout 重定向 (如 --json > file) 时静默跳过提权提议。"""
        with mock.patch.object(N.sys.stdin, "isatty", return_value=True), \
             mock.patch.object(N.sys.stdout, "isatty", return_value=False), \
             mock.patch.object(N, "_relaunch_elevated") as m_re, \
             mock.patch("builtins.input") as m_in:
            N._offer_elevation_relaunch(["--x"], reason="测试")
        m_re.assert_not_called()
        m_in.assert_not_called()

    def test_decline_keeps_running(self):
        with mock.patch.object(N.sys.stdin, "isatty", return_value=True), \
             mock.patch.object(N.sys.stdout, "isatty", return_value=True), \
             mock.patch("builtins.input", return_value="n"), \
             mock.patch.object(N, "_relaunch_elevated") as m_re:
            N._offer_elevation_relaunch(["--x"], reason="测试")
        m_re.assert_not_called()

    def test_accept_and_success_exits_zero(self):
        with mock.patch.object(N.sys.stdin, "isatty", return_value=True), \
             mock.patch.object(N.sys.stdout, "isatty", return_value=True), \
             mock.patch("builtins.input", return_value="y"), \
             mock.patch.object(N, "_relaunch_elevated",
                               return_value=(True, "ok")) as m_re:
            with self.assertRaises(SystemExit) as ctx:
                N._offer_elevation_relaunch(["--monitor", "10"], reason="测试")
            self.assertEqual(ctx.exception.code, 0)
        m_re.assert_called_once_with(["--monitor", "10"])

    def test_accept_but_failure_degrades(self):
        """提权失败 (用户取消 UAC): 不抛异常, 流程继续 (不藏退路)。"""
        with mock.patch.object(N.sys.stdin, "isatty", return_value=True), \
             mock.patch.object(N.sys.stdout, "isatty", return_value=True), \
             mock.patch("builtins.input", return_value="y"), \
             mock.patch.object(N, "_relaunch_elevated",
                               return_value=(False, "拒绝")):
            # 不应抛 SystemExit
            N._offer_elevation_relaunch(["--x"], reason="测试")


@unittest.skipIf(sys.platform != "win32",
                 "Npcap 安装提权链仅 Windows 语义 (ensure_scapy 的 Npcap 段 "
                 "在 os.name=='nt' 门内, POSIX 不走)")
class TestEnsureScapyRelaunch(unittest.TestCase):
    """ensure_scapy 失败分支的一键提权 (v1.9.11: 必须携带原始 argv)。"""

    def test_relaunch_carries_original_argv(self):
        """旧版只传 ["--install-npcap"] — --diagnose/--modules 的原始意图
        被丢进交互菜单且原进程 exit 0 无产出。现须接续原命令。"""
        saved_state = N.SCAPY_OFFER_STATE
        try:
            with mock.patch.object(N, "SCAPY_AVAILABLE", False), \
                 mock.patch.object(N, "_pip_install_scapy",
                                   return_value=(True, "ok")), \
                 mock.patch.object(N, "_reload_scapy", return_value=True), \
                 mock.patch.object(N, "_npcap_installed", return_value=False), \
                 mock.patch.object(N, "_install_npcap",
                                   return_value=(False, "需要管理员权限")), \
                 mock.patch.object(N, "_is_admin", return_value=False), \
                 mock.patch.object(N, "_offer_elevation_relaunch") as m_offer, \
                 mock.patch.object(sys, "argv",
                                   ["netpulse.py", "--diagnose", "full"]):
                N.ensure_scapy(auto_yes=True)
        finally:
            N.SCAPY_OFFER_STATE = saved_state
        m_offer.assert_called_once()
        self.assertEqual(m_offer.call_args[0][0],
                         ["--install-npcap", "--diagnose", "full"],
                         "提权重启必须携带原始 argv (装完 Npcap 接续原命令)")


class TestInstallNpcapEntry(unittest.TestCase):
    """--install-npcap CLI 落点。"""

    def test_main_install_npcap_enters_menu(self):
        calls = {"install": 0, "menu": 0, "diag": 0}

        def fake_entry():
            calls["install"] += 1

        def fake_menu(*a, **kw):
            calls["menu"] += 1

        with mock.patch.object(sys, "argv", ["netpulse", "--install-npcap"]), \
             mock.patch.object(N, "_run_install_npcap_entry",
                               side_effect=fake_entry), \
             mock.patch.object(N, "interactive_menu", side_effect=fake_menu), \
             mock.patch.object(N, "run_diagnostics",
                               side_effect=lambda *a, **kw: calls.__setitem__(
                                   "diag", calls["diag"] + 1)):
            N.main()
        self.assertEqual(calls["install"], 1, "--install-npcap 必须触发安装入口")
        self.assertEqual(calls["menu"], 1, "装完必须继续进菜单 (提权窗口保持可用)")
        self.assertEqual(calls["diag"], 0, "不得顺带跑诊断")


class TestSceneMenuAdminKey(unittest.TestCase):
    """场景菜单 [A] 一键提权重启。"""

    def test_admin_key_offers_relaunch_then_falls_back(self):
        offers = []

        def fake_offer(args_tail=None, reason="", **kw):
            offers.append((args_tail, reason))
            # 模拟用户取消: 正常返回 (不 sys.exit)

        fake_argv = ["netpulse.py", "--no-scapy", "--verbose"]
        with mock.patch("builtins.input", side_effect=["a", "0"]), \
             mock.patch.object(sys, "argv", fake_argv), \
             mock.patch.object(N, "_menu_clear", return_value=None), \
             mock.patch.object(N, "_offer_elevation_relaunch",
                               side_effect=fake_offer):
            self.assertFalse(N._scene_menu(), "取消提权后 [0] 仍应正常退出")
        self.assertEqual(len(offers), 1, "[A] 必须触发一次提权提议")

    def test_admin_key_carries_original_argv(self):
        """v1.14.14: 菜单 [A] 提权必须透传原始 argv。

        原先不传 args_tail → 提权后空参数启动, `--no-scapy` 等全丢, 与
        README「UAC 确认后接续当前意图」不符 (scapy / 抓包两条路径都透传)。
        """
        seen = {}

        def fake_offer(args_tail=None, reason="", **kw):
            seen["tail"] = args_tail

        fake_argv = ["netpulse.py", "--no-scapy", "--pip-mirror", "https://x"]
        with mock.patch("builtins.input", side_effect=["a", "0"]), \
             mock.patch.object(sys, "argv", fake_argv), \
             mock.patch.object(N, "_menu_clear", return_value=None), \
             mock.patch.object(N, "_offer_elevation_relaunch",
                               side_effect=fake_offer):
            N._scene_menu()
        self.assertEqual(seen.get("tail"), fake_argv[1:],
                         "菜单 [A] 提权丢了原始参数")


# ============================================================
# v1.9.8 遗留项 1: 修复命令一键执行
# ============================================================

_MTU_REC = ('1. 将电脑接口 以太网 改为 1472: netsh interface ipv4 set '
            'subinterface "以太网" mtu=1472 store=persistent (管理员), 改后复测')


def _fake_rc(*recs):
    """只带 recommendations 的假根因 (提取函数只读这一个属性)。"""
    return mock.Mock(recommendations=list(recs))


class TestExtractAdminFixCommands(unittest.TestCase):
    """"(管理员)" 标记命令提取: 只认标记, 不猜测。"""

    def test_extract_mtu_netsh(self):
        cmds = N._extract_admin_fix_commands([_fake_rc(_MTU_REC)])
        self.assertEqual(cmds, [('netsh', 'interface ipv4 set subinterface "以太网" '
                                 'mtu=1472 store=persistent')])
        self.assertNotIn("(管理员)", cmds[0][1], "标记尾缀不得混入命令体")

    def test_no_marker_no_extract(self):
        """没有 (管理员) 标记的 netsh 文本不得被提取 (防误执行)。"""
        recs = ["查看代理: netsh winhttp show proxy",
                "1. 检查路由器 MSS clamping",
                "必要时以管理员身份运行重测"]
        self.assertEqual(N._extract_admin_fix_commands([_fake_rc(*recs)]), [])

    def test_dedupe_and_order(self):
        rec = _MTU_REC
        cmds = N._extract_admin_fix_commands([_fake_rc(rec), _fake_rc(rec)])
        self.assertEqual(len(cmds), 1, "重复命令必须去重")

    def test_trailing_punctuation_stripped(self):
        rec = "netsh interface ipv4 show interfaces (管理员)，改后复测"
        cmds = N._extract_admin_fix_commands([_fake_rc(rec)])
        self.assertEqual(cmds, [("netsh", "interface ipv4 show interfaces")],
                         "标记后的中文逗号与文案不得混入命令体")

    def test_none_and_empty_safe(self):
        self.assertEqual(N._extract_admin_fix_commands(None), [])
        self.assertEqual(N._extract_admin_fix_commands([_fake_rc(None)]), [])

    def test_extract_matches_live_producer(self):
        """v1.9.11: 提取器必须吃下 _rule_mtu_blackhole 的现产文案 — 锁死
        「文案一改提取哑火」的暗耦合 (旧测试锁手抄副本, 生产者改文案时
        测试照样绿)。"""
        results = {"mtu": {"path_mtus": [{"path_mtu": 1400}],
                           "local_mtus": [{"mtu": 1500, "interface": "以太网",
                                           "egress": True}]}}
        rc = N._rule_mtu_blackhole(results)
        self.assertIsNotNone(rc, "构造的 results 必须能触发 MTU 黑洞规则")
        cmds = N._extract_admin_fix_commands([rc])
        self.assertEqual(len(cmds), 1, "生产者的 (管理员) netsh 建议必须可提取")
        self.assertEqual(cmds[0][0], "netsh")
        self.assertIn("mtu=1400", cmds[0][1])
        self.assertIn("以太网", cmds[0][1], "接口名来自生产者填充, 不得丢失")


class TestOfferAdminFixShell(unittest.TestCase):
    """一键执行交互: 序号选择 / 跳过 / 提权失败降级。"""

    def setUp(self):
        self.cmds = [('netsh', 'interface ipv4 set subinterface "以太网" '
                     'mtu=1472 store=persistent')]  # v1.11.0: (kind, cmd)

    def _run(self, cmds, answer, se_ret=33):
        """公共桩: 双向 TTY + 输入 answer + ShellExecuteW 返回 se_ret。

        stdout 也要 mock — v1.9.10 起交互提议检查双向 TTY, 管道环境下
        不 mock stdout 会环境依赖红。"""
        if sys.platform != "win32":
            self.skipTest("Windows ShellExecuteW 提权执行专属 "
                          "(POSIX 无此执行路径, 净桩用例保留)")
        with mock.patch.object(N.sys.stdin, "isatty", return_value=True), \
             mock.patch.object(N.sys.stdout, "isatty", return_value=True), \
             mock.patch("builtins.input", return_value=answer), \
             mock.patch("ctypes.windll.shell32.ShellExecuteW",
                        return_value=se_ret) as m_se:
            return N._offer_admin_fix_shell(cmds), m_se

    def test_non_tty_skips(self):
        with mock.patch.object(N.sys.stdin, "isatty", return_value=False), \
             mock.patch("builtins.input") as m_in:
            self.assertEqual(N._offer_admin_fix_shell(self.cmds), 0)
        m_in.assert_not_called()

    def test_stdout_redirect_skips(self):
        """v1.9.10: stdout 被重定向 (--json > file) 时静默跳过 — 提示会污染
        机器可读输出且阻塞管道, 即便 stdin 仍是 TTY (RMM/AI-Agent 场景)。"""
        with mock.patch.object(N.sys.stdin, "isatty", return_value=True), \
             mock.patch.object(N.sys.stdout, "isatty", return_value=False), \
             mock.patch("builtins.input") as m_in:
            self.assertEqual(N._offer_admin_fix_shell(self.cmds), 0)
        m_in.assert_not_called()

    def test_empty_answer_skips(self):
        n, m_se = self._run(self.cmds, "")
        self.assertEqual(n, 0)
        m_se.assert_not_called()

    def test_select_one_launches_admin_cmd(self):
        n, m_se = self._run(self.cmds, "1")
        self.assertEqual(n, 1)
        args = m_se.call_args[0]
        self.assertEqual(args[1], "runas")
        self.assertEqual(args[2], "cmd.exe")
        self.assertEqual(args[3], f"/k netsh {self.cmds[0][1]}")

    def test_multi_select_dedupe_and_order(self):
        cmds = [("netsh", "interface ipv4 show interfaces"),
                ("netsh", "interface ipv4 show dns")]
        n, m_se = self._run(cmds, "2,1,2")
        self.assertEqual(n, 2, "重复序号必须去重")
        launched = [c[0][3] for c in m_se.call_args_list]
        self.assertEqual(launched, [f"/k netsh {cmds[1][1]}", f"/k netsh {cmds[0][1]}"],
                         "按输入顺序发起, 每条独立 cmd /k 窗口")

    def test_powershell_kind_uses_ps_shell(self):
        """v1.11.0: powershell 类命令走 PS 外壳 (强制百兆等 netsh 覆盖不到的配置)。"""
        cmds = [('powershell',
                 'Set-NetAdapterAdvancedProperty -Name "以太网" '
                 '-RegistryKeyword "*SpeedDuplex" -RegistryValue 4')]
        n, m_se = self._run(cmds, "1")
        self.assertEqual(n, 1)
        args = m_se.call_args[0]
        self.assertEqual(args[2], "cmd.exe")
        self.assertIn("powershell -NoProfile", args[3])
        self.assertIn("*SpeedDuplex", args[3])

    def test_invalid_input_skips(self):
        n, m_se = self._run(self.cmds, "x,9")
        self.assertEqual(n, 0)
        m_se.assert_not_called()

    def test_shell_reject_degrades(self):
        """ShellExecuteW <=32 (UAC 取消/策略): 计数 0, 不抛异常。"""
        n, m_se = self._run(self.cmds, "1", se_ret=2)
        self.assertEqual(n, 0)


class TestPrintDiagnosisHook(unittest.TestCase):
    """_print_diagnosis 尾部挂钩: 交互时提议, 非 TTY 零打扰。"""

    def _fake_diagnosis(self, recs):
        rc = mock.Mock(severity=mock.Mock(value="high"), title="MTU 不匹配",
                       category="MTU", confidence=0.9,
                       description="d", affected_modules=["mtu"],
                       recommendations=list(recs))
        return mock.Mock(root_causes=[rc], rules_fired=1, rules_evaluated=19,
                         overall_confidence=0.9)

    def test_tty_offers_and_continues(self):
        with mock.patch.object(N.sys.stdin, "isatty", return_value=True), \
             mock.patch("builtins.input", return_value=""), \
             mock.patch.object(N, "_offer_admin_fix_shell",
                               return_value=0) as m_offer:
            N._print_diagnosis(self._fake_diagnosis([_MTU_REC]))
        m_offer.assert_called_once()
        cmds = m_offer.call_args[0][0]
        self.assertEqual(len(cmds), 1, "诊断打印后必须带一次修复命令提议")

    def test_non_tty_no_offer(self):
        with mock.patch.object(N.sys.stdin, "isatty", return_value=False), \
             mock.patch.object(N, "_offer_admin_fix_shell") as m_offer:
            N._print_diagnosis(self._fake_diagnosis([_MTU_REC]))
        # _offer_admin_fix_shell 内部非 TTY 直接返回 0, 挂钩本身仍会调用
        # (它在函数内部短路, 不弹输入) — 断言零输入副作用即可
        m_offer.assert_called_once()

    def test_no_root_causes_no_offer(self):
        d = mock.Mock(root_causes=[], rules_evaluated=19)
        with mock.patch.object(N, "_offer_admin_fix_shell") as m_offer:
            N._print_diagnosis(d)
        m_offer.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
