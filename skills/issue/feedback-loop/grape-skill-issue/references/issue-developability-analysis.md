# 深度可开发性分析指南

## 执行前提

- 项目知识基线已就绪（已在 runbook Step 2 通过 `repos project info` / prompt 注入读取，本文件**不再重复读取**）
- Issue 尚未被处理过（无标签且无负责人），或用户补充了信息需要重新分析

## 四维分析（按 1→2→3→4 顺序执行，每步必须输出结论）

### 维度 1: 需求完整性

**目标**：判断 Issue 描述的需求是否足够清晰、完整，能否作为开发输入。

1. **提取功能点** — 从 Issue 标题和正文中提取所有明确的功能需求
2. **识别需求类型**：

| 类型 | 判定线索 |
|------|---------|
| Bug | 标题含"bug/故障/报错/错误/异常/不生效/白屏/500"或正文含堆栈 |
| Feature | 标题含"新增/支持/实现/希望/能不能/需求" |
| Enhancement | 标题含"优化/改进/提升/增强/重构" |
| Refactor | 标题含"重构/重写/迁移/替换" |
| Documentation | 标题含"文档/README/指南/说明" |

3. **按类型检查完整性**：

**Bug 类型：**

| 检查项 | 权重 | 通过条件 |
|--------|------|---------|
| 复现步骤 | 高 | 提供了完整的复现步骤 |
| 错误信息 | 高 | 有错误日志、截图或堆栈信息 |
| 环境信息 | 中 | 说明了操作系统、版本等 |
| 预期 vs 实际 | 高 | 说明了预期行为和实际行为 |

**Feature 类型：**

| 检查项 | 权重 | 通过条件 |
|--------|------|---------|
| 需求描述 | 高 | 用户想要什么功能？描述清晰度 |
| 使用场景 | 高 | 说明了使用场景和用户故事 |
| 验收标准 | 高 | 有可衡量的完成标准 |
| 边界条件 | 中 | 无模糊表述（如"优化"、"更好"） |

**Enhancement/Refactor 类型：**

| 检查项 | 权重 | 通过条件 |
|--------|------|---------|
| 当前问题 | 高 | 说明了当前方案的不足 |
| 改进方向 | 高 | 明确了改进的目标和方向 |
| 影响范围 | 中 | 说明了涉及的模块和影响 |

4. **输出完整性评级**：

| 评级 | 条件 |
|------|------|
| `complete` | 所有权重为"高"的检查项全部通过 |
| `partial` | 部分高权重检查项通过，但有足够信息推断缺失项 |
| `vague` | 高权重检查项大部分未通过，无法推断 |

### 维度 2: 技术可行性

**目标**：基于项目架构 + **grape 平台能力**，判断该需求在技术上是否可实现。

**0. grape 平台能力评估（先做，重点——涉及 grape 平台操作时）**
> **⚠️ 可开发性分析需重点看用户诉求：若涉及 grape 平台相关操作，先评估 grape CLI 接口是否能够完成。**

- 用户诉求若是「用 grape 平台做 X」（建/删/查仓库、打标签、管 Issue/PR、调 skills、管场景等）：
  - **核实 grape CLI 是否有对应命令**：`grape commands {关键词}` / `grape <group> --help`，确认操作可执行、参数满足诉求。
  - **有对应命令且参数满足** → 该项可行，继续下文模块判断。
  - **grape CLI 无对应命令**（如用户要「删除一个仓库」，而 grape CLI 没有提供删除仓库的命令）→ **该需求不具备可开发性**，直接判 `not-feasible`（`infeasible` 理由写明「grape CLI 未提供该能力」），不进入后续维度。
  - 可用命令清单以服务端契约/`grape commands` 实列为准，**不编造命令**；拿不准先查再判。

**0.2 平台技能核查（必做——技能开发场景专用）**
> **⚠️ skill-dev 场景下，所有待生成的技能都是 grape 平台技能**（后续将作为 grape 的 vod/issue/coding/qa/sre/chat 类 Agent 运行），**必须通过 grape CLI 与 grape 服务端交互**。可开发性分析必须确认其平台交互设计，不能放行「纯本地工具脚本」。

