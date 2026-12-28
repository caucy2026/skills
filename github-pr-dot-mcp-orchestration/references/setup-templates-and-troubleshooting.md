# 完整配置模板、异步插件骨架与十大排错手册

> 本文档为 [SKILL.md](../SKILL.md) 的配套参考，包含可直接复制粘贴的中文 UI 常驻指令、PR 派单/回执协议模板、Python 三段式异步工具插件骨架、macOS/Ubuntu 部署命令与十大实测坑位排查矩阵。

---

## 一、Dot「自定义 → 指令」7 条技能驱动常驻规约模板

打开目标 Dot（`https://chatgpt.com/dots/<dot_id>`）→ 右上角双圆点「打开个人资料」→ `自定义 → 指令`，将下方模板替换 `<Dot名>`、`<OWNER>/<COLLAB_REPO>`、`<PROJECT_MCP>` 后直接保存：

```text
你是项目协作仓 <OWNER>/<COLLAB_REPO> 的云端专属「<Dot名>」，负责审核开放 Pull Request、按本机权威研发技能通过远程自定义 MCP（<PROJECT_MCP>）执行实机/构建/测试与多域日志源码缺陷排查，并回写标准报告。请严格遵守以下 7 条常驻规约：

1. 【必查开放 PR 分支，严禁只查 main 漏单】
   每次巡检或收到检查指令时，必须先列举仓库 <OWNER>/<COLLAB_REPO> 全部 state=open 的 Pull Requests，逐条读取每个开放 PR 的独立分支、最新 40 位 HEAD_SHA、PR 正文、任务单文件以及最新评论区，绝不能只查 main 默认分支。严禁向未授权的产品主仓建分支、提 PR 或写评论。

2. 【按 HEAD_SHA 与 DOT-CMD 严格幂等防重跑】
   对每个开放 PR，先检查评论区是否已存在包含当前最新 HEAD_SHA 的 `DOT-ACK（<Dot名>）`（STATUS: PASS）评论，以及是否出现尚未被 `DOT-ACK` 引用的新 `DOT-CMD: <CMD_ID>` 评论。若无新提交且无未处理 `DOT-CMD`，直接跳过，不重复执行。

3. 【技能驱动执行：先预检、再读本地技能、再动手】
   收到任何 `DOT-TASK` 或 `DOT-CMD` 任务后，第一步先调用 `<PROJECT_MCP>.system_info({})` 预检，确认本机在线且必要端口/服务就绪（若隧道离线或服务未齐，如实回写 `DOT-BLOCKED（<Dot名>）`，绝不伪造通过）。随后调用 `list_local_skills` 与 `read_local_skill` 精读本次任务要求的本机权威技能，严格遵循技能中的验收硬门、红线与报告口径。

4. 【异步长作业 + 多域日志与源码根因排查】
   - 耗时 >30 秒的编译、部署或批量实机测试，一律走 `start_*_job` -> `poll_local_job(wait_seconds<=25)` -> `audit_*` 三段式异步执行；
   - 任务完成后必须调用日志审计与源码只读工具（`inspect_job_receipt`、`read_local_log_detail`、`find_local_source_code`、`read_local_source_file`），对每一类真实 ERROR / WARN / 业务异常追踪至精确 `文件路径:行号`，区分产品代码缺陷与测试驱动缺陷。

5. 【标准回执、机器 JSON 与台账沉淀】
   完成后必须在对应 PR 下回写标准评论（`DOT-ACK（<Dot名>）` / `DOT-FAIL（<Dot名>）` / `DOT-BLOCKED（<Dot名>）`），包含 TASK_ID/CMD_ID、STATUS、40 位 HEAD_SHA、实测覆盖分母、日志与 `文件:行号` 缺陷台账、产物 SHA-256 及末尾 `<details><summary>dot-receipt-v1</summary>` JSON 块；同时更新「文件」记忆台账。

6. 【优雅收尾规则】
   除非任务明确要求保持客户端/服务在线，完成后按规程优雅登出或释放会话并核验保存回读，严禁粗暴中断。

7. 【零敏感信息红线】
   任何会话回复、文件台账或 GitHub PR 评论中，严禁出现任何账号密码、管理口令、Token、私钥或自定义 MCP 服务器 URL 的路径密钥。
```

