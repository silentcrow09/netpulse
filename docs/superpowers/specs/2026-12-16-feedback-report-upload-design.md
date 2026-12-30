# NetPulse 意见反馈 + 报告上传后台 设计方案

- 日期：2026-12-16
- 状态：**提案（待拍板，未实现）**
- 目标版本：v1.29.0（意见反馈）/ v1.30.0（报告上传）
- 关联：`docs/superpowers/specs/2026-11-02-log-server-integration-design.md`（异常自动上报，已有）

---

## 0. 现状核查（结论：两样都没有）

| 能力 | 有无 | 依据 |
|---|---|---|
| 用户意见反馈（GUI / 终端 / CLI 入口） | **无** | 全仓无反馈表单、无 `/v1/feedback` 之类调用；GUI 八个视图 `home/progress/report/site/modules/mon-config/mon-live/mon-report` 中没有反馈视图（`netpulse.py:30626`）|
| 诊断报告上传云端 / 管理后台 | **无** | 所有报告只落本地：`_report_dir()` → `<程序目录>/reports/YYYY-MM-DD/`（`netpulse.py:25354`）、`_desktop_netpulse_dir()` → `桌面\NetPulse\`（`netpulse.py:27172`）、现场检测 `_site_report_base()` → `现场检测_<客户>_<时间>` 四件套（`netpulse.py:26922`、`finalize_site` `netpulse.py:29242`）。无任何上传调用 |
| 已有的服务端链路（**不等于**上面两项） | 仅「异常自动上报」 | v1.17.0：`LOG_SERVER_URL = https://router.silentcrow.top:9800/v1/logs`（`netpulse.py:34416`）、`_post_log()`（`netpulse.py:34706`）、系统信任链 `_log_ssl_context()`（`netpulse.py:34461`）。设计文档 §3 明确：**只报软件自身问题，不含任何客户网络诊断数据、客户名** |

结论：需要新增两条线，且**不能**复用异常上报的开关与 token 口径（那条是「默认开、不含诊断数据、公开写 token」；报告上传是「含客户数据、必须显式同意、独立凭据」）。

---

## 1. 目标与非目标

**要做的**

1. **意见反馈**：用户/装维在客户端内直接提 bug、建议、吐槽；后台能看到、能联系、能归档。
2. **报告上传后台**：现场检测（`--site` / GUI 现场检测）或任意场景报告生成后，一键把报告（PDF/HTML/摘要）上传到管理后台；后台按客户/日期/等级检索、在线看、下载、导出。

**不做的**

- 不做账号体系、客户门户、工单系统。
- 不做「自动遥测诊断数据」——报告上传**默认关、显式触发**（见 §3）。
- 不把服务端代码打进单文件 EXE；服务端独立部署。

---

## 2. 设计红线（继承项目既有约定）

| 红线 | 落实 |
|---|---|
| 隐私 | 意见反馈只带软件版本/系统版本/可选日志尾部（走既有脱敏）；报告上传带走的是整份客户报告（客户名、SSID、MAC、IP），**必须首次弹窗告知 + 勾选同意 + 可随时关闭**，同意状态独立存放，与 `log_report.json` 分开 |
| 失败不影响主流程 | 上传失败只在界面提示一行，**不阻断**报告落盘、不改变退出码；字段 / 大小超限本地先拦 |
| 不新增第三方依赖 | 客户端复用 `_urlopen_with_proxy` + `_log_ssl_context()`（系统信任链，不 pin 证书，沿用「不埋 90 天定时炸弹」口径）；不引入 requests/Pydantic/SQLAlchemy 到客户端 |
| 单文件 EXE | 新代码全在 `netpulse.py` 内；服务端放仓库 `server/` 或独立仓库，不参与 PyInstaller 打包 |
| 协议容错 | 沿用 `_post_log` 的经验：4xx 响应体里的中文 `error` 必须透传；单条提交不批量；客户端自己限流（服务端目前没有全局限流） |
| 文案/剥离口径 | 不新增状态值、不改评分/判级；报告渲染已转义（`_html_esc`/`_html_attr`），后台上传文件仍加 `<iframe sandbox>` 防 XSS |

---

## 3. 方案 A：意见反馈（v1.29.0）

### 3.1 客户端入口（三处）

| 入口 | 位置 | 行为 |
|---|---|---|
| 桌面窗口 | 主页底部一行「意见反馈」按钮 → 新视图 `view-feedback`（`state.view` 九视图） | 表单提交 + 成功/失败提示 |
| 终端菜单 | `[C]` 菜单（`_toggle_log_reporting_menu`，`netpulse.py:27508`）扩展：`[F] 意见反馈` | 逐行输入，回车提交 |
| CLI | `--feedback`（交互）/ `--feedback-text "..."`（非交互，测试与自动化） | 结果打印一行 |

### 3.2 表单字段（白名单）

