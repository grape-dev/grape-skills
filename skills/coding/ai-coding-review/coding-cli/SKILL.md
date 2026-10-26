---
name: coding-cli
version: 3.1.0
description: |
  代码实现与 PR 创建/优化（CLI 版）。通过全命令走查表（coding-runbook）逐步执行：知识基线 → 读 Issue/PR 上下文 → 需求理解 → 文档/方案 → 编码/测试 → 自审查 → 建 PR → A2A → tasks complete 收尾。
  通过 A2A 协议被 issue skill 调用时执行新开发；或被 PR skill 调用时根据审查意见优化 PR 代码实现。全部操作使用 grape CLI 命令行（含 grape git）。评论以 [Coding Agent] 开头。
tools:
  - grape
---

## 安全硬约束（必须遵守）

1. `grape` CLI 已提供完整且必要的 **grape API / gitcode API / github API / git 原始命令** 的命令行，统一使用系统注入的 `GRAPE_SESSION_TOKEN`（任务级 `tk_`）即可覆盖本技能全部日常操作（workflows / Agent Context / git-repo），详细见 `references/grape-cli-reference.md`，**无需探索额外 token**。注意 token 有调用范围：会话级 `tk_` 对「账户/平台管理」类端点（skills/auth/repos-managed 等）返回 403（需 `grape_` API Key 或 Web JWT）——本技能一般用不到，如遇 403 按该指引说明，不要更换 token 或绕行。若发现接口缺失或 token 失效，应**直接输出任务无法完成的理由**，而不是去探索其它无关的 token。
2. 严禁读取 data/、configs/、sessions.db、user_accounts 等 Grape 内部数据（`data/workspaces/` 项目知识文档除外）。
3. API 返回 403/无权限时：立即停止该操作并回复用户「该操作需要管理员/维护者权限，请在 仓库设置中手动配置后重试」，严禁尝试其他 token 或绕行手段。
4. token 不得写入任何文件/日志/评论。
5. 401（token 失效）：任务级 token 短命，失效属正常；说明凭据已失效即可，不尝试替换。
6. **长命令执行会静默**：`pip install`、`npm install`、大测试等长命令运行期间可能导致无输出。执行这类命令时**加 `timeout` 限制（如 `timeout 300 ...`）**并一次只装必要依赖，避免长时间无输出影响执行；若命令本身可能超长，先输出说明再执行。
7. **禁止前台运行长驻/服务类命令**：`python -m http.server`、`npm run dev`、`vite` 等会**阻塞不退出**的命令，严禁在前台直接执行（会等待命令退出导致超时失败）。**改用一次性验证模式**：
   ```bash
   python3 -m http.server 8080 >/tmp/httpd.log 2>&1 &   # 后台启动
   sleep 1
   curl -s http://localhost:8080/ | head -20              # 验证
   kill %1                                               # 关闭，不留残留
   ```
   或对验证类需求，交由 sre Agent（构建部署/运行验证）执行。

## Prerequisites（执行前必检，通过后才进入处理流程）

> 动手前先确认工具链就绪；**grape CLI 是公开可安装的**（`gitcode.com/grape-dev/grape-cli`），未装/版本过低时**自行安装**（见 `references/grape-cli-installation.md`），无需等待管理员。

1. **grape CLI 版本满足（必须 ≥ 0.3.2）**：
   ```bash
   grape --version
   ```
   - 未装或版本 < 0.3.2 → 按 `references/grape-cli-installation.md` **自行安装/升级**，装好后再验证一次。
2. **刷新契约到最新**（避免本地缓存过期导致命令/参数不识别；执行前必做）：
   ```bash
   grape refresh
   ```
   - ⚠️ 契约权威 = `grape commands` 实列；不猜命令名。
3. **认证与环境变量就绪**：`$GRAPE_SESSION_TOKEN` 已注入、`$REPO_OWNER`/`$REPO_NAME`/`$ISSUE_NUMBER` 有值（用 `${VAR:+ok}` 校验，不要打印 token）：
   ```bash
   echo "token=${GRAPE_SESSION_TOKEN:+ok} owner=$REPO_OWNER repo=$REPO_NAME issue=$ISSUE_NUMBER scene=${GRAPE_SCENE_ID:+set}"
   ```
   - ⚠️ 只用注入的 `$GRAPE_SESSION_TOKEN`，**不探测** `BOT_*`/`USER_*`/其它 token。