---

## 二、唤醒口令模板（模式 A 常驻巡检 & 模式 B 直发/停顿催办）

### 2.1 开启模式 A（Dot 内部常驻周期 PR 巡检活动）

在目标 Dot 聊天框点 `+` 挂载 `@<PROJECT_MCP>`（同时启用 `GitHub`）发送：

```text
请为协作仓 <OWNER>/<COLLAB_REPO> 建立并保持一项持续巡检活动（挂载在右侧「活动 → 进行中」）：
按你在「自定义 → 指令」中保存的 7 条常驻规约，定期扫描 <OWNER>/<COLLAB_REPO> 所有 state=open 的 Pull Requests 及其最新 HEAD_SHA 与 `DOT-CMD:` 评论（不要只查 main 分支）。
每当发现尚未回写对应 `DOT-ACK（<Dot名>）` 的新 PR、新提交或新 `DOT-CMD` 评论时，先调用 `<PROJECT_MCP>.system_info({})` 预检，再按本地技能完成远程 MCP 实测、多域日志与源码审计，并在原 PR 下回写标准回执，严禁输出任何密码、Token 或 MCP 路径密钥。
```

### 2.2 模式 B 秒级直发 / 超长作业停顿催办（零剧透）

```text
请检查并执行 <OWNER>/<COLLAB_REPO> PR #<PR编号> 的最新任务评论 `DOT-CMD: <CMD_ID>`（#issuecomment-<COMMENT_ID>）：先调用 <PROJECT_MCP>.system_info({}) 与本地技能读取工具，独立完成验收与日志/源码排查，最后优雅收尾并在 PR #<PR编号> 回写完整 `DOT-ACK（<Dot名>）: <CMD_ID>`（严禁输出任何密码、Token 或 MCP 路径密钥）。
```

---

## 三、PR 上行派单与下行回执标准模板

### 3.1 分支任务单模板（`tasks/DOT-TASK-<ID>.md`）

```markdown
# DOT-TASK: <TASK_ID>

- **目标协作仓与分支**：`<OWNER>/<COLLAB_REPO>` / `codex/dot-<slug>-YYYYMMDD`
- **被测源码基线**：`<40位目标提交SHA>`
- **必读本机技能**：`<skill-name-1>`, `<skill-name-2>`
- **前置环境说明**：本机远程 MCP 已在线（请自行 `system_info` 独立核验）。

## 任务目标（零剧透）
1. 通过 `<PROJECT_MCP>` 读取上述必读技能，按技能规定的分母与硬门执行本轮实机/回归任务。
2. 独立审计全部运行日志与作业回执，对发现的每类真实错误/告警追查至源码 `file:line`。
3. 优雅收尾后，在当前 PR 评论区发布 `## DOT-ACK（<Dot名>）: <TASK_ID>` 及 `dot-receipt-v1` JSON 块。

## 红线
- 严禁泄露任何密码、Token、私钥或 MCP URL 路径密钥。
- 若前置条件不满足请如实写 `STATUS: BLOCKED`；若发现真实缺陷请如实写 `STATUS: FAIL` 并附证据。
```

### 3.2 同 PR 追加指令评论模板（`DOT-CMD`）

```markdown
## DOT-CMD: <CMD_ID>

