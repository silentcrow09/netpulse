# NetPulse Mobile · 安卓客户端方案 v1（普通安卓手机）

> 2026-12-17 · 对齐桌面口径 v1.28.2（24 模块 + 盯障 + 现场模式）
> 静态数据稿：`design_ref/mobile/android_static_v1.html`（8 屏，360×760dp）
> 定位沿用 2026-09-07 拍板：**专业 · 手机载体 · 做智慧营维的补充**
> （我们答「现场实际是什么样」；光衰 / OLT / RADIUS / 工单 / 家庭拓扑不碰）
> **载体按普通安卓手机设计**：不做扫码头 / 实体按键；不对接工单系统，检测对象本机手填（选填）。

## 1. 结论

- **原生 Kotlin 单 APK**，minSdk 26（Android 8.0）、target 35；**不依赖 GMS**（无 Play Services / FCM），离线优先；更新走内网分发地址（应用内可配）。
- 安卓手机不是「缩小的 PC」：**PowerShell / WMI / WinINET / 二层抓包全部不存在**，桌面 24 个模块里只有 **8 个能原样落位**，**5 个需降级改口径**，**11 个不在安卓端做**。
- MVP 就是已拍板的三件事：**WiFi 现场体检 / 测速达标判定 / 一键出报告**；盯障放二期（前台服务）；**端口扫描、LAN 扫描、NAT 类型、抓包不做**（前者定位已排除，后者 VpnService 复杂度 + 隐私边界不值）。
- 判级口径照搬桌面铁律：结论先行、**测不出 ≠ 链路坏**、阈值与桌面共用一份表（`netpulse.py:19590` `THRESHOLDS` 导出为 `thresholds.json` 两端同提交）。

## 2. 目标设备与约束（普通安卓手机）

| 维度 | 现状 / 假设（需实机核验） | 对方案的影响 |
|---|---|---|
| 系统 | Android 8–15（厂商 ROM，部分无 GMS，系统版本参差） | minSdk 26；不用 Play 服务；权限按 8 / 11 / 13 三档适配 |
| 屏幕 | 5–6.7"，360–412dp 宽，1080×2340 起 | 单列布局、左右 16dp、触控 ≥48dp、大字号；宽屏不铺双列 |
| 场景 | 户外强光、单手操作 | 浅色高对比（白底深字），不做暗色主题；主操作放屏底拇指区 |
| 网络 | WiFi 为主；蜂窝仅作参照；有线需 USB-C OTG 网卡 | 接入方式按可信度排序：有线（OTG）> WiFi（标空口）> 蜂窝；结果必须标介质 |
| 后台 | 国产 ROM 杀后台严（各家差异大） | 盯障用前台服务 + 常驻通知 + 电池白名单自检页 |
| 权限 | Android 13+ 需 `NEARBY_WIFI_DEVICES`；12 及以下需 `ACCESS_FINE_LOCATION` + 定位开启；前台 WiFi 扫描限频（约 4 次 / 2 分钟） | 扫描按钮带冷却倒计时；权限自检放「我的」首屏 |
| 录入 | 无扫码、不接工单系统 | 检测对象（客户称呼 / 宽带账号 / 套餐）本机手填、可跳过，只存本机 |

## 3. 功能落位（桌面 24 模块 + 两个模式，`netpulse.py:17961`）

### 3.1 原生可用（8 个，语义同源、探针重写）

| 模块 | 安卓实现 | 备注 |
|---|---|---|
| `wifi` | `WifiManager.startScan` + `ScanResult`（RSSI/频率/频宽/能力） | **核心**；同频/邻频加权在客户端重算；扫描限频要设计进交互 |
| `speedtest` | OkHttp 多线程 HTTP 下/上行 + 国内节点 | 无 Ookla；结果必须标介质（有线 / WiFi / 蜂窝） |
| `bufferbloat` | 测速同时并行 ping 采样（空闲 / 下行 / 上行三段） | 只算增量，评级 A–F 同桌面 |
| `dns` | `DatagramSocket` 自构造 DNS 报文（与现有原生 UDP 探针同思路） | 系统 DNS 取 `LinkProperties.getDnsServers()`；Private DNS 需标注 |
| `web` | OkHttp `EventListener` 分段 DNS/TCP/TLS/TTFB + 证书 + 重定向 | 阈值（首字节 ≥500ms / ≥2s）不变 |
| `gateway` | 默认网关取 `LinkProperties`，RTT 由 ping 采样 | 不再有 `Get-NetRoute` 那类选路问题 |
| `linkspeed` | `WifiInfo` 链路速率/频段/信道/RSSI + `LinkProperties` 链路速率 | 文案从「适配器协商速率」改为「WiFi 链路速率 / 以太网链路速率」 |
| `ipv6` | `LinkProperties` 地址/路由 + v6 出口探测 | 虚拟口用 `NetworkCapabilities` 的 VPN transport 判 |

