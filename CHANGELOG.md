# 更新日志

本项目的所有重要变更都会记录在此文件。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.29.9] - 2026-12-30

### 修复: Linux 构建缺 setuptools — v1.29.8 仍未产出 Linux 包

v1.29.8 的 apt pyinstaller 那步过了 (「装系统依赖」成功), 但 build-linux 死在
下一步「装 pip 依赖」。

- **根因**: `from setuptools import setup` → **ImportError: cannot import name
  'setup' from 'setuptools' (unknown location)**。因为 **apt 的
  `python3-pyinstaller` 依赖列表里没有 setuptools** (只有 binutils /
  python3-dev / python3-altgraph / python3-importlib-metadata /
  python3-packaging) → 容器里 setuptools 缺失。而 pywebview 的依赖
  `proxy_tools` **只有 sdist**, pip 生成元数据要跑 `setup.py egg_info` →
  必须有 setuptools。本机没暴露这个坑, 因为本机单独装了 `python3-setuptools`。
- **修法**: apt 显式装 `python3-setuptools` (Debian 官方包, 与开发机同版本)。
- **三条自证**: 装完系统依赖立刻跑 `python3 -m PyInstaller --version` +
  `from setuptools import setup` + `import gi; require_version('Gtk','3.0')` ——
  这三个各自失败过一次, 现在在**最早的阶段**暴露, 不用拖到构建阶段才发现。

## [1.29.8] - 2026-12-30

### 修复: Linux 构建的 PyInstaller 改走 apt — v1.29.7 仍未产出 Linux 包

v1.29.7 修掉了 pip 那个坑, 但 build-linux 仍在**构建步骤**失败: 依赖自检报
「缺 pyinstaller」—— 上一步 pip 明明装成功了 (pyinstaller-6.22.3)。

- **根因**: pip 装的那份 PyInstaller 在容器的 `python3` 下**不可见**
  (`python3 -m PyInstaller` 找不到它, 而同一步 `import webview` 成功)。
  本机复现确认: 用 PYTHONPATH 挂上 6.22.3 的 wheel, `python3 -m PyInstaller
  --version` 正常输出 —— **不是 PyInstaller 自身的问题, 是它装的位置
  python3 看不到**。
- **修法**: **PyInstaller 也走 apt** (`python3-pyinstaller`), 与开发机
  **同版本同位置** (Debian 13 的 6.13.0, 落在 `/usr/lib/python3/dist-packages`) →
  「构建环境 = 实机环境」这条原则贯彻到底, 少一个变量。本机已验证
  「apt 的 pyinstaller + pip 的 pywebview」这个组合能打出正确的包。
  pip 现在只装 pywebview (纯 Python wheel, 无 C 扩展 → 无版本耦合)。
- **诊断留痕**: 装依赖后打印 `pip show` 的 Location 与 `sys.path`, 万一后续又
  出同类问题, 日志里直接有答案, 不用再猜。
- 另: 装系统依赖的步骤里立刻跑一次 `python3 -m PyInstaller --version` ——
  让这类问题在**装依赖阶段**就暴露, 而不是拖到构建阶段。
- ⚠️ **该版本仍没有 Linux 产物**: 修掉 PyInstaller 后, build-linux 死在 pip
  装 pywebview (容器缺 setuptools), 见 1.29.9。Windows 资源正常。

## [1.29.7] - 2026-12-30

### 修复: Linux 构建死在 `pip install --upgrade pip` (v1.29.6 未产出 Linux 包)

v1.29.6 改了 Linux job (debian:13 容器 + 装 pywebview), 但 build-linux job 在
「装 pip 依赖」这一步就退出了, **该版本的 Release 里没有 Linux 产物**。

- **根因**: `python3 -m pip install --upgrade pip` 要把 Debian 的 pip 25.1.1 换成
  PyPI 的新版, 但 Debian 的 pip 是**系统包** (没有 RECORD 文件) → pip 卸不掉它 →
  `error: uninstall-no-record-file` 退出 1。
- **修法**: 去掉 `--upgrade pip` —— Debian 13 自带的 pip 25.1.1 本就够新,
  升级它没有任何好处, 只有风险 (与 v1.29.4 踩的「--specpath 把相对路径基准
  改掉」同类: **别动系统包管理器装的东西**)。
- 容器环境已逐项核对与开发机一致: Debian 13 / Python 3.13.5 / PyGObject 3.50.0 /
  gir1.2-webkit2-4.1 2.54.5 / libgtk-3 3.24.49 —— 容器选型本身没问题。
- ⚠️ **该版本仍没有 Linux 产物**: 修掉 pip 那步后, build-linux 死在构建步骤的
  依赖自检 (pip 装的 PyInstaller 容器内不可见), 见 1.29.8。Windows 资源正常。

## [1.29.6] - 2026-12-30

### 修复: 官方 Linux 包与本机形态不一致 — 统一为原生 GTK 窗口

用户反馈「官方的 Linux 跟我的不是同一个形态」。核查属实, 且比预想的更糟:
**同一个产品三种形态**, 而**没有任何测试发现**:

| 产物 | GUI 形态 | 原因 |
|---|---|---|
| Windows 官方包 | 原生窗口 (WebView2) | build job 装了 `pywebview>=5.0` |
| Linux 官方包 | **浏览器窗口** (Chromium `--app`) | build-linux job **没装 pywebview** |
| 本机 `build_linux.sh` | 原生窗口 (GTK/WebKitGTK) | 装了 pywebview |

- **根因**: `.github/workflows/release.yml` 的 build-linux job **在 workflow 里内联了
  自己的 PyInstaller 命令**, 与仓库里的 `build_linux.sh` 两处各写一份 → 必然漂移。
  两份命令一多一少地差在「装不装 pywebview」上, 于是官方包少了原生壳。
  v1.29.2~v1.29.5 的官方 Linux 包全是浏览器形态。
- **修法**:
  - **单一构建入口**: build-linux job 改为调用仓库里的 `build_linux.sh` ——
    官方与本地跑**同一个脚本**, 形态统一从此是机制保证, 不靠人工同步两份命令;
  - **装 pywebview**: 与 Windows job 一致 → Linux 官方包恢复原生 GTK 窗口;
  - **构建环境 = 实机环境**: job 改用 `debian:13` 容器 (= 开发机同发行版同
    Python 3.13)。此前是 `ubuntu-latest` + setup-python 3.13, 而 **PyGObject 在
    PyPI 上没有任何 linux wheel** (实测最新版 3.58.2 无一个 linux wheel) → 只能
    源码编译 (脆)。容器里用 apt 的 `python3-gi` (C 扩展必须与解释器同版本) +
    `pip --break-system-packages` 装 pywebview/pyinstaller, 版本天然匹配
    (不建 venv: Debian 的 venv 要额外的 python3-venv 包, 多一个失败点);
  - **静态闸** (新增 `tests/_frozen_inspect.py`): 断言产物里**确实有**
    `Gtk-3.0.typelib` + `libgtk-3.so.0` + `webview/js/*` (原生壳) 与
    `_gui_linux_gtk_hook_env` (v1.29.5 的输入法修复)。此前所有测试都是源码级,
    **产物的「装了什么」没人查** —— 形态回退或修复丢失, 现在 CI 直接红。
    该闸已双向验证: 对真产物全过, 对「无 pywebview 的包」明确报红并指出
    「GUI 会退回浏览器窗口」;
  - **行为级回归入 CI**: `tests/test_v1295_ime_frozen.py` 在真 GTK3 上验证
    「模拟冻结环境 → 补设 GTK_IM_MODULE → 解析回对应模块」(不需要显示器);
  - **workflow_dispatch**: 可手动触发只跑构建与校验、**不发 Release** ——
    用来在打 tag 之前先验证产物 (Linux 产物形态变更较大, 不想让「首次跑红
    = tag 已发布」)。
- **构建脚本增强** (`build_linux.sh`): 产物名统一为 `NetPulse-linux-x64`;
  依赖自检缺什么给**可执行的安装命令** (不是只报缺什么); speedtest 打包用
  **ELF 魔数**判据 (本地 speedtest/ 里可能躺着 `#!/bin/sh; exit 0` 的占位脚本,
  打进产物会让测速拿到一个什么都不做的二进制而误报「网络问题」)。
- **运行依赖写明**: 产物内含 GTK3 及其 typelib, 但 **WebKit2GTK 的 typelib 与
  共享库来自宿主机** → 目标机需装 `gir1.2-webkit2-4.1` (Debian/Ubuntu 一条命令,
  见 README)。Ubuntu 22.04 及更早只有 webkit2gtk-4.0 → 那类机器只能走浏览器形态。
- 产物体积: 36.8 MB → 约 110 MB (含 pywebview + GTK3 + typelib)。
- ⚠️ **该版本的 Release 里没有 Linux 产物**: build-linux job 死在「装 pip 依赖」
  (见 1.29.7)。Windows 资源正常。**Linux 产物自 1.29.7 起才是原生窗口形态**。

## [1.29.5] - 2026-12-30

### 修复: Linux 冻结包输入法被 PyInstaller GTK 钩子架空 (实机 KDE/Wayland)

用户主诉「Linux 版一直切不了输入法」, v1.29.2 / v1.29.3 两轮修复后装到机器上的
冻结包依旧只能打英文。本轮改为对**运行中的冻结进程**取证 (前两轮验证的是源码
运行), 定位到第三层原因:

- **取证**: 运行中的 GUI 进程已带 `GTK_IM_MODULE=fcitx5` (v1.29.3 的补设确实
  生效), 但进程里**一个 GTK 输入法模块都没加载** (im-fcitx5 / im-xim / im-ibus
  全无), `get_context_id()` == `gtk-im-context-simple`。对应用环境 48 个变量做
  留一法二分: 只有去掉 `GTK_EXE_PREFIX` 才恢复; 去掉 `LD_LIBRARY_PATH` 改用
  系统库照样坏 (与包内库文件无关)。
- **根因**: PyInstaller 的运行时钩子 `pyi_rth_gtk` 在**冻结进程**里无条件设
  `GTK_EXE_PREFIX = _MEIPASS`。GTK3 用它拼输入法模块表的路径
  `<prefix>/lib/gtk-3.0/3.0.0/immodules.cache`, 而包里只有 `lib/gdk-pixbuf`、
  没有 `lib/gtk-3.0` → strace 实证该路径 ENOENT → **模块表为空** →
  `GTK_IM_MODULE` 设成什么都没用, 退到 `gtk-im-context-simple`。把前缀改成
  `/usr` 或 `/` 也没用 (Debian 真实目录是 `/usr/lib/x86_64-linux-gnu`)。
- **为什么前两轮没修到**: v1.29.3 的「实测 get_context_id() 切到 fcitx5」只能在
  **非冻结**的源码运行里出现 (源码运行没有这个钩子), 而用户装的是冻结包。
  现有测试全是纯映射 + 源码级接线闸, 测不到冻结进程的运行时环境。
- **修法** (`_gui_linux_gtk_hook_fix` / `_gui_linux_gtk_hook_env`, 在
  `_gui_linux_ime_env()` 开头调用):
  - 钩子写入的值与 `sys._MEIPASS` 逐字相等才删 —— 这是钩子签名, 用户自设的
    `GTK_EXE_PREFIX` 不是这个值, 尊重不动;
  - 用户没设 `GTK_IM_MODULE_FILE` 时, 按候选 libdir (Debian 多架构 / lib64 /
    扁平 lib) 指向宿主机自己的模块表 —— 这是 GTK 的第一优先级查找项, 与前缀
    无关; 包内 libgtk 带的是构建机的编译期路径, 换发行版时靠它兜底;
  - 排在「显式设置 GTK_IM_MODULE → 尊重」的提前返回**之前** —— 显式设置的
    模块名同样需要模块表才解析得到;
  - pywebview 主窗口与 Chromium 降级两条启动路径都调用 `_gui_linux_ime_env()`,
    环境修正对子进程同样生效 (Chromium 路径未单独实测)。
- **影响范围**: 与桌面环境 / 显示协议 / 输入法框架无关 —— v1.29.0 起**所有**
  Linux 冻结包 (含 CI 出的 Release) 在 pywebview 路径下都丢失全部 GTK 输入法
  模块。另: 本地 tag `v1.29.3` 指向 `339b7b3`, 早于追补提交 `830072f`, 从该 tag
  构建的 Release 里没有 `_gui_linux_ime_env`, 第一个含它的 tag 是 v1.29.4。
- 回归: `tests/test_v1295_ime_frozen.py` (15 项) —— 纯函数 / 环境应用 / 顺序闸
  之外, 含一条**行为级**用例: 子进程模拟冻结环境 (GTK_EXE_PREFIX 指向没有模块
  表的目录) 跑真 GTK3, 先用**不修**的对照组证明模拟环境确实复现故障, 再断言
  修复后 `GTK_IM_MODULE=xim` 解析回 `xim`。该用例在 v1.29.4 源码上为红。
- **验证口径**: 输入法相关改动此后一律在重打后的冻结包上验收
  (`dist/NetPulse --gui`), 源码运行通过不算数。

## [1.29.4] - 2026-12-30

### 修复: GUI 一键安装 Npcap 改走官方安装向导 (实机反馈)

实机反馈: 点「一键安装 Npcap」必失败, 报「仅 OEM 版支持静默安装」。根因: 静默
安装 (`/S`) 是 **Npcap OEM 版专属参数**, 免费版安装器带 `/S` 只会弹报错框,
`_install_npcap()` 拿到非零退出码报「安装返回错误码」, 一键安装必失败。

- `_install_npcap()` 不再带 `/S`: 下载与完整性校验 (SHA256 基线 / Authenticode
  签名) 逻辑不变, 校验通过后直接拉起**官方交互向导**, 用户点完
  I Agree → Install → Finish 即装上。
- 成败以向导退出后的 `_npcap_installed()` 实测为准, 安装器退出码**不作判据**
  (NSIS 取消/失败码不统一; 向导已退出但没装上 → 如实报「向导被取消或安装
  未成功」, 不假装成功)。
- 等待上限: 安装器 300s → `NPCAP_INSTALL_TIMEOUT_S = 600` (向导由人工点击),
  GUI 监督超时 480s → 900s。
- 同步文案: 安装阶段提示「请在弹出的 Npcap 安装向导中点完 …」、GUI 初始/就绪
  提示、`--install-npcap-once` 帮助、CLI `--install-npcap` 入口、装维速查手册。
- 回归: `test_v1152_npcap_integrity.py` 新增三闸 (不得带 /S · 退出码不作判据 ·
  向导退出未装上如实报失败), `test_gui_npcap_install.py` 阶段文案闸。

## [1.29.3] - 2026-12-29

### Windows GUI 一键安装 Npcap 驱动

面向不懂命令行的现场装维：Windows 下未检测到 Npcap 时，GUI 主页与现场检测第 1 步
填写页自动显示黄色提示条和「一键安装 Npcap」按钮。点击后在后台线程发起安装：
当前已是管理员则进程内直接调 `_install_npcap()`；普通权限则经
`ShellExecuteW(runas)` 弹系统 UAC 框（用户只点「是」），拉起一次性子进程
`--install-npcap-once` 静默下载安装并立即退出（不进交互菜单、不弹控制台黑窗，
经状态 JSON 文件回报进度/结果）。接口立即返回、前端每 1.5s 轮询自动更新状态，
成功后清除 `_NPCAP_STATE` 的 wpcap.dll 失败缓存，无需重启 GUI 即可跑环回测速。
新增 `GET /api/npcap/status`、`POST /api/npcap/install`（均过 token 闸）。

### Linux 托盘图标 + 关窗转后台 (KDE 桌面集成,用户主诉)

用户反馈:NetPulse 不像其他程序一样在 KDE 状态栏(托盘)显示,看不到它是否还在
后台跑。根因:程序从未注册 StatusNotifierItem(托盘是应用主动注册才出现的,
pywebview 也没有托盘 API)。本次按用户拍板的「关窗转后台」语义实现:

- **托盘图标**(仅 Linux):`_gui_tray_create()` 走 AyatanaAppIndicator3 →
  StatusNotifierItem(Plasma 6 原生渲染,不走 KDE Wayland 已不支持的 XEmbed)。
  菜单:「显示主窗口」/「退出」。图标用安装器装好的 hicolor PNG 主题名,
  开发树回落 ICO 抽帧 PNG 绝对路径(`set_icon_full` 两者都认,实机探针验证)。
- **关窗转后台**:× = 收进托盘(`_hide_to_tray`),诊断/盯障不打断,不弹确认框;
  几何同时落盘(隐藏期被强杀也能按上回几何恢复)。**真退出唯一入口是托盘
  「退出」**;忙态退出复用既有 `_ask_and_maybe_close` 确认流(先亮窗再确认),
  不另写第二套确认。收托盘时停止(挂起)的所有关窗确认状态与托盘路径互不干扰。
- **降级硬契约**:`_gui_tray_create` 返回 None(缺 gir 包/非 Linux/初始化失败)
  → × 维持 v1.29.1 关窗确认流。绝不在无托盘的机器上开「关窗转后台」——
  × 收起来后没有任何退路,程序会变成隐形僵尸。Windows 托盘(NotifyIcon)未实现,
  同样回落。
- **二次启动激活补真**(v1.29.3):`_gui_activate_existing_window` 在 POSIX
  原先是空操作(只实现 Windows FindWindowW),窗口收进托盘后点启动器唤不回。
  现 POSIX 单实例锁文件写入持有者 pid,二次启动读 pid、经 /proc cmdline 验明
  是 netpulse(pid 回用防误伤)后发 SIGUSR1;前实例经 `GLib.unix_signal_add`
  在 GTK 主循环里收(Python 层 signal 在 C 循环里收不到)→ show+present。
  `_run_gui` 入口先把 SIGUSR1 置 SIG_IGN:内核默认处置是终止进程,浏览器回落
  形态没挂 GLib 处理器,激活码不得误杀。
- 测试:`tests/test_v1293_tray.py`(× 收托盘/托盘显示/空闲退出/忙退出确认与
  取消/无托盘降级/激活守卫/源码级接线闸);`test_v1280_desktop_shell.py`
  生命周期用例补托盘 mock,继续锁定降级流(v1.29.1 语义)。

### Linux 中文输入法追补:主窗口 (pywebview/WebKitGTK) 补上 IME 环境

v1.29.2 的「Linux 输入法修复」只修在**降级路径**上,用户实见的窗口没被修到,
KDE/Wayland 实机 (2026-12-29) 仍复现「应用里只能打英文」:

- **根因**:Linux 主窗口是 pywebview/WebKitGTK(`_gui_launch_webview`,
  `GDK_BACKEND=x11` 走 XWayland),而 v1.29.2 的 `_gui_linux_ime_args`
  (`--ozone-platform=x11`) 挂在 `_gui_launch_browser`(Chromium `--app`)——
  pywebview 起得来时该路径根本不执行。GTK 窗口的输入法走 **GTK IM 模块**
  选择链路,与 Chromium 启动参数无关;v1.29.2 当时只实机验证了浏览器路径。
- **故障链(本机实证)**:`GTK_IM_MODULE` 未设置时 GTK3 退到 **xim** 模块
  (`Gtk.IMMulticontext.get_context_id()` == "xim");而 `XMODIFIERS=@im=fcitx`
  指向的 fcitx XIM 服务器并不在跑(会话活着的是 ibus-daemon,fcitx5 装而
  未启)→ XIM 连不上 → 只能英文。同一会话 Qt 应用(`QT_IM_MODULE=ibus`
  由桌面设好)输入正常,表现为「只有这个应用切不了输入法」。
- **修法**:新增 `_gui_linux_ime_env()`:Linux 上 `GTK_IM_MODULE` 未显式设置时,
  扫描 `/proc/*/comm` 检测活着的输入法守护进程(fcitx5 → fcitx → ibus
  优先,`_IME_DAEMON_MODULES` 唯一来源),按实测补设 `GTK_IM_MODULE`;
  **主窗口与浏览器降级两条启动路径都调用**。用户显式设置过则尊重不覆写
  (同 `NETPULSE_CHROME_OZONE` 惯例);没有任何守护进程在跑则不动环境。
  QT_IM_MODULE 故意不补:Qt 应用由桌面负责设置。
- **验证**:补设后 `get_context_id()` 由 "xim" 正确切到 "ibus" / "fcitx5"
  (实机 KDE/Wayland,`GDK_BACKEND=x11` 同应用环境)。测试
  `tests/test_v1292_ime_webview.py`(映射纯函数 + /proc 扫描失败安全 +
  显式设置尊重 + 两条启动路径的源码级接线闸)。

## [1.29.2] - 2026-12-29

### 现场检测审核：外网测速与环回测速口径修正

交付一线装维前的审核结论：环回测速（终端→网关段）**已包含**在现场检测中（21 个
模块内，独占串行执行，一页版与完整版均展示）；外网测速存在若干影响「是否有效、
是否可信」的问题，本次修正：

- **GUI 现场检测原先不跑 Ookla 官方测速**：只有终端 `--site` 开启 `use_speedtest_net`，
  GUI（手册主用入口）没开，导致主路径只用国内镜像 HTTP 兜底值判达标。现 GUI
  `start_site` 与终端 `--site` 一致开启，且**改为自动选本地节点**（原先固定上海电信
  3633，跨省测速会把长途瓶颈算到客户宽带上；`--speedtest-node <数字ID>` 仍可手动指定）。
- **海外 Ookla 节点结果不再参与判档**（判级口径第 11 条）：探针早把海外结果标为
  `valid=False` 并注明「不代表本地宽带速率」，但判档/指标/图表三处都没读这个标志，
  跨境低速率照样成了「实测下行」并判未达标。新增 `_ookla_usable()` 统一判据；若
  国内 HTTP 源也失败、只有海外 Ookla 测通，报告写「未取到有效测速结果」。
- **HTTP 下行改为两个国内源各测一次取较高值**：原先第一个源下到 100KB 就返回，
  源侧限速会被误判成宽带不达标。两源各测值记入 `http.sources` 供追溯，曲线取
  最优源那一段；两源都失败才回落 Cloudflare 兜底。
- **「未达签约带宽」下沉到探针，消除同页自相矛盾**：原先只在网页卡片判 90% 达标，
  模块状态仍「完成」、健康分仍满分。现探针 `SpeedTester.detect(plan_mbps=...)` 在
  现场流程中接收签约带宽（结束后复原，不污染普通诊断），未达
  `SPEEDTEST_PLAN_PASS_RATIO`（90%，全仓唯一来源）时产出 `plan_speed_low` 发现项，
  模块状态转为「警告」，与一页版「未达标」一致。
- **一页版现场报告**：
  - 「上行实测」副标题原先读不存在的 `method` 键、恒显示「—」，现显示真实来源
    （Ookla 官方 / 国内运营商节点 / 国内测速节点）。
  - 环回行补两类信息：未检测时给出真实原因（未装 Npcap 等）；公网未达签约标准且
    环回可判读时，提示瓶颈是否在「本机到网关」这一段。
  - 达标阈值文案与判据共用 `SPEEDTEST_PLAN_PASS_RATIO`；标题「测速不达标 12%」改为
    「测速未达签约带宽 (达成率 12%)」，消除歧义。
- **现场准备与超时预算**：终端现场流程开始前若未检测到 Npcap，提前提示环回将无法
  执行及安装命令（原先跑完 5–10 分钟才在报告里看到「未检测」）；`speedtest` 模块
  超时预算 180s → 240s（新增 Ookla 与双源后慢链路容易超 180s 被记超时扣 10 分）；
  终端流程说明耗时由「2~3 分钟」改为与实际相符的「5~8 分钟」。
- 同步更新 `docs/manual/site-check-guide.md`（补 Npcap 准备、测速/环回怎么看）。
- 测试：`tests/test_v1293_site_speed_review.py`；golden 基线中「上行实测」副标题由
  恒错的「—」更新为正确来源标签。

### 报告审核：判断与论据一致性、明细完整性修正

用真实探针数据生成报告并用 Chrome 无头打印 PDF 实测版面后，修正以下客户报告问题：

- **一页版明细表「重点指标」列字段错配**：原 `_fmt_kpi_for_detail` 读取了一批探针里
  不存在的键（`web.ttb_ms`、`nattype.type`、`dns.items`、`mtu.path_mtu`、`proxy.detected` 等），
  导致 DNS、网页、MTU、外网、环路、ARP 等重点指标**整列空白**，且开着系统代理也会写「无」。
  现全部改为真实探针字段（与 `_metrics_*` 同源），并补齐环回、TCP 连接、网口协商速率、
  多出口等指标分支；「未检测」状态不再显示成含义模糊的「—」。
- **海外 Ookla 结论与指标自相矛盾**：上一轮 `_metrics_speedtest` / 判档已改用
  `_ookla_usable`，但 `_verdict_speedtest` 漏改 —— 海外节点时结论行仍写「Ookla 8.3 Mbps」
  而指标行写「268.4 Mbps」。现统一；海外结果只在括号里作为附注参考。
- **主要发现漏严重问题、拿豁免卡凑位**：原 `if rcs:` 分支只列根因 `rcs[:4]`，完全忽略
  模块级异常与超时（`_present_module` 注入的超时 issue），并额外追加无模块名、无内容的
  「豁免项显示异常(不计分)」灰卡。实测「D 级 58 分、下行仅 3.2 Mbps」时主要发现只有 TCP
  重传率+豁免卡。现改为根因 + 未被覆盖的模块问题 + 机房待整改提示按严重度合并排序取前 5 条，
  模块问题附真实 `action` 建议；删除该豁免灰卡（豁免说明保留在分数下方注释里）。
- **headline 与全局状态脱节**：原先没填签约带宽或测速源失败时恒写「网络检测完成」，
  实测 0.0 Mbps 也因 `or` 链落入 None 分支写成「网络检测完成」，F 级 36 分+多项超时同样如此。
  现结合异常模块、健康分等级与未测成数给出结论（如「网络存在异常 · 测速未达签约带宽」、
  「N 项未完成检测 · 现有结果仅供参考」），无异常全测成时保留「网络检测完成」。
- **KPI 卡片判据与阈值修正**：
  - TCP 重传率原先写死 `>2%` 且写「<2% 优」，与 `THRESHOLDS['tcpstats']`（warn=1%, err=5%）
    冲突；且 `0.0` 被 `or` 吞成 None 显示「未测到」。现阈值同源并注明「开机累计」口径。
  - 网关延迟在「丢包 22%」旁写「优秀(<10ms)」，改为丢包超阈值时写客观描述「延迟很低」等。
  - 等级文字颜色原先硬编码琥珀色，A 级/F 级都是黄字，现与圆环 `score_color` 同色。
  - 实检计数原先恒写「实检 {total} 项」（未测成也算实检），现区分实检出结果数、超时数、未检测数；
    右上角「现场检测 N 项 · 实检 N 项」改为如实写 `实检 {n_ran} 项`。
- **文字截断与专业细节**：`_brief_clip_smart` 优先在标点处收尾、避免切断 IP/单词、回退未闭合
  括号；根因建议清洗（去 `1. ` 序号、压缩多 DNS IP 枚举、`netpulse --monitor 600` 命令行转
  成中文「盯障」功能描述）；环回摘要行消除「高于使用侧 xxx」歧义并精简重复后缀；报告编号精确
  到时分（`YYYYMMDD-HHMM-SC`，区分同日多次上门）。完整版补 `::details-content` 打印 CSS
  兜底，确保禁用 JS 时另存 PDF 也展开全部折叠卡片；`HEADER_MAP` 补 ping 子表常见键中文表头。
- 测试：新增 `tests/test_v1293_report_audit.py`（14 项），更新 golden 基线。

### 修正 · 现场检测「选项 6」编号错误

- **客户交付物上写着「选项 6 · 现场检测报告」，但现场检测实际是终端菜单 [5]**：
  v1.26.0 场景区腾出键位后工具区重排为 5/6/7/A（原 6/7/9/A），**现场检测 = [5]**，
  **[6] 是持续盯障**。报告模板与设计稿沿用了重排前的旧编号，客户拿到报告按 6 去找
  却找不到入口。现从一页客户报告里去掉这个编号，只留「现场检测报告」—— 客户交付物
  不该暴露终端菜单键位，也不该写一个与实际矛盾的编号。
  历史 CHANGELOG 条目（v1.14.x 的「现场检测模式 (选项 6) 一页报告」）是当时的记录，
  保留原样不改。
- 同步校正代码注释与设计稿（`design_ref/report_templates/模板D_现代仪表盘风.html`、
  `design_ref/README.md`）里的同一处旧编号。

### 现场检测模块 v1.29.2（使用手册 + 15 处问题修复）

**Linux 中文输入法（用户主诉：只能英文输入）**
- **Wayland 下 Chromium 走原生合成器，IME 等于没有**：Wayland 会话里 Chromium 默认走
  原生 Wayland 后端，而它的输入法协议 (`zwp_text_input_v1`) 只有 weston 一家实现，
  GNOME/Mutter 没有 → `GTK_IM_MODULE` / `XMODIFIERS` 全被绕过，输入框只能打英文。
  这不是页面问题，是浏览器进程启动参数选错了合成器后端。现自动追加
  `--ozone-platform=x11` 强制走 XWayland（用 XIM/GTK IM 模块，fcitx5 / ibus 均可接管）；
  无 `DISPLAY` 的纯 Wayland 环境不加（否则窗口起不来）；用户可用
  `NETPULSE_CHROME_OZONE` 覆盖。实机验证：wayland 后端 X11 窗口数 0，x11 后端 1。
- **组字中提交会把拼音写进客户报告**：全仓原先零 IME 处理，中文组字过程中
  `input.value` 是拼音串，此时点「开始检测」→ 客户名以拼音进报告。现加
  `compositionstart` / `compositionend` 状态闸，组字中不参与「是否为空」判定，
  且提交前拦下并提示。

**现场检测 UI**
- **「填写信息」返回按钮不显眼、位置怪**：原为 12.5px 灰字 `.g-link`（白底对比度
  约 2.6:1，低于 WCAG AA 的 4.5:1）、无箭头、文案只写「返回」，却是整个 site 视图
  唯一的退出路径。现改为藏蓝「← 返回主页」，与 monitor / modules 视图对齐。
- **机房核对面板没有任何出口**：客户名填错只能带错名字出报告，或杀掉程序重跑
  5–10 分钟。现补「← 返回主页」。
- **步骤条是死的**：全仓零 JS 写 `.g-steps`，永远停在第 1 步；且它原先在 `#site-wizard`
  内部，`showSiteCheck()` 隐藏向导卡时步骤条跟着消失 —— 偏偏第 3 步最需要它。
  现提到 `#view-site` 共用层，新增「已完成」态（设计稿第 5 节即有 done 态），
  四步实时流转。
- **禁用按钮无视觉区分**：客户名未填时「开始检测」仍是满血藏蓝底白字 + 手型光标，
  用户看不出它被禁用。现补 `.g-btn:disabled` / `.g-btn2:disabled` 规则。
- **中文输入带红色拼写波浪线 / 可能自动填上一单客户名**：`type=text` 默认
  `spellcheck=true`，且缺 `autocomplete` 时 Chromium 启发式可能命中。现三个文本框
  统一关拼写检查与自动填充。
- **备注是单行 input**：长描述装不下，且报告侧会截断到 90 字而用户不知情。
  现改多行文本框 + 实时字数计数（上限 200 字）。
- **忙状态显示成「启动失败」**：409 返回 `{ok:false, reason:"busy"}` 无 `err` 字段 →
  `r.err` 为 undefined 一律显示「启动失败」，用户会反复点按钮。现按模块面板
  (`mpRun`) 的既定契约分诊显示真实原因。
- **POST 无 `.catch`**：服务不可达时 promise reject，页面毫无反馈、按钮保持可点，
  用户以为程序卡死。现两处补错误提示。
- **部分交付物生成失败被静默吞掉**：PDF 生成失败（无 Chromium）是最常见的部分失败，
  原先 `r.ok` 为真就完全不看 `r.err` → 客户拿不到纸质报告而用户毫无感知。现明确提示。

**现场数据丢失（客户交付物）**
- **一页客户报告多项待整改只保留最后一项**：`bad_row` 是单变量覆盖式赋值，每遇一项
  「待整改」就覆盖前一项，且该分支不往 `site_rows` 里 push → 表头写「3 待整改」、
  正文只列 1 条，另外 2 项凭空消失。brief_v2 正是交给客户的一页报告 + PDF 源文件，
  丢整改项 = 商用风险最高。现改为列表累积，A4 高度锁下取前 4 条 + 「另有 N 项待整改
  详见完整报告」。
- **完整版报告完全不渲染任何现场数据**：客户名、检测时间、签约带宽、机房 6 项、
  现场备注在完整版里一个字都没有（关键字扫描 0 命中）。而完整版的定位正是
  「带回 / 上传专家会诊」—— 专家最需要的恰恰是现场环境信息。终端与 GUI 共用这一
  渲染器，不是 GUI 独有。现新增「现场检测信息」区块。
- **屏幕报告与文件报告口径不一致**：屏幕版只显示已勾选项，PDF 显示全部 6 项（含
  未检查）。现统一为全部 6 项。
- **内部英文字段名泄漏**：`meta_manual` 的键名是服务端内部字段名，屏幕报告显示成
  「customer 张伟 · tested_at ...」。现做中文标签映射（客户名称 / 检测时间 / 签约带宽）。

**数据录入口径**
- **签约带宽「300」「300兆」「1G」被判为未填写**：报告侧正则强制要求 M/MBS 后缀，
  现场常见写法全部匹配不上 → 报告写「未填写签约带宽」且不做达标判定，用户全程
  无提示（服务端零校验）。现新增 `_gui_norm_plan` 统一归一化（判据只此一处，
  页面不判、服务端不另判），并在 `_begin` 之前校验（避免非法值把会话卡在「在跑」上）。
  报告侧兜底文案区分「压根没填」与「填了但识别不出」。**终端 `--site` 原先把原文
  直接传给报告层**（只有 GUI 走归一化），现一并归一化 —— GUI 与终端共用同一处判据。
  实测：终端输入「300兆」→ 一页报告写「签约带宽 300M」，不再误报未填写。
- **全未核对时的矛盾输出**：表头写「0 项 · 0 正常 / 0 待整改」却画了 6 个「未检查」
  格子。现补空态，与旧版 brief 口径对齐。
- **计数口径不一致**：表头「N 项」只数已勾选项，下方却画 6 格。现改为
  「已核对 N/6 项」。

**使用手册**
- 新增 `docs/manual/site-check-guide.md`：现场检测四步全流程手册，每步配真实界面
  截图（取自 v1.29.2 程序本体），含字段说明、判级口径、交付物对照、常见问题排查。

### 修复（v1.29.1 Linux 实机全量诊断报告审查）

