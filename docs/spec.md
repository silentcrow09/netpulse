# 判读口径横向修正（v1.26.6）· 需求规格

> 本文件是**需求的唯一来源**。验收标准见 `docs/verify.md`。
> 上一轮（环回测速判读口径修正 v1.26.5）的 spec/verify 见 git 历史（commit 1377a25 / 87a254f）。
> 审计证据与全量缺陷清单见 `docs/judgement-audit-2026-11-30.md`。

## 目的

除环回测速外，其余模块存在 19 条会直接误导现场装维的判读口径缺陷（绿徽章配异常级待办、
工具失败被写成链路结论、全局最差值被用来描述当前对象、同一判据多套阈值并存）。
补审剩余 11 个模块后又新增 28 条同类缺陷。
本轮共修 **49 条**（第 1 批 12 条 + 第 2 批 9 条 + 第 3 批 28 条），
使每张模块卡的徽章、结论、发现项、待办、退出码五层互相自洽。

**怎样看到生效**：

- 终端：`py netpulse.py <模块> --cli` → 模块结论行、诊断汇总行、退出码按 §2 的口径变化；
- GUI：报告页「模块明细」该行圆点颜色、徽章、结论句同上；
- 单测：`py -3.13 tests/test_v1190_loopback.py`（回归）+ 各模块新增用例全部通过；
- 全量：`py -3.13 -m unittest discover -s tests` 全部通过。

## 通用口径约定（本轮新增，写代码前定死）

| 约定 | 内容 | 依据 |
|---|---|---|
| C1 状态与发现项同源 | 探针的 `results["issues"]` 是状态判定的唯一输入；问题必须进 `issues`，不得只写 `errors` | AGENTS.md 第 10 条 |
| C2 报告层消费探针 issue | `_issues_*` 必须读 `res["issues"]`，不得另写一套判据 | AGENTS.md 第 10 条 |
| C3 工具产物 ≠ 链路结论 | 工具失败/受限只能写「未取到有效测量」，不得写「下载 0 Mbps 接近不可用」这类链路结论 | AGENTS.md 第 11 条 |
| C4 判据与对象对齐 | 状态判定只能用在被描述对象上；全局/环境量纲的结论降为参考信息 | AGENTS.md 第 12 条 |
| C5 权威字段优先 | `Get-NetAdapter.MediaType`、`.Virtual`、`Get-NetIPAddress` 优先于字符串匹配与关键字表 | AGENTS.md 第 13 条 |
| C6 判据单一来源 | 同一判据只留一处定义；文案里的阈值必须等于触发阈值 | AGENTS.md 第 14 条 |
| C7 严重度语言分层 | 状态判定路径用英文 `warning`/`critical`，报告渲染层用中文 `警告`/`异常`，不混用 | AGENTS.md 第 8 条 |

## 范围 · 第 1 批：事实性错误（12 条）

不修会给出错误事实。判据：装维看了会做出什么错误动作？

### M1 · linkspeed · `is_wifi` 改用 `media_type`

- 现状：`netpulse.py:6329-6330` 用 `description`/`name` 字符串猜；`media_type` 已取到未用。
- 要求：`is_wifi` 判定改为 `media_type` 含 `802.11`（`Get-NetAdapter.MediaType`）为准，
  字符串匹配仅作兜底；两者一致时结果不变。
- 期望：Intel AX211（`MediaType = Native 802.11`）被判 WiFi，档位走 WiFi 阈值
  （≥150 Mbps 为 ok），不再报「有线 · 协商到百兆」。

### M3 · dhcp · 抢答必须进 `issues` 并升状态

- 现状：`netpulse.py:5721-5724` 把抢答写进 `errors`；`determine_status` 只读 `issues`。
- 要求：抢答写入 `issues`（severity `warning`），状态随之升「警告」；不进 `errors`。
- 期望：模块卡结论不再是「正常」，待办清单出现该条目。

### M6 · lan · `_issues_lan` 必须读 `res["issues"]`

- 现状：`netpulse.py:19252-19273` 完全不读 `res["issues"]`（源码中 `res.get("issues")` 出现 0 次）。
- 要求：`_issues_lan` 消费探针产出的 `issues`，按其 severity 渲染；
  探针的「厂商未知」等**信息级事实**改为写 `disclosures`（不计问题），不升状态。
- 期望：橙徽章的模块卡能说清为什么橙；待办条目数与「问题模块数」口径一致。