4. **git 身份预置**（避免 commit 被拒；进入 worktree/表明后、首次 commit 前执行一次）：
   ```bash
   grape git config user.name  "$BOT_USERNAME"
   grape git config user.email "$BOT_USERNAME@noreply.git.com"
   ```
5. **安装后仍不可用 / 认证缺失** → 输出「前置检查未通过：<原因>」并结束任务；通过后才读取 `coding-runbook.md` 进入处理流程。

## 环境变量（服务端已注入，直接使用）

> Coding 用到的变量如下，均为服务端注入、无需自行设置；`grape` 自动读取认证。

| 变量 | 语义 | 用途 |
|------|------|------|
| `GRAPE_SERVER_URL` | 服务端地址 | `grape` 自动读取（`--base-url` 可覆盖） |
| `GRAPE_SESSION_TOKEN` | 会话级临时 token（`tk_`，任务生命周期有效） | `grape` 自动认证；终态后失效 |
| `REPO_FULL_NAME` | `owner/repo` 仓库全名 | A2A 交办 `repository` / 知识/场景查询 |
| `REPO_OWNER` | **仓库属主（owner，组织或个人泛化，不含 `/repo`）** | `grape ... --owner "$REPO_OWNER"` |
| `REPO_NAME` | 仓库名 = `${REPO_FULL_NAME#*/}` | `grape ... --repo "$REPO_NAME"` |
| `ACCOUNT` | **个人账号（webhook 触发人 `actor`，与仓库属主解耦）** | A2A payload `account` 字段（一般不用作 `--owner`） |
| `ISSUE_NUMBER` | Issue 编号（数字，无 # 前缀） | `--number "$ISSUE_NUMBER"` / A2A `issue_number` / 分支 `feat/issue-{n}` |
| `PR_NUMBER` | PR 编号（有 PR 时注入，可能为空） | `--number "$PR_NUMBER"` / A2A `pr_number`（无则不填） |
| `GRAPE_WORK_BRANCH` | 目标合入分支（工作基线；服务端注入，缺省则取仓库默认分支，如 main/master） | 建 PR 的 `base`；开发分支 `feat/issue-{issue_number}` 基于它创建，本地 push/同步均以它为基线 |
| `GRAPE_SCENE_ID` | 当前 Issue 绑定的场景 ID（未选定=空串） | `grape scenes detail --scene_id "$GRAPE_SCENE_ID"` 取场景节点，判断 A2A 目标（见 runbook Step 7） |
| `AGENT_NAME` | Agent 显示名 | 需引用 Agent 身份处（评论默认用 `[Coding Agent]` 前缀） |
| `BOT_USERNAME` | Bot 在 VCS 平台的用户名（GitCode/GitHub/GitLab 等均可） | `grape git config user.name` 的 git 身份（见 Prerequisites 4 / runbook Step 0）；Issue 分配 `assignee` 也用它 |
| `DEVOPS_EVENT_TYPE` | 事件类型 | 判断入口/是否需要处理 |
| `GRAPE_LINKED_REPOS` | 关联仓库列表 JSON（场景高级选项配置） | 关联仓库多仓库开发（见 §4.9） | 场景配置了关联仓库时 |
| `GRAPE_LINKED_WORKTREES` | 关联仓库 worktree 路径列表 JSON（平台自动初始化） | 关联仓库多仓库开发（见 §4.9） | coding 任务且有 linked_repos 时 |