- **MTU 标准载荷确认探测在 Linux 上失效**：二分探测已有 POSIX 分支，但 `_probe_path_mtu`
  的 1472 字节确认探测仍硬编码 Windows `ping -f -l 1472 -n 1 -w 2000`（Linux `-f` 是
  flood/preload，报 `cannot set preload to value greater than 3`；`-w 2000` 会等 2000 秒），
  导致报告误写「标准载荷复核不可通 (0/3 通过)」，真实 1492 路径还可能被误报分片风险。
  现确认探测与二分探测分平台，POSIX 走 `ping -M do -s 1472 -c 1 -W 2` 并共用
  `fits` 双语回包判据（含 `bytes from`）；新增 POSIX 确认探测行为锁 2 例。
- **代理检测 Linux 文案自相矛盾**：无 `winreg` 时 WinINET 恒读不到，仅环境变量代理有值，
  但结论仍写「系统代理开启且可用」，与指标卡「系统代理: 关」打架。现按实际来源命名
  （「环境变量代理可用」），Windows 原文案逐字不变。
- **DHCP 把工具受限写成探测结果并扣分**：非 root 时 scapy 报 `Operation not permitted`，
  旧版写「发现 0 个 DHCP 服务器 - 结果不完整」并扣 2 分、建议装 Windows 专属 Npcap。
  现新增 `scapy_blocked` 口径：信息级不升状态不扣分，结论写「完整检测未能执行 (抓包受限),
  仅读取当前 DHCP 配置」，建议平台化（POSIX 给 sudo 指引）。
- **测速与环回残留旧口径/Windows 术语**：测速指标卡「延迟(网关)」改为「延迟(外网)」并注明
  实测目标 `223.5.5.5`（与 Bufferbloat 同源）；Bufferbloat 旧兜底建议「观察网关延迟」同步
  改为外网；环回测速非 Windows 不再提 Npcap；`--port-target` 帮助文案澄清逗号仅用于同主机
  多端口、多主机须多次传参。

## [1.29.1] - 2026-12-24

### 新增（Linux 客户端移植，v1.29.0 全部改动随本版发布）

- **Linux 平台抽象层与 POSIX 采集适配**：`_is_admin` 走 `geteuid()`、`_relaunch_elevated` 给 sudo 指引（不抛不崩）、`_app_data_dir` 尊重 XDG_DATA_HOME、`_report_dir` 只读目录回退 XDG、`_find_pdf_browser` 走 PATH 探测、`_html_to_pdf` 非 Windows 不崩；ping / 网关 / DNS / 子网、ARP / 路由 / traceroute / TCP、IPv6 / 代理 / 接口枚举 / 二进制定位、DHCP 降级等全模块 POSIX 适配与真机集成收口，Windows 语义不变（平台行为锁 39 例，`tests/test_v1290_linux_port.py`）。
- **测速族平台化**：Ookla Speedtest CLI 与 iperf3 的 Linux 二进制名/查找链平台化，缺失时照旧降级。
- **Linux 打包、桌面集成与 CI**：`build_linux.sh`（PyInstaller 单文件）、`deploy/linux/install.sh`（用户级安装，无需 sudo）、`deploy/linux/netpulse.desktop`（用户级图标与桌面项）；`.github/workflows/release.yml` 增加 `build-linux` job，与 Windows 同 tag 合入同一 Release（`NetPulse-linux-x64` + SHA256）。
- **Linux 原生壳实机修复**：`_gui_icon_png` 抽 ICO 内嵌最大 PNG 帧绕开 gdk-pixbuf 不支持压缩 ICO 导致的 GTK 窗口崩溃（提取失败无图标启动）；POSIX 上 `GDK_BACKEND=x11` 默认值解决 GNOME/Wayland 下窗口不映射（尊重用户显式设置）。源码模式与冻结二进制双双实机确认原生窗口存在。

### 修复（GUI 与关窗模型收口）

- **GTK/Qt/Cocoa 后端关窗死锁（v1.29.1 重做）**：`closing` 回调跑在窗口库 UI 线程，旧实现在回调里调 `window.width` / `evaluate_js` / `create_confirmation_dialog` 会调度回 UI 线程等信号量导致死锁（空闲关窗卡在存几何，忙时关窗既不关也不弹框）。现 `closing` 只做纯内存判断并一律先取消关闭，几何保存 / 页面确认 / 销毁全部放到后台线程，最后经 `win.destroy()` 再触发一次 `closing` 放行；忙时确认走页面内设计语言确认框，点「仍要关闭」→ `/api/shutdown`（force）→ 服务端 `close_request` 销毁窗口（以 `staticmethod` 注入，避免绑成方法抛 TypeError）；页面不可用才回落原生对话框，`evaluate_js` 带超时，任何失败都不挡关窗。
- **原生 confirm / datetime-local 的引擎默认样式**：停止诊断、停止盯障与关窗确认统一改为 DOM 通用确认弹层 `askConfirm`（排队执行、Esc 取消、焦点落「取消」，文案经 `textContent` 落位）；现场检测「检测时间」改为文本框，格式由服务端 `_gui_norm_tested_at` 单一判据归一化（宽容分隔符、可只填日期补当前时分），校验前置到 `_begin` 之前，非法时间不再把会话卡在「在跑」。
- **机房核对分段按钮**：每项的选项由原生 `<select>` 改为设计稿三态分段按钮（正常绿 / 异常红 / 未查灰），哪些选项算异常由 `/api/scenarios` 下发的 `bad` 列表决定，与报告层同源，页面不自己判。
- **回归测试**：`test_v1291_gui_polish.py` +8 锁住时间归一化、校验前置、确认弹层锚点、关窗脚本与 `close_request` 描述符契约；同步更新 `test_gui_page.py` / `test_v1280_desktop_shell.py` 两处旧断言与 fake 以匹配新关窗模型；全量 **1630 passed**（skipped 25）。

## [1.28.2] - 2026-12-16

### 修复（代码审查收口）

- **Bufferbloat「空闲基线未测到」仍触发根因（模块说「无法判定」、根因说「严重」）**:
  v1.27.3 给探针加了空闲基线校验，但判据没传导到下游 —— 空闲 ping 全丢包
  （`idle_rtt=0` 只是占位）而负载下 ping 恰好可达时，`loaded − 0` 被当成真实
  增量：根因卡出 **CRITICAL**「Bufferbloat 严重 (等级 无法判定 (空闲基线未测到),
  延迟增加 150ms)」，指标卡写「空闲延迟 0 ms / 延迟增加 +150 ms」，一页版明细
  写「+150 ms」，证据层以 0.9 置信度记下 `bloat_ms`（已构造数据复现）。现新增
  单一判据 `_bufferbloat_unusable(res)`：模块判「无法判定」的三种情形（负载未
  建立 / 空闲基线未测到 / 负载下丢包 ≥50%）在**根因规则、证据、指标卡、一页版
  取值**四处同源 —— 不触发根因、不落 `bloat_ms` 证据，指标显示「未测到 / —」，
  一页版显示「无法评估」（负载下链路不可用一支原先同样会触发「严重」根因）。
- **独立测速页把延迟目标标成「网关」**: v1.27.3 把测速内联延迟改测外网
  `223.5.5.5` 后，「测试详情 → 延迟来源」仍写「网关 223.5.5.5」；现写
  「外网目标 … (空闲/负载延迟均对它测, 不是网关)」。
- **默认路由被 VPN/代理 TUN 接管时代理模块丢了「隧道链路」警告（v1.28.1 回归）**:
  v1.28.1 让 `_loopback_route_info()` 对 `Virtual=true` 的网卡一律返回 `None`，
  而它同时是 MTU / DHCP / Proxy / 链路速率的「默认出口唯一来源」—— TUN 真的
  接管默认路由时 Proxy 拿不到出口别名，只能给 info「未能确认默认路由是否走
  虚拟网卡」、徽章绿色「完成」（2026-12-16 同机实机复现）。现契约改为：虚拟
  出口**照样返回 route dict**（带 `virtual=True`，MAC 可能为空），能不能做二层
  注入由 `probe_loopback_v2` 判（文案唯一来源 `_loopback_virtual_egress_reason`，
  与 v1.28.1 逐字相同；选路口径不变，不绕过虚拟出口）。连带口径：
  - Proxy：TUN 出口恢复 warning「默认路由走虚拟/VPN 网卡 X」+ 徽章「警告」；
  - `_default_route_if_mtu()`：虚拟出口仍返回 `(None, "")`（TUN 的 NlMtu 常为
    9000，不是物理链路 MTU）；
  - `_dhcp_status_on_egress()`：虚拟出口归 `unknown`（隧道接口 `Dhcp=Disabled`
    不代表局域网没有 DHCP 服务器，否则 DHCP 检测会被当成静态 IP 整段跳过）；
  - LAN 模块二层嗅探：虚拟出口直接跳过，原因写「默认出口是虚拟网卡」，
    不再误报成「不在 Npcap 设备列表里」。
- **回归测试**: `test_v1273_review_fixes.py` +3、`test_v1281_loopback_tun.py` 按新
  契约重写 2 例并 +6、`test_v1181_upload_stall.py` +1；全量 **1583 passed**（原 1573）。

## [1.28.1] - 2026-12-15

### 修复（环回测速：虚拟隧道出口的报错文案）

- **默认出口被 VPN/代理 TUN 接管时误报「取不到默认路由出口 (本机是否有可用的
  默认网关?)」**: 实机挂着 sing-box TUN（`singbox_tun` ifIndex 66，`Virtual=true`，
  `MediaType=IP`，`MacAddress` 为空，默认路由 metric 0 压过以太网 256）时，
  `_loopback_route_info()` 因无 MAC 返回 `None`，`probe_loopback_v2` 只给通用
  文案 —— 实际上默认网关存在（172.18.0.2），只是虚拟隧道网卡不能做二层注入，
  现场被误导去查网关。
  现 `_loopback_route_info(reason_out={})` 把失败原因带回（返回契约仍为
  route dict 或 None，选路口径不变：**不**自动绕过虚拟出口改走物理口）；
  PowerShell 查询补 `virtual=[bool]$a.Virtual`（权威字段），文案区分：
  - 虚拟隧道网卡（无 MAC）：「默认出口是虚拟隧道网卡「singbox_tun」（无 MAC，
    无法做二层注入）；请退出 VPN/代理（关闭 TUN 模式）后重测」
  - 虚拟网卡（有 MAC）：「默认出口是虚拟网卡「X」（虚拟网卡无法做二层环回注入）；
    请退出 VPN/代理（关闭 TUN 模式）后重测」
  - 物理网卡无 MAC：「默认出口网卡「X」没有有效 MAC 地址，无法构造二层帧」
  - 取不到出口 IP/网关：维持旧通用文案（mock/未知失败路径兜底一致）。
  `probe_loopback_v2` 将具体原因写入 `error.message` 与 `metrics.reason`，报告层
  `_verdict_loopback` 显示「本次未测试 — <具体原因>」。新增
  `tests/test_v1281_loopback_tun.py` 8 例回归。

## [1.28.0] - 2026-12-15

### 新增（桌面应用壳：原生窗口 + 无黑框 + 单实例 + 窗口记忆）

- **原生桌面窗口 (`pywebview` → WebView2)**：`_run_gui` 先起原生窗口
  （标题 `NetPulse 网络诊断`、自有任务栏图标 `netpulse.ico`、`text_select`
  与浏览器一致可选中复制），页面仍是既有 `127.0.0.1` 本地服务 + SPA，探测
  引擎与报告层零改动。`import webview` 失败 / 非主线程 / 创建或启动异常
  → 返回 `"none"` 自动回落旧浏览器三级降级（Chrome/Edge `--app` → 默认
  浏览器 → 打印 URL），Win7/x86 老系统功能不丢；`--browser` 强制浏览器模式。
  默认窗口外框 1180×711（WinForms 含标题栏 31px → 客户区 1164×672，与浏览器
  `--app` 的一屏契约对齐）。
- **无控制台黑框**：`NetPulse.spec` 改 `console=False`（x64/x86 同为 windowed）。
  `_ensure_console_stdio()` 在终端启动时沿父进程链逐级 `AttachConsole`
  （PyInstaller onefile 多一层引导进程，`AttachConsole(-1)` 会
  `ERROR_INVALID_HANDLE`），再用 `CreateFileW(CONOUT$/CONIN$)` +
  `_WindowsConsoleIO` 重建 std 流（WriteConsoleW 路径，中文/符号不受代码页
  影响）；重定向/管道已有流原样保留（`--json > file` / 管道契约不变）；
  双击无控制台时 std 流兜底为 `StringIO`（Windows NUL 设备 `isatty()` 为
  True，不能用 `open(os.devnull)`）并置 `_NO_CONSOLE=True` → `_gui_wanted`
  无参数默认进 GUI。
- **单实例**：`_gui_acquire_single_instance()` 命名互斥体
  `Local\NetPulse.GUI.SingleInstance`（非 Windows 预留 flock 锁文件）；
  二次启动 `FindWindowW` + `ShowWindow(SW_RESTORE)` + `SetForegroundWindow`
  激活已有窗口后退出。CLI 分支不拿锁，已开 GUI 不影响终端 `--json`/诊断。
- **窗口几何记忆**：关窗写 `%LOCALAPPDATA%\NetPulse\gui-window.json`
  （`width/height/x/y/maximized`）。最大化时只记 `maximized=true` 并保留
  上次普通态尺寸/位置；非法 JSON/尺寸、越出虚拟桌面的位置逐项丢弃回落
  默认 1180×680 居中。
- **关窗收尾与 `/api/shutdown` 同口径**：原生窗口 `closing` 事件在诊断/盯障
  进行中弹确认（取消则返回 False 阻止关窗，保留窗口），确认后保存几何；
  `closed` 置停机事件；`_run_gui_main` 收尾统一 `save_resume_point_now()`
  （保留已测完项）→ `monitor.stop()` → 关服务。页面在 `?wv=1` 下跳过
  `beforeunload`/`unload` beacon，避免与壳层双弹窗/两条关闭路径抢跑。
- **依赖与打包**：`requirements.txt` + x64 Release 工作流加装 `pywebview>=5.0`
  （spec x64 打包期缺 pywebview 直接失败，防发出无壳 Release）；x86 构建
  不打包 WebView2 壳。spec 的 `datas` 增 `netpulse.ico` 供窗口图标使用。
  exe 体积约 20MB → 43MB（pythonnet + WebView2 托管 DLL）。

## [1.27.3] - 2026-12-15

### 修复（其余模块实机审查收口）

- **Bufferbloat / 测速负载延迟测的是网关（永远 0ms 判 A）**: 两处都
  `ping_host(get_default_gateway())` / `LatencyMonitor(网关)` —— 网关在 LAN 侧
  本地应答，不经过 WAN 瓶颈队列，实机空闲 0ms → 负载 0ms（load 16.8MB）判
  「A (优秀, 无 Bufferbloat)」，看不到任何 WAN 缓冲膨胀。现统一改用外网目标
  `BUFFERBLOAT_TARGET = "223.5.5.5"`（与 MTU/盯障默认外网目标同址）；
  Bufferbloat 新增空闲基线校验（全丢包/无应答 → 「无法判定 (空闲基线未测到)」+
  `idle_baseline_failed` warning + 备注红），不再把「没测到」当「无缓冲膨胀」。
- **默认路由出口仍有两套选路（M2）**: `_default_route_if_mtu()` 还在用
  `Get-NetRoute | Sort RouteMetric`，实机返回 `(1500, 'WLAN')`（WLAN 已断开），
  导致 linkspeed `egress_interface: "WLAN"`、MTU `egress_interface: ""`、盯障 MTU
  同源受影响。现 `_loopback_route_info()` 一并带回 `mtu`/`dhcp`
  （`Get-NetIPInterface`），`_default_route_if_mtu()` 改为直接复用，linkspeed/MTU/
  盯障出口恢复为「以太网」。
- **静态 IP 机器 DHCP 误报警告（M3）**: 以太网 `DHCP Enabled: No` 仍发 Discover、
  收不到 Offer 就 warning「DHCP 完整检测未收到任何 Offer, 结果不完整」。新增
  `_dhcp_status_on_egress()`（读 `Get-NetIPInterface.Dhcp`），Disabled 时
  `method="static"`、无 issue、结论「本机当前出口未启用 DHCP (静态 IP 配置),
  无需检测 DHCP 服务器」。
- **WiFi 0 BSSID 判「干扰等级: 正常」（M4）**: WLAN 关闭（netsh: powered down）
  或扫描失败时输出 0 个 BSSID 却写「干扰等级: 正常」且无提示。现
  `overall_interference`/`env_interference` 写「未检测」+ `wifi_not_scanned` info，
  summary/verdict 改为「未扫描到无线网络…无法评估干扰」，`_evidence_wifi` 不产证据。
- **虚拟网卡一票 warning 隧道链路（M5）**: 只要存在 Up 的虚拟网卡（本机
  VirtualBox Host-Only，无默认路由）就 warning「流量可能经 VPN 隧道, 各模块测得的是
  隧道链路而非物理宽带」，实际默认路由走有线。现按默认路由出口判定：
  占用出口才 warning，否则 info「未占用出口」；`_metrics_proxy` 同步展示出口，
  结果新增 `egress_interface` / `vpn_affects_egress`。
- **`--json` stdout 被依赖预检提示污染（M6）**: 缺 scapy 时 `ensure_scapy` 在
  stdout 改道（原在依赖预检之后）之前打印「scapy 未安装」两行，`json.loads(stdout)`
  直接失败。新增 `_precheck_dhcp_scapy()`：先 `_ensure_scapy()` 等预加载收尾；
  `as_json` 时临时改道 stderr + `force_non_tty=True`；`ensure_scapy` 新增
  `force_non_tty` / `message_stream` 参数。
- **回归测试**: 新增 `tests/test_v1273_review_fixes.py`（14 例）+ 更新
  `TestDefaultRouteIfMtu` / DHCP 现有用例，全量 **1544 passed**（原 1529）。

## [1.27.2] - 2026-12-15

### 修复

- **环回测速「没有数值」（2026-12-15 Simon 实机）**: 三处缺陷连锁导致 `loopback`
  返回 `网关未回送源目同址报文`，实际 `sent=0`：
  - **选路落到已断开网卡**: `_loopback_route_info()` 自己
    `Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric`
    只比 RouteMetric、不看网卡状态（本机 WLAN 已断开但残留默认路由 metric=0 压过
    有线 256）。现改为复用顶栏/其它模块同一套主用 IP + 默认网关
    （`_get_local_ip_independent()` / `get_local_ip()` + `get_default_gateway()`），
    再按本机 IP 反查适配器并要求 `Status=Up`；同时带回 `media_type`（无线判定改用
    适配器权威字段）与 `pppoe`。`_loopback_scope_auto()` 复用同一 route，不再自行
    按 RouteMetric 取默认路由。
  - **全零 MAC 被当合法值**: `Get-NetNeighbor` 对 Incomplete 条目返回
    `00-00-00-00-00-00`，旧实现只校验能否解析成 6 字节就返回，跳过 ARP 慢路径。
    现 `_loopback_valid_mac()` 拒绝全零 / 广播 / 组播 MAC，查询也排除 Incomplete 条目。
  - **发送失败被报成网关不回送**: `pcap_sendpacket` 全部失败（`sent=0`）时走到
    `frames<=0` 分支，报「网关未回送源目同址报文…不支持这种回程」。现区分：
    `sent=0` 报「二层注入失败（未发出任何帧）」；已发未回才报「网关未回送（已发出
    N 帧…）」；失败结果带 `sent/frames/send_errors/send_rc/interface/gateway/is_wireless`
    诊断字段与「改用有线网卡」提示。
  - **发送失败后空转整段采样时长**: `pcap_sendpacket` 失败仅 `break` 内层 for，外层
    while 继续以单包粒度重试。现记录发送错误数/返回码后立即退出该发送线程；另修正
    进度 `sent` 重复累加（`sum(sent) + n`）。线程 join 超时后不再 close 其正在使用的
    pcap 句柄（避免释放后使用）。
  - **判读口径（F6）**: `return_ratio < 0.7` 只说明网关只回送少数帧（`return_limited`，
    保留 `saturated` 兼容字段），**不等于链路被打满**。实测千兆有线 offered 789 Mbps、
    网关回送 12%、测得 95.8 Mbps 时，旧文案写「终端到网关这一段有瓶颈」并暗示查网线；
    现改为「终端↔网关往返吞吐仅 X Mbps（协商 N，占 R%）」，`limiter=beyond_nic/unknown`
    时明确「受限点在网关一侧（端口协商/回程转发/限速），不能仅凭此判定接入段带宽不足」，
    章节对照结论同步改写；`local_tx/local_rx` 才指向网线/网口。
  - **IP 白名单**: `_loopback_resolve_gw_mac` / `_loopback_route_info` 的 IP 插值统一
    走 `_safe_ip_literal`（AGENTS 判级口径第 5 条）。
- **回归测试**: 新增 12 例覆盖选路（拒绝 Get-NetRoute/要求 Status=Up/不校验非法 IP）、
  MAC 校验（全零拒绝→走 ARP 慢路径）、发送失败不误报且不空转、失败诊断字段、网关受限
  不归咎网线；全量 **1529 passed**（原 1517）。

## [1.27.1] - 2026-12-10

### 修复

- **测速模块四层判据不同源**（Ookla 与 HTTP 各取各的）: 国内 HTTP 源失败而 Ookla
  成功时, 结论行显示「Ookla 官方测速: ↓300 Mbps」, 待办清单却挂异常级
  「下载速率仅 0.0 Mbps, 接近不可用」, 终端进度行写「测速 (失败): ↓0.0 Mbps」,
  「预估宽带」还按 0.0 估成「不足 1 兆」—— 同一张卡上几个数字互相打架。现新增
  唯一来源 `_speedtest_eff_rates()`（Ookla 优先）, 探针 / 结论句 / 指标行 /
  待办清单 / 一页版 / 明细表 KPI 六处统一消费; `_issues_speedtest` 改为直接消费
  探针产出的 `issues`（无 `issues` 字段的旧结果走同判据兜底）。
- **上传速率的徽章阈值与判据不一致**: 指标卡写死「≥ 5 Mbps 才算正常」, 而发现项
  按 `THRESHOLDS` 的 warn=1 判 —— 1~5 Mbps 时指标行标橙却没有任何发现项、状态仍
  是「完成」。上下行徽章统一改读 `THRESHOLDS["speedtest"]`; 指标说明文案也改为
  由 THRESHOLDS 生成（原文案写「< 5 Mbps 警告, < 1 Mbps 异常」, 与实际触发的
  1 / 0.5 也不符）。
- **外网 / 缓冲膨胀的阈值各存三份**: 探针、报告层、根因规则、指标卡各写死
  5 / 1 / 150 / 500 / 30 / 100 / 50, 改一处不会跟。现分别收口到
  `THRESHOLDS["external"]`、`THRESHOLDS["bufferbloat"]["bloat_ms"]`
  （探针 / 报告层 / 根因规则 / 指标卡同源）; TCP 握手延迟线（500ms）与负载丢包
  线（50%）无对应 THRESHOLDS 项, 提为模块常量 `EXTERNAL_TCP_RTT_WARN_MS` /
  `BUFFERBLOAT_LOADED_LOSS_PCT` 共用。
- **外网探针里恒不可达的分支**: 「平均丢包 ≥ 5% 但 TCP 建连正常」这条分支永远走
  不到（平均丢包只在 unreachable 目标上统计, 大于 0 必然有不可达目标）, 且一旦
  走到就会在存在不可达目标时写「TCP 建连正常」。已删除。
- **抓包回调静默吞异常**: sniffer 回调里 `except Exception: pass` 让「已启动 + 0 包」
  与「抓不到包」在报告里长得一模一样。现计数并留住首个异常, 收尾时上报一次
  （不逐包刷屏）, 摘要块与盯障报告写明「另有 N 个包因回调异常未入缓冲」。
- **网卡错误计数的差分隐患**: 盯障采样的 `Get-NetAdapterStatistics` 没绕开 5 秒
  命令缓存 —— 采样间隔一旦短于 5 秒, 第二次读到的是第一次的值, 差分恒为 0。
  已加 `use_cache=False`。
- **两个测试文件的口径漂移**: `tests/test_v1260_scene_merge.py` 缺 `sys.path` 引导,
  文档化的验证循环下 23 个 v1.26.0 场景验收用例根本不执行（假覆盖）;
  `tests/test_pcap_capture.py` 里「标记文件在就不再问」的断言是 v1.15.2 之前的
  行为, 且结果随运行环境（TTY）漂移 —— 前者补引导, 后者改为断言「旧格式标记
  必须重新征求授权」。

### 清理

- 删掉 7 处零引用死代码: `_ipconfig_get` / `_pcap_count_only`（注释声称热路径在用,
  实际是内联的另一套）/ `ModuleMeta` / `STATUS_ZH_KEY` / `STATUS_KEY_TO_STATUS` /
  `SPEEDTEST_LIB_AVAILABLE` / `_VIRTUAL_IFACE_KEYWORDS`; 连带删掉仅被 `ModuleMeta`
  引用的 `RiskLevel` / `_RISK_ZH`。
- golden 基线随变更重新 bless（测速「上传」指标说明一行 + 盯障报告页眉版本号
  一行）, 其余基线逐字节未变。

## [1.27.0] - 2026-12-02

### 新增

- **对端识别（无 IP / 异网段）· 三层采集**（本轮主线, 需求见 `docs/spec.md`）:
  现场装维最常问的「我这条线的对端是什么设备」此前答不上来 —— 对端没有 IP
  （哑交换机 / AP / 光猫）时 ARP 表里根本没有它; 对端在异网段时本机看不到它的
  MAC。现有代码即使拿到 MAC 也只当一串字符, 从不做厂商与角色判断; 环回测速的
  对端判定 (`_loopback_scope_auto`) **只认 PPPoE**, 否则一律「默认网关（类型未知,
  可能是家用路由器）」。现按三层补齐:
  - **层 1（免权限）**: 网关 MAC 走权威字段 `Get-NetNeighbor`（取不到回落
    `arp -a`）→ 既有 `_oui_vendor()` 出厂商 → 新增 `_VENDOR_ROLE` 表给**厂商角色
    倾向**（consumer / enterprise / unknown）。取不到网关 MAC 就写「未取到」,
    不猜。
  - **层 2（管理员 + Npcap）**: 用既有原生 pcap 层被动嗅探 **LLDP / CDP**
    （ethertype `0x88cc` / `0x9093`，BPF 同时放行 ARP 与 DHCP 67/68），
    解析**手写实现、不依赖 scapy**（`scapy.contrib` 属可选安装，项目另有
    `--no-scapy` 模式）。LLDP/CDP 由交换机 / AP / 光猫周期性广播, 自带设备型号、
    端口名与管理地址 —— **没有 IP 的哑设备只有靠它才能发现**。采样窗口默认
    35 秒（必须**大于** LLDP 的 30 秒周期才保证覆盖 —— 窗口正好等于周期时相位
    不利就可能一帧未捕获）, `NP_L2_SNIFF_WINDOW` 可调、`0` 关闭；窗口会被压到
    `lan` 模块超时预算内（120 秒）并**说明**被压；帧读取在独立线程进行,
    与 ARP / OUI 采集并行, 模块总耗时 ≈ max(窗口, 其余采集耗时)。
  - **层 3（可选, 默认关闭）**: `NP_PEER_GEO=1` 时对**采集到的公网 IPv4** 复用既有
    `get_ip_geo()`（ipwho.is）查归属; 私有 / 链路本地 / 组播 / 回环地址一律不发;
    实际发出请求时按既有披露机制写明发了几个 IP、用的哪个域名。
- **环回测速的对端标签不再只有「类型未知」**: 新增唯一来源
  `_loopback_peer_label()`, 五档 —— ① `scope == access` →
  「运营商接入侧（PPPoE 拨号会话确认）」; ② 有自报型号 / 设备类型 →
  「默认网关（<型号>，<厂商>）」; ③ 仅厂商倾向 consumer →
  「默认网关（厂商 X，厂商倾向消费级；无型号证据，疑似家用路由器）」;
  ④ 厂商是企业级 / 未知 → 「默认网关（厂商 X，厂商倾向企业级|未知；无型号证据）」
  （**绝不说「家用路由器」** —— 同一行下面就摆着厂商证据）;
  ⑤ 完全没有厂商证据 → 保持既有「默认网关 (类型未知, 可能是家用路由器)」
  **逐字不变**。`lan` 与 `loopback` 两个模块共用这一个来源, 终端 / 报告 / GUI
  三处文案逐字相同。
  **`scope` 语义与达标判定不变**: 仍只有 PPPoE 拨号会话确认才算接入侧,
  新证据不改写 `scope`, 也不影响「达标与否只在确认对端在接入侧时才给」。
- **`lan` 模块的多网段邻居不再被整条丢弃**: 子网过滤原按 `get_local_ip()` 的网段
  一刀切, 第二块网卡的邻居全部被静默过滤掉。现按**本机全部 IPv4 网段**
  （`Get-NetIPAddress` 取所有地址与真实 prefix）过滤, 异网段条目保留并标注
  来源接口与网段归属（同网段 / 异网段）—— 异网段不是故障, 不报成问题。
- **`lan` 模块指标行新增「接入设备 N 个（型号识别 M 个）」**: 只给结论数字,
  设备明细进技术附录的邻居表（列名走 `HEADER_MAP` 中文表头）。
- **层 2 的状态说明在终端可见**: 「未执行（缺管理员 / 缺 Npcap）」「采样窗口 N 秒
  内未捕获到二层通告」「本层已关闭」都进 `issues` 的 **info 级**条目 —— 终端只打
  `issues`, 放 `disclosures` 终端就看不到, 等于「没跑」与「跑不到」都不可见。
  info 级不进「需关注」计数, 不升状态、不扣分。
- **`lan` / `loopback` 的新字段已进 JSON schema**
  (`schema/netpulse-result-v1.2.json` 的 `tech.raw_results`): 邻居、对端身份、
  嗅探状态各有明确契约, 由 `tests/test_schema_export_consistency.py` 双向锁住。

### 修复 / 边界

- **「未捕获到」一律不写成「没有」**: 采样窗口内没抓到二层通告时, 指标行**不出现**
  「接入设备 0 个」（会被读成「没有接入设备」）, 改由 info 级条目说明
  「不代表没有接入设备; 交换机 LLDP 周期通常 30 秒, 可调大窗口重试」。
- **企业级厂商不再被说成「家用路由器」**: 网关厂商是企业级（华为 / 中兴 / 新华三
  等）时, 对端标签写「默认网关（厂商 X，厂商倾向企业级；无型号证据）」——
  同一行下面就摆着厂商证据, 再说「可能是家用路由器」是自相矛盾。
- **CDP 帧按规范解析**: TLV 类型号以 CDP 规范为准（`0x0001` Device ID /
  `0x0002` Addresses / `0x0003` Port ID / `0x0004` Capabilities /
  `0x0005` Software Version / `0x0006` Platform）。初版把 `0x0003` 当 Platform、
  `0x0004` 当 Port ID、地址用 `0x0016`, 真实 CDP 帧会被解析成
  「端口名当型号」。LLDP 侧补齐 Port Description (TLV 4) 与
  System Capabilities (TLV 7)。
- **二层帧解析的三处长度语义按规范修正**（独立验证连查三轮才挖干净）:
  ① **CDP 的 length 字段含 4 字节 type+len 头**（值长 = len − 4）——
  当成值长会让每个 TLV 多读 4 字节, 型号 / 端口名 / 管理地址全部串味;
  ② **CDP Addresses 的值前面有 4 字节地址个数**（`!I`）—— 漏跳则真实 CDP
  设备的管理地址一条都取不到, `mgmt_same_subnet` 与异网段标注随之全废;
  ③ **LLDP 的 TLV 头是 2 字节**（7 位类型 + 9 位长度）—— 当成 3 字节读,
  整帧错位; 且管理地址的「地址串长度」**含子类型那一字节**（IPv4 = 5）。
  解析用例也改成按规范造帧, 并新增**用 scapy 造的规范帧做交叉验证**的两个用例
  （原先照实现造, 把错误一起锁进了基线）。
- **公网归属判定改用 `is_global`**: Python 3.13 的 `is_private` **不包含**
  100.64.0.0/10（运营商 CGNAT 段）—— 只判 `is_private` 会把 CGNAT 地址当公网
  发给第三方。现在私有 / CGNAT / 链路本地 / 组播 / 回环一律不发。
- **自报文本不进属性值**: 指标卡的 `title` / `data-hint` 里此前会带
  `peer.evidence`（内含设备自报的系统名）。现「对端」指标用固定文案覆盖
  title, 且 `evidence` 只写来源类型（`LLDP 自报` / `CDP 自报` /
  `网关 MAC 的 OUI 厂商 (X)`）, 自报文本一律只进文本节点。
- **异网段对端的 MAC 本机物理上不可见**（ARP 不跨路由）: 本轮**不做**任何
  「跨网段认 MAC」的承诺, 跨网段信息只来自设备**自报**的 LLDP 管理地址。
- **LLDP / CDP 只到直连邻居**, 不穿透交换机 —— 答不了「再往上一跳是什么」。
- **层 2 只在 `lan` 模块采集**: `loopback` 不自己抓包（抓包会干扰吞吐测量）,
  而是读**同一次运行内**的进程内缓存 `_L2_SNIFF_CACHE`（同网卡只嗅探一次,
  TTL 300 秒, 读时也判 TTL）。该缓存不落盘、不跨进程、读不到就降级,
  **不是** `LAST_RUN` 那种跨轮次全局依赖。故 `loopback` 单独跑时对端标签最高落在
  「厂商倾向」档; 同批次跑 `lan` 才能拿到自报型号档。
- **自报文本一律按不可信输入处理**: 设备型号 / 系统名 / 端口名只进 HTML **文本节点**
  (`_html_esc`), **不进任何属性值**（AGENTS.md「报告渲染」节铁律）。
- **厂商补查披露沿用既有通道**: 网关厂商在线补查复用 `_oui_vendor_online()` 与
  `NP_NO_ONLINE_OUI` 开关, 不新增外发通道; 实际发出请求时按既有 `disclosures`
  机制披露。
- **报告层不再有第二份对端条件表达式**（第二轮独立验证阻断项）: 客户报告的环回
  章节原先硬编码「默认网关类型未知, 可能是家用路由器」, 于是同一页会同时出现
  「默认网关（S5720，Huawei）」与「可能是家用路由器」两句自相矛盾的文案。
  现该说明只消费 `scope_label`（`_loopback_peer_label()` 的唯一产出）。
