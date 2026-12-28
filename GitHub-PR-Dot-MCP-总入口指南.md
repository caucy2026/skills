# GitHub PR × 云端专属 Dot × 远程自定义 MCP 总入口指南（独立于业务主线）

> **一页总览**：本指南是「**普通/本地智能体 ↔ GitHub 协作仓 PR ↔ OpenAI 云端专属 Orbit Dot ↔ 本机远程 HTTPS 自定义 MCP ↔ 四维独立反审计**」跨智能体协同体系的**唯一总入口文档**。完全独立于任何具体产品主线仓库，适用于任意 macOS / Ubuntu 项目从 0 开始 15 分钟打通端到端自动化闭环。

---

## 一、全局资源导航地图（按需直达）

| 模块 | 仓库路径（可直接点击） | 适用角色与用途 |
| --- | --- | --- |
| **总入口指南（本文）** | [GitHub-PR-Dot-MCP-总入口指南.md](GitHub-PR-Dot-MCP-总入口指南.md) | 团队负责人、新成员、任意智能体首次接手时的总目录与五步通关清单 |
| **核心执行技能** | [github-pr-dot-mcp-orchestration/SKILL.md](github-pr-dot-mcp-orchestration/SKILL.md) | 智能体完整实操规范：三大误区纠偏、四域架构、ChatGPT 四入口配置、零 PAT 建 PR、三段式异步作业与四维反审计 |
| **模板与十大排错手册** | [setup-templates-and-troubleshooting.md](github-pr-dot-mcp-orchestration/references/setup-templates-and-troubleshooting.md) | 直接复制的 7 条常驻指令、模式 A/B 唤醒口令、`DOT-TASK`/`DOT-CMD`/`DOT-ACK` 模板、异步插件 Python 骨架、`systemd` 服务与十大故障速查 |
| **本机回环 HTTP MCP 桥** | [run_remote_http_mcp_bridge.py](github-pr-dot-mcp-orchestration/scripts/run_remote_http_mcp_bridge.py) | 零第三方依赖（Python 3.9+），自带 `system_info`，支持 `--tools-module` 热加载与 `--daemon-sock` 守护转发、脱敏与 JSONL 审计 |
| **HTTPS 隧道监督器** | [run_cloudflared_mcp_tunnel.py](github-pr-dot-mcp-orchestration/scripts/run_cloudflared_mcp_tunnel.py) | 托管 HTTP 桥 + 官方 `cloudflared` HTTP/2 出站隧道；HTTP 桥重启时不重启隧道，写出 `0600` 端点文件 |
| **冒烟与反审计工具** | [verify_public_mcp_endpoint.py](github-pr-dot-mcp-orchestration/scripts/verify_public_mcp_endpoint.py) | 一键跑 7 项公网协议/安全冒烟校验（`--smoke`）与 `remote-http.jsonl` 云端真身统计（`--audit-since`） |
| **Codex 技能元数据** | [openai.yaml](github-pr-dot-mcp-orchestration/agents/openai.yaml) | Codex / ChatGPT 技能显示名与 `$github-pr-dot-mcp-orchestration` 默认提示词 |

### 新机器一键安装本技能（macOS / Ubuntu 通用）

```bash
export GIT_SSH_COMMAND="ssh -p 443 -o Hostname=ssh.github.com -o BatchMode=yes"
TMP=$(mktemp -d) && git clone --depth=1 --filter=blob:none --sparse git@github.com:caucy2026/skills.git "$TMP" && \
  git -C "$TMP" sparse-checkout set github-pr-dot-mcp-orchestration && \
  mkdir -p "$HOME/.codex/skills" "$HOME/.gemini/config/skills" && \
  cp -R "$TMP/github-pr-dot-mcp-orchestration" "$HOME/.codex/skills/" && \
  cp -R "$TMP/github-pr-dot-mcp-orchestration" "$HOME/.gemini/config/skills/" && \
  rm -rf "$TMP"
```

