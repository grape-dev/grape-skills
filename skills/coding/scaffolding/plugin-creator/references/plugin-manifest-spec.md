# plugin.json manifest 规范（plugin-creator 封装权威）

> 依据《Grape 插件市场方案》（2026-11，D2/D4/D6/D7/D8/D11 决策）沉淀的封装字段规范。
> plugin.json 是**纯声明壳**：作者只声明"要什么"，凭据注入 / 超时 / 审计由平台 Plugin Runner 生产治理（包外）。

## 顶层结构

```json
{
  "name": "{vendor}-{product}",
  "version": "1.0.0",
  "display_name": "产品能力插件",
  "description": "一句话：封装了什么产品的什么能力面",
  "author": "{owner}",
  "category": "product-integration",
  "tags": ["openapi", "http"],
  "adapters": [],
  "credentials": [],
  "commands": [],
  "params": [],
  "permissions": {},
  "compat": { "engines": [] },
  "bundled_skills": [],
  "skill": "SKILL.md"
}
```

## adapters[]（能力形态，D2 多形态适配器）

三种 transport，覆盖 OpenAPI / CLI / MCP 三类产品；同一命令可由多 adapter 实现（双通道回落的基础）。

| transport | 适用产品 | 关键字段 |
|-----------|---------|---------|
| `http` | OpenAPI 产品 | `base_url`、`openapi`（文档 URL 或内联 path）、`auth` 引用 credential |
| `cli` | 命令行工具 | `binary`、`install`（安装方式）、`argv` 模板 |
| `mcp` | MCP Server（stdio 或 remote） | `mode: stdio│remote`、`command`/`url` |

```json
{
  "type": "http",
  "transport": "http",
  "name": "rest",
  "base_url": "https://api.example.com/v1",
  "openapi": "docs/openapi.json",
  "auth": { "credential": "prod_token", "inject": "header:Authorization" },
  "compat": { "engines": ["opencode", "codearts", "codex", "hermes", "dsh", "hwcloud"] }
}
```

- `compat.engines` 是**硬字段**（D7 兼容矩阵）：初期口径——cli/http 型可声明全 6 引擎；mcp 型限 `codex`。安装时平台硬校验，装了跑不了的直接拒。

## credentials[]（credential spec，D6 声明式凭据）

只声明**注入位**，凭据明文存平台统一凭据库，仅在执行那一刻注入插件子进程（不进引擎 env / LLM 对话 / 日志）。

```json
{
  "name": "prod_token",
  "type": "bearer",
  "required": true,
  "inject": "env:PROD_TOKEN",
  "scope": ["coding", "qa", "sre"],
  "expiry": "none"
}
```

| 字段 | 说明 |
|------|------|
| `type` | `bearer` / `basic` / `api_key` / `ak_sk` / `session` |
| `required` | 缺失时自检降级（免凭据探测仍可跑） |
| `inject` | 注入位：`env:{NAME}` / `header:{Name}` / `query:{name}` |
| `scope` | 按 Agent 类型过滤（VOD 不可见写凭据） |
| `expiry` | `none` / ISO8601（session 类，过期黄灯提醒） |

## commands[]（统一命令面 + 安全命令集）

命令面与安全约束合一：**只读优先**、exec 白名单、读写分级标注。

```json
{
  "name": "list_buckets",
  "title": "列举存储桶",
  "level": "read",
  "adapters": { "rest": { "method": "GET", "path": "/buckets" } },
  "params": { "prefix": { "type": "string", "required": false } },
  "timeout": 30
}
```

安全规则（初稿，待 #1090 D1-a 协商结论修订）：
1. `level` 三级：`read`（默认暴露）/ `write`（显式列出）/ `danger`（默认不暴露，Spec 明确要求才收录并注明理由）。
2. **exec 白名单**：`cli` 型 adapter 只允许 `commands[].name` 枚举内的调用；Runner 侧拒绝白名单外命令。
3. `timeout` 必填（秒），对齐 Runner 超时治理（MVP 必做三项之一）。

## params[] / permissions（运行参数与权限声明）

- `params[]`：明文运行参数（region、project_id 等），安装弹窗按声明自动生成表单。
- `permissions`：
  - `network.allowlist`：出网域名白名单（二阶段加固；首期必填声明，凭据只发目标产品域）；
  - `exec.allowlist`：可执行命令白名单（cli 型必填）；
  - `filesystem`：声明读写的路径范围（无则省略）。

```json
"permissions": {
  "network": { "allowlist": ["api.example.com"] },
  "exec": { "allowlist": ["examplectl"] }
}
```

## 版本与依赖（D8）

- semver；主版本不兼容拒绝安装/升级。
- 插件间依赖禁止硬耦合；能力复用走 bundled_skills 或软引用。

## SKILL.md 配套（知识层）

- 教 Agent 用：命令面清单、典型调用示例、凭据缺失时的降级行为（D1-a：提示补装/配置，优雅降级继续）。
- front matter 增 `plugins:` 软引用字段（技能侧引用本插件的惯例，反向：`bundled_skills[]` 捆绑技能随插件装卸）。

## 上架前自检清单（交 plugin-tester 前）

- [ ] plugin.json 可解析，必填字段齐全（name/version/adapters/commands/compat）
- [ ] 每条 command 的 adapters 引用存在的 adapter 名；path/method 合法
- [ ] credentials 只声明注入位，无明文；scope 覆盖 command 涉及节点
- [ ] permissions.network.allowlist 覆盖全部 adapter base_url 域
- [ ] SKILL.md frontmatter（name/description/version）与 manifest 一致
- [ ] 免凭据自测通过（方法名探测 / 401 分层），结果记录进 PR Evidence