| 字段 | 必填 | 说明 |
|---|---|---|
| `kind` | 是 | `bug` / `idea` / `other`（下拉或数字选项） |
| `message` | 是 | ≤2000 字 |
| `contact` | 否 | ≤100 字（手机号/微信/QQ 任填） |
| `context.version` | 自动 | `APP_VERSION` |
| `context.os` | 自动 | 系统版本串，同异常上报的 `Windows 10.0.26100 x64`（不含 hostname） |
| `context.page` | 自动 | 当前视图（`home`/`report`/`site`/…） |
| `log_tail` | 否，默认不勾 | `reports/netpulse_error.log` 末 100 行，走既有脱敏（<user> / <host> / 公网 IP / MAC） |

**绝不附带**：诊断结果、SSID、客户名、任何 `LAST_RUN` 数据。

### 3.3 服务端接口

```
POST https://router.silentcrow.top:9800/v1/feedback
Header: X-Token: <独立 feedback 写 token>
Body:  {"app":"netpulse","version":"1.29.0","kind":"bug","message":"...",
        "contact":"...","context":{"version":"1.29.0","os":"...","page":"home"},
        "log_tail":"...","ts":"2026-12-16T10:00:00.000+08:00"}
200 → {"ok":true,"data":{"id":"fb_..."}}
4xx → {"ok":false,"error":"中文原因"}   ← 客户端透传
```

- 写 token 与日志 token **分开**（可独立吊销、单独限流）。
- 客户端限流：同机 60 秒 1 条、单日 10 条（本地计数落 `%LOCALAPPDATA%\NetPulse\feedback_quota.json`）；服务端仍需按 IP/token 限流（写 token 在 exe 里，可逆）。
- 环境变量覆盖沿用既有命名：`NETPULSE_FEEDBACK_URL` / `NETPULSE_FEEDBACK_TOKEN`。

### 3.4 管理后台页面

- 列表：时间 / 版本 / 类型 / 内容摘要（鼠标悬停全文）/ 联系方式 / 状态（新→已读→已处理）。
- 筛选：类型、版本、日期范围；全文搜索 `message`。
- 详情 + 导出 CSV；登录鉴权（见 §5）。

---

## 4. 方案 B：报告上传后台（v1.30.0）

### 4.1 触发点与开关

| 触发 | 说明 |
|---|---|
| **现场检测完成**（主场景） | `finalize_site` 四件套落盘后：终端「是否上传本次客户报告？[y/N]」默认 N；GUI 结果页出现「上传报告」按钮，不自动发 |
| 任意报告页「上传报告」按钮 | 场景/组合诊断完成后的报告视图，共用同一上传函数 |
| CLI `--upload-report` | 配合 `--site` 或场景使用；`--upload-report always` 可持久化（管理员批量装机场景显式指定） |
| **默认** | 关闭。首次点击弹窗列出「将上传：客户名 / 检测时间 / 套餐 / 等级分数 / PDF / HTML + 完整版」→ 勾选同意（记 `%LOCALAPPDATA%\NetPulse\upload_consent.json`）→ 之后不再问；设置可撤回 |

### 4.2 上传内容（白名单）

```json
{
  "app": "netpulse", "version": "1.30.0", "kind": "site_report",
  "customer": "XX公司", "tested_at": "2026-12-16 10:00", "plan": "500M",
  "grade": "A", "score": 92,
  "summary": {"download_mbps": 487.2, "upload_mbps": 52.1, "latency_ms": 9.0},
  "top_root_cause": "……",
  "files": [
    {"name": "现场检测_XX公司_20261216_100000.pdf", "role": "customer_pdf", "data_b64": "..."},
    {"name": "现场检测_XX公司_20261216_100000.html", "role": "customer_html", "data_b64": "..."}
  ],
  "ts": "2026-12-16T10:00:00.000+08:00"
}
```

- **默认只传**：一页客户报告 PDF + 摘要。完整版 HTML、原始 JSON 作为**可选勾选**（默认不传，减少敏感面；原始 JSON 里含全部原始结果与 SSID/MAC）。
- 限制：单文件 ≤5 MB、总量 ≤10 MB（base64 后）；超限本地直接拒绝并提示「文件过大，未上传」。
- `files[].name` 用本地真实文件名，服务端**重写**为内部路径（防路径穿越/Max Path）。

### 4.3 服务端接口

```
POST /v1/reports        写：X-Token <独立 report 写 token>；限流 每 IP 10 次/分钟；按设备每日 200 份
GET  /admin/reports     管理端：需管理员登录（Cookie/Session）
GET  /admin/reports/<id>            详情（元数据 + 摘要 + 根因）
GET  /admin/reports/<id>/file/<idx> 下载/在线查看（Content-Disposition）
GET  /admin/reports/export.csv      导出（按当前筛选）
DELETE /admin/reports/<id>          删除（软删 + 定期清理）
```

- 存储：SQLite 元数据（`id, received_at, ts, version, customer, tested_at, plan, grade, score, summary_json, top_root_cause, files_json, source_ip`）+ 文件目录 `data/reports/YYYY-MM-DD/<id>/`。
- 保留期 180 天（可配），到期清理；`source_ip` 仅留存用于溯源，不展示在前端列表（详情可见）。
- 错误语义同异常上报：400 中文原因透传。