---

## 二、全链路架构总图与三方职责边界

```mermaid
flowchart LR
    OWN["所有者 (人工仅首次 5 分钟 UI 授权)"] -.->|"绑定 GitHub 协作仓 + 自定义 MCP"| DOT
    AG["调度侧普通智能体<br/>(零剧透派单 + 四维反审计)"] -->|"1. SSH-443 Plumbing 推分支<br/>2. 零明文 PAT 建 PR / 发 DOT-CMD"| PR
    PR["GitHub 协作仓开放 PR<br/>(唯一共享异步消息总线)"] <-->|"3. 扫描 state=open PR 与 HEAD_SHA<br/>6. 回写 DOT-ACK + dot-receipt-v1"| DOT
    DOT["OpenAI 云端专属 Orbit Dot<br/>(MCP Client · openai-mcp/1.0.0)"] -->|"4. HTTPS Streamable HTTP POST<br/>/mcp/<32B密钥>"| TUN
    TUN["cloudflared 出站隧道<br/>+ 回环 HTTP MCP 桥 (127.0.0.1)"] -->|"5. 白名单工具 / 三段式异步作业<br/>+ 只读技能/日志/源码工具"| HOST["本机受控系统<br/>(应用 / 编译器 / 测试 / 日志 / 源码)"]
    HOST -.->|"0600 remote-http.jsonl<br/>jobs/*.json + 产物 SHA-256"| AG
```

### 核心职责与不可逾越的边界

| 角色 | 应该做什么 | 绝对禁止做什么 |
| --- | --- | --- |
| **所有者（人）** | 首次在 ChatGPT 完成 `GitHub` 插件授权、添加自定义 MCP URL、粘贴 Dot 7 条常驻指令。 | 无需每次手工操作；绝不在聊天或 PR 中粘贴密码、Token 或 MCP 密钥路径。 |
| **调度侧普通智能体** | 准备本地环境与白名单 MCP；在协作仓开 `[DOT-TASK]` PR 或发 `DOT-CMD`；事后独立完成四维反审计。 | **严禁替 Dot 跑业务测试**；严禁把已查出的日志/源码结论塞进派单剧透；严禁污染业务主线仓。 |
| **云端专属 Orbit Dot** | 扫描 `pulls?state=open` → 按 `HEAD_SHA`/`CMD_ID` 幂等判重 → `system_info` 预检 → 读本地权威技能 → 跑异步作业与日志/源码定位 → 回写 `DOT-ACK`/`FAIL`/`BLOCKED`。 | **严禁拿本地 `codex://threads` 或网页普通 `scheduled` 冒充 Dot**；严禁只扫 `main` 漏 PR 分支；发现真缺陷不得粉饰为 `PASS`。 |

> **方向铁律**：MCP 调用方向是单向的（**云端 Dot = MCP Client**，本机 = MCP Server），外部程序无法经 MCP 反向呼叫 Dot；所有“外部派单 → Dot 感知”均走 **GitHub 协作仓 PR**，所有“Dot 控本机”均走 **本机 HTTPS 自定义 MCP**。

---

## 三、从 0 到 1 五步通关清单（15 分钟跑通首轮闭环）

