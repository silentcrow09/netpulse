# NetPulse 项目约定

## Git 环境

**当前工作区在 `D:\Work\Projects\NetPulse`，git 读写全部正常**，可直接 `add` / `commit` / `push`。

**Linux 开发机（2026-12-23 起，v1.29.0 Linux 客户端移植）**：`/media/simon/Data/Work/Projects/NetPulse`，Debian + Python 3.13。解释器只有 `python3`——验证命令里的 `python` 在该机用 `python3` 代替；系统无 pip/venv，scapy 依赖走 `apt install python3-scapy`。平台策略（`_app_data_dir` / `_is_admin` / `_find_pdf_browser` 等 POSIX 分支）有行为锁：`tests/test_v1290_linux_port.py`。

历史遗留：早期在 UNC 共享路径 `\\172.168.1.1\...` 上出现过 `fatal: unable to write new index file`。该路径目前不使用；若将来回到 UNC 路径，已知两个坑：

1. 提交类操作（写 `.git/index`）可能失败 → 只读操作可用，提交交给用户手动执行
2. `git push` 能成功推到远程，但本地 `origin/master` 跟踪引用可能不刷新（`packed-refs` 写入失败），
   导致 `git status -sb` 误报 `ahead N`。核对用 `git ls-remote origin master`，
   必要时手动写 loose ref：`printf '<sha>\n' > .git/refs/remotes/origin/master`

## 评分口径（改这里前务必看）

`compute_health_score(counts, text_counts=None)`：

- **扣分**：异常 -20 / 错误 -30 / 警告 -2 / **超时 -10** / 未检测 0
- 超时必须扣分：超时模块会被 `_issues_*` 登记成 `severity="异常"` 的 issue，
  若不扣分就会出现「23 个模块全超时 → 100 分 A 级"网络良好"」而报告其它位置说有问题的矛盾
- **扣分表的唯一来源是常量 `SCORE_PENALTY`**（v1.20.0）。`compute_health_score`
  与报告层的扣分明细（模块标题栏 `−N 分` 标记、Hero 算式行 `_score_formula`）
  共用它 —— **不要在渲染函数里另写一份扣分数字**。算式行直接读
  `report["counts"]`（与 health.score 同一次拆分的产物），**不要**从
  `summary` 重拆豁免（summary 按 keys 生成，与 status 键集合不一致的
  构造下会漏项，算式就对不上分数）。

## 判级口径（v1.20.0 · 报告只说有依据的话）

来源：2026-11-12 实机全量诊断反馈 + 2026-11-30 横向审计（24 个模块）。**判级 = 有测量依据才下结论**，否则一律降级或
标注不确定。**十四条**硬规矩（改判定逻辑前先看这里）：

1. **MTU 分片风险**：二分收敛后追加**标准载荷确认探测**（1472 字节 + DF，3 次，
   `_probe_path_mtu`）。过得去 → 路径 MTU = 1500，不得报警。差值 < 8 字节
   （单个丢包就能造成）不作故障；路径 MTU ≥ 本机出口接口 MTU（两边一致，如
   PPPoE 接口 1492）也不作故障。真报警时**必须给可执行命令**（核实 / 修复 /
   复查 / 复测四段，见 `_mtu_fix_actions`）—— 只写「检查一下 MTU 配置」等于没说。
2. **IPv6 来源要分清**：全局 IPv6 挂在虚拟/隧道接口（ZeroTier / Tailscale /
   Wintun / Hyper-V / VirtualBox / WSL / 隧道）≠ 本机有运营商原生 IPv6。
   `_ipv6_global_ifaces()` 取所属接口，`_is_virtual_iface()` 判虚拟口 →
   信息级、徽章「提示」、不进待办清单。原生接口上的地址才按原口径判异常。
   顶栏「IPv6 公网」是第三方服务回报的**出口**地址，本机无原生 IPv6 时改标
   「IPv6 出口」并注明非本机原生。
3. **DNS 只按「当前系统 DNS」判**：指标与警告都只看 `system_dns` 里的服务器；
   对比用的公共 DNS 只作参考列出，**不得**混进平均后再判慢、也不得建议
   「换阿里/腾讯/114」这种固定文案（对已在阿里 DNS 的机器是废话）。
4. **不新增状态值也能换徽章文案**：模块内容需要时由 `_present_module` 写
   `badge_text`，渲染层用 `.hint` 样式（中性蓝）渲染 —— 计数/评分/终端口径
   全部不变。豁免模块的扣分标记是灰色「豁免」，**待办清单里不标扣分**
   （豁免模块的问题也在清单里，标分数会误导）。
5. **建议命令里插值的每个值都要过白名单**：接口名走 `_safe_iface_name`，
   **地址走 `_safe_ip_literal`**（v1.20.0 补齐 —— DNS 建议命令里的
   `address=` 原先没校验）。两者非法时一律退化成占位符（「接口名」/
   「DNS服务器地址」），**绝不带脏字符进命令**。这条命令是给用户复制后
   提权执行的，不是给人看的文字。
6. **环回测速按判读类别说话**（v1.26.5 / v1.27.2）：类别唯一来源 `_loopback_verdict_kind(res)`，
   五处渲染、徽章、提示项都从它取，文案表 `_loopback_kind_text`，**不要在各处再写
   一套条件**。`ceiling`（实测 ≥ 800 Mbps）才写「已达本工具测量上限」；
   `limited`（有线却没压满）写「未压满链路」，状态仍「完成」+ 中性徽章「未压满」+
   信息级提示项；`bottleneck`（五条件成立）状态为「警告」，**仍豁免不扣分**；
   `consistent`（实测/协商 ≥ 80%，如百兆链路跑出 94 Mbps）不加任何标注。
   起因：千兆链路上测出 58.3 Mbps，报告并排写「协商 1000 Mbps · 已达本工具测量
   上限」（2026-11-30 Simon 实机反馈）。瓶颈发现项的说明与建议按
   `_loopback_limiter(网卡计数差分)` 取（本机之后 / 本机发送侧 / 本机接收侧 /
   未知），文案表 `_LOOPBACK_LIMITER_TEXT` 探针与渲染层共用。没压满时先自动
   补测一次（发送端 8 个 Python 线程，CPU 被抢时施加负载会掉到 400 Mbps 门槛以下）。
   - **回送受限 ≠ 链路被打满**（v1.27.2）：`return_ratio < LOOPBACK_SATURATED_RATIO`
     只说明网关只回送了少数帧（字段 `return_limited`，旧名 `saturated` 保留兼容）。
     网关同口路由回程常被 CPU/CoPP 限速（2026-12-15 实机：千兆有线 offered 789 Mbps、
     网关只回送 12%、实测 95.8 Mbps）。`limiter` 为 `beyond_nic` / `unknown` 时
     发现项与章节结论**不得**写「接入段带宽不足 / 瓶颈在接入段或终端侧 / 换网线」，
     只能写「往返吞吐偏低，受限点在网关一侧（端口协商/回程转发/限速）」；只有
     `local_tx` / `local_rx`（本机网卡有丢弃/错误计数）才指向网线/网口。
   - **选路单一来源**（v1.27.2）：`_loopback_route_info()` 复用
     `_get_local_ip_independent()`/`get_local_ip()` + `get_default_gateway()`，再按
     本机 IP 反查适配器且要求 `Status=Up`；`_loopback_scope_auto()` 复用同一 route。
   **禁止**再用 `Get-NetRoute | Sort RouteMetric` 选路——断开网卡的残留默认路由
   metric=0 会压过在用有线，导致 `sent=0`（2026-12-15 实机）。
   - **虚拟隧道出口：选路带回、探针拒绝（v1.28.1 / 2026-12-16 修订）**：默认出口被
     VPN/代理 TUN 接管时（`singbox_tun`，`Get-NetAdapter.Virtual=true`、`MacAddress`
     为空、默认路由 metric 0），`_loopback_route_info()` **照样返回 route dict**
     （`virtual=True`，`mac` 可为空）—— 它就是默认出口，Proxy 的「隧道链路」警告
     要靠别名判；**不**自动改走物理默认路由（口径不变：不猜、不绕过虚拟出口）。
     能不能做二层注入由 `probe_loopback_v2` 判：`route["virtual"]` 为真即失败，
     原因取 `_loopback_virtual_egress_reason(route)`（文案唯一来源），写入
     err/metrics.reason，不得落到「取不到默认路由出口 (本机是否有可用的默认
     网关?)」——该文案只留给真取不到出口 IP/网关或未知失败（mock/降级）。物理
     出口无 MAC 仍是选路失败（返回 `None`，原因经 `reason_out={}` 带出）。
     **别再让选路函数对虚拟网卡返回 `None`**：它是 MTU / DHCP / Proxy / 链路速率
     的唯一出口来源，一返回 `None`，TUN 接管默认路由时 Proxy 只能给 info
     「未能确认」（v1.28.1 初版踩过，2026-12-16 同机复现）。`run_ps` 的适配器
     JSON 需保留 `virtual=[bool]$a.Virtual` 字段（权威字段优先，别用描述关键字猜）。
   - **失败要分清**（v1.27.2）：`sent=0` 报「二层注入失败（未发出任何帧）」，不得报
     「网关未回送」；`_loopback_resolve_gw_mac` 必须拒绝 `00-00-00-00-00-00` / 广播 /
     组播 MAC 并走 ARP 慢路径；发送失败立即退出线程不空转。
7. **`Get-NetAdapterStatistics` 没有 `SentPacketErrors` / `SentDiscardedPackets`**：
   `Select-Object` 选了不存在的属性名 PowerShell 不报错、取值为空，发送侧计数
   会静默恒为 0。正确属性名是 `OutboundPacketErrors` / `OutboundDiscardedPackets`
   （见 `_LOOPBACK_NIC_STAT_FIELDS`）。同一命令要在采样前后各读一次时必须
   `run_ps(..., use_cache=False)` —— `run_cmd` 的 5 秒命令缓存会让第二次读到
   第一次的值，差分恒为 0。**属性名有误 = 数据恒为 0 = 判据永不触发**，这类
   「静默失效」比崩溃更难发现，改网卡统计相关代码时先在实机核对属性名。
8. **两套 severity 语言，别混用**：状态判定路径（各 `Tester.detect()` 产出的
   `results["issues"]`、`determine_status`）用**英文** `warning` / `critical`；
   报告渲染层（`_issues_*` 函数产出的报告 issue）用**中文** `警告` / `异常`。
   `determine_status` 只认英文 —— 模块产出侧写中文会让状态升不上去，徽章绿着
   但报告里有发现项（环回踩过这个坑）。改任何模块的 issue 产出时先确认自己
   在哪一层。
9. **根因严重度与模块状态是两套刻度**：根因卡用 `严重/高/中/低`
   （`critical/high/medium/low`），模块状态用 `完成/警告/异常/错误/超时`。
   同一现象在两处的措辞不必相同，**但同一份报告里不能出现互相打架的数字**：
   待办清单的「N 项需要您关注」= `_todo_issues_data` 的 `need_cnt`（按
   (severity, text) 去重后的条目数），终端汇总的「异常模块 N 个」= 全口径
   状态计数（按模块数）—— 两者口径不同，**页面与终端各自内部自洽即可**，
   不要为了「看起来一致」去改任一处的定义。豁免模块的发现项照常进待办
   （标「豁免」不标扣分），这是既定口径。
