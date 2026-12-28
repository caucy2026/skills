---
name: github-pr-dot-mcp-orchestration
description: 从 0 开始通过 GitHub 协作仓绑定 ChatGPT/Codex 云端专属 Orbit Dot，完成本机（macOS / Ubuntu）回环 Streamable-HTTP 自定义 MCP 桥与 cloudflared HTTPS 隧道部署、本地/普通智能体零明文 PAT 创建与追单 PR（DOT-TASK / DOT-CMD / DOT-ACK）、三段式异步长作业防超时、技能驱动自主审计及四维独立反审计全流程。适用于任何需要用云端 Dot 跨公网安全驱动本机应用、编译、测试或只读日志源码诊断的项目。
---

# GitHub 绑定云端 Dot × 智能体建 PR × 远程自定义 MCP 全流程指南（从 0 到 1）

> **定位**：通用、跨项目、跨平台（macOS 与 Ubuntu/Linux）的端到端工程实操手册。完整覆盖 **① 从 0 在本机搭建安全 HTTPS 自定义 MCP**、**② 从 0 在 ChatGPT 中将 GitHub 仓库与自定义 MCP 绑定到专属 Orbit Dot**、**③ 本地/普通智能体零明文 PAT 创建任务 PR 与 `DOT-CMD` 派单**、**④ PR 如何经五跳链路与三段式异步 MCP 让 Dot 自主完成任务并回写 `DOT-ACK`**、以及 **⑤ 调度侧四维独立反审计闭环**。  
> **跨机可移植约定**：本技能所有脚本均通过 `--work-root` / 环境变量参数化，不含个人机器硬编码路径或明文凭据；跨机直接拉取脚本时可用 GitHub Raw 地址 `https://raw.githubusercontent.com/caucy2026/skills/main/github-pr-dot-mcp-orchestration/...`。  
> **配套脚本与模板**：  
> - [run_remote_http_mcp_bridge.py](scripts/run_remote_http_mcp_bridge.py)（零第三方依赖的回环 Streamable-HTTP + Legacy-SSE MCP 桥，内置开箱即用的只读 `system_info`，支持 `0600` 32 字节路径密钥、热加载自定义 Python 工具模块、转发常驻 Unix 套接字守护、`HTTP 202` 通知、`HTTP 404` OAuth 探测拒绝、macOS `posix_spawn` 线程安全防死锁与脱敏 JSONL 审计）  
> - [run_cloudflared_mcp_tunnel.py](scripts/run_cloudflared_mcp_tunnel.py)（监督 HTTP 桥 + 官方 `cloudflared` HTTP/2 出站隧道；HTTP 桥异常重启时**不重启 `cloudflared`** 避免域名抖动；写出 `0600` 端点文件且永不打印密钥）  
> - [verify_public_mcp_endpoint.py](scripts/verify_public_mcp_endpoint.py)（公网/回环 7 项协议冒烟校验 + `remote-http.jsonl` 云端真身反审计脚本）  
> - [setup-templates-and-troubleshooting.md](references/setup-templates-and-troubleshooting.md)（可直接复制的 7 条常驻指令模板、模式 A/B 唤醒口令、`DOT-TASK` / `DOT-CMD` / `DOT-ACK` 协议模板、三段式异步与 6 只读工具 Python 骨架、Linux/macOS 部署命令与十大高频故障排错表）

---

## 0. 动手前必读：核心概念纠偏与全链路架构

### 0.1 三大常见误区纠偏（实测证伪）