### M7 · wifi · 干扰等级按客户端当前信道判定

- 现状：`netpulse.py:6597-6604` 取全域最差信道的 score。
- 要求：状态判定改用**客户端当前信道**的干扰分；环境最差信道降为参考信息
  （信息级，不升状态、不扣分）；结论句里的「干扰等级」与「建议信道」必须来自同一频段同一信道。
- 期望：客户端在干扰轻微的信道上，模块不报「严重干扰」，不升「异常」。

### M8 · egress · 排除 Persistent Routes 行

- 现状：`netpulse.py:9347` 要求 ≥4 列，把 `route print` 的 Persistent Routes 行当默认路由；
  该行 Interface 列字面是 `Default`，再被 VPN 关键字表命中 → **真网关被标成「假网关（无害）」**。
- 要求：默认路由解析与 `get_default_gateway`（`netpulse.py:4940`）统一为 ≥5 列；
  持久路由行不计入默认路由。
- 期望：本机真网关 `172.25.131.254` 出现在「真实默认路由」，不出现在「VPN 占位路由」。

### M9 · egress · 结论句按问题性质说话

- 现状：`netpulse.py:18690-18696` 对任何 warning/critical 恒输出「检测到多外网出口」。
- 要求：结论句按实际问题类型分别表述（多出口 / 网关故障 / 第一跳无响应），
  不把 ICMP 过滤说成多出口。

### M10 · egress · 补齐 issue type 的建议

- 现状：`netpulse.py:18727-18739` 只覆盖 3 个 issue type，其余 5 个回落默认建议。
- 要求：8 个 issue type 各自有对应建议文案，与探针自己写的 `impact` 不冲突。

### B1 · speedtest · 产出 `issues` 与 `assessment`

- 现状：`netpulse.py:7087-7108` 的 results 无 `issues`、无 `assessment` → 状态恒「完成」。
- 要求：`SpeedTester.detect()` 按实测结果产出 `issues`（英文 severity）与 `assessment`；
  状态由 `determine_status` 得出，与报告层一致。
- 期望：下载速率不达标时徽章不再是绿色「完成」，健康分与退出码随之变化。

### B2 · speedtest · 工具失败不写成链路结论

- 现状：`netpulse.py:19194-19199` 在 HTTP 源全失败（`download_mbps = 0.0`）时判「接近不可用」，
  同卡 Ookla 成功时结论行显示 300 Mbps，两个数并存。
- 要求：区分「工具未取到测量」与「测得低速」；前者写「未取到有效测量（工具失败）」并
  不产出速率类结论项，指标显示「—」；后者照常按阈值判。

### B3 · bufferbloat · 负载下全丢包不得判优秀

- 现状：`netpulse.py:10282-10283` 只取 `loaded_ping["avg_ms"]`，不看 `loss_pct`；
  全丢包时 `avg_ms = 0` → bloat 为负 → 判「A (优秀, 无 Bufferbloat)」。
- 要求：负载期丢包 ≥ 阈值（沿用既有丢包判据）时判为**负载下不可用**，升状态并产出发现项，
  不进入「优秀」分支。

### B4 · bufferbloat · issues 改为 dict 带 severity

- 现状：`netpulse.py:10308-10314` 的 issues 是裸字符串 → `determine_status`（`16440`）一律按「警告」处理。
- 要求：issues 改为 `{"severity": ..., "text"/"message": ...}` 形式，severity 与探针自述一致，
  使状态、扣分、徽章、报告层、根因五层同源。

### B7 · iperf3 · 产出 `issues` 与 `assessment`

- 现状：`netpulse.py:8582-8604` 的 results 无 issues/assessment → 状态恒「完成」。
- 要求：同 B1。单向失败（下载成功上传失败）时状态如实反映。

## 范围 · 第 2 批：口径分裂（9 条）

同一判据多处并存，改一处不会跟。

### M2 · linkspeed · 档位阈值与 issue 阈值同源

- 现状：issue 阈值用 `LINKSPEED_*_WARN`（`6420`/`6428`），档位 level 用 `LINKSPEED_*_OK`
  （`18283`/`18307`）—— 中间区间（有线 100~1000 / WiFi 54~150）不产 issue，徽章却绿。
- 要求：档位判 warn 的同一条件下探针必须产 issue（severity `warning`），徽章、待办、扣分随之。
- 期望：千兆端口协商到百兆时，徽章为「警告」并进待办清单。