10. **探针状态与发现项必须同源**：状态判定路径只读 `results["issues"]` —— 探针把
   问题写进 `errors` / `disclosures` 等其它字段，状态就升不上去（徽章绿着、报告里
   却挂着异常级条目）。反过来报告层的 `_issues_*` 必须消费探针产出的 `issues`，
   不能另写一套判据（`_issues_lan` 曾完全不读 `res["issues"]`，结果是橙徽章配一张
   没有原因的卡片，且「3 个模块需关注」与「2 项需要您关注」数字打架）。
11. **工具产物 ≠ 链路结论**：工具自身失败或受限时（HTTP 源全失败、UDP 固定
   `-b 1M` 发包率、节点不可达）只能报「未取到有效测量」，不得输出「下载 0 Mbps
   接近不可用」「吞吐远低于常见水平」这类链路结论。**测不出 ≠ 链路坏**。
12. **判据取值必须与被描述的对象相关，结论句里的多个数值必须同源**：拿全局最差值
   去描述当前对象（WiFi 干扰等级取全域最差信道，与客户端当前信道无关）会误报
   「严重干扰」；一句话里等级取自 A 数据源而建议取自 B 数据源（等级取最差信道、
   建议信道取最优信道，而建议就是客户端当前信道）会给出自相矛盾的事实。
13. **权威字段优先，别用关键字表代打**：数据里已有权威来源就用它
   （`Get-NetAdapter.MediaType` 判 WiFi、`Get-NetAdapter.Virtual` 判虚拟口、
   `Get-NetIPAddress` 判地址来源），别写 `description` 字符串匹配，也别在多个
   模块各留一份互不相同的虚拟口关键字表。
14. **同一判据只留一处定义**：阈值与解析规则不得多套并存 —— `route print` 一处
   要求 ≥4 列（含 Persistent Routes 行）一处要求 ≥5 列；抖动阈值三套；bloat 边界
   三路口径打架。**文案里写的阈值必须等于实际触发阈值**（曾有 ≥50ms 触发却写
   「超过阈值 20ms」）。判据多套时以 `THRESHOLDS` 为准，确无共用必要才局部定义，
   并在渲染层复用同一处取值。

**根因规则 ≠ 故障清单**：8 条是根因规则，没命中只说明「没有匹配到已知根因模式」。
报告顶部**不许**写「✓ 无故障 / 整体高置信度 / 评估 N 条规则」——
`overall_confidence=1.0` 是无根因时的默认值，不是测量结论。

## 对端识别（v1.27.0 · 无 IP / 异网段时识别对端）

需求与验收的唯一依据是 `docs/spec.md` / `docs/verify.md`（v1.27.0 全文重写）。
改这块代码前先读那两份文件。**本节只写跨模块的约定**：

- **三张单一来源表，探针与报告层共用，不各写一份**（对应判级口径第 14 条）：
  | 表 | 作用 | 值域 |
  |---|---|---|
  | `_VENDOR_ROLE` | 厂商名 → **角色倾向** | consumer / enterprise / unknown |
  | `_DEVICE_TYPE_KEYWORDS` | **自报文本** → 设备类型 | switch / router / gateway / ap / olt / bras / unknown |
  | `_L2_SNIFF_WINDOW_DEFAULT` | 二层通告采样窗口（秒） | `NP_L2_SNIFF_WINDOW` 可覆盖，0 = 关闭；默认 **35 秒**（必须大于 LLDP 的 30 秒周期才保证覆盖），并被压到模块超时预算内（120 秒）且压了要说明 |
  另有 `_DEVICE_TYPE_LABEL`（设备类型 → 中文标签）与 `_mac_prefix()`（OUI 前缀唯一取法）。
- **对端标签只有一个来源**：`_loopback_peer_label(scope, peer)`。`lan` 与 `loopback`
  两个模块都调它，终端 / 报告 / GUI 三处文案逐字相同。**不要在渲染层再写一套条件**，
  **也不要在一处算完、另一处又用旧表达式覆盖**（初版就在 metrics 前又写了一次旧
  `scope_label`，四档里只有第 ⑤ 档在产品路径上生效）。
  **渲染层的任何一处说明文字（含环回章节「测的是『终端 → 什么』这一段」那句）
  都只能消费 `scope_label`** —— 报告层残留第二份条件表达式时，同一页会同时出现
  「默认网关（S5720，Huawei）」与「可能是家用路由器」两句自相矛盾的文案。
- **角色倾向只是倾向**：文案必须带「厂商倾向」字样，**不得**单独推出「对端是家用
  路由器」。**厂商是企业级/未知时更不许出现「家用路由器」字样** —— 同一行下面
  就摆着厂商证据，两句自相矛盾。
- **`scope` 语义不变**：仍只有 PPPoE 拨号会话确认才算 `access`；新证据（型号 / LLDP）
  **不改写 `scope`**，也不改「达标与否只在确认对端在接入侧时才给」。
- **层 2 只在 `lan` 模块采集**：`loopback` 不自己抓包（抓包会干扰吞吐测量），只读
  **同一次运行内**的进程内缓存 `_L2_SNIFF_CACHE`（同网卡只嗅探一次，TTL 300 秒，
  **读的时候也要判 TTL**，过期一律当没有）。该缓存不落盘、不跨进程、读不到就降级 ——
  **不是** `LAST_RUN` 那种跨轮次全局依赖，不要把它当全局状态源用。
- **「未捕获到」≠「没有」**：采样窗口内没抓到二层通告时，指标行**不出现**
  「接入设备 0 个」（会被读成「没有接入设备」），改由 info 级条目写明
  「不代表没有接入设备」。**禁止**写成「无接入设备」。
- **层 2 的状态说明要进 `issues` 的 info 级条目**，不能只放 `disclosures` ——
  终端只打 `issues`，放 `disclosures` 就等于「没跑」与「跑不到」在终端都看不见。
  info 级不进「需关注」计数、不升状态、不扣分。探针自带 `action` 时报告层优先用它，
  别在 `_issues_*` 里另写一份。
- **自报文本（型号 / 系统名 / 端口名）一律不可信**：只进 HTML **文本节点**
  （`_html_esc`），**不得进任何属性值**（本节铁律同「报告渲染」节）。三处落法：
  ① 指标元组的**第 5 个元素是 title 覆盖串** —— 指标值含自报文本时用它替掉
  「label: value」，让 `title`/`data-hint` 里不出现自报串；
  ② **`evidence` 只写来源类型**（`LLDP 自报` / `CDP 自报` /
  `网关 MAC 的 OUI 厂商 (X)`），**不嵌**自报系统名/端口名 —— 这条串会进属性值，
  也会进调试包；
  ③ 邻居表 / 对端表里的自报文本只进文本节点。
- **CDP 的 TLV 类型号以规范为准**（与 `scapy.contrib.cdp._cdp_tlv_types` 对齐）：
  `0x0001` Device ID / `0x0002` Addresses / `0x0003` Port ID / `0x0004`
  Capabilities / `0x0005` Software Version / `0x0006` Platform（**型号**）。
  初版把 `0x0003` 当 Platform、`0x0004` 当 Port ID、地址用 `0x0016` —— 真实 CDP
  帧会被解析成「端口名当型号」。**写帧解析的用例时按规范构造，别照着实现写**，
  否则用例与实现同错、成了自证式假覆盖。
- **两种二层协议的「长度」语义不同，别互相照抄**（本项目在同一个文件里手写解析）：
  | 协议 | TLV 头 | length 字段含义 | 值内长度 |
  |---|---|---|---|
  | LLDP (802.1AB) | **2 字节**（7 位类型 + 9 位长度） | **只算值** | 管理地址的「地址串长度」**含子类型那一字节**（IPv4 = 5） |
  | CDP | **4 字节**（type 2 + len 2） | **含 4 字节 type+len 头**（值长 = len − 4） | Addresses 的值前面还有 **4 字节地址个数**（`!I`） |
  初版三个都搞错过（LLDP 头按 3 字节读、CDP 长度当值长、地址计数前缀漏跳），
  真实帧全部解析失败而用例是绿的。**用例要用 scapy 造的规范帧交叉验证**
  （`tests/test_v1270_peer_id.py` 里两个 `*_cross_checked_with_scapy` 用例，
  scapy 缺失时自动跳过）—— 手写造帧只会把实现自己的错再抄一遍。
- **层 3 默认关闭**（`NP_PEER_GEO=1` 才开）：只发**公网** IPv4，私有 / 链路本地 /
  组播 / 回环一律不发；判据用 `ipaddress.is_global` —— Python 3.13 的
  `is_private` **不含** 100.64.0.0/10（运营商 CGNAT 段），只判 `is_private` 会把
  CGNAT 地址当公网发出去。实际发出请求时按既有 `disclosures` 机制披露。
- **物理边界如实呈现**：异网段对端的 MAC 本机物理上不可见（ARP 不跨路由），本轮
  **不承诺**跨网段认 MAC；LLDP / CDP 只到直连邻居，不穿透交换机。
- **依赖后台线程产出的数据，必须先收尾再用**：二层通告邻居是嗅探线程的产出，
  厂商补查必须排在 `join` **之后** —— 补查排在前面时拿到的是空表，那一层补查
  形同虚设（第二轮独立验证抓到的死代码）。
- **不写未经核实的断言**：厂商没识别出来时，要区分「在线补查已关闭
  （`NP_NO_ONLINE_OUI=1`）」与「在线补查也未返回厂商」—— 前缀命中进程内缓存时
  本轮不会再发请求，凭「本轮没发请求」断言「未启用在线补查」是错的。
- **广播帧解析也要剥 VLAN**：ARP / DHCP 与 LLDP / CDP 一样走 `_l2_payload()`，
  带 802.1Q 标签的帧（DHCP 常见）不得整帧漏采。
- **指标元组第 5 位是 title 覆盖串**（v1.27.0 起）：契约测试 `tests/test_v1150_cli_metrics.py`
  的元数口径已放行 5 元组，第 5 位必须是字符串。CLI 只取前 4 位，第 5 位是
  属性安全串（终端不显示）。

## 其余模块判读约定（v1.27.3 实机审查收口）

- **负载延迟测外网，不测网关**：Bufferbloat 与测速内联延迟采样统一用
  `BUFFERBLOAT_TARGET`（`223.5.5.5`）—— ping 网关只走 LAN、不经过 WAN 排队，
  本机会恒 0ms → 永远判「A 无 Bufferbloat」（2026-12-15 实机 0ms→0ms 判 A）。
  空闲基线未测到（全丢包/无应答）判「无法判定」，出 `idle_baseline_failed` warning，
  不得当「无缓冲膨胀」。**「不可判读」判据必须传导到每一层**：唯一来源
  `_bufferbloat_unusable(res)`（负载未建立 / 空闲基线未测到 / 负载下丢包 ≥50%）
  —— 根因规则 `_rule_bufferbloat`、证据 `_evidence_bufferbloat`、指标卡
  `_metrics_bufferbloat`、一页版 `_fmt_kpi_for_detail` 全部只认它。这时
  `idle_rtt=0` 是占位，`loaded − 0` 不是延迟增量：不得触发根因（初版根因卡出
  「Bufferbloat 严重 (等级 无法判定…)」CRITICAL）、不得落 `bloat_ms` 证据、
  指标写「未测到 / —」而不是「0 ms / +150 ms」。独立测速页的「延迟来源」写
  「外网目标」，不得再写「网关」。
