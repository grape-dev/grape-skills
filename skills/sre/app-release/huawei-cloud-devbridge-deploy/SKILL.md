---
name: huawei-cloud-devbridge-deploy
description: "Deploy a web project from a Git repo to a public URL via DevBridge tunnels. Path 1: preset DevBridge API Key in env (HW_DEVBRIDGE_API_KEY / JOB_ENV_HW_DEVBRIDGE_API_KEY / HW_API_KEY) → local devbridge CLI. Path 2: mint a DevBridge API Key from Huawei Cloud AK/SK via the DevStation relay API → local devbridge CLI. Path 3: deploy via the huaweicloud-devkit plugin sandbox with AK/SK (install devkit first if missing). Auto-detects project type, installs dependencies, starts the server, returns the public URL. In grape environments, close with an Issue comment + `grape tasks complete`."
---

# DevBridge Web Project Deployment

Deploy a web project from a Git repository to a public URL via DevBridge tunnels. Three paths, selected automatically in Step 0:

- **Path 1 — Preset API Key (fastest)**: a DevBridge API Key is preset in env vars → deploy locally with the devbridge CLI, login with `--api-key`.
- **Path 2 — Mint API Key via AK/SK**: no preset key, but Huawei Cloud AK/SK is available → mint a DevBridge API Key from the DevStation relay API, then deploy locally with the devbridge CLI.
- **Path 3 — huaweicloud-devkit sandbox**: deploy inside a Huawei Cloud sandbox via the huaweicloud-devkit plugin, login inside the sandbox with AK/SK directly.

## When to Use

- User asks to deploy a project locally and get a public access URL
- User asks to quickly expose a running web app via devbridge
- User asks to "部署到本地并通过 devbridge 访问"
- User asks to create a tunnel for a local service

## Step 0: Path Selection

Check the agent's own environment (NOT inside any sandbox):

```bash
if [ -n "${HW_DEVBRIDGE_API_KEY:-}" ] || [ -n "${JOB_ENV_HW_DEVBRIDGE_API_KEY:-}" ] || [ -n "${HW_API_KEY:-}" ]; then
  echo "PATH_1_PRESET_KEY"
elif [ -n "${HW_ACCESS_KEY:-}" ] && [ -n "${HW_SECRET_KEY:-}" ]; then
  echo "PATH_2_MINT_KEY"
else
  echo "PATH_3_DEVKIT_SANDBOX"
fi
```