### M4 · dhcp · `scapy+fallback` 降级必须提示

- 现状：`netpulse.py:5713` 的 method 三值（`scapy` / `scapy+fallback` / `ipconfig`），
  报告层 `18578` 只认 `"ipconfig" in method`，漏掉 `scapy+fallback`。
- 要求：三种 method 的完整度差异如实呈现；`scapy+fallback`（完整检测未获响应）要提示，
  不写「正常」。

### M5 · dhcp · 建议文案按实际场景

- 现状：`netpulse.py:18605-18608` 对所有 `errors` 一律给「安装 scapy + Npcap 启用完整检测」，
  而抢答正是靠 scapy 检出的。
- 要求：建议按 error 内容匹配；已装 scapy 时不再建议装。

### B5 · bufferbloat · bloat 边界统一

- 现状：探针 `>30` 不记 issue（`10313`）、报告层 `>=30` 记警告（`18203`）、根因 `>=30` 触发（`1927`）。
- 要求：三处取同一阈值同一比较符，边界值行为一致。

### B6 · iperf3 · UDP 模式不判吞吐

- 现状：`netpulse.py:8502` UDP 固定 `-b 1M` 发包，`19228` 的吞吐判据在 UDP 下仍生效。
- 要求：吞吐类判据仅在 TCP 模式生效；UDP 模式改判丢包/抖动。

### B8 · gateway · 抖动文案阈值正确

- 现状：`netpulse.py:1160-1175` 的 `jitter >= 50` 分支文案写「超过阈值 20ms」。
- 要求：文案里的阈值等于实际触发阈值；废弃实现 `GatewayTester`（`5826`/`5833`）同步修正或删除。

### B9 · tcpcc · 同一问题只报一个并发级别

- 现状：探针 issue（`12981-12994`）升序遍历取到最低级就 `break`，结论（`19416-19425`）取最高级。
- 要求：两侧取同一级别。

### X1 · 三模块 · 虚拟口判定收敛为单一来源

- 现状：`_VPN_INTERFACE_KEYWORDS`（`619`）、`_VIRTUAL_IFACE_KEYWORDS`（`10357`）、
  `LINKSPEED_VIRTUAL_KEYWORDS`（`18231`）三份互不相同；权威的 `Get-NetAdapter.Virtual` 已在 `5473` 取到。
- 要求：收敛为一份判定函数，优先用 `Get-NetAdapter.Virtual`，关键字表只作兜底。

### X2 · 全仓 · `THRESHOLDS` 死配置处理

- 现状：`THRESHOLDS` 里 speedtest / bufferbloat / tcpcc / external 四份配置无任何代码读取，
  实际阈值散落硬编码。
- 要求：本轮涉及的模块，其阈值改由 `THRESHOLDS` 统一提供，报告层与探针读同一处；
  本轮不涉及的模块，其死配置从表中删除或标注。

## 范围 · 第 3 批：补审后新增（28 条）

补审剩余 11 个模块（dns / arp / route / mtu / proxy / nattype / tcpstats / port / web /
loop / tcp）后并入本轮。编号沿用两份审计报告的清单号（C 组 / D 组）。

### 测不出被写成「正常/结论正常」（本批核心）

### C-04 · dns · 系统 DNS 为空不判「正常」

- 现状：系统 DNS 解析为空（仅 IPv6 DNS 或文本格式不匹配）时 `cur_total = 0`，
  `assessment` 仍写「正常」，指标卡给出绿色「0.0 ms / 0/0」。
- 要求：没取到样本时 `assessment` 写「未取到…」，指标显示「—」，不产出速率类结论项。

### C-05 · dns · 无样本时平均值不是 0.0

- 现状：全部 DNS 服务器失败时 `avg_ms = 0.0`，并按 `avg_ms` 升序排在卡片首位，
  被读成「瞬间响应」。
- 要求：平均值取 `None`（显示「—」），失败服务器不参与排序首位。

### C-07 · dns · 「慢」的阈值取自 `THRESHOLDS`

- 要求：`dns.avg_time_ms` 的 warn/err 为唯一来源，徽章与指标卡同一处取值。

### C-08 · dns · 劫持建议不写死「改用 AliDNS」

- 要求：同一张卡里不得同时出现「改用 AliDNS」与「当前 DNS 最快, 无需更换」。

