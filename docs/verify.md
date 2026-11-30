# 环回测速判读口径修正（v1.26.5）· 验收要求

> 唯一依据：`docs/spec.md`。本文件只规定「验什么、怎样判定」，不规定「怎么实现」。

## 场景级验收（端到端）

### S1 · 未压满：五处文案分家
- 前提：环回结果 `mbps=58.3 / negotiated_mbps=1000 / offered_mbps=120 /
  return_ratio=0.98 / saturated=False / load_limited=True / is_wireless=False /
  at_ceiling=False`（Simon 那次的形态）
- 期望结果：
  1. 模块结论、关键指标、章节注释、章节结论、一页版摘要五处均出现「未压满链路」；
  2. 五处均不出现「已达本工具测量上限」；
  3. 关键指标与章节注释写明「只施加 120 Mbps」；
  4. 章节结论仍写「不与使用侧对照」，不出现断言句「瓶颈在接入段或终端侧」、
     不出现「优先查网线」。
- 判定：1–4 全部满足 → 通过
- 证明方式：机械检查（单元测试断言）

### S2 · 达上限与无线：文案不变
- 前提：`at_ceiling=True, mbps=850`；另测 `is_wireless=True, mbps=0.8`
- 期望结果：前者五处仍为「已达本工具测量上限」，且不出现「未压满链路」；
  后者五处仍为无线文案，不出现「未压满链路」「已达本工具测量上限」。
- 判定：全部满足 → 通过
- 证明方式：机械检查

### S3 · 与协商速率相符：不加不可判读标注
- 前提：`mbps=94 / negotiated_mbps=100 / offered_mbps=120 / return_ratio=0.95 /
  load_limited=True`（百兆链路跑满）
- 期望结果：五处不出现「未压满链路」「已达本工具测量上限」；关键指标含
  「实测/协商 94%」且级别为 ok；章节注释写「实测已达网卡协商速率的 94%」；
  章节结论不出现「不与使用侧对照」。
- 判定：全部满足 → 通过
- 证明方式：机械检查

### S4 · 状态与计分
- 前提：经 `_run_module_with_timeout("loopback")` 走真实装配路径（探针内部以桩替换）
- 期望结果：
  1. 已确认瓶颈（五条件成立）→ 状态「警告」；
  2. 未压满 → 状态「完成」，`_present_module` 给出 `badge_text == "未压满"`；
  3. 两种情况下 `_score_scope_counts` 都把 loopback 计入豁免、不计入扣分口径；
  4. 达上限 → 状态「完成」，无 `badge_text`。
- 判定：1–4 全部满足 → 通过
- 证明方式：机械检查

### S5 · 未压满的提示项
- 期望结果：
  1. 未压满时探针 `issues` 含 `id == "loopback.not_saturated"`，severity 为 INFO，
     不含 `loopback.link_bottleneck`；
  2. 经 `_issues_loopback` 转换后 severity 为「信息」，`action` 含「重测」；
  3. 该条目进入 `_todo_issues_data(...)["all_issues"]`，`need_cnt` 不因它增加；
  4. 达上限、无线、与协商速率相符三种情况不产出该条目。
- 判定：全部满足 → 通过
- 证明方式：机械检查

### S6 · 归因
- 前提：已确认瓶颈，分别令网卡计数差分为 a) 全 0；b) `tx_discards=50`；
  c) `rx_errors=3`；d) `nic=None`
- 期望结果：
  1. a) `limiter == "beyond_nic"`，发现项建议第一条提到网关或交换机端口，
     关键指标「受限位置」为「本机网卡之后 (网关一侧)」，章节结论含「优先查网关」
     且不含「优先查网线」；
  2. b) `limiter == "local_tx"`，建议第一条指向本机网卡，章节结论含「优先查网线/网口」；
  3. c) `limiter == "local_rx"`，建议第一条为换网线；
  4. d) `limiter == "unknown"`，发现项仍产出且三条建议并列，
     「受限位置」写明未取到计数、无法区分；
  5. 四种情况下发现项标题相同，均含实测值、协商速率与百分比。
- 判定：1–5 全部满足 → 通过
- 证明方式：机械检查

### S7 · 补测
- 前提：`_loopback_measure` 以 `side_effect` 依次给出两轮结果
- 期望结果：
  1. 首轮未压满、次轮施加负载更高 → 采用次轮数据，`retried == True`，
     `first_offered_mbps` 等于首轮值；
  2. 首轮未压满、次轮施加负载更低 → 保留首轮数据，`retried == True`；
  3. 首轮未压满、次轮失败 → 保留首轮数据，不报错；
  4. 首轮已可判读 → 只测一轮，`retried == False`；
  5. 无线接入 → 不补测；
  6. 首轮结束时已用时长 ≥ 0.45 × 模块超时 → 不补测；
  7. 首轮已达工具上限（实测 ≥ 800 Mbps）→ 不补测。
- 判定：1–6 全部满足 → 通过
- 证明方式：机械检查

### S8 · 网卡计数读取
- 期望结果：
  1. `_loopback_nic_stats` 从 JSON 中取 `OutboundDiscardedPackets` /
     `OutboundPacketErrors` / `ReceivedDiscardedPackets` / `ReceivedPacketErrors`；
  2. 两次调用的命令不进 `run_cmd` 缓存（连续两次差分可非零）；
  3. 输出为空、非 JSON、`if_index` 非法时返回 `None`，不抛异常。
- 判定：全部满足 → 通过
- 证明方式：机械检查 + 本机实跑一次（差分与 `Get-NetAdapterStatistics` 手算一致）

### S9 · 超时
- 期望结果：`duration=5` 时 `_module_timeout("loopback") == 60`；`duration=30` 时为 135。
- 判定：满足 → 通过
- 证明方式：机械检查

### S10 · 回归
- 期望结果：
  1. `tests/test_report_golden.py` 通过：customer / brief / brief_v2 三份基线
     逐字节不变；`monitor_report.html` 只允许版本号一行变化（v1.26.4 → v1.26.5，
     版本同步的预期变化，`--bless` 后逐行审 diff）；
  2. `tests/test_v1263_report_layout.py` 通过（HTML 嵌套不变）；
  3. `tests/test_schema_export_consistency.py` 通过；
  4. `tests/test_html_escape.py` 通过；
  5. 全量 `tests/test_*.py` 通过数不少于改动前，失败数为 0（改动前基线：
  68 个文件、1276 例通过；改动后 1305 例，差值 +29 与新增用例数一致。
  注：`tests/test_v1260_scene_merge.py` 不自带 sys.path 注入，单文件直跑需带
  `PYTHONPATH=<仓库根>` 才能导入；基线与改动后用同一方式跑）；
  6. `py tests/_a4_pagecheck.py cur` 各场景页数与改动前一致。
- 判定：全部满足 → 通过
- 证明方式：机械检查

### S11 · 实机核对
- 期望结果：本机（千兆有线）CLI 实跑 `loopback` 一次，输出满足：
  1. 结论句、关键指标、章节结论与判读类别一致（S1–S3 之一）；
  2. `nic` 差分可读，`limiter` 有值；
  3. 模块在超时内完成。
- 判定：1–3 满足 → 通过
- 证明方式：实跑输出人工核对
