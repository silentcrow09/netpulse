# -*- coding: utf-8 -*-
"""GUI 一键安装 Npcap 测试 (后端状态机 + UAC 子进程契约 + HTTP 路由 + 前端挂点)。

全部本机回环 + 全替身安装, 不真下载、不真改系统。Windows 分支通过替换
np._npcap_supported_os / np._is_admin 模拟, 不动全局 os.name。
"""
import http.client
import json
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netpulse as np


def _req(port, method, path, token=None, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {}
    if token:
        h["X-NetPulse-Token"] = token
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if data is not None:
        h["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=h)
    r = conn.getresponse()
    raw = r.read()
    st = r.status
    conn.close()
    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception:
        obj = None
    return st, obj


def _reset_job():
    with np._NPCAP_GUI_LOCK:
        np._NPCAP_GUI_JOB.update(state="idle", msg="", job_id="",
                                 started_at=0.0, status_file="")
        np._NPCAP_GUI_TRACK["installed"] = None


class TestNpcapInstallUnit(unittest.TestCase):
    def setUp(self):
        _reset_job()
        self.tmp = tempfile.mkdtemp(prefix="np-npcap-test-")
        self.sfile = os.path.join(self.tmp, "job.json")

    def tearDown(self):
        _reset_job()
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_elevated_cmd_frozen_and_source(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            f, params = np._npcap_elevated_cmd("C:\\T o\\s.json", "j-1")
            self.assertEqual(f, sys.executable)
            self.assertIn("--install-npcap-once", params)
            self.assertIn('"C:\\T o\\s.json"', params)   # 带空格路径已加引号
            self.assertIn("j-1", params)
        # 源码模式: 首参为脚本绝对路径, 不带 wt.exe
        with mock.patch.object(sys, "frozen", False, create=True):
            f, params = np._npcap_elevated_cmd(self.sfile, "j-2")
            self.assertTrue(params.startswith('"' + os.path.abspath(np.__file__) + '"')
                            or params.startswith(os.path.abspath(np.__file__)))
            self.assertIn("--npcap-status-file", params)

    def test_progress_cb_called_in_order(self):
        stages = []

        def fake_dl(url, dest, **kw):
            with open(dest, "wb") as fh:
                fh.write(b"MZ")
            return True, ""

        with mock.patch.object(np, "_npcap_installed",
                               side_effect=[False, True]) as m_ins, \
             mock.patch.object(np, "_is_admin", return_value=True), \
             mock.patch.object(np, "_download_file", side_effect=fake_dl), \
             mock.patch.object(np, "_file_sha256", return_value=np.NPCAP_SHA256), \
             mock.patch.object(np.subprocess, "run",
                               return_value=types.SimpleNamespace(returncode=0)) as m_run:
            ok, _ = np._install_npcap(progress_cb=stages.append)
        self.assertTrue(ok)
        self.assertEqual(stages, ["download", "install"])
        # 成败以向导退出后的 _npcap_installed() 实测为准 (第 2 次调用)
        self.assertEqual(2, m_ins.call_count)
        # 免费版 Npcap 不支持 /S 静默安装 (OEM 专属参数) —— 不得再带任何参数
        argv = m_run.call_args[0][0]
        self.assertEqual(1, len(argv),
                         "不得给免费版 Npcap 安装器传 /S, 须以交互向导方式拉起")

    def test_install_npcap_cleanup_on_progress_cb_exception(self):
        # progress_cb 抛错不能打断安装主流程
        def fake_dl(url, dest, **kw):
            with open(dest, "wb") as fh:
                fh.write(b"MZ")
            return True, ""

        with mock.patch.object(np, "_npcap_installed", side_effect=[False, True]), \
             mock.patch.object(np, "_is_admin", return_value=True), \
             mock.patch.object(np, "_download_file", side_effect=fake_dl), \
             mock.patch.object(np, "_file_sha256", return_value=np.NPCAP_SHA256), \
             mock.patch.object(np.subprocess, "run",
                               return_value=types.SimpleNamespace(returncode=0)):
            ok, _ = np._install_npcap(
                progress_cb=lambda s: (_ for _ in ()).throw(RuntimeError("boom")))
        self.assertTrue(ok)

    def test_exec_install_stage_text_mentions_wizard(self):
        # 免费版 Npcap 无静默安装: 安装阶段提示必须说明要在弹出的向导里完成
        msgs = []

        def fake_install(progress_cb=None):
            progress_cb("download")
            progress_cb("install")
            return True, "Npcap 安装完成"

        with mock.patch.object(np, "_install_npcap", side_effect=fake_install), \
             mock.patch.object(np, "_npcap_job_publish",
                               side_effect=lambda *a, **k: msgs.append(a)):
            ok = np._npcap_exec_install("j-wiz", "", memory=False)
        self.assertTrue(ok)
        texts = [a[2] for a in msgs if len(a) >= 3]
        install_stage = [t for t in texts if "向导" in t]
        self.assertTrue(install_stage,
                        "安装阶段提示必须说明要在弹出的官方向导中点完安装")

    def test_once_requires_admin_and_writes_file(self):
        with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
             mock.patch.object(np, "_is_admin", return_value=False), \
             mock.patch.object(np, "_install_npcap") as m:
            rc = np._run_install_npcap_once(self.sfile, "j1")
        self.assertEqual(rc, 1)
        m.assert_not_called()
        with open(self.sfile, encoding="utf-8") as fh:
            d = json.load(fh)
        self.assertEqual(d["state"], "fail")
        self.assertEqual(d["job_id"], "j1")

    def test_once_success_exit_zero(self):
        with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
             mock.patch.object(np, "_is_admin", return_value=True), \
             mock.patch.object(np, "_install_npcap", return_value=(True, "ok")) as m:
            rc = np._run_install_npcap_once(self.sfile, "j-ok")
        self.assertEqual(rc, 0)
        # 子进程确实把进度回调传了下去
        self.assertIn("progress_cb", m.call_args[1])
        with open(self.sfile, encoding="utf-8") as fh:
            d = json.load(fh)
        self.assertEqual(d["state"], "ok")

    def test_launch_elevated_uac_cancel_and_reset_env(self):
        seen_env = {}

        def fake_se(exename=None, verb=None, file=None, params=None, d=None, show=None):
            seen_env["reset"] = os.environ.get("PYINSTALLER_RESET_ENVIRONMENT")
            seen_env["verb"] = verb
            seen_env["params"] = params
            return 5  # SE_ERR_ACCESSDENIED: 用户在 UAC 点了「否」/关闭

        fake_windll = types.SimpleNamespace(
            shell32=types.SimpleNamespace(ShellExecuteW=fake_se))
        with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
             mock.patch.object(np.ctypes, "windll", fake_windll, create=True):
            ok, msg = np._launch_npcap_elevated_child(self.sfile, "j-9")
        self.assertFalse(ok)
        self.assertIn("一键安装", msg)
        self.assertEqual(seen_env["verb"], "runas")
        self.assertEqual(seen_env["reset"], "1")
        self.assertNotIn("PYINSTALLER_RESET_ENVIRONMENT", os.environ)

        # 返回值 >32 为成功句柄值
        fake_windll.shell32.ShellExecuteW = lambda *a: 42
        with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
             mock.patch.object(np.ctypes, "windll", fake_windll, create=True):
            ok2, _ = np._launch_npcap_elevated_child(self.sfile, "j-10")
        self.assertTrue(ok2)


class TestNpcapHttpApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _reset_job()
        cls.srv, cls.port, cls.token = np._start_gui_server(
            session=np._GuiSession())

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        _reset_job()

    def tearDown(self):
        _reset_job()

    def _wait_job(self, want_states, timeout=6.0):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            st, obj = _req(self.port, "GET", "/api/npcap/status", token=self.token)
            self.assertEqual(st, 200)
            last = obj["job"]["state"]
            if last in want_states:
                return obj
            time.sleep(0.05)
        self.fail("job did not reach %s, last=%s" % (want_states, last))

    def test_token_gate(self):
        st, _ = _req(self.port, "GET", "/api/npcap/status")
        self.assertEqual(st, 403)
        st, _ = _req(self.port, "POST", "/api/npcap/install", body={})
        self.assertEqual(st, 403)

    def test_non_windows_status_and_400(self):
        with mock.patch.object(np, "_npcap_supported_os", return_value=False):
            st, obj = _req(self.port, "GET", "/api/npcap/status", token=self.token)
            self.assertEqual(st, 200)
            self.assertFalse(obj["supported"])
            st, obj = _req(self.port, "POST", "/api/npcap/install", body={}, token=self.token)
            self.assertEqual(st, 400)
            self.assertFalse(obj["ok"])

    def test_already_installed_short_circuit(self):
        with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
             mock.patch.object(np, "_npcap_installed", return_value=True), \
             mock.patch.object(np, "_install_npcap") as m:
            st, obj = _req(self.port, "POST", "/api/npcap/install", body={}, token=self.token)
            self.assertEqual(st, 200)
            self.assertTrue(obj["ok"])
            self.assertTrue(obj["already"])
            m.assert_not_called()

    def test_admin_inprocess_install_success_and_cache_reset(self):
        np._NPCAP_STATE["loaded"] = True
        np._NPCAP_STATE["dll"] = None
        np._NPCAP_STATE["err"] = "未检测到 Npcap"
        installed = {"v": False}

        def fake_install(progress_cb=None):
            self.assertIsNotNone(progress_cb)
            progress_cb("download")
            progress_cb("install")
            installed["v"] = True
            return True, "Npcap 安装完成"

        with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
             mock.patch.object(np, "_npcap_installed", side_effect=lambda: installed["v"]), \
             mock.patch.object(np, "_is_admin", return_value=True), \
             mock.patch.object(np, "_install_npcap", side_effect=fake_install):
            st, obj = _req(self.port, "POST", "/api/npcap/install", body={}, token=self.token)
            self.assertEqual(st, 200)
            self.assertTrue(obj["ok"])
            self.assertFalse(obj["need_uac"])
            final = self._wait_job({"ok"})
            self.assertTrue(final["installed"])
            self.assertFalse(np._NPCAP_STATE["loaded"])   # 缓存已清, 下次会重载 wpcap.dll
        np._npcap_reset_dll_cache()

    def test_non_admin_uac_cancel_then_retry_ok(self):
        state = {"installed": False}
        tmpf = np._npcap_gui_status_file()
        try:
            # 第一次: 模拟用户在 UAC 点「否」
            with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
                 mock.patch.object(np, "_npcap_installed", side_effect=lambda: state["installed"]), \
                 mock.patch.object(np, "_is_admin", return_value=False), \
                 mock.patch.object(np, "_launch_npcap_elevated_child",
                                   return_value=(False, "未获得管理员授权。请点「一键安装」重试。")):
                st, obj = _req(self.port, "POST", "/api/npcap/install", body={}, token=self.token)
                self.assertEqual(st, 200)
                self.assertTrue(obj["need_uac"])
                failed = self._wait_job({"fail"})
                self.assertIn("授权", failed["job"]["msg"])

            # 第二次: 用户点「是」, 子进程后台写状态文件 -> 监督线程同步到内存
            def fake_elev(sfile, jid):
                def _child():
                    time.sleep(0.15)
                    np._npcap_job_publish(jid, "running", "正在从官网下载 Npcap 驱动…",
                                          sfile, memory=False)
                    time.sleep(0.15)
                    state["installed"] = True
                    np._npcap_job_publish(jid, "ok", "Npcap 驱动安装完成",
                                          sfile, memory=False)
                import threading
                threading.Thread(target=_child, daemon=True).start()
                return True, "已发起管理员授权"

            with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
                 mock.patch.object(np, "_npcap_installed", side_effect=lambda: state["installed"]), \
                 mock.patch.object(np, "_is_admin", return_value=False), \
                 mock.patch.object(np, "_launch_npcap_elevated_child", side_effect=fake_elev):
                st, obj = _req(self.port, "POST", "/api/npcap/install", body={}, token=self.token)
                self.assertEqual(st, 200)
                final = self._wait_job({"ok"})
                self.assertTrue(final["installed"])
        finally:
            try:
                os.remove(tmpf)
            except Exception:
                pass

    def test_concurrent_post_deduplicated(self):
        calls = []

        def slow_install(progress_cb=None):
            calls.append(1)
            time.sleep(0.4)
            return True, "ok"

        with mock.patch.object(np, "_npcap_supported_os", return_value=True), \
             mock.patch.object(np, "_npcap_installed", return_value=False), \
             mock.patch.object(np, "_is_admin", return_value=True), \
             mock.patch.object(np, "_install_npcap", side_effect=slow_install):
            _req(self.port, "POST", "/api/npcap/install", body={}, token=self.token)
            st, second = _req(self.port, "POST", "/api/npcap/install", body={}, token=self.token)
            self.assertEqual(st, 200)
            self.assertTrue(second.get("running"))
            self._wait_job({"ok"})
            self.assertEqual(len(calls), 1)

    def test_page_has_npcap_hooks(self):
        st, _ = _req(self.port, "GET", "/?t=" + self.token)
        self.assertEqual(st, 200)
        page = np._GUI_PAGE_HTML
        for marker in ('id="home-npcap"', 'id="site-npcap"', 'npcapStatus',
                       'npcapInstall', '"/api/npcap/install"', '"/api/npcap/status"'):
            self.assertIn(marker, page)
        self.assertNotIn(".innerHTML =", page)


if __name__ == "__main__":
    unittest.main()