- **二层邻居的厂商补查不再是死代码**: 补查原先排在嗅探线程收尾**之前**, 那时
  邻居表还是空的 —— 二层通告邻居的厂商永远查不到。现改为先收线程、再统一补查
  （ARP 设备与二层邻居仍合并为同一批请求）。
- **厂商未识别时不再写未经核实的断言**: 原先只要「本轮没发出补查请求」就写
  「未启用在线补查」, 而前缀命中进程内缓存时本轮本就不发请求（实为「查过但未
  收录」）。现区分「在线补查已关闭（`NP_NO_ONLINE_OUI=1`）」与「在线补查也未
  返回厂商」。
- **带 VLAN 标签的广播帧不再漏采**: ARP / DHCP 帧解析改走 `_l2_payload()` 剥
  802.1Q 标签（原先固定读 `frame[12:14]`，带标签的帧整帧丢弃）。
- **公网归属按去重后的 IP 计数**: 同一管理地址出现在多条邻居记录里时只查一次,
  披露里的「N 个公网 IP」不再虚报。
- **厂商名显示不再「括号套括号」**: 显示用短形（去掉「…（华为）」这类尾部括注）,
  角色判定仍按原始厂商名。
- **环回的隐私披露不再占发现项位**: 披露（如网关厂商在线补查）原先被塞进环回模块的
  发现项, 于是进了待办清单 —— 等于给客户多列一条「要处理的事」, 也让环回模块的
  发现项条数随网络状况变化（在线补查发没发请求, 取决于进程内缓存冷热）。
  现披露不进发现项, 改为出现在**环回章节的说明**里与 raw JSON 里。
  （`lan` 模块的厂商补查披露沿用 v1.20.0 既有口径, 本轮不变。）
- **邻居表三列补上中文表头**: `port_description` / `software_version` /
  `capabilities` 原样显示英文, 现为「端口描述 / 软件版本 / 设备能力」。
- **管理地址异网段不再只写「否」**: 该列改为「否（异网段）」, 让读者不用反推。
- **空邻居表不再渲染成裸 `[]`**: 技术附录里没采到邻居时什么都不渲染
  （`[]` 既没信息, 又像在报告「采集到 0 个」）。
- **二层能力位图按规范修正**: CDP Capabilities 的位序原先**整体错位一位**
  （0x04 当 Switch、0x08 当 Host……），报告会把一台 Cisco 交换机写成
  「host, repeater」；现按规范（0x01 Router / 0x02 TransparentBridge /
  0x04 SourceRouteBridge / 0x08 Switch / 0x10 Host / 0x20 IGMPCapable /
  0x40 Repeater）。LLDP 侧同步按 802.1AB-2016 校正 bit5 之后的位名
  （Telephone / DOCSIS / Station Only / C-VLAN / S-VLAN），并注明取的是
  「支持位」（TLV 7 前 2 字节）。
- **`lan` 与 `loopback` 的对端标签分工写进 spec**: `lan` 写**设备身份**
  （厂商 / 型号）, `loopback` 写**接入侧归属**（PPPoE 确认时「运营商接入侧」）——
  两句话可以同时成立, 不算自相矛盾。`scope` 只由 `loopback` 判一次
  （`lan` 不重复跑 PowerShell, 也避免两处判定不同步）。

### 测试

- 新增 `tests/test_v1270_peer_id.py`（102 例）: LLDP / CDP / ARP / DHCP 帧解析
  （**按规范构造真实 TLV 号与 Addresses 计数前缀**, 并用 **scapy 造的规范帧
  交叉验证**, 不照着实现写）、**抓包主循环 `_l2_sniff`**（打开网卡 / 设 BPF /
  读帧 / 窗口截止 / 句柄关闭）、能力位图、设备类型关键词判定、厂商角色倾向、
  `_loopback_peer_label` 五档、环回 `scope_label` 单一来源、层 2 降级
  （缺管理员 / 缺 Npcap / 窗口 0 / 预算压窗）、层 3 开关与私有/CGNAT 地址不发、
  多网段邻居保留、报告呈现（接入设备指标行 / 邻居表 / 自报文本转义与**属性值
  零泄漏** / 待办不新增条目）、schema 契约、调试包脱敏；
  第二轮补: 报告层单一来源（阻断项）、二层邻居厂商补查顺序、在线补查措辞、
  VLAN 标签帧、厂商短形、归属 IP 去重；第三轮补: CDP Addresses 计数前缀、
  邻居表中文表头、异网段措辞、空邻居表；第三轮后补: CDP length 含头、
  LLDP 2 字节 TLV 头、scapy 交叉验证；第五轮后补: 能力位图、抓包循环。
- 回归: `py -3.13 -m unittest discover -s tests` 全绿（1415 + 102 = 1517 例）。

## [1.26.6] - 2026-11-30

### 修复

- **判读口径横向修正**（21 条需求 / 49 条验收, 见 `docs/judgement-audit-2026-11-30.md`）:
  一页版把「测速工具失败」渲染成「宽带实测 0.0 Mbps」并判「达标 0.0% · 未达标」
  （工具失败被写成链路结论）→ 改为「— Mbps + 未测到 (测速源失败)」; D-21 把
  「证书即将到期」写成「证书偏慢」→ 独立成项; dhcp 的 scapy 降级只写 errors、
  徽章仍绿 → 补 warning 级 issue; hosts 知名域名子域匹配放大误判面 → 子域指到
  内网降为「可疑」; 无 tcpstats 数据时 brief_v2 不再写「出口重传率 — % 正常」。
- **golden 基线随变更重新 bless**（brief_v2 重传率 delta 一行 + 页眉版本号一行）,
  其余基线逐字节未变。

## [1.26.5] - 2026-11-30

### 修复

- **环回测速把「没压满链路」写成「已达本工具测量上限」**（Simon 实机反馈）:
  千兆有线链路上测出 58.3 Mbps, 报告并排写「对照网卡协商速率 1000 Mbps ·
  已达本工具测量上限, 实际能力可能更高」。两句此前共用一条分支 ——
  `at_ceiling`（实测 ≥ 800 Mbps）才是工具上限; `load_limited` 是这一轮工具施加
  的负载不够（发送端为 8 个 Python 线程, CPU 被抢时实测只压到 457~532 Mbps,
  判定门槛 400 Mbps）, 测得值只是下限。现在按判读类别分家
  （`_loopback_verdict_kind`, 五处渲染同一来源）: 达上限保留原文; 有线未压满写
  「未压满链路 (只施加 X Mbps), 测得值是下限」; 无线文案不变; 实测/协商 ≥ 80%
  （如百兆链路跑出 94 Mbps）不再加标注。
- **未压满的结果不再显示成绿色「完成」**: 徽章改中性蓝「未压满」（状态值不变,
  与 IPv6「提示」同一机制）, 并产出信息级提示项「关闭占用 CPU 的程序后重测」
  进待办数据与模块详情（不进顶部需关注、不扣分）。
- **已确认瓶颈时状态改「警告」**: 此前探针恒返回「完成」, 同一份报告里发现项说
  「这一段有瓶颈」、徽章却是绿色。健康分口径不变（环回仍在豁免名单）。
- **瓶颈发现项按网卡驱动计数给归因**: 采样前后各读一次出口网卡的丢弃/错误
  计数（`_loopback_nic_stats`, 绕过 5 秒命令缓存）。本机收发无丢弃无错误而网关
  回送率低 → 「更可能是网关一侧（端口协商/回程转发）」, 建议先查网关/交换机端口;
  本机发送侧或接收侧有计数 → 保留先查本机网卡/线缆; 取不到计数 → 保守文案。
  实测依据: 本机发出 47.6 万帧、驱动 0 丢弃 0 错误, 网关只回送 17.6%,
  旧文案却把「检查网线与水晶头」排在第一条。
- **没压满时自动补测一次**（3 秒, 取施加负载高的一轮）: 结论曾随 CPU 负载在
  「未压满」与「有瓶颈」之间翻转（同机几分钟内两个分支都出现过）。模块超时
  基数 30 → 45 秒。
- `run_ps` 新增 `use_cache` 透传。
- **`linkspeed` 与盯障读的是不存在的网卡属性名**（环回同类缺陷的收尾）:
  `Get-NetAdapterStatistics` 没有 `SentPacketErrors` / `SentDiscardedPackets`
  这两个属性, `Select-Object` 选了不存在的属性名 PowerShell 不报错、取值为空 ——
  发送侧计数恒为 0, 于是「网卡错误暴增」（盯障）与「网卡收发错误」（linkspeed）
  这两条链路层硬证据**永远判不出来**。改用真实属性名
  `OutboundPacketErrors` / `OutboundDiscardedPackets`。这类缺陷的特征是
  「数据恒为 0 = 判据永不触发」, 比崩溃更难发现。
- 测试: `tests/test_v1190_loopback.py` 更新 4 处固化旧文案的断言, 新增 33 例
  （文案分家 / 状态与计分 / 归因 / 补测 / 计数读取 / 脏值容错 / 超时）;
  `tests/test_v1110_nic_burst.py` 桩数据改用真实属性名并新增属性名闸 2 例;
  golden 基线只有盯障导出的版本号一行随版本同步变化。
- 独立验证 (干净上下文) 结论「通过, 无必须修复项」; 其提出的 2 条建议与
  2 条观察项一并处理（渲染路径脏值保护 / 达上限不补测 / 章节结论原因过转义 /
  文档基线数字更正）。

## [1.26.4] - 2026-11-16

### 变更

- **品牌图标换成 C 方案「结论仪表」**（Simon 四选一定案）: 墨蓝 `#0b2545`
  圆角方块 + 270° 仪表环 + 达标绿弧 `#22c55e` + 白色对勾 —— 把「结论先行 /
  签约带宽达标判定」画进图标, 替代同日早间的 navy + 白色脉搏波形。
  三处同源: 顶栏 `.g-mark` 内联 SVG、7 尺寸 PNG-in-ICO 内嵌 favicon、
  EXE 图标 `netpulse.ico`。
- **小尺寸分档重绘**: 16/24 帧换成放大版几何 (绿弧 + 对勾, 去掉底环与末端
  白点), 32/48 去末端点, 64+ 才是完整稿 —— C 方案 16px 会糊是选型时记下的
  代价, 用逐帧重绘解决, 不做等比缩放。
- `NetPulse.spec` 的 `EXE(...)` 补 `icon=`: 此前 EXE 用 PyInstaller 默认图标。
  路径按 `SPECPATH` + cwd 双重兜底 (兼容 `build_exe.ps1 --specpath build`),
  ICO 缺失时退回默认图标, 不让打包因资产文件失败。
- `tests/_gui_icon_probe.py`: 判定口径改为墨蓝主体 + 绿弧 + 白勾; 补齐 Win32
  函数 `argtypes` —— 64 位下句柄 > 2^31-1 时 ctypes 默认按 c_int 传参会
  OverflowError, 探针此前在高句柄机器上必崩 (与图标内容无关)。
- 实机复验: `ICON-OK`, 32×32, ink=0.65 / green=112 / white=53 / 圆角 4/4。
- 修正 README 头部版本号 (v1.26.3 → v1.26.4, 与 `APP_VERSION` 三处同步)。
- 本版 tag 打在「favicon 修复 + C 图标」两个提交之后的 HEAD 上
  (`9641984`), favicon 与 EXE 图标随本次 Release 一起上线。

### 修复

- **GUI 窗口任务栏图标是系统默认图标**：GUI 窗口是 Chromium `--app` 模式,
  这类窗口的任务栏/标题栏图标取自页面 icon —— 页面此前没有 favicon,
  任务栏落成默认文档图标。修法: 新增品牌 favicon (navy 圆角方块 + 白色
  脉搏波形, 与顶栏 `.g-mark` 同款视觉), 7 尺寸 (16~256) PNG-in-ICO 以
  base64 内嵌进页面 `<head>` (data URI, 零网络请求, 守住零外链契约)。
  实测探针读回窗口 HICON: 32×32、navy 主体 66%、白色线 143 像素、
  四角透明圆角 4/4 (`tests/_gui_icon_probe.py`)。

### 变更

- 版本三处同步 1.26.4; golden 基线 `monitor_report.html` 页脚版本号随版本
  提升 (`--bless` 重生成, 人工审 diff 仅 1 行版本号)。
- 新增 `tests/_make_favicon.py` (图标生成器: `--embed` 直接刷新源文件常量,
  `--out` 出 .ico, 带帧完整性自校验); 新增 `tests/test_v1264_favicon.py`
  (4 用例: link 形态 / 与 `_FAVICON_B64` 单一来源 / ICO 结构与关键帧 /
  体积上限); `test_gui_page.py` 零外链闸放宽为「无外链 `<link`」——
  允许恰好一条 data URI favicon, 外链样式表等仍禁。

## [1.26.3] - 2026-11-15

### 修复

- **导出报告排版乱（左侧悬浮导航压住内容）**：客户版报告「未匹配到根因 /
  未定位到根因」两个分支的 `<section class="diagnosis">` 模板里多了一个
  `</div>`（`dhead` 只开了一个）。浏览器解析时这个落单的结束标签会一路弹栈，
  把 `<main>` 与外层 `<div class="main">` 提前关掉 → 之后的 band / 待办 /
  各分区变成 body 的直接子节点（从 x=282 退回 x=0 通栏），左侧
  `position:fixed` 导航正好压在上面。窗口 >960px（显示导航）时尤其明显；
  之前窗口窄（导航隐藏）时看不出来。修后实测：band/todo/各分区回到
  x=282，与导航右侧对齐，互不遮挡。
- **GUI 报告页「模块明细」只显示标签不显示数值**（例：只有「重传率」没有
  `2.19%`）：渲染指标格的 JS 造出了值元素 `vv` 也上了色，却漏了
  `cell.appendChild(vv)` —— 格子只剩标签行。补上后实测「重传率 2.19% /
  当前连接 166」正常显示。该漏字自 v1.25.0 报告原生渲染起就存在。

### 变更

- 版本三处同步 1.26.3；新增 `tests/test_v1263_report_layout.py`（5 用例：
  报告 DOM 嵌套 + 指标值挂载）；AGENTS.md「报告渲染」节补标签配平铁律。

## [1.26.2] - 2026-11-15

### 修复

- **GUI 窗口尺寸参数形同虚设**（用户实测发现）：Chromium 只在「自己不是已在
  运行的实例」时才应用 `--window-size`；用户自己的 Chrome 开着时，新开的
  app 窗口落回浏览器默认尺寸（实测 945×1012，网页可视区 929×1004），
  代码里的 `--window-size=1180,680` 完全没生效。现在 app 窗口改用**独立
  profile**（`%LOCALAPPDATA%\NetPulse\gui-chrome-profile`，加
  `--no-first-run --no-default-browser-check`），窗口尺寸真的落地：实测
  外框 1180×680 / 可视区 1164×672。
- **主页底部一大段空白**：主页内容原本是恒定的 485px（与窗口宽高无关），
  窗口一高底下就空四百多像素。改为主页纵向 flex 撑满一屏
  （`min-height:calc(100vh - 52px)` 扣顶栏、场景卡网格 `flex:1` 吃掉剩余
  高度、卡片高度封顶 215px），**窗口多高都不留底白**；最坏情况（运行条与
  续跑横幅同时出现）实测 `scrollHeight = 672` = 可视区高度，仍是一屏。

### 变更

- 主页底 padding 20→16px、卡片 `min-height` 140→130px（给运行条 + 续跑
  横幅同时出现的最坏情况留出余量，保证一屏契约）。

## [1.26.1] - 2026-11-14

### 修复

- **报告页「模块明细」脚注文案悬空、无点击落点**（Simon 反馈）：原文案写到
  「其余 N 项正常 · 点击行展开, 或」就断了——「或」后面的「展开全部 ›」被挂在
  区块标题行，脚注整行没有可点的东西。现把「展开全部 ›」挪进脚注句尾
  （「…点击行展开，或 展开全部 ›」），句子完整、点击就在落点上，展开/收起
  往返正常；标题行只留「模块明细 N 项」。

### 变更

- **窗口默认 1180×720 → 1180×680**（Simon 反馈「还是太高」）：主页 537px
  （含续跑横幅 627px）、进度页 435px、现场检测 564px 全部无滚动；盯障实时页
  707→665px、配置页 659→643px（只收上下留白与卡区间距，延迟曲线图表内部
  几何不动），五个主视图在 680 窗口内全部一屏。报告页与模块面板仍按工作台
  惯例滚动，不为凑高度压缩。

## [1.26.0] - 2026-11-14

### 变更

- **场景合并：「网络很慢」+「网页打不开」→「网页打开慢」**（Simon 拟名）。
  GUI 主页 7 张卡并为 6 张（3×2 两行对称，不再有孤行）；合并场景 id `web`，
  模块集取两场景**全并集 11 项**（诊断类在前、测速类排最后），根因规则集为
  两场景并集 7 条。`slow` 作为 profile id 全仓退役：CLI `--diagnose slow` 与
  `/api/run {profile:"slow"}` 按未知场景拒绝；旧续跑点（含 `profile:"slow"`）
  不受影响——续跑执行依据是模块清单，横幅照常显示落盘时的中文场景名。
- **终端菜单同步重排**（文案与 GUI 同源）：场景区 4 行 `1 网页打开慢 /
  2 经常断网 / 3 游戏卡顿 / 4 WiFi 信号差`；工具区键位 6/7/9/A → **5/6/7/A**
  （5 现场检测 · 6 持续盯障 · 7 高级选项 · A 管理员模式），键 8/9 恢复无效键。
- **GUI 主页紧凑化（设计稿方案 A）**：顶栏 58→52px、标题 26→22px、卡片
  174→140–151px（图标 46→32、留白收紧）、底行与卡区间距收紧——窗口默认从
  `1280×860` 缩到 **`1180×720`** 后主页整页无滚动，「上次没跑完」横幅出现
  也不滚动（设计稿同参数实测 613 / 693px）。
- **卡片副行换成有效信息**：7 处重复的「点击开始 →」退役；场景卡显示
  「N 项模块」（数据用 `/api/scenarios` 已下发的 `modules` 字段），现场检测 /
  持续盯障卡给等价规模提示。合并卡图标改用**仪表（慢）**线条图标（标题语义
  落点是「慢」，不用「网页+×」）。

### 修复

- **现场检测页居中**：表单限宽盒（720→760px）由靠左改整体居中——宽窗口下
  不再右侧大片留白。

### 说明

- 诊断口径零变化：评分、规则实现、判级、豁免逻辑不动，只改「场景 → 模块 /
  规则」映射表；导出链 golden 基线仅版本号戳一行差异（盯障报告页脚）。
- 合并场景单轮耗时会比原两个场景都长（11 项含测速/缓冲膨胀），卡片副行的
  耗时预告本次未实现，待实测校准后可选加回（版式已留空间）。
- 设计稿：`design_ref/gui/home_compact_design_v1.html`（现状还原 + A/B 选型，
  方案 A 已确认）。

## [1.25.0] - 2026-11-14

### 新增

- **报告 / 结果页原生重构**（GUI）：诊断跑完、点「查看报告」、「查看上次报告」、
  现场检测完成——看到的报告不再是嵌在 iframe 里的独立网页（双顶栏、双导航、
  双滚动条），而是与主界面同一页面的**原生视图**：顶栏不变，自上而下为
  Hero（分数环 + 算式行 + 双口径说明）→ 需要关注 → 关键指标图 → 模块明细
  （即点即展）→ 诊断结论 → 本机信息 → 技术附录（默认折叠）。
  设计稿选型：方案 A 单列流（`design_ref/gui/report_native_design_v1.html`）。
- **盯障报告同样原生**：盯障结束的报告页改为页面内渲染——一句话结论横幅 +
  统计卡（网关/外网丢包、中断、抖动、DNS 失败、TCP 重传率）+ 延迟双线
  （丢包红点 + 丢包集中段色带）+ 事件表；原来「报告套在网页里」的观感一并消灭。
- **报告数据通道 JSON 化**（为 Windows 客户端打底）：`/api/report` 与
  `/api/monitor/report` 改为下发投影 JSON（服务端按需组装、不轮询），
  页面只画不算——分数/计数/待办/展开集合与导出 HTML 报告同源
  （`_score_formula` / `_todo_issues_data` / `SCORE_PENALTY`），口径漂移由
  `tests/test_gui_report_view.py` 锁住。
- **导出链 golden 回归锁**：`tests/test_report_golden.py` 固定 fixture 渲染
  customer / brief / brief_v2 / **盯障导出 HTML** 四份与基线**逐字节**比对
  （AGENTS.md 原「改前改后 Compare-Object」手工流程的自动化；fixture 命中
  DNS 根因规则，导出报告最复杂的根因分支也在锁的覆盖内）。

### 修复

- **「web 嵌套在 web 里」根除**：删除报告视图与盯障报告的两个 iframe
  （`#g-frame` / `#mon-frame` 原为 iframe，直指服务端现渲的完整 HTML 文档），
  页面资产闸新增「零 iframe」断言；`session.report_html()` 与
  `_GuiMonitor.report_html()` 现渲路径随之退役删除。

### 说明

- 导出交付物**完全不变**：存 HTML / 导出 PDF / 存原始数据、现场检测四件套、
  盯障三件套的渲染器与落盘一字未动（golden 逐字节锁 + 盯障落盘契约测试）。
- 屏幕版遵守既有口径铁律：无根因不写「无故障 / 高置信度」（三态：命中根因 /
  有未完成模块 / 未匹配到根因）；双口径并排必写「实检 N/M 项 · K 项参与计分」；
  状态色仍由 `/api/scenarios` 下发（新增 `grade_badges`），JS 不内嵌色表。

## [1.24.0] - 2026-11-13

### 新增

- **诊断中途取消 / 续跑**（GUI）：进度页右上角「停止」→ 确认后**软取消**——不再
  启动新模块，手头那项跑完就出部分报告（最长约 3 分钟，不等剩余项）。部分报告写明
  「检测范围 N/M 项 · 本轮提前结束」，没测到的模块按既有「未检测」处理且**不扣分**，
  可导出 HTML / PDF / JSON。
- **续跑**：「继续跑剩下的 N 项」只跑没测过的那几项，复用上一次的结果（关键指标
  逐项一致），报告里注明「本轮为续跑：其中 N 项的数据来自上一次运行（时间）」，
  导出文件名带「（续跑）」。
- **跨重启续跑**：停止或关窗时把已测完的项目落盘到
  `%LOCALAPPDATA%\NetPulse\resume.json`（原子写、7 天过期、损坏容错）；下次打开
  主页顶部出现横幅「上次诊断没跑完 · 场景 · 实检 N/M 项 · 上次时间」+「接着跑 /
  重新开始」。
- **现场检测可停止**：照样出部分报告并可导出，但**不支持续跑**（现场结论要一次跑完
  才成立），页面明确说明，不给假入口。

### 修复

- **「全测完的轮次」不留续跑点**（终审复核）：最后一个模块刚测完、报告还没建好时关窗，
  这一轮其实已经全测完了 —— 现在**不写**续跑点（续跑轮次则把已无续头的来源点一并清掉，
  普通新一轮则保留上一轮的旧点）。磁盘上已有的「全测完」旧点按「没有可续的」处理：
  主页横幅不再出现「上次诊断没跑完 · 实检 N/N 项」这种自相矛盾的提示，点「接着跑」
  照实说明为什么续不了。
- **停止与关窗两条路径处置一致**：一轮全测完时，停止路径与关窗路径都**保留**磁盘上的
  旧续跑点（不抹掉上一轮已测完的成果），只有续跑轮次才删掉来源点。
- **续跑点写入更稳**：Windows 上目标文件被占用时（`os.replace` 报「拒绝访问」），
  退避重试后再判定失败，不让这一轮的成果因为几毫秒的占用没存下来。
- **并发落盘不再写坏续跑点**：点「停止」后立刻关窗时，收尾线程与关窗信标线程会
  同时写续跑点 —— 现在写入互斥、临时文件名带进程号，落盘文件始终是合法 JSON
  （此前两条线程的内容会串接在一起，读回时成果静默丢失）。清理续跑点的删除
  动作也走同一把锁，避免刚删掉又被在途落盘写回来。

### 说明

- 终端行为零变化：`--diagnose` / `--json` / 终端菜单 / 退出码逐字节不变，终端调用点
  不传取消闸；`MonitorSession` / `run_monitor_mode` / 模块注册表零修改。

## [1.23.0] - 2026-11-13

### 新增

- **模块勾选高级面板**: 主页「高级模块组合 ›」次级入口 → 按分类勾选任意模块
  组合（24 项三分类同源）→ 复用既有进度页与报告页，组合按全规则评估根因。
  独占模块（测速系）自动排队串行；tcpcc 压测红字警示 + 运行前确认弹层；
  port/iperf3 内联配置（留空按既有语义诚实降级：警告 / 未检测）；
  Ookla 官方对照开关（默认关）。服务端 `keys` 白名单校验（⊆ 24 模块、
  与 profile 互斥出现）。终端模块菜单与 `--list` 行为不变。

## [1.22.0] - 2026-11-13

### 新增

- **盯障实时窗口**: 主页新增「持续盯障」卡片 → 配置页（时长预设 10 分钟/30 分钟/
  1 小时 + 自定义、可选自定义外网目标、主动负载开关）→ 实时盯障页（已运行/总时长、
  网关/外网/DNS/TCP 四路状态、最近 10 分钟延迟双曲线 SVG、事件预览计数、
  停止按钮）→ 结束后窗口内嵌盯障报告（复用现有 canvas 图表），三件套照旧落盘
  reports/。盯障与诊断/现场检测单轮互斥；服务端轮询节流（进度 ≥2s、曲线 ≥5s）
  + 滚动窗口降采样，长盯障不加重快照成本。终端 `--monitor` 全参数行为不变，
  `MonitorSession`/`run_monitor_mode` 零修改；抓包取证（--capture）不进 GUI，
  继续走终端。

## [1.21.0] - 2026-11-13

### 新增

- **本地 GUI 壳**: 双击 exe 默认弹出图形界面窗口 (Chromium --app 模式, 零新增依赖): 场景卡诊断 / 窗口内进度 / 报告内嵌与导出 (HTML/PDF/JSON) / 现场检测全流程; 服务仅监听 127.0.0.1 + 一次性 token; 终端菜单保留为 --cli, 所有既有参数行为不变。
- **顶栏联网状态**: 圆点显示真实连通性 (每 30 秒 TCP 探测公共 DNS 223.5.5.5:53): 在线绿 / 未联网红 / 检测中灰; 随 GUI 进程驻留常测, 关窗即停。

### 修复

- **--json 纯净输出 (2026-11-13)**: `--json --diagnose <场景>` 时分支人读输出
  (场景 banner / 分隔线 / 根因分析) 改道 stderr, stdout 只剩可直接 json.load
  的单个 JSON 文档; 终端交互显示无变化 (stderr 照常上屏)。v1.20.0 起 banner
  混在 stdout 首行, 脚本解析需手工剥行。

## [1.20.0] - 2026-11-12

### 修复

- **MTU 分片风险误报（2026-11-12 实机反馈）**：报告写「到 223.5.5.5 的路径 MTU
  (1499) 小于标准 1500, 可能导致分片」，实测 `ping -f -l 1472` 5/5 通、`-l 1473`
  3/3 需拆分 —— 链路 MTU 就是 1500。根因：二分探测把「ICMP 没回包」与「包太大」
  混在一起，丢一个包就把收敛值压低几字节，而结果里记着的「不确定 10%」判定时
  压根没用。现三层收口：① 二分收敛后用**标准载荷 1472 字节（DF 置位）追加 3 次
  确认探测**，过得去即判路径 MTU = 1500；② 差值 < 8 字节（单个丢包就能造成）
  不作故障，路径 MTU ≥ 本机出口接口 MTU（两边一致，如 PPPoE 接口 1492）也不作
  故障；③ 真报警时问题里直接给**可执行命令** —— 核实
  `ping -f -l 1472 -n 5 <目标>`、修复
  `netsh interface ipv4 set subinterface "<接口>" mtu=<实测路径MTU> store=persistent`
  、复查 `netsh interface ipv4 show subinterfaces`、复测 `netpulse mtu`。
- **IPv6 把虚拟接口地址当成公网 IPv6（2026-11-12 实机反馈）**：本机唯一全局 IPv6
  挂在 ZeroTier 虚拟接口上（无 IPv6 默认路由，直连 IPv6 报 WinError 10051），
  报告却判「IPv6 配置异常」并建议「联系运营商开通 IPv6」。现用
  `Get-NetIPAddress` 取全局 IPv6 的**所属接口**，识别虚拟/隧道网卡
  （ZeroTier / Tailscale / Wintun / Hyper-V / VirtualBox / WSL / 隧道等）：
  全局地址只来自虚拟接口时降为**信息级**、徽章显示「提示」、不进待办清单，
  卡片写明「本机没有运营商下发的原生 IPv6」；原生接口上的地址仍按原口径判异常。
  顶栏/主机信息里的「IPv6 公网」在本机无原生 IPv6 时改标「IPv6 出口（非本机
  原生）」并注明那是第三方服务回报的出口地址（代理/隧道），不是本机 IPv6。
- **DNS「平均 157ms 较慢 + 建议换阿里/腾讯/114」（2026-11-12 实机反馈）**：指标把
  6 台服务器（含 5 台用户根本不用的对比机）混算求平均，再用它判「慢不慢」——
  用户自己的 AliDNS 实测 5.5ms（全场最快）却被报慢，且建议「换阿里」对一台本来
  就在阿里 DNS 上的机器是废话。现指标与判定都只看**当前系统 DNS**，对比服务器
  仅作参考列出；当前 DNS 达标时直接写「实测 X ms，本次对比中最快，无需更换」，
  真慢才点名实测最快的那台并给 `netsh interface ipv4 set dnsservers` 命令；
  对比用的公共 DNS 失败/超时单列一条信息项（含服务器·域名），不再混进
  「本机 DNS 有问题」的结论里。固定文案「尝试更换 DNS 服务器 (阿里/腾讯/114)」
  从代码中移除。
- **DNS 建议命令里的地址没做白名单校验**：新加的
  `netsh interface ipv4 set dnsservers name="以太网" source=static address=... `
  只校验了网卡名，`address=` 后面是直接内插的。这条命令是给用户复制后**提权
  执行**的，而系统 DNS 列表来自 `Get-DnsClientServerAddress`（本地注册表里的
  字符串），不能假定它一定是 IP。现补 `_safe_ip_literal`：合法才回填，非法一律
  退化成 `<DNS服务器地址>` 占位（网卡名同样退化成 `<接口名>`）。
- **LAN 因隐私披露串被判警告、白扣 2 分**：v1.15.2 加的 OUI 在线补查披露
  （「N 个未知厂商前缀经 mac.bmcx.com 在线补查…」）被塞进模块 `issues`，而
  `determine_status` 把任何字符串 issue 都当真实问题 → 6 台设备厂商全部识别
  成功仍被判「警告」扣 2 分，模块卡里却查不到原因。现挪到独立 `disclosures`
  字段，按信息级渲染，披露内容一字不减。
- **诊断条的无依据断言**：8 条是**根因规则**，规则没命中 ≠ 没故障 —— 同一份报告里
  常还有模块级警告，「✓ 无故障」与下方待办清单直接打架；「整体高置信度」来自
  无根因时 `overall_confidence=1.0` 这个默认值，是编出来的数；「评估 N 条规则」
  是内部实现细节。现无根因时统一写「未匹配到根因 · N 项问题已列在下方」，
  置信度只在**有根因**时显示。终端侧同步改为「○ 根因分析: 未匹配到已知根因模式」。

### 变更

- **报告新增扣分明细（B 方案：挂到每个细项标题栏）**：
  - 模块卡标题栏右侧：有扣分的模块显示 `−N 分` 徽标（配色跟状态色），评分豁免
    模块显示灰色「豁免」标记，完成模块不显示任何标记；待办清单里**不**标扣分
    （豁免模块的问题也在清单里，标了会误导）。
  - Hero 评分下方新增一行算式：`92 / 100 ＝ 100 − 警告 4×2`。
  - 扣分表提为常量 `SCORE_PENALTY`，`compute_health_score` 与报告渲染层共用
    （权重不变：异常 −20 / 错误 −30 / 警告 −2 / 超时 −10）。算式行直接读
    `report["counts"]`（与分数同一次拆分），不从 `summary` 重拆豁免 ——
    独立验证发现从 summary 重拆在 keys 与 status 键集合不一致的构造下会
    漏项（算式与分数对不上），已改为同源。
- **IPv6 模块新增「提示」徽章**：不新增状态值（计数/评分/终端口径全部不变），
  由模块内容覆盖徽章文案，配中性蓝 `.hint` 样式，区别于绿色「完成」与橙色
  「警告」。


- **首次运行的「异常自动上报」告知框右侧缺角**：旧版上下横线画到约 47 列就断，
  而提示文字按显示宽度（中文 2 列）最宽 67 列，右侧既无竖线也无右角，看起来像
  边框没包住内容。现按 `_disp_width` 动态计算内宽，补齐右侧 `│`/`┐`/`┘` 闭环
  （总宽约 73 列，80 列最小控制台可容纳）。`tests/test_log_report.py` 新增
  `test_notice_box_encloses_text` 回归锁：边框各行等宽、右侧不缺角、内容在框内。
- **Win7 老机器控制台乱码（控制台现代化批次 1）**：`_cli_enable_vt()` 确认失败
  （Win7 老 conhost 不认 VT 标志、输出重定向、无控制台）时原先仍照打 ANSI 颜色码，
  老机器满屏 `←[90m` 字面乱码，只有 `--no-color` 手动救。现在 VT 失败自动降级无色，
  VT 可用与 `--no-color` 行为不变。新增 `tests/test_console_ui.py`（mock kernel32
  三种形态 + 显式 --no-color 保持）。
- **诊断汇总框「边框线条错位」（2026-11-12 实机反馈）**：全部诊断跑完后，汇总框里的
  长行（旧版是「需关注」模块名单）超出终端宽度，被终端折行后右边框落到下一行，
  看起来像框没包住内容。根因是程序没有固定终端窗口尺寸，框宽又按内容无限撑。
  现三层收口：① `_draw_box()` 框宽**上限 = 画布宽度**，超宽内容在框内按显示宽度
  折行（`_wrap_display`：ANSI 不计宽、续行重发 SGR 样式、行尾复位）；
  ② 画布宽度冻结为 `min(CONSOLE_FIXED_COLS=100, 真实终端宽)` —— 真实更窄时按真实
  算，**任何一行都不再超出终端宽度**；③ 交互会话与 CLI 单次跑改走**备用屏幕
  缓冲区**（ANSI 1049），整屏尺寸固定，退出时还原用户原屏幕。
  新增 `tests/test_console_fullscreen.py` 锁住：框宽不超画布、长内容在框内折行、
  画布只冻结一次、1049 进/出序列、嵌套只计数、非 TTY 与无 VT 时整层跳过、异常路径
  也还原屏幕、`--json` 不进备用屏幕。

