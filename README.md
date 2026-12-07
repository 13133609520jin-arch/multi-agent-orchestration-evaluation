# Multi-Agent Orchestration & Evaluation

**多智能体编排与评测：一个生产系统的失效模式与机制设计**

## English Summary

This repository documents hard-won lessons from running a production multi-agent system — one orchestrator delegating to multiple executing and reviewing agents, operating unattended over long periods. In production, single-model capability was rarely the bottleneck; the failures that actually hurt lived in the orchestration layer: stale write-backs overwriting current state, hand-offs that never took effect, "completed" reports with no verifiable artifact, read-only declarations that did not constrain anything at runtime, and supervision costs quietly eating the savings of parallel delegation. The repo contains (1) a full case report of these failure modes and the mechanisms built against them — unique dispatch IDs with generation checks, transactional dispatch (outbox pattern), delta hand-offs, layered memory budgets, fail-closed unattended execution, artifact-gated three-state acceptance, and per-dispatch cost accounting; (2) a formal error taxonomy for agent trajectories; (3) an evaluation protocol defining completion accuracy, error localization accuracy, step+type joint accuracy, error-type accuracy with a confusion matrix, false pass and false fail rates, and format compliance; (4) a small runnable evaluator with a synthetic demo dataset derived from real failure patterns; and (5) a reproducible experiment showing that a sub-agent's read-only *declaration* does not constrain it under a permissive parent session — only a tool allow-list does. The central claim: agent systems fail like distributed systems, so they must be engineered — and evaluated — like them: verify mechanisms, not declarations, and judge end-to-end business outcomes, not single outputs.

## 项目总览

这是一套真实在跑的多智能体（multi-agent）生产系统的运营复盘与评测资产。系统由一个主编排 agent 和多个执行、审查 agent 组成，长期无人值守运行。上线后的经验是：模型单点能力很少成为瓶颈，反复出问题的是编排层——状态一致性、交接、验证与成本。本仓库把这套系统的失效模式、机制设计与评测方法整理成可复用的文档与工具：

- 一份完整的案例报告（问题 → 方法 → 验证 → 判断）；
- 一套 agent 轨迹错误分类（7 类，全部来自真实失效模式）；
- 一份评测协议（三态验收 + 轨迹评测指标的形式化定义，含步＋类联合命中、类型混淆矩阵与假失败率）；
- 一个可运行的评测脚本、四个基线判定器与演示数据集（synthetic，源自真实失效模式构造，已脱敏），另附困难样本集；
- 一个可复现实验：子 agent 的「只读声明」在父会话放行模式下不生效，只有工具白名单有效（见 `experiments/readonly-breach/`）；
- 一个 100 余行的最小参考实现，把「验号—标记—三态验收」机制做成可运行的代码。

## 核心结论

1. **agent 系统不可靠，根源通常不在模型单点能力，而在编排层的状态、验证与成本**——过期回写、僵尸任务、假完成、成本失控，没有一个是换更强的模型能解决的。
2. **声明不可信，机制才可信**：「只读」「已完成」「已交接」「已启用」都必须替换成可核查的机制——验号、验代次、完成标记、工具白名单、人为故障注入。这一点有可复现实验支撑：子 agent 在定义里声明只读（`permissionMode: plan`），在父会话放行模式下照样写成了文件；只有工具白名单（能力层）真挡得住——实验脚本、两轮运行结果与分析见 [`experiments/readonly-breach/`](experiments/readonly-breach/readonly-experiment.md)。
3. **多 agent 买的是时间，不是质量**：并行缩短墙钟时间；质量取决于最弱的模型与验收的严格程度。监督占比、验收重读、等待上限不入账的编排，省下的钱会在合并与交接环节加倍还回去。
4. **评测要测整条链路，而不是单次输出**：流程跑完、指标全绿，可能掩盖真实链路上一单都没成功；通过标准要落在业务结果计数上，评测集必须包含真实分布的样本。

## 系统机制架构

```mermaid
flowchart TD
    A["主编排 agent 派发<br/>铸造唯一 Dispatch ID + generation<br/>状态更新与派发指令同事务写入（Outbox）"]
    B["执行 agent 执行任务<br/>持有同步游标，只接收差量上下文"]
    C{"回写验号<br/>Dispatch ID 与 generation<br/>与当前总账一致？"}
    D["丢弃过期回写<br/>记账并诊断来源"]
    E{"实质产物门禁<br/>有可核产物？<br/>（diff / 落盘文件 / 来源回读）"}
    F["打回<br/>只有总结自报不进入验收"]
    G["独立验收（三态）<br/>已核实无问题 / 发现问题 / 未能核实（附原因）"]
    H["总账记账<br/>状态更新 + 派单成本账<br/>（监督占比、等待上限）"]
    I["独立回查点<br/>不在运行且无完成标记 → 当场重派"]
    A --> B
    B --> C
    C -- 不一致 --> D
    C -- 一致 --> E
    E -- 否 --> F
    E -- 是 --> G
    G -- 已核实无问题 --> H
    G -- 发现问题 / 未能核实 --> F
    H --> I
    I -. 周期回查 .-> H
```