| 常见误解 | 为什么行不通（实测结论） | 唯一正确的通用架构 |
| --- | --- | --- |
| **误区 1：拿本地 `codex exec` / 桌面普通线程（`codex://threads/<uuid>`）或网页普通定时会话（`chatgpt.com/scheduled`）冒充 Dot** | 这些都不是云端专属 Orbit Dot，不会出现在目标 Dot 的消息流、右侧「活动」工单面板和长期「文件」记忆中；网页普通 `scheduled` 无本机进程控制权，且 Pro 账号无 Work 原生 GitHub Webhook 注册接口（返回 `HTTP 404`）。 | 必须绑定并触发目标 **云端专属 Orbit Dot**（路由 `https://chatgpt.com/dots/<dot_id>` / `codex://dots/<dot_id>`，房间协议 `POST /backend-api/messaging/rooms/<room_id>/messages`）。 |
| **误区 2：尝试走「Dot → 自定义 → 设备」配对本机，或想通过 MCP 反向给云端 Dot 发消息** | ① `自定义 → 设备` 调 `GET /backend-api/tbo/.../computers` 常返回 `HTTP 503 Thread service unavailable`；② **MCP 是严格单向的**：云端 Dot 是 **MCP Client（调用方）**，本机是 **MCP Server（被调用方）**。OpenAI 未将 Dot 暴露为 MCP Server，也不在请求头透传 Dot ID；本机 `codex app-server` 仅能操作本地 `threads`，无法操作云端 `dots`。 | **上行通信（普通智能体 → Dot）**走 **GitHub 协作仓开放 PR 异步消息总线**；**下行执行（Dot → 本机）**走 **本机回环 HTTP MCP 桥 + 官方 `cloudflared` 出站 HTTPS 隧道**。 |
| **误区 3：让云端 Dot 单次 MCP 同步执行编译/全量测试，或把问题答案写进派单** | 公网隧道与云端执行器单次 `POST` 超时约 60–100 秒，且云端单轮工具调用预算有限；同步长任务必超时断连。若调度侧把已查出的日志结论写进 PR，则无法检验 Dot 真正的自主排查能力。 | 所有 >30 秒任务一律走 **三段式异步作业**（`start_*` `<1s` → `poll_local_job(<=25s)` → `audit_*`）；调度侧坚持 **零剧透派单**，由 Dot 自主读技能、查日志、溯源码，最后调度侧独立反审计。 |

### 0.2 四域全链路协同架构图

```mermaid
flowchart TB
    subgraph D1["域 1: 调度侧普通智能体 / CI / 开发者"]
        A1["普通智能体 (Antigravity / Codex CLI / 脚本)"]
        A2["SSH-443 零大文件 Git Plumbing 推送"]
        A3["PR API (本机 Codex GitHub 连接器 / Fine-grained PAT)"]
    end

    subgraph D2["域 2: GitHub 协作仓共享消息总线 (<OWNER>/<COLLAB_REPO>)"]
        G1["任务分支 (codex/dot-<slug>-YYYYMMDD) + DOT-TASK.md"]
        G2["开放 Pull Request (标题 [DOT-TASK] + 最新 40位 HEAD_SHA)"]
        G3["PR 评论区 (上行 DOT-CMD / 下行 DOT-ACK 回执)"]
    end

    subgraph D3["域 3: OpenAI 云端专属 Orbit Dot (/dots/<dot_id>)"]
        O1["目标 Dot (房间消息流 + 长期文件记忆 + 活动面板)"]
        O2["内置 GitHub 插件 (扫描 state=open PR 与评论 / 回写 DOT-ACK)"]
        O3["自定义常驻指令 (7 条技能驱动与幂等规约)"]
        O4["云端 MCP 执行器 (userAgent: openai-mcp/1.0.0)"]
    end

    subgraph D4["域 4: 本机 macOS / Ubuntu 安全隧道 + 双层 MCP"]
        L1["cloudflared 出站 HTTPS 隧道 (--protocol http2)"]
        L2["回环 HTTP MCP 桥 (127.0.0.1:21196, /mcp/32B密钥)"]
        L3["热加载业务/只读工具模块 + 可选持久化 Unix 守护"]
        L4["受控目标系统 (本地应用 / 编译器 / 测试集 / 技能库 / 日志与源码)"]
        L5["审计与证据 (0600 remote-http.jsonl + jobs/*.json + 产物 SHA-256)"]
    end

    A1 --> A2 --> G1 --> G2
    A1 --> A3
    A3 <-->|"创建 PR / 发 DOT-CMD / 回读 DOT-ACK"| G2
    A3 <--> G3
    G2 <-->|"枚举 state=open PR 与 HEAD_SHA"| O2
    G3 <-->|"读 DOT-CMD / 写 DOT-ACK"| O2
    O2 <--> O1
    O3 <--> O1
    O1 --> O4
    O4 -->|"HTTPS Streamable HTTP POST"| L1
    L1 -->|"仅回环转发 127.0.0.1:21196"| L2
    L2 --> L3 --> L4
    L2 -.->|"自动脱敏审计"| L5
    L3 -.->|"作业进度与日志游标"| L5
```

### 0.3 一次完整闭环的 16 步端到端时序