### 变更

- **终端「超时」状态由红改灰（控制台现代化批次 1）**：报告层 `STATUS_COLORS` 里
  超时是中性深灰（"没跑完，不是坏"），终端 `STATUS_STYLE` 却画成与「异常/错误」
  同级的大红，语义错配。现对齐为灰；其余状态终端配色不变。
  `STATUS_STYLE` 注释明确为终端侧唯一状态色来源（与报告层同语义）。
- **控制台界面现代化重排（批次 2，视觉参照 design_ref/console_ui_redesign.html
  方案 B）**：
  - **首页横幅**：`=`×60 → 闭环框；权限 + 本机 IP/网关/DNS 进框，公网 IP/归属地
    后台线程查询、联网后在框外补行（不拖菜单首帧，取不到不占位）。
  - **场景菜单**：改「按问题选场景 / 工具与报告」双分区菜单行（键号青、名称
    亮白、副行灰，**无底色** —— 原方案 ANSI 100 亮黑底经实机验证在经典 conhost
    配色下是明显灰带、只在 WT 深色主题成立，已按用户拍板移除；副行文案按
    `DIAGNOSE_PROFILES` 各场景实际模块校准，不新增能力承诺）；窄终端（<64 列）
    自动收起副行。菜单编号与快捷键语义不变。
  - **诊断进度**：VT 可用时顶部单行整体进度条（`█░` + n/总数 + 当前项）+ 两列
    状态列表逐项刷新（完成✓绿/警告⚠黄/异常错误✗红/超时未检测○灰/进行中…灰，
    色形双编码）；每完成一项整块重绘。VT 不可用自动回退原静态两列，零功能回退。
  - **完成屏**：健康分区框 —— 分数/等级徽章色/分数条/状态分布条与 HTML 报告
    **同源**（score/grade 取 `health`，分布按 `summary` 全口径计数，与 HTML 状态
    分布条同口径；豁免名单框内注明）；新增 `[Enter] 返回菜单 / [H] 打开报告`
    快捷键。
  - **提示框统一**：scapy 缺失、异常上报告知、抓包取证三个框统一走新基础设施
    `_draw_box()`（闭环、标题嵌框、宽度按 `_disp_width` 自适应），消灭手工排框。
  - **提示符统一**：全部输入提示改「… » 」结尾；`[Y=…/N=…]` 类确认选项绿可/红否
    双色。
  - **基础设施**：新增 `_term_width()` / `_draw_box()` / `CLI_STATUS_MARKS` /
    `_progress_bar()` / `_module_progress_row()` / `_health_box_lines()`（纯函数，
    16 色基线，字符白名单 `┌┐└┘│─ ✓✗⚠○…█░»`）。`tests/test_console_ui.py` 扩到
    7 个测试类 27 用例锁住渲染契约。
  - **修复**：并行调度异常上报里引用过期循环变量 `key`（as_completed 分支拿到的
    是上一轮残留值），改为不含变量的固定 scope。
- **高级选项菜单紧凑化（2026-11-12 实机反馈）**：工程师模式菜单原有 30+ 行
  （独立说明行 + 6 行命令选项 + 重复快捷行），默认 30 行命令行窗口放不下。
  现与场景菜单同风格：分区标题 + 两列模块行（键号青/名称亮白），命令收进
  脚注一行，整屏 21 行。排版抽为 `_module_menu_lines()` 纯函数并加行数预算
  单测（≤25 行）。菜单编号与快捷键语义不变。
- **诊断输出精简（2026-11-12 实机反馈）**：菜单/场景等多模块跑法不再在终端
  逐模块打印 `▶ 名称 [状态]` + 结论块（详细指标看 HTML/JSON 报告与
  `--verbose`），终端只留一段「诊断汇总」框：状态计数 + 需关注模块名单，
  全部完成时给绿色结论。CLI 直接跑模块与单模块跑法行为不变
  （`run_diagnostics` 新增 `print_modules` 参数，默认 True）。汇总块抽为
  `_diagnosis_summary_lines()` 纯函数。
- **诊断汇总只给「得分 + 异常模块数量」，不再列异常模块清单（2026-11-12 用户拍板）**：
  旧版汇总框把全部「需关注」模块名串成一行，模块一多就把框撑出终端宽度
  （边框错位的直接诱因），而模块清单在 HTML/JSON 报告与 `--verbose` 里本来就有。
  汇总框现为两行：
  ```
  健康分 87 / 100 · B 级 良好 (实检 24/24 项 · 19 项参与计分)
  异常模块 3 个 (异常 1 · 警告 2)
  ```
  健康分用扣分口径、异常模块数用全口径（豁免模块照常计数），两口径并存时同时
  写出「实检 / 参与计分」两个数，否则看起来像算错；无异常模块时给绿色
  「✓ 未发现异常模块」。计数口径抽为 `_score_scope_counts()`，报告层
  （`build_report`）与终端层共用，不再各拆一遍；终端等级色抽为 `_grade_color()`，
  与完成屏健康分区同口径。
- **控制台改走备用屏幕缓冲区 + 固定画布（v1.19.x）**：交互菜单会话（含场景菜单、
  高级菜单、现场检测入口）与 CLI 单次跑 / `--diagnose` 占用**备用屏幕缓冲区**
  （ANSI 1049h / 1049l），程序独占整屏、退出时还原用户原屏幕。CLI 单次跑在备用
  屏幕里跑的同时把这一轮的人读输出**抄一份**，退出后**原样回写**正常屏幕 ——
  细节与结论仍在回滚缓冲里可翻，不像纯备用屏幕那样随屏幕一起消失。
  `--json` 与非 TTY **不进**（stdout 必须是纯 JSON，终端模式会把输出吞进备用屏幕）。
  嵌套用深度计数（菜单内跑诊断不重复切屏），异常路径由 `finally` + `atexit` 兜底
  还原。Win7 老 conhost 不认 1049 → 整层自动跳过，只保留固定画布的排版收益。

## [1.19.0] - 2026-11-11

### 新增

**环回测速（终端→网关）—— 接入速度与使用速度并排对照**

- **现场场景**：运营商保障的是**接入速度**，speedtest 等公网测速测的是**使用速度**
  （受互联网拥塞、对端负载、ISP 限速策略影响）。客户说宽带慢，装维要先分清是
  接入段慢还是互联网侧慢。
- **现在**：新增独立模块「环回测速」，测「终端 → 网关 → 终端」这一段的往返吞吐，
  流量不出接入网。完整版报告新增一级章节，把**接入侧（环回）**与**使用侧
  （speedtest 下行）**并排列出，附一句结论：接入侧明显高于使用侧 → 瓶颈在互联网
  侧或上游；接入侧不高于使用侧 → 瓶颈在接入段或终端侧，优先查网线、网口、网关。
- **机制**：二层注入（Npcap，非管理员）。目的 IP 填本机 IP，Ethernet 目的 MAC 填
  网关 MAC，网关按普通 IP 路由把报文原路送回，本机内核认领。**不需要网关装软件、
  不开 UPnP、不提权**，对任意路由器通用。
- **计数口径**：只按 `ether src = 网关 MAC` 统计线上回送帧。Npcap 注入帧会被本机
  协议栈额外收一份，按 socket 收包数换算会把速率翻倍。
- **可判性**：报「这一段有瓶颈」要五个条件同时成立 —— 实测/协商 < 80%、路径确实
  被打满（回程完整度 < 70%）、有线接入、施加负载 ≥ 400 Mbps、未撞工具上限
  （≥800 Mbps 时实测值只是下限）。任一不成立，测得值只是下限或工具能力所限，
  标注「已达本工具测量上限」并**不下**「瓶颈在哪一侧」的结论。无线接入下二层注入
  能力受限（实测约 28 Mbps），数字仅供参考，不参与判定。
- **达标口径**：默认网关类型未知时只报数，报告与摘要不出现「达标 / 不达标 /
  签约带宽」字样 —— 拿局域网段速率比运营商承诺带宽，会把「网线插错口」误判成
  「宽带不达标」。本机处于宽带拨号会话（PPPoE）时自动按接入侧处理，也可用
  `--loopback-scope access` 显式声明。
- **未测成按「未检测」处理**：未安装 Npcap、取不到默认网关、网关不回送，各给一句
  具体原因，不显示为错误，不扣健康分。
- **其它**：模块独占串行执行，避免压低其它模块的测速；加入健康分豁免名单；CLI 支持
  `--loopback-scope` 与 `--loopback-duration`（3–30 秒，默认 5 秒）；现场检测模式
  包含该模块。
- **已知限制**：环回是往返路径，速率受较慢一侧限制，不代表链路的单向能力；路径
  自身的转发能力也会成为上限。

**网口对照表（端口定位）—— 哪个口接的线、哪个口承载默认路由、哪个口降速了**

- **现场场景**：装维上门最常见的三类问题——网线插错口、链路降速（千兆协商成
  百兆）、虚拟网卡在捣乱。过去都要靠人工比对网卡名和 IP，报告里看不出来。
- **现在**：完整版报告新增一级章节「网口对照」，逐口列出 网口 / 描述(驱动) / 类型 /
  状态 / 协商速率 / 角色 / 提示。角色只给**可推导**的结论，不臆造交换机侧角色：
  `出口口`（承载默认路由的那块网卡）/ `内网口` / `WiFi 口` / `虚拟口` / `未插口`；
  取不到默认路由出口时标 `未判定`，而不是把有线口硬标成「内网口」。
- **一页版客户报告**（现场交付给客户的那份）第 1 页 KPI 区下方加一行摘要：
  `网口 出口口 以太网 2 · 1000 Mbps · 1 口速率档位偏低 · 1 口未连接 · 1 个虚拟网卡`
  —— 不占版面，不必展开完整报告就能判断「插错口 / 降速 / 虚拟网卡干扰」。实测 A4
  仍是 2 页（5 个场景，含带网口数据的满页根因卡场景）。
- **JSON 报告**新增顶层 `port_map` 字段（schema 同步声明），技术员可直接拿去做
  二次分析。
- **零新增系统命令**：出口口判定复用既有 `_default_route_if_mtu()`
  （`Get-NetRoute` → `Get-NetIPInterface`，按 RouteMetric 取最优默认路由），
  与 `mtu` 模块共享 `_CMD_CACHE`；单独跑 `linkspeed` 时增加耗时 ≤2 秒。
- 未连接的网卡不展示协商速率——驱动报的是上次连接留下的陈旧值。

### 修复

**链路速率档位阈值散落三处，VPN 关键字表已出现不一致**

- **问题**：速率档位阈值（有线 1000/100、WiFi 150/54）与 VPN 虚拟网卡关键字表
  原本在 `_verdict_linkspeed` / `_metrics_linkspeed` / `_tech_appendix_section`
  各写一份；两份关键字表还各写各的（`forticl` 与 `forticlient`），属于
  AGENTS.md 警告过的「多份映射并存」漂移。
- **现在**：抽成 `_linkspeed_tier()` + `LINKSPEED_*` 常量一处实现，三处调用方
  复用，关键字表取并集。**三处输出逐字不变**（改前/改后同一 fixture 渲染 customer
  HTML 逐行比对确认）。

**网口对照表的角色判定（独立审查后修正）**

- **本地桥接网卡被误判成「内网口」**：VirtualBox / Hyper-V / VMware / WSL 这类
  软件桥接口不在 VPN 关键字表里，被判成「有线」+「内网口」—— 客户看到「内网口」
  会去找一根根本不存在的网线。现改用 Windows 权威的 `Get-NetAdapter.Virtual`
  属性判定（加进同一条命令的 Select 列表，**不新增命令族**）。
  - *档位口径不变*：VirtualBox 这类本地桥接口的速率仍按有线算（它不影响客户
    宽带），「是不是物理口」与「档位要不要扣分」是两个轴，不混用。
- **取不到出口口时把有线口断言成「内网口」**：出口别名对不上任何网卡时，
  现在视作未知 → 有线口标「未判定」；默认路由指着的那块口没连上时，仍标
  「出口口」（状态列显示未连接），否则装维不知道该去查哪块口。
- **未连接网卡显示陈旧速率**：驱动报的协商速率是上次连接留下的，未连接时
  归零、档位记 `n/a`（不是「ok」）—— 一个没插线的口不该在 JSON 里看着正常。
- **无线/虚拟网卡未连接时提示写「网线未接」**：无线口根本没有网线。
- **虚拟口的档位不记「正常」**：VirtualBox 这类本地桥接口在对照表里的档位改记
  `n/a`（不适用）。记「正常」会让一页版摘要说「各口速率正常」，而 linkspeed
  模块卡同时在说这块口的档位异常 —— 同一份报告自相矛盾；记「异常」则把虚拟
  桥接口的速率误当成物理链路质量问题。
- **「未判定」不再覆盖档位提示**：取不到默认路由出口时，「未能确定默认路由出口,
  角色待判定」只在档位提示为空时补写。「协商到百兆, 千兆环境应达 1000 Mbps」
  这类关键提示不会被角色说明顶掉。
- **egress 模块的 raw_results 不再夹带新字段**：`get_network_adapters()` 加了
  `Virtual` 属性后，egress 模块原先整份透传 adapter dict，把 `virtual` 泄漏进了
  `tech.raw_results.egress.vpn_adapters`。现改为只挑所需字段。
- **档位异常阈值不再硬编码**：`netpulse.py` 里 issue 检测用的 `54` / `100` 改用
  `LINKSPEED_WIFI_WARN` / `LINKSPEED_WIRED_WARN`，阈值真正做到全仓单一来源。
- **速率显示保持原样**：`LinkSpeedDetector` 在链路速率不可解析时给的是整数 `0`，
  浮点化会让既有模块卡的文案从「0 Mbps」变成「0.0 Mbps」。现保留原始数值类型。

**`_short_iface()` 方括号分支无视 `max_len`**

- `max_len=24` 时仍返回 29 字符的 `ZeroTier One [9f77fc..225015]`。已修成遵守
  `max_len`。受影响的既有行为仅「适配器名带方括号」时 `_metrics_mtu` 里
  `max_len=18` 的那行标签变短（此前溢出）—— 兑现函数契约。
- 裁剪时**保留方括号里的区分段**：两台同名不同 GUID 的网卡必须能区分，整段丢掉
  只剩「Some Adapter Name…」反而更没用。

**第三轮独立验证后修掉的 9 项问题**

- **一页版摘要在物理口一根没插时宣称「各物理口速率正常」**：未连接的口没有速率
  可判（档位 `n/a`），说「正常」就是交到客户手上的假绿。现只在**已连接的物理口**
  全部达标时才说「已连接网口速率正常」，并单独报「N 口未连接」；一个物理口都不在
  线时说「无在线物理口」。
- **摘要里的口数与对照表对不上**：未连接但承载默认路由的那块口（角色是「出口口」）
  与未连接的虚拟网卡（角色是「未插口」）按角色列统计都会漏掉，摘要与表打架。
  现改为按表的列统计 —— 「N 口未连接」看状态列，「N 个虚拟网卡」看类型列。
- **摘要与对照表的速率精度不一致**：摘要按 `:.0f` 取整（115.6 → 116 Mbps），对照表
  按一位小数（115.6 Mbps）。两处现共用 `_fmt_port_speed()`，同源同精度。
- **`speed_mbps = 0.0` 时 verdict 文案与既有实现不一致**：既有实现写的是
  `a.get("speed_mbps", 0) or 0`，`0.0` 会被归一成整数 `0`，文案是「0 Mbps」；
  抽成共享 helper 后变成「0.0 Mbps」，属零回归破口。现归一还原，verdict 与
  模块卡两处都逐字与改动前一致。
- **`speed_mbps` 是 NaN / Infinity 时会产出非法 JSON**：`port_map` 已是公开的 JSON
  契约，NaN 字面量会让严格解析器直接报错。现兜底归零。
- **同名网卡会产出两行「出口口」**：出口口要求唯一。现只判给第一行，后面的同名行
  标「未判定」并提示「与出口口同名, 角色待判定」。
- **`.portmap .subcap` 没有对应 CSS**：全局只有 `details.collapse .subcap` 一条规则，
  对照表不在折叠区里，副标题会退回默认 16px 黑体。现补一条同名样式。
- **软件桥接网卡在 linkspeed 模块卡里的类型标签仍说「有线」**：VirtualBox / Hyper-V
  这类网卡没有网线，提示却写「检查网线/水晶头」，而对照表同一块网卡写「虚拟口」
  —— 同一份报告自相矛盾。现统一词义：模块卡与对照表都标「虚拟」，提示改成
  「虚拟网卡速率, 不代表物理链路」。**档位与健康分口径不变**（仍按有线阈值算），
  已登记为 `docs/verify.md` 的例外 3。

**第四轮独立验证后修掉的 4 项问题**

- **探测器 issue 仍在说「有线适配器 … 建议检查网线类别」**：类型标签改了，但 issue
  生成处没跟着改，完整版「主要发现」与一页版「主要发现 01」照样让装维去查一根
  不存在的网线。现改口径为「虚拟网卡 …」，「建议」改为「确认这个虚拟网卡是否还需要」。
  **issue 的类型、严重度、数量与健康分扣分一律不变**，物理有线口的文案逐字未动。
- **红/黄档的卡丢了红的理由**：模块卡提示被整体换成免责声明，客户看到红色却不知
  为什么红。现按档位给理由（档位偏低 / 档位过低）+「不代表物理链路」。
- **摘要把隧道速率当物理带宽报出去**：出口口是虚拟网卡时，摘要直接写「10000 Mbps」，
  装维会当成物理链路带宽。现虚拟出口口只报网卡名（对照表里有完整说明）。
- **出口口没连上时摘要读起来像正常**：摘要写「出口口 X · 已连接网口速率正常」，
  而「速率正常」指的是别的口。现给未连接的出口口加「(未连接)」标记。

### 测试

- `tests/test_v1190_loopback.py`（新建，51 例）：二层帧构造与 IP 校验和（RFC 1071
  向量）、ARP 应答解析、计数口径（伪 pcap 驱动真实测量函数，验证速率按线上回送
  帧换算）、呈现层文案、scope 判定、完整版章节、一页版摘要、可判性判据（路径打满 /
  没打满 / 无线 / 施加负载不足 / 撞工具上限五种样本分别该不该出发现项）、数字不可
  判读时不下「瓶颈在哪一侧」的两侧对照结论、降级链（缺 Npcap / 采样被打断 /
  模块超时 → 「未检测」且原因互不相同、已采数据不丢弃）。
- `tests/test_html_escape.py` 新增 `TestLoopbackEscape`（4 例）：恶意网关描述 /
  失败原因在完整版章节、模块卡与一页版摘要里都不产生 HTML 注入。
- `tests/_a4_pagecheck.py` 新增 `LOOPBACK_RAW` 与 `rootcauses_with_loopback` 场景，
  6 个场景仍为 A4 2 页。
- `tests/test_v1183_port_map.py`（新建，56 例）：档位阈值单一来源、虚拟口判定、
  出口口优先级与唯一性、未连接口归零、角色判定、JSON 字段与数值类型、HTML 转义、
  零回归文案（`0 Mbps` / `0.0 Mbps`）、摘要与对照表的速率精度一致、摘要不虚报
  未连接口的速率、摘要口数与对照表的列一一对应、软件桥接网卡在 issue / 模块卡 /
  摘要三处的口径一致。
- `tests/test_html_escape.py` 新增 `TestPortMapEscape`（3 例）：恶意网卡名 / 描述在完整版
  对照表与一页版摘要行里都不产生 HTML 注入。
- `tests/_a4_pagecheck.py` 新增 `PORT_MAP` fixture 与 `rootcauses_with_ports`
  场景（最坏情况：4 张根因卡 + 机房区 + 摘要行），确认仍是 A4 2 页。

## [1.18.2] - 2026-11-03

### 修复

**源码运行 (开发机 / 回归测试) 不再往线上日志服务器推送**

- **现场现象**：日志服务器收到两条 `[模块:dns] / [模块:speedtest] RuntimeError:
  模块调度异常`（id 14 / 15），栈里写着
  `D:\Work\Projects\NetPulse\tests\test_v1100_full_all.py:179 raise RuntimeError(msg)` ——
  **不是客户机的问题，是自家回归测试故意抛的异常被真推到了线上通道**。
- **为什么是设计缺陷**：上报通道是给**客户机上的 exe** 用的。开发机/测试机跑出来的
  栈对现场诊断没有价值，却会污染厂商的错误通道，还把本机目录结构一并送出去。
- **现在**：非打包运行（`sys.frozen` 不存在）默认**不自动上报**，只写本地日志
  `reports/netpulse_error.log`；打包后的 exe 行为不变（照常上报）。
  真要联调设 `NETPULSE_LOG_ALLOW_SOURCE=1` 放行。
- **边界**：`--log-report check` 自检是用户显式发起的，走另一条路，**不受此限制**
  （源码下照样能测通上报链路）。

### 测试

- `tests/test_log_report.py` 新增 `TestLogSourceRunGuard`（4 例）：源码运行被拦 /
  打包 exe 可报 / 可显式放行 / 实际出口不调 `_post_log` 但本地日志照写。
- `tests/test_v1100_full_all.py` 新增 1 例：那个**故意抛异常**的并行调度路径
  不得推送（把异步上报改成同步再断言，避开线程竞态）。
- 端到端对照验证：把上报端点指向本地接收端跑 `test_v1100_full_all.py` ——
  默认收到 **0** 条；`NETPULSE_LOG_ALLOW_SOURCE=1` 收到 **1** 条，内容与线上
  那两条一字不差（`RuntimeError: solo-boom`），确证源头就是这条路径。

## [1.18.1] - 2026-11-03

### 修复

**上行测速在慢上行链路上必然超时 —— 根因是 socket 超时语义被用错了**

- **现场现象**：日志服务器收到 `v1.18.0 [线程:upload-speed] TimeoutError: 上行测速
  worker 异常`（栈：`netpulse.py:4271 conn.send(payload)` →
  `http/client.py:1105 self.sock.sendall(data)`）。客户机上行测速直接失败。
- **根因**：旧实现用 `HTTPConnection(timeout=20)` + `conn.send(256KB)`。
  **CPython 的 socket 超时覆盖整个 `sendall`** —— 这一块必须在 20 秒内全部塞进内核
  缓冲，即每连接至少要 12.8 KB/s；4 个连接共享同一条上行，于是**上行低于约
  0.5~1 Mbps 的客户机必然 socket 超时**。而那恰恰是本该测出来的链路：测速工具
  在最该用的链路上自毁。
- **附带两个缺陷**：
  - `sendall` 超时会把**已写出的那一部分字节一起丢掉** ⇒ 上行速率被系统性低估；
  - 旧代码只在两次整块发送之间检查 deadline，一块发到一半就会**冲过测速窗口**
    （实测 8 秒窗口被拉到 15 秒），有效传输时长与真实速率对不上。
- **现在的做法**：写路径改为**非阻塞 `send()` + `select` 等可写**。
  - `send()` 立刻返回「内核实际收下多少字节」⇒ 字节统计精确，超时不再丢数据；
  - socket 超时退回到本来的语义：**「多久一个字节都没发出去」= 对端死了**，
    与链路快慢无关；
  - 每次写之前检查 deadline ⇒ 测速窗口精确对齐（实测有效时长 5.00s / 5.01s）；
  - 建链超时（10s）与写停滞阈值（20s）拆开，不再混用一个值。

**网络状况不再被当成程序缺陷上报**

- 旧代码把 worker 里的**任何**异常都 `_emit_thread_failure` 上报，于是「客户
  上行慢」这种网络状况也进了厂商的错误通道（就是上面那条日志）。
- 现按 AGENTS.md「上报范围只限软件自身问题」拆开：超时 / 连接重置归入
  **连接中断**计数，写进模块结果并在报告里如实标注；只有真正的程序异常才上报。
- 客户侧体感：上行测速从「失败 + 一条错误日志」变成「测出真实速率，
  必要时提示『N/M 条连接中断，速率可能偏低』」。

### 新增

- 报告如实呈现连接中断：独立测速页「上行测速」行标注 `· 2/4 连接中断`；
  主报告测速模块卡新增「连接中断」指标格（附「部分连接未跑完，速率可能偏低」
  提示）；技术附录新增「中断连接数」字段。

### 测试

- 新增 `tests/test_v1181_upload_stall.py`（13 例）：
  - **慢对端可测**：32 KB/s 慢上行能测出速率、字节数与实际写出一致、
    实测速率贴近对端速率、窗口内连发多块；
  - **死对端不误报**：对端不收时有界返回、记为连接中断、**不产生任何上报**；
  - **建链失败不误报**：节点拒绝连接 / 握手超时都归为网络状况，不上报；
  - **窗口边界不算中断**：测速窗口自然结束不得误判成连接中断
    （真实节点实测踩到过这个坑）；
  - **报告呈现**：测速页与主报告都要标出中断连接数，没有中断时不多此一举。
- `tests/test_v1150_backlog.py` 的 `TestUploadSpeedElapsed` 替身补上 `.sock`
  （写路径改用裸 socket 后必需），P1-20 的原意不变：有效传输时长仍以
  「最后一个字节发出」为准，不被 join 等待拉长。
- 全量回归 **43 个测试文件全绿**；真实国内测速节点实测通过
  （上海电信 / 江苏电信 5G 有效时长均对齐窗口，连接全部正常；两个不可达节点
  按网络状况处理、不再上报）。

## [1.18.0] - 2026-11-02

### 新增

**上报自检 —— 现场一条命令知道「异常到底送出去了没有」**

- **动机**：上报是**后台静默**的。证书校验失败 / 根证书库陈旧（Win7 等停止更新
  根证书的机器）/ 企业代理 MITM 重签证书 —— 这三种情况都会让上报**悄悄失效**：
  厂商收不到任何东西，却以为「客户机器没崩」。没有自检就永远不知道。
- **入口**：`--log-report check`（不跑诊断）或交互菜单 `[C]` → `T`。
- **输出**：端点 / token 状态 / 上报开关 / TLS 版本与加密套件 / 证书 CN / 签发者 /
  有效期，然后实发一条 `info` 级测试日志，最后给一句明确结论。
  **通过退出码 0，未通过退出码 6**（6 是新码，与既有 0~5 不冲突）。
- **降级**：开关关闭时**跳过实发**（不违背用户的关闭意图），但仍输出链路状态；
  端点不可达 / 证书不受信 → 明确报出原因与建议动作，不是「未知」。

### 修复

**服务端换成 Let's Encrypt 公用 CA 证书后，客户端移除失效的内置 pin**

- 上一版把服务端**自签证书**内置进 exe 当信任锚（pin）。服务端换成
  Let's Encrypt 公用 CA 证书后，这张 pin 已无对应服务端，成了无用信任锚。
- 现改为**纯系统信任链**（`ssl.create_default_context()`），不再内置任何证书。
  `check_hostname` 与 `CERT_REQUIRED` 全程开启 —— 加密与身份认证都在。
- **移除 pin 的真实理由是防埋雷**：Let's Encrypt 证书 **90 天轮换**，
  一旦有人把当前 LE 证书填进内置 PEM，等于给所有客户端埋 90 天后的定时炸弹
  （换证后全部客户端证书校验失败、上报静默失效）。
  `tests/test_log_report.py` 加断言守住 —— 源码里不得出现 PEM 块。

### 测试

- `tests/test_log_report.py` 67 例（原 62 例 → 重写 TLS 组 + 新增自检组）：
  - **TLS 组**：源码不得含 PEM 块 / 不得存在内置证书常量 / 信任链必须等于系统
    CA 原样（没塞额外证书）/ 校验必须保持开启 / 证书错误须可行动。
  - **自检组**：成功路径实发一条 / 开关关闭跳过实发 / 端点不可达判失败 /
    证书不受信判失败且指出根证书库 / 无 token 判失败 /
    CLI 退出码 0 与 6 且不跑诊断。
- 全量回归 **42 个测试文件全绿**；Python 3.13 与 3.8（打包目标版本）均编译通过，
  两版都实测过真实服务端自检通过。

### 验证

- 真实服务端自检：Python 3.13 与 3.8 均通过（TLS 1.3 /
  `TLS_AES_128_GCM_SHA256`，证书 `CN=router.silentcrow.top`，
  签发者 `CN=YE1 O=Let's Encrypt`，有效期至 2027-01-02）。
- 失败路径实测：端点不可达 → 退出码 6（`ConnectionRefusedError`）；
  服务端证书不受信 → 退出码 6（`CERTIFICATE_VERIFY_FAILED`）。

## [1.17.0] - 2026-11-02

### 新增

**异常自动上报（统一日志服务器）—— 现场问题闭环**

- **动机**：程序主要跑在客户机器上。此前崩溃只写本地 `reports/netpulse_error.log`，
  厂商拿不到现场栈 → 只能等用户截图回传，复现率极低（v1.16.1 的提权重启崩溃就是
  这样才暴露出来的）。现在**程序自身的问题**自动上报到统一日志服务器。
- **上报范围（已确认）**：只报软件自身问题 —— 顶层崩溃、**模块/探针异常（含完整
  traceback 与异常类型）**、后台线程静默死亡、内部降级。**不含任何客户网络诊断数据**
  （不碰丢包率、延迟、诊断结论、公网 IP、MAC、SSID、客户名）。
- **接口**：`POST https://router.silentcrow.top:9800/v1/logs`，`X-Token` 鉴权，
  负载严格用协议约定的 `app` / `type` / `message` / `stack` / `ts` / `os`。
  端点与 token 内置在 exe 里（**客户机零配置**），可用环境变量 `NETPULSE_LOG_URL` /
  `NETPULSE_LOG_TOKEN` 覆盖 —— 换服务器不必重新打包。
- **走 HTTPS + 证书 pin**：服务端当时用自签证书（CN=logserver，CA=True，SAN 含
  `router.silentcrow.top`，有效期至 2036-10-30），公共 CA 不认。客户端把该证书
  **内置成信任锚**（`LOG_PINNED_CERT_PEM`），在系统 CA 之上 `load_verify_locations(
  cadata=...)` **叠加** —— 加密（TLS 1.3）与身份认证都在，**不是**关闭证书校验
  （关闭 = 加密但不认证，中间人可读全部栈信息）。
  证书校验失败时上报接口返回可行动原因（提示「服务端证书可能已更换」）。
  > **v1.18.0 已改**：服务端换成 Let's Encrypt 公用 CA 证书后，这张 pin 失效，
  > 改为纯系统信任链，不再内置任何证书（详见 v1.18.0 条目）。
- **`ts` 由客户端带**（ISO8601 毫秒 + 时区偏移）：崩溃发生时刻与接收时刻可能相差很久
  （机器离线 / 限流丢弃 / 重试），排查需要真实发生时间，不能用服务端接收时刻。
- **`os` 用系统版本串**（如 `Windows 10.0.26100 x64`），不含 hostname 等身份信息。
- **上下文编码进 `message`**（协议无独立 metadata 字段），固定前缀便于服务端解析：
  `v1.17.0 [模块:dns] TimeoutError: socket timeout after 30s`。
- **知情权**：默认开启，但**首次运行弹窗告知上报内容并征询同意**；之后菜单 `[C]`
  随时开关，状态存 `%LOCALAPPDATA%\NetPulse\log_report.json`。
  环境变量 `NETPULSE_LOG_REPORT=0` 是最高优先级的关闭开关；
  CLI `--log-report on|off` 供自动化场景使用。
- **健壮性**（关键：上报绝不影响主流程）：
  - 异步上报 + 限时等待（崩溃路径 15s）—— 网络不通不会拖住用户退出。
  - 网络失败 / 服务端拒绝 / 上报本身抛异常 → 全部降级为「只落盘」，退出码不变。
  - 服务端 4xx 的中文原因（如「第 1 条: message 不能为空」）**原样透传**，
    不压成「HTTP Error 400」。
  - 同一异常指纹最多上报 3 次（**按版本计** —— 修好的老问题不会永久停止上报）；
    单轮诊断最多上报 5 条模块异常（客户网络全断时 23 个模块会集体失败）；
    本地日志同样限频（盯障模式 24h 循环里同一处失败会重复上万次）。
  - `SystemExit` 与 `KeyboardInterrupt` 不上报（前者是正常退出，后者是 Ctrl+C）。

### 修复

**异常捕捉健全性 —— 模块级异常原本只留一句 `str(e)`**

- **问题**：全仓约 45 处吞异常点把异常在到达任何上报通道之前就吃掉了，原有通道
  只接得住「逃逸到顶层」的异常，因此**模块级异常 100% 不会进入上报**。
  更糟的是探针路径把异常降级成 `{"error": str(e)}` —— **异常类型与 traceback
  全丢**，报告层根本分不清是 `TimeoutError` 还是 `PermissionError`。
- **修法**：
  - `_run_module_with_timeout`（V2 probe 路径 + 旧 Tester 路径）与
    `_run_diagnostics_sequential` / `_run_diagnostics_parallel._run_one`
    —— 捕获点立刻 `traceback.format_exc()`，上报时带完整栈。
  - 模块结果里留存 `res["_exc"] = {type, message, scope}`（**不含栈**）：
    `error` 键的值逐字不变 → 报告文案零变化、健康分口径不变；
    栈只在推送那一刻用，不进 `LAST_RUN`、不进客户交付物。
  - 并行模式 `fut.result()` 的兜底分支原为 `except Exception: pass` ——
    该模块会从结果里整个消失且完全静默；现在写日志 + 上报（不改报告口径）。

**后台线程「静默死亡」**

盯障探测循环、TCP 重传统计、网卡错误计数、MTU 探测、主动负载、ping 读循环、
更新检查、上行测速 worker —— 共 9 处原为 `except Exception: pass`，客户机表现为
「没报错但也没结果」：报告呈现「0 丢包」「重传率 0」之类的假象，用户与厂商都看不出来。
全部改走统一钩子 `_emit_thread_failure()`：写本地日志 + 异步推送。

**脱敏补强**

在既有「用户目录 / 公网 IP / MAC」基础上补 **机器名**（精确替换 `<host>`）与
**SSID**（正则替换 `***`，尽力而为）。内网 IP 保留 —— 定位现场问题必需。

**`_urlopen_with_proxy()` 支持 POST**

原先只支持 GET，无法向日志服务端推送。扩展出 `data` / `method` / `headers`
参数，上报走同一套企业代理支持（客户机常在代理环境）。

### 测试

- 新增 `tests/test_log_report.py`（56 例）：协议字段与取值合法、ts 为 RFC3339、
  os 不含机器名、脱敏（用户名 / 公网 IP / MAC / 机器名 / SSID）、开关语义与持久化、
  限流与本地日志限频、单轮预算、服务端 4xx 原因透传、401 透传、
  `_cli_entry` 接入与退出码、线程钩子、首次告知、CLI 开关、
  **探针异常必须带完整 traceback**、**端到端真发一条 POST 到本地 mock 服务端**。