- **默认路由出口唯一来源**：`_loopback_route_info()` 已含 `mtu`/`dhcp`/`virtual`
  字段，`_default_route_if_mtu()`（linkspeed 出口 / MTU 出口 / 盯障）、
  `_dhcp_status_on_egress()`、Proxy 的出口判断、LAN 二层嗅探都复用它。**禁止**
  任何模块再写 `Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object
  RouteMetric`——本机断开 WLAN 的残留默认路由 metric=0 会压过有线，返回
  (1500, 'WLAN')。**虚拟出口**（`virtual=True`，VPN/代理 TUN）：Proxy 据别名判
  「占用出口」出 warning；`_default_route_if_mtu()` 返回 `(None, "")`（TUN 的
  NlMtu 常为 9000，不是物理链路 MTU）；`_dhcp_status_on_egress()` 归 `unknown`
  （隧道接口 `Dhcp=Disabled` 不代表局域网没有 DHCP 服务器，否则 DHCP 检测会被
  当成静态 IP 整段跳过）；二层嗅探直接跳过并写明原因。
- **静态 IP 不是 DHCP 故障**：`Get-NetIPInterface.Dhcp == 'Disabled'` 时 DHCP 模块
  `method="static"`、无 issue、结论「静态 IP 配置，无需检测」，不得报
  「未收到任何 Offer, 结果不完整」。
- **WiFi 0 个 BSSID ≠ 正常**：无线关闭/未连接/扫描失败时 `overall_interference`
  写「未检测」+ `wifi_not_scanned` info，summary/verdict 明说无法评估，不写「正常」。
- **虚拟网卡警告看默认路由**：只有默认路由出口确实是虚拟/VPN 网卡时才 warning
  「隧道链路」；默认路由走物理网卡时降为 info（「未占用出口」），`_metrics_proxy`
  同步显示出口。
- **`--json` 预检输出走 stderr**：`_precheck_dhcp_scapy()` 在 `as_json` 时禁止
  交互且把提示/安装输出改道 stderr；缺 scapy 时 stdout 也必须可直接 `json.loads`。

## 两种计数口径并存（易踩坑）

| 口径 | 来源 | 数量 | 用途 |
|---|---|---|---|
| 扣分口径 | `report["counts"]` | 19 | 统计卡、健康分、信息条「扣分项」 |
| 全口径 | `report["summary"]` | 24 | 状态分布条、检测结果一览徽章 |

差值是 5 个评分豁免模块：`iperf3` / `ipv6` / `proxy` / `nattype` / `loopback`。
两者并排展示时界面上必须说明差异，否则看起来像算错。

**唯一口径来源**：`_score_scope_counts(status_map)` → `(counts, all_counts, exempt_count)`。
报告层（`build_report`）与终端诊断汇总（`_diagnosis_summary_lines`）共用它，
**不要在别处再拆一遍计数**。

## 状态与配色

状态语义键与配色的**唯一来源**是 `STATUS_KEY` / `STATUS_COLORS` / `STATUS_BAR_ORDER`，
不要在各渲染函数里另立映射（曾因三份映射并存出现过两种「警告橙」）。
**终端侧**状态色的唯一来源是 `STATUS_STYLE`（16 色 ANSI 基线，语义与 `STATUS_COLORS`
对齐：「超时」为中性灰，不是红）；VT 确认失败时 `_cli_enable_vt()` 自动置 `_C_NOCOLOR`。
等级色（终端侧）唯一来源 `_grade_color()`（A/B 绿、C/D 黄、F 红）。
**控制台 UI 基础设施（批次 2 起）**：提示框一律 `_draw_box()`（闭环、标题嵌框、宽度
自适应）—— 不要手工排框（手工排框出过右侧缺口）；对齐/补边一律 `_disp_width()`；
进度符号 `CLI_STATUS_MARKS`、进度条 `_progress_bar()`、终端宽度 `_term_width()`。
`PROBLEM_STATUSES` 决定哪些状态会被标红 + 默认展开。

## 控制台全屏层（v1.19.x 起 · 备用屏幕缓冲区 + 固定画布）

**为什么有这一层**（2026-11-12 实机反馈）：旧版没有固定终端窗口尺寸，终端一窄，
框内长行（旧版诊断汇总是「需关注」模块名单）就超出终端宽度被终端折行，
右边框被挤到下一行 → **「边框线条错位」**。

- **备用屏幕缓冲区**（ANSI 1049）：`_console_fullscreen()` 上下文管理器。程序独占
  整屏，退出时还原用户原屏幕。覆盖：交互菜单会话（`interactive_menu`，含场景菜单、
  高级菜单、现场检测入口）与 CLI 单次跑 / `--diagnose`（`_run_diagnostics_on_screen`）。
  **`--json` 与非 TTY 不进**（stdout 必须是纯 JSON，终端模式会把输出吞进备用屏幕）。
  CLI 单次跑在备用屏幕里跑的同时用 `_TeeWriter` 抄一份这一轮的人读输出，退出后
  **原样回写**正常屏幕 —— 细节与结论仍在回滚缓冲里可翻。
  嵌套用 `_FULLSCREEN_DEPTH` 计数（菜单内跑诊断不重复切屏）；异常路径由
  `finally` + `atexit` 兜底还原。
- **固定画布**：`_console_layout_size()` = `min(CONSOLE_FIXED_COLS, 真实终端宽)`
  （真实更窄时按真实算 → **任何一行都不会超出终端宽度**）；尺寸**只冻结一次**，
  用户中途改窗口大小不重排。`_term_width()` / `_term_height()` 读冻结值。
- **框宽上限**：`_draw_box()` 的框宽**上限 = 画布宽度**，超宽内容在框内按显示宽度
  折行（`_wrap_display`，ANSI 不计宽、续行重发 SGR 样式）。**不要再让框按内容
  无限撑** —— 那正是「边框线条错位」的根因。
- 经典 conhost 下 `_console_fix_window_size()` 尽力把窗口调到固定宽高（窗口尺寸属
  于屏幕缓冲区，退出备用屏幕会还原用户原窗口）；Windows Terminal 下该调用失败 →
  只靠「画布宽 ≤ 真实终端宽」保证不折行。

### 桌面应用壳（v1.28.0 · pywebview 原生窗口）

- **窗口链条**：`_run_gui` 拿单实例锁 → `_run_gui_main` 起本地服务 →
  `_gui_launch_webview`（pywebview 原生窗口）→ 失败/`--browser` 回落
  `_gui_launch_browser`（旧浏览器三级降级）。任何新窗口逻辑只改这两条路，
  **不要另起一套 GUI 服务**；`_gui_launch_webview` 只能在主线程调用
  （pywebview 硬限制），非主线程/导入失败一律返回 `"none"` 让调用方回落，
  **失败路径不得置 `shutdown_evt`**（否则浏览器回落循环立刻退出）。
- **客户区对齐**：`_GUI_WINDOW_DEFAULT_SIZE=(1180,680)` 是浏览器 `--app` 口径；
  WinForms 窗口外框含标题栏 31px，所以默认高度补 `_GUI_WEBVIEW_TITLEBAR_H`
  → 外框 1180×711 = 客户区 1164×672（主页一屏契约实测值）。改默认尺寸时
  两个壳都要保持客户区一致。
- **关窗语义唯一来源**：原生窗口 busy 确认在 `_gui_busy_close_message()`
  （与页面 beforeunload 同文案口径）；`closing` 事件返回 False 取消关闭，
  取消时**不写几何、不退服务**；`closed` 事件置 `shutdown_evt`；
  `_run_gui_main` 收尾统一 `save_resume_point_now()` → `monitor.stop()` →
  `srv.shutdown()/server_close()`（与 `/api/shutdown` 同口径：诊断在跑时
  先落盘续跑点再退）。页面在 `?wv=1` 下跳过 beforeunload/unload beacon
  （`WV` 变量），改这段时别让两条关闭路径同时生效。
- **几何落盘**：`%LOCALAPPDATA%\NetPulse\gui-window.json`（`_gui_geometry_load/save`）。
  最大化只写 `maximized=true` 并保留普通态尺寸/位置；非法 JSON/尺寸、
  虚拟桌面外的 x/y 逐项丢弃，回落默认尺寸居中。`window.width/height/x/y`
  是 pywebview 逻辑像素，与 `create_window` 入参同单位，别自己除 DPI。
- **单实例锁**：`_gui_acquire_single_instance()` 在 `_run_gui` 入口拿
  `Local\NetPulse.GUI.SingleInstance`，`finally` 释放（`_GUI_RESET_FOR_TEST`
  也会释放）。CLI 分支不走它 —— **别把锁加到 main() 顶部**，否则已开 GUI
  会挡掉终端 `--json`/模块诊断。POSIX 用 flock 锁文件并把持有者 pid 写进
  文件（v1.29.3 二次启动激活靠它：读 pid → /proc cmdline 验明 netpulse →
  SIGUSR1 → 前实例 GLib 主循环里 show+present；**`_run_gui` 入口必须先把
  SIGUSR1 置 SIG_IGN**——内核默认处置是终止，浏览器回落形态没挂 GLib
  处理器，激活码会误杀）。
- **托盘 + 关窗转后台（v1.29.3，仅 Linux）**：`_gui_tray_create()`
  （AyatanaAppIndicator3 → StatusNotifierItem，Plasma 6 原生）。**降级硬
  契约：返回 None（缺 gir/初始化失败）时 × 必须维持 v1.29.1 关窗确认流**
  ——无托盘开「关窗转后台」，× 收起来后没有任何退路，程序变隐形僵尸。
  托盘可用时 × = `_hide_to_tray`（后台线程；hide/show/restore 都是 idle_add
  火忘式，不碰「调度回 UI 线程 + 等信号量」那批 API）；**真退出唯一入口是
  托盘「退出」**，忙态复用 `_ask_and_maybe_close`，不许另写确认。测试
  `tests/test_v1293_tray.py`。