```mermaid
sequenceDiagram
    participant AG as "本地普通智能体"
    participant GH as "GitHub 协作仓 PR"
    participant DOT as "云端专属 Orbit Dot"
    participant TUN as "cloudflared + HTTP MCP 桥"
    participant APP as "本机守护 / 工具 / 目标系统"

    AG->>GH: "1. SSH-443 Plumbing 推分支 codex/dot-* 与任务单 MD"
    AG->>GH: "2. 建开放 PR [DOT-TASK] 或追加零剧透 DOT-CMD 评论"
    Note over GH,DOT: "3. 触发: Dot 常驻巡检 (模式A) / 会话直发 (模式B) / 原生事件 (模式C)"
    DOT->>GH: "4. 枚举 pulls?state=open, 对比 HEAD_SHA 与未回执 DOT-CMD"
    GH-->>DOT: "5. 返回任务书、评论与最新 40 位 HEAD_SHA"
    DOT->>TUN: "6. HTTPS POST /mcp/<密钥> system_info (openai-mcp/1.0.0)"
    TUN-->>DOT: "7. 返回主机状态与监听端口健康 (200 OK)"
    DOT->>TUN: "8. list_local_skills / read_local_skill 读取权威任务技能"
    DOT->>TUN: "9. start_<domain>_job (<1s 返回 jobId) + poll_local_job(<=25s)"
    TUN->>APP: "10. 后台线程执行编译/部署/实机测试并写 jobs/<jobId>.json"
    APP-->>TUN: "11. 作业终态 succeeded/failed + 产物路径与 SHA-256"
    DOT->>TUN: "12. audit_local_logs / read_local_log_detail / read_local_source_file"
    TUN-->>DOT: "13. 返回脱敏后的明细日志与源码 file:line 证据"
    DOT->>GH: "14. 回写标准 DOT-ACK (含 STATUS / HEAD_SHA / 产物 SHA-256 / JSON)"
    DOT-->>DOT: "15. 更新右侧活动卡与长期文件台账"
    AG->>GH: "16. 读取 DOT-ACK 并执行四维独立反审计 (真身/回执/日志源码/零密钥)"
```

---

## 一、从 0 开始第 1 步：在本机（macOS / Ubuntu）部署远程 HTTPS 自定义 MCP

### 1.1 架构分层与六大协议/系统铁律

为什么不能让 HTTP 请求直接启停底层 stdio MCP？因为云端 `openai-mcp/1.0.0` 每次调用都按独立短连接发送 `initialize` → `tools/call`，若每次请求结束关闭子进程 `stdin`，EOF 会直接杀掉有状态客户端或正在运行的长任务。因此必须采用 **回环 HTTP 桥 + 常驻守护/热加载模块** 双层解耦，并严格满足以下 6 条协议与系统铁律：

1. **仅监听回环 + 256-bit 不可猜测路径口令**：HTTP 桥只绑定 `127.0.0.1:<PORT>`（默认 `21196`），路径为 `/mcp/<32字节随机hex>`；口令存于 `0600` `<WORK_ROOT>/run/dot-remote-mcp.secret`，**绝不打印终端、绝不入 Git/PR**。
2. **No-Auth 发现与无 `id` 通知规范**：
   - `/.well-known/oauth-*`、未知路径以及经隧道转发来的 `/healthz`（含 `Cf-Connecting-Ip` 或 `X-Forwarded-For` 请求头）**必须返回 `HTTP 404`**，ChatGPT 才会按「无需身份验证」连接且防止公网探测；
   - JSON-RPC 无 `id` 的通知（如 `notifications/initialized`）**必须返回空响应体 `HTTP 202`**。
3. **免人工确认弹窗注解**：`tools/list` 为全部工具补齐 `annotations: {readOnlyHint: true|false, destructiveHint: false, openWorldHint: false}` 与 `inputSchema.properties: {}`，确保 Dot 后台连续百次工具调用零弹窗阻塞。
4. **macOS 多线程 `ThreadingHTTPServer` 严禁退回 `fork()` 死锁**：CPython 3.9 在多线程进程内调 `subprocess.Popen` 时，仅当 **`close_fds=False`、`cwd=None`、`start_new_session=False` 且可执行文件含路径分隔符（如 `/usr/bin/python3`）** 才进入 `_posix_spawn`；漏任一条件会退回 `fork()` 并永久死锁在 `0:00.00` CPU（PEP 446 已保证 Python 文件描述符默认 `O_CLOEXEC`）。需要独立进程组或切换工作目录时，统一使用单线程 `POSIX_SETSID_SHIM` 包装（已内置于 [run_remote_http_mcp_bridge.py](scripts/run_remote_http_mcp_bridge.py)）。
5. **出口脱敏与入站真身审计**：所有响应在返回前递归替换口令与敏感文件值为 `[REDACTED]`；每次 `initialize` / `tools/list` / `tools/call` 记录 `ts`、`cfConnectingIp`、`userAgent`、`sessionId`、`method`、`toolName`、`argKeys`、`durationMs`、`isError` 至 `0600` `<WORK_ROOT>/logs/remote-http.jsonl`。
6. **隧道监督防域名抖动**：[run_cloudflared_mcp_tunnel.py](scripts/run_cloudflared_mcp_tunnel.py) 在 HTTP 桥异常退出时自动原地拉起 HTTP 桥，**绝不重启 `cloudflared`**，防止临时 `*.trycloudflare.com` 域名变化；同时建议用脱离会话方式启动（macOS `nohup`/独立会话、Ubuntu `systemd`），避免宿主终端退出连带杀掉隧道。

