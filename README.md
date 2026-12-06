# Multi-Agent Orchestration & Evaluation

**多智能体编排与评测：一个生产系统的失效模式与机制设计**

## English Summary

This repository documents hard-won lessons from running a production multi-agent system — one orchestrator delegating to multiple executing and reviewing agents, operating unattended over long periods. In production, single-model capability was rarely the bottleneck; the failures that actually hurt lived in the orchestration layer: stale write-backs overwriting current state, hand-offs that never took effect, "completed" reports with no verifiable artifact, read-only declarations that did not constrain anything at runtime, and supervision costs quietly eating the savings of parallel delegation. The repo contains (1) a full case report of these failure modes and the mechanisms built against them — unique dispatch IDs with generation checks, transactional dispatch (outbox pattern), delta hand-offs, layered memory budgets, fail-closed unattended execution, artifact-gated three-state acceptance, and per-dispatch cost accounting; (2) a formal error taxonomy for agent trajectories; (3) an evaluation protocol defining completion accuracy, error localization accuracy, false pass rate, and format compliance; and (4) a small runnable evaluator with a synthetic demo dataset derived from real failure patterns. The central claim: agent systems fail like distributed systems, so they must be engineered — and evaluated — like them: verify mechanisms, not declarations, and judge end-to-end business outcomes, not single outputs.

## 项目总览

这是一套真实在跑的多智能体（multi-agent）生产系统的运营复盘与评测资产。系统由一个主编排 agent 和多个执行、审查 agent 组成，长期无人值守运行。上线后的经验是：模型单点能力很少成为瓶颈，反复出问题的是编排层——状态一致性、交接、验证与成本。本仓库把这套系统的失效模式、机制设计与评测方法整理成可复用的文档与工具：

- 一份完整的案例报告（问题 → 方法 → 验证 → 判断）；
- 一套 agent 轨迹错误分类（7 类，全部来自真实失效模式）；
- 一份评测协议（三态验收 + 四个轨迹评测指标的形式化定义）；
- 一个可运行的评测脚本与演示数据集（synthetic，源自真实失效模式构造，已脱敏）。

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
| [`eval/evaluate.py`](eval/evaluate.py) | 评测脚本（纯 Python 标准库）：输入 gold 与 predictions，输出四个指标 |
| [`eval/sample_predictions.jsonl`](eval/sample_predictions.jsonl) | 对演示集的一份示例预测（故意含若干错误，指标非 100%） |
| [`eval/sample_results.txt`](eval/sample_results.txt) | 评测脚本在演示集上的真实运行输出（sample demo） |

## 运行评测脚本

```bash
python3 eval/evaluate.py data/sample_trajectories.jsonl eval/sample_predictions.jsonl
```

输出示例（演示集真实运行结果）：

```
samples: 30 (gold_failed: 15)
completion_accuracy: 0.8333 (25/30)
error_localization_accuracy: 0.6667 (10/15)
false_pass_rate: 0.2000 (3/15)
format_compliance_rate: 0.9667 (29/30)
```

## 数据说明

`data/` 中的轨迹为 **synthetic demo data**：依据真实生产失效模式构造的脱敏样本，用于说明数据格式、错误分类与指标计算，不代表任何真实系统的运行数据。正式评测只使用真实轨迹且评测集绝不进入训练，纪律见 [`docs/evaluation-protocol.md`](docs/evaluation-protocol.md) 第 3 节。