- 删除 `tests/test_crash_report.py` / `tests/test_crash_server.py`
  与 `deploy/crash_server/`（自建服务端从未部署，域名 DNS 都不解析）。

### 验证

- **真实服务端端到端**：用本仓库客户端代码向 `router.silentcrow.top:9800` 实推，
  服务端返回 `{"ok":true,"data":{"inserted":1}}`；载荷字段恰为协议约定的 6 个。
  HTTPS 改造后复测同样通过（TLS 1.3 / `TLS_AES_128_GCM_SHA256`），
  并做了**反证**：去掉内置 pin 证书后上报被正确拒绝并给出「证书可能已更换」的原因 ——
  证明校验确实在生效，不是关掉了事。
- **协议实测**：token 缺失/错误 → `401 无效 token`；`type` 非法 → `400`；
  `message` 为空 → `400`；`ts` 非 RFC3339 → `400`；缺 `type` 缺省为 `info`。
  数组批量提交是「全有或全无」（一条不合法整批丢失）→ 客户端采用**单条提交**。
- **渲染零回归**：模块结果多出 `_exc` 键后，customer / brief / brief_v2 三份
  HTML 逐行比对**完全一致**（601 / 171 / 248 行）；`_exc` 只出现在 JSON 导出的
  `tech.raw_results`（技术视图），客户报告不可见。
- 全量回归 **42 个测试文件全绿**；Python 3.13 与 3.8（打包目标版本）均编译通过。

### 已知限制

- 实测服务端**未实现限流**（连发 55 条无 429）。token 内置在 exe 里、逆向可得，
  服务端侧应补 IP 限流与配额；客户端侧目前靠「指纹去重 + 单轮预算」兜底。
- 服务端证书由 Let's Encrypt 签发（90 天有效），客户端走**系统信任链** ——
  根证书库陈旧的机器（Win7 等停止更新根证书的）可能验不过，导致上报静默失效。
  **v1.18.0 起可用 `--log-report check` 一条命令自检**；长期方案是服务端补一个
  面向老机器的入口，或改用有效期更长的自签 CA 证书。

## [1.16.1] - 2026-10-27

### 修复

**P0 提权重启（场景菜单 `[A]`）秒退 — `FileNotFoundError: base_library.zip`**

- **现象**：用户机器上双击运行、输入 `[A]`（管理员模式）后，新窗口闪退，终端刷出
  `FileNotFoundError: [Errno 2] No such file or directory: '...\Temp\_MEIxxxxxx\base_library.zip'`
  + `[PYI-xxxxx:ERROR] Failed to execute script 'pyiboot01_bootstrap'`。同一 exe 在开发者
  机器上正常 → 与打包产物、与目标机器环境相关。
- **根因**：PyInstaller ≥6.9 改变了 bootloader 对「同 exe 派生进程」的判定 —— 默认认为是
  **同一实例的 worker 子进程**，因而**复用**父进程已解包的 `_MEI` 临时目录，而不是自行解包。
  NetPulse 的提权重启正是这个模式（拉起新实例后旧窗口 `sys.exit(0)`）：旧实例退出触发其
  bootloader 清理 `_MEI` 目录，新实例此刻还在 bootstrap 阶段读该目录下的
  `base_library.zip` → 文件已被删除 → 进程在跑起 Python 主代码前就死掉。
  上游为此专门引入 `PYINSTALLER_RESET_ENVIRONMENT`，并在文档「Implementing application
  restart」中明确要求：重启自身时必须置该变量，否则子进程会「missing files」。
- **修法**：`_relaunch_elevated()` 在调用 `ShellExecuteW` 的瞬间置
  `PYINSTALLER_RESET_ENVIRONMENT=1`，让新实例被当作**顶层新实例**自行解包；调用结束后
  立即还原，不污染当前进程后续的子进程。
- **验证**（本机 PyInstaller 6.22.2 实测，非推断）：
  - 同 exe 经 wt.exe 中转拉起 + 父进程立即退出：**未置**该变量 → 子实例死在 bootstrap
    （与用户现场逐字一致）；**置了** → 子实例存活，且 `_MEI` 目录与父实例不同
    （`_MEI00002eb42` vs `_MEI000011c02`），确认是自行解包而非复用。
  - 该变量确实随进程环境继承穿过 wt.exe 传给被拉起的命令。
  - 真实 `NetPulse.exe` 产物实测：置位后新实例存活并自行解包。
- **测试**：`tests/test_elevation.py` 新增 3 例（置位 / 调用后还原 / wt 路径同样置位）。

## [1.16.0] - 2026-10-21

### 修复

审查清单最后 8 项技术债的收口批次（8 项：2 个 P1 + 6 个 P2）。每一项都配了回归测试，
且新测试必须对**修复前**的代码跑出失败才算数（闸门有效性逐项核验）。

**P1-16 调试包不再直读全局 `LAST_RUN`**（收口规则明令点名 Debug Bundle）
- `run_diagnostics` 返回值由 `{key: status}` 改为完整 run dict（旧内容都在 `status` 键里，
  向后兼容）；`_export_debug_bundle(out_dir, run=None)` 改显式传参，
  函数体内 `LAST_RUN` 引用 **8 → 0**（AST 扫描验证）

**P1-15b `wan_interruption` 不再一律断言「运营商链路故障」**
- 旧版把「目标主机 ping 得通、TCP 被拦」（`tcp_blocked`）也算成 WAN 中断，让装维白跑一趟运营商
- 现按 `unreachable_count` 分段归因：目标真不可达 → 仍指运营商；目标可达但 TCP 全被拦
  → 归因本机/企业侧拦截（文案 + 降级 + 建议先查 proxy/防火墙）；字段缺失则回落旧行为

**P1-15c 一页版 brief_v2「主要发现」不再空着**
- 23 个模块全超时时，该区此前只留一个空标题（根因列表为空），与「健康分 0 分 F 级」口径打架
- 现按完整版/brief v1 的既有口径回退：无根因但有模块级问题 → 逐条列出；
  两者皆无但有未完成模块 → 「未定位到根因」；全都没有 → 「未发现明确故障」
- 顺带修豁免卡顶位：全超时时客户在「主要发现」区唯一看到的不该是「豁免项显示异常」
- A4 版面已实测：4 个场景打印后**改动前后都是 2 页**

**P1-22 抓包授权不再永久有效**
- 授权标记改为 `{"ts", "fp"}`（隐私白名单指纹），判读时校验时间戳 / 30 天有效期 / 指纹一致性
- 隐私规则变更或授权过期 → 重新征求确认

**P2 Npcap 安装器完整性**
- 旧版把下载到的 exe 存到**固定**路径 `%TEMP%\npcap-install.exe`，中间零校验，
  随后**以管理员权限直接执行**；现改为唯一临时目录 + SHA256 基线钉死 +
  Authenticode 验签（签名者须为 Nmap Software LLC），两者都不通过则**拒绝执行**

**P2 公网 IP / 地理查询不再走明文 HTTP**
- 旧版用 `http://ip-api.com/json/<公网IP>?...`，公网 IP 明文躺在 URL path 里，
  路径上任何一跳都能读到；已换 ipwho.is（HTTPS + 中文返回）
- 新增离线开关 `NP_OFFLINE=1`（公网 IP / IPv6 / 地理 / ASN 一个请求都不发）
- 新增 `NP_NO_ONLINE_OUI=1`（LAN 厂商在线补查不再把 MAC 发给第三方）
- 客户报告「主机信息」区披露实际会请求的第三方域名（从服务常量生成）

**P2 状态配色收拢（按语义轴分层）**
- 客户版 CSS 里 11 处 `STATUS_COLORS` 的复制品改为引用唯一来源（渲染结果逐字节不变）
- 修真 bug：诊断区「警告」徽章曾与「错误」徽章**逐字节相同**（红底红字），现改为橙色系

### 行为变更（升级注意）

- **抓包授权会重新征求一次确认**：旧版标记（只有一行时间戳、无指纹）判为无效，
  升级后首次用 `--capture` 会被重新问一次；之后 30 天内不再问，隐私规则变更时再问
- **地理/出口位置的来源服务换了**（ip-api.com → ipwho.is）：中文国家/省/市显示格式不变，
  但个别 IP 的归属地判定可能与以前略有出入

### 文档

- **发版流程更正**：本仓库有 GitHub Actions（`.github/workflows/release.yml`），
  **推 `v*.*.*` tag 即自动构建 x64+x86 双架构 exe、计算 SHA256、创建 GitHub Release
  并上传 6 个资源**，不需要人工上传 exe 产物或手工算哈希。此前文档与审查清单里
  「Release 需手动上传 exe 产物 + SHA256，属另一个人工步骤」的说法有误，已更正。
- 补充说明：Actions 产物与本地 `build_exe.bat` 产物**不是同一份二进制**
  （构建环境不同，字节数不同），Release 正文的 SHA256 只对应 Actions 那份；
  本地重打 exe 仅用于自测。
- README 修正抓包隐私文案漂移（此前仍写「80/443/8080 每流前 2 包 384B」，
  实际自 v1.15.0 起只有 443 留载荷，明文 HTTP(80/8080) 一律截到 TCP 头），
  并新增「隐私开关（环境变量）」小节。

## [1.15.1] - 2026-10-21

审查清单剩余项的修复批次（12 项：5 个 P1 + 7 个 P2）。每一项都配了回归测试，
且新测试必须对**修复前**的代码跑出失败才算数。

**行为变更（升级注意）**：

- 错误/超时模块在 CLI 里的标题与错误文本现在**只出现一次**（旧版顺序模式打两遍），
  且结论行一律用 error 原文（不再出现「检测到 0 个适配器」这类与故障无关的文案）。
- 命令解码顺序改为 **UTF-8 优先**（旧版 ANSI 优先）。中文 Windows（cp936）上
  netsh / PowerShell 7 的 UTF-8 输出不再乱码。
- **每次运行** NetPulse 都会清理超期抓包切片（旧版只有「下次再抓包时」才清）。
- 崩溃不再抛裸 traceback：打印一行可读原因，退出码 3，完整 traceback 写到
  `reports/netpulse_error.log`。
- `netpulse 0` / `netpulse *` 现在与 `netpulse all` 等价（`--list` 早就这么写着）。

### 修复 · P1

- **上行测速速率被低估最多 38%**：`_upload_speed_multi` 的 `elapsed` 在
  `join(timeout=5)` **之后**才取 —— worker 跑满 duration 后才退出，join 还要再等最多
  5 秒，于是 `elapsed = duration + 5`，客户拿到的上行数字与实测对不上。
  - 修法：记录**最后一个字节发出的时刻**，`elapsed = last_send - start`（有效传输窗口）。
- **DNS 列表漏掉第 2/3 个 DNS**：`ipconfig /all` 的多 DNS 是「首行带标签 + 后续缩进
  续行」的格式，旧版只认带标签那一行 → 系统 DNS 列表比实际少一半。
  - 修法：识别 DNS 块状态，块内无冒号的纯 IP 行一并收集，遇到下一段退出块。
- **客户名过长导致报告落盘全丢**：客户名整段进文件名，超 260 字符时
  `OSError` → **三份交付物全没**，现场白跑一趟。
  - 修法：抽 `_site_report_base()` —— 非法文件名字符替换 + 按**完整路径预算**截断
    （报告目录自身也可能很深），留 20 字符余量。
- **`--diagnose` + `--monitor` 静默吞并**：diagnose 分支在 monitor 分支之前 return，
  连提示都没有 → 用户以为在盯障，实际只跑了一次场景诊断就退出。
  - 修法：新增 `_warn_ignored_mode()`，统一 site / diagnose / monitor 三处互斥提示口径。
- **管理员修复命令可被接口名注入**：MTU 建议把**本机探测到的接口名**插值进要提权执行的
  netsh 命令（经 cmd.exe 解释），而 Windows 的网络连接名是**用户可自定义**的 ——
  含 `&` 或 `"` 就能闭合引号、在提权窗口里串联出第二条命令。
  - 修法（两道防线，与 iperf3 同思路）：①源头 `_safe_iface_name()` 白名单，非法接口名
    退化成「接口名」占位；②执行端 `_SAFE_CMD_CHARS_RE` 兜底，命令体含 cmd 元字符
    一律不执行。

### 修复 · P2

- **顺序模式错误/超时模块标题打印两次**：`_run_diagnostics_sequential` 打一遍，
  统一结果循环再打一遍 → 标题与错误文本各出现两次。
  - 修法：顺序模式不再即时打印，统一由结果循环输出（与并行模式同构）。
- **CLI 结论用误导性 verdict**：超时/错误时 `verdict_fn` 会把 `{"error": ...}` 当空数据
  解读（实测 linkspeed 超时 → 「检测到 0 个适配器, 无在线网卡」）。报告层早已改成
  「一律以 error 原文为准」，CLI 层没跟上 → 同一份数据两种口径。
  - 修法：`_cli_print_result` 同样以 error 原文覆盖结论。
- **`--list` 宣称 `all / 0 / *` 但 CLI 只认 `all`**：交互菜单三个都认，CLI 侧 `0` / `*`
  直接报「未知模块」（`all` 靠 main() 里恰好等于 `["all"]` 的特判）。
  - 修法：`_parse_keys` 支持三个别名，展开为 `full_module_keys()`（与菜单同口径）。
- **Win11 UTF-8 输出乱码且被永久缓存**：解码顺序是 `ANSI > GBK > UTF-8`，而 GBK 双字节表
  覆盖广 → UTF-8 字节按 cp936 解码**不抛异常**但得到乱码，这个错误编码还被
  `_DECODE_CACHE` 永久缓存，之后每次跑同一命令都是乱码。
  - 修法：改 **UTF-8 优先**（UTF-8 自校验：合法 UTF-8 strict 解必然成功，GBK 字节按
    UTF-8 解几乎必然失败），失败再退 ANSI/GBK；另去 UTF-8 BOM。
- **抓包保留期「下次运行清理」实为「下次再抓包时清理」**：清理只在
  `_PcapCaptureSession.start()` 里调，而弹窗与盯障报告两处文案都写着「下次运行
  NetPulse 时自动清理」。
  - 修法：`_cleanup_old_captures()` 上移到 `main()` 入口 → 每次运行都清。
- **盯障进度行没开 VT**：进度行用 `\r\033[K` 刷新，旧 conhost 会把转义序列当字面字符
  打出来（满屏 `[K`）。
  - 修法：`run_monitor_mode` 进模式先 `_cli_enable_vt()`（与 `run_diagnostics` 同口径）。
- **盯障启动失败留下孤儿 ping.exe**：`MonitorSession.start()` 先建网关 monitor 再试外网，
  外网失败时直接 `return False`，已启动的网关 ping 进程没人 terminate，残留到关机。
  - 修法：`start()` 失败时补 `session.stop()` 清理（幂等，安全）。
- **崩溃是裸 traceback 且零交付物**：`main()` 零 try/except → 现场崩了就是一屏
  Python 栈，既看不懂也不知道该重跑还是换环境。
  - 修法：新增 `_cli_entry()` 外层保护 —— 未预期异常打印一行可读原因 + 退出码 3
    （与 `compute_exit_code` 的「工具执行失败」同码），完整 traceback 写到
    `reports/netpulse_error.log` 供回传；`SystemExit` 原样透传，`Ctrl+C` 单独处理
    （退出码 130）。

### 测试

- 全量测试 **35 个测试文件全绿**（新增 `tests/test_v1150_backlog.py`，28 用例）。
- **零回归**：固定 fixture 渲染 customer / brief / brief_v2 三份 HTML，与修复前逐行
  `Compare-Object` —— **三份全部完全一致**。
- **闸门有效性**：28 个新用例对修复前的代码全部跑红（24 个直接红，其余因新增 API
  不存在而 error），旧用例 0 红。

### 已知未修（清单已记录理由）

P1-16（调试包直读 `LAST_RUN`）、P1-22（抓包授权标记）、P1-15b（`wan_interruption`
误报）、P1-15c（brief_v2 主要发现不列超时）、测速报告族另立状态色、LAN 扫描 MAC
发第三方、公网 IP/geo 明文 HTTP、Npcap 安装器签名校验 —— 后四项需要新增开关/披露
功能（收口期冻结），前四项需单独排期。

## [1.15.0] - 2026-10-20

全仓代码审查（4 路子进程逐模块 + 父进程逐条实跑复核）的修复批次，共 17 项：
6 个 P0、9 个 P1、2 个 P2。每一项都配了回归测试，且新测试必须对**修复前**的代码
跑出失败才算数（否则视为假覆盖）。完整清单见 `REVIEW_TODO_2026-10-20.md`。

**本批的行为变更（升级注意）**：抓包只保留 443 端口的 payload 字节（80 / 8080 一律
截到 TCP 头）；`--json` 的 stdout 现在是**单个 JSON 文档**，人读输出全部改走 stderr；
iperf3 服务器地址改为白名单校验；所有模块超时时报告会显式列出「涉及 N 个模块」。

### 修复 · P0

- **预估带宽档位系统性高报一档**：实测 100 Mbps 报「约 200 兆」、1000 Mbps 报
  「约 2000 兆」，而这条数字会进客户报告的**绿色**指标。
  - 修法：取「≥ 实测值的最小档位」，1.1 只用作跨档容差，不再向上取整到下一档。
- **Bufferbloat 规则误报并顶掉真故障**：`idle=0.4 / loaded=5.4 / grade="B (良好)"`
  触发 HIGH「Bufferbloat 严重」——与模块自身 `bloat>30ms` 才记 issue 的口径打架；
  又因排序稳定而抢到 `root_causes[0]`，把真实的网关丢包折叠隐藏。
  - 修法：①改**绝对增量**口径 `bloat >= 30ms` 触发，与 `BufferbloatTester` 记 issue
    的门槛、`THRESHOLDS["bufferbloat"]["bloat_ms"]`（warn 30 / err 100）三方一致，
    比值判据作废；②严重度分档 `>=100 → CRITICAL` / `>=60 → HIGH` / `>=30 → MEDIUM`；
    ③标题按档位措辞，不再自称「严重」却写 B 档；④脏数据回退 `loaded-idle`。
- **一页版客户报告永久丢失整改建议**：`RootCause.to_dict()` 只有 `recommendations`
  （列表），brief_v2 却读 `action` / `recommendation` → 恒空。真实交付物
  `reports/2026-10-12/…160554.html` 已带此缺陷。
  - 修法：新增 `_first_rootcause_advice` 统一取首条建议，保留渲染期截断。
- **一页版根因严重度徽章表不匹配**：`Severity` 取值是 `info/low/medium/high/critical`，
  而 `sev_pill` 只认 `high/mid/exempt` → `critical` 根因落到**空徽章 + low 样式**，
  即「最严重的根因在一页版里看起来最不严重」。
  - 修法：按 `Severity` 全量映射，`critical` 复用红色样式（不新增 CSS 规则，
    不影响 A4 高度锁），`low/info` 用灰底（补 `.f.low .badge` 规则，不再出现透明空徽章）。
- **抓包隐私声明不实，明文凭据落盘**：`CAPTURE_WEB_PORTS` 含 80 → 明文 HTTP 每流
  前 2 包保留 384B 载荷；实跑 271B 明文 `POST /api/login` 原样落盘
  （Authorization / Cookie / password）。
  - 修法（**比原计划更严**）：新增 `CAPTURE_PAYLOAD_PORTS = (443,)` 作为「唯一保留
    payload 字节的端口」；`CAPTURE_WEB_PORTS` 保留但降级为「有应用层信息的端口」
    （供 `_l7_extract` 识 Host/SNI）。**80 与 8080 均一律截到 TCP 头**（原计划只
    收窄 80，但 8080 同为明文，同样会落盘凭据）。弹窗 / 盯障报告 / `--capture`
    help 三处文案改从常量生成。
  - 诊断能力损失可忽略：报告里的访问域名走 TLS SNI + DNS QNAME。
- **盯障报告丢包率假绿**：`total = ok_vals and len(ok_vals) + loss_n` → 0 成功时
  `total=[]` 走早退 → `loss_pct=0.0`。链路 100% 不通，报告却说 0% 丢包且「未复现掉线」。
  - 修法：`total = len(ok_vals) + loss_n`（只有「一个样本都没有」才走早退）；
    结论文案按真实丢包率分叉，有丢包时不再自称「未复现掉线」（无丢包的健康会话
    文案逐字不变）。

### 修复 · P1

- **iperf3 命令注入**：`--iperf3-server` / 菜单输入只校验端口不校验 host。实跑
  `127.0.0.1 & echo INJECTED > f` → 标记文件被创建。
  - 修法（两道防线）：①**地址白名单** `_valid_iperf3_host` / `_valid_iperf3_port` /
    `_parse_iperf3_server` —— 只放行 IP 字面量与合法主机名；②**不经 shell**，命令改
    参数数组 + `shell=False`；③`detect()` 内再设硬闸，CLI 入口按「参数错」退出码 4。
- **CLI 关键指标被静默吞掉**：`_cli_print_result` 只解包 3 元组 + `except: pass`，
  2/4 元组直接抛 ValueError 被吞。实测 23 个模块中 **10 个的指标受损**
  （arp / bufferbloat / linkspeed / route / tcpstats / wifi 整行消失，另有 4 个尾部丢失）。
  - 修法：兼容 2/3/4 元组；`metrics_fn` 自身抛异常时只放弃指标、不连带崩掉模块打印。
- **一页版网关延迟 KPI 自相矛盾**：`优秀(<10ms)` 硬编码，真实产物同一格显示
  「0.0 ms / 优秀(<10ms) · 丢包 5.0%」。
  - 修法：档位按**实测值**分档，阈值取 `THRESHOLDS["gateway"]["ping.avg_ms"]`
    （warn 10 / err 30，与完整版同源）；数值沿用 brief v1 的 `<1` 口径。
- **调试包脱敏声明与实际不符**：包内 log 声明「公网 IPv4+IPv6 已脱敏」，但
  traceroute / resolved_ip 的公网 IP 原样落盘。
  - 修法：`_redact_value` 兜底改**值级**掩码（公网 IPv4/IPv6 + MAC），不再依赖 key 命中；
    非 dict 结果（list / 标量）也走脱敏；log 增写一行「Redaction scope」说明范围与保留项。
- **并行模式单模块异常中断整轮**：`_run_one` 无 try/except（顺序模式有）→ 现场模式
  一次异常 = 上门白跑。
  - 修法：单模块降级为 `("错误", {...})`，其余模块照跑；主线程 `fut.result()` 再兜一层。
- **健康分 verdict 与分数口径不一致**：iperf3 未配置 → 「优秀 · 1 个模块需关注（含 1 个异常）」
  配 100 分 / A 级，退出码还是 2 —— 根因是「未配置不是故障」的状态改写只做在
  `build_report` 的客户视图里，且在状态计数**之后**，于是报告计数 / verdict / 退出码 /
  `LAST_RUN["status"]` 四套口径各说各话。
  - 修法：新增 `_normalize_module_statuses` 做状态层归一，并**前置**到 runner，
    四处共用同一份 summary。
- **NIC 暴增「集中区间」判据失效**：`max_window_delta` 恒等于 `err_delta`（错误计数单调
  递增，首尾差 ≡ 会话总增量）→ 两级阈值实际只剩一级，渐进噪声也出事件并强制
  「改客户网络配置」的建议。
  - 修法：「集中区间」改**相邻采样**的最大增量所在区间；事件门槛取
    `会话总增量 >= 20` **且** `单区间集中增量 >= 10`。
- **`--json` stdout 非纯 JSON**：stdout = banner + ANSI + 每模块一个 JSON 对象 + 汇总
  → `json.loads` 失败，README 承诺的「便于脚本解析」此前根本做不到。
  - 修法：json 模式下 stdout 整体改道 stderr，stdout 只留**一个** JSON 文档
    `{模块key: 完整结果}`；加 `_restore_stdout_on_exit` 装饰器保证异常路径也还原。
- **超时/错误模块不进待办清单**（实测比审查结论更严重）：探测失败时 res 里只有
  `{"error": ...}` 一个键，而各模块 `_issues_*` 大多只认 `issues` / `warnings` 字段
  → **失败模块一条 issue 都不产出**。23 个模块全超时时，同一份报告里有四处互相打架：
  1. 待办清单只有 1 条，且是 gateway 的 `_issues_gateway` 碰巧认得 `error` 键那条
     → 顶部写「1 项需要您关注 / 来源: 网关检测」，把「整机 23 个模块都没测出来」
     说成「网关有问题」，装维照着查错方向；
  2. 根因摘要区写「✓ 无故障」，而健康分是 0 分 F 级、verdict 写「23 个模块未完成检测」；
  3. 会诊卡片写「1 项异常级问题」，与「23 个问题模块已展开」打架；
  4. WiFi 模块超时却显示「[提示] 当前未连接 Wi-Fi … 这是正常现象, 而非故障」
     → 把「没测出来」说成「没连 WiFi」。
  - 修法：①新增 `_module_failure_issue`，超时/错误模块各自产出一条 `severity=异常`
    的 issue（超时文案**与模块无关**，各模块超时阈值不同，写进文案会让 23 条 issue
    无法去重、待办区刷屏 23 张卡）；②超时**整份替换**模块自身 issue（那些是「把 error
    当空数据解读」的误判），错误时**保留**部分实测 issue 只额外登记失败本身；
    ③待办区标题加「（涉及 N 个模块）」、会诊卡片按「条目 × 波及模块」计数；
    ④有未完成模块时根因摘要区改「⚠ 未定位到根因」；⑤WiFi 的「未连接」友好提示在
    超时/错误时不出现。同步修 brief v1（现网现场交付主文档）。

### 修复 · P2

- **死代码清理**（AST 验证零外部引用后删除）：`_fmt_value` / `_fmt_record_table` /
  `_flatten_kv` / `DETAIL_KEYS`，并连带清掉删完即零引用的 `_try_unjson`（否则等于
  用一个死代码换另一个死代码）。`HEADER_MAP`（10 次引用）与 `_record_table`（1 次）
  仍存活，保留。
- **注释/文档漂移 6 处**：评分注释「警告-5 / 未检测-2」实为 -2 / 0；「序号 1-19」
  共 3 处实为 1-23；`_columnize` docstring 说「用全角空格补齐」与 `_pad_disp` 自己的
  docstring 自相矛盾（实为 ASCII 空格）；`compute_exit_code` docstring 说「4 = 参数错
  (argparse 已处理)」实际是 main 里 8 处显式 `sys.exit(4)`；`render_report_text` /
  `render_report_html` 两处引用仍让读者去调已删除的函数；`compute_health_score`
  docstring 说超时模块由 `_issues_*` 登记异常 issue（实际由 `_module_failure_issue` 登记）。
- **AGENTS.md 更正**：该文件早前声称 v1.14.14「连同其专属 helper 一并删除」
  `_fmt_value` / `_fmt_record_table` / `_flatten_kv` / `DETAIL_KEYS` —— **事实相反**：
  v1.14.14 只删了两个入口函数，这批 helper 漏删、一直零引用地留在文件里，
  直到本次才真正清掉。已改为事实描述并标注更正。

### 验证

- 全量测试 **34 个文件全绿**（新增 `tests/test_v1150_*.py` 7 个 + 改写 8 个既有文件）。
- **零回归验证**：固定 fixture 渲染 customer / brief / brief_v2 三份 HTML，与修复前
  逐行 `Compare-Object` —— customer 与 brief **完全一致**，brief_v2 仅 8 行差异
  （全部是本批次 P0-3 / P0-4 的已知改动）。
- 每一项新测试都对**修复前**的代码跑出失败（闸门有效性检验），避免「只会 ✅ 的
  闸门等于没闸门」。

## [1.14.14] - 2026-10-14

代码审查后的修复批次。核心是**一个对外主推却从未真正生效的功能**和**一个让中文
Windows 用户直接崩溃的问题**，外加一处可利用的 HTML 属性注入。

### 修复

- **P0 · PMTU 黑洞「信号 B」在生产路径上永不触发**：剥载荷发生在 sniffer 回调里，
  环形缓冲 / 事件切片 / `PcapAnalyzer` 全都只见过剥后包，而分析器用
  `bytes(tcp.payload)` 判段长（恒为 0）。后果是数据段被当成纯 ACK，
  **信号 B 恒 False**（对外宣称的「A 或 B∧C 判 PMTU 黑洞」实际只剩 A）、
  重传统计恒 0、`LOSS_MIN_SEGS` 门槛不可达，且被剥载荷的数据段喂进 `_dup_ack`
  把正常传输**伪报成 dup-ack 突发**。
  - 修法：剥除时**不再改写 IP/UDP 长度字段**（保留原始总长），改为给包挂
    `.wirelen` = 线上原始长度，落盘写出 `caplen < wirelen` 的**标准 snaplen
    截断**记录（等价 `tcpdump -s`）。Wireshark 读作「线上更长、被截断」，
    既不再误报 `ACKed lost segment`，又完整保住段长。
    这取代了 v1.9.9 的「改写长度字段」方案（`_patch_ip_lengths` 现仅供
    `_migrate_pcap.py` 修旧文件）。
  - 分析器新增 `_tcp_payload_len(ip, tcp)`：按 `IP 总长 − 头长` 反推真实段长；
    IP 总长不可得时（构造态包）回落实测载荷。
  - 之所以长期没发现：`test_pcap_analyzer.py` 用**未剥离**的合成包直接喂分析器，
    从不经过 `_capture_strip_packet` —— 测的是错误的对象。
- **P0 · 中文 Windows（cp936）控制台崩溃**：全文件 133 行含 GBK 编不了的字符，
  其中 49 行在 `print()` 内，无任何兜底 → `UnicodeEncodeError` 让进程崩在诊断中途。
  `test_elevation.py` / `test_v160_scene.py` / `test_v196_menu_entry.py` 三个文件
  因此长期挂掉（设 `PYTHONIOENCODING=utf-8` 才绿）。
  - 修法：模块加载时 `_ensure_console_safe()` 把 stdout/stderr 的 **errors 降级为
    replace**（只改 errors 不改 encoding，`--json` 字节与管道语义不受影响）。
- **P1 · 测速报告 `href` 属性注入**：测速/iperf3/盯障报告族的 `_esc_html` 只转义
  `& < >`、**不转义引号**，却被拼进 `href="{...}"`；数据源是 speedtest.exe 的远端
  JSON `result_url`（配合用户可选的 `--speedtest-node`）。违反 AGENTS.md
  「属性值一律 `_html_attr`」铁律。现 `_esc_html` 委托 `_html_attr`，一处改动把
  本族约 40 个调用点一次性收口。
- **P1 · 报告内评分说明漏写「超时 -10」**：实际扣 -10，技术附录却只列
  异常/错误/警告/未检测 → 分数下降却在报告里找不到依据（AGENTS.md 明确要求扣）。
  同处豁免模块名改为 `_exempt_names(report)` 动态生成（原先硬编码 4 个，
  现场模式实际只有 3 个参与）。
- **P1 · 隐私声明端口范围与实现不符**：`CAPTURE_WEB_PORTS = (80, 443, 8080)`，
  而抓包确认弹窗 / 盯障报告隐私声明 / `--capture` 帮助三处都写「80/443」。
  现三处均从常量生成，杜绝再漂移。
- **P1 · `tests/test_v194_layout.py` 在任何别的机器上都跑不了**：硬编码
  `sys.path.insert(0, "d:/Work/Projects/NetPulse")` 并从该路径读源码，
  会打断 AGENTS.md 的全量测试循环。改为从 `__file__` 推导。
- **P1 · 菜单 `[A]` 提权不透传 argv**：README 称「UAC 确认后接续当前意图」，
  实际传 `args_tail=None`，`--no-scapy` / `--verbose` / `--pip-mirror` 全丢
  （scapy 与抓包两条路径都透传了，只有菜单漏网）。现传 `list(sys.argv[1:])`。
- **P2 · 机房建议缺渲染期截断**：`_BRIEF_CLIP["site_advice"] = 24` 全仓 0 引用，
  建议文案一超 24 字就静默破掉一页版「恒单行」的高度锁。
- **P2 · `--site` 被 `--monitor` / `--diagnose` 静默吞掉**：两个互斥顶层模式组合
  使用时用户以为跑了现场检测、实际跑的是盯障。现与 `--capture` 一样给出忽略提示。
- **P2 · 键名笔误与注释与实现相反**：`_prime_update_state_from_cache` 写
  `from_primary`（其余处一律 `from_source`）；更新缓存写入条件的注释说
  「其他回落源也写缓存」与代码相反；`_module_status_confidence` docstring 说
  `ERROR=0.95` 而实为 `0.0`。均已订正。

### 清理

- **删除 586 行死代码**（AST 级零 Load 引用验证 + 三类 HTML 报告逐行 diff
  验证零回归）：
  - `render_report_html`(261) / `render_report_text`(79) / `_net_ok`(7) /
    `reset_pip_mirror_cache`(5) —— 生产零调用，无测试引用
  - `parse_ipconfig` / `parse_route_print` / `parse_arp_a` /
    `parse_netsh_wlan_interfaces` 及伴生 `ArpEntry` / `NetworkAdapter` /
    `RouteEntry` / `WifiInterface` 与专属正则 —— 这 4 个解析器**生产代码一次都
    没调用**（ARPAnalyzer / RouteAnalyzer / WifiAnalyzer 都是各自内联解析），
    但 `tests/test_parsers.py` 的 29 个用例全在测它们：**测试绿着，测的是不运行的
    代码**，属假覆盖，一并移除
- **拆分 `render_report_html_customer`（927 → 268 行 + 7 个章节 helper）**：
  该函数曾是全仓最大单体（289 个调用点 / 529 个字符串块）。现按章节拆为
  `_band_counts_band`（状态分布条）/ `_todo_issues_section`（待办清单）/
  `_stats_overview_sections`（统计卡 + 指标一览）/ `_chart_section`（图表）/
  `_module_cards_section`（模块卡，178 行）/ `_host_info_section`（本机信息）/
  `_tech_appendix_section`（技术附录），191 行 CSS 提成模块常量
  `CSS_CUSTOMER_REPORT`（与 `CSS_BRIEF_V2` 同一惯例）。章节边界与 helper 签名
  由 AST 自由变量分析得出，不靠肉眼；**三类 HTML 报告逐行 diff 验证输出零变化**。

### 修复（补充）