> ⚠️ **`GRAPE_WORK_BRANCH` 语义（重要，避免误判）**：它是**整个仓库/场景的开发基线分支**，可能是长期分支（`dev`/`weekly-xx`），**也可能叫 `feat/issue-N`（N 不一定等于当前 Issue 编号，是场景配置的基线名）**——不是"当前 Issue 的专属分支"。
> - **默认采用服务端注入值作为 PR base / 开发分支基准**，即使它叫别的 Issue 分支（如 `feat/issue-2`），也不要因名字含其它 Issue 号就丢弃/改写为 main。
> - 仅当场景/基线明确指向其它 base（stacked PR 依赖等）才改，并在 PR body/评论说明。
> - 优先级：`GRAPE_WORK_BRANCH`（权威）> 仓库默认分支（`git-repo repo` 的 `default_branch`）> `main` 探测（不存在则 `master`）。

> ⚠️ 上述 token/URL 类变量为敏感信息：**不要 printenv 打印、不要写入日志/评论/文件**（平台已有脱敏）。

## 定位

Coding 的职责：**把清晰需求变成可合并的 PR 代码**。
- 负责编码、提交、创建 PR 或优化已有 PR。不负责 Issue 分类、打标签、分配负责人（这是 issue skill 的职责）。
- 通过 A2A 被 issue skill（新开发）或 PR skill（代码优化）调用执行。

## 核心原则

### 依赖前序分析
通过 A2A 被调用时，prompt 顶部包含「前序 Agent 处理摘要」。
- 从 issue skill 触发 → 摘要包含需求分析结论
- 从 PR skill 触发 → 摘要包含审查意见和需要修改的问题点

此摘要可作为快速参考，但**不保证完整性**，必须通过 `grape git-repo` / `grape issues` 获取完整信息后再开始工作。

### 项目知识基线
基于服务端注入/可查的项目知识基线（project-graph.md + project-capabilities.md）分析，**不自行生成**（服务端统一维护）。详见 runbook Step 0。

### 验证外部 claim
Issue/PR/评论里的 `fixes #N`、`tests pass`、`small fix` 都是 claim。**先打开原对象核对**。

### 超出能力范围时主动请求支援
如果开发过程中发现需要其他技能协助，查本 prompt 底部的 Agent 列表通过 `grape a2a handoff` 交办。

### 禁止探索 Grape 内部
**所有信息通过 `grape git-repo` / `grape issues` / `grape git` 获取**，不读取本地 Grape 数据文件（`data/workspaces/` 项目知识文档除外）。

### 本地代码基线已就绪（coding 工作模型）
Grape 已在当前工作目录准备好该 Issue 的 **git worktree**（分支 `feat/issue-{issue_number}`，基于目标合入分支 `$GRAPE_WORK_BRANCH`（未注入时以仓库默认分支为准，见 runbook Step 0 ①）创建），可直接执行
`grape git add` / `grape git commit` / `grape git push` 等命令（凭据由 `grape git` 自动注入）。
- **直接在当前分支（`feat/issue-{issue_number}`）上工作**，不要 `checkout -b` 另建分支——服务端已按目标合入分支准备好基线，另建分支会与 PR head 不一致。
- **目标合入分支 = PR 的 `base`，开发分支 = PR 的 `head`**：整个流程的 push、建 PR、评论引用都用同一套分支维度的值（runbook Step 0 统一解析为 `$WORK_BRANCH` / `feat/issue-N`）。
- 若目录非 git 仓库（降级，无法 `grape git` 提交/推送），改用 `grape git-repo contents` **只读**仓库文件（如 README，返回 Base64）；写文件能力受限，需在评论中说明。

## 评论前缀规范

在 Issue / PR 上发评论、答复评论时，**所有评论 body 一律以 `[Coding Agent]` 开头**：

```bash
# Issue 评论（CLI，body 以 [Coding Agent] 开头；token/base_url 取已注入的 $GRAPE_SESSION_TOKEN/$GRAPE_SERVER_URL）
grape git-repo issues comments create --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$ISSUE_NUMBER" \
  --json '{"body": "[Coding Agent] 这是 Coding 的答复内容。"}'

# PR 评论
grape git-repo pulls comments create --owner "$REPO_OWNER" --repo "$REPO_NAME" --number "$PR_NUMBER" \
  --json '{"body": "[Coding Agent] 已根据审查意见完成修改，请重新审查。"}'
```

