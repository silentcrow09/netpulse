# NetPulse

> 单文件 Windows / Linux 网络诊断工具（命令行 + 桌面窗口）· 内置 24 项诊断模块 · v1.29.8

[![GitHub release](https://img.shields.io/github/v/release/silentcrow09/netpulse)](https://github.com/silentcrow09/netpulse/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-blue)]()

## ⬇️ 下载

**最新稳定版见 [Releases 页面](https://github.com/silentcrow09/netpulse/releases/latest)**

直接下载 `NetPulse.exe`（约 43 MB，单文件可执行，免安装；v1.28.0 桌面窗口壳 WebView2 使体积增加），双击即可运行。老机器 / 32 位系统下 `NetPulse_x86.exe`（约 13 MB，最后一个支持 Win7 的版本）同样在 Releases 里。

> SHA256 见 [Releases 页面](https://github.com/silentcrow09/netpulse/releases/latest)，下载后可对照 `*.sha256.txt` 校验。

**Linux x64**：Releases 里的 `NetPulse-linux-x64`（约 110 MB，单文件，与 Windows 版同形态 —— 原生桌面窗口，非浏览器窗口）。桌面环境需 GTK3 与 WebKit2GTK：

```bash
# Debian / Ubuntu
sudo apt install python3-gi libgtk-3-0 gir1.2-webkit2-4.1 libwebkit2gtk-4.1-0
```

装到本机（改名后 `netpulse --gui` 即可启动）：

```bash
install -m 755 NetPulse-linux-x64 ~/.local/bin/netpulse
```

NetPulse 是一个面向 Windows 平台的便携网络诊断工具。**单个 `netpulse.py` 文件即可运行**（核心功能仅依赖 Python 标准库），覆盖局域网、网关、DNS、外网、WiFi、测速、TCP、路由等常见排障场景，并可将结果导出为 HTML / JSON 报告（HTML 支持浏览器打印/另存为 PDF）。

## ✨ 特性

- **零依赖即可运行**：核心诊断只用 Python 标准库，无需安装任何第三方包。
- **24 个诊断模块**：从局域网设备扫描、TCP 并发压测、网页分层体检到 NAT 类型与代理检测，覆盖端到端排障链路。
- **根因分析引擎**：8 条内置规则（DNS / WAN / WiFi / Bufferbloat / 网关丢包 / NAT / **MTU 黑洞** / **TCP 传输层丢包**）跨模块聚合证据，按严重度排序输出根因 + 置信度 + 建议；HTML 报告每条根因带「为什么这样判断 / 已基本排除」证据链和**一句话报障卡**（可直接复制发给客服）。
- **场景化诊断 Profile**：无参数启动（双击 exe）进**场景菜单** — `[1] 网页打开慢 / [2] 经常断网 / [3] 游戏卡顿 / [4] WiFi 信号差 / [5] 现场检测 / [6] 持续盯障 / [7] 高级选项`，选完自动跑对应模块组合并给出根因结论，报告存到 `桌面\NetPulse\`（文件名含时分秒，同日复测不覆盖）；CLI 同步支持 `--diagnose web|disconnect|gaming|wifi`，按场景过滤规则评估（gaming 不误报「WiFi 信号弱」），导出报告与屏幕结论同源。GUI 主页同一组场景卡（6 张 3×2）。「网页打开慢」为合并场景（v1.26.0：原「网络很慢」+「网页打不开」，11 项模块全并集）。
- **并行执行**：`--parallel` 多模块并发跑（`--max-workers N` 控制并发数），交互菜单多模块默认并发；测速 / Bufferbloat / iperf3 / TCP 并发等**带宽敏感模块不参与并发**（v1.12.2），在并发阶段结束后独占串行跑，测速口径与单独运行一致。
- **JSON Schema + 调试包**：结果文件遵循 `schema/netpulse-result-v1.2.json`（`--json-schema` 离线查询版本与字段，供 AI Agent / RMM introspect；v1.2.0 起 `tech.evidence` 为一等结构——每模块 probe 认证证据，与根因证据链同源）；`--debug-bundle DIR` 一键导出脱敏调试包（system + diagnostic + evidence + log 的 zip）。
- **TCP 并发能力压测**：阶梯并发连接测试（累计保持），判定网络路径（光猫/路由器 NAT）最大可持续并发；同跑本机回环对照，自动区分「本机瓶颈 vs 网络/NAT 瓶颈」，零依赖、无需自建服务器。
- **现场检测模式 `--site`**（v1.13.0，v1.14.0 起自动出 PDF）：装维上门一键流程 — 输入客户名称 / 检测时间 / 签约带宽（建议填写，用于达标判定）→ 网络全量诊断（**自动排除 TCP 并发压测**，不在客户网络里制造压测负载）→ 机房环境 6 项逐项勾选 + 现场备注 → 自动产出报告：**A4 双页「客户报告」PDF**（电信品牌蓝头 + 官方 logo，检测到 Chrome/Edge 自动生成——Edge 是系统必装，无需额外安装，直接打印交客户）+ 同名 HTML、完整版 HTML、原始数据 JSON。菜单入口：场景 `[5]`。
- **盯障模式 `--monitor`**：分钟级持续监测网关/外网 ping + TCP + DNS，抓偶发掉线（普通模块全是快照抓不到）；自动事件检测 + 分段定位（内网侧/运营商侧/解析侧/内外同抖），含**抖动窗口**检测（60s 窗口内反复丢包但未达连续中断 → 抖动集中段，偶发掉线最典型形态）；v1.7.0 起叠加**统计层**——后台二分探测路径 MTU（识别 MTU 不匹配/PMTUD 黑洞类故障，ping 小包看不出的盲区）+ TCP 重传率 30s 差分采样（开机累计计数器差出会话口径，含分母保护）+ 网卡收发错误计数 30s 差分采样（v1.11.0：CRC 错帧在驱动层被丢弃、抓包看不到，只有计数器能暴露——错误暴增与丢包时段同时出现时判定为「LAN 链路层错包」，典型根因千兆自协商兼容性/双工不匹配，报告附强制百兆全双工的一键管理员命令），`--monitor-load` 在盯障启动 60s 后自动制造 15s 下载负载让 full-size 包真正跑起来；输出带时间轴的 HTML 报告 + Excel 直开的 CSV + 完整 JSON。
- **抓包取证层 `--capture`（v1.8.0）**：盯障时叠加**证据级**抓包（需 Npcap + 管理员，默认关闭，首次使用有隐私确认）——中断/抖动/TCP 失败/重传爆发等事件触发时自动落盘**前后各 30s 切片 pcap**（Wireshark 直开），结束后离线分析三信号判定 **PMTU 黑洞**（ICMP 分片指示 / full-size 段同序号停滞重传 / 握手 MSS 大于路径 MTU）、链路丢包形态、DNS 慢查询，结论联动盯障报告并给**置信度徽标**（黑洞确认为「高置信度」档）；**隐私边界**：默认仅保存诊断所需的网络元数据——**仅 HTTPS(443)** 每流仅前 2 包多留 384B（加密握手，只含 SNI 访问域名），**明文 HTTP(80/8080) 一律不保存任何应用载荷**（账号/密码/Cookie/聊天内容均不落盘），DNS/ICMP 整包保留（**DNS 查询域名 QNAME / TLS SNI 可能被记录**），其余一律剥到头部；抓包分析当前仅覆盖 IPv4；切片超 7 天或超 10 个自动清理；隐私授权 30 天内有效，隐私规则变更时会重新征求确认。
- **iperf3 UDP 模式**：`--iperf3-udp` 以 1 Mbps 发包率测点对点抖动/丢包 —— 语音/游戏质量的关键指标。
- **宽带测速 = 带宽体检**：上下行测速 + 预估宽带 + Bufferbloat 评级一体化；
  交互菜单默认叠加 **Ookla 官方测速**（`speedtest.exe`，支持指定国内服务器），
  未启用/失败时回退内置方案（国内镜像多连接下行 + 运营商上行节点），零第三方 Python 依赖。
- **iperf3 链路吞吐（独立模块）**：`iperf3` 模块测量到指定服务器的点对点上下行吞吐
  （需自建 iperf3 服务器），与互联网宽带测速完全分开，报告明确标注"链路吞吐非宽带"。
- **测速实时可视化**：单独测速时终端实时刷新速率/进度，结束自动生成独立测速报告。
- **原生 UDP DNS 探测**：自构造 DNS 报文，并行查询多家国内 DNS，速度快、无需 `nslookup` 进程。
- **双运行模式**：场景菜单（适合新手；原模块清单收在 `[7]` 高级选项）+ 命令行参数（适合脚本/自动化）。
- **桌面窗口（v1.28.0）**：双击 exe 不再先弹控制台黑框 —— 直接打开独立桌面窗口（pywebview + 系统 WebView2，自有任务栏图标、窗口尺寸/位置记忆、单实例二次启动激活已有窗口；诊断/盯障进行中关窗先确认，确认后保留续跑点）。WebView2 不可用（Win7 / x86 版）自动回落旧浏览器窗口（Chrome/Edge `--app` → 默认浏览器 → 打印 URL）；`--browser` 可强制浏览器窗口；终端里 `--list`/`--json`/管道契约不变。
- **自动检查更新**（v1.12.0 起；v1.14.11 加 gh-proxy 回落）：启动时后台静默查询最新 Release，
  **4 源路径** （首个成功即用，互不影响）：
  1. GitHub Releases API 主源
  2. `gh-proxy.com` 反代 GitHub API （绕过 60/h quota，绕公司 NAT 共享 IP 问题）
  3. `gh-proxy.com` 拉 `raw.githubusercontent.com` `master/version.json` （API + raw 双反代）
  4. jsDelivr `master` `version.json` （兑底，部分网络不达）
  有新版本时在菜单标题下提示一行，附 **gh-proxy.com 加速下载链接**（国内直连可下）；
  结果缓存于 `%LOCALAPPDATA%\NetPulse\update_check.json`。**v1.14.6 起启动路径每次都真检查**
  （早期 24h 频控曾让"更新提示看着没生效"，现仅用于 `force=False` 的调用方；缓存另用于菜单首帧预填，
  避免提示迟到一屏）。只有主源成功、或任一源报"确有新版"才写缓存——jsDelivr 兑底说"无新版"不写，
  以免陈旧答案锁死提示一整天。失败完全静默不影响使用，
  `--no-update-check` 可关闭，企业代理环境自动走 `http_proxy` 环境变量。
- **专业报告**：导出 HTML（工程风可视化）/ JSON，按日期自动归档到 `reports/YYYY-MM-DD/`。
- **国内网络优化**：默认检测国内 DNS（AliDNS / DNSPod / 114）与公网 IP 服务，不探测国外站点。
- **优雅降级**：可选依赖（scapy / speedtest-cli）缺失时自动降级，不会报错退出。

### 隐私开关（环境变量）

| 变量 | 作用 |
|---|---|
| `NP_OFFLINE=1` | **完全关闭公网 IP / 出口位置 / 地理 / ASN 查询**（含多出口模块自带的 IP 服务池）——一个外网请求都不发，其余检测照常。公网 IP 栏显示「—」 |
| `NP_NO_ONLINE_OUI=1` | 关闭 LAN 扫描的**厂商在线补查** —— 不把 MAC 发给第三方，未知厂商显示为「未知」，扫描主流程不受影响 |

两个开关默认**都不设置**（行为与以前一致）。实际发生第三方查询时，报告「主机信息」区
会列出被请求的域名（公网 IP 查询），LAN 扫描结果里也会注明补查次数与域名。

### 异常自动上报

程序跑在客户机器上时，**程序自身的问题**默认会**自动上报到开发者的日志服务器**，
让厂商能直接看到现场异常栈，不必等用户截图回传。

- **上报范围**：只报软件自身的问题 —— 顶层崩溃、**模块/探针异常（含完整 traceback
  与异常类型）**、后台线程静默死亡、内部降级。
- **不上报的内容**：任何网络诊断结果（丢包率、延迟、诊断结论）、公网 IP、MAC、
  SSID、账号、客户名。用户目录名（`C:\Users\xxx`）替换为 `<user>`，机器名替换为
  `<host>`，公网 IP / MAC 走与调试包同一套脱敏规则。
- **客户机无需任何配置**：端点与写入 token 内置在 exe 里，不让用户持有凭据。
  换了服务器地址也不必重打包 —— 设环境变量 `NETPULSE_LOG_URL` 即可
  （token 可用 `NETPULSE_LOG_TOKEN` 覆盖）。
- **走 HTTPS**：端点为 `https://router.silentcrow.top:9800/v1/logs`（TLS 1.3），
  服务端证书由 **Let's Encrypt 公用 CA** 签发，客户端走**系统信任链**验证，
  不内置任何证书（Let's Encrypt 证书 90 天轮换，内置等于给所有客户端埋定时炸弹）。
- **自检**：`--log-report check` 一条命令就能回答「这台机器能不能成功上报」——
  现场装维不用猜。依次输出端点 / 开关状态 / TLS 版本 / 证书签发者 / 有效期，
  并实发一条测试日志。**通过退出码 0，未通过退出码 6**。
  交互菜单 `[C]` 里按 `T` 也可自检。
  为什么需要：证书校验失败、根证书库陈旧（Win7 等停止更新的机器）、企业代理
  重签证书 —— 这三种情况都会让上报**静默失效**，厂商收不到任何东西却以为
  「客户机器没崩」。
- **开关**：默认开启，**首次运行会弹窗告知并征询同意**；之后可用菜单 `[C]` 随时开关，
  状态存 `%LOCALAPPDATA%\NetPulse\log_report.json`。
  也可用 `--log-report on|off`（自动化场景）或 `NETPULSE_LOG_REPORT=0`（最高优先级）。
- **降级**：网络不通、上报失败、超过限流，都只写本地日志
  （`reports/netpulse_error.log`），**不影响退出码与使用**。同一异常最多上报 3 次
  （按版本计），单轮诊断最多上报 5 条模块异常，防崩溃循环与批量刷屏。

## 🚀 快速开始

```bash
# 可选：安装增强依赖 (不装也能跑, 对应功能自动降级)
pip install scapy          # Ookla speedtest.exe 随发行版打包/自动下载, 无需 pip

# 进入场景菜单 (网页打开慢 / 断网 / 游戏卡顿等场景一键诊断)
python netpulse.py
# [7] 高级选项 = 原模块清单菜单: 数字=单模块, 分类字母 a/b/c=按分类运行,
#     0/all=全部, e=导出上次诊断报告 (回车返回菜单后无需重新测试即可导出)
```

## 🛠 命令行用法

```bash
# 列出全部可用模块
python netpulse.py --list

# 运行全部模块
python netpulse.py all

# 指定模块运行 (支持 key 或序号, 空格分隔; 序号以 --list 实时输出为准)
python netpulse.py gateway dns external
python netpulse.py dhcp gateway dns

# 按分类运行 (a=基础信息  b=宽带测速  c=故障诊断, 可组合)
python netpulse.py a
python netpulse.py a c --export report.html

# 以 JSON 输出完整结果 (便于脚本解析: stdout 是单个 JSON 文档, 人读输出走 stderr)
python netpulse.py all --json

# 导出报告 (支持 html / json, 逗号分隔多种格式)
python netpulse.py all --export report.html,report.json

# 端口探测: 指定目标与协议
python netpulse.py port --port-target 223.5.5.5:53,119.29.29.29:53 --port-proto both --port-count 4

# 端口探测: 范围扫描 (host:port1-port2)
python netpulse.py port --port-target 10.0.0.1:1-1024

# 端口探测: 混合 (离散 + 范围)
python netpulse.py port --port-target "8.8.8.8:80,443,8000-8100"

# 端口探测: 多个目标主机
python netpulse.py port --port-target a.com:80 --port-target b.com:443

# 端口探测: 超过 1000 目标数, 加 --port-force
python netpulse.py port --port-target "10.0.0.0/24:80" --port-force

# 指定测速服务器 (可选): Ookla 服务器数字 ID (配合 --speedtest-net) 或上行节点 host:port; 默认自动选择延迟最低的国内运营商节点
python netpulse.py speedtest --speedtest-node 112.25.80.50:8080

# 启用 Ookla 官方测速 (CLI 显式指定; 交互菜单默认已启用, 支持国内服务器选点)
python netpulse.py speedtest --speedtest-net

# iperf3 链路吞吐测试 (独立模块): 测到指定服务器的上下行吞吐, 非互联网宽带
python netpulse.py iperf3 --iperf3-server 192.168.1.10:5201
python netpulse.py iperf3 --iperf3-server 10.0.0.1 --iperf3-duration 15   # 单方向 15s
# 缺 iperf3.exe 时会询问自动下载; 服务器不可达时明确报"双向均失败"并给出排查提示

# TCP 并发能力压测: 阶梯 50→4000 累计保持连接, 找 NAT 并发上限 + 本机回环对照
#     (多目标轮转: 预检通过的公网候选全部入池, 防单 IP 被限流/拉黑)
python netpulse.py tcpcc
python netpulse.py tcpcc --tcpcc-max 4000                          # 提高阶梯上限 (默认 4000)
python netpulse.py tcpcc --tcpcc-target 192.168.1.10:5201          # 指向自建服务器复测

# 网页体检: DNS/TCP/TLS/TTFB 分段计时 + 证书 + 重定向 (默认 qq/baidu/aliyun)
python netpulse.py web
python netpulse.py web --web-target https://example.com            # 追加目标

# NAT 类型: STUN 双服务器对比判定锥形/对称型, 检测 UDP 出网受阻 (游戏/P2P 排障)
python netpulse.py nattype
python netpulse.py nattype --nattype-server stun.chat.bilibili.com  # 自定义服务器

# 代理检测: WinINET/WinHTTP/环境变量/VPN 网卡全清点 + 代理可用性探测
python netpulse.py proxy

# iperf3 UDP 模式: 测抖动/丢包 (语音/游戏质量口径, 1 Mbps 发包率)
python netpulse.py iperf3 --iperf3-server 192.168.1.10 --iperf3-udp

# 盯障模式 (独立运行, 不属于 24 个模块): 长时间监测找偶发掉线
python netpulse.py --site                # 现场检测模式: 诊断+机房勾选+客户报告 (含 PDF)
python netpulse.py --site --customer "某某公司"   # 预填客户名称
python netpulse.py --monitor              # 默认 600 秒 (10 分钟)
python netpulse.py --monitor 1800         # 30 分钟
python netpulse.py --monitor 600 --monitor-target www.baidu.com
python netpulse.py --monitor 600 --monitor-load   # 盯障启动 60s 后自动加 15s 下载负载 (喂 TCP 重传统计)
python netpulse.py --monitor 600 --capture         # 叠加抓包取证: 事件触发切片 (需 Npcap+管理员)
python netpulse.py --monitor 600 --capture full    # 全程落一个 pcap (而非事件切片)
python netpulse.py --monitor 600 --capture --capture-mb 128   # 抓包缓冲上限提到 128MB
# 交互菜单入口: 场景 [6] 盯障问完时长会询问是否开启抓包 (Enter=不开启,
# 不可用时显示原因后继续); 高级页 m=盯障 (600 秒零询问)。Ctrl+C 提前结束同样生成报告

# 禁用 scapy 二层抓包 (Npcap 不稳定导致崩溃时使用, DHCP 降级)
python netpulse.py dhcp --no-scapy

# 自动安装缺失依赖 (scapy / Npcap), 无需交互确认
python netpulse.py --install
```

常用参数说明：

| 参数 | 说明 |
|------|------|
| `modules` | 要运行的模块 key、序号或分类字母 `a/b/c`；`all` 表示全部；省略则进入交互菜单 |
| `--list` | 列出所有可用模块后退出 |
| `--json` | 以 JSON 输出各模块的完整结果（stdout 只有一个 JSON 文档 `{模块key: 完整结果}`，人读输出走 stderr，可直接 `json.loads` 解析） |
| `--verbose` | 显示完整原始字段（默认仅显示结论 + 关键指标 + 问题清单，细节保存在 HTML/JSON 报告中） |
| `--no-color` | 禁用彩色输出（兼容老旧终端） |
| `--install` | 自动安装缺失依赖 |
| `--install-npcap` | 仅安装 Npcap 抓包驱动后进入菜单 (需管理员权限; 普通权限下仅提示)。自提权重启的落点 — 场景 `[A]` 管理员模式 / 抓包权限不足时的一键提权都经它接续 |
| `--no-scapy` | 禁用 scapy 二层抓包，DHCP 检测降级 |
| `--port-target` | 端口探测目标，支持单端口/范围/混合，详见下方 |
| `--port-proto` | 端口探测协议：`tcp`（默认）/ `udp` / `both` |
| `--port-count` | 每个目标采样次数（默认 2；丢包粒度 50%，需要更细可调到 4+） |
| `--port-force` | 强制执行端口探测（即使展开后目标数超过 1000 上限） |
| `--iperf3-server` | iperf3 服务器地址 (iperf3 独立模块必填): 测到该服务器的上下行吞吐 (iperf3.exe 缺失时会交互式询问自动下载)。例: `192.168.1.10` 或 `192.168.1.10:5201` |
| `--iperf3-duration` | iperf3 单方向测速时长秒数 (默认 10) |
| `--tcpcc-target` | TCP 并发测试自定义目标 `HOST:PORT` (可选): 默认自动预检公网 anycast DNS 的 TCP 53 端点, 预检通过的**全部入池轮转压测** (防单 IP 被限流/拉黑); 指定后保持单目标 |
| `--tcpcc-max` | TCP 并发阶梯上限 (默认 4000, 硬上限 8000)。高上限会短时建立大量连接, 勿短时间重复运行 |
| `--web-target` | 网页体检追加目标 URL (可选, 可多次; 追加到默认 3 个国内大站后, 总数上限 8)。菜单入口: 单选网页体检时询问 |
| `--nattype-server` | NAT 类型检测的 STUN 服务器 `HOST[:PORT]` (可选, 可指定两次提供两台; 缺省端口 3478); 默认内置国内服务器自动回退 |
| `--iperf3-udp` | iperf3 改用 UDP 模式测抖动/丢包 (1 Mbps 发包率, 语音/游戏质量口径); 默认 TCP 测吞吐。菜单入口: 单选 iperf3 (已有服务器) 时询问 |
| `--monitor` | 盯障模式: 持续监测 `SEC` 秒找偶发掉线, 结束生成 CSV/HTML/JSON 报告 (不带值 = 600 秒; 范围 30-86400; Ctrl+C 提前结束同样生成报告); 与其他模块互斥 |
| `--monitor-target` | 盯障外网 ping 目标 (默认 223.5.5.5, 同时对该目标 TCP 53 建连; 可用域名) |
| `--monitor-load` | 盯障期间生成 15s 主动下载负载 (开始后 60s 触发, 制造 full-size 包让 TCP 重传统计有分母; 读即丢弃不落盘; 配合 `--monitor` 使用) |
| `--load-url URL` | 主动负载的下载地址 (默认微信安装包 CDN 大文件, 仅读取不执行; 配合 `--monitor-load`) |
| `--capture [MODE]` | 盯障期间抓包取证 (需 Npcap + 管理员, 默认关闭; 仅 `--monitor` 下生效): `slice`=事件触发落盘前后 30s 切片 (默认), `full`=全程落一个 pcap。仅保存诊断所需网络元数据 (DNS 查询域名 QNAME / TLS SNI 可能被记录; 仅 HTTPS(443) 每流首 2 包 384B 加密握手, 明文 HTTP(80/8080) 不存任何应用载荷), 分析当前仅覆盖 IPv4; 首次使用有隐私确认 (30 天内有效, 隐私规则变更时重新确认)。菜单入口: 场景 `[6]` 盯障询问 (Enter=不开启) |
| `--capture-mb N` | 抓包环形缓冲上限 MB (默认 64, 最小 8); 超限挤掉最旧包并如实报告。菜单入口: `[6]` 抓包询问选 `s` 后输入 |
| `--speedtest-node` | 指定测速服务器 (可选): Ookla 服务器数字 ID (配合 `--speedtest-net`) 或上行节点 `host:port`; 默认自动选延迟最低的国内运营商节点。菜单入口: 单选测速时询问 (默认 3633 上海电信) |
| `--speedtest-net` | 启用 Ookla 官方测速 (CLI 默认关闭, 交互菜单默认启用; 结论优先采用 Ookla 结果) |
| `--diagnose` | 按场景 Profile 诊断: `web` / `disconnect` / `gaming` / `wifi`, 跑完输出根因分析; 也支持 `netpulse diagnose <profile>` 子命令形式 |
| `--parallel` | 多模块并行执行 (输出经线程锁同步, 详细结果仍按模块顺序排列); 交互菜单多模块默认并发; 测速/Bufferbloat/iperf3/TCP 并发独占串行跑 (v1.12.2) |
| `--max-workers` | 并行模式最大并发数 (默认 4) |
| `--port-timeout` | 端口探测总时长上限秒数 (默认 60), 超过跳过剩余目标并在报告 `timed_out_specs` 列出 |
| `--port-concurrency` | 端口探测并发数 (默认 8) |
| `--pip-mirror` | `--install` 自动装依赖时显式指定 pip 镜像 |
| `--json-schema` | 输出当前 JSON Schema 版本号与结构路径 (供 AI Agent / RMM / bot introspect), 不跑诊断 |
| `--debug-bundle` | 生成脱敏调试包 zip (system.json + diagnostic.json + netpulse.log, SSID/MAC/公网 IP/hostname 已脱敏), 用于上报 bug 或远端排障. 例: `--debug-bundle ./out`。菜单入口: 工程师菜单 `d` 键 (需先跑过一次诊断) |
| `--site` | 现场检测模式 (v1.13.0): 全量诊断(排除压测) + 机房 6 项勾选 + 现场备注, 自动生成 一页客户报告(PDF) / 完整版 / JSON 到 reports/ — 检测到 Chrome/Edge 自动转 PDF (v1.14.1), 都没有则打开 HTML 后 Ctrl+P。菜单入口: 场景 `[6]` |
| `--customer` | 现场检测模式的客户名称预填 (配合 `--site`; 不填则终端询问) |
| `--export` | 诊断后导出报告，逗号分隔多格式（`report.html,report.json`） |
| `--log-report` | 异常自动上报开关 (v1.17.0): `on`=开启 / `off`=关闭。默认开启，首次运行弹窗征询；交互菜单按 `[C]` 随时切换。`off` 等价于设 `NETPULSE_LOG_REPORT=0`。`check`=自检 (v1.18.0)：现场验证本机能否成功上报，不跑诊断，通过退出码 0 / 未通过退出码 6 |
| `--browser` | 图形界面强制用系统浏览器窗口打开 (v1.28.0)，不启用内置 WebView 桌面窗口；缺 WebView2 时本来就会自动回落该模式 |

## 📋 诊断模块（24 项）

> 按装维工作流分三大类，序号与交互菜单 / `--list` 输出一致；菜单 / CLI 均可用分类字母快捷运行：**a=基础信息、b=宽带测速、c=故障诊断**。

| # | key | 模块 | 说明 |
|---|-----|------|------|
| 1 | `linkspeed` | 链路速率 | 适配器协商速率、双工模式、WiFi 信号强度 |
| 2 | `dhcp` | DHCP 检测 | 发送 DHCP Discover 捕获 Offer，识别多服务器干扰（需 scapy / Npcap） |
| 3 | `lan` | LAN 设备扫描 | `arp -a` 发现局域网设备，结合 MAC OUI 识别厂商 |
| 4 | `wifi` | WiFi 分析 | 扫描周边 WiFi，信道重叠分析，推荐最佳信道 |
| 5 | `ipv6` | IPv6 检测 | IPv6 地址 / 路由 / 连通性 / DNS 全面检测 |
| 6 | `egress` | 多出口 | 多默认路由、VPN 出口、公网 IP 一致性检测 |
| 7 | `speedtest` | 测速 | 带宽体检: 上下行测速 + 预估宽带 + Bufferbloat 评级 (上行用内置国内运营商节点, 零依赖) |
| 8 | `bufferbloat` | Bufferbloat | 负载下延迟测试，评级 A–F |
| 9 | `iperf3` | iperf3 吞吐 | 到指定 iperf3 服务器的点对点上下行吞吐 (链路吞吐非宽带, 需 `--iperf3-server`) |
| 10 | `tcpcc` | TCP 并发 | 阶梯并发连接压测, 判定最大可持续并发 (NAT 表上限), 本机回环对照区分瓶颈位置 |
| 11 | `loopback` | 环回测速 | 终端 → 网关 往返吞吐 (流量不出接入网), 与公网测速并排对照接入速度 / 使用速度 (需 Npcap, 无需管理员) |
| 12 | `gateway` | 网关检测 | Ping 默认网关，统计延迟、丢包率、抖动 |
| 13 | `external` | 外网检测 | 多目标 Ping + Traceroute，逐跳延迟、丢包与路径可视化 |
| 14 | `dns` | DNS 诊断 | 多 DNS 服务器原生 UDP 对比，延迟 / 异常 / **DNS 劫持检测** |
| 15 | `web` | 网页体检 | DNS/TCP/TLS/TTFB 分段计时, 证书检查, 重定向跟踪, 断层定位, 慢访问判定 (首字节 ≥500ms 警告 / ≥2s 异常) |
| 16 | `arp` | ARP 分析 | ARP 冲突检测、网关 MAC 验证、ARP 欺骗排查 |
| 17 | `loop` | 环路检测 | ARP 表 / TTL / 丢包模式分析内网环路 |
| 18 | `tcp` | TCP 连接 | 按状态 / 进程统计 TCP 连接，检测连接数超限 |
| 19 | `port` | 端口探测 | TCP / UDP 端口可达性与响应时延 |
| 20 | `route` | 路由表 | 路由环路检测、异常路由、网关子网验证 |
| 21 | `tcpstats` | TCP 传输质量 | 解析 `netstat -s` 重传率、错误段、连接失败数 |
| 22 | `mtu` | MTU 检测 | 二分法发现路径 MTU，识别分片风险 |
| 23 | `proxy` | 代理检测 | WinINET/WinHTTP/环境变量/VPN 网卡代理清点 + 可用性探测 (疑似断网根因) |
| 24 | `nattype` | NAT 类型 | STUN 双服务器对比判定锥形/对称型, UDP 出网受阻检测 (游戏/P2P 排障) |

## 🔌 端口探测 `--port-target` 语法

支持单端口、范围、混合，以及多目标主机：

```bash
# 单端口
--port-target 223.5.5.5:53

# 单主机多端口 (逗号分隔)
--port-target "223.5.5.5:80,443,8080"

# 端口范围 (短横线)
--port-target 10.0.0.1:1-1024
--port-target 8.8.8.8:8000-8100

# 混合 (离散 + 范围)
--port-target "8.8.8.8:22,80,443,8000-8100"

# 多个目标主机 (多次 --port-target)
--port-target a.com:80 --port-target b.com:443

# IPv6 主机
--port-target "[2400:3200::1]:443"
--port-target "[::1]:80-82"
```

**安全限流**：单次探测目标数（`host:port` 展开后）默认上限 **1000**。超过会拒绝并提示加 `--port-force`。例：
```bash
--port-target 10.0.0.1:1-1500      # 1500 目标, 被拦下
--port-target 10.0.0.1:1-1500 --port-force   # 强制执行
```

## 📄 报告导出

报告是给客户看的，技术细节放 JSON 单独存。**`reports/YYYY-MM-DD/`** 按日期归档。

- **`--export report.html`**：客户版 HTML，含健康分、待办问题清单、关键指标、可折叠技术细节。
- **纸质留档**：普通诊断**不直接导出 PDF**（`--export xxx.pdf` 会被提示改用 HTML/JSON）。用浏览器打开 HTML 后 `Ctrl+P` 打印或另存为 PDF（内置打印样式：技术细节全部展开、去阴影）。
  > 例外：**现场检测模式 `--site` 会自动出 PDF**（v1.14.0 起，检测到 Chrome/Edge 时无头打印），详见上方特性节。
- **`--export report.json`**：技术员 / 脚本用。含完整 raw 原始数据（30 个 RTT 序列、ARP 表、路由表等）+ 阈值定义 + 健康分计算依据。
- 多个格式可同时导：`--export report.html,report.json`。
- 旧版拍平所有字段的 `.txt` 已废弃，导出 `.txt` 会提示改用 HTML/JSON。

示例：
```bash
# 客户版
python netpulse.py all --port-target 223.5.5.5:53 --export report.html

# 客户版 + 技术员 JSON
python netpulse.py all --port-target 223.5.5.5:53 --export report.html,report.json

# 两种都导 (HTML + JSON)
python netpulse.py all --port-target 223.5.5.5:53 --export report.html,report.json --install
```

### 报告设计要点

- **健康分（0-100）**：异常 -20 / 错误 -30 / 超时 -10 / 警告 -2 / 未检测不扣分（环境缺测不记过）；iperf3 / ipv6 / proxy / nattype 四个环境相关模块评分豁免（不扣总分，异常仍展示）。等级 A/B/C/D/F。
- **待办问题清单**：按严重度排序，每条带"影响 + 建议"（如"网关延迟高 → 检查网线/WiFi 信号/路由 CPU"）。
- **根因摘要 + 证据链**：8 条内置规则跨模块聚合、按严重度排序；每条根因卡带「为什么这样判断 / 已基本排除」证据、影响模块、建议复测命令，并生成可直接复制发客服的**一句话报障卡**。
- **装维可读**：每个模块卡片带一句"这是测什么的、结果怎么看"的说明；行话指标（首字节/P95/并发/CPS、NAT 锥形对称等）附通俗解释；存在异常级问题时清单尾部出现**会诊指引**——现场处置无效的，提示保留 HTML+JSON 报告带回专家分析（.json 含逐跳路径、时序等完整原始数据）。
- **关键指标**：每个模块 3-5 个，颜色按阈值（绿/黄/红）。
- **技术细节**：HTML 默认折叠；完整数据见 `.json`。

### 盯障模式报告（偶发掉线取证单）

`--monitor N`（或交互菜单 `m`）持续监测 N 秒：网关/外网 ping（1s×2 路）+ 外网 TCP 53 + DNS 解析（各 5s），结束后自动保存 **`reports/YYYY-MM-DD/monitor_时间戳.{csv,html,json}`**：

- **统计层（v1.7.0）— 盯障的 L4 眼睛**：后台线程对网关/外网目标各做一轮 `ping -f -l` 二分探测**路径 MTU**（中英文输出双解析，三态判读：太大/放行/无信号，全无信号如实报探测失败不编数），与本机出口接口 MTU 对比 → 差 ≥100 判 **MTU 不匹配事件**（PMTUD 黑洞类故障：小包全通、full-size 包被静默丢弃，视频卡顿/大文件慢的典型根因，常规 ping 探测的盲区），结论直接给 `netsh ... mtu=NNNN` 改法；同时 30s 周期采样 TCP 重传统计（开机累计计数器差分出**会话口径**，发送增量 ≥5000 才判率）→ 重传率 ≥5% 判**传输层丢包事件**；两者同时出现时提示「大概率同源，先改 MTU 复测」。报告新增「MTU 与传输质量」面板（路径/接口 MTU 表 + 重传率时序图），CSV 含逐区间重传行；探测失败（ICMP 被滤）如实标注不误报。
- **主动负载 `--monitor-load`**：开始 60s 后从默认 CDN（微信安装包，可 `--load-url` 换）流式读取 15s 制造 full-size 下载流量——空闲网络没有大包可丢，重传统计需要真实负载才有分母；读即丢弃不落盘，报告中记录实际读取量。
- **抓包取证层 `--capture`（v1.8.0，默认关闭）**：显式开启后盯障叠加证据级抓包（需 Npcap + 管理员；缺任一自动降级为仅统计层并说明原因，退出码不变）。**事件触发切片**：中断/抖动集中/TCP 失败/重传爆发事件结束后 30s，自动把环形缓冲里事件前后各 30s 的窗口写成独立 pcap（Wireshark 直开），报告事件表挂取证链接；也可 `--capture full` 全程落一个文件。**离线证据分析**：结束后对切片跑三信号 PMTUD 判定（A=ICMP 分片指示含下一跳 MTU；B=full-size 段同序号停滞重传且小包正常流动；C=握手 MSS 大于路径 MTU−40，C 由统计层探测结果提供）——A 或 B∧C 判 **PMTU 黑洞**（内部置信度 92），仅 B 或重传占比 ≥8%（≥50 段样本）判**链路丢包佐证**（内部置信度 85；UI 按档显示「高置信度」，不做伪精确百分比），另检测 DNS 慢查询（>1s）；分析结论并入盯障报告结论与根因标注（`🔬 抓包分析` 徽标），抓包面板展示重传/dup-ack/RST/零窗口/ICMP/SNI 提取汇总。**隐私边界**：默认仅保存诊断所需网络元数据——**仅 HTTPS(443)** 每流前 2 包多留 384B（加密握手，只含 SNI 访问域名），**明文 HTTP(80/8080) 一律剥到 TCP 头**（账号/密码/Cookie/聊天内容均不落盘），DNS/ICMP 整包（**QNAME/SNI 可能被记录**），其余剥到 IP/TCP 头；分析当前仅覆盖 IPv4；环形缓冲默认 64MB（`--capture-mb` 调），切片超 7 天或超 10 个下次运行自动清理；首次使用弹隐私说明需确认，授权 **30 天内有效**（`reports/captures/.capture_ack` 记住选择），隐私规则变更时会重新征求确认。
- **事件检测 + 分段定位**：连续丢包 ≥3s 判中断；外网中断且网关正常 → **运营商侧**（带 HTML 报告报障，分钟级时间轴可对齐客服记录）；与网关中断同时 → 内外同断；网关单独中断 → 内网侧；DNS 连续失败而 ping 正常 → 解析侧；另有延迟突增段检测（10s 桶 p95 对比基线）和**抖动窗口**检测（60s 窗口内丢包 ≥3 次或丢包率 ≥10% → 抖动集中段，按段实际时长描述，网关同时丢包 ≥2 次判内外同抖）。MTU/重传结论为追加式——与中断定位并存，不覆盖运营商/内网判定。
- **HTML 报告**：结论 banner（含处置建议，服务"现场解决不了带回落诊"流程）+ 事件表（时刻/持续/定位/是否已恢复）+ 延迟时序双线图（红色区带标中断时段）+ TCP/DNS 连通率图。
- **CSV 用 Excel 直接打开**（utf-8-sig），一列时间戳可精确对齐客户口述的掉线时刻；JSON 含全部原始样本。
- **Ctrl+C 随时可停**：提前结束同样生成报告；网关漂移（切 WiFi/换路由）自动切换监测目标。
- 提示：监测期间常驻两个 ping 进程 + 周期外联，部分杀软/EDR 可能告警，装维机建议加白。

### 独立测速报告（带宽体检单）

单独运行测速（或任何包含 `speedtest` 的运行）后，自动保存一份专业测速报告到 **`reports/YYYY-MM-DD/speedtest_时间戳.html`**（配套 `.json` 存原始速率/延迟时间序列）：

- **三大指标仪表盘**：下行 / 上行 / 预估宽带 + Bufferbloat 评级
- **速率曲线**：下行（蓝）+ 上行（橙）实时速率时间序列，canvas 绘制、完全离线可用
- **延迟变化曲线**：空闲 → 下行负载 → 上行负载 全程延迟采样，直观反映缓冲膨胀
- **测试详情**：测速方法、节点、延迟目标、空闲/负载延迟、膨胀增量
- 交互式终端运行且单独测速时，报告生成后自动在浏览器打开

## 📦 打包为单文件 EXE

```bash
build_exe.bat              # 64 位 (默认) → dist\NetPulse.exe
build_exe.bat -Arch x86    # 32 位 → dist\NetPulse_x86.exe (老机器/32 位系统)
```

> 32 位构建需先装 32 位 Python 3.8.10（python.org 下 Windows installer (32-bit)，
> 最后一个支持 Win7 的版本；3.9+ 打包的 exe 在 Win7 启动报缺
> api-ms-win-core-path-l1-1-0.dll），再 `py -3.8-32 -m pip install scapy pyinstaller`；Ookla `speedtest.exe` 官方无
> 32 位版不随包，内置 HTTP 多连接测速不受影响，`--speedtest-net` 对照测速自动降级跳过。

> 若需 DHCP 完整检测，目标机需安装 [Npcap](https://npcap.com/)（勾选 WinPcap API 兼容模式）；
> 默认测速 = 带宽体检：下行（国内镜像多连接）+ 上行（内置国内运营商节点）+ 预估宽带 +
> Bufferbloat 评级，全程零第三方依赖；交互菜单默认叠加 Ookla 官方测速
> （`speedtest.exe` 缺失时会询问自动下载，CLI 模式用 `--speedtest-net` 显式启用）。
> iperf3 是独立模块（`netpulse.py iperf3 --iperf3-server HOST[:PORT]`）：测到指定服务器的
> 链路吞吐（非互联网宽带），需自建 iperf3 服务器；缺少 `iperf3.exe` 时程序会询问是否自动下载
> （或手动放到 EXE 同目录）。

## 🚀 一键分发部署 (阿里云 OSS)

详见 **[deploy/README.md](./deploy/README.md)** —— 含 client 端体验、
index.json 生成脚本、上传命令、灰度发布、5 步上线流程。

## 🔧 可选依赖

| 依赖 | 用途 | 缺失时 |
|------|------|--------|
| `scapy` | DHCP 完整检测（发送 Discover，需 Npcap）；v1.8.0 起也是 `--capture` 抓包取证的前置 | DHCP 降级为仅读取当前 DHCP 服务器；抓包取证不可用（盯障统计层不受影响） |
| Npcap（管理员运行） | `--capture` 抓包取证的硬前置（scapy 抓包依赖） | 抓包取证不可用并提示安装来源（npcap.com），其余功能不受影响 |
| `cryptography` | 修 scapy 可选模块的导入告警 | 不影响核心功能 |
| Ookla `speedtest.exe` | 官方测速（`--speedtest-net` / 交互菜单默认） | 询问自动下载，或回退内置国内节点测速 |
| `pyinstaller` | 打包为单文件 EXE | 不影响直接运行 |
| `pywebview` | 桌面窗口壳（WebView2 / WKWebView / WebKitGTK）；x64 发行版已内置 | 自动回落浏览器窗口（`--app` / 默认浏览器） |

## 💻 系统要求

- Windows 10 / 11（64 位）；桌面窗口使用系统 WebView2 Runtime（Win10/11 随 Edge 预装；缺失或 Win7/x86 老系统自动回落浏览器窗口）
- Python 3.10+
- 部分功能需**管理员权限**（抓包取证、Npcap 安装、scapy 的 DHCP 二层检测）。普通权限启动后可经场景菜单 `[A]` 一键以管理员身份重启 (UAC 确认后接续当前意图)，无需手动关闭再右键运行

## 📁 目录结构

```
netpulse.py         单文件主程序 (~20500 行)
_migrate_pcap.py    v1.9.9 旧抓包迁移工具: 修正截断 pcap 的 IP 长度 (Wireshark 复核用)
build_exe.bat       PyInstaller 打包脚本
requirements.txt    依赖说明
tests/              单元/回归测试 (unittest 风格, 逐文件 python tests/test_x.py 运行)
└── fixtures/       脱敏 Windows 命令输出 fixture (MAC/IPv6/hostname 均为伪造值)
schema/
├── netpulse-result-v1.1.json   旧版 JSON Schema (1.1.0, 留档)
└── netpulse-result-v1.2.json   JSON 结果 Schema (--json-schema 查询; evidence 一等结构)
deploy/
├── install.ps1     客户引导脚本 (上传到 OSS, `irm | iex` 拉取)
└── README.md       发版/OSS 上传/灰度发布说明 (开发者读)
CHANGELOG.md        更新日志 (Keep a Changelog 格式)
AGENTS.md           开发/验证约定 (AI 协作者先读)
.gitignore          忽略缓存 / 打包产物 / 运行时报告
design_ref/        设计稿参考 (非运行时依赖: 报告渲染稿 + design_ref 说明)
reports/          【运行时生成】诊断报告输出 (被 .gitignore 忽略)
└── captures/       【运行时生成】抓包切片/全程 pcap (--capture, 同被 .gitignore 忽略)
```

## 📜 许可证

[MIT](./LICENSE) © 2026 henu_09
