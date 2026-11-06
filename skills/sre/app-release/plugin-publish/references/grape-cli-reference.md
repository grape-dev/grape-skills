# grape CLI 参考（plugin-publish 子集）

> 本文件是 **grape CLI 命令契约**（v0.3.x，经 `grape commands` 核对）。平台交互一律走 grape CLI。

## 1. 认证（自动，无需配置）

`grape` 自动读取服务端注入的 `$GRAPE_SESSION_TOKEN`——**严禁**寻找/读取其他 token 用于 grape 命令。

## 2. 命令子集（本技能真实使用）

### 2.1 上下文与 QA 门控

```bash
grape tasks current --json-out
grape git-repo issues comments list --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" --json-out
```

- 检索 `[QA Agent] ✅ 测试通过`（plugin-tester 报告）作为发布前置。

### 2.2 发布报告评论

```bash
grape git-repo issues comments create --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" \
  --json '{"body": "[SRE Agent] ✅ 插件 {name} v{ver} 上架材料就绪：{校验结论}"}'
```

### 2.3 仓库级资产登记通道（按需）

```bash
grape skills upload --file "{name}-v{ver}.zip" --agent_type sre --scope repo --json-out
grape skills list --q "{name}" --json-out
grape skills detail --skill_id {id} --json-out
```

- `skills upload` 必填 `--file`；`--agent_type`/`--scope`/`--repo`/`--category_id` 可选。
- 插件市场线上发布通道（D5/D11）依赖 #1089/#1090 合入，就绪前以材料就绪登记为边界。

### 2.4 A2A（上游回执按需）与任务收尾

```bash
grape scenes detail --scene_id "$GRAPE_SCENE_ID" --json-out
grape tasks complete --json '{"result_text": "{结论}", "next_step": "reply_comment", "actions": ["..."], "conclusion": "{...}", "artifacts": ["..."], "issue_summary": "{...}"}'
```

- `already:true` 返回属正常（任务已终态），忽略并结束。