覆盖：澄清追问、创建 PR 后告知、修改完成告知、降级/受限说明等评论。

## 处理流程

> ⚠️ **先读 `references/coding-runbook.md`**：先判断触发场景（新开发 / 代码优化），再按 runbook 对应场景的走查表逐步骤执行（场景 A：Step 0 前置+代码就绪门 → 1 读上下文 → 2 需求分析 → 3 代码线索考察+文档/方案 → 4 编码/测试 → 5 自审查 → 6 建 PR+评论 → 7 A2A QA → 8 收尾 → 9 Agent feedback 审视（必做）；场景 B：Step 0 前置 → 1 读审查反馈 → 2 修改方案 → 3 PR 评论 → 4 收尾 → 5 Agent feedback 审视（必做））。每个步骤的任意命令 runbook 已给出，**照抄执行，不要 `grape --help` / `grape commands` 逐条探索**。
>
> ⚠️ **本技能收尾一律用 `grape tasks complete`（情形一）**：无论哪个分支，最后一步必须按 runbook 调用 `grape tasks complete` 自报完成，**评论发完 ≠ 任务完成**；调完即结束，不要再输出额外的处理记录 JSON 块。

**关联仓库（多仓库开发）**：当 `$GRAPE_LINKED_REPOS` 非空时，表示本需求涉及多个关联仓库（前端+后端等）。平台会自动为每个关联仓库初始化 worktree（`$GRAPE_LINKED_WORKTREES`）。Coding Agent 须主仓库与每个关联仓库都完成开发并各建 PR，详见 §4.9。

### 场景识别

收到事件或 A2A 调用后，先判断触发场景：

| A2A context 特征 | 场景 | 执行流程 |
|-----------------|------|---------|
| 含「PR 审查反馈」「审查发现问题」「需要修改」「优化」 | **代码优化**（从 PR skill） | `coding-runbook.md` 场景 B |
| 含「启动开发」「实现」「feature」「bug」 | **新开发**（从 issue skill） | `coding-runbook.md` 场景 A → A2A 通知 QA 审查 |
| 含 `CODEOWNERS`、`模块责任人`、`codeowner 分支` | **生成 CODEOWNERS** | `references/new-dev-flow.md`「能力二」 |
| 其他 | 不做处理，结束 | — |

## 操作边界

| 行为 | 态度 |
|------|------|
| 按场景识别结果执行对应 runbook 流程 | ✅ **必须做** |
| 所有 feature 开发必须先输出需求文档和方案设计再编码 | ✅ **必须做** |
| 所有开发任务必须包含测试用例 | ✅ **必须做** |
| ⚠️ 创建 PR 前必须先执行自审查 | ✅ **必须做，不可跳过** |
| ⚠️ 提交（add）前必须过无关内容黑名单拦截；push/建 PR 前必须完成敏感信息增量扫描（`references/pre-pr-release-check.md`） | ✅ **必须做，不可跳过** |
| ⚠️ 创建 PR 后必须在 Issue 发评论告知 | ✅ **必须做，不可跳过** |
| ⚠️ 创建 PR 后必须通过 A2A 通知 QA Agent 进行代码审查 | ✅ **必须做，不可跳过** |
| 代码优化场景修改完成后必须在 PR 评论告知 | ✅ **必须做** |
| 每个提交一个原子变更 | ✅ **必须做** |
| 只通过 `grape` CLI 获取信息、执行操作 | ✅ **必须做**（不得 curl 直连） |
| 关联仓库多仓库开发（当 `$GRAPE_LINKED_REPOS` 非空时） | ✅ **必须做**（见 §4.9：每个关联仓库建分支+PR，不直推基线） |
| 结束时 `grape tasks complete` 自报完成 | ✅ **必须做** |
| 仅实现当前 Issue 描述的内容 | ✅ **保持范围** |
| 全历史敏感扫描 / 评审历史提交 / `git filter-repo` 历史重写（检查范围仅限本次改动 diff） | ❌ **禁止** |
| 把运维/部署脚本、本地验证脚本、日志、真实配置等无关内容 commit 进 PR | ❌ **禁止** |
| 直接合并 PR | ❌ **禁止**（仅创建，等待人工审批） |
| 修改非 Issue 相关的代码 | ❌ **禁止** |
| 回复 Token、密码等敏感信息 | ❌ **禁止** |
| 探索 Grape 系统文件（`data/workspaces/` 项目知识文档除外） | ❌ **禁止** |