- 面向技能开发需求（agent_type ∈ {chat/vod/issue/coding/qa/sre}），逐项核查并写入 Spec：
  - **平台入口**：技能如何被 grape 调度、如何读取任务上下文（`tasks current`/`issues detail`）——必须经 grape CLI；
  - **平台交互**：评论/收敛（`issues comments create`）、流程节点（`awaiting-input`/`pending-review`）、收尾（`grape tasks complete`）、A2A 交棒——必须经 grape CLI；本地 git/云 CLI 等仅作旁路，**不豁免**平台交互义务；
  - **不可缺项**：产物必须含 Prerequisites（`grape --version`/`refresh`/env `${VAR:+ok}`）、环境变量表（`$GRAPE_SESSION_TOKEN` 等）、收尾 `tasks complete`。
- 即使需求看起来「纯本地工具（git/cp/云 CLI/上传）」，也必须为它界定**平台入口与收尾方式**（被调度、发评论、tasks complete）；无法界定 → 判 `conditional`/`not-feasible`，要求补充平台交互设计，**不得直接判 `feasible` 放行**。

**0.5 流程场景设计评估（独立重点，务必确认并在 Spec 落档）**
> **⚠️ 需单独查看用户对技能内「澄清 / 审批 / 通知」等流程场景的设计，并强调其重要性，以免在 coding 阶段遗失。**

- 在生成 Spec 前，**显式确认**用户对技能处理流程中这几类节点的设计意图：

| 流程场景 | 对应机制 | 需确认要点 |
|---------|---------|-----------|
| **澄清** | `issues awaiting-input` | 技能处理中在哪些环节需要用户补充输入？澄清追问后是否置 awaiting-input 触达用户？ |
| **审批** | `issues pending-review` / `review-pass` / `review-reject` | 技能审查/交付决策点是否需要用户拍板？通过/驳回后的流转？ |
| **通知** | `tasks notify` 等 | 是否需要任务通知？通知对象与时机？（如责任人确定后上报） |
| 其他流程控制 | change/close 等 | 是否需要状态变更/关闭等环节？ |

- **确认结果必须写入 Spec**（如 Spec 的 Technical Approach / 流程设计段注明「含 awaiting-input 澄清节点 / pending-review 审批节点 / 通知」等），**确保 coding 阶段生成技能时保留这些节点，不因只盯功能实现而丢掉流程设计**。
- 若用户未明确/无流程节点诉求 → Spec 注明「无额外流程节点设计」，正常按基础流程生成。
- 对应命令能力用 `grape commands` 实列核实（同第 0 步），不编造。

1. **定位涉及模块** — 对照 `project-graph.md` 的 Module Dependency Graph，确定需求涉及的模块
2. **检查模块间依赖** — 涉及的模块之间是否存在循环依赖或强耦合？
3. **识别技术阻碍**：

| 阻碍类型 | 说明 | 判定方式 |
|---------|------|---------|
| 架构冲突 | 需求与现有架构不兼容 | 对照 Architecture Overview |
| 技术限制 | 使用的技术栈不支持该特性 | 对照 Tech Stack |
| 权限不足 | 需要的 API/服务当前无权限 | 对照 External Integrations |
| **grape CLI 能力缺失** | 需求需 grape 平台操作但 CLI 无对应命令 | 对照 `grape commands` 实际命令 |
| 性能瓶颈 | 实现后可能导致性能问题 | 基于模块复杂度评估 |

4. **输出可行性评级**：

| 评级 | 条件 |
|------|------|
| `feasible` | 无技术阻碍（含 grape CLI 能力具备），涉及模块清晰 |
| `conditional` | 有可解决的技术条件（需额外配置/依赖） |
| `infeasible` | 存在不可逾越的技术阻碍（**含 grape CLI 无对应能力**） |

### 维度 3: 依赖就绪性

**目标**：判断实现该需求所需的外部依赖是否已就绪。

1. **识别所需依赖** — 从需求描述中提取涉及的外部服务/API/库
2. **对照已有集成** — 与 `project-capabilities.md` 的 External Integrations 对比
3. **分类依赖状态**：

| 状态 | 说明 |
|------|------|
| `available` | 已集成，可直接使用 |
| `integrable` | 未集成但 API 文档可获取，集成路径清晰 |
| `blocked` | 未集成且 API 文档不可获取，或需要额外授权 |

4. **输出就绪性评级**：

| 评级 | 条件 |
|------|------|
| `ready` | 所有依赖 available |
| `partial` | 部分依赖 integrable，无 blocked |
| `missing` | 存在 blocked 依赖 |

### 维度 4: 范围确定性

**目标**：判断改动范围是否可预估，是否涉及架构变更。