### 1.2 从 0 安装 `cloudflared`、启动隧道与 7 项公网冒烟验收

```bash
# 1. 选择工作根目录（macOS / Ubuntu 均可自定义）
export DOT_MCP_WORK_ROOT="$HOME/.dot-remote-mcp"
mkdir -p "$DOT_MCP_WORK_ROOT/bin" "$DOT_MCP_WORK_ROOT/run" "$DOT_MCP_WORK_ROOT/logs"

# 2. 安装官方 cloudflared（按当前架构任选其一，详见 references/setup-templates-and-troubleshooting.md）
# macOS Apple Silicon:
curl -fsSL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-arm64.tgz \
  | tar -xz -C "$DOT_MCP_WORK_ROOT/bin" && chmod 0755 "$DOT_MCP_WORK_ROOT/bin/cloudflared"
# Ubuntu x86_64:
# curl -fsSL https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
#   -o "$DOT_MCP_WORK_ROOT/bin/cloudflared" && chmod 0755 "$DOT_MCP_WORK_ROOT/bin/cloudflared"

# 3. 后台脱离会话启动 HTTP 桥 + cloudflared HTTPS 隧道（零外部依赖即自带 system_info；可按需加 --tools-module / --daemon-sock / --check-ports）
nohup python3 scripts/run_cloudflared_mcp_tunnel.py \
  --work-root "$DOT_MCP_WORK_ROOT" \
  --port 21196 \
  > "$DOT_MCP_WORK_ROOT/logs/tunnel-stack.log" 2>&1 < /dev/null &

# 4. 等待就绪行（仅打印公网域名，绝不打印密钥路径）
grep -m 1 "DOT_REMOTE_MCP_READY" "$DOT_MCP_WORK_ROOT/logs/tunnel-stack.log"

# 5. 执行 7 项公网 HTTPS 协议冒烟校验（不打印密钥 URL）
python3 scripts/verify_public_mcp_endpoint.py --work-root "$DOT_MCP_WORK_ROOT" --smoke
```

**阶段 1 通过标准**：`verify_public_mcp_endpoint.py --smoke` 全部 7 项返回 `PASS`（`initialize=200`、`notifications/initialized=202`、`tools/list=200`、`system_info=200`、错误路径/`/.well-known/*`/公网 `/healthz` 全为 `404`）。

---

## 二、从 0 开始第 2 步：在 ChatGPT 中通过 GitHub 绑定专属 Dot

> 以下所有中文菜单、按钮名称均已在真实 ChatGPT 界面逐项核对；详细文案模板见 [setup-templates-and-troubleshooting.md](references/setup-templates-and-troubleshooting.md)。

### 2.1 仓库隔离最佳架构（协作仓 vs 主产品仓）

若主产品仓遵循严格单分支 `main` 规范或包含大型二进制资产，**强烈建议单独建一个轻量协作仓 `<OWNER>/<COLLAB_REPO>`** 专供智能体与 Dot 通过 PR 通信与归档审计报告，仅对 GitHub App 授权该协作仓，避免 Dot 误向主产品仓建分支或写评论。

### 2.2 四大 UI 入口逐项配置