### 4.4 后台页面

- 列表列：上传时间 / 客户 / 检测时间 / 套餐 / 等级 / 分数 / 根因摘要 / 大小 / 操作。
- 筛选：日期范围、等级、套餐、客户名搜索；顶部统计：本月上传数、各等级占比、非达标（C/D）数。
- 详情：元数据 + 摘要 + 根因 + 在线预览（PDF 用 `<iframe>`；HTML 用 `<iframe sandbox="allow-same-origin">` 防脚本）。
- 导出 CSV（当前筛选）；删除按钮带二次确认。
- 鉴权：单一管理员或少量账号（`server/config.json` 里存密码哈希，如 `werkzeug.security` 的 pbkdf2/scrypt）；HTTPS 必需（复用现有 `router.silentcrow.top` Let's Encrypt 证书与端口方案，不解密）。

---

## 5. 客户端改动清单（netpulse.py）

| 项 | 内容 |
|---|---|
| 通用请求 | 从 `_post_log` 抽出 `_post_json_to_server(url, token, payload, timeout)`（`_urlopen_with_proxy` + `_log_ssl_context()` + 4xx error 透传），`_post_log` 改为薄封装，行为不变（现有 `tests/test_log_report.py` 必须全绿） |
| 新常量 | `FEEDBACK_URL` / `REPORT_UPLOAD_URL` 及对应 `*_ENV`；`FEEDBACK_TOKEN` / `REPORT_UPLOAD_TOKEN` |
| 新函数 | `_post_feedback(payload)`、`_post_report(payload)`、`_upload_consent_get/set()`、`_feedback_quota()` |
| GUI | 路由 `POST /api/feedback`、`POST /api/site/upload-report`（或 `POST /api/report/upload`）；视图 `view-feedback`；`_GUI_PAGE_HTML` 表单；`state.view` 列表增 `feedback` |
| 终端 | `[C]` 菜单加 `[F]`；`--feedback` / `--feedback-text` / `--upload-report` 三个参数；`finalize` 后的询问 |
| 同意与配置 | `%LOCALAPPDATA%\NetPulse\upload_consent.json`（含 `agreed_at` / `version`）；开关可用 `NETPULSE_UPLOAD_REPORT=0` 强制关 |
| 降级 | 上传失败仅提示；超时不重试（或最多后台补发一次），绝不阻塞/改退出码；`SystemExit`/`KeyboardInterrupt` 不触发 |

---

## 6. 测试计划（全部本地 mock，零外网）

- `tests/test_v1290_feedback.py`：payload 字段/长度校验、白名单外字段剔除、限流（60s/日）、`X-Token` 头、4xx 中文 error 透传、成功/失败不改退出码、日志尾部脱敏（无 `<user>` 真名/公网 IP/MAC/hostname）、CLI 与 GUI 路由（本地 HTTP mock）。
- `tests/test_v1300_report_upload.py`：上传文件白名单与角色、大小上限拦截、默认不勾选不发起请求、同意文件读写、上传失败仍保留本地四件套且退出码不变、服务端字段校验（mock 服务端按 §4.3 实现）。
- 现有回归：`test_log_report.py`（`_post_log` 重构后必须原样通过）、`test_gui_page.py` / `test_gui_site.py` / `test_gui_server.py`（新视图/路由）、smoke（终端菜单布局）。
- README / AGENTS.md 用例数同步（按约定：数字改动须同步）。

---

## 7. 实施节奏

| 版本 | 范围 | 验收 |
|---|---|---|
| **v1.29.0** | 意见反馈：客户端三入口 + `/v1/feedback` + 后台列表/详情/CSV | 客户端提交成功入库、后台可见、失败降级；测试全绿 |
| **v1.30.0** | 报告上传：一键上传 + 同意弹窗 + `/v1/reports` + 后台列表/详情/下载/筛选/统计 | 现场检测后一键上传成功，后台可检索下载；默认不自动上传 |
| **v1.31.0**（可选） | 离线补传队列 + 质检统计（达标率、根因分布、按支局） | — |

每版完成按既有流程 tag + 双 remote 推送 + Release。

---

## 8. 待拍板（默认值已标「推荐」）

| # | 问题 | 选项 |
|---|---|---|
| 1 | 服务端代码放哪 | **A. 本仓库 `server/` 子目录（推荐）** ／ B. 独立仓库 ／ C. 并进现有 `router.silentcrow.top:9800` 日志服务进程 |
| 2 | 报告上传默认行为 | **A. 默认关闭 + 一键显式同意（推荐）** ／ B. 装机时 `--upload-report always` 默认开 |
| 3 | 原始 JSON 是否上传 | **A. 默认不传，勾选可传（推荐）** ／ B. 固定随报告上传 |
| 4 | 后台鉴权形态 | **A. 单管理员 + 配置文件哈希（推荐，最简）** ／ B. 多账号（支局/管理员分级） |