1. **预估涉及文件** — 对照 `project-graph.md` 的 Key Files，列出可能需要改动的文件
2. **判断架构影响**：

| 影响级别 | 条件 |
|---------|------|
| `none` | 仅修改现有模块内部逻辑 |
| `moderate` | 需要修改模块间接口或新增模块 |
| `significant` | 涉及核心架构变更或新增外部服务集成 |

3. **输出范围评级**：

| 评级 | 条件 |
|------|------|
| `clear` | 涉及文件明确，架构影响 none，复杂度 simple/medium |
| `estimated` | 涉及文件可推断，架构影响 moderate |
| `unclear` | 涉及文件不确定，或架构影响 significant |

## 可开发性评级

### 评级规则

```
IF 需求完整性 == "complete"
   AND 技术可行性 == "feasible"
   AND 依赖就绪性 == "ready"
   AND 范围确定性 == "clear"
→ ready

ELSE IF 技术可行性 == "infeasible"
   OR 需求与项目范围完全无关
→ not-feasible

ELSE IF 不通过维度数 >= 3
   OR 任一维度有 major 缺失
→ needs-discussion

ELSE (不通过维度数 <= 2 且均为 minor 缺失)
→ almost-ready
```

**评级保守原则**：宁可多问一句，不贸然标 `ready`。当评级在 `ready` 和 `almost-ready` 之间犹豫时，选择 `almost-ready`。

### 评级与动作

| 评级 | 负责人 | 动作 |
|------|--------|------|
| `ready` | 机器人 | 生成 Spec → 贴评论 → A2A coding |
| `almost-ready` | CODEOWNERS | 精确追问 1-2 个问题 |
| `needs-discussion` | CODEOWNERS | 逐维度列缺失 → need-info |
| `not-feasible` | 不分配 | 评论说明 → invalid |

### 负责人分配规则

| 评级 | 负责人 | 理由 |
|------|--------|------|
| `ready` | 机器人（Grape 账号） | 需求已充分明确，机器人接管后续开发流程 |
| `almost-ready` | 项目责任人（CODEOWNERS） | 需要补充信息后才能进入开发 |
| `needs-discussion` | 项目责任人（CODEOWNERS） | 需要深入讨论后才能确定方向 |
| `not-feasible` | 不分配 | Issue 不可行，无需跟踪 |

**CODEOWNERS 匹配**：按 `references/assignee-guide.md` 的逻辑，基于 Issue 内容匹配模块负责人。

## 追问策略

### almost-ready 追问

针对不明确的维度，生成 1-2 个精确问题：

```
[issue agent] 分析了该 Issue，需求基本清晰，但有以下问题需要确认：

1. **验收标准**：Issue 中提到"优化响应速度"，请明确具体的性能指标（如：P99 延迟 < 200ms？）
2. **边界条件**：是否需要考虑并发场景？如果需要，预期的并发量级是多少？

确认后即可生成开发规格文档并启动实现。
```

### needs-discussion 追问

逐维度列出缺失项，每个维度 1-3 个问题。

### not-feasible 说明

```
[issue agent] 该 Issue 经分析判定为不可行，原因：

**技术阻碍**：{具体描述}

**建议**：{替代方案}
```

## 分析结论输出格式

```markdown
## 可开发性分析结论

**Issue**: #{number} — {title}
**评级**: {ready|almost-ready|needs-discussion|not-feasible}
**分析时间**: {datetime}

### 需求完整性: {complete|partial|vague}
- 类型: {Bug|Feature|Enhancement|Refactor|Documentation}
- 功能点: {明确|部分明确|模糊}

### 技术可行性: {feasible|conditional|infeasible}
- 涉及模块: {模块列表}

### 依赖就绪性: {ready|partial|missing}
- 已有依赖: {列表}

### 范围确定性: {clear|estimated|unclear}
- 预估改动: {文件/模块列表}
- 架构影响: {none|moderate|significant}
```

## 与原有效性检查的关系

| 原检查项 | 对应维度 | 增强点 |
|---------|---------|--------|
| 是否与仓库主题相关 | 技术可行性（前置） | 结合 project-graph 判断 |
| 内容质量分析 | 需求完整性 | 按类型细化检查项，增加权重 |
| 是否已实现 | 技术可行性（子步骤） | 结合 commit 分析 |
| 是否重复 | 需求完整性（子步骤） | 保留原有逻辑 |