| 序号 | 真实 UI 入口 | 必配项与关键防坑要点 |
| --- | --- | --- |
| **入口 1** | **ChatGPT 全局「设置 → 插件」**<br>`https://chatgpt.com/settings/plugins-settings` | 1. **`默认权限`** → 选 **`允许使用低风险工具`**。<br>2. 连接官方 **`GitHub`**（`Triage PRs, issues, CI, and publish flows`），在 GitHub App 授权页勾选协作仓 **`<OWNER>/<COLLAB_REPO>`**（授予 `Pull requests`、`Issues`、`Contents` 读写权限）。<br>3. 将 **`GitHub`** 权限设为 **`允许使用低风险工具`**，防止后台读 PR / 回写 `DOT-ACK` 时被人工确认弹窗阻塞。 |
| **入口 2** | **ChatGPT 全局「插件 → 添加自定义 MCP 服务器」**<br>`https://chatgpt.com/plugins` | 1. 左上点 **`添加`** → **`添加自定义 MCP 服务器`**（企业/工作区账号若报 `developer-mode-required`，先到 `设置 → 插件/应用 → 高级设置` 开启 **`开发者模式`**；个人 Pro 直接开放）。<br>2. 填单：**名称** `<PROJECT_MCP>`；**连接** 选 **`服务器 URL`**，从本机 `0600` `$DOT_MCP_WORK_ROOT/run/dot-remote-mcp-endpoint.json` 复制完整 `mcp_url` 填入（绝不发到聊天或 PR）；**身份验证** 选 **`无需身份验证`**（`NONE`）→ 勾选确认 → **`创建为插件`** → **`连接 <PROJECT_MCP>`**。<br>3. 权限建议设为 **`允许使用所有工具`**。<br>4. **重要维护差异**：仅本机增删 MCP 工具且隧道域名未变时，点 **`刷新工具`** 即可；**若 `*.trycloudflare.com` 域名变化**（界面无原地修改 URL 按钮），必须 **`删除应用` → 同名重建 → 回到目标 Dot 个人资料确认新实例处于 `已连接`**。 |
| **入口 3** | **目标 Dot 右侧个人资料面板**<br>`https://chatgpt.com/dots/<dot_id>` → 右上双圆点「打开 `<Dot名>` 的个人资料」（`活动 \| 文件 \| 自定义`） | 1. **`自定义 → 再显示 5 项 → 浏览插件`**：核实 **`GitHub`** 与 **`<PROJECT_MCP>`** 均显示 **`已连接`**。<br>2. **`自定义 → 角色`**：声明职责与唯一监控协作仓 `<OWNER>/<COLLAB_REPO>`。<br>3. **`自定义 → 指令`**：粘贴 [setup-templates-and-troubleshooting.md](references/setup-templates-and-troubleshooting.md#一dot自定义--指令7-条技能驱动常驻规约模板) 的 **7 条常驻指令**（核心固化：① 必扫 `pulls?state=open`，严禁只查 `main` 漏掉 PR 分支；② 按 40 位 `HEAD_SHA` 与 `DOT-CMD` 幂等防重跑；③ 先 `system_info` 预检再读本地技能执行；④ 异步作业 + 日志/源码 `file:line` 根因追踪；⑤ 标准 `DOT-ACK` + JSON 机器回执；⑥ 安全收尾；⑦ 零敏感信息红线）。<br>4. **`文件` 页签**：维护已验收 `HEAD_SHA` / `CMD_ID` 跨轮台账。<br>5. **`自定义 → 设备`**：保持云端 **`"<Dot名>"的电脑`**，不依赖易报 `503` 的本地设备配对。 |
| **入口 4** | **唤醒触发模式配置**（三选一或组合） | - **模式 A（Pro / Team 无人值守主力）**：在目标 Dot 聊天框点 `+` 挂载 **`@<PROJECT_MCP>`**（启用 `GitHub`），发送 [模式 A 启动口令](references/setup-templates-and-troubleshooting.md#二开启模式-a-常驻周期-pr-巡检启动口令)，待右侧 **`活动 → 进行中`** 出现持续巡检主题即生效。<br>- **模式 B（秒级直发唤醒 / 停顿催办）**：发完 PR / `DOT-CMD` 后直接发一句零剧透指令让 Dot 检查 PR；若前端偶发瞬时 `500 未发送 · 重试`，先刷新看右侧「活动 → 进行中」切勿盲目连点；若超长任务完成后云端停顿未回写 PR，单次发送无剧透收尾催办即可。<br>- **模式 C（Team / Enterprise Work 原生 GitHub Webhook）**：后台任务绑定协作仓 `pull_request.opened` 与 `pull_request.synchronize`。*个人 Pro 查询原生事件源返回 `HTTP 404`，必须如实记录未接通并采用模式 A+B，严禁用网页普通 `scheduled` 冒充原生事件。* |

**阶段 2 通过标准（缺一不可）**：在目标 Dot 中实际调用 `system_info({})` 成功返回本机主机名、系统版本与端口状态，且本机 `logs/remote-http.jsonl` 新增一条 `userAgent: "openai-mcp/1.0.0"`、`isError: false` 的真实记录。仅保存 URL 或看到工具列表**不算通过**。

---

## 三、第 3 步：普通智能体如何创建 PR、追加 `DOT-CMD` 与回读 `DOT-ACK`

### 3.1 调度侧职责铁律（零剧透派单）

调度侧普通智能体（Antigravity、本地 Codex CLI、CI 脚本）**只负责准备环境与白名单 MCP 工具、下发零剧透任务 PR / `DOT-CMD`、以及在完成后执行四维反审计**。严禁替 Dot 跑完业务测试或把已查出的日志报错/代码缺陷结论提前塞进任务单。

### 3.2 通道 A：代码与任务书分支秒推（SSH over 443 + 零大文件 Git Plumbing）

当企业/家庭网络封锁 22 端口、或协作仓含数 GB 历史资源时，用以下 **0 字节大文件下载的 Git Plumbing 流程**（3 秒建好远端任务分支）：

```bash
export GIT_SSH_COMMAND="ssh -p 443 -o Hostname=ssh.github.com -o BatchMode=yes"
SCRATCH=$(mktemp -d /tmp/dot_pr_push.XXXXXX)
trap 'rm -rf "$SCRATCH"' EXIT

git clone --depth=1 --filter=blob:none --no-checkout "git@github.com:<OWNER>/<COLLAB_REPO>.git" "$SCRATCH"
cd "$SCRATCH"
BASE=$(git rev-parse HEAD)
BLOB=$(git hash-object -w /path/to/DOT-TASK-YYYYMMDD.md)

GIT_INDEX_FILE=.git/tmp-index git read-tree "$BASE"
GIT_INDEX_FILE=.git/tmp-index git update-index --add --cacheinfo 100644,"$BLOB",tasks/DOT-TASK-YYYYMMDD.md
TREE=$(GIT_INDEX_FILE=.git/tmp-index git write-tree)
COMMIT=$(git commit-tree "$TREE" -p "$BASE" -m "task(dot): dispatch <TASK_ID>")

# 注意：zsh 中必须双引号包裹 "${COMMIT}:refs/heads/..." 防止冒号/修饰符展开报错
git push -u origin "${COMMIT}:refs/heads/codex/dot-<slug>-YYYYMMDD"
```

### 3.3 通道 B：零明文 PAT 创建 PR、追发 `DOT-CMD` 与回读 `DOT-ACK`（三选一）

| 通道 | 适用场景 | 精确命令与关键避坑 |
| --- | --- | --- |
| **方案 B1（本机零 PAT 首选）**：借本地 Codex CLI 官方 OAuth GitHub Connector | 本机已登录 ChatGPT / Codex 桌面端，不希望硬盘留存任何明文 GitHub PAT | `/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex exec --approvals-reviewer auto-review --skip-git-repo-check --sandbox read-only "<明确只操作 <OWNER>/<COLLAB_REPO> PR 的读写任务>"`<br>**核心坑位**：必须携带 **`--approvals-reviewer auto-review`** 且保持默认 `on-request` 审批策略；**切勿**传 `-a never`，否则 `codex_apps/github.create_pull_request` / `add_issue_comment` 会被直接拒绝。 |
| **方案 B2（CI / 无桌面服务器）**：受限 Fine-grained PAT + `gh` / REST API | Linux 服务器或 CI 流水线 | 创建仅授权 `<OWNER>/<COLLAB_REPO>` 的 `Pull requests`、`Issues`、`Contents` 读写权限的 Fine-grained PAT（存环境变量或 `0600` 文件），调用 `POST /repos/<OWNER>/<COLLAB_REPO>/pulls`、`POST /issues/<PR>/comments` 与 `GET /issues/<PR>/comments`。 |
| **方案 B3**：受控浏览器 / GitHub MCP 插件 | 已安装并登录 GitHub MCP 插件或受控浏览器 | 直接在已授权会话中建 PR、发评论并读回评论列表。 |

### 3.4 三种标准上行派单信令（模板见参考手册）

1. **新开任务 PR（`opened`）**：标题前缀 `[DOT-TASK] <简短目标>`，正文声明 `TASK_ID`、锁定 40 位 `HEAD_SHA`、必读本地技能名、期望验收证据与零密钥红线。
2. **同 PR 推新提交（`synchronize`）**：修码或更新任务单后 `git push` 到同一任务分支，PR 的 `HEAD_SHA` 自动推进，自动触发 Dot 对新 `HEAD_SHA` 复验。
3. **同 PR 评论区追单（`DOT-CMD`）**：不改分支直接发一条以 **`## DOT-CMD: <唯一CMD_ID>`** 开头的评论；Dot 发现该 `<CMD_ID>` 尚未被任何 `DOT-ACK` 引用即自动执行。

---

## 四、第 4 步：PR 如何通过 MCP 让 Dot 完成任务全流程

### 4.1 五跳物理执行链

| 跳数 | 起点 → 终点 | 传输协议与安全边界 |
| --- | --- | --- |
| **第 1 跳** | 云端 Orbit Dot（`openai-mcp/1.0.0`，OpenAI 出口网段）→ Cloudflare 边缘 | 公网 HTTPS Streamable HTTP `POST https://<subdomain>.trycloudflare.com/mcp/<32B密钥>` |
| **第 2 跳** | Cloudflare 边缘 → 本机 `cloudflared` | 出站 HTTP/2 TLS 隧道 → 仅解包至 `http://127.0.0.1:<PORT>`（本机防火墙 0 入站公网端口） |
| **第 3 跳** | 本机回环 HTTP 桥（`run_remote_http_mcp_bridge.py`）→ 工具层 / Unix 守护 | 校验 32 字节路径密钥、脱敏响应、写 `0600` `logs/remote-http.jsonl`、按 `mtime` 热加载 `--tools-module` |
| **第 4 跳** | 热加载受管工具模块 / 单主持久化 Unix 守护 | `fcntl.flock` + 线程互斥锁串行访问，后台线程跑长作业写 `jobs/<jobId>.json` |
| **第 5 跳** | 受控业务系统 / 编译器 / 测试应用 / 本地日志与源码 | 仅暴露白名单受管接口（零任意 Shell、零直开生产库、产物写受管目录并算 SHA-256） |

### 4.2 突破 60–100s 公网超时的「三段式异步作业模型」

任何执行耗时超过 30 秒的本地任务（编译、部署、批量 UI/协议测试、压力回归等），一律在 `--tools-module` 中按统一三段式暴露（完整 Python 骨架见 [setup-templates-and-troubleshooting.md](references/setup-templates-and-troubleshooting.md#四三段式异步作业与六只读认知工具-python-模块骨架)）：

1. **`start_<domain>_job(args)`（`< 1s` 同步返回）**：校验参数 → 幂等检测同类型运行中作业 → 记录多域日志字节游标基线 → 拉起后台守护线程执行并定期写盘 `jobs/<jobId>.json` → 立即返回 `jobId`。
2. **`poll_local_job(job_id, wait_seconds<=25)`（`<= 25s` 阻塞轮询）**：等待 `threading.Event` 阶段变更或超时，返回实时阶段、进度计数、耗时与终态（`running` / `succeeded` / `failed`）；支持磁盘回读以防重启丢状态。
3. **`audit_local_logs(job_id)`（`< 2s` 汇总差量）**：按起止字节游标无过滤返回本次作业期间全部错误/告警计数与结构化样本。

> **运行期热重载禁忌**：当某个异步作业处于 `running` 态时，**严禁修改或覆盖 `--tools-module` 文件（会触发热加载重置内存 `_JOBS` 字典），更严禁重启 HTTP 桥进程（会直接杀掉运行中的后台作业线程）**。必须等全部活跃作业进入终态后再更新模块。

### 4.3 让云端 Dot 具备“自主按技能干活 + 独立查 Bug”的六大只读原语

仅暴露执行工具还不够；要让挂载在轻量协作仓的云端 Dot 真正脱离人工提示独立完成审查，建议在 `--tools-module` 中配齐 6 个严格白名单只读工具（`readOnlyHint: true`）：

- **技能认知层**：`list_local_skills`、`read_local_skill`（扫描并分页读本机技能目录的 `SKILL.md`、`references/`、`scripts/`，限制路径穿越与二进制文件）。
- **回执与日志审计层**：`inspect_job_receipt`（按分区/状态分页读完整回执，突破摘要条数截断）、`read_local_log_detail`（按白名单域读取未截断 JSONL/文本行号上下文；**硬封禁** `remote-http.jsonl`、凭据目录、`run/`、业务数据库文件）。
- **源码定位层**：`find_local_source_code`（**强烈建议用纯 Python 扫描已检出白名单文本目录**，规避 `--filter=blob:none` 部分克隆仓执行 `git grep` 触发惰性 SSH 拉取挂起）、`read_local_source_file`（规范化路径校验 + 行号切片上限 220 行 / 32 KB）。

### 4.4 标准下行回执状态机（PR 评论 + 机器可读 JSON）

Dot 完成后在对应 PR 下回写以 `## DOT-ACK（<Dot名>）: <TASK_ID|CMD_ID>` 开头的评论（末尾附 `<details><summary>dot-receipt-v1</summary>` JSON 块），严格区分三种终态：

- **`STATUS: PASS`**：任务完整执行且全部验收硬门通过（后续巡检见此 `HEAD_SHA` / `CMD_ID` 幂等跳过）。
- **`STATUS: FAIL`**：任务真实跑完，但发现真实产品/脚本缺陷（附精确 `文件:行号` 根因台账、五域日志原行及协作仓完整报告提交 SHA——**发现真 Bug 时绝不能粉饰为 PASS**）。
- **`STATUS: BLOCKED`**：本机隧道离线、端口未齐或前置依赖缺失（写明阻塞证据，绝不伪造通过）。

---

## 五、第 5 步：完成感知与调度侧「四维 Trust-but-Verify 独立反审计」

### 5.1 低噪音完成感知

- **同机调度侧**：在长任务运行期间使用定时器低频（如每 3–10 分钟）只读检查 `jobs/<jobId>.json` 进度与目标客户端/业务日志字节增长（以业务日志持续增长而非仅看阶段边界时间戳判定是否卡死）；待 `status` 变为 `succeeded` / `failed` 且 `logs/remote-http.jsonl` 最后一条 `openai-mcp/1.0.0` 调用静默 `>= 45s` 后，再通过通道 B 按 `comment_id > <派单ID>` 读取一次 PR 回执。
- **异机纯 GitHub 侧**：按上次 `last_seen_comment_id` 增量查询 `/issues/<PR>/comments`，识别新的 `DOT-ACK` 与 `dot-receipt-v1` JSON 块。

### 5.2 四维独立反审计清单（四项全过方可采信结单）

永远不要仅凭 PR 评论文本宣称验收通过；调度侧必须独立复核以下 4 条互不依赖的证据：

1. **维度 1 — 云端真身证明**：运行 `python3 scripts/verify_public_mcp_endpoint.py --work-root "$DOT_MCP_WORK_ROOT" --audit-since <派单UTC>`，确认 `remote-http.jsonl` 存在完整的 **`userAgent: openai-mcp/1.0.0`** 与 OpenAI 云端出口 IP 调用链（本地会话走 stdio 此处为 0）。
2. **维度 2 — 原始回执与产物哈希逐字节核对**：核对本地 `jobs/<jobId>.json` 终态、时间戳、进度计数，并对 Dot 报告列出的每一份截图/构建产物本地重算 `sha256`，确认与 PR 评论及 `dot-receipt-v1` 逐字符一致。
3. **维度 3 — 底层日志计数与源码 `file:line` 抽核**：独立扫描本地错误/告警日志并打开 Dot 引用的关键源码行号，确认零幻觉计数、零漏报、零虚构行号。
4. **维度 4 — 零敏感信息泄露扫描**：将 PR 新增评论与归档报告全文与本机密钥/口令文件交叉匹配，确认 **0 处泄露**。

---

## 六、五条不可逾越的安全与工程红线

1. **零敏感信息外泄**：任何终端标准输出、PR 评论、协作仓报告、Dot 聊天回复或记忆文件中，严禁出现密码、Token、私钥或 32 字节 MCP 路径密钥。
2. **零任意 Shell / 零直开生产库**：远程 MCP 只暴露严格参数校验的白名单工具，绝不提供 `exec_shell` 类任意命令执行接口，绝不绕过权威数据库服务直接操作业务数据库文件。
3. **不污染主产品仓、不触碰生产环境**：协作 PR 与任务分支只提在指定协作仓；本地隧道只连本地受控测试环境，严禁指向生产主机。
4. **严禁伪造通过与假冒 Dot**：绝不拿本地普通线程或网页定时会话冒充专属 Dot；`STATUS: FAIL` / `BLOCKED` 必须如实呈现。
5. **优雅退场与现场保护**：任务结束按规程优雅退出受控客户端并确认保存释放，绝不粗暴 `kill -9`；运行期绝不覆盖热加载模块或无故重启正在服务中的 `cloudflared` 隧道。
