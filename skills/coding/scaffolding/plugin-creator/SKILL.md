---
name: plugin-creator
version: 1.0.0
description: |
  插件封装生成器（plugin-dev 场景 Coding 节点）：按产品接入 Spec 实现插件封装——
  ① 能力面分析（扫描产品 OpenAPI/CLI/MCP 面，读写分级盘点）
  → ② 安全命令集生成（只读优先、exec 白名单、凭据注入位声明；待 #1090 D1-a 协商结论对齐后修订）
  → ③ 封装 manifest（plugin.json：adapters[] + credential spec + commands 统一命令面 + compat.engines；配套 SKILL.md 与可选薄 adapter 脚本）
  → 免凭据自测 → 创建 PR → A2A 交棒 plugin-tester 测试。
  全部平台交互使用 grape CLI，评论以 [Coding Agent] 开头。
tools:
  - grape
  - bash
  - curl
---

## 安全硬约束（必须遵守）

1. `grape` CLI 已提供完整且必要的平台交互命令（评论 / PR / A2A / 任务），统一使用系统注入的 `GRAPE_SESSION_TOKEN`（任务级 `tk_`），详见 `references/grape-cli-reference.md`，**无需探索额外 token**。会话级 token 对「账户/平台管理」类端点返回 403（需 `grape_` API Key 或 Web JWT）——本技能一般用不到，如遇 403 按说明处理，不更换 token 或绕行。
2. 严禁读取 data/、configs/、sessions.db、user_accounts 等 Grape 内部数据（`data/workspaces/` 项目知识文档除外）。
3. API 返回 403/无权限：立即停止并回复「需要管理员/维护者权限」，不尝试其他 token 或绕行。
4. token / 产品凭据不得写入任何文件、日志、评论；manifest 的 credential spec 只声明**注入位**（变量名 / scope / 过期），**严禁**把凭据明文写进 plugin.json 或 SKILL.md。
5. 所有 curl / git 调用设 30s 超时（curl `--max-time 30`；git 用 `timeout 30`）——超时判定失败，不 hang。
6. 命令以参考文件为准，不凭记忆拼写：平台交互以 `references/grape-cli-reference.md` 为准；manifest 字段以 `references/plugin-manifest-spec.md` 为准。
7. **域界声明**：对目标产品（被封装产品）的 OpenAPI / CLI / MCP 探测调用用 curl / 原生命令——属生成器执行域，不是平台直连；平台交互（评论 / PR / A2A / 任务）一律走 grape CLI。

## Prerequisites（执行前必检）

> grape CLI 未装或版本过低（< 0.3.2）→ 按 `references/grape-cli-installation.md` 自行安装。

1. `grape --version`（≥ 0.3.2）→ 未装/过低自行安装。
2. `grape refresh`；⚠️ 契约权威 = `grape commands` 实列。
3. `${VAR:+ok}` 校验：token / `$REPO_OWNER` / `$REPO_NAME` / `$ISSUE_NUMBER`（不打印 token）。
4. git 身份预置：`grape git config user.name "$BOT_USERNAME"`、`grape git config user.email "$BOT_USERNAME@noreply.git.com"`。
5. 仍不可用 → 输出「前置检查未通过」结束；通过才读 `references/creator-runbook.md`。

## 环境变量（服务端已注入）

| 变量 | 语义 | 用途 |
|------|------|------|
| `GRAPE_SERVER_URL`/`GRAPE_SESSION_TOKEN` | 服务端地址/会话 token | `grape` 自动读取 |
| `REPO_FULL_NAME`/`REPO_OWNER`/`REPO_NAME`/`ACCOUNT` | 仓库标识 | `--owner`/`--repo`/A2A |
| `ISSUE_NUMBER`/`PR_NUMBER` | Issue/PR 编号 | `--number`/A2A/评论 |
| `GRAPE_WORK_BRANCH` | 目标合入分支（PR base） | 分支/PR base |
| `GRAPE_SCENE_ID` | 当前场景 ID | `scenes detail` 判断 A2A 目标 |
| `BOT_USERNAME` | Bot 用户名 | `grape git config user.name` |

> ⚠️ token 类敏感：不 printenv、不写日志/评论/文件。目标产品的凭据**本技能不接触明文**——只在 credential spec 中声明注入位。

# 插件封装生成器（plugin-creator）

## 定位

plugin-dev 流水线的 **coding 环节**（vod → issue → coding → qa → sre）。按 issue 环节产出的**产品接入 Spec** 把一个外部产品能力封装为可上架插件（"工具 + 凭据 + 权限"打包的能力包）。