- **JSON Schema 与实际导出漂移了两年**：schema 声明 `duration_ms` /
  `selected_modules` / `total_modules` 三个字段而 `render_report_json` 从不导出
  （技术员拿不到检测耗时与覆盖范围）；反过来导出里的 `site_check` / `site_note` /
  `meta_manual` / `meta` schema 一个都没声明；schema 未设
  `additionalProperties: false`，全仓又无 `jsonschema` 校验 —— 所以从没被发现。
  现补齐 3 个导出字段、4 个 schema 声明，根级设 `additionalProperties: false`，
  并新增双向一致性测试锁死。`render_report_json` 的 docstring 原先写「对齐 v1.1」
  也已订正为 v1.2。

### 文档同步

- AGENTS.md 新增「抓包分析必须走生产管线」「控制台编码」「JSON Schema 必须与导出一致」
  三节（记录本轮教训与规矩）、补渲染器拆分结构说明、证据链 builder 6→8、
  测试口径 24 文件/497 用例→27 文件/517 用例、
  移除已不在版本库的 `_smoke_report.py` 引用
- README 行数、A4 双页、PDF 适用范围、`--port-count` 默认值（4→2）、24h 频控描述

### 测试

- 新增 `tests/test_pcap_pipeline_e2e.py`（5 用例）：锁住
  `剥载荷 → 环形缓冲 → 落盘 → 离线分析` 全链路——信号 B 恢复、正常流量不再被
  伪报 dup-ack、记录为标准 snaplen 截断、IP 总长保留、时间戳不丢。
  **这是本次最重要的一条测试**，任何一环退回「按幸存载荷判段长」都会红。
- 新增 `tests/test_console_encoding.py`（5 用例）：锁住 cp936 窄流不再崩溃、
  只改 errors 不改 encoding、幂等、StringIO 安全跳过。
- 新增 `tests/test_schema_export_consistency.py`（6 用例）：双向比对 schema 声明
  与实际导出的字段集（根级 + tech），不依赖 `jsonschema` 包。
- 改写 `test_pcap_capture.py` 的 5 个长度相关用例：v1.9.9 断言的是「IP 总长 ==
  实际字节数」（旧契约），现改为断言「IP 总长保留原值 + `.wirelen` 已挂 +
  落盘记录 caplen < wirelen」。
- `test_elevation.py` 补 `test_admin_key_carries_original_argv`；补一条断言菜单
  `[A]` 提权透传原始 argv 的用例。
- `test_html_escape.py` 新增 `TestSpeedtestReportEscape`（2 用例）：把
  Ookla `result_url` 的属性闭合向量灌进测速报告渲染。
- 删除 `tests/test_parsers.py`（29 用例，全部指向死代码）。

## [1.14.13] - 2026-09-30

### 新增

- **PDF 兑底链接入默认浏览器** (现场反馈: 部分电脑 Chrome/Edge 都没装):
  - `_default_browser_exe()`: 读注册表 https 关联
    `UserChoice → ProgId → shell\open\command`, 解析出默认浏览器 exe;
    **仅 Chromium 系放行** (chrome/msedge/chromium/brave/vivaldi/opera/
    thorium) — 无头 `--print-to-pdf` 是 Chromium 内核能力, Firefox/IE
    根本不支持, 不做伪支持
  - `_find_pdf_browser()` 探测链变为: Chrome 路径 → Edge 路径 →
    App Paths 注册表 → **默认浏览器** → None
  - 全部探测失败时: 自动用默认浏览器打开一页 HTML 并提示 Ctrl+P 另存
    PDF (任何浏览器都支持), 不再只是干巴巴一句“未检测到”

### 测试

- tests/test_site_mode.py: 新增 `TestDefaultBrowserExe` 4 用例
  (Brave 放行 / Firefox 拒绝 / 无 UserChoice / ChromeHTML 解析),
  mock winreg 进出还原

## [1.14.12] - 2026-09-29

### 修复

- **现场检测模式 (选项 6) 一页报告 0 字节**：签约带宽未填（可空，直接回车）
  或测速无数据时，`render_report_html_brief_v2` 的 headline
  `{plan_ratio:.0f}` 对 None 格式化抛 TypeError；旧 `export_report`
  先 `open(path,"w")` 截断文件再渲染，异常被捕获后留下 **0 字节 .html**，
  无头 Chrome 打印空 HTML 又产出 **0 字节 .pdf**（完整版/JSON 不走该行，
  所以正常）。
  - headline 三分支补 `plan_ratio is None` → 显示「网络检测完成」
  - `export_report` 改为先渲染后写盘：渲染器再抛异常时报错返回，
    不再留 0 字节半成品文件（全格式生效，根治而非只堵一条路径）
  - 顺手修 `_find_pdf_browser` 注册表分支的 `+ + exe` TypeError
    （会逃过 `except ImportError` 直接崩现场流程）

### 测试

- tests/test_site_mode.py: 新增 `TestBriefV2NoPlan` 4 用例
  （无带宽渲染 / 有带宽无测速 / 达标百分比 / 渲染异常不留 0 字节文件）

## [1.14.11] - 2026-09-29

### 修复

- **国内环境检测不到更新**（现场反馈 v1.14.9 看不到 v1.14.10）：实测 api.github.com
  直连可走 (0.8s) 但 cdn.jsdelivr.net 连接超时 (curl -35)。
  v1.14.11 重排源优先级、减少对 jsDelivr 的依赖：
  - 主源: GitHub Releases API (不变)
  - **新回落 1**: `gh-proxy.com` 反代 GitHub API —— 国内可达, 绕开
    60/h quota (公司 NAT 共享 IP 常撞)
  - **新回落 2**: `gh-proxy.com` 拉 `raw.githubusercontent.com` `master/version.json`
    —— 与回落 1 形成 API + raw 双反代, 主源 + 两个反代同时挂的机率极低
  - **回落 3 兑底**: jsDelivr @master version.json (保留, 但“说无新版”
    不写缓存 — v1.14.2 规则沿用, 避免取限期间的陈旧答案锁死提示)
  - v1.14.2 规则微调: 以前只有主源+jsDelivr>本地才写缓存;
    现“主源 / gh-proxy-api / gh-proxy-raw 取得任何来源”都写 (gh-proxy
    几乎实时, 跟主源同步性足够)
  - _UPDATE_STATE.from_primary (bool) → from_source (str: primary / gh-proxy-api
    / gh-proxy-raw / jsdelivr), NP_UPDATE_DEBUG 输出随之细化
  - 下载侧 `gh-proxy.com` 加索引不变 (现网已在用, 通知行提示加速下载)

### 测试

- tests/test_v1120_update_check.py: 34 个用例 -> 39 个:
  - 4 个回落源穷举 (primary / gh-proxy-api / gh-proxy-raw / jsdelivr) + 兑底空
  - gh-proxy-api / gh-proxy-raw 新增缓存写入验收
  - jsDelivr “说无新版” 仍不写缓存 (兑底规则保留)
- 3.13 + 真机 3.8 双版本全量通过 (预存 pcap/scapy 环境差异项不变)

## [1.14.10] - 2026-09-29

### 新增

- **现场检测模板D 接入 (选项 6 一页报告)**: 新增 `render_report_html_brief_v2`,
  走 `design_ref/report_templates/模板D_现代仪表盘风.html` 同源设计.
  - 报头藏蓝实色 + 电信 logo (复用现网 `_CT_LOGO_BRIEF_B64` 资产)
  - 评分主区 (donut + verdict + 签约) / KPI 4 列 / 主要发现 4 条
  - 机房 6 项 grid: 5 正常项 + 1 待整改独立红框 (含问题+建议)
  - 检测明细 21 行全表 + 页脚
  - A4 2 页布局 (`break-after: page`, `min-height: 296mm`)
- `export_report(layout='brief_v2')` 路由; 现场模式 `run_site_visit`
  改用 `brief_v2` 输出主页 (不动旧 `brief`, 保留作为兑底).
- 辅助函数 `_fmt_kpi_for_detail`: 按模块 key 取紧凑指标串, 拼不出空字符串
  (不为追求统一字段名造空值).

### 清理

- 删除临时文件: `_inject_v2.py` / `_v2_content.txt` (v2 渲染器开发期 bootstrap)
- 设计稿预览迭代清理: `模板D_草稿.*` / `模板D_v14_preview.png` / `模板D_final.pdf` / `模板D_final.png` 仅保留 `模板D_现代仪表盘风.html` (真源)

## [1.14.9] - 2026-09-29

### 修复

- **报告豁免说明三处数字打架**（真实现场报告反馈）：「硬编码 4 个模块名
  (iperf3/ipv6/proxy/nattype)」vs「共 3 项豁免」（现场 iperf3 不跑）vs
  「其中 2 项属评分豁免」（只数非完成态）。改为按 summary 实跑集合动态
  生成（新 helper `_exempt_names`），一页版检测覆盖/技术视图信息条/
  统计卡脚注三处统一：实检/计分/豁免三个数同源自洽，未参检的模块不再
  被点名；示例新文案：「实检 20 项，17 项参与计分，3 项评分豁免（…）。
  其中 IPv6 检测、代理检测 本次有异常/警告显示，按豁免规则不计分」

### 参考

- `design_ref/report_templates/` 新增 4 款专业风格报告模板（静态示例，
  供选型参考，未接入 export_report）：检测机构评估风 / IT 咨询顾问风 /
  装维验收单风（单页黑白）/ 现代仪表盘风

## [1.14.8] - 2026-09-29

### 修复

- **新版本提示首帧不显示（渲染竞态）**：检查是后台线程（≥1 次网络往返），
  菜单立刻渲染首帧后阻塞在 `input()` — 线程总输给首帧，提示只会在
  下一次重绘出现，用户盯着菜单看不到，误以为检测没生效。修复：
  首帧前 `_prime_update_state_from_cache()` 预填上次已发现的新版
  （首帧立即可见）+ `join(2.0)` 等检查结果（离线最坏多等 2s）；
  同时检查改为仅交互终端启动（CLI/--json 不显示提示就不花流量）

## [1.14.7] - 2026-09-29

### 变更

- **现场检测菜单项改名**：「现场检测（上门出客户报告）」→「现场检测（客户报告）」
  （模式横幅同步）；报告导出完成后**自动打开报告所在文件夹**
  （`os.startfile`, 失败静默）
- **终端排版整理**：① 系统信息 7 项挤一行 → 按 本机/网关/DNS +
  公网IP/位置/运营商 (+IPv6) 分组 2-3 行；② 并行模式模块启动行/完成行
  改两列排版（23 行 → 12 行，`_print_cols` 按 `_disp_width` 显示宽对齐,
  CJK=2、ANSI 不计、状态徽章计入对齐宽），顺序模式的 `\r` 实时行不变

### 测试

- 新增 `tests/test_cli_layout.py`（两列对齐/奇数单列/CJK 混排/ANSI 剥离/空输入）

## [1.14.6] - 2026-09-29

### 变更

- **启动更新检查改为每次启动真检查**（用户反馈“更新检测是否生效”无法
  观察）：`main()` 启动线程改 `force=True`，不再走 24h 频控缓存
  （每次启动仅 1 个 GET，daemon 线程不阻塞启动）；新增 `NP_UPDATE_DEBUG=1`
  环境变量：worker 在 stderr 打印检查结果（源 GitHub API/jsDelivr回落/
  本地缓存、耗时、最新版、结论），默认零输出不污染 stdout/--json；
  `_UPDATE_STATE` 新增 `from_primary` 记录来源。频控缓存机制保留
  （`_check_update(force=False)` 路径与测试继续覆盖）

### 修复

- **新版本提示首帧不显示（渲染竞态）**：检查是后台线程（≥1 次网络往返），
  菜单立刻渲染首帧后阻塞在 `input()` — 线程总输给首帧，提示只会在
  下一次重绘出现，用户盯着菜单看不到，误以为检测没生效。v1.14.8 修复：
  首帧前 `_prime_update_state_from_cache()` 预填上次已发现的新版
  （首帧立即可见）+ `join(2.0)` 等检查结果（离线最坏多等 2s）；
  同时检查改为仅交互终端启动（CLI/--json 不显示提示就不花流量）

## [1.14.5] - 2026-09-29

修复 32 位包在 Win7 无法启动的问题。

### 修复

- **Win7 启动报缺 `api-ms-win-core-path-l1-1-0.dll`**：该 DLL 是 Windows 8 才
  引入的 API Set，Python 3.9+（及其 PyInstaller 产物）启动时必需 —— 不是
  文件丢失，无法靠拷 DLL 解决。x86 构建链整体回退 **Python 3.8.10**
  （最后支持 Win7 的版本）：`release.yml` x86 步骤 3.13 → 3.8；
  `netpulse.py` 顶部加 `from __future__ import annotations` 使 37 处
  PEP 604 注解（`str | None` / `list[str]`）在 3.8 上合法；
  `build_exe.ps1` / README 同步安装指引。64 位包不受影响
- **f-string 3.12 前 tokenizer 限制**（真机 3.8 编译暴露）：抓包切片清单
  的 `{}` 表达式跨行、指标卡 `data-hint` 的 `\'` 转义 —— 均改为提前
  算好变量再进 f-string，渲染产物逐字节不变。验证：3.8.20 全量
  24 文件 + smoke 262 项通过（uv 真机 3.8，非仅语法检查）

## [1.14.1] - 2026-09-28

PDF 生成不再依赖"装了 Chrome"：探测链加入 Edge 兜底。

### 修复/增强

- `_find_chrome_exe()` → `_find_pdf_browser()`：探测链 **Chrome → Edge**
  （Program Files ×2 / LOCALAPPDATA / 注册表 App Paths 各扫一遍）。
  Edge 是 Win10/11 系统必装且同为 Chromium 内核，无头打印行为与 Chrome
  完全一致 —— PDF 能力从"装了 Chrome 才有"变为 **Windows 自带，零额外
  安装**；完成屏按实际使用的浏览器显示「检测到 Chrome/Edge」
- 实测 Edge 转换一页报告：3.5s / 1 页，与 Chrome 无差异

### 测试

- 探测/转换用例随探测链更新；全量 24 文件 497 用例 + smoke 262 项通过

## [1.14.0] - 2026-09-28

现场检测模式自动导出 PDF（用户反馈：最后直接要 PDF，不想手动 Ctrl+P）。

### 新增

- 现场检测模式导出**自动加出 PDF**：`_find_chrome_exe()` 探测本机 Chrome
  （常见安装路径 → 注册表 App Paths），`_html_to_pdf()` 用无头 Chrome 把
  一页客户报告 HTML 打印为 A4 PDF，四件套落地
  （PDF / 一页 HTML / 完整版 / .json）；完成屏 PDF 列首位
- 无 Chrome 静默跳过（提示 Ctrl+P 兜底），任何失败只返回错误文本不中断
  现场流程；独立 profile 不与用户正在运行的 Chrome 抢锁
- **性能**：每次新建 profile 冷启动实测 45s → 复用 `%TEMP%\np_pdf_profile`
  + 禁首跑/组件更新/后台联网后 ~3s
- `render_report_json` 补 `site_check` / `site_note` / `meta_manual`
  （v1.13.0 现场手输数据此前未进 JSON，补录于 1.13.1）

### 测试

- `test_site_mode.py` +3 用例（探测契约 / 真实转换 / 非法输出路径返回
  错误文本），全量 24 文件 497 用例 + smoke 262 项通过；
  `test_v1120_update_check.py` 假远端版本全部改动态构造（硬编码版本在
  本地 bump 追平后 is_new 断言必挂——发版踩坑修复）


一页客户报告真实现场首跑反馈修复（间距 / 前后一致性 / 豁免说明 / 细节）。

### 修复

- **前后一致性**（现场首跑暴露）：问题区此前只看根因（root_causes），
  评分豁免模块（ipv6=异常 / proxy=警告）不触发根因规则 → 正文写"未发现
  明确故障"、健康分满分，检测覆盖却有红黄徽章，自相矛盾。现在：
  无根因时回退为**模块级问题行**（异常/错误/警告，去重排序，最多 4 条 +
  溢出折叠）；结论行改用全口径 `health.verdict`；检测覆盖说明追加
  「其中 N 项属评分豁免模块（…），不计分」
- 区块间距：分区标题 margin 9→14px、机房卡与检测覆盖之间补 12px、
  结论区/指标格上间距放宽（真实数据下"检测覆盖"贴住上方卡片）
- 签约达标格**未达标时红色调**（边框/数值变红，此前与达标无视觉差异）
- 网关延迟 0ms 按 `<1 ms` 表达（Windows 局域网 ping 整数粒度，与完整版
  v1.9.3 同口径）
- 五类线整改建议点破因果：「劣质线材仅支持百兆，是测速不达标最常见原因」
- JSON 报告补 `site_check` / `site_note` / `meta_manual` 三字段
  （现场手输数据此前未进 JSON）
- 删除一页版「📍 地域 / ASN」信息条（用户反馈展示多余）
- 终端签约带宽提示语改为「建议填写，用于达标判定」

### 测试

- `test_site_mode.py` +5 用例（geo 移除 / issue 回退 / verdict 结论 /
  豁免 cap 说明 / clean 分支回归），全量 24 文件 494 用例 + smoke 261 项通过；
  `test_v1120_update_check.py` 假远端版本改动态构造（此前硬编码 1.13.0，
  本地 bump 后必挂）

## [1.13.0] - 2026-09-28

现场检测模式：装维上门一键流程，诊断 + 机房勾选 → 一页客户报告三件套。

### 新增

- 独立「现场检测模式」：场景菜单 `[6]` / CLI `--site`（`--customer` 预填）。
  流程 = 手输（客户名称 / 检测时间 / 签约带宽可空）→ 网络全量诊断
  （`all_module_keys()`，**排除 tcpcc 压测**，port/iperf3 无配置自动跳过）→
  机房环境 6 项逐项单选 + 现场备注 → 同一份 report 出三件套：
  一页客户报告 / 完整版 HTML / 原始数据 JSON
  （`reports/现场检测_客户名_时间戳.*`）
- **一页客户报告** `render_report_html_brief()`：A4 竖版恰好一页
  （无头 Chrome 实测 258.4mm / 277mm 可用）；电信品牌蓝头 + 官方 logo
  反白内嵌（base64，离线可打开）；高度靠截断锁死（标题 ≤26 / 现象 ≤41 /
  建议 ≤36 / 机房建议 ≤24 字），问题卡最多 3 张、机房待整改行最多 4 条，
  溢出折叠成「另有 N 项见完整报告」；只列待整改项、正常项一行汇总
- 机房检查清单 `SITE_CHECK_ITEMS`（6 项常用，二期加行即扩）+
  `_normalize_site_check` 白名单校验（清单外 key/值按「未检查」渲染，
  手输脏数据不进报告）
- `build_report(site_check=, meta_manual=, site_note=)` 显式传参
  （不新增 LAST_RUN 依赖）；`export_report(layout="brief")` 导出分支
  （默认 `full` 向后兼容，`--export` 语义不变）

### 测试

- 新增 `tests/test_site_mode.py`（19 用例：清单契约 / 白名单 /
  build_report 透传 / 一页版渲染与转义 / 截断 / 导出分支）；
  `_smoke_report.py` 增加一页客户报告 8 组断言；
  全量 24 测试文件 489 用例 + smoke 258 项通过


## [1.12.2] - 2026-09-18

并行模式带宽敏感模块独占跑：修复全量报告测速被其它并行模块流量压低、
与单独测速报告不一致。

### 修改

- 并行 runner（`_run_diagnostics_parallel`）拆分两阶段：普通模块先并发
  跑完，`EXCLUSIVE_NET_MODULE_KEYS`（speedtest / bufferbloat / iperf3 /
  tcpcc）再逐个串行独占跑——测速的下载/上传窗口不再被网页体检下载、
  LAN 扫描等并行流量抢带宽，全量口径与单独运行口径一致；顺序模式
  （交互菜单单选 / CLI 单模块）不受影响

### 测试

- 新增 `tests/test_v1220_exclusive_net_modules.py`（5 用例：独占集合写死 /
  全量口径普通模块先跑完 / 独占模块彼此不重叠 / 结果归集不受分阶段影响 /
  无独占模块时并发行为不变——Barrier 断言）；全量 21 测试文件 +
  `_smoke_report.py` 250 项断言通过

## [1.12.1] - 2026-09-14

web 模块「慢但通」补盲：网页全部可达但很慢时不再 0 扣分。

### 修改

- **网页体检慢判定升格进 issue 体系**：此前全部目标可达时再慢也不产生
  issue（模块状态「完成」，健康分 0 扣分；平均首字节 ≥500ms 仅给
  assessment 文案「网页访问偏慢」）。现在——平均首字节 ≥2s → 异常
  （-20）、≥500ms → 警告（-2）；新增分段慢判定：DNS ≥200ms /
  TCP ≥500ms / TLS ≥500ms → 警告。阈值与报告配色
  （`THRESHOLDS["web"]` / `_metrics_web`）同值，改动须三处同步
- assessment 新增「网页访问严重缓慢」档（平均首字节 ≥2s）
- `_issues_web` 为新 issue type（`web_slow` / `dns_slow` / `tcp_slow` /
  `tls_slow`）补可执行建议

### 测试

- 新增 `tests/test_web_slow_issues.py`（8 用例：阈值边界 / 分段慢 /
  失败断层路径不受影响 / 严重度→模块状态映射）；全量 21 测试文件 +
  `_smoke_report.py` 250 项断言通过

## [1.12.0] - 2026-09-07

自动检查更新：启动时后台静默查询最新 Release，有新版本时在交互菜单提示
（国内网络环境友好——加速下载链接 + jsDelivr 回落源）。

### 新增

- **启动时自动检查更新**：main() 解析参数后开 daemon 线程后台查询
  （不阻塞启动，失败完全静默——离线/被墙用户零感知）；仅交互菜单
  （场景菜单 + 工程师菜单）标题下显示一行提示，CLI 单次运行与
  `--json` 输出不掺人读文本
- **双源检查**：GitHub Releases API（`api.github.com/.../releases/latest`）
  主源 → jsDelivr CDN 回落（`cdn.jsdelivr.net/gh/...@master/version.json`，
  国内可达；**发版时须同步更新仓库根 `version.json`**，CDN 缓存可能滞后
  数小时）；请求走 `_urlopen_with_proxy`（兼容企业代理环境变量）
- **加速下载链接**：提示行附
  `https://gh-proxy.com/https://github.com/silentcrow09/netpulse/releases/download/vX.Y.Z/NetPulse.exe`
  （gh-proxy.com 国内加速前缀，下载不走 Release 页）
- **24h 频控缓存**：`%LOCALAPPDATA%\NetPulse\update_check.json` 记录上次
  成功检查时间与版本号，24h 内命中缓存不发请求；仅检查成功时写缓存
  （失败下次启动重试）；`--no-update-check` 一键关闭

### 测试

- 432 → 457：新增 `tests/test_v1120_update_check.py` 25 个用例
  （版本解析/比较、双源回落、频控缓存、状态机、提示行构造、后台线程
  异常兜底、`--no-update-check`，全 mock 无真实网络依赖）
- `_smoke_report.py` 246 → 250（+4: 版本解析比较 / 加速链接构造 /
  提示行文案 / 双源端点契约；顺带清理重复的断言结果打印）

## [1.11.0] - 2026-09-07

盯障模式链路层补盲：网卡错误暴增检测（现场案例驱动——LAN 内一台电脑大流量
上传导致全网断网、强制百兆全双工恢复，千兆自协商兼容性/双工不匹配类故障）。

### 新增

- **`nic_error_burst` 事件与根因结论**：盯障 30s 周期采样
  `Get-NetAdapterStatistics` 收发错误/丢弃计数（`_nic_err_snapshot()`，
  开机累计 → `_nic_quality()` 会话差分）。会话错误增量 ≥
  `NIC_ERR_BURST_MIN_DELTA=20` 触发事件（含错误最集中时段定位，单区间
  判据 `NIC_ERR_BURST_WINDOW_MIN=10`），与丢包/抖动/DNS 症状同现时结论
  追加「LAN 链路层错包实锤——上层丢包/解析失败大概率同源」+ 排查指引。
  **CRC 错帧在驱动层被丢弃，抓包（libpcap）永远看不到这一层，NIC 计数器
  是唯一链路层硬证据**；相邻采样计数下降视为回绕/重置，本会话不判
- **强制百兆全双工一键修复命令**：建议文案附
  `powershell Set-NetAdapterAdvancedProperty -Name "以太网"
  -RegistryKeyword "*SpeedDuplex" -RegistryValue 4 (管理员)`
  （100M 全双工；恢复自动协商 RegistryValue 0）；诊断完成屏沿用 v1.9.8
  的一键执行机制
- **管理员命令提取器扩展**：`_extract_admin_fix_commands` 支持双前缀
  netsh / powershell（正则分别匹配），返回 `[(kind, 命令体)]`；
  `_offer_admin_fix_shell` 按 kind 选择外壳（PS 命令经
  `cmd /k powershell -NoProfile -ExecutionPolicy Bypass -Command` 发起）
- **抓包联动**：`nic_error_burst` 加入 `CAPTURE_TRIGGER_TYPES`，
  事件时刻自动落盘前后 30s 切片 pcap（佐证当时的流量形态）

### 修复

- **盯障 CSV tcp_retrans 行重复 4 次**（v1.7.0 引入）：行生成块缩进落在
  probe 四元素大循环体内，gw_ping/ext_ping/ext_tcp/dns 每遍历一次就重复
  写一遍重传采样行——移出循环只写一遍

### 测试

- 417 → 432：新增 `tests/test_v1110_nic_burst.py` 14 个用例（快照解析
  聚合/异常安全、会话差分含回绕防御、事件生成与时段定位、结论矩阵
  有症状追加/无症状不升级、一键命令可提取、tcp_retrans 行去重的源码
  契约）；`test_elevation.py` 适配 `[(kind, cmd)]` 结构并补 PS 外壳分支
- `_smoke_report.py` 244 → 246（+2: 链路层结论进报告、强制百兆命令可提取）

## [1.10.0] - 2026-09-07

全量诊断口径调整 + TCP 并发压测增强（用户需求: "选 0 = 支持的功能全部测一遍"）。

### 变更

- **菜单 0 / CLI `--modules all` 包含压力级 tcpcc**：压力级语义收窄为
  "仅 debug-bundle 自动全诊断排除"（静默场景不制造 NAT 压测负载，审计
  §12 红线保持）；用户显式点名的"全部"走新增 `full_module_keys()`
  （23 模块全量，无需再确认或输入）。`_stress_excluded_hint` 随之删除
- **tcpcc 默认阶梯上限 1600 → 4000**：旧值对主流家用 NAT（典型 1024~8192）
  明显偏小，常出现"capped 全级别通过"测不出真实容量；硬上限 8000 不变，
  模块超时随级数自动伸缩（8 级 → 136s）
- **tcpcc 多目标轮转压测**：预检通过的公网候选（AliDNS/DNSPod/114，TCP 53）
  **全部入池**，压测连接按 round-robin 分配到池内各端点——单 IP 承受的
  建连压力 ≈ need/N，避免几千条连接集中打同一个 IP 被对方限流/拉黑；
  `--tcpcc-target` 显式指定时保持单目标行为不变；结果新增 `target_pool`
  字段，`target` 汇总标签形如 "3 目标轮转: 223.5.5.5:53+..."。成功率与
  失败分类仍按全池聚合，诊断口径（NAT 上限/瓶颈定位）不受目标个数影响

### 修复

- **菜单 `is_all` 判定失效**（v1.8.1 引入）：`len(keys) == len(MODULE_REGISTRY)`
  在 0 返回 22 项后恒为 False，导致选 0 全量诊断被 port 目标 / web 追加
  站点 / 测速换节点 / iperf3 服务器四个"单选才问"的交互连续打断。现与
  `full_module_keys()` 对齐，选 0 恢复"全程不打断、缺参模块自动跳过"

### 测试

- 402 → 417：新增 `tests/test_v1100_full_all.py` 15 个用例（全量/静默
  双口径、菜单 0 含 tcpcc、阶梯/超时随 4000 伸缩、目标池构建含部分通过/
  全不可用边界、round-robin 分配均匀性与单目标回退）
- `_smoke_report.py` 238 → 244（+6: 全量口径/debug-bundle 排除/菜单 0/
  默认 4000/阶梯伸缩/is_all 对齐源码契约）

## [1.9.11] - 2026-09-04

代码审查 P3 收尾（边界正确性 + 提权意图接续 + 暗耦合锁死）。

### 修复

- **分片包整包保留**：`_capture_strip_packet` / `_migrate_pcap.py` 对 MF
  置位或 frag_off≠0 的 IPv4 包不再截断/改写长度 —— 首片改短会与后续分片
  偏移脱节，Wireshark 重组报 hole/malformed（v1.9.9 长度修正的反向边界）
- **wt 提权启动盘根 cwd 转义**：cwd 为盘根（`C:\`）时 `-d "C:\"` 的尾反
  斜杠吞掉闭引号（CommandLineToArgvW 把 `\"` 解析为转义引号），后续参数
  全部错乱；尾部反斜杠翻倍转义
- **ensure_scapy 提权重启携带原 argv**：旧版只传 `["--install-npcap"]`，
  `--diagnose`/`--modules` 的原始意图被丢进交互菜单且原进程 exit 0 无
  产出；现为 `["--install-npcap"] + sys.argv[1:]`，新管理员窗口装完
  Npcap 接续原命令（菜单场景 argv 为空，行为不变）

### 测试

- 396 → 402：新增 6 个回归用例（MF 首片/非首片整包保留、迁移脚本分片
  跳过、盘根 cwd 转义、ensure_scapy 提权携带 argv、提取器↔
  `_rule_mtu_blackhole` 生产者现产文案契约 —— 旧测试锁手抄副本，生产者
  改文案时测试照样绿的暗耦合）
- 评估不修：菜单盯障 capture precheck 跑两遍（询问一遍 + run_monitor_mode
  再验一遍）—— 毫秒级开销，且 start 前复验是刻意防御（询问到启动之间
  接口/驱动状态可能变化），改动面触及盯障热路径，得不偿失

## [1.9.10] - 2026-09-04

全量代码审查修复批（v1.9.6–v1.9.9 引入缺陷的收口）：scapy 预载竞态、
提权重启接续意图丢失、交互提示污染 JSON 输出等 11 处。

### 修复

- **`--no-scapy` 被预载线程击穿 (P1)**：旧版 `_start_scapy_preload()` 在
  argparse 前启动，`--no-scapy` 解析后置的 `SCAPY_AVAILABLE = False` 会被
  线程稍后完成的导入写回 `True`，DHCP 照走 scapy（正是该开关要防的
  Npcap 段错误场景）。修复 = 启动点后移到置位之后 + `_load_scapy` 兜底
  （`FORCE_NO_SCAPY` 时强制 False），双保险
- **提权重启接续意图丢失 (P1)**：场景 `[7]` 抓包权限不足提权重启时，
  `resume_tail` 把分钟传给了按秒的 `--monitor`（10 分钟缩成 30 秒）且漏了
  `--capture`（重启后只剩统计层）。现为 `["--monitor", 秒, "--capture"]`
- **wt 提权启动参数条件写反 (P1)**：源码运行经 Windows Terminal 重启时
  丢失 python.exe 前缀，wt 拿裸 .py 当命令（启动失败/开编辑器）而旧窗口
  已退出；frozen exe 不受影响。两分支统一同源拼接
- **`_migrate_pcap.py` 越界写 (P1)**：UDP 包被 snaplen 截到 L4 头中间时
  `_patch_ip_lengths` 写越界 → IndexError 中途崩、无输出文件；补
  `len < l4_off+8` 守卫（与主代码同源）
- **交互提示污染 JSON 输出 (P2)**：提权提议与修复命令一键执行改查双向
  TTY —— stdout 被重定向（`--json > file`，RMM/AI-Agent 管道场景）时
  静默跳过，不再写脏机器可读输出、不再阻塞 `input()`
- **提权提议不验原因 (P2)**：`_PcapCaptureSession` 新增 `needs_admin`，
  仅 precheck 判定「缺管理员」才提议提权 —— scapy 被禁用/接口解析失败
  不再白弹 UAC（也不再经重启静默丢 `--no-scapy`）
- **首用双次隐私确认消除 (P2)**：`run_monitor_mode` 新增
  `capture_confirmed`，菜单路径（询问已含隐私要点 + 显式选择）跳过 CLI
  首用确认 —— 旧版同屏两问措辞不同，第二问答 n 会静默降级，自相矛盾
- **菜单 `d` 键不再直读 `LAST_RUN` (P2)**：新增 runner 层访问器
  `_has_diagnostic_data()`，收口规则「新代码不直读 LAST_RUN」回到正轨

### 文档

- README 参数表补 `--install-npcap`，系统要求补场景 `[A]` 一键管理员模式

### 测试

- 383 → 396：新增 13 个回归用例（预载竞态双保险、wt 启动参数、盯障接续
  参数、stdout 重定向静默、提权提议原因判定、迁移脚本边界含越界写）
- 修复环境依赖红测：`_prompt_for_capture` 不可用分支未 mock
  `_is_admin`/`_npcap_installed`（非管理员+已装 Npcap 机器必红）；交互
  提议类测试统一双向 TTY mock —— 管道环境 stdin TTY/stdout 非 TTY 的
  组合会被本版的 stdout 门正确拦截，测试必须密封

## [1.9.9] - 2026-09-03

抓包复核 P0：截断 pcap 的 IP 长度字段修正（用户 Wireshark 打开抓包文件满屏
红底——`TCP ACKed lost segment` / `Dup ACK` 满屏，实测旧文件 61.8% 的包
IP Total Length 虚高，是截断存储未同步长度字段所致，非网络故障）。

### 修复

- **`_capture_strip_packet` 截断重建时同步修正长度字段**：新抽
  `_patch_ip_lengths()`——IP Total Length = 实际字节数、UDP 截断（QUIC 443）
  顺带修正 UDP length 并把校验和置 0（载荷已剥，RFC 768 0=未计算）、重算
  IPv4 头校验和（长度字段变更后原校验和失效）。纯字节操作，延续零工作原则；
  不碰 TCP checksum（载荷剥除后必不符，Wireshark 默认不校验）
- 效果：新抓包在 Wireshark 打开不再有「长度虚高」类专家误报，协议分析
  红底只剩真实信号（dup-ack / zero-window 等本机后台应用流量）
- **新增 `_migrate_pcap.py` 旧文件迁移工具**：对 v1.9.8 及更早版本落盘的 pcap
  就地修正（字节级，不重截断不丢包），输出 `*_fixed.pcap` 供 Wireshark 对照。
  用法 `python _migrate_pcap.py <输入.pcap> [输出.pcap]`

### 测试

- `tests/test_pcap_capture.py` 36 → 41 例：IP.len 与实际一致 / IP 校验和重算
  有效 / web 前 2 包 384B 路径同修 / QUIC UDP length+checksum / 写盘重读稳定