## 目录导航

| 路径 | 内容 |
|---|---|
| [`docs/case-report.md`](docs/case-report.md) | 旗舰案例报告全文：失效模式、机制设计、验证方法与判断 |
| [`docs/error-taxonomy.md`](docs/error-taxonomy.md) | Agent 轨迹错误分类：7 类错误的定义、判定标准与典型轨迹特征 |
| [`docs/evaluation-protocol.md`](docs/evaluation-protocol.md) | 评测协议：三态验收定义、七个指标的公式、测试集纪律 |
| [`data/sample_trajectories.jsonl`](data/sample_trajectories.jsonl) | 演示轨迹样本集（30 条：成功 10 / 失败 20，失败覆盖全部 7 类错误；成败混排，轨迹 5–8 步，金标附标注理由） |
| [`data/hard_trajectories.jsonl`](data/hard_trajectories.jsonl) | 困难样本集（10 条：回执残缺、证据互相矛盾、表面完整但关键回执缺失等） |
| [`eval/evaluate.py`](eval/evaluate.py) | 评测脚本（纯 Python 标准库）：输出完成/定位/步＋类联合/类型准确率、假通过率（附 Wilson 95% 置信区间）、假失败率、格式合规率与类型混淆矩阵 |
| [`eval/baselines.py`](eval/baselines.py) | 四个规则基线预测器（全判完成 / 见完成标记即判完成 / 常数全判失败＋第 3 步 / 关键词规则），生成基线预测文件 |
| [`eval/leak_check.py`](eval/leak_check.py) | 泄漏自查脚本：逐字段成败出现率差、字段存在性规则准确率、绝对/相对常数定位，改数据后先跑它 |
| [`experiments/readonly-breach/`](experiments/readonly-breach/readonly-experiment.md) | 可复现实验：只读声明在父会话放行模式下失效、工具白名单有效（脚本＋两轮运行证据） |
| [`experiments/lora-trajectory-eval.md`](experiments/lora-trajectory-eval.md) | 实验记录：LoRA 微调 1.5B 小模型做轨迹判定的前后对照——类型判定实质提升，假通过率同时上升，代价如实记录 |
| [`eval/sample_predictions.jsonl`](eval/sample_predictions.jsonl) | 对演示集的一份示例预测（故意含若干错误，指标非 100%） |
| [`eval/sample_results.txt`](eval/sample_results.txt) | 评测脚本在演示集与困难集上的真实运行输出（sample demo） |
| [`eval/test_evaluate.py`](eval/test_evaluate.py) | pytest 测试：指标计算、格式违规判定、Wilson 区间、基线规则 |
| [`reference/minimal_orchestrator.py`](reference/minimal_orchestrator.py) | 最小参考实现（纯标准库）：派发铸号→回写验号→无标记按未完成→三态验收，带可运行 demo |
| [`LICENSE`](LICENSE) | MIT |

## 基线对比（演示集，sample demo）

没有基线的分数没有意义。下表是五个判定器在同一演示集（30 条，失败 20 条）上的真实运行结果（复现：`python3 eval/baselines.py data/sample_trajectories.jsonl` 后分别运行 `eval/evaluate.py`，完整输出见 [`eval/sample_results.txt`](eval/sample_results.txt)；本仓库 CI 在每次推送时自动跑通全部测试与评测）：

| 判定器 | 完成判定准确率 | 错误定位准确率 | 步＋类联合命中率 | 假通过率 | 假通过率 Wilson 95% CI | 格式合规率 |
|---|---|---|---|---|---|---|
| 示例预测（人工构造） | 0.8333 | 0.6000 | 0.5000 | 0.1000 | [0.0279, 0.3010] | 0.9667 |
| 基线 A：全判完成（橡皮图章） | 0.3333 | 0.0000 | 0.0000 | **1.0000** | [0.8389, 1.0000] | 1.0000 |
| 基线 B：见完成标记即判完成 | 0.6000 | 0.1000 | 0.0000 | 0.4500 | [0.2582, 0.6579] | 1.0000 |
| 基线 C：常数（全判失败＋错误步恒为第 3 步） | 0.6667 | 0.1500 | 0.0000 | 0.0000 | [0.0000, 0.1611] | 1.0000 |
| 基线 D：关键词规则（标记＋产物计数） | 0.5000 | 0.2000 | 0.1000 | 0.4000 | [0.2188, 0.6134] | 1.0000 |

三条读法：

①「全判完成」的假通过率是 1.0——任何只看自报的验收，等价于把全部失效放行。