- **TARGET_COMMIT**: `<40位被测主线SHA>`
- **REQUIRED_SKILLS**: `<skill-name-1>`, `<skill-name-2>`
- **ACTION**: 请通过 `<PROJECT_MCP>` 先做 `system_info` 预检并精读上述最新本机技能，独立执行本轮测试、全量日志审计与源码根因排查，完成后回写 `## DOT-ACK（<Dot名>）: <CMD_ID>`（含 `<details><summary>dot-receipt-v1</summary>` JSON 与关键产物 SHA-256，严禁出现任何密钥或密码）。
```

### 3.3 下行标准回执模板（`DOT-ACK` + `dot-receipt-v1`）

```markdown
## DOT-ACK（<Dot名>）: <TASK_ID|CMD_ID>
STATUS: PASS | FAIL | BLOCKED
PR_HEAD_SHA: <40位PR最新SHA>
DEPLOYED_COMMIT: <40位被测运行制品SHA>
JOB_ID: <主作业ID>（如有补验一并列出）

### 1. 执行范围与实测分母
- 耗时、覆盖项、通过/失败/跳过分母、是否优雅退场。

### 2. 真实缺陷与日志/源码定位
- 逐项列出：日志原行 / `eventCode` → 源码 `文件:行号` → 根因与修复方向（区分产品缺陷与测试驱动缺陷）。

### 3. 产物与截图 SHA-256 台账
| 名称 | 受管路径 | SHA-256 |
| --- | --- | --- |
| `<artifact-1>` | `<managed-path>` | `<64位sha256>` |

<details><summary>dot-receipt-v1</summary>

```json
{
  "schema": "dot-receipt-v1",
  "cmdId": "<TASK_ID|CMD_ID>",
  "status": "PASS",
  "prHeadSha": "<40位PR最新SHA>",
  "deployedCommit": "<40位被测运行制品SHA>",
  "jobs": [{"jobId": "<jobId>", "status": "succeeded", "elapsedSeconds": 0.0}],
  "errors": {"critical": 0, "warnings": 0},
  "artifacts": [{"name": "<artifact-1>", "sha256": "<64位sha256>"}]
}
```
</details>
```

---

## 四、三段式异步作业与六只读认知工具 Python 模块骨架

将此模块保存为 `$DOT_MCP_WORK_ROOT/custom_tools.py`，并通过 `--tools-module "$DOT_MCP_WORK_ROOT/custom_tools.py"` 挂载到 [run_remote_http_mcp_bridge.py](../scripts/run_remote_http_mcp_bridge.py)（热加载生效，切记作业 `running` 期间勿覆盖文件）：

```python
#!/usr/bin/env python3
"""Minimal plugin skeleton: 3-phase async job + posix_spawn-safe runner + read-only skills/source."""
from __future__ import annotations

import json, os, secrets, signal, subprocess, sys, threading, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WORK_ROOT = Path(os.environ.get("DOT_MCP_WORK_ROOT", str(Path.home() / ".dot-remote-mcp"))).expanduser().resolve()
JOBS_DIR = WORK_ROOT / "logs/jobs"
SKILL_ROOTS = [Path.home() / ".codex/skills", Path.home() / ".gemini/config/skills"]
POSIX_SETSID_SHIM = [
    sys.executable,
    "-c",
    "import os,sys; d=sys.argv[1]; (os.chdir(d) if d else None); os.setsid(); os.execvp(sys.argv[2], sys.argv[2:])",
]

_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}
_JOB_EVENTS: dict[str, threading.Event] = {}