- 迁移工具实测：用户 2026-09-03 的 41154 包 pcap，修正 25427 包后虚高归零
- 全套 17 文件 383 用例全绿；`_smoke_report.py` 238 项断言全绿

## [1.9.8] - 2026-09-03

提权体验遗留项 1：工程师向修复命令一键执行（v1.9.7 只覆盖了 Npcap 安装与
盯障抓包两个功能点，根因建议里的修复命令仍需用户手动开管理员窗口粘贴）。

### 新增

- **根因建议的「管理员修复命令」一键执行**：规则建议中带 `(管理员)` 尾标的
  netsh 命令（目前唯一生产者：MTU 黑洞规则的接口 MTU 修复）在诊断打印完后
  交互式提议执行——输入序号（可逗号多选，去重保序）→ UAC 确认 → 在独立
  `cmd /k` 管理员窗口运行（窗口保持打开可核对结果/错误码，执行完回 NetPulse
  复测）。NetPulse 自身不修改系统配置，命令文本与报告显示逐字一致
- `_extract_admin_fix_commands()`：只提取带 `(管理员)` 标记的命令段，无标记的
  netsh 文本（如 `netsh winhttp show proxy` 查看类）一律不提取，防误执行；
  去重保序、剥离标记与尾部标点
- 挂钩点 `_print_diagnosis()` 尾部：场景完成屏 / CLI `--diagnose` 两条路径
  同享；非 TTY（脚本/管道）与用户跳过时零打扰

### 测试

- `tests/test_elevation.py` 13 → 27 例：提取语义（有/无标记、去重、标点剥离、
  None 安全）/ 一键执行交互（非 TTY 跳过、Enter 跳过、序号执行、多选去重保序、
  非法输入、ShellExecuteW 拒绝降级）/ `_print_diagnosis` 挂钩
- 全套 17 文件 378 用例全绿；`_smoke_report.py` 238 项断言全绿

## [1.9.7] - 2026-09-03

启动性能与提权体验专项。双击启动到菜单 5-6s → 实测 warm 2.6-3.2s（瘦身后
exe 25.9→18.6MB，scapy 延迟到菜单渲染后加载）；「发现需要管理员 → 手动关闭 →
右键管理员运行」的手工断档改为一键自提权重启。诊断逻辑零变更。

### 新增（PR-2 · scapy 懒加载）

- 顶层 `import scapy` 改为占位符 + `_load_scapy()`：`main()` 一进来就开 daemon
  线程预加载，菜单先渲染；5 个直接使用 scapy 裸名的函数（`DHCPDetector.detect_scapy`
  / `_capture_default_iface` / `_capture_strip_packet` / `PcapAnalyzer.analyze`
  / `_dns_track`）入口统一 `_ensure_scapy()` 收尾——选到二层模块时通常已加载完，
  零等待
- `ensure_scapy()` 入口先等预加载收尾（防加载中途被误判「未安装」走进安装询问）；
  `_reload_scapy()` 与启动路径同源（旧版手工列 globals 漏绑 TCP/DNS，顺手修复）
- 长期约定入 AGENTS.md：引用 scapy 裸名的函数入口必须先 `_ensure_scapy()`；
  测试 mock `netpulse.conf` 前先完成绑定

### 新增（PR-3 · 自提权重启）

- `_relaunch_elevated()` / `_offer_elevation_relaunch()`：`ShellExecuteW("runas")`
  自提权，UAC 确认后新管理员窗口接续当前意图，旧窗口退出；提权失败/用户取消
  打印降级提示后继续原流程（不藏退路）
- **提权窗口优先经 Windows Terminal 启动**（`wt.exe -d <目录>`）：提权后默认
  conhost 的黑底默认样式与用户配好的 WT 主题不一致，显式走 wt 可让两种权限
  下窗口样式统一；wt 不可用回退直接启动
- 三个提权入口：场景菜单新增 `[A] 管理员模式`；Npcap 安装失败分支
  （提权重启后走新 `--install-npcap` 落点，装完不退出直接回菜单）；盯障抓包
  不可用且仅缺管理员权限时（`_prompt_for_capture` 传 `--monitor N` 接续参数，
  提权窗口直接续盯）
- 两个菜单标题加权限徽标（`[管理员模式]` / `[普通权限]`），开屏即可见

### 变更（PR-1 · 打包瘦身）

- `NetPulse.spec` / `build_exe.ps1`：
  - `excludes = ['cryptography', 'tkinter']`——cryptography 仅 scapy TLS 层需要
    （NetPulse 只用 ARP/DHCP/DNS/ICMP/TCP，scapy 对缺失自动降级，frozen 实测
    `scapy.all` 导入 1.11s→0.64s）；tkinter 此前在 hiddenimports 白拖 ~3MB
  - datas 移除重复打包的 `netpulse.py` 源码（Analysis 已冻结进 PYZ）
  - 关闭 UPX（解压发生在每次启动反向拖慢 onefile；且是 Defender/SmartScreen
    误报大户，拉长冷启动扫描）
- 效果：exe 25.9→18.6MB；warm 启动实测 3.4s→2.6-3.2s（PR-2 后菜单渲染更早）

### 测试

- 新增 `tests/test_scapy_lazy.py`（8 例）：懒加载语义/幂等/占位符约定/
  `_reload_scapy` 同源
- 新增 `tests/test_elevation.py`（13 例）：提权启动参数构造（wt 有无/引号）/
  ShellExecuteW 分支/确认交互/`--install-npcap` 落点/场景菜单 `[A]` 键
- 全套 17 文件 364 用例全绿；`_smoke_report.py` 238 项断言全绿

## [1.9.6] - 2026-09-03

交互菜单补口（设计稿 `design/menu-entry-plan.html`，审计结论：34 个 CLI 参数位中
6 项装维级功能无任何菜单入口）。装维不加参数原则收口——关键功能必须在命令行窗口
内可达。CLI 参数与既有行为零变更。

### 新增

- **场景 `[7]` 盯障增加抓包取证询问（`--capture` 的菜单入口）**：时长问完后先跑
  precheck 亮状态行——可用时询问 `[Enter=不开启 / y=事件切片 / f=全程 /
  s=切片+改上限]`（Enter 与 CLI 默认关闭一致；`s` 追问 MB 上限，非法输入回退
  默认 64）；不可用时（非管理员/无 Npcap/scapy 禁用）只显客户语言原因 + 回车
  继续，不出"选了也白选"的选择题，统计层照跑。首次隐私确认沿用既有
  `.capture_ack` 落标记逻辑
- **工程师菜单新增 `d` 键：生成脱敏调试包（`--debug-bundle` 的菜单入口）**：
  上报排障主通道；无诊断数据时提示先跑一次诊断（不像 CLI 那样自动跑全诊断，
  避免 30-120 秒意外等待），有数据时输出到报告目录
- **单选模块 JIT 询问三处**（仿 `_prompt_for_port_targets` 已验证范式，仅
  单选且 TTY 时触发，Enter=安全默认）：网页体检追加站点
  （`--web-target`，上限 5 个）；测速换节点（`--speedtest-node`，数字 ID 同步
  切 `ookla_server_id`，一次会话只问一次）；iperf3 测速口径 TCP/UDP
  （`--iperf3-udp`，服务器已具备时追问）

### 明确不做（防菜单膨胀，理由见设计稿 §6）

- `--monitor-target / --monitor-load / --load-url` 不进菜单——保住工程师 `m`
  键"零输入直接跑"的刻意设计
- 调优旋钮（port-force/timeout/concurrency、tcpcc-max、iperf3-duration 等
  17 项）维持 CLI-only

### 测试

- `tests/test_v196_menu_entry.py`（19 项）：抓包询问四分支 + 非 TTY/不可用
  降级、场景 `[7]` 透传、`d` 键两态、web/测速节点/iperf3 口径 JIT 接线
- 全量回归 343 项通过

## [1.9.5] - 2026-09-02

健康结论卡对齐习惯优化（继 v1.9.4 紧凑化后，按用户目检反馈调整）。

### 修复

- **健康卡 `.diagnosis.healthy` 内容居中改为左对齐**：v1.9.4 把健康卡整句
  水平居中并去掉 `margin-bottom: 12px`，卡片呈"按钮状"。但与问题诊断卡
  的 dhead 左对齐基线不一致，阅读时眼神要在卡片中央移动，与全仓报告
  "标题/内容左对齐"风格不符。现去掉 `justify-content: center` 覆写，
  回到 flex 默认 `flex-start` 左对齐；保留 `align-items: center` 让内容
  在卡内垂直居中；v1.9.4 的紧凑参数（padding 9px / row-gap 4px /
  line-height 1.4 / 底部空距 0）全部保留，避免"两行空白"观感回退。
  健康卡与问题诊断卡的 dhead 现在共享同一对齐基线

### 测试

- `tests/test_v194_layout.py`（6 项）：dhead 居中改为"无 justify-content
  覆写 → 左对齐"断言；其余 5 项（紧凑参数、hero .sub 截断、todo ok
  绿底、问题卡基线、全绿/有问题两场景分支）保持不变
- Chrome 无头目检（cards.html，5.5k）：健康卡 dhead 与问题卡 dhead 左对齐
  基线一致、内容垂直居中、紧凑高度保留

## [1.9.4] - 2026-09-02

系统性排查报告 HTML 中「标题行 + 下方留白 = 两行空白观感」类排版问题
（继 v1.9.3 修健康卡居中后，同类的其余容器一并收口）。

### 修复

- **健康卡 `.diagnosis.healthy` 仍偏空**：v1.9.3 已整句居中、去掉底部
  12px 空距，但 padding 14px + row-gap 6px 让卡片仍像「两行」。现收紧为
  padding 9px 20px、row-gap 4px、line-height 1.4、badge padding 5px 14px，
  呈紧凑按钮状，单行即满
- **`.hero .sub` 长文字被 gauge 挤换行成两行**：verdict + 生成时间戳一行
  超宽时被 132px 圆形 gauge + 36px gap 挤成两行。现 `white-space: nowrap`
  + `overflow: hidden` + `text-overflow: ellipsis` + `min-width: 0`，
  次要时间戳截断保留 verdict
- **「所有核心检测通过」分支 `.todo.ok .impact` 无背景样式**：该分支的
  impact 直接挂在 `.todo.ok` 内（不经 `.issue`），旧 `.issue .impact`
  规则匹配不到 → 绿勾标题下挂一行无样式的灰字，观感像第二行空白。
  现补 `.todo.ok .impact` 绿字 + 浅绿底（与 `.issue.ok .impact` 同风格）
- **回归保护**：问题诊断卡（`.diagnosis .dhead` 左对齐、margin-bottom
  12px）与 `.diagnosis .rcard` 基线未受健康卡紧凑化误伤

### 测试

- 新增 `tests/test_v194_layout.py`（6 项）：健康卡紧凑化 CSS、hero .sub
  nowrap/ellipsis、todo ok .impact 绿底样式、问题卡 dhead 基线未回退、
  全绿场景渲染 `.todo ok` 分支含 `.impact` 行、有问题场景走 `.diagnosis`
  （非 healthy）。套件累计 14 文件 / 330 用例全绿 + `_smoke_report.py`
  192 项断言通过

## [1.9.3] - 2026-09-02

现场实测反馈修复（场景模式易用性 + MTU 误报 + 报告展示口径，三处均来自
真实客户现场报告核对）。

### 修复

- **工程师模式没有返回场景模式的入口**：场景主菜单 [9] 进入的模块级菜单
  （工程师模式）此前只能 `q` 直接退出整个程序。现新增 `r` = 返回场景模式
  主菜单（`r` 不与分类字母 a/b/c、模块 key、命令 m/e 冲突；置于模块解析前）。
  菜单底部与快捷提示同步更新
- **MTU 误报「路径 1500 < 接口 4294967295」**：Windows 回环口
  （Loopback Pseudo-Interface 1）NlMtu=4294967295（0xFFFFFFFF，-1 无符号）
  被 `Get-NetIPInterface` 收进 `local_mtus`，规则 `max()` 把它当本机最大 MTU
  伪判 MTU 黑洞（现场报告：差 4294965795）。修复：
  - 探测/规则/证据三侧统一过滤（回环名 + MTU ∈ [68, 65535] 双保险，
    `_clean_local_mtus` 共用 helper）
  - 判定对比对象从「全列表极值」改为「默认路由出口接口」（探测时标记
    `egress`，与盯障模式 `_default_route_if_mtu()` 同口径）——未承载路由的
    VPN 虚拟口（如 ZeroTier 2800）不再污染判定
- **MTU 修复建议写占位符「接口名」**：netsh 命令本可直接内嵌真实接口名，
  却让用户自己去找。命中时建议现直接给出接口名（egress/最大有效项），
  无名字才回落占位符
- **网关延迟图「平均 0ms」误导**：Windows ping 对局域网（<1ms）一律输出
  整数 0，图表标题直写「平均 0ms」像测量失败。图表 cap / 模块 verdict /
  summary 有样本时统一显示「平均 <1ms」
- **网关折线图红点歧义**：峰值点无条件标红（局域网 1ms 峰值也像故障点，
  与「经常断网」场景叠加极易误读）。现仅峰值 ≥50ms 标红点（带 hover
  title），其余不画点；折线图底部补 0ms 刻度
- **无故障结论卡「两行、第二行空白」观感**：健康分支 `.diagnosis` 卡片
  内容左对齐且底部留 12px 空距。现 healthy 卡整句水平居中、去底部空距、
  窄屏允许换行仍居中

### 变更

- 版本 1.9.2 → 1.9.3
- 回归测试新增 `tests/test_mtu_loopback_regression.py`（13 项：回环过滤 /
  egress 优先 / 兜底带接口名 / 真命中仍报 / 证据链清洗 / 红点阈值 / <1ms 文案）

## [1.9.2] - 2026-09-02

代码审查第二批修复（逐行扫描 + 移除行为审计两个角度交叉确认）。

### 修复

- **MTU 接口名键反转（更正 v1.8.3 的错误修复）**：生产者 `MTUDetector` 发的键一直是 `interface`（`InterfaceAlias`），v1.8.3 按测试 fixture 误改为读 `name`——真实运行里证据链接口名自 v1.8.2 起一直是空。现消费端（`_evidence_mtu` + builder 回落）统一读 `interface`，测试 fixture 全部对齐生产者真实键形
- **丢包误判修复补全到生产者侧**：P0-05 只修了展示层 `_issues_external`，`ExternalNetworkTester.detect()` 自产的 `external_high_loss` issue 仍无条件 critical（徽章/健康分路径继续误判）——现同样按 TCP 劣化门控，TCP 全通降 warning
- **空 results 状态逃逸**：wrapper 对空 results 给 `UNKNOWN("未知")`，不在 schema 状态枚举且不计入健康分；旧路径映射为「未检测」——现改回 IDLE，覆盖 v1.8.2 新迁的 6 个模块
- **`--json`/`--verbose` 泄漏 `_evidence` 过渡键**：模块打印发生在 LAST_RUN 装配摘键之前，机器可读输出含 schema 外的私有键——`_cli_print_result` 现过滤
- **`_ev_mtu_blackhole` 排除项漏传 `evd`**（v1.9.1 修了 dns_failure 的同款，漏了这对孪生）
- **Schema v1.2 枚举过期**：根因 id 枚举只有 6 条（缺 mtu_blackhole/tcp_loss_burst）、category 缺 "MTU"、rules 计数 maximum=6——用 8 规则引擎的合法报告会被自家 schema 拒绝；已全部对齐
- **`_classify_module_error`：「无法获取网关地址」误归类** UNAVAILABLE/dependency/retryable=False——这是链路状态错误（插回网线重测即恢复），改 NETWORK_ERROR/retryable=True
- **`_issues_external` TCP 证据缺失时伪造「TCP 建连正常」表述**：tcp_total=0 分支现如实写「TCP 佐证缺失」

### 变更

- `SCHEMA_VERSION` 常量收编三处散落的 "1.2.0" 字面量（build_report / --json-schema / debug-bundle）
- 健康报告分支残留的「整体置信度 100%」改分档显示（P1-04 漏网点）
- 版本 1.9.1 → 1.9.2

## [1.9.1] - 2026-09-02

代码审查修复（对 v1.8.1–v1.9.0 五个提交的复查）。

### 修复

- **`_ev_dns_failure` 排除项漏传证据映射**：共享排除项 helper 的循环调用 `fn(results)` 没透传 `evd`，该规则的排除项一直走旧口径——与 v1.8.4「排除项同源」目标相悖。修复后 raw 与证据不一致时以证据为准（附判别性回归测试）
- **抓包置信度分档尺度错误**：`--capture` 结论徽标把 0-100 百分数（92/85）直接喂给 0-1 阈值的 `_conf_band`——今天碰巧落「高」，但 1-74 区间会全部误判「高置信度」。现先除以 100 归一（74% → 中置信度，附回归测试）

### 变更

- `probe_web_v2` / `probe_nattype_v2` 的 detect 参数改走 `**_module_detect_kwargs(key)`——不再手工拷贝配置映射，杜绝双轨参数漂移（审查发现）
- 版本 1.9.0 → 1.9.1

## [1.9.0] - 2026-09-02

V2 模型收口收官（审计 P0-03）：JSON Schema v1.2——**evidence 升为一等结构**，`_evidence` 过渡键移除。

### 新增

- **`LAST_RUN["evidence"]` 独立映射**：`{module: [Evidence...]}`，v2 分支夹带在模块 res 里的过渡键 `_evidence` 由 `_extract_evidence_map` 在 LAST_RUN 装配时摘出——模块 results 恢复纯净，证据不再混进模块数据落盘
- **Schema v1.2**（`schema/netpulse-result-v1.2.json`，v1.1 留档）：`schema_version` 固定 `1.2.0`；`tech.evidence` 定义为一等结构（module → Evidence 列表，字段 id/source/metric/value/unit/timestamp/confidence/metadata）；`--json-schema` 输出同步
- **调试包**：zip 新增脱敏 `evidence.json`（system + diagnostic + evidence + log）
- 证据链 builder 以 `evd` 参数接收证据映射（`_enrich_diagnosis_evidence` / `_build_diagnosis_with_evidence` 透传，build_report 与场景路径均接入）；模块无证据/映射损坏时回落旧口径，文案不变

### 变更

- build_report：`schema_version` 1.1.0 → 1.2.0，`tech.evidence` 进入 JSON 导出（与 `tech.raw_results` 平级）
- 版本 1.8.4 → 1.9.0（导出结构演进，minor）

### 验证

- 端到端：LAST_RUN（独立 evidence 映射）→ build_report → `tech.evidence` 含两模块证据 + `raw_results` 无 `_evidence` 残留 + HTML/JSON 证据链文本同源
- 测试：全套件 12 文件全绿（diagnosis 68 / probes 67），新增 `_extract_evidence_map` 摘键/空证据/纯净 results 断言

## [1.8.4] - 2026-09-02

V2 模型收口第三步（审计 P0-03）：8 条根因规则的证据链（支持项 + 排除项）全部与模块自证 Evidence 同源。

### 新增

- **bufferbloat / nattype 补证据**：`_evidence_bufferbloat`（bloat_ms + idle/loaded metadata + grade + load_warning）与 `_evidence_nattype`（nat_behavior + cone_type）；`probe_bufferbloat_v2` / `probe_nattype_v2` 注册（nattype 的 `servers` 与旧路径 `_module_detect_kwargs` 同源），`_V2_PROBES` 达 11
- **排除项同源**：`_ev_gateway_reachable` / `_ev_external_reachable` 两个共享排除项 helper 优先读 gateway/external 自证 Evidence；`_ev_wan_interruption`（网关无丢包）、`_ev_gateway_loss`（DNS 全正常）、`_ev_tcp_loss_burst`（MTU 相符）、`_ev_bufferbloat`（网关空闲延迟）的 builder 级排除项同步迁移——全部带旧口径回落

### 测试

- `test_probes.py` +5（66 用例）：两个新 probe 冒烟 + 新证据源键断言 + 注册表 11 个
- `test_diagnosis.py` +3（68 用例）：排除项同源断言（注入 `_evidence` 与旧口径文本逐字一致）+ bufferbloat/nattype 支持项同源
- 版本 1.8.3 → 1.8.4

## [1.8.3] - 2026-09-02

V2 模型收口第二步（审计 P0-03）：报告层证据链开始**消费**模块自证 Evidence，不再只从原始 dict 二次解析。

### 变更

- **证据链与模块证据同源**：`_ev_dns_failure / _ev_wan_interruption / _ev_wifi_weak / _ev_gateway_loss / _ev_mtu_blackhole / _ev_tcp_loss_burst` 六个 builder 的**支持项**优先取模块 `_evidence`（v1.8.2 probe 认证数值），缺证据/结构损坏时回落旧口径（原地取值），文案逐字不变；**排除项**本批仍读原始 dict（跨模块上下文，下一批迁移）
- `probe_gateway_v2` 的丢包 Evidence 补 `sent/received` metadata（证据路径可生成「N 发 M 收」后缀）
- **修复**：`_ev_mtu_blackhole` 旧口径读 `local_mtus[].interface`（字段实为 `name`），接口名一直显示 `None`；两条路径统一读 `name`
- 版本 1.8.2 → 1.8.3

### 测试

- `test_diagnosis.py` +8（65 用例）：`TestEvidenceChainConsumption` 断言同一数据「注入 _evidence」与「旧口径」两条路径产出的证据项文本**逐字一致**（同源证明），覆盖 6 规则 + 无证据回落 + `_evidence` 结构损坏不崩
- 端到端合成验证：失败 DNS + 健康 gateway → `dns_failure` 根因支持项来自证据路径，HTML 报告证据链同步

## [1.8.2] - 2026-09-02

V2 模型收口第一批（审计 P0-03）：`external` / `dns` / `wifi` / `tcpstats` / `mtu` / `web` 六个模块进入 V2 双轨并产出结构化 Evidence（`gateway` 此前已原生）。状态/指标口径与旧 Tester 路径零差异（同一 `determine_status`，metrics 全保留）。

### 新增

- **Evidence builders**：`_evidence_external / _evidence_dns / _evidence_wifi / _evidence_tcpstats / _evidence_mtu / _evidence_web`——只记录根因规则实际读取的字段（与 `_rule_*` 同源），模块 error/数据缺失 → 空列表（证据缺失 ≠ 证据为 0）
- **4 个新 v2 probe**：`probe_external_v2 / probe_tcpstats_v2 / probe_mtu_v2 / probe_web_v2`（web 的 `extra_targets` 与旧路径 `_module_detect_kwargs` 同源）；`_V2_PROBES` 达 9 个
- `_wrap_as_diagnostic_result(evidence_fn=...)`：迁移期旧 results → Evidence 的统一通道，生成失败不阻断主结果

### 变更

- **Evidence 持久化（过渡）**：v2 分支成功路径把 `result.evidence` 以保留键 `_evidence` 随 res 进入 `LAST_RUN.results`，JSON 导出 `tech.raw_results` 可见（实测 `tcpstats --json` 含完整证据块）；报告层直接消费 Evidence 后移除该过渡键
- 版本 1.8.1 → 1.8.2

## [1.8.1] - 2026-09-02

质量收口批次：专家审计整改——判定口径/隐私文案/压测分级修正 + 测试入仓。不新增任何 Probe。

### 修复

- **外网丢包误判（审计 P0-05）**：`_issues_external` 曾用 `if loss >= 5` 无视 TCP 状态直接报「异常/问题在运营商侧」，与自身注释口径（只在 TCP 同步劣化时升级）矛盾——ICMP 限速场景被误报为真丢包。现仅 TCP 有目标建连失败时升级异常；TCP 全通降级为「ICMP 限速」警告；TCP 证据缺失（tcp_total=0）同样不给故障级结论。附 6 条回归测试
- **抓包隐私文案校准（审计 P0-06）**：HTML 报告/首次确认/README 的「不含任何应用内容/只存包头」改为如实描述——DNS 查询域名 (QNAME)、HTTP Host、TLS SNI 可能被记录，不保存普通 TCP/HTTP 应用载荷；四处同步补充「抓包分析当前仅覆盖 IPv4」

### 变更

- **压力级模块不随 `all` 执行（审计 §12）**：`tcpcc`（1600 并发压测）从 `--modules all`、交互菜单 `0/all/*`、debug-bundle 全诊断中排除，运行时打印提示；展开口径统一走新增的 `all_module_keys()`
- **置信度分档显示（审计 P1-04）**：CLI 根因输出/HTML 报告/一句话报障/盯障置信度徽标不再显示伪精确百分比，改「高/中/低置信度」三档（`_conf_band`，≥0.75/≥0.5）；JSON 保留原始数值
- **模块错误语义化（审计 P1-01）**：`_wrap_as_diagnostic_result` 不再把所有模块错误统一为 `MODULE_ERROR/retryable=True`，按错误文案特征映射 TIMEOUT / PERMISSION_DENIED / UNAVAILABLE / NETWORK_ERROR（兜底 COMMAND_FAILED），retryable/severity/exception_type 随之设置
- **旧 Issue 不再伪造置信度（审计 P1-02）**：旧结果包装的 `Issue.confidence=None`（此前统一 0.85）；`Issue.confidence` 类型放宽为 `float | None`
- `render_report_html` 标记 DEPRECATED（零调用点死代码，稳定版后删除）
- 版本 1.8.0 → 1.8.1；README 同步（版本/隐私边界/置信度描述/目录结构）

### 新增

- **测试入仓（审计 P0-01）**：`tests/`（12 个文件 / 276 用例）移出 `.gitignore`；fixtures 全面脱敏——真实设备 MAC/GUID/hostname/ZeroTier 网络 ID/全球 IPv6 前缀 → 02/06 本地管理 MAC、RFC 3849 文档前缀 (`2001:db8::/32`)、假 hostname；`tests/fixtures/private/` 本地忽略。clone 后即可逐文件跑 `python tests/test_xxx.py`
- **诊断回归矩阵**（审计 P1-05）：`tests/test_diagnosis_matrix.py` 覆盖审计 §5 组合场景（全 OK/全 FAIL→LAN、网关 OK 其余 FAIL→WAN、仅 DNS→DNS、仅 TCP→传输层、高负载→Bufferbloat）+ 模块自身超时不得当网络证据的边界
- **XSS 回归**（审计 §9）：`tests/test_html_escape.py` 恶意 SSID/hostname/DNS 名/URL 四类样本全链路（LAST_RUN → build_report → customer 渲染），断言无标签注入 + 属性通道（data-copy）引号转义
- `CLAUDE.md`（AI 协作入口，指向 AGENTS.md + 收口硬规则）

## [1.8.0] - 2026-09-01

盯障抓包取证层（阶段 F 第二步 / PR-F1~F5）：统计层说「有病」，抓包层给「证据」。`--capture` 显式开启（默认关闭，需 Npcap + 管理员），事件触发自动落盘切片 pcap + 离线三信号分析，结论联动置信度。隐私红线：**只存包头，不存任何应用内容**。

### 新增

- **抓包核心（PR-F1）**：`_PcapCaptureSession`（AsyncSniffer + BPF `ip and (icmp or udp port 53 or tcp or udp port 443)`，显式 v4）；`_capture_strip_packet` 隐私剥离——80/443/8080 每流**前 2 包**保留头部 +384B（提取 Host/SNI 用），QUIC 头 +16B，DNS/ICMP 整包，其余 TCP 剥到头部；`_PcapRingBuffer` **字节记账**环形缓冲（默认 64MB，`--capture-mb` 8 下限），超限挤最旧并如实报告挤出数；prn 回调零工作原则（只截断入队，分析全部后置）。检查链四级降级（--no-scapy / scapy 缺失 / Npcap 缺失含 npcap.com 安装指引 / 非管理员），任一失败给客户语言原因、统计层照跑、退出码不变
- **事件触发切片（PR-F2）**：outage / jitter_burst / tcp_fail / tcp_retrans_burst 事件结束后 30s 落盘**前后各 30s** 窗口切片（`monitor_时间戳_slice_类型.pcap`，Wireshark 直开；mtu_mismatch 是持续态不触发）；盯障主循环 5s 增量跑事件检测（复用 `_detect_monitor_events` + 抽取的 `MonitorSession._tcpstat_quality`）；报告事件表挂切片链接；`_cleanup_old_captures` 超 7 天或超 10 个，下次运行时自动清理（措辞如实）；`--capture full` 全程单文件模式
- **离线证据分析（PR-F3）**：`PcapAnalyzer` + `CaptureDiagnostic`——按 (src,sport,dst,dport) 方向流重组：同 (seq,len) 间隔 ≤1s 计重传（>1s 视为应用层重发不计）、连续重复 ack ≥3 计 dup-ack、SYN 反复无应答单独计数（不算数据重传）、RST/零窗口、full-size(>1200B) 同序号 ≥3 次判**停滞**；DNS query→resp 配对计时（>1s 慢查询）；SNI/Host 从 384B 窗口解析（越界记 `sni_truncated` 不误报）。**三信号 PMTUD 判定**：A=ICMP 3/4（含下一跳 MTU）、B=握手 MSS≥1400 + full-size 停滞 + 小包正常流动、C=SYN MSS>路径 MTU−40（由统计层提供）——A 或 B∧C 判黑洞，仅 B 或重传率 ≥8%（≥50 段）判链路丢包；MSS<1460 本身不是判据（PPPoE 1452 正常）
- **结论联动（PR-F4）**：`_apply_capture_evidence` 对全部切片离线分析合并——suspected_* 追加进盯障结论/建议/摘要（不推翻统计层判定，抓包永远不是规则前置）、verdict stable→degraded、对应事件根因标注 `🔬 抓包分析` 徽标、**置信度**：黑洞确认 92% / 链路丢包·DNS 佐证 85%（无证据不出该字段）；报告 banner 置信度徽标 + 抓包面板「证据分析」行（重传/dup-ack/RST/零窗口/ICMP/SNI 提取/DNS 汇总）+ JSON `capture.analysis` 块
- **首次使用确认（PR-F5）**：`--capture` 首次运行弹隐私说明（只存包头/不存账号密码内容/域名会出现/自动清理策略）需确认，`reports/captures/.capture_ack` 记住选择只问一次；非交互环境不阻塞（--capture 即显式授权）；拒绝则降级仅统计层盯障照常

### 变更

- 版本 1.7.0 → 1.8.0；README 同步（特性/用法示例/参数表/盯障报告节/可选依赖表/目录结构）；captures 目录在 `reports/` 下，已被现有 .gitignore 规则覆盖无需新增
- **实机修复：默认路由接口取错索引**——scapy 2.7 的 `route()` 返回 3 元组 `(iface, gw, dst)`，原取 `[2]` 把网关 IP 当接口名传给 AsyncSniffer，嗅探线程静默死亡而主流程仍报「已启动」（实测 0 包）。现 `_capture_default_iface()` 取 `[0]` 并校验在 `get_if_list()` 清单内（不符回退 `conf.iface`）；`start()` 加 1s 线程验活，死了按启动失败降级并给原因，杜绝「已启动 + 0 包」假成功

### 验证

`tests/` 190 → 256 项：新增 `tests/test_pcap_capture.py` 36 项（RingBuffer 字节记账/剥离矩阵数值验证/切片窗口与命名 rdpcap 回读/清理年龄+个数双策略/检查链降级/finish 挂链/首次确认 5 态/接口解析 4 态 + precheck 挂接/嗅探线程验活死活两态）、`tests/test_pcap_analyzer.py` 20 项（方案 §9.1 场景 1-8：三信号各分支/PPPoE 不误报/拥塞 vs 黑洞/SYN 重传口径/边界（>1s 不计、dup-ack<3 不计）/SNI 截断/DNS 慢查询/pcap 文件输入与 JSON 序列化）、`tests/test_pcap_evidence.py` 10 项（联动结论/verdict 升级/置信度 92·85/事件标注/C 信号来自统计层/坏文件缺文件兜底/无证据不改结论/HTML 徽标与证据行）。`_smoke_report.py` +9 项 v1.8.0 断言（真实调用验证：三信号判黑洞、RingBuffer 挤出、剥离矩阵、临时 pcap 走 `_apply_capture_evidence` 全链路、确认标记免问）、共 244 项全绿。**实机双轮走查**（Windows 11 + Npcap）：①非管理员 60s——检查链第 4 级拦截、客户语言降级、统计层照常出报告、无残留 capture 块；②管理员 240s `--monitor --capture full --monitor-load`——接口解析正确（NPF 设备名）、40,796 包入环形缓冲仅 2.5MB（隐私剥离实效，均值 ~62B/包）、full pcap 3.1MB 落盘、分析块提取真实 SNI（`sg.tgalileo.com`）与 HTTP Host（`szextshort.weixin.qq.com`，即负载下载流量）、128 次 DNS 查询配对 0 慢查询、466 条方向流重传率 0.018%、MSS 全 1460、健康网络三 suspicion 全 False 不出置信度字段、HTML 抓包面板/证据分析行/全程 pcap 链接齐全。

## [1.7.0] - 2026-09-01

盯障模式统计层（阶段 F 第一步 / PR-F0）：给盯障装上 L4 眼睛——主动探测路径 MTU + TCP 重传差分采样，MTU 不匹配（PMTUD 黑洞）类故障从「盯障发现不了」变为自动出事件 + 给改法。零新依赖，无需 Npcap（抓包证据层是阶段 F 后续 PR-F1~F5，目标 v1.8.0）。

### 新增

- **盯障 MTU 探测**：MonitorSession 后台线程对网关/外网目标各跑一轮 `ping -f -l` 二分（576..1472，三态判读：太大/放行/无信号；连续 ≥4 次无信号如实报探测失败，不再把 ICMP 被滤当成假 MTU）；本机侧取默认路由出口接口 MTU（`Get-NetRoute` 最优 metric → `Get-NetIPInterface`，避免 VPN/环回口污染）。接口 − 路径差 ≥100 → `mtu_mismatch` 事件（PPPoE 的 1492 不误报），结论直接给管理员命令 `netsh interface ipv4 set subinterface "接口名" mtu=NNNN store=persistent`
- **盯障 TCP 重传差分**：30s 周期采样系统 TCP 计数器（`Get-NetTCPStatistics` 主路 → `netstat -s` 中英文回退），差分出**会话口径**重传率（区别于 diagnose 的开机累计口径）；发送增量 ≥5000 才判率（分母保护），≥5% → `tcp_retrans_burst` 事件；与 MTU 事件同时出现时提示「大概率同源，先改 MTU 复测」
- **主动负载 `--monitor-load` / `--load-url`**：盯障开始 60s 后流式读取 15s（默认微信安装包 CDN 大文件，可换地址），制造 full-size 下载流量——空闲网络没有大包可丢，重传统计需要真实负载才有分母；读即丢弃不落盘，报告记录实际读取量
- **diagnose 新规则 ×2**：`mtu_blackhole`（路径 MTU 显著小于接口 MTU，HIGH；tcpstats 重传率 ≥5% 佐证时置信度 0.75 → 0.92）、`tcp_loss_burst`（开机累计重传率 ≥5%，MEDIUM，描述带口径警示并建议盯障复测确认）；PROFILE_RULES 的 web/gaming/slow 纳入，slow 场景补采 tcpstats 模块
- **报告**：盯障 HTML 新增「MTU 与传输质量」面板（路径/接口 MTU 表 + 重传率时序图）与 TCP 重传率指标卡；CSV 新增逐区间 `tcp_retrans` 行；JSON 含完整 `mtu` / `tcp_quality` 块