### C-01 · mtu · 测量失败独立成项，不套「分片风险」

- 现状：ICMP 被过滤导致的测量失败被输出成「存在分片风险」并给出改 MTU 的命令
  （方向反了，改 MTU 无效且可能弄坏本来正常的链路）。
- 要求：独立 issue type `mtu_measure_failed`，不套「分片风险」影响文案，不给改 MTU 命令；
  summary 与结论分开口径。

### C-02 · mtu · 取不到出口接口时不猜

- 现状：`_default_route_if_mtu()` 失败时回退取「全部接口 MTU 最大值」，
  把 `netsh` 命令打到错误网卡（如 9000 MTU 的 jumbo 隧道而非承载流量的以太网）。
- 要求：取不到出口接口就不给命令，宁可不给。

### C-16 · nattype · STUN 服务器失败 ≠ UDP 出网受阻

- 现状：所有 STUN 服务器无响应（含**域名解析失败**、服务下线）一律判
  「UDP 出网受阻」并升 critical，装维去改路由器 UDP 出口与本机防火墙。
- 要求：区分三种情形——
  ① 域名全部解析失败 → `stun_dns_fail`，不判 UDP 受阻，提示先查 DNS；
  ② 发出过查询但全部无响应 → `udp_blocked`，severity `warning`（排除 STUN 服务不可用），
  文案留「疑似」余地，不升 critical；
  ③ 正常判定不变。

### C-17 · nattype · 判不出 NAT 类型不涂绿

- 现状：只测到一台 STUN 服务器时 `assessment` 写「无法判定 NAT 类型」，
  徽章却是绿色「完成」，指标卡「映射行为 未知(单服务器)」也是绿色 —— 会被读成「NAT 没问题」。
- 要求：`nat_behavior` 用「未判定(单服务器)」，指标卡涂黄，状态升「警告」，
  发现项说明本轮未取得对照数据。

### C-09 / C-11 · arp / route · summary 只数真实问题

- 现状：`raw.summary` 把 info 级条目算成「N 个问题」，与客户视图的「正常」直接打架。
- 要求：summary 与报告层结论同口径（只数 warning/critical）。

### C-10 · arp · 建议按 issue 类型给

- 现状：无论什么发现项，一律给「检查是否存在 ARP 欺骗或网关 MAC 变更」；
  实际「未找到网关条目」最常见的原因是 ARP 缓存老化。
- 要求：按 issue 类型给对应建议。

### C-03 · route / egress · VPN 占位识别走 IP→接口别名映射

- 现状：`route print` 第 4 列是**接口本机 IP** 不是接口名，直接拿它匹配 VPN 关键字表
  → VPN 过滤永不命中 → 多默认路由被报成「路由配置错误」，可能让客户停 VPN。
- 要求：用 IP→接口别名映射（`_iface_alias_by_ip()`）拿到真实接口名再判定。

### C-12 · proxy · hosts 名单外域名不再跳过

- 现状：`KNOWN_DOMAINS` 只有 24 个域名，hosts 里劫持任何名单外域名都被跳过，
  卡片报绿色「干净」。
- 要求：名单外域名不再无条件跳过；给出判定口径，不把「查不到」写成「干净」。

### C-13 · proxy · 用权威 `Get-NetAdapter.Virtual`

- 现状：proxy 改用关键字表数虚拟网卡，漏报软件虚拟化网卡（本机 3 块 `Virtual=True` 只报 2 块）。
- 要求：用权威字段统计，与其它模块同源。

### C-14 · proxy · 补 443 对照 + 双失败归因

- 现状：只测 80 端口，80 被封即判「上游链路问题, 非代理本身」；卡片「代理可用性 不可用」
  与结论「非代理本身」打架。
- 要求：补 443 对照；两种协议都失败才归因上游，新增结论类别区分「仅 80 失败」。

### C-15 · proxy · 301/302/307/308 算「正常(重定向)」

- 现状：结论层只把 200 替换为「正常」，301 原样进客户结论，被读成错误码。
- 要求：3xx 重定向按「正常(重定向)」表述。

### D-1 · tcpstats · 采集失败不写「正常」

- 要求：两条采集路径都失败 → `assessment` 写「未取到 TCP 传输统计」，指标显示「—」，
  不产出重传率结论项。

### D-2 · tcpstats · 报告层消费探针 issues

