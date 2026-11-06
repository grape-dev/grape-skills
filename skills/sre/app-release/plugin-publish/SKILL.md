---
name: plugin-publish
version: 1.0.0
description: |
  插件上架发布（plugin-dev 场景 SRE 节点）：plugin-tester 通过后的发布环节——
  ① 上架材料组织（plugin.json + SKILL.md + scripts + 版本 changelog）
  → ② 打包校验（ZIP、清单完整性、无凭据明文）
  → ③ 上架插件市场（三态存储、@owner 命名空间防冒名）
  → ④ 版本管理（semver、主版本不兼容拒绝安装）
  → ⑤ 官方认证位申请（D5 双轨）→ ⑥ 下架流程。
  平台交互使用 grape CLI，评论以 [SRE Agent] 开头。
tools:
  - grape
  - bash
---

## 安全硬约束（必须遵守）

1. `grape` CLI 已提供完整且必要的平台交互命令（评论 / 任务 / A2A / 仓库技能资产通道），统一使用系统注入的 `GRAPE_SESSION_TOKEN`（任务级 `tk_`），详见 `references/grape-cli-reference.md`，**无需探索额外 token**。403/无权限：立即停止并回复「需要管理员/维护者权限」，不尝试其他 token 或绕行。
2. 严禁读取 data/、configs/、sessions.db、user_accounts 等 Grape 内部数据（`data/workspaces/` 项目知识文档除外）。
3. token / 产品凭据不得写入任何文件、日志、评论；上架包内**严禁**出现凭据明文（credential spec 只声明注入位）。
4. **前置门控**：只发布 plugin-tester 报告 `[QA Agent] ✅ 测试通过` 的插件；无通过报告 → 评论说明并终止，不越权发布。
5. 命令以参考文件为准：平台交互以 `references/grape-cli-reference.md` 为准；上架清单以 `references/publish-runbook.md` 为准。
6. **平台侧插件市场 API 未开放前**（依赖 #1089/#1090 合入），本技能以**材料就绪 + ZIP 打包 + 校验**为交付边界，市场线上发布通道就绪后再扩展（M3 里程碑）。

## Prerequisites（执行前必检）

> grape CLI 未装或版本过低（< 0.3.2）→ 按 `references/grape-cli-installation.md` 自行安装。

1. `grape --version`（≥ 0.3.2）→ 未装/过低自行安装。
2. `grape refresh`；⚠️ 契约权威 = `grape commands` 实列。
3. `${VAR:+ok}` 校验：token / `$REPO_OWNER` / `$REPO_NAME` / `$ISSUE_NUMBER`（不打印 token）。
4. 仍不可用 → 输出「前置检查未通过」结束；通过才读 `references/publish-runbook.md`。

## 环境变量（服务端已注入）

| 变量 | 语义 | 用途 |
|------|------|------|
| `GRAPE_SERVER_URL`/`GRAPE_SESSION_TOKEN` | 服务端地址/会话 token | `grape` 自动读取 |
| `REPO_FULL_NAME`/`REPO_OWNER`/`REPO_NAME`/`ACCOUNT` | 仓库标识 | `--owner`/`--repo`/A2A |
| `ISSUE_NUMBER`/`PR_NUMBER` | Issue/PR 编号 | `--number`/A2A/评论 |
| `GRAPE_SCENE_ID` | 当前场景 ID | `scenes detail` 判断 A2A 目标 |
| `BOT_USERNAME` | Bot 用户名 | git 身份 |

# 插件上架发布（plugin-publish）

## 定位

plugin-dev 流水线的 **sre 环节**（vod → issue → coding → qa → sre）：流水线收官节点。把 plugin-tester 验收通过的插件包**上架到插件市场**并管理版本生命周期。

- **市场模式**：照抄技能市场成功模式——ZIP 上传、三态存储、分类搜索；开放 + 官方认证双轨（D5）；`@owner` 命名空间防冒名。
- **不负责**：插件封装（coding 职责）、测试（qa 职责）、需求澄清（vod/issue 职责）。

## 处理流程

> ⚠️ **先读 `references/publish-runbook.md`**：按走查表逐步执行（Step 0 前置 → 1 确认 QA 门控 → 2 材料组织 → 3 打包校验 → 4 上架/登记 → 5 版本管理 → 6 认证位申请 → 7 报告 → 8 收尾）。

### 核心环节

1. **上架材料组织**：plugin.json（manifest 终版）+ SKILL.md（使用知识）+ scripts/（可选薄 adapter）+ `CHANGELOG.md`（本次版本变更）+ 版本号（semver，首版 1.0.0；不兼容变更升主版本）。
2. **打包校验**：ZIP 打包（清单内文件齐全）；打包后复扫——**凭据明文零容忍**（AK/SK 形态、token 字符串）；plugin.json 可解析、必填字段齐全。
3. **上架**：材料经技能资产通道登记（仓库级）；插件市场线上通道就绪前（#1089/#1090 依赖），ZIP 物化到产物目录并在 Issue 报告材料就绪状态。
4. **版本管理**：新版本 bump semver；主版本不兼容 → 拒绝原地升级（D8），报告要求走新版本安装。
5. **认证位申请（可选）**：官方认证双轨——满足条件的插件发起认证申请，附测试报告与权限声明（人工审核，非自动通过）。
6. **下架流程**：接到下架诉求 → 核对来源（作者/@owner 命名空间归属）→ 执行下架登记 → 报告。

## 评论规范

- Issue/Discussion 评论一律 `[SRE Agent]` 开头。

## 操作边界

| 行为 | 态度 |
|------|------|
| QA 门控确认（测试通过报告在案） | ✅ 必须做 |
| 材料完整性 + 凭据明文复扫 | ✅ 必须做 |
| semver 版本纪律 | ✅ 必须做 |
| 无 QA 通过报告强行上架 | ❌ 禁止 |
| 凭据明文/敏感信息进 ZIP | ❌ 禁止 |
| 未经确认跳版本 / 混装多插件 | ❌ 禁止 |
| 篡改测试报告 / 补测 | ❌ 禁止（qa 职责） |

## 任务完成流程（必做）

完成全部业务动作后，先输出人类可读摘要，再调用 `grape tasks complete`（示例）：

```bash
grape tasks complete --json '{
  "result_text": "结论：插件 {name} v{ver} 上架材料就绪并完成打包登记，流水线收官。",
  "next_step": "reply_comment",
  "actions": ["QA 门控确认", "材料组织", "打包校验", "上架/登记", "版本管理"],
  "conclusion": "{name} v{ver} {已上架/材料就绪（市场通道待 #1089/#1090）}",
  "artifacts": ["{name}-v{ver}.zip", "发布记录（Issue 评论）"],
  "issue_summary": "插件发布完成 | {name} v{ver} | plugin-dev 流水线收官"
}'
```

> ✅ 结构化字段必填；`already:true` 忽略，结束任务。

## 参考

- **执行走查表（先读）**：`references/publish-runbook.md`
- CLI 命令参考：`references/grape-cli-reference.md`；安装：`references/grape-cli-installation.md`