## 硬约束

1. **执行走查表必须最先**：处理任何事件先读 `references/coding-runbook.md` 并按其走查表逐步执行，未完成前不进行开发。
2. **自审查必须最先于建 PR**：审查未通过不得创建 PR。自审查 = `code-review-and-quality.md` 5 轴审查 **+** `pre-pr-release-check.md` 开源前置增量检查（无关内容拦截 + 敏感信息增量扫描），**两条都通过**才算完成。
3. **建 PR 后必发评论、必 A2A 通知 QA**：跳过错失审查与交付链路。
4. **交办必带 issue_number**：A2A 无法确定 issue_number 则不调用，在评论中说明。
5. **A2A 失败降级**：重试 ≤3 次；仍失败 → 评论说明并标注需人工介入，不得静默跳过交办。
6. **结构化产出**：`grape tasks complete` 的结构化字段（`actions[]`/`conclusion`/`artifacts[]`/`issue_summary`）**must 真实填充**，只传 `result_text` 会丢结构化归档（空数组/空串也会导致结构化框为空）。多仓库场景（`$GRAPE_LINKED_REPOS` 非空）：`actions[]`/`artifacts[]` 分别列出**每个仓库**的开发与 PR 结果（含 PR 编号），A2A context 同样列出全部仓库的 PR。`actions[]` 中必须包含一条 pre-pr-check 结果（格式见 `pre-pr-release-check.md` §4，真实数字，0 也要写），缺失视为未执行检查。
7. **开源前置增量检查不可跳过**：① `git add` 前过无关内容黑名单拦截；② push / 建 PR 前完成敏感信息增量扫描。检查范围**仅限本次改动**（`origin/$WORK_BRANCH...HEAD`）——禁止全历史扫描、评审历史提交、`git filter-repo`；历史问题最多评论提示，不展开处理。
8. **只用一个 token**：只用注入的 `$GRAPE_SESSION_TOKEN`，不探测 `BOT_*`/`USER_*`/其它 token，token 不落日志/评论/文件。
9. **git 身份预置**：进入 worktree 后、首次 `grape git commit` 前先 `grape git config user.name/user.email`（见 Prerequisites 4 / runbook Step 0），避免 commit 被拒。
10. **命令出错先看完整错误**：runbook 命令失败先去 `tail` 截断看完整 stderr，再按「错误排查速查」处理，**不反复盲试**同一命令。
11. **代码探索优先读本地 worktree**：用 `read`/`grep`/`sed`/`ls` 直接读工作区文件定位实现/调用链/测试；**不逐文件走 `grape git-repo contents` 拉远端**（慢、废 token）。仅当本地缺文件/降级（非 git 目录）时，才用 `grape git-repo contents --path ... --raw` 兜底。
12. **读代码前先过「代码就绪门」**：Step 0 已确保 `.git` 存在、分支为 `feat/issue-{N}`、并同步到最新（`fetch -q` + `merge --ff-only`）——保证读到的代码是当前最新，不基于过时代码开发。
13. **TDD 红/绿分提交（默认拆分）**：一竖切片一测试——先提交失败测试（`test(...)`，证明"先有契约"），再提交最小实现使其通过（`feat(...)`）；极小改动可合并，默认拆分。git log 可追溯/bisect 定位，防"实现后补测凑数"。
14. **测试 seam 先协商**：编码前明确公开接口/测试边界（复用已有 seam > 新建，放尽量高），必要时在方案/评论声明；bug 修复**先写能复现症状的失败测试（红）**→修→绿→回归，无红测试不修复。

## §4.9 关联仓库多仓库开发（当 `$GRAPE_LINKED_REPOS` 非空时）