### 变更

- `_probe_path_mtu` / `_tcp_stats_snapshot` 分别从 MTUDetector / TCPStatsTester 提取为模块级函数：diagnose 单次采样与盯障周期采样共用同一探测/解析逻辑（提取前已 grep 核对全部消费者）
- `_monitor_conclusion` 改追加式：MTU/重传结论与任何 verdict 并存——stable 升级 degraded，carrier/internal/dns 定位保持不变（统计层不覆盖中断定位）

### 验证

`tests/` 141 → 190 项：新增 `tests/test_monitor_stats.py` 31 项（MTU 探测中英文输出二分收敛/三态判读/无信号放弃、快照双路采集与假零修正、`_default_route_if_mtu`、事件判据、结论矩阵、常量契约）；`tests/test_diagnosis.py` +18 项（新规则口径/置信度/不误报、场景过滤纳入）；规则数 6 → 8 的既有断言同步修正 16 处（三个测试/smoke 文件）。`_smoke_report.py` +20 项 v1.7.0 断言、共 234 项全绿。实机 90s `--monitor --monitor-load` 走查：MTU 双目标探测 1500/1500（正确不报事件）、会话重传率 0.14%（分母 12583、护栏生效）、负载 15s 读取 117.4 MB 未落盘、CSV/HTML/JSON 产物齐全。

## [1.6.1] - 2026-09-01

代码审查修复 10 项（审查范围 v1.6.0 场景菜单提交）：2 项经真实构造数据实证的功能失效（导出报告绕过规则过滤、web 场景恒零根因），其余为交互兜底、健壮性与性能。

### 修复

- **场景/CLI 导出报告绕过规则过滤**（首要）：完成屏按场景过滤了根因，但 `export_report → build_report` 链路仍跑全规则 — gaming 完成屏隐藏了「WiFi 信号弱」，存桌面的 HTML 报告却照列（实测复现）。现 `rule_filter` 全链路透传（`export_report` / `build_report` / `_export_reports` / `_export_scene_report`），CLI `--diagnose <profile> --export` 同步
- **web 场景恒零根因**：`DIAGNOSE_PROFILES["web"]` 不采集 gateway/external，而 web 的 3 条规则（dns_failure / wan_interruption / gateway_loss）全依赖这两个模块的数据 — DNS 全断也报「无根因」（实测复现）。现补采 gateway + external（6 → 8 模块）
- **场景完成屏无回车暂停**：`_run_scene` 返回后菜单循环立即清屏，健康分/根因结论/报告路径瞬间被擦（错误路径同样）。新增 `_pause_enter()` 通用暂停；盯障路径的同款 input 拷贝一并收敛
- **Ctrl+C 穿透场景错误兜底**：KeyboardInterrupt 是 BaseException，`except Exception` 拦不住 — 场景中断直接裸抛回溯，`_format_error_for_user` 的「已中断本次检测」成死分支。场景/盯障两处包装改为 `except (Exception, KeyboardInterrupt)`
- **场景报告同日复测静默覆盖**：文件名只到日期（`YYYY-MM-DD_场景名.html`），下午复测覆盖上午记录且无警告。现含时分秒（`YYYY-MM-DD_HHMMSS_场景名.html`）
- **中文 OneDrive 桌面漏判**：原只探测 `OneDrive\Desktop`，中文 Windows 的 OneDrive 重定向桌面是 `OneDrive\桌面`，报告会落进用户看不到的目录。现优先 `SHGetKnownFolderPath(FOLDERID_Desktop)` 一次系统调用解析真实桌面（覆盖一切重定向/本地化），候选探测兜底并补充 `桌面` 变体
- **菜单清屏回退死代码**：`_menu_clear` 先写转义再探返回值，而 `_clear_screen` 只要写入不抛异常就返回 True — VT 未启用的旧 conhost 会打出字面转义乱码，且 cls/clear 子进程回退永不可达；同款块还在 `_module_menu` 逐字重复。现 `_cli_enable_vt()` 返回是否确认启用，`_menu_clear` 先确认再写转义（回退真正可达），`_module_menu` 收敛为调用 `_menu_clear()`

### 变更

- **场景诊断只评一次**：原一次场景运行完整构建报告 2-3 次（完成屏健康分、导出各一次），同一批规则最多被评估 4 遍。现 `_run_scene` 构建一份诊断 + 报告（`build_report` 接受预构建 `diagnosis`），完成屏/导出复用同一份 — 屏幕与文件必然一致，也省掉重复的全量规则评估
- **diagnose 兜底不重复评估**：过滤无命中退回全规则时，原整轮重评（含首轮刚跑过的场景规则，慢速场景 10 次规则执行 vs 6 次足够）。现只补评首轮未跑过的规则，`rules_evaluated` 始终按实际评估条数累计；排除集在兜底路径的拦截不再依赖脆弱的身份比较
- **规则注册表单一来源**：`ALL_RULES` / `_RULE_BY_ID` / `_RULE_ID_OF` 收敛为由 `_RULE_REGISTRY` 单张有序表派生 — 新增规则只加一行，杜绝手工同步漂移导致规则静默退出场景评估（且无测试能发现）

### 验证

`tests/` 136 → 142 项（新增 `TestV161` 6 项：注册表同源、web 规则依赖采集、兜底不重复评估、Ctrl+C 兜底、文件名时分秒、SHGetKnownFolderPath 优先）；`_smoke_report.py` 新增 4 项断言（注册表单一来源、兜底计数、web 补采、文件名时分秒）并随行为更新 2 项（web 模块数 8、版本号 1.6.1），全绿。审查中 2 项实证发现（gaming 报告夹带 wifi_weak、web 零根因）已用构造数据回归确认。

## [1.6.0] - 2026-09-01

装维场景入口（阶段 E 收窄版：PR-A 场景菜单 + PR-B 规则过滤 + PR-C 完成屏/桌面报告/错误兜底）。

### 新增

- **场景菜单（双击即用）**：无参数启动 exe 进入「场景模式」主菜单 — `[1] 网络很慢 / [2] 经常断网 / [3] 网页打不开 / [4] 游戏卡顿 / [5] WiFi 信号差 / [7] 持续盯障（可输分钟数）/ [9] 高级选项 / [0] 退出`。场景选项自动映射 `DIAGNOSE_PROFILES` 跑对应模块组合；`[9]` 高级选项 = 原模块清单菜单（工程师用，行为与 v1.5.x 一致）
- **profile 规则过滤**：`diagnose(results, rule_filter=profile)` 只评估该场景相关规则 — 修复 gaming 场景误报「WiFi 信号弱」等无关根因（gaming 显式排除 wifi_weak，兜底退回全规则时也禁止评估）；CLI `--diagnose` 同步启用
- **场景完成屏**：健康分（复用 `compute_health_score`）+ 一句话根因结论（复用 `_print_diagnosis`）
- **报告存桌面**：场景路径导出到 `桌面\NetPulse\YYYY-MM-DD_场景名.html`（OneDrive 桌面重定向优先探测，不可写退化 `reports/`），完成屏明示绝对路径
- **错误兜底客户语言**：`_format_error_for_user()` — DNS 解析失败 / 权限不足 / 网络超时等常见异常给「中文一句话 + 工程师细节」两段（仅场景路径生效，CLI 输出不变）

### 变更

- `--diagnose` 输出按场景规则集评估（v1.5.3 为全规则），`rules_evaluated` 反映实际评估条数；无命中时退回全规则（排除场景明确排除项），不把异常藏起来
- 无参数启动行为：模块清单菜单 → 场景模式主菜单（原模块清单移至 `[9]` 高级选项）

### 验证

`tests/` 120 → 136 项（新增 `test_v160_scene.py` 16 项：gaming 排除 wifi_weak、兜底退回、OneDrive 桌面路径、错误文案、菜单交互、场景集成）；`_smoke_report.py` 192 → 208 项（+16 项 v1.6.0 断言）。

## [1.5.3] - 2026-09-01

代码审查修复 10 项（审查范围 v1.5.0–v1.5.2 三次提交）：2 项新功能承诺被反转、3 项抖动检测判定缺陷、2 项截断误伤，另有性能、漏检、文案各 1 项。

### 修复

- **首要根因按 severity 排序**（`diagnose()`）：`root_causes[0]` 被 HTML 报告模块折叠策略当作「首要根因」，但原为注册表顺序 — WAN 中断（CRITICAL）叠加 DNS 故障（HIGH）时 DNS 排前，最严重问题的证据反被折叠到一次点击之后。现按严重度降序（同级保持注册表顺序），CLI 清单 / 报障工单 / HTML 卡片同步受益
- **检测范围去重**：`_parse_keys` 保序去重 + `selected_modules` 去重计数 — 重复 token（如 `a c c a` 分类字母重复展开）会使模块双跑、sel > tot，Hero 反而显示「23 项全覆盖」
- **抖动丢包率判据修正**（`_detect_jitter_segments`）：原「窗口样本 ≥ 窗口一半才算完整」与「丢包率 ≥10% 且丢包 <3 次」数学互斥（丢包 ≤2 且 ≥10% ⇒ 样本 ≤20 < 30），丢包率分支从未生效，检测退化为纯计数。现改为：窗口内丢包 ≥3 次，**或**丢包 ≥2 次且样本 ≥10 个且丢包率 ≥10%
- **抖动窗口改真滑动**：原固定 10s 网格步进使跨度 50-60s 的丢包束是否命中取决于与会话起点的相位对齐（同一形态可能报或不报）。窗口起点现锚定丢包时刻（含 ≥3 次丢包的任意窗口都可平移到窗口内最早丢包处而不丢样本），彻底消除网格缝隙漏检
- **抖动窗口计数 O(n²) → O(n·log n)**：每窗对 loss_times / all_times 的全量线性扫描改为 bisect 二分 — 24h 盯障（86400s 上限）汇总从两流 ~75s 降到毫秒级，Ctrl+C 后不再冻结约 1.5 分钟
- **网关单次丢包不再判 both_down**：抖动段分类原 `gw_loss_n >= 1` 与中断判据（网关连续 ≥3 丢包）口径不一致，网关一次孤立 WiFi 超时就把运营商侧抖动误定位为「链路/设备侧」。现需网关同时丢包 ≥2 次
- **跨流重叠去重修正**：抖动段与中断段的重叠抑制原把两流 outage 混在一个池且整段丢弃 — 另一条流 2-3s 的中断与抖动段相切 1s 就吞掉整段 40s+ 抖动。现只与本流中断段比对
- **抖动事件 detail 按段实际跨度描述**：原硬编码「60s 窗口内反复丢包 N/M (P%)」，但相邻触发窗口合并后段可远超 60s、段口径丢包率可低于 10% 触发线（实测打出过「60s 窗口内 … 6/83 (7.2%)」的自相矛盾行）。现按段时长描述（「{N}s 内反复丢包 …」）
- **模块卡正文「结论」行不再截断**：v1.5.1 第三层 60 字兜底误伤本无空间约束的卡片正文 — 打印/PDF 不显示 title，Ookla 成功结论（常态 70-90 字，含上行速率与海外选点警示）与 NAT 对称型双映射地址被拦腰截断，纸质留档缺文。现只截折叠态摘要行（与「检测结果一览」同口径），正文渲染全文
- **测速顶层 error 结论截断**：`_verdict_speedtest` 兜底分支未走 `_err_short` — 执行器把异常 `str(exc)` 整包塞进 error 时可上百字符，原样进 CLI 结论。现统一截断 40 字

### 验证

`tests/` 119 → 120 项（新增 root_causes severity 排序断言）；`_smoke_report.py` 186 → 192 项（新增：丢包率判据生效、57s 跨度相位盲检、跨流不吞段、网关单次丢包不误判、测速 error 截断、正文结论不截断）。24h 盯障（86400s）抖动汇总实测 452ms/流（旧实现 ~37s/流）。

## [1.5.2] - 2026-09-01

盯障模式新增「抖动窗口」检测：偶发掉线最典型的形态不是连续中断，而是短窗口内反复丢包，原事件判定（连续丢包 ≥3 次才报中断、延迟 p95 > 200ms 才报突增）会漏掉这类现象。

背景：用户对 2026-09-01 10:45:33~10:55:33 盯障报告核对数据时发现——全部 14 次丢包（网关 4 次 + 外网 10 次）和 RTT 尖峰都集中在第 390~450s（10:52:03~10:52:59），外网该窗口丢包率 10/61 ≈ 16.4%，但报告结论「监测稳定 / 事件 0 起 / 最长中断 0s」完全没体现，易误导报障方向。

### 新增

- **`_detect_jitter_segments`**：60s 宽、10s 步进的滑动窗口扫描，窗口内丢包 ≥3 次**或**丢包率 ≥10%（窗口样本 ≥ 一半才算完整，防会话尾部 1/10=10% 边界误报）记为抖动窗口，相邻触发窗口合并成段，段界取段内最早/最晚丢包时刻，贴合实际抖动期
- **`jitter_burst` 事件**（`_detect_monitor_events`）：网关段定位 `internal`（内网段抖动）；外网段按窗口内网关状态分 `both_down`（内外同抖）/ `carrier`（运营商/上联侧）/ `unknown`；与 `outage` 中断段重叠时不重复报
- **结论矩阵**：`jitter_burst` 优先级高于 `latency_spike`（有实际丢包比纯延迟突增更重），verdict=`degraded`，conclusion 给出抖动时段与窗口内丢包数，advice 按定位给处置建议（光衰/LOS、路由器日志、与客户掉线记录对齐）
- **root_cause / summary / HTML**：抖动事件带根因标签；summary 追加「抖动集中 N 段」；事件表类型名「抖动集中」

### 验证

用下载目录真实盯障 JSON 重放：检出 2 段（网关 4/29=13.8% internal + 外网 10/38=26.3% both_down，时段 10:52:04~10:53:02），verdict=`degraded`。边界用例：均匀散布 10 次丢包不误报、连续 3 次丢包由中断事件覆盖、单路突发/短会话均正确。`_smoke_report.py` 178 → 185 项。

## [1.5.1] - 2026-09-01

修复测速模块结论信息泄露「代码噪声」问题（报告可信度回归）。

用户反馈：Ookla 测速失败时，报告结论串出 `Protocol error: Did not receive HELLO; input:/VJ+... result:... key:...` 这类 base64 协议握手日志，看起来像代码崩溃。

根因（三层链路每层都缺一道清洗）：

1. 源头（probe）：Ookla 失败时把 `speedtest.exe` 原始 stdout 前 200 字符塞进 error，base64 是协议握手日志
2. 拼装（`_verdict_speedtest`）：把完整 error 原样拼进一句话结论
3. 渲染：详细模块卡「结论」行无长度上限完整展示 verdict

修复（三层组合）：

- 源头清洗：不再塞 `out[:200]`，优先提取 Ookla CLI log 行的 message（error/warning 级优先，info 级流水日志跳过），退化固定文案「speedtest.exe 输出异常 (无有效 result 行)」
- verdict 截短：`_verdict_speedtest` 对失败原因统一截断 40 字 + `…`，模块级 error 分支同样防护
- 渲染兜底：详细模块卡结论统一截断 60 字（与「检测结果一览」同口径）+ `title` 悬停看全文，防任何模块未来塞长文本

同类排查：web / ipv6 / mtu / tcp 等模块 error 均已截断，测速是全仓唯一把原始命令输出塞进 error 的位置。

测试：`_smoke_report.py` 170 → 178 项（新增 base64 噪声回归、源头清洗断言、error 截断断言、渲染兜底 60 字截断 + title 悬停 + 一览行同步截断）。

## [1.5.0] - 2026-09-01

HTML 报告第二轮优化：从「诊断 Dashboard」走向「诊断报告」。依据专家评审 31 条逐条核对源码后落地 6 项（评审中 3 条与代码现状不符，未采纳；2 条与项目红线冲突，列为暂缓）。

### 安全
- **P0 HTML 属性转义**：`_html_esc` 使用 `quote=False` 却把结果拼进单引号 HTML 属性（`title=` / `data-hint=` / `href=` / `data-mod=` / `id=`），恶意 SSID / DNS 名 / hostname 可闭合属性注入标签。现在拆成两个函数：文本节点用 `_html_esc`（不转义引号），**属性值一律用 `_html_attr`**（`quote=True`）；7 处属性拼接点全部复核

### 新增
- **根因证据链**：根因卡新增「为什么这样判断 / 已基本排除」两块，把「事实」与「判断」分开写。注意 B 阶段的 `Evidence` 实体目前只在 gateway 模块构造，覆盖率极低，因此 `RootCause.evidence_ids` 无法直接渲染；新增"规则判定条件 → 证据项"生成层（`_RC_EVIDENCE_BUILDERS`，6 条规则各一个 builder），只读取规则本身验证过的字段，缺失即跳过该条，不伪造数字
- **Hero 增加检测耗时与检测范围**：只跑部分模块时健康分 100 容易被误读成「23 项全正常」，现在 Hero 显示「耗时 18.4 秒 · 检测范围 3/23 项」，部分检测时 chip 带 hover 说明未覆盖项数
- **一句话报障**：根因区底部生成可直接提交给运营商 / 技术支持的文本（时间 + 健康度 + 主要问题 + 实测 + 首条建议），带「复制报障描述」按钮
- **复测命令卡**：每张根因卡给出可复制的复测命令（如 `netpulse dns gateway`），复用已有的 `copyText` 复制能力

### 改进
- **模块折叠收窄**：此前所有问题模块都默认展开，23 个模块里若有 5 个异常会一次刷出 5 张巨型卡片。现在只自动展开首要根因涉及的模块；**无根因时退回旧行为**（规则没命中时不能把异常藏起来）
- **诊断标准归入技术附录**：判定阈值与评分规则原本直接铺在客户报告里（虽已折叠），容易引来「为什么异常就是扣 20 分」的疑问。现在统一收进「技术附录」区块，并明确健康分是用于排序问题优先级的规则分

### 测试
- `_smoke_report.py` 断言 90 → 120+ 项（+30：属性转义单元与 XSS 注入回归、证据链字段、耗时/范围、折叠策略、技术附录、报障卡与命令卡）

## [1.4.1] - 2026-08-31

v1.4.0 代码审查修复：v1.2.0–v1.4.0 有多项路线图标 [x] 但未真正交付的功能，本版本补齐。

### 修复（v1.4.0 未兑现的承诺）
- **Exit Code 真正接入 (D2)**：`compute_exit_code` 此前零调用点，CLI 恒 exit 0。现在 `modules` / `diagnose` 两条路径跑完诊断后按 D2 标准退出（0=OK / 1=警告 / 2=检测出问题）；参数错（无效模块名 / 缺 `--port-target` / 未知 profile）exit 4
- **report.json 对齐自带 Schema (D1)**：`render_report_json` 此前丢弃 `schema_version` 与 `diagnosis` 顶层字段。现在输出与 `schema/netpulse-result-v1.1.json` 必填字段完全一致（`meta` 兼容视图保留），`jq .diagnosis` / `jq .schema_version` 可用
- **`netpulse diagnose <profile>` 子命令 (C4/C8)**：文档记载的调用形式此前是静默空操作（实际只有 `--diagnose` 旗标）。现在两种形式等价；`--diagnose` 路径不再吞 `--export`
- **调试包脱敏补漏 (D3)**：新增公网 IPv6（`ipv6_public_ip` 及文本中的全球单播地址）、STUN 映射地址（`mapped_ip` / `mapped_addr` / `mapped_port` / `public_ip_tcp` / `servers[].mapped_addr`）、文案内嵌的公网 `ip:port` 打码；内网/回环/链路本地地址保留（排障刚需）；`netpulse.log` 由 4 行占位文本改为真实运行概要（模块状态 + 模块级 error）
- **`APP_VERSION` 修正**：常量停留在 1.0.0，报告/CLI 显示与 CHANGELOG 脱节，升至 1.4.1

### 修复（v1.3.0 根因引擎键名错位）
- 6 条根因规则中 3 条对真实数据永不触发或误触发（测试喂的是想象键名）：
  - `_rule_bufferbloat`：改读 `idle_rtt_ms`/`loaded_rtt_ms`/`bloat_ms`（原读不存在的 `idle_latency_ms`），grade 按前缀匹配（实际值为 `"D (较差)"` 等中文串），`load_warning` 时跳过 —— 此前健康网络每次都误报「Bufferbloat 严重」
  - `_rule_wan_interruption`：改读 `tcp_ok`/`tcp_total`（原读不存在的 `overall_status`/`detail`）—— 此前真断网漏报、模块超时反而误报 CRITICAL
  - `_rule_nat_restricted`：改读 `nat_behavior`（原读不存在的 `nat_type`）—— 此前永不触发
  - `_rule_dns_failure`：模块自身 error/超时不再被当成 100% 解析失败（纯工具故障被当网络根因）

### 修复（v1.2.0 B 阶段「输出零差异」回归）
- **网关无网关路径**：v2 probe 失败时错误文案被丢弃、状态从「错误」变「异常」（健康分虚高 10 分）。现在 `_run_module_with_timeout` 把 `.error` 回填到结果且状态恢复「错误」，与旧 `GatewayTester` 零差异
- **报告证据行消失**：`_issues_gateway` 现在同时认旧下划线（`gateway_packet_loss`）与新点分（`gateway.packet_loss`）issue id，「20 发 / 19 收 / 1 丢」证据行恢复
- **Parser 双语缺陷**：`parse_arp_a` 段落正则补中文「接口:」（原英文-only，中文系统返回空表）；`parse_netsh_wlan_interfaces` 补中文字段名（名称/状态/物理地址/信号/通道…），与 LinkSpeedDetector 口径一致；新增中文 fixture（此前 "zh" fixture 实为英文输出，测试从未覆盖中文）

### 修复（Monitor 模式）
- `target_unreachable` / `no_data` / `with_outage` 三类事件的 `root_cause` 不再落到「其他」

### 测试
- 新增 `tests/test_redaction.py`（12 项：IPv6 / STUN / 文案打码 / 内网保留 / 嵌套结构）
- `tests/test_diagnosis.py` 夹具改用生产者真实键名（原喂想象键名），32 → 39 项（+7 回归：模块 error 不触发 / load_warning / UDP 受阻等）
- `tests/test_probes.py` 30 → 39 项（+9：无网关错误语义 / wrap 型 error 保留 metrics / 点分 id 兼容）
- `tests/test_parsers.py` 23 → 29 项（+6：中文 arp / 中文 netsh fixture）

### 已知未完成（如实记录）
- SECTION 1d parser 仍未接入生产调用点（Tester 内部解析仍在用）；接线需先在真实中文 Windows 上做零差异验证（B13 门槛）
- `GatewayTester` 等 5 个旧 Tester 类为已标记 `@deprecated` 的死代码，待 B13 删除
- Monitor 模式 exit code 仍恒为 0（盯障是长驻交互模式，退出码语义待定义）

[1.4.1]: https://github.com/silentcrow09/netpulse/compare/v1.4.0...v1.4.1

## [1.4.0] - 2026-08-31

### 新增
- **Exit Code 标准化 (D2)**：让 PowerShell / BAT / RMM / CI / AI Agent 能稳定判定诊断结果
  - `compute_exit_code(statuses)` 函数
  - **0** = 全部 OK（无异常/警告/超时）
  - **1** = 有 WARNING（网络有可关注项，不阻塞）
  - **2** = 检测出问题（异常 / 错误 / 超时）
  - **3** = 工具执行失败
  - **4** = 参数错（argparse 已处理）
  - **5** = 权限不足
- **`--json-schema` 子命令 (D4)**：输出当前 schema_version + schema 路径，AI Agent / RMM / 飞书 bot introspect 用
- **`--debug-bundle <DIR>` 子命令 (D3)**：生成脱敏调试包
  - `system.json` + `diagnostic.json` + `netpulse.log` 打包成 zip
  - **默认脱敏** SSID / MAC 地址 / 公网 IP / hostname（用户隐私偏好）
  - 脱敏函数：`_redact_value(key, value)` + `_redact_dict(d)` 递归处理嵌套
- **Monitor 模式 root_cause 标签 (D5)**：每次事件附客户可读的根因描述
  - `internal` → LAN/WiFi 内网中断
  - `carrier` → 运营商 WAN 中断
  - `both_down` → 网关 + 外网同时中断
  - `dns` → DNS 解析故障
  - `policy` → 端口策略 / QoS（信息级）
  - `monitor_gap` → 采集间隙（系统睡眠?）
- **JSON Schema 文档 (D1)**：`schema/netpulse-result-v1.1.json`
  - 完整的 JSON Schema (draft 2020-12) 描述 `schema_version: "1.1.0"` 输出格式
  - 包含顶层 9 个字段定义（app/version/schema_version/system/health/diagnosis/modules/tech 等）

### 待执行（D6）
- **D6 · Exit Code 变更预告**：需在 GitHub Discussions 发预告帖（v1.4.0 之前一周）
  - 当前 v1.3.0 默认 exit 0（旧行为）
  - v1.4.0 起按 D2 标准 exit code 返回
  - 用户在 Discussions 发预告后完成 D6

### 测试
- `_smoke_report.py` 126 → **142 项**（+16 项 D 接口标准化 + 脱敏 + JSON Schema 文件存在）
- 脱敏单元测试覆盖：MAC / 公网 IP / SSID / hostname / 普通字段
- Exit Code 单元测试覆盖：全部 OK / 有警告 / 有异常 / 有超时

### 不变更（向后兼容）
- CLI `--help` / `--list` 输出不变（仅新增 `--json-schema` 和 `--debug-bundle` 选项）
- 现有 `--only / --diagnose / --export / --monitor` 完全不变
- HTML 报告布局完全不变
- v1.3.0 默认 exit 0（旧行为）—— D2 标准 exit code v1.4.0 生效，D6 预告

[1.4.0]: https://github.com/silentcrow09/netpulse/compare/v1.3.0...v1.4.0

## [1.3.0] - 2026-08-31

### 新增
- **根因引擎 (SECTION 1f)**：从"23 项独立检测"升级为"故障定位"
  - `RootCause` / `DiagnosisReport` dataclass（id/category/severity/title/description/confidence/evidence_ids/affected_modules/recommendations）
  - **6 条内置规则**：
    - `dns_failure` — DNS 解析失败率 > 50% 且网关可达
    - `wan_interruption` — 网关可达但外网目标全失败
    - `wifi_weak` — WiFi 干扰等级 ≥ 较高
    - `bufferbloat` — 加载延迟比空闲延迟高得多（grade D/F）
    - `gateway_loss` — 网关丢包 ≥ 5%
    - `nat_restricted` — STUN 测得 Symmetric NAT
  - `diagnose(results_dict) -> DiagnosisReport`：主入口，跨模块证据聚合
  - `_module_status_confidence` + `_rule_confidence`：基于模块 status + 证据数量的置信度算法
  - **整体置信度加权**：`overall_confidence` 按 severity 权重 (CRITICAL=3, HIGH=2, MEDIUM=1) 计算
- **5 个 Profile**（用户场景驱动的模块组合）：
  - `slow`：网关 + WiFi + 测速 + Bufferbloat + TCP + DNS
  - `disconnect`：网关 + 外网 + DNS + TCP + 环路
  - `web`：DNS + TCP + Web + TCP 质量 + MTU + 路由
  - `gaming`：网关 + TCP + NAT + Bufferbloat + MTU + TCP 质量
  - `wifi`：WiFi + 网关 + LAN
- **CLI `--diagnose PROFILE`** 子命令：按场景诊断并输出根因分析
- **HTML 报告根因摘要区块**：第一屏（hero 之后）显示主要问题卡（severity 配色 + 置信度% + 影响模块 + 可折叠建议）
- **JSON 报告 schema_version 1.1.0** + `diagnosis` 顶层字段

### 测试
- `tests/test_diagnosis.py` **32 项** unittest（覆盖 6 条规则 + 5 profile + diagnose 主入口 + confidence 加权 + Profile 模块注册验证）
- `_smoke_report.py` 109 → **126 项**（17 项新增 diagnose 集成）
- HTML 报告长度 56505 → 60643 字节（CSS + diagnosis section）
- 用户视觉体验：第一屏直接看到「主要问题 + 置信度 + 建议」，再下拉看 evidence 详情

### 不变更（向后兼容）
- CLI `--help` / `--list` 输出不变（仅新增 `--diagnose` 选项）
- `netpulse <modules>` 旧调用方式完全不变
- JSON 报告新增 `schema_version` + `diagnosis` 字段，旧解析器忽略未知字段即可兼容
- HTML 报告布局变化：hero 之后**插入** diagnosis section（原有 todo / stats / mod 区块不变）

[1.3.0]: https://github.com/silentcrow09/netpulse/compare/v1.2.0...v1.3.0

## [1.2.0] - 2026-08-31

### 新增
- **Parsers 区块** (SECTION 1d)：集中 Windows 命令文本解析
  - `parse_ipconfig(raw)` → `list[NetworkAdapter]`（中英文 Windows 都支持）
  - `parse_route_print(raw)` → `list[RouteEntry]`（含 On-link 判定）
  - `parse_arp_a(raw)` → `list[ArpEntry]`（含 interface 段落归属）
  - `parse_netsh_wlan_interfaces(raw)` → `list[WifiInterface]`（行尾归一化）
- **Probes 区块** (SECTION 1e)：5 模块迁移到 Probe 契约
  - `probe_gateway_v2` / `probe_dns_v2` / `probe_route_v2` / `probe_arp_v2` / `probe_wifi_v2`
  - 统一返回 `DiagnosticResult`，`.metrics` 字段保留旧 results dict 兼容
  - `_V2_PROBES` 注册表 + `_register_probe(key)` 装饰器
  - `_wrap_as_diagnostic_result()` helper（B8-B11 共享 dict→DR 包装）
- **`CONFIG` 顶层字典**：把散落的 `PORT_PROBE_CONFIG` / `SPEEDTEST_CONFIG` / `NATTYPE_CONFIG` / `WEB_CONFIG` / `TCPCC_CONFIG` 集中到 `CONFIG["port"]` / ...
- 旧 CONFIG 名字作为 alias 指向 CONFIG 子项（dict 引用同一对象，零侵入）

### 变更
- `_run_module_with_timeout` 双轨化：key 在 `_V2_PROBES` 走 probe 路径，否则走旧 Tester.detect()
- 5 个 Tester 类加 `@deprecated v1.2.0 (B7-B11)` 注释（仍被 probe 函数调 detect()，等 v1.3.0 用户无感知后再硬删除）

### 测试
- `_smoke_report.py` 60 → **109 项**（含 parser + probe + CONFIG 集中化 + 双轨分支）
- `tests/test_parsers.py` **23 项** unittest（覆盖 4 parser + dataclass + 边界场景）
- `tests/test_probes.py` **33 项** unittest（覆盖 5 probe + helper + status 推导）
- HTML 报告长度 56505 字节零差异（用户视觉零回归）

### 不变更（向后兼容）
- CLI / HTML / JSON 字段完全一致
- `--list` 仍列 23 项
- 用户感知：`netpulse gateway` / `dns` / `route` / `arp` / `wifi` 输出与 v1.1.0 逐字一致
- 旧 `STATUS_KEY` / `STATUS_COLORS` / `STATUS_BAR_ORDER` / `PROBLEM_STATUSES` 完全保留

[1.2.0]: https://github.com/silentcrow09/netpulse/compare/v1.1.0...v1.2.0

## [1.1.0] - 2026-08-31

### 变更（内部基建，**无对外行为变化**）
- V2 演进路线图（A 线路）阶段 A 完成——为后续根因引擎 / Profiles / JSON Schema 铺路
- 新增 `Status` / `Severity` / `RiskLevel` 枚举（替代散落字符串 `完成/警告/异常/错误/超时/未检测`）
- 新增 `DiagnosticResult` / `Evidence` / `Issue` / `DiagnosticError` / `ModuleMeta` dataclass
- 新增 `STATUS_ZH_KEY` / `STATUS_KEY_TO_STATUS` 兼容桥接映射
- `_smoke_report.py` 断言 25 → 60 项（覆盖新模型序列化往返 + 旧 `STATUS_KEY` / `STATUS_COLORS` 完整性）
- 现有 `STATUS_KEY` / `STATUS_COLORS` / `STATUS_BAR_ORDER` / `PROBLEM_STATUSES` 完全保留
- HTML 报告 / CLI 输出 / JSON 字段保持完全一致（`_verify_latest.html` 长度 56505 字节零差异）
- 不引入任何新依赖（`dataclasses` + `enum` 标准库）

[1.1.0]: https://github.com/silentcrow09/netpulse/compare/v1.0.0...v1.1.0

## [1.0.0] - 2026-08-31

### 新增
- 单文件可执行版本 `NetPulse.exe`（PyInstaller 打包，约 25 MB）
- 23 项诊断模块：局域网扫描、网关、DNS、外网、WiFi、宽带测速、TCP 压测、路由、NAT 类型、代理检测等
- TCP 并发能力压测：阶梯并发连接，自动区分本机瓶颈与网络/NAT 瓶颈
- 盯障模式 `--monitor`：分钟级持续监测，自动事件检测 + 分段定位
- iperf3 UDP 模式：1 Mbps 发包率测抖动/丢包
- 宽带测速：上下行测速 + 预估宽带 + Bufferbloat 评级
- 原生 UDP DNS 探测：自构造 DNS 报文并行查询多家国内 DNS
- 双运行模式：交互式菜单 + 命令行参数
- HTML / JSON 报告导出，支持浏览器打印/另存为 PDF
- 国内网络优化：默认使用国内 DNS（AliDNS / DNSPod / 114）与公网 IP 服务

[Unreleased]: https://github.com/silentcrow09/netpulse/compare/v1.19.0...HEAD
[1.19.0]: https://github.com/silentcrow09/netpulse/compare/v1.18.2...v1.19.0
[1.15.1]: https://github.com/silentcrow09/netpulse/compare/v1.15.0...v1.15.1
[1.15.0]: https://github.com/silentcrow09/netpulse/compare/v1.14.14...v1.15.0
[1.0.0]: https://github.com/henu_09/netpulse/releases/tag/v1.0.0