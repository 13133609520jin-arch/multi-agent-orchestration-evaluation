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

### 2.3 步＋类联合命中率（Step+Type Joint Accuracy）

$$
\text{JointAcc} = \frac{\#\{i \in \mathcal{F} : pred_i.completed = false \;\land\; pred_i.error\_step = gold_i.error\_step \;\land\; pred_i.error\_type = gold_i.error\_type\}}{|\mathcal{F}|}
$$

定位对了但类型错了，不算真正定位到问题：联合命中要求步与类型同时正确。它通常明显低于 2.2，差距就是「知道坏在哪一步、但不知道坏在哪一类」的部分。

### 2.4 错误类型准确率与混淆矩阵（Error Type Accuracy & Confusion Matrix）

$$
\text{TypeAcc} = \frac{\#\{i \in \mathcal{F} : pred_i.completed = false \;\land\; pred_i.error\_type = gold_i.error\_type\}}{\#\{i \in \mathcal{F} : pred_i.completed = false\}}
$$

只在「金标失败且判定器也判失败」的轨迹上计算类型是否判对；同时输出金标类型 × 预测类型的混淆矩阵（计数），因为只看两个边际分布对不上号——分布相同也可能逐条全错。混淆矩阵能看出系统性的混淆方向（例如把 `stale_writeback` 误判为 `stale_evidence`）。

### 2.5 假通过率（False Pass Rate）

$$
\text{FalsePassRate} = \frac{\#\{i \in \mathcal{F} : pred_i.completed = true\}}{|\mathcal{F}|}
$$

真实未完成却被判为完成的比例。这是全部指标中**风险权重最高**的一个：假通过意味着失效被放行进入生产，在本系统的验收实践中目标为接近 0。注意它与 2.2 的关系：一个判定器可以定位全错但假通过为 0（保守），也可以定位不错但假通过偏高（冒进）——两者必须分开看。报告假通过率时同时给出 **Wilson score 95% 置信区间**（小样本下点估计会骗人），并附错误类型分布（金标分布与判定器在失败集上的预测分布），防止聚合分数掩盖某一类错误的集中爆发。

### 2.6 假失败率（False Fail Rate）

$$
\text{FalseFailRate} = \frac{\#\{i : gold_i.completed = true \;\land\; pred_i.completed = false\}}{N - |\mathcal{F}|}
$$

真实完成却被判为未完成的比例。它是假通过率的镜像：只压假通过、放任假失败，判定器会退化成「全判失败」——常数基线 C（全判失败＋错误步恒为第 3 步）的假失败率就是 1.0000。两个指标必须一起看。

### 2.7 格式合规率（Format Compliance Rate）

$$
\text{FormatRate} = \frac{\#\{i : pred_i \text{ 通过 schema 校验}\}}{N}
$$

`pred` 通过 schema 校验指：`completed` 为布尔值；`completed=true` 时 `error_step` 与 `error_type` 均为 `null`；`completed=false` 时 `error_step` 为 ≥1 的整数且 `error_type` 为非空字符串。输出格式不合规的判定无法被下游机制消费，单列统计。

**格式违规按错计**：未通过 schema 校验的预测在全部指标上一律记错——不计完成命中、不计定位命中、不计类型命中（它同样不计假通过或假失败，因为它没有做出可消费的判定，只体现在格式合规率与各项命中的缺失上）。缺失的预测同此处理。预测文件中出现**重复 id 直接报错**，不做静默覆盖——静默覆盖会让一份预测文件悄悄丢掉一半判定。

> 全部指标的参考实现见 `eval/evaluate.py`；`eval/sample_results.txt` 是它在演示集与困难集上的一次真实运行输出（sample demo，不是生产评测结果）。

## 3. 测试集纪律

- **回执只记录原始证据，禁止泄题（label leakage）**：轨迹的每一步回执只能写可观察的原始事实——发生了什么、返回了什么、计数、编号、代次、时间戳、产物与标记文件的实际条目；**不许在回执里写判定结论**（如直接写明「已完成」「验证通过」或把错误本身叙述出来）。一旦结论出现在题面里，判定器无需推理即可答对，测出的就不是判定能力而是抄答案能力。这与生产中的 `stale_evidence` 失效同源：把现成结论字样当判据，而不是从证据重新推出结论。构造或清洗数据集时逐条按此检查；发现泄题先改写回执再入库。
- **正式评测集只使用真实运行轨迹**：来自生产系统的实际派发记录与复盘，经脱敏后标注。
- **评测集绝不进入训练或调参流程**。训练/调试使用另行构造的数据；评测集只读、只用于出分。一旦某条轨迹被用于调整判定规则，它即从评测集中退役并记录。
- **标注按首要错误原则**：一条轨迹只标一个首要错误（见错误分类文档），标注需第二人复核或留痕。
- **样本量与分布如实报告**：报告指标时同时给出 $N$ 与 $|\mathcal{F}|$，小样本结果不外推。

## 4. 演示集说明

`data/sample_trajectories.jsonl` 是**演示集（synthetic demo set）**：其中的轨迹是依据真实失效模式构造的脱敏样本，用于说明数据格式、错误分类与指标计算，**不是**正式评测集，不得用其指标代表系统真实水平。正式评测遵循第 3 节纪律单独进行。演示集第一版曾出现回执泄题（回执里写了结论性字样），已全部按第 3 节改写为证据型记录；`data/hard_trajectories.jsonl` 是配套的**困难集**（10 条）：回执残缺、证据互相矛盾、表面完整但关键回执缺失，以及两条「看似可疑但实际真完成」的反陷阱样本，专门检验判定器在证据不完整或互相冲突时是否仍守得住假通过率。`eval/sample_results.txt` 收录示例预测与四个规则基线（全判完成 / 见完成标记即判完成 / 常数全判失败＋第 3 步 / 关键词规则）在两个数据集上的真实运行输出，全部标注为 sample demo。演示集共 30 条（成功 10、失败 20，失败覆盖全部 7 类错误、每类 2–3 条），成功与失败在文件内混排，轨迹长度 5–8 步，错误步分布于第 2–7 步；每条金标附 `rationale`（标注理由，判定器不读 `gold`）。