- **Linux 构建入口唯一，且产物形态必须与官方一致（v1.29.6）**：
  `build_linux.sh` 是 Linux 产物的**唯一**构建入口 —— 官方 Release 的
  build-linux job 直接调用它，**不再在 workflow 里内联另一份 PyInstaller 命令**
  （v1.29.6 前两份命令各写一份 → 漂移成「官方包没装 pywebview = 浏览器窗口形态，
  本机装了 = 原生 GTK 窗口」，且**没有任何测试发现**：测试全是源码级，产物的
  「装了什么」没人查）。改构建命令只改 `build_linux.sh` 一处。
  - **形态闸**：产物必须含 `Gtk-3.0.typelib` + `libgtk-3.so.0` + `webview/js/*`
    + 主脚本里的 `_gui_linux_gtk_hook_env`，由 `tests/_frozen_inspect.py` 断言
    （CI 里跑）。**形态回退或 v1.29.5 的输入法修复丢失 → CI 直接红**。
  - **构建环境 = 实机环境**：CI 用 `debian:13` 容器（= 开发机同发行版同
    Python 3.13）。**PyGObject 在 PyPI 上没有任何 linux wheel** → 只能源码编译
    （脆）；容器里用 apt 的 `python3-gi` + `pip --break-system-packages` 装
    pywebview/pyinstaller，版本天然匹配。**不建 venv**（Debian 的 venv 要额外的
    `python3-venv` 包，多一个失败点；容器一次性，污染系统 site-packages 无所谓）。
    **容器里不能用 `setup-python`**（它装在 runner 上而非容器内）。
  - **别动系统包管理器装的东西**（v1.29.7 的教训）：容器里
    `pip install --upgrade pip` 想把 Debian 的 pip 25.1.1 换成 PyPI 的新版，
    而 Debian 的 pip 是**系统包**（没有 RECORD 文件）→ pip 卸不掉它 →
    `error: uninstall-no-record-file` 退出 1 → v1.29.6 的 build-linux 就死在这步，
    **该版本没产出 Linux 包**。Debian 13 自带的 pip 本就够新，不用升级。
    同类坑：`--specpath` 改相对路径基准（v1.29.4）。
  - **tag 不可改**：改了 workflow 配置就必须发新版本号（v1.29.6 → v1.29.7 →
    v1.29.8）——`Re-run failed jobs` 重跑的是**原 SHA 的 workflow 文件**，改了也不生效。
  - **PyInstaller 也走 apt，不要走 pip**（v1.29.8 的教训）：pip 装的 PyInstaller
    （6.22.x）在容器的 `python3` 下**不可见**（`python3 -m PyInstaller` 找不到它，
    而同一步 `import webview` 成功 → 位置问题，不是包的问题）。apt 的
    `python3-pyinstaller`（6.13.0，与开发机同版本同位置）无此问题。pip 只装
    **纯 Python wheel**（pywebview）—— 有 C 扩展的（PyGObject）一律走 apt，
    否则要么版本耦合要么得源码编译。
  - **依赖要能自证**：装完依赖立刻打印 `pip show` 的 Location 与 `sys.path`，
    并在**装依赖阶段**就跑一次 `python3 -m PyInstaller --version` ——
    这类问题要在最早的阶段暴露，别拖到构建阶段才发现。
  - **apt 的包依赖列表未必含你想要的**（v1.29.9 的教训）：apt 的
    `python3-pyinstaller` 依赖里**没有 setuptools**（只有 binutils /
    python3-dev / altgraph / importlib-metadata / packaging）→ 容器里
    setuptools 缺失 → pip 装 sdist 依赖（pywebview 的 `proxy_tools` 只有
    sdist）时 `from setuptools import setup` 失败。**要显式装
    `python3-setuptools`**。本机往往单独装过 → 本地跑得通、容器里挂。
  - **三个自证命令**（装完系统依赖就跑，别等构建阶段）：
    `python3 -m PyInstaller --version` ·
    `python3 -c "from setuptools import setup"` ·
    `python3 -c "import gi; gi.require_version('Gtk','3.0')"` ——
    这三个各失败过一次。
  - **运行依赖**：产物内含 GTK3 及其 typelib，但 **WebKit2GTK 的 typelib 与共享库
    来自宿主机**（文件名是 `WebKit2-4.1.typelib`，不是 `WebKit-4.1`）→ 目标机
    需装 `gir1.2-webkit2-4.1`。**不要**把它打进包：+30MB 且 glibc 耦合，换发行版
    即坏。
  - **speedtest 打包判据用 ELF 魔数**，不用「文件存在」：本地 `speedtest/` 里可能
    躺着 `#!/bin/sh; exit 0` 的占位脚本，打进产物 → 测速拿到什么都不做的二进制，
    误报成「网络问题」。
- **PyInstaller GTK 钩子会架空 GTK 输入法（v1.29.5，仅 Linux 冻结包）**：
  `pyi_rth_gtk` 在冻结进程里设 `GTK_EXE_PREFIX=_MEIPASS`，GTK3 据此去
  `<_MEIPASS>/lib/gtk-3.0/3.0.0/immodules.cache` 找输入法模块表（包里没有）→
  模块表为空 → `GTK_IM_MODULE` 设什么都没用，一个 IM 模块都不加载。
  `_gui_linux_gtk_hook_env()` 在 `_gui_linux_ime_env()` 开头拆钩子（值 ==
  `_MEIPASS` 才删），**必须排在「显式设置 → 尊重」的提前返回之前**。
  **输入法相关验证一律在重打后的冻结包上做**——源码运行没有这个钩子，
  「源码运行通过」对冻结包不成立（v1.29.2/1.29.3 两轮都栽在这）。这类问题的
  取证对象是**运行中的冻结进程**：父进程自己的 `/proc/<pid>/environ` 只是启动时
  的快照（运行时 `os.environ` 赋值不出现），要看它 fork 出来的 WebKit 子进程的
  environ；`/proc/<pid>/maps` 看 IM 模块有没有真的加载。测试
  `tests/test_v1295_ime_frozen.py`。
- **无控制台构建**：`NetPulse.spec` 是 `console=False`。`_cli_entry()` 第一步
  调 `_ensure_console_stdio()`：沿父进程链 `AttachConsole` 接回祖先控制台
  （PyInstaller onefile 有两层进程，`ATTACH_PARENT_PROCESS` 拿不到），用
  `CreateFileW(CONOUT$/CONIN$)` + `_WindowsConsoleIO` 重建流；重定向/管道
  已有流不动（`--json > file` 契约）。接不上时 std 流兜底 `StringIO`
  （Windows NUL 设备 `isatty()` 是 True，不能开 `os.devnull`）并置
  `_NO_CONSOLE=True`（`_gui_wanted` 据此无参数进 GUI）。改启动路径时先想
  这三个入口：双击（无控制台）、终端（接回控制台）、重定向/管道（流已有效）。

## 本地 GUI 层（v1.21.0）

入口判定在 `main()` 末尾 `_gui_wanted()`（纯函数）：无参数 + TTY 默认进 GUI，
`--gui` 显式进，`--cli` / 非 TTY 走传统终端菜单，两参数同用 exit 4。四条约定：

- 进度通道走 `progress_cb` + `_GuiSession` 快照，新代码不读 `LAST_RUN`；
- 状态色唯一来源 `STATUS_COLORS`，经 `/api/scenarios` 下发，页面 JS 不内嵌色表；
- 页面动态数据一律 `textContent`，禁止 innerHTML 插值；
- `--cli`/`--json`/非 TTY 契约永不进 GUI。
- **品牌图标（C 方案「结论仪表」，2026-11-16 定案）**：墨蓝 `#0b2545`
  圆角方块 + 270° 仪表环 + 达标绿弧 `#22c55e` + 白色对勾。**三处同源**：
  `_gui_page()` head 的 data URI favicon（`_FAVICON_B64`，Chromium `--app`
  窗口任务栏/标题栏取它，**别改回外链**，`test_gui_page.py` 零外链闸只放行
  data URI）、顶栏 `.g-mark` 内联 SVG（`_G_MARK_SVG`，不写 `xmlns`）、
  EXE 图标 `netpulse.ico`（`NetPulse.spec` 的 `icon=`）。
  几何唯一来源是 `tests/_make_favicon.py`：改图标走
  `py tests/_make_favicon.py --embed`（刷新常量 + 帧完整性自校验），
  `py tests/_make_favicon.py --out netpulse.ico` 同步 EXE 图标，
  实机验证用 `py tests/_gui_icon_probe.py`（读窗口 HICON 像素判墨蓝/绿弧/白勾）。
- **小尺寸必须分档重绘，不是等比缩放**：16/24 帧用放大版几何（绿弧 + 对勾，
  去掉底环与末端白点），32/48 去末端点，64+ 才是完整稿。C 方案信息密度高，
  等比缩到 16px 会糊成一团 —— 改 `render(size)` 时守住这三档。
- **探针的 64 位句柄**：`_gui_icon_probe.py` 里所有 Win32 调用都显式声明了
  `argtypes`；不声明时 ctypes 按 `c_int` 传句柄，> 2^31-1 直接
  `OverflowError`（曾误判成图标没生效）。新增 Win32 调用时一并补原型。

### 场景合并与主页紧凑化（v1.26.0 增补）

- **场景 4 个，全入口同源**：「网页打开慢」（`web`，合并场景——原「网络很慢」
  `slow` 已退役）、「经常断网」「游戏卡顿」「WiFi 信号差」。`DIAGNOSE_PROFILES`
  是模块集唯一来源；`PROFILE_RULES` 是场景规则集唯一来源（web = 原 slow ∪ 原
  web 共 7 条）。`SCENE_LABELS` / `SCENE_MENU_KEYS`（1-4）/ `SCENE_MENU_DESC`
  / `_SCENE_TOOL_ITEMS`（5/6/7/A）是文案与键位唯一来源 —— GUI 卡片与终端菜单
  都从这里取，**不要再造第二份**。
- **`slow` 是非法 profile**：`/api/run {profile:"slow"}` 走白名单校验被拒；
  旧续跑点里的 `profile:"slow"` 不崩溃（执行依据是 keys，label 是落盘时存的
  中文文案）。
- **主页一屏契约**：窗口默认 `--window-size=1180,680`（v1.26.1 起由 720 收窄，
  Simon 两轮反馈「太高」）；主页 6 卡 3×2、卡片副行 = 模块规模（数据用
  `/api/scenarios` 下发的 `modules` 字段）；**真窗口客户区 1164×672**（外框
  减 8px 边框）下主页 `scrollHeight ≤ 672`（含运行条与续跑横幅同时出现的
  最坏情况）、盯障实时/配置页同样无滚动——改这几个视图排版时守住这条，别把
  一屏契约改丢了。
- **窗口尺寸必须真的生效（v1.26.2）**：Chromium 只在「自己不是已在运行的
  实例」时才应用 `--window-size`；用户自己的 Chrome 开着时，app 窗口落回
  浏览器默认尺寸（实测 945×1012），尺寸参数形同虚设。**app 窗口必须走独立
  `--user-data-dir`**（`_gui_app_profile_dir()`，`%LOCALAPPDATA%\NetPulse\
  gui-chrome-profile`），否则主页恒 485px + 窗口很高 → 底下空四百多像素。
- **主页撑满一屏（v1.26.2）**：主页内容原本恒为 485px，与窗口高无关 → 高窗口
  必留底白。改法：`.g-view-home{min-height:calc(100vh - 52px);display:flex;
  flex-direction:column}` + `.g-cards{flex:1}`（两行等分吃掉剩余高度）+
  `.g-card{max-height:215px}`（窗口被拉很高时卡片不长成空壳）。实测可视区
  612 / 672 / 1004 三档底部空白均为 0。

### 盯障窗口（v1.22.0 增补两条）

- **节流红线**：GUI 轮询的服务端重算必须节流——进度类 ≥2s、曲线/事件预览类
  ≥5s（`_GuiMonitor` 计数器可观测，验收硬闸）；曲线只下发最近 10 分钟滚动窗口
  （≤200 点/流），完整事件判定只在结束时跑一次 `_detect_monitor_events`。
  终端的 `progress_line` 本就每 1s 全量快照，GUI 不得加重这个成本。