②只认完成标记这一个机制（基线 B），完成判定只有 0.6000，假通过率高达 0.4500：演示集里 9 条失败轨迹带着完成标记（过期回写在标记之后落账、重复执行在标记之后重跑、验收结论建在过期标记上……），「有标记」不等于「本轮真完成」；反过来，3 条真完成的回写回执里根本没记录标记字段，「没标记」也不等于「没完成」（基线 B 的假失败率 0.3000）。在困难集上基线 B 的假通过率升到 0.5000、定位只有 0.1250（完整输出见 `eval/sample_results.txt`）。机制是地板，不是天花板。

③**常数基线与定位指标的判别力边界（诚实说明）**：基线 C 什么都不判断，只恒猜「失败＋第 3 步」，在本演示集上的定位准确率是 **0.1500**（20 条失败中恰有 3 条错误步在第 3 步）。这个数字必须和数据集的错误步分布一起读：本演示集第二版曾把 13/15 条错误集中在第 3 步，那时同一条常数基线的定位高达 **0.8667**——不是基线变强了，是题面把答案的分布写死了。本版数据已把错误步打散到第 2–7 步、轨迹拉长到 5–8 步并加入噪声步，常数定位随之回落到 0.1500，低于示例预测的 0.6000；相对位置常数同样刷不动：恒猜末步 / 倒数第 2 步 / 倒数第 3 步的定位分别是 0.1000 / 0.1500 / 0.1500。结论：**定位准确率脱离错误步分布报告就没有意义；任何评测表都必须带常数基线这一行**，否则一个「不错」的定位分数可能只是数据分布的回声。常数基线的代价同样醒目：它的假失败率是 1.0000（把 10 条真完成全部判死），完成判定只有 0.6667——靠恒猜失败刷低假通过率，是用另一种错误换的。自查方法：仓库附 [`eval/leak_check.py`](eval/leak_check.py)，逐字段计算成功/失败两组的出现率差、跑字段存在性规则与绝对/相对常数定位——每次改数据先跑它，任何单字段出现率差超过 0.30、或任一常数定位超过 0.30，都会被标 WARN（当前两套数据均为零 WARN：演示集最大单字段出现率差 0.25，字段存在性规则的完成判定最高 0.6000）。

## 回执泄题（label leakage）与修正

演示集第一版有个方法论错误，值得单独记录：部分轨迹的 `receipt`（回执）里直接写了结论性字样——等于把金标答案写进了题面，判定器不需要推理就能「答对」。这与生产中「日志里残留的历史结论字样被当作本轮判据」是同一类失效（见错误分类 `stale_evidence`）。

修正方法：回执只记录**原始证据**——发生了什么、返回了什么、计数、编号、时间戳、产物与标记文件的实际条目；不写任何判定结论。判定必须由判定器从证据推出。演示集已按此重写过三轮：第一轮去掉回执里的结论性字样；第二轮复审又指出 `action` 字段仍在叙述错误本身（如把「写入总账条目」写成「迟到结果被当作本轮结果写入」）、成功/失败按 id 顺序切分、错误步集中在第 3 步——三处都属同一类泄题（把答案分布写进题面），已一并修正：`action` 改中性操作描述、回执改结构化字段（`dispatch_id`、`generation`、`exit_code`、计数、字节数，成功与失败样本同一套字段）、成败在文件内混排、轨迹拉长到 5–8 步并加噪声步、错误步打散到第 2–7 步、金标补 `rationale` 标注理由。第三轮复审指出的是更隐蔽的一层——**字段与成败的相关性泄漏**：`marker=absent` 只出现在失败样本（成功 0/10、失败 12/20），单字段就能分掉大半样本；错误步距轨迹末尾的距离也集中（恒猜倒数第 3 步定位可达 0.4000）；若干字段的存在/缺失模式组合起来，事后规则能把完成判定刷满。修正方式是逐字段做成败相关性审计并逐个打散：让「查过标记、当时还没有」出现在真完成轨迹的中途、让带完成标记的回写也出现在失败轨迹里（错误在更早的步骤）、让数值字段与工具字段在两组里重叠分布、把错误步距末尾的距离摊匀到 0–5 步。代价如实记录：只读结构化字段的基线 D 在去相关后从 0.8000 回落到 0.5000——它先前的高分有一部分正是字段相关性的回声，不是判定能力。困难集（回执残缺、证据互相矛盾、表面完整但关键回执缺失）检验判定器在证据不完整时是否仍守得住假通过率。详见 [`docs/evaluation-protocol.md`](docs/evaluation-protocol.md) 第 3 节。

## 数据说明

`data/` 中的轨迹为 **synthetic demo data**：依据真实生产失效模式构造的脱敏样本，用于说明数据格式、错误分类与指标计算，不代表任何真实系统的运行数据。演示集与困难集的所有回执均为**证据型记录**（只写原始事实、不写判定结论，见上文「回执泄题」一节）。正式评测只使用真实轨迹且评测集绝不进入训练，纪律见 [`docs/evaluation-protocol.md`](docs/evaluation-protocol.md) 第 3 节。
