# 开源前置增量检查（Pre-PR Release Check）

> 目的：把「开源规范文档」中与**每次提交相关**的检查抽成**增量版清单**，在创建 PR / 推送 PR 分支前执行。
> 权威来源：仓库开源前置规范（`opensource-release-prep-guide.md` 同源规则），本文只取其中"每次提交都该做"的子集。

## 0. 检查范围（红线，先读）

- **只检查本次改动**：`origin/$WORK_BRANCH...HEAD` 的 diff 与 `git status --porcelain` 的待提交文件。
- **禁止**（防止钻牛角尖）：
  - ❌ 跑全历史 grep（`git rev-list` 全量扫描）/ `gitleaks --all` / `trufflehog` 全仓库模式
  - ❌ 执行 `git filter-repo` 或任何历史重写
  - ❌ 翻看/评审历史提交（基线分支上别人已提交的内容不是本次责任）
  - ❌ 因"历史里也有敏感信息"而阻塞本次 PR——历史问题**不属于本次检查范围**
- **历史问题处理**：若增量检查途中**顺带**发现历史中存在敏感信息，只在 Issue/PR 评论中提示一句「历史提交中可能存在 X，建议人工评估开源前清洗」，然后**继续本次流程**，不展开处理。
- **发现即修复**：本次 diff 命中的问题必须修复后重扫，修复不了不得建 PR / 不得 push。

## 1. 无关内容拦截（`git add` 之前，必做）

**为什么**：runbook 默认 `grape git add -A` 会把工作区所有文件一锅端——运维脚本、本地验证脚本、日志都会混进 PR。

**怎么做**：add 之前先看待提交清单：

```bash
grape git status --porcelain
```

逐文件对照两张表：

**A 表 · 黑名单（不 add，也不进 commit）**：

| 模式 | 示例 |
|------|------|
| 运维/部署脚本 | `deploy*`、`ops/`、`run_*.sh`、`restart*` |
| 本地验证/临时脚本 | `*check*.sh`、`*verify*.sh`、`*audit*.py`、`test_本地*`（一次性验证产物，非正式测试） |
| 临时目录与日志 | `temp/`、`tmp/`、`*.log`、`*.tmp`、`debug*` |
| 真实配置/凭据文件 | `.env`、`.env.*`（非 `.example`）、`configs/` 下真实值文件、`*.pem`、`*.key`、`secrets*` |
| 本地 IDE/环境残留 | `.idea/`、`.vscode/`、`*.swp`、`.DS_Store`、`node_modules/`、`__pycache__/` |
| 与 Issue 无关的改动 | 任何在 Issue/方案/审查意见里找不到出处的文件 |

**B 表 · 白名单（放行）**：

`src/` 源码、`docs/issue-N/` 文档、`tests/` 正式测试、`*.example` 示例配置、CI 配置（`.gitlab-ci.yml`、`.github/`）、`README`/`LICENSE` 等仓库级文档（若属于本次需求）。

**判断口诀**：这个文件是 Issue 需求（或审查意见修复）的一部分吗？不是就不进。

**命中 A 表的处理**：
1. 改为**逐文件 add**（只 add B 表内与需求相关的文件）：
   ```bash
   grape git add <文件1> <文件2> ...   # 只加白名单内的需求相关文件
   ```
2. 若该类文件会反复出现（`temp/`、`*.log` 等）→ 在 `.gitignore` 补规则，**`.gitignore` 的这次修改本身算需求相关，可以提交**；
3. 在 PR body「改动」一节说明拦截了哪些文件及原因。

## 2. 敏感信息扫描（commit 之后、push/建 PR 之前，必做）

**只扫本次 diff 的新增行**，七类模式全量覆盖（源自规范 §1.1）：

```bash
# 增量敏感扫描：只看本次分支相对基线新增的内容
grape git diff origin/"$WORK_BRANCH"...HEAD | grep -nE '^\+' | grep -inE \
  '(ghp_[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_-]{10,}|oauth2:|AKIA[A-Z0-9]{16}|\
BEGIN (RSA|OPENSSH|EC) PRIVATE KEY|\
password[[:space:]]*[:=][[:space:]]*["'"'"']?[^$"'"'"' ]{4,}|\
passwd[[:space:]]*[:=]|\
192\.168\.|10\.[0-9]+\.[0-9]+\.|172\.(1[6-9]|2[0-9]|3[01])\.|\
\.intra[:/]|\.local[:/]|\
internal-npm|internal-pypi' \
  && echo ">>> ⚠️ 命中敏感模式，逐条核验" \
  || echo ">>> OK: 增量敏感扫描 0 命中"
```

命中后的处理：

| 命中类型 | 处理 |
|----------|------|
| token/密钥/密码 | 必须改掉：环境变量注入 / `.example` 占位 / 删除，**修复后重扫**；真实凭据**已进 commit** → 改代码后新 commit 覆盖，并在评论提醒人工吊销轮换 |
| 内网 IP/内部域名 | 改占位（`127.0.0.1` / `example.com`）；若该文件本属 A 表（如部署脚本）→ 回 §1 拦截 |
| 误报（如示例文档里的 `192.168.0.1` 说明文字） | 逐条人工判断，确认无泄露即可放行，PR body 注明 |

> 注意：`$WORK_BRANCH` 从 `/tmp/work_branch_${ISSUE_NUMBER}.txt`（runbook Step 0 落盘，按 Issue 隔离防并发覆盖）读取，不要凭印象写基线名。
> 误报是正常的——grep 命中 ≠ 泄露，**逐条核验后下结论**，不要见命中就恐慌回滚。

## 3. 收尾核验（建 PR 前最后一遍）

```bash
# ① 变更文件清单：每个文件都能在 Issue/方案/审查意见里找到出处
grape git diff --name-only origin/"$WORK_BRANCH"...HEAD

# ② 提交清单：确认没有夹带无关 commit
grape git log --oneline origin/"$WORK_BRANCH"..HEAD
```

- ① 中任一文件找不到出处 → 回 §1 处理（移出提交或说明理由）。
- ② 中出现非本次需求的 commit → 说明原因；无法解释的无关 commit 不得随 PR 合入。

- **触发时机（对应 runbook 卡点）**：add 前 §1 → push / 建 PR 前 §2 → 建 PR 前最后一遍 §3 → `tasks complete` 时 §4。
- 5 轴自审查见 `references/code-review-and-quality.md`，与本检查并列。

## 4. 汇报口径（对账）

检查结果必须进入 `grape tasks complete` 的 `actions[]`，格式固定：

```
"pre-pr-check: 敏感扫描0命中(N条误报已核验), 拦截无关文件M个"
```

- N/M 为真实数字（0 也要写 0），不写即视为未执行检查。
- 若检查发现并修复了问题，`conclusion` 里补充一句修复说明。

## 5. 与 5 轴自审查的关系
本清单与 `code-review-and-quality.md` 的 5 轴审查是**并列关系，不是替换**：
- 5 轴审：正确性 / 可读性 / 架构 / 安全 / 性能——代码**质量**
- 本清单：无关内容拦截 / 增量敏感扫描 / 夹带核验——提交**卫生**

**两条都通过才允许建 PR（场景 A）或 push（场景 B）**。
