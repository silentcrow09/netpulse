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