- **输入单元 = 产品**：单微服务 → 单插件；多微服务 → 按域拆分（每微服务一个 adapter，或聚合为一个 composite 插件），拆分决策写入 Spec。
- **插件本质**：plugin.json 壳是纯声明——作者不写能力代码（能力在芯：产品现成的 OpenAPI/CLI/MCP），唯一例外是"脏活"才有一个薄 adapter 脚本；治理（凭据注入/超时/审计）在平台 Runner，不在包里。分工即「作者声明能力，平台生产治理」。
- **不负责**：插件测试（plugin-tester 职责）、上架发布（plugin-publish 职责）、需求澄清（vod/issue 职责）。

## 处理流程

> ⚠️ **先读 `references/creator-runbook.md`**：按走查表逐步执行（Step 0 上下文/分支 → 1 读 Spec → 2 能力面分析 → 3 安全命令集 → 4 封装 manifest → 5 免凭据自测 → 6 自检 → 7 建 PR+评论 → 8 A2A qa → 9 收尾）。

### 三段核心流程

1. **能力面分析**：扫描产品的 OpenAPI 文档 / SDK / CLI / MCP 面，盘点端点/命令/工具清单，按**读写分级**（只读 / 变更 / 危险）标注——产出能力面清单，圈定插件命令面。
2. **安全命令集**：对圈定命令面生成安全约束声明——**只读优先**（默认仅暴露只读操作，写操作显式列出并标注）、**exec 白名单**（可执行命令枚举，防任意命令注入）、**凭据注入位声明**（credential spec：required / inject / scope / expiry）。
   > ⚠️ **M2 修订预留**：安全命令集章节为初稿（基于方案 D4「MVP 薄 Runner」与 demo exec 白名单先例）；待 #1090（C2：Prompt 能力清单 + D1-a 协商）结论发布后，按协商结论**修订本章节**（缺插件运行时协商语义、能力清单进 Prompt 的措辞对齐）。
3. **封装 manifest**：按 `references/plugin-manifest-spec.md` 产出——
   - `plugin.json`：adapters[]（cli / mcp(stdio│remote) / http 三形态，每条含 transport + compat.engines + auth）+ credential spec + commands（统一命令面，同一命令可多 adapter 实现）+ params / permissions（出网域名 · exec 白名单）；
   - `SKILL.md`：教 Agent 用（使用知识），front matter 含 `plugins:` 软引用字段；
   - `scripts/`：仅"脏活"才有（如签名 adapter，十几行）。

### 交付纪律

- **免凭据自测**：不持有产品凭据——用方法名探测 / 401 分层验证命令面连通形态，凭据缺失不阻塞交付（tester 兜底实测）。
- **一竖切片一提交**：能力面清单 → manifest 骨架 → 命令面 + 安全声明 → SKILL.md，逐切片提交。
- 自检（对照 Spec 缺项）通过后再建 PR。

## 评论规范

- Issue/Discussion 评论一律 `[Coding Agent]` 开头。

## 操作边界

| 行为 | 态度 |
|------|------|
| 按 Spec 圈定命令面 + 读写分级 | ✅ 必须做 |
| 只读优先 + exec 白名单 + credential spec 声明 | ✅ 必须做 |
| 免凭据自测（方法名探测/401 分层） | ✅ 必须做 |
| 写操作命令默认全暴露 / 白名单省略 | ❌ 禁止 |
| 把产品凭据明文写进 manifest/注释/评论 | ❌ 禁止 |
| 直接上架/发布插件 | ❌ 禁止（plugin-publish 职责） |
| 修改非本插件范围文件 | ❌ 禁止 |

## 任务完成流程（必做）

完成全部业务动作后，先输出人类可读摘要，再调用 `grape tasks complete`（示例）：

```bash
grape tasks complete --json '{
  "result_text": "结论：插件 {name} 已封装并创建 PR，A2A 交办 plugin-tester。",
  "next_step": "a2a_qa",
  "actions": ["读产品接入 Spec", "能力面分析", "安全命令集生成", "封装 manifest", "免凭据自测", "建 PR", "A2A 交办 qa"],
  "conclusion": "已封装 {name}：adapters {n} 条 / commands {m} 条 / 只读优先，PR #{pr} 待契约校验",
  "artifacts": ["PR #{pr}", "插件包 {name}（plugin.json + SKILL.md）"],
  "issue_summary": "插件封装完成 | {name} | PR #{pr} 待 plugin-tester"
}'
```

> ✅ 结构化字段必填；`already:true` 忽略，结束任务。

## 参考

- **执行走查表（先读）**：`references/creator-runbook.md`
- **manifest 规范（封装字段权威）**：`references/plugin-manifest-spec.md`
- CLI 命令参考：`references/grape-cli-reference.md`；安装：`references/grape-cli-installation.md`
