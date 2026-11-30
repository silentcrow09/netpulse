# 判读口径横向修正（v1.26.6）· 需求规格

> 本文件是**需求的唯一来源**。验收标准见 `docs/verify.md`。
> 上一轮（环回测速判读口径修正 v1.26.5）的 spec/verify 见 git 历史（commit 1377a25 / 87a254f）。
> 审计证据与全量缺陷清单见 `docs/judgement-audit-2026-11-30.md`。

## 目的

除环回测速外，其余模块存在 19 条会直接误导现场装维的判读口径缺陷（绿徽章配异常级待办、
工具失败被写成链路结论、全局最差值被用来描述当前对象、同一判据多套阈值并存）。
本轮把**第 1 批 12 条 + 第 2 批 9 条**修掉，使每张模块卡的徽章、结论、发现项、待办、
退出码五层互相自洽。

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

## 范围 · 不在本轮

- 第 3 批（呈现层，约 32 条）与第 4 批（结构性重构）。
- 补审新增项（`docs/judgement-audit-2026-11-30.md` 追加章节后并入）。
- 环回测速本身（已在 v1.26.5 完成）。

## 约束

- 不新增 `LAST_RUN` 全局依赖。
- 状态与配色仍以 `STATUS_KEY` / `STATUS_COLORS` 为唯一来源。
- HTML 文本节点走 `_html_esc`，属性值走 `_html_attr`。
- 豁免名单不变（`iperf3` / `ipv6` / `proxy` / `nattype` / `loopback`），豁免模块仍不扣分，
  但发现项照常进待办清单。
- 每个改动配一条回归用例；既有断言若与新口径冲突，按新口径改断言并在提交信息里说明。
- 报告改版后跑 `tests/test_report_golden.py`（红则审 diff，不得直接 bless）。