### 3.2 需调整（5 个，降级或换实现，口径要写明）

| 模块 | 安卓落位 | 调整点 |
|---|---|---|
| `external` | 多目标 ping 保留 | **traceroute 不做**（Java 无法设 TTL、系统无 traceroute）；改为「网关 / 外网 / 解析」三段定界 |
| `mtu` | 接口 MTU 读 `LinkProperties.getMtu()` | 路径 MTU 二分需 DF 置位（`ping -M do`），toybox 是否支持**待实机验证**；验证前 fail-closed 标「未测」 |
| `route` | 只读主路由（`LinkProperties.getRoutes()`） | 不做路由环路检测；展示默认路由 + 接口路由 |
| `proxy` | 读系统全局代理 / Wi-Fi 代理 / VPN 状态 | 无 WinINET/WinHTTP 残留扫描；可用性探测可选 |
| `egress` | 当前默认网络出口 + VPN 标记 + WiFi / 蜂窝双路对照 | 无完整多路由表；多出口靠逐网络绑定 socket 测 |

### 3.3 不在安卓端做（11 个）

| 模块 | 原因 |
|---|---|
| `dhcp` | 需二层原始包（Discover/Offer 嗅探），无 root 不可行 |
| `lan` | 定位已排除 LAN 扫描；Android 10+ `/proc/net/arp` 不可读 |
| `arp` / `loop` | 同上，依赖 ARP 表 / 原始 TTL |
| `tcp` | `/proc/net/tcp` 受 SELinux 限制（Android 10+） |
| `tcpstats` | `TrafficStats` 只有字节/包计数，无重传 / 错误段 |
| `tcpcc` | 压力级（数千连接）伤电伤流量，定位已排除 NAT 类压测 |
| `loopback` | 需二层注入 + 网卡错误计数差分，安卓拿不到 |
| `port` | 能力可行（Socket），但按定位**不做端口扫描** |
| `nattype` | STUN 原生可行，但 2026-09-07 定位明确不做 |
| `iperf3` | 需纯 Kotlin 复刻协议，二期按需（有自建服务器再加） |

### 3.4 两个模式

| 模式 | 落位 | 说明 |
|---|---|---|
| 现场检测 `--site`（`netpulse.py:34080`） | **改造为移动端主流程** | 手填检测对象（可跳过）→ 自动跑 WiFi 体检 + 测速 + 网关/外网/DNS/Web 快检 → 现场勾选 + 备注 → 一页报告（PDF / HTML 分享）；拍照留痕放二期 |
| 盯障 `--monitor`（`netpulse.py:34067`） | **二期** | 前台服务 + 常驻通知，只做 ping / TCP / DNS 采样；**重传率、网卡错误计数不可得**，面板不出这两项；抓包 `--capture`（`:34096`）不做 |

## 4. 技术方案

