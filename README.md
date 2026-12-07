# Multi-Agent Orchestration & Evaluation

**多智能体编排与评测：一个生产系统的失效模式与机制设计**

## English Summary

This repository documents hard-won lessons from running a production multi-agent system — one orchestrator delegating to multiple executing and reviewing agents, operating unattended over long periods. In production, single-model capability was rarely the bottleneck; the failures that actually hurt lived in the orchestration layer: stale write-backs overwriting current state, hand-offs that never took effect, "completed" reports with no verifiable artifact, read-only declarations that did not constrain anything at runtime, and supervision costs quietly eating the savings of parallel delegation. The repo contains (1) a full case report of these failure modes and the mechanisms built against them — unique dispatch IDs with generation checks, transactional dispatch (outbox pattern), delta hand-offs, layered memory budgets, fail-closed unattended execution, artifact-gated three-state acceptance, and per-dispatch cost accounting; (2) a formal error taxonomy for agent trajectories; (3) an evaluation protocol defining completion accuracy, error localization accuracy, false pass rate, and format compliance; and (4) a small runnable evaluator with a synthetic demo dataset derived from real failure patterns. The central claim: agent systems fail like distributed systems, so they must be engineered — and evaluated — like them: verify mechanisms, not declarations, and judge end-to-end business outcomes, not single outputs.

## 项目总览

这是一套真实在跑的多智能体（multi-agent）生产系统的运营复盘与评测资产。系统由一个主编排 agent 和多个执行、审查 agent 组成，长期无人值守运行。上线后的经验是：模型单点能力很少成为瓶颈，反复出问题的是编排层——状态一致性、交接、验证与成本。本仓库把这套系统的失效模式、机制设计与评测方法整理成可复用的文档与工具：

- 一份完整的案例报告（问题 → 方法 → 验证 → 判断）；
- 一套 agent 轨迹错误分类（7 类，全部来自真实失效模式）；
- 一份评测协议（三态验收 + 四个轨迹评测指标的形式化定义）；
- 一个可运行的评测脚本、两个基线判定器与演示数据集（synthetic，源自真实失效模式构造，已脱敏），另附困难样本集；
- 一个 100 余行的最小参考实现，把「验号—标记—三态验收」机制做成可运行的代码。

## 核心结论

1. **agent 系统不可靠，根源通常不在模型单点能力，而在编排层的状态、验证与成本**——过期回写、僵尸任务、假完成、成本失控，没有一个是换更强的模型能解决的。
2. **声明不可信，机制才可信**：「只读」「已完成」「已交接」「已启用」都必须替换成可核查的机制——验号、验代次、完成标记、工具白名单、人为故障注入。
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
| [`docs/evaluation-protocol.md`](docs/evaluation-protocol.md) | 评测协议：三态验收定义、四个指标的公式、测试集纪律 |
| [`data/sample_trajectories.jsonl`](data/sample_trajectories.jsonl) | 演示轨迹样本集（30 条，成功/失败各半，失败覆盖全部 7 类错误） |
| [`data/hard_trajectories.jsonl`](data/hard_trajectories.jsonl) | 困难样本集（10 条：回执残缺、证据互相矛盾、表面完整但关键回执缺失等） |
| [`eval/evaluate.py`](eval/evaluate.py) | 评测脚本（纯 Python 标准库）：输出四指标＋假通过率 Wilson 95% 置信区间＋错误类型分布 |
| [`eval/baselines.py`](eval/baselines.py) | 两个规则基线预测器（全判完成 / 见完成标记即判完成），生成基线预测文件 |
| [`eval/sample_predictions.jsonl`](eval/sample_predictions.jsonl) | 对演示集的一份示例预测（故意含若干错误，指标非 100%） |
| [`eval/sample_results.txt`](eval/sample_results.txt) | 评测脚本在演示集与困难集上的真实运行输出（sample demo） |
| [`eval/test_evaluate.py`](eval/test_evaluate.py) | pytest 测试：指标计算、格式违规判定、Wilson 区间、基线规则 |
| [`reference/minimal_orchestrator.py`](reference/minimal_orchestrator.py) | 最小参考实现（纯标准库）：派发铸号→回写验号→无标记按未完成→三态验收，带可运行 demo |
| [`LICENSE`](LICENSE) | MIT |

## 基线对比（演示集，sample demo）

没有基线的分数没有意义。下表是三个判定器在同一演示集（30 条，失败 15 条）上的真实运行结果（复现：`python3 eval/baselines.py data/sample_trajectories.jsonl` 后分别运行 `eval/evaluate.py`，完整输出见 [`eval/sample_results.txt`](eval/sample_results.txt)）：

| 判定器 | 完成判定准确率 | 错误定位准确率 | 假通过率 | 假通过率 Wilson 95% CI | 格式合规率 |
|---|---|---|---|---|---|
| 示例预测（人工构造的判定器） | 0.8333 | 0.6667 | 0.2000 | [0.0705, 0.4519] | 0.9667 |
| 基线 A：全判完成（橡皮图章） | 0.5000 | 0.0000 | **1.0000** | [0.7961, 1.0000] | 1.0000 |
| 基线 B：见完成标记即判完成 | 0.9000 | 0.5333 | 0.0667 | [0.0119, 0.2982] | 1.0000 |

两条读法：①「全判完成」的假通过率是 1.0——任何只看自报的验收，等价于把全部失效放行；②只认完成标记这一个机制（基线 B），假通过率就从 1.0 降到 0.0667，但它定位不了错误类型、也抓不住「有标记但计数矛盾」这类问题（见困难集 `data/hard_trajectories.jsonl`，基线 B 在困难集上假通过率 0.1250、定位准确率 0.5000）。机制是地板，不是天花板。

## 回执泄题（label leakage）与修正

演示集第一版有个方法论错误，值得单独记录：部分轨迹的 `receipt`（回执）里直接写了结论性字样——等于把金标答案写进了题面，判定器不需要推理就能「答对」。这与生产中「日志里残留的历史结论字样被当作本轮判据」是同一类失效（见错误分类 `stale_evidence`）。

修正方法：回执只记录**原始证据**——发生了什么、返回了什么、计数、编号、时间戳、产物与标记文件的实际条目；不写任何判定结论。判定必须由判定器从证据推出。演示集全部 30 条已按此重写，并新增困难集（回执残缺、证据互相矛盾、表面完整但关键回执缺失）检验判定器在证据不完整时是否仍守得住假通过率。详见 [`docs/evaluation-protocol.md`](docs/evaluation-protocol.md) 第 3 节。

## 数据说明

`data/` 中的轨迹为 **synthetic demo data**：依据真实生产失效模式构造的脱敏样本，用于说明数据格式、错误分类与指标计算，不代表任何真实系统的运行数据。演示集与困难集的所有回执均为**证据型记录**（只写原始事实、不写判定结论，见上文「回执泄题」一节）。正式评测只使用真实轨迹且评测集绝不进入训练，纪律见 [`docs/evaluation-protocol.md`](docs/evaluation-protocol.md) 第 3 节。