| 步骤 | 目标与关键动作 | 唯一通过判据 | 详参入口 |
| --- | --- | --- | --- |
| **Step 1：本机起 HTTPS MCP** | 安装官方 `cloudflared` → 脱离会话启动 `run_cloudflared_mcp_tunnel.py`（仅监听 `127.0.0.1:21196`，`0600` 生成 32 字节路径密钥）→ 运行 `verify_public_mcp_endpoint.py --smoke`。 | 7 项冒烟全 `PASS`：`initialize=200`、`notifications=202`、`tools/list=200`、`system_info=200`、非法口令/`/.well-known/*`/公网 `/healthz` 全 `404`。 | [SKILL.md §一](github-pr-dot-mcp-orchestration/SKILL.md#一从-0-开始第-1-步在本机macos--ubuntu部署远程-https-自定义-mcp) |
| **Step 2：ChatGPT 绑定 GitHub 与 Dot** | ① `设置 → 插件` 授权协作仓给 `GitHub`（低风险自动放行）；② `插件 → 添加自定义 MCP 服务器` 填 `mcp_url` 选「无需身份验证」并设 `允许使用所有工具`；③ 目标 Dot 个人资料确认 `GitHub` + 自定义 MCP 双「已连接」，写入角色与 **7 条常驻指令**；④ 开启模式 A 常驻巡检（或模式 B 直发 / 模式 C 原生事件）。 | 目标 Dot 实际调用 `system_info({})` 成功返回本机信息，且本机 `logs/remote-http.jsonl` 出现 `openai-mcp/1.0.0` `isError=false` 记录（仅保存 URL 不算通过）。 | [SKILL.md §二](github-pr-dot-mcp-orchestration/SKILL.md#二从-0-开始第-2-步在-chatgpt-中通过-github-绑定专属-dot) |
| **Step 3：智能体建 PR / 发 `DOT-CMD`** | 通道 A 用 `SSH-443 + GIT_INDEX_FILE` 零大文件 3 秒推送任务分支；通道 B 用本地 `codex exec --approvals-reviewer auto-review`（零明文 PAT）或受限 Fine-grained PAT 开 `[DOT-TASK]` PR 或追加 `## DOT-CMD: <CMD_ID>` 零剧透评论。 | PR 已处于 `open` 状态（或评论已生成且记下 `comment_id` 与 40 位 `HEAD_SHA`），全文零剧透、零敏感信息。 | [SKILL.md §三](github-pr-dot-mcp-orchestration/SKILL.md#三第-3-步普通智能体如何创建-pr追加-dot-cmd-与回读-dot-ack) |
| **Step 4：PR 经 MCP 驱动 Dot 完工** | Dot 经五跳链调本机 MCP：耗时 >30s 任务走 `start_*`（`<1s`）→ `poll_local_job(<=25s)` → `audit_*` 三段式异步模型；配合 6 个只读认知工具（`list/read_local_skill`、`inspect_job_receipt`、`read_local_log_detail`、纯 Python `find_local_source_code`、`read_local_source_file`）独立查清根因并回写 `DOT-ACK` + `dot-receipt-v1` JSON。 | PR 出现 `id > 派单ID` 的 `## DOT-ACK（<Dot名>）` 评论，附完整分母、日志/源码 `file:line` 台账、产物 SHA-256 与可机读 JSON 块。 | [SKILL.md §四](github-pr-dot-mcp-orchestration/SKILL.md#四第-4-步pr-如何通过-mcp-让-dot-完成任务全流程) |
| **Step 5：四维 Trust-but-Verify 反审计** | ① 跑 `verify_public_mcp_endpoint.py --audit-since` 核 `openai-mcp/1.0.0` 云端真身；② 核本地 `jobs/*.json` 与全部产物 `sha256`；③ 独立抽核底层日志计数与源码 `file:line`；④ 交叉扫描 PR 评论确认零密钥泄露。 | 4 维 100% 吻合方可采信结单；若为 `FAIL`，直接依据已证 `file:line` 修复后推新 `HEAD_SHA` 或窄回归 `DOT-CMD`。 | [SKILL.md §五](github-pr-dot-mcp-orchestration/SKILL.md#五第-5-步完成感知与调度侧四维-trust-but-verify-独立反审计) |

---

## 四、这套通用架构可承载的任务全景（不限于单一业务）

| 任务大类 | 典型异步工具与只读工具组合 | 适用场景 |
| --- | --- | --- |
| **构建、门禁与受管部署（DevOps）** | `sync_repo` + `start_build_and_deploy` + `poll_local_job` + `system_info` | 增量编译、静态门禁、签名验包、多节点服务冷启与端口健康核对 |
| **桌面 / 移动 / Web 实机全量批测** | `start_<suite>_sweep` + `poll_local_job` + `inspect_job_receipt` + 截图 SHA-256 | 跨界面/全功能自动化巡检、失败子集定向窄回归 |
| **技能驱动多域日志与源码根因审计** | `list/read_local_skill` + `read_local_log_detail` + `find/read_local_source` | 零剧透自主按团队技能审查错误日志、追查精准 `文件:行号` 缺陷台账 |
| **压测、长稳与产物归档** | `start_load_test` + `poll_local_job` + `audit_local_logs` | 长时间并发压测、内存/延迟监控与自动化验收报告归档 |

---

## 五、三句即插即用启动口令（复制替换尖括号即可）

1. **给本地普通智能体（从 0 搭建并验证本机 HTTPS MCP）**：
   > 请先阅读 `$github-pr-dot-mcp-orchestration`（`github-pr-dot-mcp-orchestration/SKILL.md`），按第 1 步在 `$HOME/.dot-remote-mcp` 安装 `cloudflared`、脱离会话启动 `run_cloudflared_mcp_tunnel.py`，并运行 `verify_public_mcp_endpoint.py --smoke` 验证全部 7 项通过（严禁打印密钥路径）。
2. **给本地普通智能体（零剧透发任务 PR / `DOT-CMD` 并完成反审计）**：
   > 请按 `$github-pr-dot-mcp-orchestration` 第 3 与第 5 步，向协作仓 `<OWNER>/<COLLAB_REPO>` PR `#<编号>` 追加零剧透指令 `DOT-CMD: <CMD_ID>`（要求云端 Dot 读取本机技能 `<skill-name>` 后独立测试并审计日志与源码）；待 Dot 回写 `DOT-ACK` 后执行四维独立反审计并汇报已证结论。
3. **给云端专属 Dot（开启常驻 PR 巡检或立即执行单条 PR）**：
   > 请检查协作仓 `<OWNER>/<COLLAB_REPO>` 全部 `state=open` 的 PR 及其最新 `HEAD_SHA` / `DOT-CMD`：先调 `<PROJECT_MCP>.system_info({})` 预检并读取要求的本机技能，独立执行验收、多域日志与源码 `file:line` 审计，完成后优雅收尾并在 PR 下回写标准 `DOT-ACK`（严禁包含任何密码、Token 或 MCP 路径密钥）。

---

## 六、高频必避坑位速记（详情见十大排错手册）

1. **防漏单**：Dot 常驻指令第 1 条必须写明“先枚举 `pulls?state=open`”，绝不能只看 `main`。
2. **防协议拒绝**：`/.well-known/oauth-*` 与公网 `/healthz` 必回 `HTTP 404`；无 `id` 通知必回空体 `HTTP 202`。
3. **防 macOS 多线程死锁**：`ThreadingHTTPServer` 内调子进程必须 `close_fds=False`、`cwd=None`、`start_new_session=False` + `POSIX_SETSID_SHIM`，否则 CPython 3.9 退回 `fork()` 死锁在 `0:00.00` CPU。
4. **防热重载杀作业**：有异步作业处于 `running` 时，**严禁**修改热加载工具模块或重启 HTTP 桥。
5. **防隧道换域名失效**：ChatGPT 自定义 MCP 详情页无“改 URL”按钮——同域名增删工具点 **`刷新工具`**；域名变更须 **`删除应用` → 同名重建 → 回目标 Dot 个人资料确认 `已连接`**。
6. **防零 PAT 建 PR 被拒**：本地调用 `codex exec` 使用官方 GitHub Connector 时，必带 `--approvals-reviewer auto-review` 且保持默认 `on-request` 策略，切勿传 `-a never`。

> 完整模板、Python 插件骨架与十大排错细节请继续阅读：[setup-templates-and-troubleshooting.md](github-pr-dot-mcp-orchestration/references/setup-templates-and-troubleshooting.md)。