- **栈**：Kotlin + Jetpack Compose（Material 3）+ Coroutines/Flow + OkHttp + DataStore；单模块分包 `ui/ / probe/ / report/ / data/`。若低端机实测 Compose 卡顿，UI 退 XML Views，业务层不动。
- **探测层**：ping 用 `exec("/system/bin/ping")` 起步（`InetAddress.isReachable` 在安卓不可靠），需精确 RTT / DF 时再上 JNI ICMP dgram socket（非 root 可行，需实机核验 `ping_group_range`）。
- **权限**：`INTERNET`、`ACCESS_NETWORK_STATE`、`ACCESS_WIFI_STATE`、`CHANGE_WIFI_STATE`、`ACCESS_FINE_LOCATION`（≤12 及 SSID 读取）、`NEARBY_WIFI_DEVICES`（13+，`neverForLocation`）、`POST_NOTIFICATIONS`（13+）、`FOREGROUND_SERVICE`（盯障）。
- **口径单一来源**：`THRESHOLDS` → `thresholds.json` 内嵌 APK，桌面与安卓同提交；报告文案与桌面 `render_report_html_brief_v2`（`:25957`）同源，版式压成单列。
- **报告**：WebView 渲染同一份 HTML；导出 PDF 走 `PrintManager`，ROM 无打印服务时用 `PdfDocument` 自绘兜底；分享走系统 Share Sheet（企业微信/微信/文件）。
- **不上传**：与桌面一致，报告与采集数据只存本机；异常日志默认关闭，需单独确认后开启。**检测对象**（称呼 / 地址 / 账号 / 套餐）存 DataStore 应用私有目录，不校验、不联网补全，仅用于报告抬头与默认档位；清空即删，不影响已生成报告。

## 5. 页面信息架构（静态稿 S1–S9）

| # | 页面 | 期 | 要点 |
|---|---|---|---|
| S1 | 工作台 | 一期 | 当前网络条 + 检测对象条（手填 / 可跳过）+ 两个主操作（回显上次结论）+ 最近报告 |
| S2 | 检测对象 · 填写 / 修改 | 一期 | 客户称呼 / 地址小区 / 宽带账号（可只填后四位）+ 套餐档位；全部选填，只存本机；保存后回显 S1 并成为测速默认档位；入口为 S1 卡片「修改 ›」 |
| S3 | WiFi 现场体检 | 一期 | 结论卡（信号 / 信道 / 改法）→ 当前连接 → 信道拥堵图 → AP 清单 |
| S4 | 测速 · 选套餐 | 一期 | 默认档位可在「我的」预设、本页可改；接入方式按可信度排序：有线（OTG）> WiFi（标空口）> 蜂窝 |
| S5 | 测速 · 进行中 | 一期 | 仪表 + 实时曲线；阶段 / 节点 / 进度可见；切网即中止 |
| S6 | 测速 · 结论 | 一期 | 未达标先归因，WiFi 测量不下「宽带不达标」定性，引导 OTG 有线复测 |
| S7 | 检测报告 | 一期 | 一页摘要；底部只留 保存 PDF / 分享报告 |
| S8 | 持续盯障 | 二期 | 前台服务 + 常驻通知；只做 ping/TCP/DNS，无重传 / 网卡计数 |
| S9 | 我的 | 一期 | 权限与电池白名单自检；默认套餐 / 节点；内网更新 |

## 6. 分期与实机核验

- **P0（1 周，先做）**：拿目标安卓手机跑核验清单 —— ① WiFi 扫描权限与限频表现（8 / 11 / 13）② `ping` 是否支持 DF（决定 MTU 能否进一期）③ USB-C OTG 网卡是否被识别为以太网 ④ 厂商 ROM 后台白名单路径 ⑤ 屏幕实际 dp 与强光可读性。
- **P1（MVP）**：S1–S7 + S9；模块 `wifi / speedtest / bufferbloat / gateway / external(简化) / dns / web / linkspeed`。
- **P2**：S8 盯障（前台服务）、拍照留痕、有线（OTG）优先测速。
- **P3（按现场反馈）**：iperf3 协议复刻；VpnService 抓包（默认不做）。

## 7. 还没验证、不许拍胸脯的点

- toybox `ping` 是否支持 `-M do`（DF）→ 决定路径 MTU。
- 各厂商 ROM 对 WiFi 扫描结果里 SSID/BSSID 的脱敏行为。
- USB-C OTG 网卡驱动（AX88772 / RTL8152 等）在各目标机型内核里是否内置。
- 非 root 的 ICMP dgram socket 在该机型 `ping_group_range` 下是否放行。
- 国产 ROM 后台保活表现差异大，需逐机型实测，不能以「已加入白名单」代替验证。
