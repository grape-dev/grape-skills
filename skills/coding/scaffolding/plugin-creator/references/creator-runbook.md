# plugin-creator 执行走查表（runbook）

> 环境变量：`$REPO_OWNER`/`$REPO_NAME`/`$ISSUE_NUMBER`/`$REPO_FULL_NAME`/`$GRAPE_WORK_BRANCH`。owner 只用 `$REPO_OWNER`。
> 分支纪律：特性分支 `feat/issue-{n}`；PR base = `$GRAPE_WORK_BRANCH`（不硬编码 main）。
> 防抖纪律：一条命令取到即继续；命令失败先看完整错误；不重复相同命令试错。

---

## Step 0 · 前置 + 上下文 + 分支（必须最先）

```bash
grape --version                       # >= 0.3.2，否则按 grape-cli-installation.md 自装
grape refresh
echo "token=${GRAPE_SESSION_TOKEN:+ok} owner=$REPO_OWNER repo=$REPO_NAME issue=$ISSUE_NUMBER branch=${GRAPE_WORK_BRANCH:+set}"
grape tasks current --json-out        # 明确已做/待做
grape git config user.name  "$BOT_USERNAME"
grape git config user.email "$BOT_USERNAME@noreply.git.com"
```

## Step 1 · 读产品接入 Spec（必做）

```bash
grape issues detail --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" --json-out
grape git-repo issues comments list --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" --json-out
```

提取：目标产品与接入形态（OpenAPI / CLI / MCP）、输入单元拆分决策（单微服务→单插件；多微服务→按域拆分）、需要哪些凭据、验收口径。Spec 缺失 → 评论向 issue 环节澄清，不空做。

## Step 2 · 能力面分析（一竖切片：能力面清单）

对目标产品扫描 OpenAPI 文档 / SDK / CLI 帮助 / MCP 工具面，产出**能力面清单**（端点/命令/工具 × 读写分级 read/write/danger），圈定插件命令面：

```bash
# 目标产品探测属执行域；30s 超时
curl -s --max-time 30 "https://api.example.com/v3/api-docs" -o /tmp/opencode/openapi.json
python3 -c "import json;d=json.load(open('/tmp/opencode/openapi.json'));print(len(d.get('paths',{})),'paths')"
```

写操作默认**不**进命令面（Spec 明确要求才收录并标注）。提交：

```bash
grape git add -A && grape git commit -m "feat(#$ISSUE_NUMBER): 能力面分析清单（读写分级）"
```

## Step 3 · 安全命令集（一竖切片：命令面 + 安全声明）

按 `references/plugin-manifest-spec.md` §commands：只读优先、exec 白名单、credential spec（required/inject/scope/expiry）。
> ⚠️ 本章节为初稿；#1090（D1-a 协商）结论发布后修订运行时协商措辞。

```bash
grape git add -A && grape git commit -m "feat(#$ISSUE_NUMBER): 安全命令集（只读优先+exec白名单+credential spec）"
```

## Step 4 · 封装 manifest（一竖切片：plugin.json + SKILL.md）

按 spec 产出 `plugin.json`（adapters/credentials/commands/params/permissions/compat）+ 配套 `SKILL.md`（使用知识 + `plugins:` 软引用）+ 可选薄 `scripts/`。全部命令 `timeout` 必填；`compat.engines` 按形态口径声明（cli/http 全 6 引擎；mcp 限 codex）。

```bash
grape git add -A && grape git commit -m "feat(#$ISSUE_NUMBER): 封装 manifest（plugin.json + SKILL.md）"
```

## Step 5 · 免凭据自测（必做，不持凭据）

- **方法名探测**：http 型对 `GET /` 或 OpenAPI 声明的只读端点发探测请求——404/405 = 路由存在性与预期一致；cli 型 `--help` 验证 binary 可用。
- **401 分层**：无凭据请求应得 401/403（而非 5xx）——证明鉴权注入位正确。
- 结果记入 PR Evidence；探测失败 → 修 manifest 后重测，不带病交棒。