- **单轮互斥锁**：三类网络活动（诊断/现场检测/盯障）的「查忙 + 置位」必须在
  `_GUI_ACT_LOCK` 临界区内原子完成（`_gui_net_busy()` + 各 start 置位），
  HTTP 层 409 与页面禁用双保险；锁不可重入，路由层只做分诊不持锁调 start。
  `/api/shutdown` 在盯障进行中且非 force 时拒绝（防孤儿 `ping -t` 与丢报告）；
  `_run_gui` finally 必须 `monitor.stop()`。
- **keys 形态白名单（v1.23.0）**：`/api/run` 的 `{keys:[...]}` 形态必须服务端
  白名单校验（非空、⊆ `MODULE_MAP` 全集、去重保序、与 `profile` 互斥出现）；
  组合的根因评估走 `diagnose(rule_filter=None)` 全规则，不伪造场景规则集；
  `module_catalog` 数据唯一来源 `MODULE_REGISTRY`/`MODULE_CATEGORIES`，
  页面不得内嵌模块清单。

### 诊断中途取消 / 续跑（v1.24.0）

- **软取消，不是硬杀**：停止 = 不再启动新模块，手头那项跑完就收尾（模块内部没有
  中止开关，硬杀会留下下载残留、污染后续测速）。取消闸放在 **worker 真正开工前**
  （并发段的任务早已一次性提交，只有 worker 闸拦得住「还没轮到」的那些）与独占段
  测速类模块前。被跳过的模块**不产生结果** → 报告里走既有「未检测」，不新增状态值。
- **续跑点**：`%LOCALAPPDATA%\NetPulse\resume.json`（原子写 tmp + `os.replace`、
  7 天过期、损坏容错、坏模块剔除）。`progress_cb` 的 done 事件**只加不改**地扩展
  一个可选 `result` 字段（关窗落盘必需，既有消费者忽略新键即可）。
- **「继续跑」入口的五个前提**（缺一条就不给入口，假入口点了只会报错）：已停止 ·
  非现场检测 · 续跑点落盘成功 · 还有没测的项 · 未落盘失败。
- **普通新一轮跑完不删旧续跑点**（spec 风险表：新一轮停止时才覆盖）；只有**续跑轮次**
  跑完才删。全都测完的轮次不写续跑点（没有可续的，写了主页横幅会自相矛盾）。
  **两条写盘路径都要守这条，且处置一致**：停止收尾分支（`_run_diag`）与关窗落盘
  （`save_resume_point_now`）—— 最后一个模块刚测完、报告还没建好时关窗，那一轮
  其实已经全测完了（v1.24.0 终审复核的残留）。全测完时：普通新一轮**保留**磁盘上的
  旧点（别抹掉上一轮已测完的成果），续跑轮次**删掉**来源点（它也全测完了，没有可续的）。
  读点侧也要兜底：读到「全测完」的点按「没有可续的」处理（横幅不出现、
  点「接着跑」照实说续不了）。**读到「全测完」的点时不删文件** —— 读路径带
  删除副作用，删的瞬间若恰好有并发写点（写点用 `os.replace` 原子替换）就会误删
  新点；清理交给「下一次落盘覆盖 / 7 天过期自动清理」（7 天过期那条仍会删文件，
  删前会复核文件没被换过）。
- **续跑点写入互斥 + tmp 名带进程号**：两条落盘路径可能并发（worker 收尾线程与
  关窗信标线程 —— 用户点「停止」后立刻关窗）。共用同一个 tmp 文件名时两条线程
  各自以 `w` 打开它分多次写，内容互相串接 → 落盘文件不是合法 JSON → 这一轮的
  成果静默丢失（实测 60 轮里 31 轮损坏）。现在：写互斥（`_GUI_RESUME_WRITE_LOCK`）
  + tmp 名带进程号（同进程内两条线程共用一个 tmp，靠互斥串行；跨进程天然隔离）。
  **删除路径（7 天过期清理、「重新开始」丢弃）也要走同一把锁** —— 否则删的瞬间
  会被在途落盘把点写回来。进程被强杀留下的陈旧 tmp 超过 1 天自动清理。
- **续跑点写入对 Windows 占用退避重试**：读方持有 `resume.json` 句柄时
  `os.replace` 会 WinError 5（拒绝访问）→ `_gui_resume_save` 最多 4 次尝试
  （3 次退避），别让这一轮的成果因为几毫秒的占用没存下来。
- **收尾期（stopping）算「在跑」**：互斥不放宽；页面 unload 的 beacon 必须带
  `force=true`（否则服务端回 409 → 既不落盘也不退出，程序在后台常驻，成果白测）。
- **报告口径**：部分报告的 Hero「检测范围 N/M」分母是**本次请求项数**（不是全库
  总数）；既有报告 requested == ran → 输出逐字节不变。新代码一律显式传
  `build_report(run=...)`，不读全局 `LAST_RUN`。

### 报告/结果页原生渲染（v1.25.0）

- **报告数据唯一通道是投影**：诊断走 `_gui_report_view`（`/api/report` 下发
  JSON，**不含** `tech.raw_results` 与模块 `raw` 大对象）；盯障走
  `_gui_monitor_report_view`（读落盘 JSON 回放，曲线服务端降采样 ≤240 点/流，
  丢包点 ms=null 保留）。投影按需拉取、不进轮询、不持 `_GUI_ACT_LOCK`。
- **屏幕版数字零自算**：分数/算式行/待办/模块展开集合/扣分表全部取自投影与
  共享口径函数（`_score_formula` / `_todo_issues_data` / `_conf_band` /
  `SCORE_PENALTY`），JS 只画不算；模块折叠口径（首要根因 / PROBLEM_STATUSES）
  由投影的 `expanded` 给出。状态色仍经 `/api/scenarios`（新增 `grade_badges`
  下发 `GRADE_BADGE` 二元组），页面不内嵌色表。
- **iframe 已废除**：页面不得出现 `<iframe`（`test_gui_page.py` 闸住）；
  报告视图容器是 `div#g-frame` / `div#mon-frame`，动态渲染仍走
  textContent / createElementNS（P5 闸延续）。判级三态（命中根因 / 有未完成
  模块 / 未匹配到根因）与导出报告同口径，屏幕版不写「无故障 / 高置信度」。
- **导出链零回归锁**：`tests/test_report_golden.py` 固定 fixture 渲染
  customer / brief / brief_v2 / **盯障导出 HTML** 四份与 `tests/fixtures/golden/`
  基线逐字节比对（换行归一；fixture 必须命中 DNS 根因规则，保住「首要根因展开」
  分支的覆盖，`test_fixture_covers_root_cause_branch` 锁住）——**本文件「报告渲染」
  节的手工 Compare-Object 流程以此测试自动化**；有意变更导出渲染器时
  `python tests/test_report_golden.py --bless` 重生成基线并人工审 diff。
  投影与导出的口径一致性由 `tests/test_gui_report_view.py` 锁住。

## 诊断汇总口径（v1.19.x）

终端诊断汇总框**只给两行**：健康分 + 异常模块数量，**不列异常模块清单**
（用户拍板：清单一长就把框撑出终端宽度 → 边框错位；模块清单在 HTML/JSON 报告与
`--verbose` 里）。健康分用扣分口径、异常模块数用全口径，两口径并存时**必须同时
写出「实检 N/M 项 · K 项参与计分」**，否则看起来像算错。

**v1.15.2 补充（色值审查结论，勿回退）**：

- **按语义轴分层**。全仓约 550 处 hex，但它们分属**不同语义轴**，不能一锅端塞进
  `STATUS_COLORS`：
  - **状态语义轴**（完成/警告/异常/错误/超时/未检测）→ 归 `STATUS_COLORS`。
    客户版 CSS 里那 11 处 `.dot.*` / `.stat-card.*` 已改为引用（拆成
    `_CSS_DOT_COLORS` / `_CSS_STAT_COUNT_COLORS` 片段 + `%` 格式化 ——
    **不要**把整块 CSS 改成 f-string，里面全是 `{{ }}` 双花括号，逐个转义风险高）
  - **数据轴身份轴**（测速/iperf3 的下行蓝 `#0a84ff` / 上行橙 `#ff9500` /
    延迟绿 `#34c759`）→ **不进 `STATUS_COLORS`**。这两族报告页脚自己写着
    「仅为客观测速数据, 不包含达标判定」—— 把「延迟轴」标成 `ok`（正常绿）
    是语义错配（把「测的是哪条曲线」偷换成「好不好」）
  - **等级轴**（A–F）→ `GRADE_COLORS` / `GRADE_BADGE`
  - **严重度轴**（critical/high/medium/low）→ `_DIAGNOSIS_CSS`
- **已修真 bug**：`_DIAGNOSIS_CSS` 的 `.dbadge.warn` 曾是红底红字 `#fee2e2/#991b1b`，
  与客户版 `.badge.err` **逐字节相同** —— 同一份报告里「警告」和「错误」渲染出来
  一模一样。现已与 `.badge.warn` 同口径（橙底棕字）。
- **仍待排期**：盯障族（`#0e8a4f`/`#b26a00`/`#b42318`）与 brief v1
  （`#0e8a4f`/`#d92d20`/`#b26a00`）归位到 `STATUS_COLORS`。这两族是**纯状态语义轴**，
  归位正确但会**改变用户可见颜色**（盯障报告是运维长时间盯的产物，色变影响判读习惯），
  且 6 处引用里有 3 处在含大量 `{{}}` 转义的 f-string/CSS/JS 里 → 需人工视觉确认后单独做。

## 报告渲染

- `export_report` 只调用 `render_report_html_customer`（客户视图）
- `render_report_html`（技术视图）和 `render_report_text`（纯文本）曾长期零调用，
  **v1.14.14 已删除这两个入口函数**（报告输出逐行 diff 验证零回归）。
  **v1.15.0 更正（本文件早前写"连同其专属 helper 一并删除"是错的）**：那两个入口删掉时，
  它们的专属 helper（`_fmt_value` / `_fmt_record_table` / `_flatten_kv` / `DETAIL_KEYS`
  / `_try_unjson`）**漏删**，一直零引用地留在文件里，直到 v1.15.0 审查 P2 才真正清掉。
  需要技术视图请重新实现并补测试
- 报告须**可离线打开**：全部用系统字体，不引入任何在线资源，图表用纯 SVG 手绘
- **HTML 属性转义**（v1.5.0 P0）：文本节点用 `_html_esc(s)`（`quote=False`），
  **属性值一律用 `_html_attr(s)`**（`quote=True`）—— `_html_esc` 不能进属性拼接。
  评审发现旧版 `_html_esc` 在 `title=` / `data-hint=` / `href=` / `data-mod=` / `id=` 里裸拼，
  恶意 SSID / DNS 名 / hostname 可闭合属性注入标签
- **根因证据链**（v1.5.0）：`RootCause.evidence_ids` 不直接渲染（B 阶段 `Evidence` 实体
  全仓只在 gateway 模块构造 4 处，覆盖率极低）。改为按"规则判定条件 → 证据项"生成——
  `_RC_EVIDENCE_BUILDERS` 里 8 条规则各对应一个 builder（v1.14.14 更正：本文早前写"6 条"，
  实际注册 8 条，与 8 条诊断规则一一对应），只读规则验证过的字段，缺失即跳过，
  不伪造数字
