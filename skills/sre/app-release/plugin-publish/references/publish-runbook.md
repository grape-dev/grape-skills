# plugin-publish 执行走查表（runbook）

> 环境变量：`$REPO_OWNER`/`$REPO_NAME`/`$ISSUE_NUMBER`/`$REPO_FULL_NAME`。owner 只用 `$REPO_OWNER`。
> 防抖纪律：一条命令取到即继续；命令失败先看完整错误；不重复相同命令试错。

---

## Step 0 · 前置（必须最先）

```bash
grape --version                       # >= 0.3.2，否则按 grape-cli-installation.md 自装
grape refresh
echo "token=${GRAPE_SESSION_TOKEN:+ok} owner=$REPO_OWNER repo=$REPO_NAME issue=$ISSUE_NUMBER"
grape tasks current --json-out
grape git config user.name  "$BOT_USERNAME"
grape git config user.email "$BOT_USERNAME@noreply.git.com"
```

## Step 1 · QA 门控确认（必做，无通过报告不发布）

```bash
grape git-repo issues comments list --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" --json-out
```

在评论中检索 `[QA Agent] ✅ 测试通过`（plugin-tester 报告）。未找到 → Issue 评论说明「缺 QA 通过报告，不发布」并终止（不越权、不补测）。

## Step 2 · 上架材料组织

清单（缺一即回 coding 补齐）：

| 文件 | 要求 |
|------|------|
| `plugin.json` | 终版 manifest：必填字段齐全、version 为本次发布 semver |
| `SKILL.md` | 使用知识；frontmatter 与 manifest 一致 |
| `scripts/` | 可选，仅薄 adapter |
| `CHANGELOG.md` | 本次版本变更记录（首版含能力面摘要） |

## Step 3 · 打包 + 校验

```bash
VERSION=$(python3 -c "import json;print(json.load(open('plugin.json'))['version'])")
NAME=$(python3 -c "import json;print(json.load(open('plugin.json'))['name'])")
zip -r "${NAME}-v${VERSION}.zip" plugin.json SKILL.md CHANGELOG.md scripts 2>/dev/null || zip -r "${NAME}-v${VERSION}.zip" plugin.json SKILL.md CHANGELOG.md
# 复扫：凭据明文零容忍（AK/SK 形态、token 字符串）
python3 - <<'EOF'
import zipfile, re, sys
pat = re.compile(r"(AKIA[0-9A-Z]{16}|(?i)(access[_-]?key|secret[_-]?key|token|password)\s*[:=]\s*['\"][A-Za-z0-9/+=_\-]{16,})")
bad = []
with zipfile.ZipFile(sys.argv[1]) as z:
    for n in z.namelist():
        for i, line in enumerate(z.read(n).decode('utf-8', 'ignore').splitlines(), 1):
            if pat.search(line):
                bad.append(f"{n}:{i}")
print("CLEAN" if not bad else "LEAK: " + ", ".join(bad))
sys.exit(1 if bad else 0)
EOF
```

- 复扫不干净 → 立即终止并打回 coding（凭据明文进包 = 红线），不发布、不删证据。

## Step 4 · 上架 / 登记

- **材料就绪登记**：ZIP 物化到 Issue 产物，Issue 评论报告（含版本、校验结论、QA 报告引用）。
- **插件市场线上通道**：依赖 #1089/#1090（五类挂点接入 / Prompt 能力清单）合入；未就绪前维持「材料就绪」边界，通道就绪后按市场 API 扩展本步骤（M3 里程碑）。
- 仓库级技能资产通道（如平台要求同型登记）参照 `skills upload` 契约（见 grape-cli-reference.md §2.3）。

```bash
grape git-repo issues comments create --owner "$REPO_OWNER" --repo "$REPO_NAME" \
  --number "$ISSUE_NUMBER" \
  --json '{"body": "[SRE Agent] ✅ 插件 {name} v{ver} 上架材料就绪：打包校验通过（凭据明文零容忍复扫 CLEAN），QA 报告已引用。市场线上发布通道待 #1089/#1090 合入后启用。"}'
```

## Step 5 · 版本管理（semver 纪律）

- 新版本 bump：修复 → PATCH；新增命令/adapter → MINOR；不兼容（命令删除/参数变更/凭据语义变化）→ MAJOR。
- 主版本不兼容 → 拒绝原地升级（D8），报告提示走新版本安装。
- 版本号以 plugin.json 为唯一事实源，CHANGELOG 同步。

## Step 6 · 认证位申请（可选，人工审核）

- 满足条件（QA 通过 + 权限声明完整 + 作者/命名空间归属清晰）→ Issue 评论发起认证申请（D5 双轨），**不自动通过**。
- 申请材料：测试报告引用 + permissions 摘要 + 能力面说明。

## Step 7 · 下架流程（按需）

- 核对下架诉求来源与 `@owner` 命名空间归属 → 执行下架登记 → Issue 评论报告（原因 + 生效范围）。

## Step 8 · 任务完成流程（必做）

按 SKILL「任务完成流程」调用 `grape tasks complete`（next_step=`reply_comment`）。`already:true` 忽略，结束任务。

---

## 错误排查速查

| 现象 | 处理 |
|------|------|
| 缺 QA 通过报告 | 终止并评论说明，不发布 |
| 复扫 LEAK | 红线：终止 + 打回 coding，不删证据 |
| zip 缺文件 | 回 coding 补材料，不代写 |
| `No such command 'X'` | 核对 grape-cli-reference.md；仍不确定 `grape commands <关键词>` |
| 401/403 | 说明凭据失效/需 `grape_`，不换 token |

## 明确禁止

- ❌ 无 QA 门控强行上架。
- ❌ 凭据明文进 ZIP/评论/日志。
- ❌ 跳版本 / 混装多插件。
- ❌ 篡改或代写测试报告。
- ❌ 裸 `git`（一律 `grape git`）。
- ❌ 不因"等待"跳过收尾（tasks complete）。