- 现状：探针报出「TCP 错误段 37 个」「TCP 失败连接 12 次」，徽章升警告并扣 2 分，
  卡片与待办清单里却一条都没有（扣了分却让装维没东西可办）。
- 要求：`_issues_tcpstats` 消费探针 `issues`。

### D-3 · tcpstats · TCP 计数只在 TCP 段取

- 现状：`error_segments` 命中的是 IPv4 段的 `Received Header Errors`，
  `conn_failures` 命中的是 `Reassembly Failures` —— 都是 IP 层计数，
  真正的 TCP `Failed Connection Attempts` 被丢弃。
- 要求：按段切分，TCP 计数只取 TCP 段，IP 层计数单列 `ip_header_errors`。

### D-4 · tcpstats · 重传率阈值单一来源

- 现状：探针用 `> 1`/`> 5`，指标卡与列表用 `>= 1`/`>= 5`；`THRESHOLDS["tcpstats"]` 是死配置，
  技术附录却把它当权威「判定标准」展示。
- 要求：阈值取自 `THRESHOLDS`，边界一致。

### D-8 · tcp · 指标卡阈值与模块阈值同源

- 现状：指标卡硬编码 500/800，模块阈值 5000/10000，差 10 倍 → 绿色徽章配红色指标。
- 要求：指标卡取模块常量（`TCP_LIMIT_WARN` / `TCP_LIMIT_CRITICAL`）。

### D-9 · tcp · netstat 采集失败不当绿灯

- 要求：采集失败 → `collect_failed`，assessment 写「未取到 TCP 连接数据」，
  指标显示「—」而非「0 个」，发现项进报告。

### D-13 · port · 一个包都没发出去不当绿灯

- 现状：给了目标但 spec 全部解析失败 → `issues` 为空、徽章绿色「完成」、
  结论写「0/0 开放」—— 与「没给目标」（警告）处理不一致。
- 要求：产出 `port_no_valid_target` 发现项，状态升「警告」，结论不写「0/0 开放」，
  指标卡写明「未执行 (0 个有效目标)」。

### D-17 · loop · 无证据不写「未发现网络环路」

- 现状：ARP 表与网关 TTL 两条证据一条都没拿到时，仍输出「未发现网络环路」+ 绿色徽章
  —— 装维会据此认为环路已排除。
- 要求：记录本轮取得的证据；无证据时产出 `no_evidence` 发现项，
  结论写「未取得检测数据」，指标卡显示「未取得检测数据」。

### D-21 · web · 结论句与徽章一致

- 现状：TLS 握手慢 534ms → 徽章橙色警告，结论句却写「3/3 正常」—— 装维一眼跳过。
- 要求：结论句按发现项分类拼装（几个目标异常 / 几项指标偏慢），与徽章同源。

### D-22 · web · 4xx/5xx 不记作「正常」

- 现状：三个目标全 404 时 `ok_count = 3`，assessment「网页访问正常」，结论「3/3 正常」；
  状态码只出现在技术细节表。
- 要求：4xx/5xx 记为失败（`http_status_error`），参与正常数统计与状态判定；
  判 4xx/5xx 用**最后一跳**的状态码（`final_status`）。

### C-18 · 跨模块 · CLI 打印中文严重度，info 不再用黄色

- 现状：终端直接印探针的英文 severity（`[info]` / `[critical]`），且 info 也用黄色
  —— 黄色在终端里会被读成「警告」。
- 要求：严重度按 C7 分层打印中文（异常 / 警告 / 信息），info 用灰色。

## 范围 · 不在本轮

- 第 4 批（结构性重构）与审计报告里的 🟡 建议改进项、🔵 观察项。
- 环回测速本身（已在 v1.26.5 完成）。

## 约束

- 不新增 `LAST_RUN` 全局依赖。
- 状态与配色仍以 `STATUS_KEY` / `STATUS_COLORS` 为唯一来源。
- HTML 文本节点走 `_html_esc`，属性值走 `_html_attr`。
- 豁免名单不变（`iperf3` / `ipv6` / `proxy` / `nattype` / `loopback`），豁免模块仍不扣分，
  但发现项照常进待办清单。
- 每个改动配一条回归用例；既有断言若与新口径冲突，按新口径改断言并在提交信息里说明。
- 报告改版后跑 `tests/test_report_golden.py`（红则审 diff，不得直接 bless）。