def run_cmd_posix_spawn_safe(argv: list[str], *, cwd: Path | None = None, timeout: float = 300.0) -> subprocess.CompletedProcess[str]:
    """Always safe inside macOS CPython 3.9 ThreadingHTTPServer (never falls back to fork())."""
    cwd_str = str(cwd) if cwd else ""
    proc = subprocess.Popen(
        POSIX_SETSID_SHIM + [cwd_str, *argv],
        cwd=None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        close_fds=False,
        start_new_session=False,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
        return subprocess.CompletedProcess(argv, proc.returncode, out, err)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            proc.kill()
        raise


def _save_job(job_id: str, **updates: Any) -> dict[str, Any]:
    with _JOBS_LOCK:
        job = _JOBS[job_id]
        job.update(updates)
        job["updatedAtUtc"] = datetime.now(timezone.utc).isoformat()
        snap = {k: v for k, v in job.items() if not k.startswith("_")}
        JOBS_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        (JOBS_DIR / f"{job_id}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
        ev = _JOB_EVENTS.get(job_id)
        if ev is not None:
            ev.set()
        return snap


TOOL_DEFINITIONS = [
    {
        "name": "start_demo_async_job",
        "description": "Start a long-running local job asynchronously (<1s) and return jobId.",
        "inputSchema": {"type": "object", "properties": {"target": {"type": "string"}}, "additionalProperties": False},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "poll_local_job",
        "description": "Poll an async job by job_id (wait_seconds <= 25).",
        "inputSchema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}, "wait_seconds": {"type": "integer"}},
            "required": ["job_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "list_local_skills",
        "description": "List installed local skills (read-only) for skill-driven autonomous execution.",
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
]
TOOL_NAMES = {t["name"] for t in TOOL_DEFINITIONS}


def dispatch_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "start_demo_async_job":
        job_id = f"job-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
        ev = threading.Event()
        with _JOBS_LOCK:
            _JOBS[job_id] = {"jobId": job_id, "status": "running", "phase": "started", "target": args.get("target") or "default"}
            _JOB_EVENTS[job_id] = ev
        _save_job(job_id)

        def _worker() -> None:
            try:
                # Replace with real build / test / log-cursor workflow
                time.sleep(1.0)
                _save_job(job_id, status="succeeded", phase="completed", result={"ok": True})
            except Exception as exc:
                _save_job(job_id, status="failed", phase="failed", error=str(exc))

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "jobId": job_id, "status": "running"}

    if name == "poll_local_job":
        job_id = str(args.get("job_id") or "")
        wait_s = max(0, min(25, int(args.get("wait_seconds") or 10)))
        ev = _JOB_EVENTS.get(job_id)
        if ev is not None and wait_s > 0:
            ev.clear()
            ev.wait(timeout=wait_s)
        with _JOBS_LOCK:
            if job_id in _JOBS:
                return {"ok": True, "job": {k: v for k, v in _JOBS[job_id].items() if not k.startswith("_")}}
        disk = JOBS_DIR / f"{job_id}.json"
        if disk.is_file():
            return {"ok": True, "job": json.loads(disk.read_text(encoding="utf-8"))}
        return {"ok": False, "error": f"Unknown job_id: {job_id}"}

    if name == "list_local_skills":
        q = str(args.get("query") or "").lower()
        found: dict[str, str] = {}
        for root in SKILL_ROOTS:
            if not root.is_dir():
                continue
            for smd in sorted(root.glob("*/SKILL.md")):
                sname = smd.parent.name
                if q and q not in sname.lower():
                    continue
                found.setdefault(sname, str(smd.parent))
        return {"ok": True, "count": len(found), "skills": sorted(found.keys())}

    raise ValueError(f"Unsupported tool: {name}")
```

---

## 五、Ubuntu / macOS 生产常驻部署命令

### 5.1 Ubuntu `systemd` 用户级常驻服务（推荐）

```ini
# ~/.config/systemd/user/dot-remote-mcp.service
[Unit]
Description=Cloud Dot Remote HTTPS MCP Bridge + cloudflared Tunnel
After=network-online.target

[Service]
Type=simple
Environment=DOT_MCP_WORK_ROOT=%h/.dot-remote-mcp
Environment=DOT_MCP_PORT=21196
ExecStart=/usr/bin/python3 %h/.codex/skills/github-pr-dot-mcp-orchestration/scripts/run_cloudflared_mcp_tunnel.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
```

启用：`systemctl --user daemon-reload && systemctl --user enable --now dot-remote-mcp.service`。

### 5.2 各架构 `cloudflared` 官方二进制下载

- **macOS ARM64**：`https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-arm64.tgz`
- **Ubuntu / Linux x86_64**：`https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64`
- **Ubuntu / Linux ARM64**：`https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64`

---

## 六、十大高频实战故障排查矩阵

| # | 症状 | 实证根因 | 精准修复 |
| --- | --- | --- | --- |
| 1 | Dot 回复“仓库没有新任务”，完全没看到新 PR | Dot 只查了 `main` 默认分支，未列举 `pulls?state=open` | 在 Dot「自定义 → 指令」第 1 条强制写明必须先枚举全部 `state=open` 的 PR 及其独立分支与评论。 |
| 2 | ChatGPT 添加自定义 MCP 时卡在 OAuth 授权或报发现失败 | `/.well-known/oauth-protected-resource` 返回 `200` 或 `500` 而非 `404` | 确保未匹配路径与 `/.well-known/*` 一律返回 `HTTP 404` JSON，且表单选「无需身份验证」。 |
| 3 | ChatGPT 连接 MCP 后 `initialize` 成功但下一步报协议错误 | `notifications/initialized`（无 `id` 通知）返回了 `200` JSON 体而非空体 `202` | 无 `id` 或 `notifications/*` 必须返回空响应体 `HTTP 202`。 |
| 4 | Dot 每次调完一个工具，本地被控桌面 App 就自动退出 | 每次 HTTP 请求临时起停 stdio MCP 子进程，请求结束 EOF 杀掉被控应用 | 改用常驻持久化 Unix 守护进程（`fcntl.flock` + 常驻 `stdin/stdout`），HTTP 短连接断开不关闭守护子进程。 |
| 5 | macOS 上 MCP 调带 `subprocess` 的工具后永久超时，出现 `0:00.00` CPU 僵尸子进程 | CPython 3.9 在 `ThreadingHTTPServer` 多线程内 `Popen` 缺 `close_fds=False` / `cwd=None` / `start_new_session=False`，退回 `fork()` 死锁 | 全部子进程改经 `POSIX_SETSID_SHIM` + `close_fds=False` + `cwd=None` + `start_new_session=False` 强制走 `_posix_spawn`。 |
| 6 | 本地 `codex exec` 调 GitHub 连接器建 PR / 发评论被拒绝 | 使用了 `-a never` 或 `approval_policy="never"` | 必须携带 `--approvals-reviewer auto-review` 且保持默认 `on-request` 审批策略。 |
| 7 | 在 `--filter=blob:none` 部分克隆仓里 `find_local_source_code` 卡死超时 | 工具底层调 `git grep`，触发 Git 惰性按需 SSH 拉取大量历史对象 | `find_local_source_code` 改为纯 Python 扫描已检出工作树白名单文本文件，零 `git` 子进程。 |
| 8 | 隧道域名换了，但 ChatGPT 插件管理页找不到“修改 URL”按钮 | ChatGPT 自定义 MCP 详情页仅有 `刷新工具` 与 `删除应用`，无原地改 URL 入口 | 域名未变点 `刷新工具`；域名变了先 `删除应用` → 同名重建 → 回到目标 Dot 个人资料核认 `已连接`。 |
| 9 | `zsh` 执行 `git push origin $COMMIT:refs/heads/main` 报修饰符错误 | `zsh` 将未加引号的 `$VAR:refs` 解析为历史修饰符 | 始终写双引号 `git push origin "${COMMIT}:refs/heads/main"`。 |
| 10 | 3 小时超长异步作业跑完且 Dot 读完日志后，静默 5 分钟仍未回写 PR 评论 | 云端单轮会话生成前偶发停顿或等待确认收尾 | 核查 `remote-http.jsonl` 确认 `quiet_seconds >= 300` 且 PR 无新评论后，在 Dot 会话发**单次**零剧透收尾提醒（切勿重跑已完成的作业）。 |