| Result | Path | Meaning |
|---|---|---|
| preset key env var set | [Path 1](#path-1-direct-local-deployment-preset-devbridge-api-key) | DevBridge API Key available → local devbridge CLI, `--api-key` login |
| AK/SK in env (or devkit vault) | [Path 2](#path-2-mint-api-key-via-aksk-deploy-locally) | No preset key → mint one from the relay API → local devbridge CLI |
| neither / local CLI not installable | [Path 3](#path-3-huaweicloud-devkit-deployment-aksk-only) | Deploy via huaweicloud-devkit sandbox with AK/SK |

- Env var priority (Path 1): `HW_DEVBRIDGE_API_KEY` > `JOB_ENV_HW_DEVBRIDGE_API_KEY` > `HW_API_KEY` (first non-empty).
- The three preset-key env vars hold **DevBridge API Keys — NOT Huawei Cloud IAM AK/SK**. Never pass an IAM AK as `--api-key` (returns "api key is invalid or disabled").
- Path 2 also works when AK/SK is only in the devkit credential vault (not env) — export to env first, never echoing values.
- Pick ONE path and follow it end-to-end. Fallback chain: Path 1 → Path 2 (preset key invalid/expired) → Path 3 (devbridge CLI cannot be installed locally, or minting fails).
- Never echo any credential value — always reference variables.

## Shared: local prerequisites (Path 1 & 2)

Both local paths need the devbridge CLI and a running web service on the current machine.

**devbridge CLI — check and install if missing:**

```bash
command -v devbridge >/dev/null 2>&1 || \
  curl -fsSL https://tools-artifact.developer.huaweicloud.com/sharedata/devbridge/install.sh | bash
devbridge version   # verify install (e.g. 0.2.2-release)
```

> If the install script fails on the current platform (e.g. Windows without bash), fall back to Path 3.

**Project type detection (all paths, local or in-sandbox):**

| Project Type | Install Command | Start Command | Default Port |
|---|---|---|---|
| Flask/Python | `pip install -r requirements.txt` | `python app.py` | 5000 |
| Node.js | `npm install` | `npm start` or `node server.js` | 3000 |
| Static HTML | none | `python3 -m http.server 8080` | 8080 |

**Start the web service locally (Path 1 & 2):**

```bash
git clone <repo_url> /root/workspace/<repo_name> && \
cd /root/workspace/<repo_name>[/<subdir>] && \
npm install && \
nohup npm start > /tmp/<repo_name>.log 2>&1 & \
sleep 3 && curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:<port>/
```

Expected output: `200`

---

# Path 1: Direct Local Deployment (Preset DevBridge API Key)

Use this path when `HW_DEVBRIDGE_API_KEY`, `JOB_ENV_HW_DEVBRIDGE_API_KEY`, or `HW_API_KEY` is set in the environment.

## Step 1: Start the web service locally

See [Shared: local prerequisites](#shared-local-prerequisites-path-1--2) — install CLI if missing, detect project type, start the server, verify `200`.

## Step 2: Login to DevBridge with the API key

Pick the first non-empty env var and login by reference (never echo the value):

```bash
DEVBRIDGE_API_KEY="${HW_DEVBRIDGE_API_KEY:-${JOB_ENV_HW_DEVBRIDGE_API_KEY:-${HW_API_KEY:-}}}"
devbridge auth login --api-key "$DEVBRIDGE_API_KEY" 2>&1 && devbridge auth status 2>&1
```

Expected output:
```
Login successful
Logged in
```

> Do NOT use `--security-token` (not supported). Do NOT use `--access-key`/`--secret-key` here — locally installed release builds may not support those flags; they are for the sandbox-preinstalled build in Path 3.

## Step 3: Start the tunnel

```bash
nohup devbridge host -p <port> -e <hours> > /tmp/devbridge-host.log 2>&1 & \
sleep 10 && cat /tmp/devbridge-host.log
```

Expected output:
```
Created tunnel: <tunnelId>
Hosting port: <port>
Tunnel URL: https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com
Ready to accept connections
Auto reconnect: enabled
```

- `-p <port>`: local port (repeat for multi-port: `-p 8080 -p 3000`)
- `-e <hours>`: tunnel duration (1-720, default 8)
- Public URL format: `https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com`

## Step 4: Verify the tunnel

```bash
curl -s -o /dev/null -w '%{http_code}' https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com
```

Expected: `200` + your page content.

## Cleanup (Path 1)

```bash
devbridge delete-all 2>&1; pkill -f 'http.server' 2>/dev/null; echo 'cleanup done'
```

For user-facing reporting rules, see the [Report to user](#report-to-user-all-paths) section below.

---

# Path 2: Mint API Key via AK/SK, Deploy Locally

Use this path when no preset DevBridge API Key is in env vars, but Huawei Cloud AK/SK is available (env vars, devkit credential vault, or user-provided). Mint a DevBridge API Key from the DevStation relay API, then deploy locally — same as Path 1 but with the minted key.

**Verified end-to-end 2026-10-22**: AK/SK-signed mint request → `{"error_code":"0000"}` + 42-char `devbridge_...` key → `devbridge auth login --api-key` → "Logged in (Huawei Cloud IAM)".

## Prerequisites (Path 2)

- AK/SK available: `HW_ACCESS_KEY` + `HW_SECRET_KEY` in env (or devkit vault — export to env first, never echo). If AK/SK is unavailable, use Path 3.
- bash, python3, curl, git available locally
- devbridge CLI installed (see [Shared: local prerequisites](#shared-local-prerequisites-path-1--2))

## Step 1: Start the web service locally

See [Shared: local prerequisites](#shared-local-prerequisites-path-1--2).

## Step 2: Mint the DevBridge API Key

Endpoint (verified 2026-10-22):

- `POST https://devstation.myhuaweicloud.com/open-api-public/v1/relay/api-key`
- Body (both required): `{"name": "<descriptive name>", "scope": "devbridge"}` — `scope` accepts ONLY `"devbridge"`
- Response: `{"result": {"api_key": "devbridge_...(42 chars)", "id": "...", "mask": "...", "created_at": "..."}, "error_code": "0000"}`

**Signing — HWS variant, differs from standard APIG signing in 4 ways:**

1. Algorithm string is `SDK-HMAC-SHA256` (WITH hyphens) — NOT `SDK-HMACSHA256`
2. Signed headers are ONLY `host;x-sdk-date` — `content-type` is NOT signed
3. Canonical URI has a trailing slash ADDED: `/open-api-public/v1/relay/api-key/` (the actual request URL has no trailing slash)
4. Authorization format: `SDK-HMAC-SHA256 Access={ak}, SignedHeaders=host;x-sdk-date, Signature={sig}`

Mint script (reads AK/SK from env, prints only the key — never echoes credentials):

```bash
cat > /tmp/mint_devbridge_key.py << 'PYEOF'
import os, sys, json, hashlib, hmac, datetime, urllib.request, urllib.error
AK = os.environ['HW_ACCESS_KEY']; SK = os.environ['HW_SECRET_KEY']
NAME = os.environ.get('MINT_NAME', 'devbridge-deploy')
HOST = 'devstation.myhuaweicloud.com'
PATH = '/open-api-public/v1/relay/api-key'
body = json.dumps({'name': NAME, 'scope': 'devbridge'}).encode()
ts = datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
curi = '/' + '/'.join(p for p in PATH.split('/') if p) + '/'
ch = f'host:{HOST}\nx-sdk-date:{ts}\n'
sh = 'host;x-sdk-date'
cr = '\n'.join(['POST', curi, '', ch, sh, hashlib.sha256(body).hexdigest()])
sts = f'SDK-HMAC-SHA256\n{ts}\n{hashlib.sha256(cr.encode()).hexdigest()}'
sig = hmac.new(SK.encode(), sts.encode(), hashlib.sha256).hexdigest()
req = urllib.request.Request(f'https://{HOST}{PATH}', data=body, method='POST', headers={
    'Content-Type': 'application/json', 'X-Sdk-Date': ts,
    'Authorization': f'SDK-HMAC-SHA256 Access={AK}, SignedHeaders={sh}, Signature={sig}'})
try:
    r = urllib.request.urlopen(req, timeout=30)
    data = json.loads(r.read().decode())
    print(data['result']['api_key'])
except urllib.error.HTTPError as e:
    sys.exit(f'mint failed: HTTP {e.code} {e.read().decode()[:200]}')
PYEOF
MINT_NAME="<project>-$(date +%Y%m%d%H%M)" && \
DEVBRIDGE_API_KEY=$(python3 /tmp/mint_devbridge_key.py) && \
echo "minted ok (len=${#DEVBRIDGE_API_KEY})"
```

> **Every call mints a NEW key** — this is an issuance API, not a relay of an existing key. Mint ONCE per deployment; do not retry in loops. **Save the returned `id`** for automated cleanup later (see [Cleanup (Path 2)](#cleanup-path-2)). No expiry field is returned in the response.

## Step 3: Login, tunnel, verify

Follow [Path 1](#path-1-direct-local-deployment-preset-devbridge-api-key) Steps 2–4, substituting the minted `$DEVBRIDGE_API_KEY` for the preset key:

```bash
devbridge auth login --api-key "$DEVBRIDGE_API_KEY" 2>&1 && devbridge auth status 2>&1
```

## Cleanup (Path 2)

Stop the tunnel and local server:

```bash
devbridge delete-all 2>&1; pkill -f 'http.server' 2>/dev/null; echo 'cleanup done'
```

Then delete the minted key via API (automated — no web page needed):

```bash
cat > /tmp/del_devbridge_key.py << 'PYEOF'
import os, sys, json, hashlib, hmac, datetime, urllib.request, urllib.error
AK = os.environ['HW_ACCESS_KEY']; SK = os.environ['HW_SECRET_KEY']
KID = sys.argv[1]
HOST = 'devstation.myhuaweicloud.com'
PATH = f'/open-api-public/v1/relay/api-keys/{KID}'
ts = datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
curi = '/' + '/'.join(p for p in PATH.split('/') if p) + '/'
ch = f'host:{HOST}\nx-sdk-date:{ts}\n'
sh = 'host;x-sdk-date'
cr = '\n'.join(['DELETE', curi, '', ch, sh, hashlib.sha256(b'').hexdigest()])
sts = f'SDK-HMAC-SHA256\n{ts}\n{hashlib.sha256(cr.encode()).hexdigest()}'
sig = hmac.new(SK.encode(), sts.encode(), hashlib.sha256).hexdigest()
req = urllib.request.Request(f'https://{HOST}{PATH}', method='DELETE', headers={
    'X-Sdk-Date': ts, 'Host': HOST,
    'Authorization': f'SDK-HMAC-SHA256 Access={AK}, SignedHeaders={sh}, Signature={sig}'})
try:
    r = urllib.request.urlopen(req, timeout=30)
    print(r.read().decode()[:200])
except urllib.error.HTTPError as e:
    sys.exit(f'delete failed: HTTP {e.code} {e.read().decode()[:200]}')
PYEOF
# Capture the key id from the mint response in Step 2, then:
python3 /tmp/del_devbridge_key.py "<key_id>"
# Expected: {"result":null,"error_msg":"success","error_code":"0000"}
```

> Save the mint response's `id` in Step 2 — it is the `<key_id>` used here. `GET /open-api-public/v1/relay/api-keys` (same signing) lists all keys with `id`/`name`/`mask`/`created_at` (full key values are never returned) — useful to find leftover keys. Re-deleting a deleted key returns `{"error_msg":"API key not found","error_code":"13001"}` — treat as already-clean.

---

# Path 3: huaweicloud-devkit Deployment (AK/SK only)

Use this path when no preset key is available AND local deployment is not possible (devbridge CLI cannot be installed, or the mint in Path 2 failed), or when a cloud sandbox runtime is preferred. Deploy the project inside a Huawei Cloud sandbox and expose it to a public URL via DevBridge tunnel — using only AK/SK, no DevBridge API Key required.

## Prerequisites (Path 3)

### 0. huaweicloud-devkit MUST be installed FIRST

> **CRITICAL — this path depends entirely on the huaweicloud-devkit plugin** for sandbox connection, in-sandbox command execution, and credential injection. Before doing anything else, check whether it is installed:

- If the huaweicloud-devkit MCP tools are available in the current agent session (e.g. `huaweicloud_sandbox_connect`, `huaweicloud_sandbox_exec_one_shot`, `huaweicloud_sandbox_credentials`), devkit is installed — proceed directly.
- If NOT installed, **STOP and install it first**:

```bash
npx huaweicloud-devkit install
npx huaweicloud-devkit install-hcloud   # KooCLI
```

Verify with `npx huaweicloud-devkit doctor` — all checks should pass. Do not attempt any deployment step before devkit is working.

### 1. AK/SK configured

AK/SK can be obtained from environment variables or entered interactively:

```bash
# Option A: from environment variables (already set in CI/jobenv)
export HW_ACCESS_KEY=<ak> HW_SECRET_KEY=<sk>

# Option B: interactive prompt
npx huaweicloud-devkit auth init
```

After `auth init`, AK/SK is stored in the credentials vault. Verify:

```bash
npx huaweicloud-devkit auth status
# Expected: Credentials vault: configured
```

### 2. Real-name verified + agreements signed

Use devkit's sandbox user check tool. If `agreementSigned: false`, call the agreement signing tool (only after user explicitly consents).

## How It Works (verified 2026-10-21)

huaweicloud-devkit is the sole prerequisite. It provides sandbox tools that connect to a Huawei Cloud sandbox and execute commands inside it. The sandbox comes with `devbridge` CLI preinstalled, which supports AK/SK login (`--access-key`/`--secret-key`).

The flow: configure AK/SK → connect sandbox → start web service inside sandbox → `devbridge auth login` with AK/SK → `devbridge host` to create tunnel → verify public URL.

Verified end-to-end: credential injection → `devbridge auth login` (AK/SK) → "Logged in (Huawei Cloud IAM)" → `devbridge host -p 8080` → "Created tunnel" → public URL returns 200 with expected content.

## Deployment Flow (Path 3)

> **Key principle:** Use huaweicloud-devkit's sandbox tools to connect to a sandbox and execute commands inside it. The specific tool names and parameters may vary by devkit version — let devkit guide the execution. The commands below are what you run **inside the sandbox**; they are stable devbridge CLI commands.

### Step 1: Connect to a sandbox

Use devkit's sandbox connect tool. This creates (or reuses) a Huawei Cloud sandbox and returns a session/dev stage ID. Save this ID — you'll need it for all subsequent commands.

Expected return includes a session ID and connection status. The sandbox comes with `devbridge` CLI preinstalled.

> If connect fails with "No available node pool", it is a transient cloud-side capacity issue — wait 1-2 minutes and retry.

### Step 2: Start the web service inside the sandbox

Use devkit's sandbox exec tool to run commands inside the sandbox. For a quick test:

```bash
mkdir -p /tmp/app && echo '<h1>Hello</h1>' > /tmp/app/index.html && \
nohup python3 -m http.server 8080 --directory /tmp/app > /tmp/app.log 2>&1 & \
sleep 2 && curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/
```

Expected output: `200`

For real projects, clone the repo inside the sandbox and start the appropriate server (same project-type table as [Shared](#shared-local-prerequisites-path-1--2)):

```bash
git clone <repo_url> /root/workspace/<repo_name> && \
cd /root/workspace/<repo_name>[/<subdir>] && \
npm install && \
nohup npm start > /tmp/<repo_name>.log 2>&1 & \
sleep 3 && curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:<port>/
```

### Step 3: Login to DevBridge with AK/SK

**Preferred (keeps credentials out of the conversation):** use devkit's credential injection tool (`huaweicloud_sandbox_credentials`, with STS disabled — devbridge login does not support `--security-token`, so inject permanent AK/SK only). This writes `/tmp/hw_creds.sh` inside the sandbox. Then login by referencing the variables:

```bash
source /tmp/hw_creds.sh && devbridge auth login --access-key "$HW_ACCESS_KEY" --secret-key "$HW_SECRET_KEY" 2>&1 && devbridge auth status
```

Expected output:
```
Login successful
Logged in (Huawei Cloud IAM)
```

> **Note:** The sandbox's preinstalled devbridge supports `--access-key`/`--secret-key` flags. Do NOT use `--security-token` — it is not supported. Do NOT use `--api-key` — this path does not need one (minting also works here but is unnecessary).

### Step 4: Start the tunnel

Run inside the sandbox:

```bash
nohup devbridge host -p <port> -e <hours> > /tmp/devbridge-host.log 2>&1 & \
sleep 10 && cat /tmp/devbridge-host.log
```

Expected output:
```
Created tunnel: <tunnelId>
Hosting port: <port>
Tunnel URL: https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com
Ready to accept connections
Auto reconnect: enabled
```

- `-p <port>`: local port (repeat for multi-port: `-p 8080 -p 3000`)
- `-e <hours>`: tunnel duration (1-720, default 8)
- Public URL format: `https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com`

### Step 5: Verify the tunnel

From outside the sandbox (on the agent's own machine), curl the public URL:

```bash
curl -s -o /dev/null -w '%{http_code}' https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com
```

Expected: `200` + your page content.

## Cleanup (Path 3)

Run inside the sandbox:
```bash
devbridge delete-all 2>&1; pkill -f 'http.server' 2>/dev/null; echo 'cleanup done'
```

Then close the sandbox session using devkit's sandbox close tool.

---

# Report to user (all paths)

Tell the user:
- The service is deployed and running
- The public access URL is: `https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com`
- Tunnel duration: `<hours>` hours
- To stop: say "stop the tunnel" and the agent will clean up

Do NOT mention "DevBridge", "tunnel", "sandbox", or "STS" to the user — say "访问地址已生成" and hand over only the URL.

---

# Closing: Issue comment + grape tasks complete (grape environments)

> **MANDATORY closing flow when running inside a grape agent environment** (verified in production logs). After a successful deployment (any path), post a deployment-result comment to the GitCode Issue, then self-report task completion via `grape tasks complete`. Order matters: comment FIRST, then complete. If grape CLI is not available (local machine), skip this section — the user-facing report above is the final step.

## Detect grape CLI

```bash
command -v grape >/dev/null 2>&1 || export PATH="/opt/grape/.venv/bin:$PATH"
command -v grape >/dev/null 2>&1 && echo "GRAPE_AVAILABLE" || echo "GRAPE_UNAVAILABLE"
```

`GRAPE_UNAVAILABLE` → skip the closing flow entirely (this is expected on local machines, not an error).

## Step 1: Post the deployment-result comment to the Issue

Derive `--owner` / `--repo` / `--number` from the grape workspace path (`/root/grape-workspaces/gitcode/<owner>/<repo>/issues/<number>/...`) or from the current task context.

Write the comment body to a JSON file and post it. There is NO `--body` flag — long/multi-line content MUST go through `--json @file`:

```bash
cat > /tmp/comment.json << 'EOF'
{
  "body": "## [SRE Agent] 部署完成\n\n项目已成功部署到公网。\n\n**公网访问地址**：https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com\n\n**验证结果**：\n- 页面 → HTTP 200\n\n**部署详情**：\n- 项目类型：<type>\n- 端口：<port>\n- 有效期：<hours> 小时"
}
EOF
grape git-repo issues comments create --owner "<owner>" --repo "<repo>" --number <issue#> --json @/tmp/comment.json 2>&1
```

API reference: `POST /api/git-repo/{owner}/{repo}/issues/{number}/comments`, body field `body` (required string). Token scope: **session (tk_) only** — API key / JWT get 403. Reply in the same language as the Issue/comment context.

## Step 2: Self-report task completion

Optionally fetch the current task detail first (to obtain `task_id`):

```bash
grape tasks current --json-out 2>&1 | head -60
```

Then submit the completion report:

```bash
cat > /tmp/task_complete.json << 'EOF'
{
  "result_text": "部署完成，公网访问地址：https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com",
  "actions": [
    "克隆仓库 <repo_url>",
    "识别项目类型：<type>",
    "启动服务并验证 HTTP 200（端口 <port>）",
    "创建 DevBridge 隧道并验证公网 URL"
  ],
  "artifacts": [
    "公网访问地址: https://<tunnelId>-<port>.devbridge-s2.hwtunnel.com（有效期 <hours> 小时）"
  ],
  "conclusion": "部署成功：服务运行正常，公网 URL 验证返回 200。",
  "issue_summary": "部署成功|项目类型<type>|端口<port>|公网URL已验证",
  "next_step": "a2a_issue"
}
EOF
grape tasks complete --json @/tmp/task_complete.json 2>&1
```

API reference: `POST /api/tasks/complete`. Body fields: `actions` (array), `artifacts` (array), `conclusion` (string), `issue_summary` (string), `next_step` (string), `result_text` (string), `task_id` (string). Long JSON body: use `--json @file.json`. On failure, report `conclusion`/`issue_summary` accordingly — `grape tasks complete` is the self-report for BOTH success and failure outcomes.

# Troubleshooting

## Path 1 (preset key, local devbridge CLI)

| Symptom | Cause | Fix |
|---------|-------|-----|
| `devbridge: command not found` | CLI not installed | `curl -fsSL https://tools-artifact.developer.huaweicloud.com/sharedata/devbridge/install.sh \| bash`, then re-check `command -v devbridge` |
| Install script fails on current platform | Unsupported OS for local CLI | Fall back to Path 2 (if AK/SK + python3 available) or Path 3 |
| `devbridge auth login --api-key` → "api key is invalid or disabled" | IAM AK passed as `--api-key`, or key expired/revoked | Use the real DevBridge API Key from env vars; if genuinely expired, fall back to Path 2 |
| `Failed to create tunnel: API key expired` | Login expired | Re-run Path 1 Step 2 |
| Public URL `Connection refused` | Local server not listening | Verify: `curl http://127.0.0.1:<port>/` locally first |

## Path 2 (minted key, local devbridge CLI)

| Symptom | Cause | Fix |
|---------|-------|-----|
| Mint → 401 "failed parse aksk format" | Wrong signing: `SDK-HMACSHA256` instead of `SDK-HMAC-SHA256`, or content-type signed, or missing trailing slash in canonical URI | Use the exact mint script from Step 2 — do not hand-roll standard APIG signing |
| Mint → 401 "x-auth-token not found" | Request sent unsigned | Sign with AK/SK (the script does this) |
| Mint → 200 `name is required` / `scope is required` / `scope is illegal` | Missing/invalid body fields | Body must be `{"name": "<name>", "scope": "devbridge"}` — scope only accepts `devbridge` |
| Mint succeeds but login fails | Key copied incorrectly / truncated | Pass via `$DEVBRIDGE_API_KEY` variable (42 chars, `devbridge_` prefix); never retype by hand |
| Key accumulation on account | Mint API issues a NEW key every call | Mint once per deployment; delete via the Cleanup script (`DELETE /relay/api-keys/{id}`) or list leftovers via `GET /relay/api-keys` |
| Public URL `Connection refused` | Local server not listening | Verify: `curl http://127.0.0.1:<port>/` locally first |

## Path 3 (huaweicloud-devkit)

| Symptom | Cause | Fix |
|---------|-------|-----|
| huaweicloud-devkit tools not available in the session | devkit not installed | **Install first**: `npx huaweicloud-devkit install` and `npx huaweicloud-devkit install-hcloud` |
| `npx huaweicloud-devkit doctor` fails | devkit not installed or misconfigured | Run `npx huaweicloud-devkit install` and `npx huaweicloud-devkit auth init` |
| Sandbox connect fails with "No available node pool" | Cloud-side capacity issue | Retry after a few minutes; this is transient, not a config problem |
| Sandbox connect fails with agreement error | User hasn't signed agreements | Use devkit's agreement signing tool (after user consent), then retry |
| `devbridge auth login` → "No browser available" | No AK/SK passed, fell back to browser | Pass `--access-key` and `--secret-key` explicitly |
| `devbridge auth login` → "unknown flag: --access-key" | Release build (not sandbox preinstalled) | Use the sandbox's preinstalled devbridge, not a manually installed one |
| `Failed to create tunnel: API key expired` | Not logged in or login expired | Re-run Path 3 Step 3 (`devbridge auth login --access-key --secret-key`) |
| `Connection failed, retrying...` loop | Old devbridge in sandbox | Run `curl -fsSL https://tools-artifact.developer.huaweicloud.com/sharedata/devbridge/install.sh \| bash` inside sandbox to upgrade |
| Public URL `Connection refused` | Local server not listening | Verify: `curl http://127.0.0.1:<port>/` inside sandbox first |

## Closing (grape environments)

| Symptom | Cause | Fix |
|---------|-------|-----|
| `grape: command not found` even after PATH export | Not a grape environment (local machine) | Expected — skip the closing flow; user-facing report is final |
| `grape git-repo issues comments create` → "No such option '--body'" | Wrong flag — `--body` does not exist | Use `--json @file.json` with a `{"body": "..."}` JSON file |
| Comment create → 403 | Token scope mismatch (API key / JWT) | Session token (tk_) only — run within the grape agent session |
| `grape tasks complete` fails with long body | Shell escaping issues | Write JSON to a file first, then `--json @/tmp/task_complete.json` |

# Key Notes

- **Path selection is the first action**: preset key in env → Path 1; AK/SK available → Path 2 (mint); neither or local CLI not installable → Path 3 (devkit sandbox). Fallback chain: 1 → 2 → 3.
- **API Key ≠ IAM AK/SK**: the preset-key env vars hold DevBridge API Keys. Never pass an IAM AK as `--api-key`. Never echo any credential value — always reference variables.
- **Path 2 minting (verified 2026-10-22)**: `POST /open-api-public/v1/relay/api-key` with `{"name", "scope": "devbridge"}`, signed `SDK-HMAC-SHA256` (host;x-sdk-date only, canonical URI with trailing slash). Each call issues a NEW key — mint once, save the returned `id`, and delete it after use via `DELETE /open-api-public/v1/relay/api-keys/{id}` (full lifecycle supported; `GET /open-api-public/v1/relay/api-keys` lists keys by mask only).
- **Path 1 & 2**: local release builds of devbridge support `--api-key` (and may NOT support `--access-key`). Login with the API key only.
- **Path 3 auth — AK/SK only, no API Key needed**: pass AK/SK to `devbridge auth login --access-key <AK> --secret-key <SK>` inside the sandbox. The sandbox's preinstalled devbridge supports these flags. Do NOT use `--security-token` (not supported). Prefer devkit's credential injection tool so AK/SK values never appear in the conversation.
- **huaweicloud-devkit is the hard prerequisite for Path 3**: if the environment does not have it installed, install it (`npx huaweicloud-devkit install` + `npx huaweicloud-devkit install-hcloud`) BEFORE attempting any deployment step.
- **Sandbox lifecycle (Path 3)**: sandbox session expires (check `expiresAt`). Long-running tunnels need the sandbox to stay alive. Use `-e <hours>` to set tunnel duration.
- **Never echo credentials**: AK/SK/STS/API keys are sourced from env files or env vars — never print them.
- **Security**: anonymous tunnel access means anyone with the URL can access the service — only enable for non-sensitive content. DevBridge tunnels are for development/debugging/temporary sharing, NOT production. Always clean up tunnels when no longer needed.
- **User-facing language**: the tunnel mechanism is an internal detail. Never mention "DevBridge", "tunnel", "sandbox", or "STS" — say "访问地址已生成" and deliver only the URL.
- **Limitations**: max 10 active tunnels per workspace; tunnel expiration 1–720 hours (default 8); port range 1–65535, no duplicate ports within the same tunnel; local server must be running for the tunnel to serve content.
- **Grape closing is mandatory in grape environments**: after deployment (success OR failure), post the Issue comment first, then `grape tasks complete`. `--json @file` for both (no `--body` flag). Session-token scope only. If grape CLI is unavailable, skip gracefully — do not treat as deployment failure.

# References

- DevStation relay API key endpoints (Path 2, all signed `SDK-HMAC-SHA256`, verified 2026-10-22):
  - Mint: `POST https://devstation.myhuaweicloud.com/open-api-public/v1/relay/api-key` (body: `{"name", "scope": "devbridge"}`)
  - List: `GET https://devstation.myhuaweicloud.com/open-api-public/v1/relay/api-keys` (returns masks only)
  - Delete: `DELETE https://devstation.myhuaweicloud.com/open-api-public/v1/relay/api-keys/{keyId}`
- DevBridge API Key management page: https://devstation.connect.huaweicloud.com/space/devbridge/apikey
- huaweicloud-devkit (hard prerequisite for Path 3): `npx huaweicloud-devkit --help`
- devbridge CLI install script (Path 1 & 2): `https://tools-artifact.developer.huaweicloud.com/sharedata/devbridge/install.sh`
- Official docs: https://huaweicloud.github.io/devspace-devbridge/
