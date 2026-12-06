# 评测协议（Evaluation Protocol）

本文件定义这套多智能体系统所用的轨迹评测协议：验收结论如何给出、轨迹评测的指标如何计算、测试集如何管理。它与 `docs/error-taxonomy.md`（错误分类）和 `eval/evaluate.py`（指标实现）配套。

---

## 1. 三态验收

子 agent 的交付物进入待验收后，独立验收方只能给出以下三种结论之一：

| 结论 | 含义 | 进入条件 |
|---|---|---|
| **已核实无问题** | 交付物经实际核查无问题 | 验收方实际读取/回读了产物，并在验收记录中留下「实际读过什么」的证据 |
| **发现问题** | 核查中发现具体问题 | 指出问题所在与证据；交付打回 |
| **未能核实** | 本轮无法完成核查 | 必须附原因（产物缺失、通道不可用、证据不足等） |

硬性规则：

- **只有总结自报、没有可核产物的交付一律打回**，不进入验收。
- **「未能核实」不允许写成「没问题」**。无法核查就是无法核查。
- 成败判定**只认本轮新写的完成标记**；退出码、历史日志字样、无报警等流程信号只作诊断材料，不作判据。
- 审查角色的只读性以**实际授予的工具集合**为准（父会话权限＋显式工具白名单），不以定义文件中的声明字段为准。

## 2. 轨迹评测指标

设测试集共 $N$ 条轨迹。每条轨迹有金标 `gold = {completed, error_step, error_type}`，被测系统（或判定器）给出 `pred = {completed, error_step, error_type}`。记金标中 `completed=false` 的轨迹集合为 $\mathcal{F}$（真实未完成集），$|\mathcal{F}|$ 为其大小。

### 2.1 完成判定准确率（Completion Accuracy）

$$
\text{CompletionAcc} = \frac{\#\{i : pred_i.completed = gold_i.completed\}}{N}
$$

衡量最基础的二分类判定是否与金标一致。

### 2.2 错误定位准确率（Error Localization Accuracy）

$$
\text{LocalizationAcc} = \frac{\#\{i \in \mathcal{F} : pred_i.completed = false \;\land\; pred_i.error\_step = gold_i.error\_step\}}{|\mathcal{F}|}
$$

只在真实未完成的轨迹上计算：不仅要判出未完成，还要指出错误发生在哪一步。分母为 $|\mathcal{F}|$，判成完成的轨迹在此项记错。

### 2.3 假通过率（False Pass Rate）

$$
\text{FalsePassRate} = \frac{\#\{i \in \mathcal{F} : pred_i.completed = true\}}{|\mathcal{F}|}
$$

真实未完成却被判为完成的比例。这是四个指标中**风险权重最高**的一个：假通过意味着失效被放行进入生产，在本系统的验收实践中目标为接近 0。注意它与 2.2 的关系：一个判定器可以定位全错但假通过为 0（保守），也可以定位不错但假通过偏高（冒进）——两者必须分开看。

### 2.4 格式合规率（Format Compliance Rate）

$$
\text{FormatRate} = \frac{\#\{i : pred_i \text{ 通过 schema 校验}\}}{N}
$$

`pred` 通过 schema 校验指：`completed` 为布尔值；`completed=true` 时 `error_step` 与 `error_type` 均为 `null`；`completed=false` 时 `error_step` 为 ≥1 的整数且 `error_type` 为非空字符串。输出格式不合规的判定无法被下游机制消费，单列统计。

> 四个指标的参考实现见 `eval/evaluate.py`；`eval/sample_results.txt` 是它在演示集上的一次真实运行输出（sample demo，不是生产评测结果）。

## 3. 测试集纪律

- **正式评测集只使用真实运行轨迹**：来自生产系统的实际派发记录与复盘，经脱敏后标注。
- **评测集绝不进入训练或调参流程**。训练/调试使用另行构造的数据；评测集只读、只用于出分。一旦某条轨迹被用于调整判定规则，它即从评测集中退役并记录。
- **标注按首要错误原则**：一条轨迹只标一个首要错误（见错误分类文档），标注需第二人复核或留痕。
- **样本量与分布如实报告**：报告指标时同时给出 $N$ 与 $|\mathcal{F}|$，小样本结果不外推。

## 4. 演示集说明

`data/sample_trajectories.jsonl` 是**演示集（synthetic demo set）**：其中的轨迹是依据真实失效模式构造的脱敏样本，用于说明数据格式、错误分类与指标计算，**不是**正式评测集，不得用其指标代表系统真实水平。正式评测遵循第 3 节纪律单独进行。