## Step 6 · 自检（建 PR 前必做）

对照 spec「上架前自检清单」逐项核对：manifest 必填字段 / 命令-adapters 引用一致 / 无凭据明文 / permissions 域覆盖 / SKILL.md frontmatter 一致。不通过 → 修后再建。

## Step 7 · 建 PR + Issue 评论（必做）

```bash
grape git push origin "feat/issue-$ISSUE_NUMBER"
grape git-repo pulls create --owner "$REPO_OWNER" --repo "$REPO_NAME" \
  --json '{
    "title": "feat: #'"$ISSUE_NUMBER"' plugin {name} 封装（plugin-creator）",
    "head": "feat/issue-'"$ISSUE_NUMBER"'",
    "base": "'"$GRAPE_WORK_BRANCH"'",
    "body": "## Summary\n\n{能力面清单 + manifest 树}\n\n## Evidence\n- Before: {无插件/探测失败}\n- After: {免凭据自测通过记录}\n\n## Merge Danger\n**Door:** two-way\n**Blast Radius:** {新增插件包，不影响既有技能}",
    "related_issue_nums": ["'"$ISSUE_NUMBER"'"],
    "auto_close_issues": true
  }' --json-out
grape git-repo issues comments create --owner "$REPO_OWNER" --repo "$REPO_NAME" \
  --number "$ISSUE_NUMBER" \
  --json '{"body": "[Coding Agent] 插件 {name} 已封装：adapters {n} 条 / commands {m} 条（只读优先），PR #{pr} 待 plugin-tester 契约校验。"}'
```

> ⚠️ 关联字段用 `related_issue_nums`（Issue 号数组）；报错按 CLI 契约删减字段（保留 title/head/base）。

## Step 8 · A2A 交办 plugin-tester（必做）

```bash
grape scenes detail --scene_id "$GRAPE_SCENE_ID" --json-out   # 确认 qa 节点存在
grape a2a handoff --json '{
  "agent": "qa",
  "payload": {
    "repository": "'"$REPO_FULL_NAME"'",
    "account": "'"$ACCOUNT"'",
    "issue_number": '"$ISSUE_NUMBER"',
    "pr_number": '"${PR_NUMBER:-0}"',
    "context": "插件 {name} 已封装（PR #{'$PR_NUMBER'}，含免凭据自测 Evidence）。请做 L0 静态校验 + 契约校验 + 免凭据自检 + 引擎路由实测。"
  }
}' --json-out
```

- 场景无 qa 节点 → 评论说明，不 A2A。

## Step 9 · 任务完成流程（必做）

按 SKILL「任务完成流程」调用 `grape tasks complete`（next_step=`a2a_qa`）。`already:true` 忽略，结束任务。

---

## 错误排查速查

| 现象 | 处理 |
|------|------|
| `No such command 'X'` | 命令名错，核对 grape-cli-reference.md；仍不确定 `grape commands <关键词>` |
| `unknown request field(s)` | `--json` 字段越界，看对应命令 Body fields 删多余 |
| OpenAPI 拉取超时 | 判定失败；换镜像文档或评论说明阻塞，不无限重试 |
| 探测 5xx | 产品侧问题；记录 Evidence，交 tester 实测兜底 |
| 401/403 | 说明凭据失效/需 `grape_`，不换 token |

## 明确禁止

- ❌ 无读写分级直接全量暴露命令面。
- ❌ 凭据明文进 manifest/注释/评论/测试记录。
- ❌ 自测持产品真实凭据（本技能只免凭据探测）。
- ❌ 建 PR 前不自检；直接上架（plugin-publish 职责）。
- ❌ 裸 `git`（一律 `grape git`）；硬编码 PR base。
- ❌ 不因"等待"跳过收尾（tasks complete）。