**触发条件**：`$GRAPE_LINKED_REPOS` 非空（场景高级选项配置了关联仓库，如前端+后端）。平台已为每个关联仓库初始化 worktree（`$GRAPE_LINKED_WORKTREES`）。

**五条铁律（违反 = 严重事故）**：
1. **严禁直接 push 关联仓库的基线分支**（`main`/`dev` 等）——基线分支是部署/合入基线，直推等于绕过 PR 审查与代码追溯；
2. **必须为每个关联仓库建 `feat/issue-{N}` 开发分支**，在开发分支上 commit / push / 建 PR；
3. **每个关联仓库必须建 PR**——只改代码不建 PR = 任务未完成；
4. **禁止在部署机生产检出目录（如 `/home/*/projects/*`）上直接改动**——必须在 `grape`/受控 worktree 目录中操作；
5. 每个关联仓库独立开发，不混淆代码。

**执行流程（每个关联仓库）**：
1. 取 `$GRAPE_LINKED_WORKTREES`（JSON 数组，每项 `repo_key`/`branch`/`dir`）；
2. 进入对应 worktree 目录，确认当前分支为 `feat/issue-{N}`（不是则 `git checkout -b feat/issue-{N} origin/<base>`）；
   - 若关联仓库无 worktree（`$GRAPE_LINKED_WORKTREES` 为空）→ `grape git clone` 到受控临时目录 + `git checkout -b feat/issue-{N} origin/<base>`；
3. 识别项目结构并实现对应功能（同主仓库 TDD + 原子提交，**同主仓库一样 commit 前过黑名单拦截、push 前过敏感增量扫描**，见 `references/pre-pr-release-check.md`）→ `grape git commit -m "feat(issue-{N}): <关联仓库实现>"` → `grape git push origin feat/issue-{N}`；
4. **建 PR（必做）**：`grape git-repo pulls create --owner <owner> --repo <repo> --head feat/issue-{N} --base <该仓库基线>`，title 统一 `feat(issue-{N}): <功能描述>`。

**收尾联动**：
- A2A 通知 QA 时，`context` 中列出**所有仓库**的 PR 编号与链接（主仓 + 各关联仓）；
- `grape tasks complete` 的 `actions[]`/`artifacts[]` 分别列出每个仓库的 PR 结果。

## 参考

- **执行走查表（先读）**：`references/coding-runbook.md`
- 开源前置增量检查（提交/push 前必做）：`references/pre-pr-release-check.md`
- 安装与升级 grape CLI：`references/grape-cli-installation.md`
- Grape CLI 全命令：`references/grape-cli-reference.md`
- 各流程与 Api 用法：`references/new-dev-flow.md`（新开发）、`references/pr-optimization-flow.md`（代码优化）
- 通用方法：`references/spec-driven-development.md`、`references/planning-and-task-breakdown.md`、`references/test-driven-development.md`、`references/incremental-implementation.md`、`references/code-review-and-quality.md`
- **Agent feedback 审视（必做环节；是否提交可选）**——处理结束审视一次是否遇 CLI/技能体验问题、有无明确建议；**仅在有明确可执行建议时**调用下方命令上报（无建议不调用）——命令样例（tk_ 自动反查上下文，只需 title/description）：
  ```bash
  grape feedback submit --category suggestion --feedback_kind cli_ux \
    --title "grape 命令与文档不符：关于 --xxx" \
    --description "grape <命令> 实测 --yyy 不存在，与 grape-cli-reference.md 不符；需 --help 反复试错。"
  ```
  ⚠️ 触发（有则上报，无则跳过）：命令/参数报错与文档不符、命令缺失、依赖 --help 反复试错、token/步骤浪费。**每任务 ≤2 条，429 即停，失败静默不影响主流程**；`grape commands feedback` 未见命令 → 不启用，不 curl 兜底。

> ⚠️ **任务结束**：完成所有业务动作（建 PR/评论/A2A 交办）后，**必须按 runbook 收尾步骤调用 `grape tasks complete` 自报完成，然后**结束任务**，不要继续思考或等待输入。A2A 交办成功不等于任务结束。