- **模块折叠**（v1.5.0）：有根因时**只展开首要根因**涉及的模块（首要根因 = severity 最高，v1.5.3 起 `diagnose()` 按严重度降序保证）；**无根因时退回旧行为**
  （规则没命中时不能把异常藏起来）
- **渲染器结构**（v1.14.14）：`render_report_html_customer` 曾是 927 行单体函数
  （289 个调用点 / 529 个字符串块）。现拆为 **268 行编排层 + 7 个章节 helper**：
  `_band_counts_band`（状态分布条）/ `_todo_issues_section`（待办清单）/
  `_stats_overview_sections`（统计卡 + 指标一览）/ `_chart_section`（图表）/
  `_module_cards_section`（模块卡，178 行）/ `_host_info_section`（本机信息）/
  `_tech_appendix_section`（技术附录）。191 行 CSS 提成模块常量
  `CSS_CUSTOMER_REPORT`（与 `CSS_BRIEF_V2` 同一惯例）。
  **拆分零回归验证方式**（改渲染代码后照做）：`tests/test_report_golden.py`
  已把本流程自动化 —— 固定 fixture 渲染 customer/brief/brief_v2/盯障导出 HTML
  四份与 `tests/fixtures/golden/` 基线逐字节比对，测试红即渲染器被改动；有意变更时
  `--bless` 重生成基线并逐行审查 diff（v1.25.0 起）。
- **HTML 片段必须标签配平（v1.26.3 教训）**：多一个 `</div>` 不是「多一个标签」
  那么无害 —— HTML 解析器遇到落单的结束标签会一路弹栈，把 `<main>` 和外层
  `<div class="main">` 一起提前关掉，后续分区（band / todo / 各 sec）变成 body
  的直接子节点、从 x=282 退回 x=0 通栏，左侧 `position:fixed` 导航正好压在
  内容上（用户实测「排版很乱」；宽窗口 >960px 显示导航时才暴露）。客户版
  「未匹配到根因 / 未定位到根因」两个分支曾各多一个 `</div>`（dhead 只开一个）。
  改任何报告 HTML 片段后，除了 golden 逐字节比对，还要验**嵌套**：
  `tests/test_v1263_report_layout.py` 用 HTMLParser 断言 band/todo 在
  `<main>` 之内。

## JSON Schema 必须与导出一致 (v1.14.14)

`schema/netpulse-result-v1.2.json` 漂移了两年没人发现——schema 声明了
`duration_ms` / `selected_modules` / `total_modules` 但 `render_report_json`
从不导出（技术员拿不到耗时与覆盖范围），而导出里的 `site_check` / `site_note` /
`meta_manual` / `meta` schema 一个都没声明；schema 又没设
`additionalProperties: false`，拿标准校验器去验也不会报错。

- 现根级设了 `additionalProperties: false`，`render_report_json` 补齐那 3 个字段。
- **`tests/test_schema_export_consistency.py` 双向锁住**（6 用例，不依赖
  `jsonschema` 包）。增删导出字段时必须同步 schema，否则该测试红。
- `schema/` 下的 v1.1 是留档，不要改。
- **诊断标准**（v1.5.0）已归入统一「技术附录」折叠区块，原章节文案移除

## 收口阶段规则（v1.8.1 起，源自 2026-09 专家审计）

- **冻结新增大 Probe**：除非同时满足 解决真实用户场景 + 有诊断价值 + 有测试 +
  有报告展示 + 有退出/降级策略。优先修现有能力，不再用新 Probe 证明能力。
- **停止新增 `LAST_RUN` 依赖**：数据流向 `runner → report → renderer`；
  新代码（报告/Debug Bundle/Monitor）不得直接读写全局 `LAST_RUN`，存量引用只减不增。
- **新 Probe 直接产出原生 `DiagnosticResult`**（Evidence/Issue），不走
  `_wrap_as_diagnostic_result` 旧包装；旧 Probe 逐个迁移。
  **进度 (v1.8.3)**：第一批完成——external/dns/wifi/tcpstats/mtu/web 已走
  `@_register_probe` + wrap helper + 模块专属 `_evidence_*` builder（字段与
  `_rule_*` 同源，error → 空列表），gateway 原生。Evidence 以保留键
  `_evidence` 随 res 进入 LAST_RUN（JSON tech.raw_results 可见）。
  **报告层已消费并转正 (v1.8.3–v1.9.0)**：8 条规则的证据链 builder 支持**与
  排除项**全部优先读模块自证 Evidence（缺证据/损坏回落旧口径，文案逐字不变）。
  v1.9.0 起 evidence 为一等结构：`LAST_RUN["evidence"]` 独立映射
  （`_extract_evidence_map` 在装配时摘除过渡键），导出 JSON 的
  `tech.evidence`（Schema v1.2）与 debug-bundle 的 evidence.json 为正式出口。
  builder 一律以 `evd` 参数接证据映射，不要再往模块 results 里塞保留键。
  P0-03 收尾余项（低优）：剩余非根因模块 (proxy/loop/route/arp/dhcp) 补证据。
- **压力级模块**（`STRESS_MODULE_KEYS`，现为 tcpcc）的口径 (v1.10.0 收窄)：
  仅 debug-bundle 自动全诊断排除（静默场景不压测，走 `all_module_keys()`）；
  **菜单 0 / CLI `--modules all` 包含**压力级（走 `full_module_keys()`，
  用户显式点名的"全部"= 支持的功能全测一遍），单独选中始终允许。
  tcpcc 默认上限 4000，预检通过的候选目标全部入池 round-robin 轮转
  （防单 IP 高频建连被限流/拉黑），`--tcpcc-target` 指定后保持单目标。
- **带宽敏感模块独占**（`EXCLUSIVE_NET_MODULE_KEYS`，v1.12.2）：并行模式
  下 speedtest/bufferbloat/iperf3/tcpcc 不参与并发——普通模块并发结束后
  逐个串行跑（否则测速被网页下载/LAN 扫描等并行流量压低，全量报告与
  单独测速口径不一致）。新增对网络吞吐/并发有影响的模块时评估是否入集。
- **置信度显示走 `_conf_band()` 三档**（高/中/低）：内部 0-1 数值是规则设计值不是统计
  概率，UI 不做伪精确百分比；JSON 保留原始数值。旧结果包装的 `Issue.confidence=None`
  （无依据不显示），不要回填统一数字。

## 抓包分析必须走生产管线 (v1.14.14 · 教训)

**剥载荷发生在 sniffer 回调里**（`_PcapCaptureSession.start` 的 `_prn`），环形缓冲、
事件切片、`PcapAnalyzer` 全都只见过"剥掉载荷的包"。任何"拿 payload 字节数当段长"
的分析逻辑在生产上恒为 0：

- v1.14.14 之前 `PcapAnalyzer` 用 `bytes(tcp.payload)` 判段长 → 数据段被当成纯 ACK，
  **信号 B（full-size 段同序号停滞）永不触发**，对外主推的「A 或 B∧C 判 PMTU 黑洞」
  实际只剩 A；重传统计恒 0；`LOSS_MIN_SEGS` 门槛不可达；被剥载荷的数据段还会喂进
  `_dup_ack` 把正常传输**伪报成 dup-ack 突发**。
- 之所以长期没被发现：`test_pcap_analyzer.py` 用**未剥离**的合成包直接喂分析器，
  从不经过 `_capture_strip_packet` —— 测的是错误的对象。

**规矩**：

1. 段长一律走 `_tcp_payload_len(ip, tcp)`（IP 总长 − 头长），**不要**用 `bytes(payload)`。
   剥除保留原始总长正是为了这个。
2. 任何分析逻辑的测试必须走 `剥载荷 → 环形缓冲 → _write_pcap → 读回分析` 全链路，
   见 `tests/test_pcap_pipeline_e2e.py`。直接构造包喂 `analyze()` 的单测只验证了
   分析器的一半输入形态。
3. 隐私白名单 `CAPTURE_WEB_PORTS = (80, 443, 8080)`，用户可见文案（抓包确认弹窗 /
   盯障报告隐私声明 / `--capture` 帮助）必须**从常量生成**，不要写死端口串——
   v1.14.14 前三处都写 "80/443" 而白名单含 8080。

## 控制台编码 (v1.14.14)

面向中文 Windows 装维机，默认代码页 cp936 编不了 ✓ ✗ ⚠ 🔴 等符号。模块加载时
`_ensure_console_safe()` 把 stdout/stderr 的 **errors 降级为 replace**（只改 errors
不改 encoding，`--json` 字节与管道语义不受影响）。新增终端符号前不必再担心崩溃；
`tests/test_console_encoding.py` 锁住该行为。**注意：不要用 `PYTHONIOENCODING=utf-8`
"解决"本地测试失败**——那正是真实用户会遇到的那个 bug。

## 现场检测模式 (v1.13.0)

- **入口**：场景菜单 `[5]` / CLI `--site`（`--customer` 预填客户名）。
  独立顶层模式，与其他模块互斥；需交互终端（非 TTY 直接报错）。
- **口径**：诊断走 `all_module_keys()`（排除 tcpcc 压测）且剔除 port/iperf3
  （无配置自动跳过）—— 不在客户网络里制造压测负载。
- **手输三处**：客户名称（必填）/ 检测时间（默认当前）/ 签约带宽（可空，
  有值才渲染一页版「达标」格，按实测/签约 ≥90% 判达标）。
- **机房 6 项**：`SITE_CHECK_ITEMS` 常量（建议文案 ≤24 字，破坏会折行破坏
  一页高度锁）；`_normalize_site_check` 白名单校验，清单外 key/值按「未检查」。
- **四件套**：同一 report 出 一页客户报告 / 完整版 / .json / **PDF**。
  - **v1.14.10 起**：一页客户报告走模板D 极简报风
    (`render_report_html_brief_v2`，与 `design_ref/report_templates/模板D_现代仪表盘风.html` 同源),
    `export_report(layout='brief_v2')` 路由, 现场模式主页走该路径; 旧
    `layout='brief'` / `render_report_html_brief` 保留作为兑底 (未动)。
    A4 双页: 第 1 页 = 报头/标题/评分/KPI/主要发现/机房6 项;
    第 2 页 = 检测明细 21 行全表 + 页脚。详情字段 `_fmt_kpi_for_detail` 抽取。
  - **PDF**（v1.14.0，v1.14.1 起 `_find_pdf_browser()` 按 Chrome → **Edge** 探测链兜底——
    Edge 系统必装且同为 Chromium 内核，PDF 能力=Windows 自带；
    `_html_to_pdf()` 无头打印 A4；
    profile 复用 `%TEMP%\np_pdf_profile` + 禁首跑/组件联网 —— 冷启动
    45s → ~3s；Chrome/Edge 都没有才静默跳过，Ctrl+P 兜底），文件名
    `reports/现场检测_客户名_时间戳.*`。
- **数据流**：`build_report(site_check=, meta_manual=, site_note=)` 显式
  传参进 report dict —— 不新增 LAST_RUN 依赖（守收口规则）。
- **截断锁高**：一页版问题卡 标题≤26/现象≤41/建议≤36 字（恒 3 行）、
  机房建议≤24 字（恒单行）—— 字号改动必须重推 `_BRIEF_CLIP`。

## 发版流程（GitHub Actions 自动出包）

