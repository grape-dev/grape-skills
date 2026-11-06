# grape CLI 参考（plugin-creator 子集）

> 本文件是 **grape CLI 命令契约**（v0.3.x，经 `grape commands` 核对）。平台交互（评论 / PR / A2A / 任务）一律走 grape CLI。目标产品（被封装产品）的 OpenAPI / CLI 探测调用不属平台交互（curl / 原生命令，30s 超时）。

## 1. 认证（自动，无需配置）

`grape` 自动读取服务端注入的 `$GRAPE_SESSION_TOKEN`——**严禁**寻找/读取其他 token 用于 grape 命令。

## 2. 命令子集（本技能真实使用）

### 2.1 上下文与 Spec

```bash
grape tasks current --json-out
grape issues detail --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" --json-out
grape git-repo issues comments list --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" --json-out
```

### 2.2 git（特性分支逐切片提交）

```bash
grape git config user.name  "$BOT_USERNAME"
grape git config user.email "$BOT_USERNAME@noreply.git.com"
grape git add -A && grape git commit -m "feat(#$ISSUE_NUMBER): {切片} 实现"
grape git push origin "feat/issue-$ISSUE_NUMBER"
```

### 2.3 PR 与评论（Step 7）

```bash
grape git-repo pulls create --owner "$REPO_OWNER" --repo "$REPO_NAME" \
  --json '{"title": "feat: #'"$ISSUE_NUMBER"' plugin {name} 封装", "head": "feat/issue-'"$ISSUE_NUMBER"'", "base": "'"$GRAPE_WORK_BRANCH"'", "body": "## Summary\n\n{...}\n\n## Evidence\n- After: {...}\n\n## Merge Danger\n**Door:** two-way", "related_issue_nums": ["'"$ISSUE_NUMBER"'"], "auto_close_issues": true}' --json-out

grape git-repo pulls get --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$PR_NUMBER" --json-out
grape git-repo issues comments create --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" \
  --json '{"body": "[Coding Agent] {结论}"}'
```

- 关联字段用 `related_issue_nums`（Issue 号数组，非 owner/repo#N）。

### 2.4 A2A 交棒（Step 8）

```bash
grape scenes detail --scene_id "$GRAPE_SCENE_ID" --json-out   # 确认 qa 节点存在
grape a2a handoff --json '{"agent": "qa", "payload": {"repository": "'"$REPO_FULL_NAME"'", "account": "'"$ACCOUNT"'", "issue_number": '"$ISSUE_NUMBER"', "pr_number": '"${PR_NUMBER:-0}"', "context": "{交棒说明}"}}' --json-out
```

### 2.5 任务收尾（Step 9）

```bash
grape tasks complete --json '{"result_text": "{结论}", "next_step": "a2a_qa", "actions": ["..."], "conclusion": "{...}", "artifacts": ["..."], "issue_summary": "{...}"}'
```

- `already:true` 返回属正常（任务已终态），忽略并结束。