**推 tag 即自动发布 Release，不需要手工上传 exe、不需要手工算 SHA256。**
`.github/workflows/release.yml` 在推 `v[0-9]+.[0-9]+.[0-9]+` 形式的 tag 时自动触发
（`on.push.tags`），跑 `windows-latest`：

| 步骤 | 说明 |
|---|---|
| x64 构建 | Python **3.13**（`actions/setup-python`）→ `pyinstaller NetPulse.spec` → `dist/NetPulse.exe` |
| Ookla 依赖 | `speedtest/` 被 gitignore，仓库里没有 `speedtest.exe`；Actions 自己从 Ookla 官方下载放进去（仅 x64，Ookla 无 win32 版） |
| x86 构建 | Python **3.8 x86** + 环境变量 `NETPULSE_ARCH=x86` → `dist/NetPulse_x86.exe`。**必须 3.8**：3.9+ 打的 exe 在 Win7 启动报缺 `api-ms-win-core-path-l1-1-0.dll`（该 API Set 是 Win8+ 才有） |
| 校验 | 两个 exe 都存在才继续；构建日志无论成败都上传成 artifact |
| SHA256 | 对两个 exe 各算一次，写进 Release 正文 |
| Release | `softprops/action-gh-release@v2` + `generate_release_notes: true` 自动建 Release、上传 **6 个资源**：`NetPulse.exe` / `NetPulse.zip` / `NetPulse.exe.sha256.txt` ×（x64、x86 各一套） |

- **改完 `netpulse.py` 不必本地重打 exe**。正式发布只做：版本号三处同步
  （`APP_VERSION` + `version.json` + README 头部）→ 写 CHANGELOG → commit →
  打带注释 tag → **把 tag 推给 `github` remote**。只有推 tag 才触发（推 master 不触发）；
  tag 推到内网 Gitea（`origin`）不会触发。
- **本地重打 exe 只用于自测**（`build_exe.ps1` / `build_exe.bat` → `dist/NetPulse.exe`），
  或 Actions 构建失败时人工兜底。打包完清掉 `build/` 工作区。
- ⚠️ **build_exe.ps1 必须带 `--specpath build`**（2026-11-12 起已加）：脚本入口构建
  会让 PyInstaller 按 `--name` 重写 spec，Windows 大小写不敏感 → `netpulse.spec`
  直接覆盖仓库 `NetPulse.spec`，**x86 发版分支被静默回退**（实测踩过）。若 `git status`
  见 `NetPulse.spec` 出现 M 且丢失 `IS_X86`/`NETPULSE_ARCH` 逻辑，即被本地构建覆盖，
  `git checkout -- NetPulse.spec` 还原即可。注意 `--specpath` 还会改变 `--add-data`
  相对路径的解析基准（以 spec 目录为准）——脚本里的 speedtest 已改绝对路径 +
  `--add-data=` 单 token 形式，改回相对路径会复现 "Unable to find build\speedtest\..."。
- ⚠️ **本地 exe 与线上 exe 字节数不同，不要互相核对**。构建环境不同（Python 小版本、
  PyInstaller 版本、是否内嵌 Ookla exe）→ 同一份代码两次构建可差几十万字节。
  实测 v1.15.1：本地 19,229,389 B vs Actions 19,487,819 B。
  **Release 正文里的 SHA256 只对应 Actions 那份产物**，拿本地 exe 去校验必然对不上。
- 发完确认：`https://github.com/silentcrow09/netpulse/actions` 看 build job 是否绿；
  `https://github.com/silentcrow09/netpulse/releases` 看 Release 与 6 个资源是否齐。
- **tag 发布后不可改**。Actions 失败可在 Actions 页面「Re-run failed jobs」重跑同一个
  tag；彻底失败才追加版本号（如 v1.15.2）重发。
- Release 正文里 `[CHANGELOG.md](./CHANGELOG.md)` 的相对链接，GitHub 会自动重写成
  `/{owner}/{repo}/blob/{tag}/CHANGELOG.md`，可用（已实测 v1.15.1 渲染结果）。

## 隐私开关与环境变量 (v1.15.2 起)

项目对外**有第三方查询**（公网 IP / 出口位置 / LAN 厂商补查），每个都有开关：

| 变量 | 作用 | 覆盖的调用点 |
|---|---|---|
| `NP_OFFLINE=1` | 完全关闭公网 IP / IPv6 / 地理 / ASN 查询 | `get_public_ip` / `get_public_ipv6` / `get_ip_geo` / egress 模块自带的 IP 服务池 —— **四个入口都要各自判**，只在 `run_diagnostics` 层判断会漏掉 nattype 与 egress |
| `NP_NO_ONLINE_OUI=1` | 关闭 LAN 厂商在线补查（不把 MAC 发给第三方） | `_oui_vendor_online` |

- 两个开关**默认都不设置**（行为与以前一致）；`NETWORK_CONFIG["offline"]` / `_OUI_ONLINE_ENABLED`
  是**模块级常量**（环境变量在 import 时读一次），测试里要 mock 常量而不是改环境变量。
- `_env_flag(name)` 统一判定：值非空且不为 `0/false/no/off` 即为真。
- **披露必须从常量生成**（AGENTS.md 既有硬规则）：第三方服务清单是
  `PUBLIC_IP_SERVICES` / `_IPV6_SERVICES` / `_EGRESS_IP_SERVICES` / `IP_GEO_SERVICE` /
  `OUI_ONLINE_SERVICE`，披露文案里的域名一律用 `_public_ip_service_domains()` 取，
  **不要在文案里另写一份域名**（改了一处漏一处 = 新的文案漂移）。
- geo 查询**必须走 HTTPS**：旧版用明文 HTTP 的 ip-api.com，把公网 IP 躺在 URL path 里，
  路径上任何一跳都能读到。ip-api 免费版不支持 HTTPS（实测 403），已换 ipwho.is
  （`?lang=zh-CN` 中文返回，字段与旧服务对齐）。

## 抓包授权标记 (v1.15.2)

`.capture_ack` 写 `{"ts": ISO时间, "fp": 白名单指纹}`，判读时校验三件事：
时间戳可解析 / 未超 `CAPTURE_ACK_VALID_DAYS`（30 天）/ 白名单指纹仍一致
（指纹 = `CAPTURE_WEB_PORTS` + `CAPTURE_PAYLOAD_PORTS` + `CAPTURE_PAYLOAD_KEEP` +
`CAPTURE_FIRST_PKTS` + `CAPTURE_RETENTION_DAYS` + `CAPTURE_MAX_FILES` 的哈希）。
任一不满足 → 重新征求授权。**旧格式（只有一行时间戳）判无效** —— 否则老用户永远
不会被新白名单约束。读文件失败（权限/只读目录）保持「不拦路」语义。

## 异常上报 (v1.17.0)

程序自身的问题（崩溃 / 模块异常 / 后台线程静默死亡）自动上报到统一日志服务器。

- **端点**：`POST https://router.silentcrow.top:9800/v1/logs`，`X-Token` 鉴权。
  端点/token 内置在 exe 里，环境变量 `NETPULSE_LOG_URL` / `NETPULSE_LOG_TOKEN` 覆盖。
- **TLS（v1.18.0 起走系统信任链）**：服务端证书由 **Let's Encrypt 公用 CA** 签发
  （CN=router.silentcrow.top，Issuer=CN=YE1 O=Let's Encrypt，链到 ISRG Root X1，
  有效期 90 天）。客户端**只做 `ssl.create_default_context()`**，不内置任何证书。
  - **绝不 pin Let's Encrypt 证书** —— LE 证书 90 天轮换，内置进 exe 等于给所有
    客户端埋 90 天后的定时炸弹（换证后全部客户端证书校验失败，上报静默失效）。
    `tests/test_log_report.py` 有断言守着（源码里不得出现 PEM 块）。
  - 需要固定信任某张证书时，pin 的必须是**长期有效的自签 CA**
    （`BasicConstraints CA=True` + SAN 含访问域名），且服务端换证要同步更新客户端。
  - **校验永不关闭**：`check_hostname` 与 `CERT_REQUIRED` 必须保持开启。
    `CERT_NONE` = 「加密但不认证」，中间人可读全部栈信息。
- **自检（v1.18.0）**：`--log-report check` / 菜单 `[C]` → `T`。
  依次输出端点 / 开关 / TLS 版本 / 证书签发者 / 有效期，并实发一条测试日志。
  **通过退出码 0 / 未通过退出码 6**（6 是新码，与既有 0~5 不冲突）。
  **为什么必须有**：证书校验失败、根证书库陈旧（Win7 等停止更新根证书的机器）、
  企业代理 MITM 重签证书 —— 三种情况都让上报**静默失效**，厂商收不到任何东西
  却以为「客户机器没崩」。自检把「不知道」变成「明确结论」。
  开关关闭时**跳过实发**（不违背用户的关闭意图），但仍输出链路状态。
- **负载只用协议约定的字段**：`app` / `type` / `message` / `stack` / `ts` / `os`。
  **不要自造字段** —— 服务端按白名单解析，多余字段会被忽略。
  `type` 只能是 `critical|error|warn|info|debug`；
  `message` **不能为空**（服务端 400）；`ts` 必须是 RFC3339（服务端 400）。
- **`ts` 必须客户端带**（`datetime.now().astimezone().isoformat(timespec="milliseconds")`）：
  崩溃发生时刻 ≠ 服务端接收时刻（离线/丢弃/重试都会拉长间隔）。
- **`os` 用系统版本串**，**不含 hostname**（会带出客户机名）。
- **上下文编码进 `message`**（协议无独立 metadata 字段）：
  `v{版本} [{作用域}] {异常类型}: {细节}`，作用域如 `模块:dns` / `线程:monitor-probe` / `崩溃`。
- **单条提交，不要用数组批量**：实测批量是「全有或全无」—— 一条不合法整批 400，
  **所有条目都不入库**。
- **上报范围只限软件自身问题**。**绝不**上报客户网络诊断数据（丢包率、延迟、
  诊断结论、公网 IP、MAC、SSID、客户名）。
- **限流在客户端**：指纹去重（3 次/指纹/**按版本计**）+ 单轮预算（5 条/轮）
  + 本地日志限频（进程内）。盯障模式 24h 循环里同一处失败会重复上万次，
  不限频就把 `netpulse_error.log` 撑爆。
- **脱敏**（`_log_sanitize_text`）：用户目录 → `<user>`、机器名 → `<host>`、
  公网 IP / MAC 走既有值级打码、SSID 正则 → `***`（尽力而为）。
  内网 IP **保留**（定位现场问题必需）。
- **开关**：默认开 + 首次弹窗告知 + 菜单 `[C]` + `--log-report on|off` +
  `NETPULSE_LOG_REPORT=0`。配置 `%LOCALAPPDATA%\NetPulse\log_report.json`。
  菜单 `[C]` 面板是三选一：`[Y]` 开启 / `[N]` 关闭 / `[T]` 运行自检。
- **绝不影响主流程**：任何失败都只写本地日志（`reports/netpulse_error.log`），
  **退出码不变**（崩溃仍是 3）。
- **只有打包 exe 才自动上报（v1.18.2）**：非打包运行（`sys.frozen` 不存在 = 开发机 /
  回归测试）默认**不推线上**，只写本地日志；放行开关 `NETPULSE_LOG_ALLOW_SOURCE=1`。
  **为什么**：2026-11-03 自家回归测试 `test_v1100_full_all.py` 故意抛的
  `RuntimeError("boom")` 被真推到线上日志服务器（id 14/15），厂商通道被污染，
  还带着本机目录结构。**跑测试套件前不必手动关开关 —— 源码运行本就不上报。**
  `--log-report check` 自检是用户显式发起的，走另一条路，**不受此限制**。

### 异常捕捉的硬规则

- **捕获异常必须留住 traceback**。`except Exception as e: ... {"error": str(e)}`
  这种写法把异常类型与栈全丢了 —— 报告层分不清 `TimeoutError` 还是
  `PermissionError`，上报更是无从谈起。捕获点立刻 `traceback.format_exc()`。
- **模块结果里只留元数据不留栈**：`res["_exc"] = {type, message, scope}`。
  `error` 键的值**逐字不变**（报告文案零变化、健康分口径不变）；
  栈只在推送那一刻用，不进 `LAST_RUN`、不进客户交付物。
  `tech.raw_results` 是自由对象（schema 允许），加键不破坏 JSON Schema 校验。
- **后台线程不许 `except Exception: pass`**。这类「静默死亡」在客户机上表现为
  「没报错但也没结果」—— 报告呈现「0 丢包」「重传率 0」之类的假象。
  走 `_emit_thread_failure(exc, scope, detail=...)`。
- 新增异常处理点时，同步问一句：**这个异常消失后，谁会知道？**

## 验证

```bash
for f in tests/test_*.py; do python "$f"; done
#   单元/回归套件 (v1.24.0: 62 文件): diagnosis/诊断矩阵/丢包口径/
#   XSS 转义 (含测速报告族 href 属性注入回归)/抓包离线分析/pcap 分析与取证/
#   **抓包生产管线端到端 (v1.14.14 新增, 最重要的一条)**/控制台编码兜底 (v1.14.14)/
#   **JSON Schema ↔ 导出一致性 (v1.14.14 新增)**/probes/redaction/场景菜单/
#   盯障统计/scapy 懒加载 (v1.9.7 PR-2)/自提权重启/管理员修复命令一键执行/
#   全量口径与 tcpcc 多目标轮转 (v1.10.0)/自动检查更新 (v1.12.0)/
#   现场检测模式 (v1.13.0)/一页版问题区回退 (v1.13.1)/现场模式自动 PDF (v1.14.0)/
#   **异常上报 (v1.17.0 新增: 协议/脱敏/限流/探针保栈/端到端)**/
#   **诊断中途取消/续跑 (v1.24.0 新增: 取消闸三处 + 续跑点 + 部分报告 + 页面分支
#   + 「全测完的轮次」不写续跑点)**/
#   **报告渲染 golden 基线 (v1.25.0 新增: customer/brief/brief_v2 逐字节锁)**/
#   **报告投影口径一致性 (v1.25.0 新增: 屏幕版与导出同源、投影不含 raw 载荷、
#   盯障落盘 JSON 回放投影)**/
#   v1.14.14 已删 tests/test_parsers.py: 那 29 个用例测的 4 个解析器
#   (parse_ipconfig / parse_route_print / parse_arp_a / parse_netsh_wlan_interfaces)
#   **生产代码一次都没调用** —— ARPAnalyzer/RouteAnalyzer/WifiAnalyzer 都是各自
#   内联解析。测试绿着但测的是不运行的代码, 属假覆盖, 已连同解析器一并删除。
#   注意: 壳环境 `python` 可能指向未装 scapy 的解释器; 且 `test_pcap_capture.py`
#   的 TestPcapRingBuffer 2 个用例需要本机装有 Npcap (无 Npcap 时 scapy 解析不出
#   \Device\NPF_Loopback → ValueError), 这是环境依赖不是代码缺陷。
# 抓包取证 (v1.14.14 改了长度口径): 剥载荷时**不再改写 IP/UDP 长度字段**,
# 改为保留原始总长 + 给包挂 .wirelen, 落盘写出 caplen < wirelen 的标准 snaplen
# 截断记录 (等价 tcpdump -s)。Wireshark 读作"线上更长、被截断", 既不误报
# ACKed lost segment, 又保住段长供离线分析器还原。旧文件用 _migrate_pcap.py 修。
```

> ⚠️ `_smoke_report.py` 不在版本库里（被 gitignore），新克隆者跑不了上面那条
> 262 项断言命令。v1.14.14 已从本文移除该引用；如需恢复请把它纳入版本控制。

`tests/fixtures/windows/` 为**脱敏** fixture（MAC 用 02/06 本地管理前缀、IPv6 用
RFC 3849 文档前缀、假 hostname/GUID）；真实抓包或含隐私的本地 fixture 放
`tests/fixtures/private/`（gitignore）。新判定口径改动必须带回归测试
（参考 `test_report_issues.py` / `test_diagnosis_matrix.py` / `test_html_escape.py`）。

产物 `reports/_verify_latest.html` 用于人工核对（`reports/` 已 gitignore）。

## 盯障模式 (v1.5.2)

- **抖动窗口** `_detect_jitter_segments`（v1.5.3 重写判据）：60s 宽**真滑动窗口**（起点锚定丢包时刻，无固定网格的相位漏检；bisect 计数，24h 盯障汇总毫秒级），窗口内丢包 ≥3 次**或**丢包率 ≥10%（需丢包 ≥2 次且窗口样本 ≥10 个，防单次丢包/稀疏窗口误报）→ `jitter_burst` 事件；事件 detail 按段实际跨度描述（合并段可超 60s，不硬编码窗口宽度）
- 事件定位：网关段 `internal`；外网段按段窗口内网关状态分 `both_down`（网关同时丢包 ≥2 次）/ `carrier` / `unknown`；与本**流** `outage` 段重叠不重复报（跨流是独立证据，不互相吞段）
- 结论矩阵：`jitter_burst` 优先级高于 `latency_spike`，verdict=`degraded`
- 阈值常量在 `MonitorSession`：`JITTER_WINDOW_S=60 / JITTER_STEP_S=10（触发窗口合并间隔）/ MIN_JITTER_LOSS=3 / MIN_JITTER_PCT=10.0 / MIN_JITTER_SAMPLES=10`
- **网卡错误采样 (v1.11.0)**：`_nic_err_snapshot()` 30s 采
  Get-NetAdapterStatistics 收发错误/丢弃（开机累计，`_nic_quality()` 差分）。
  判据：会话错误增量 ≥ `NIC_ERR_BURST_MIN_DELTA=20` 出 `nic_error_burst`
  事件（错误集中区间另需单区间 ≥ `NIC_ERR_BURST_WINDOW_MIN=10`），与丢包
  症状同现 → 结论追加链路层根因 + 强制百兆一键命令（建议格式
  `powershell ... (管理员)`，提取器 `_extract_admin_fix_commands` 已支持
  netsh/powershell 双前缀，返回 `[(kind, cmd)]`）。相邻采样计数下降 =
  回绕/重置，本会话不判。CRC 错帧在驱动层被丢弃，**抓包看不到这一层**，
  NIC 计数器是唯一链路层硬证据

## scapy 懒加载契约 (v1.9.7 PR-2)

- 顶层 `import scapy` 已移除：模块级只有占位符（`Ether/TCP/conf/... = None`），
  实际导入走 `_load_scapy()`（main() 开 daemon 线程预加载）
- **任何直接引用 scapy 裸名的函数，入口必须先 `_ensure_scapy()`**，否则拿到
  占位符 None；`SCAPY_AVAILABLE` 判定也要放在 `_ensure_scapy()` 之后
- 测试里 mock `netpulse.conf` / `netpulse.get_if_list` 前必须先 `N._ensure_scapy()`
  （否则函数入口触发的 `_load_scapy()` 会把真实对象写回 globals 覆盖 mock，
  参考 `tests/test_pcap_capture.py` 头部注释）

## 其它

- **发版清单 (v1.12.0 起)**：版本号**三处同步**——`netpulse.py` 的
  `APP_VERSION` + 仓库根 `version.json`（jsDelivr 回落源读它，漏更会让
  国内用户永远检查不到新版本）+ README 头部；然后 tag + 双 remote 推送
  （**推 tag 到 `github` remote 会自动触发 Actions 出 Release**，见
  「发版流程（GitHub Actions 自动出包）」节）
- **发版前可先验证（v1.29.6）**：workflow 有 `workflow_dispatch` → 手动触发
  只跑构建与校验、**不发 Release**（发布步骤带
  `if: startsWith(github.ref, 'refs/tags/')`）。**Linux 产物形态变更较大时，
  先手动触发跑绿，再打 tag** —— 避免「首次跑红 = tag 已发布」而要追加版本号重发。
- **自动检查更新 (v1.12.0)**：`_start_update_check()` 在 main() 参数解析
  后开 daemon 线程（**不阻塞启动**，失败静默）；双源
  `UPDATE_CHECK_API`(GitHub Releases) → `UPDATE_CHECK_FALLBACK`(jsDelivr
  version.json)；24h 频控缓存 `%LOCALAPPDATA%\NetPulse\update_check.json`，
  **主源成功或回落源报新版才写**（v1.14.2：jsDelivr @master 快照实测可滞后数周，
  回落源的“无新版”答案不写缓存，否则陈旧答案锁死提示一整天）；提示行走 `UPDATE_DL_PROXY`(gh-proxy.com) 加速前缀。菜单渲染
  经 `_update_notice_line()` 读 `_UPDATE_STATE`（锁保护）；`--json`/CLI
  单次运行不显示提示；测试改这几个函数时全部 mock 网络，不许真实联网。
  **v1.14.6**：启动路径改 `force=True` 每次启动真检查（24h 频控曾让检查
  “看起来没生效”，频控机制仅保留给 `force=False` 调用方）；
  `NP_UPDATE_DEBUG=1` 时 worker 向 stderr 打印源/耗时/结论
  （默认零输出，不污染 stdout/--json），排查“更新检测是否生效”用。
  **v1.14.8**：检查仅交互终端启动（`sys.stdout.isatty()`，CLI/--json 不再
  启动检查线程）；菜单首帧前 `_prime_update_state_from_cache()` 预填
  缓存 + `join(2.0)` 等首次检查结果（否则线程总输给首帧渲染，
  新版提示“永远下一屏才出现”）
- 打包（**仅本地自测用**）：`build_exe.bat` 或 `build_exe.ps1` → `dist/NetPulse.exe`
  （64 位默认；`-Arch x86` 出 32 位 `NetPulse_x86.exe`，需另装 32 位 Python，
  Ookla exe 不随包）。改了 `netpulse.py` 后本地 exe 会落后于代码，自测前要重打；
  **正式发布的 exe 由 GitHub Actions 自动构建，不需要本地打包上传**，
  见「发版流程（GitHub Actions 自动出包）」节
- 根目录 `nul` 是 Windows 保留设备名误产生的 54B 垃圾文件，
  常规删除方式（`rm` / PowerShell / Python）都会被解析成设备路径而失败，已在 `.gitignore` 忽略
- `_smoke_report.py`、`reports/`、`.codefree/`、`speedtest/` 均已 gitignore
