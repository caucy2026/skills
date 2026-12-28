#!/usr/bin/env python3
"""Portable loopback Streamable-HTTP + Legacy-SSE MCP bridge for Cloud Dot -> local host.

Listens ONLY on loopback (default 127.0.0.1:21196) and exposes:
  - /mcp/<32B-secret>            (MCP Streamable HTTP: POST, GET, DELETE, OPTIONS)
  - /mcp/<32B-secret>/sse        (Legacy 2024-11-05 HTTP+SSE stream)
  - /mcp/<32B-secret>/messages   (Legacy 2024-11-05 HTTP+SSE message endpoint)
  - /healthz                     (Loopback-only health check; 404 when forwarded via proxy)

Key design guarantees:
  1. Zero third-party dependencies (Python 3.9+ stdlib only; macOS & Linux).
  2. Works out of the box from 0 with built-in read-only `system_info`.
  3. Optional hot-reloaded Python `--tools-module` (`TOOL_DEFINITIONS`, `TOOL_NAMES`, `dispatch_tool`)
     and/or persistent Unix-socket stdio daemon (`--daemon-sock`).
  4. All unknown paths (including `/.well-known/oauth-*` and proxied `/healthz`) return 404 JSON
     so ChatGPT treats the connector as No-Auth and scanners cannot probe paths.
  5. JSON-RPC notifications (no `id` or `notifications/*`) always return empty HTTP 202.
  6. macOS CPython 3.9 multi-threaded `fork()` deadlock prevention via `close_fds=False`,
     `cwd=None`, `start_new_session=False`, and `POSIX_SETSID_SHIM`.
  7. Recursive secret scrubbing on all outgoing responses and 0600 JSONL audit logging.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import queue
import secrets
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

SUPPORTED_PROTOCOL_VERSIONS = {
    "2024-11-05",
    "2025-03-26",
    "2025-06-18",
    "2025-11-25",
}
READONLY_TOOL_EXACT = {
    "system_info",
    "poll_local_job",
}
READONLY_TOOL_PREFIXES = (
    "get_",
    "list_",
    "find_",
    "read_",
    "query_",
    "inspect_",
    "observe_",
    "audit_",
)

# CPython 3.9 on macOS only uses posix_spawn() when close_fds=False, cwd=None,
# start_new_session=False, and executable contains a path separator. Wrapping
# with a single-threaded setsid+execvp shim avoids multi-threaded fork() deadlocks.
POSIX_SETSID_SHIM = [
    sys.executable,
    "-c",
    "import os,sys; d=sys.argv[1]; (os.chdir(d) if d else None); os.setsid(); os.execvp(sys.argv[2], sys.argv[2:])",
]

_AUDIT_LOCK = threading.Lock()
_SSE_LOCK = threading.Lock()
_SSE_SESSIONS: dict[str, queue.Queue[str | None]] = {}
_STOP_EVENT = threading.Event()
_TOOLS_LOCK = threading.Lock()
_TOOLS_MODULE: Any = None
_TOOLS_MTIME: float = -1.0


def _write_private_file(path: Path, text: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)


def _load_or_create_secret(secret_path: Path) -> str:
    secret_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if secret_path.is_file():
        existing = secret_path.read_text(encoding="utf-8").strip()
        if len(existing) >= 32 and all(c in "0123456789abcdefABCDEF" for c in existing):
            os.chmod(secret_path, 0o600)
            return existing
    token = secrets.token_hex(32)
    _write_private_file(secret_path, token + "\n")
    return token


def _load_scrub_values(path_secret: str, scrub_files: list[Path]) -> list[str]:
    values = [path_secret]
    for path in scrub_files:
        if not path.is_file():
            continue
        try:
            raw = path.read_text(encoding="utf-8", errors="replace").strip()
            if path.suffix.lower() == ".json":
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    for key in ("password", "token", "secret", "api_key", "apiKey"):
                        val = str(obj.get(key) or "")
                        if len(val) >= 4:
                            values.append(val)
            elif len(raw) >= 4:
                values.append(raw)
        except Exception:
            pass
    return values


def _scrub_obj(obj: Any, secrets_list: list[str]) -> Any:
    if isinstance(obj, str):
        out = obj
        for secret in secrets_list:
            if secret and secret in out:
                out = out.replace(secret, "[REDACTED]")
        return out
    if isinstance(obj, list):
        return [_scrub_obj(item, secrets_list) for item in obj]
    if isinstance(obj, dict):
        return {k: _scrub_obj(v, secrets_list) for k, v in obj.items()}
    return obj


def _append_audit(audit_log_path: Path, record: dict[str, Any]) -> None:
    audit_log_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    with _AUDIT_LOCK:
        fd = os.open(audit_log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)


def _probe_tcp_port(port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.25)
    try:
        return sock.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def _annotate_tool(tool: dict[str, Any]) -> dict[str, Any]:
    name = str(tool.get("name") or "")
    is_readonly = name in READONLY_TOOL_EXACT or name.startswith(READONLY_TOOL_PREFIXES)
    enriched = dict(tool)
    if not isinstance(enriched.get("annotations"), dict):
        enriched["annotations"] = {
            "readOnlyHint": is_readonly,
            "destructiveHint": False,
            "openWorldHint": False,
        }
    schema = enriched.get("inputSchema")
    if not isinstance(schema, dict):
        enriched["inputSchema"] = {"type": "object", "properties": {}, "additionalProperties": False}
    elif "properties" not in schema:
        schema = dict(schema)
        schema["properties"] = {}
        enriched["inputSchema"] = schema
    return enriched


SYSTEM_INFO_TOOL = {
    "name": "system_info",
    "description": "Read-only host summary: OS, architecture, Python version, optional loopback port checks, and daemon socket status (never exposes secrets).",
    "inputSchema": {
        "type": "object",
        "properties": {},
        "additionalProperties": False,
    },
    "annotations": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "openWorldHint": False,
    },
}


class BridgeConfig:
    def __init__(
        self,
        *,
        work_root: Path,
        server_name: str,
        server_version: str,
        daemon_sock: Path | None,
        daemon_start_cmd: list[str] | None,
        tools_module_path: Path | None,
        check_ports: list[int],
        scrub_files: list[Path],
    ) -> None:
        self.work_root = work_root
        self.run_dir = work_root / "run"
        self.log_dir = work_root / "logs"
        self.secret_path = self.run_dir / "dot-remote-mcp.secret"
        self.audit_log_path = self.log_dir / "remote-http.jsonl"
        self.server_name = server_name
        self.server_version = server_version
        self.daemon_sock = daemon_sock
        self.daemon_start_cmd = daemon_start_cmd
        self.tools_module_path = tools_module_path
        self.check_ports = check_ports
        self.scrub_files = scrub_files

    def load_tools_module(self) -> Any:
        global _TOOLS_MODULE, _TOOLS_MTIME
        if self.tools_module_path is None or not self.tools_module_path.is_file():
            return None
        with _TOOLS_LOCK:
            st = self.tools_module_path.stat()
            if _TOOLS_MODULE is not None and st.st_mtime == _TOOLS_MTIME:
                return _TOOLS_MODULE
            spec = importlib.util.spec_from_file_location("dot_custom_tools_plugin", str(self.tools_module_path))
            if spec is None or spec.loader is None:
                return None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _TOOLS_MODULE = mod
            _TOOLS_MTIME = st.st_mtime
            return mod

    def collect_system_info(self) -> dict[str, Any]:
        ports = {str(p): _probe_tcp_port(p) for p in self.check_ports}
        loadavg: list[float] | None = None
        if hasattr(os, "getloadavg"):
            try:
                loadavg = [round(x, 2) for x in os.getloadavg()]
            except OSError:
                loadavg = None
        info: dict[str, Any] = {
            "ok": True,
            "hostname": socket.gethostname(),
            "system": platform.system(),
            "platform": platform.platform(),
            "arch": platform.machine(),
            "pythonVersion": platform.python_version(),
            "loadAverage": loadavg,
            "checkedPorts": ports,
            "allCheckedPortsListening": all(ports.values()) if ports else True,
            "daemonSocketConfigured": self.daemon_sock is not None,
            "daemonSocketExists": self.daemon_sock.exists() if self.daemon_sock is not None else False,
            "toolsModuleLoaded": self.load_tools_module() is not None,
            "timestampUtc": datetime.now(timezone.utc).isoformat(),
        }
        if platform.system() == "Darwin":
            info["macosVersion"] = platform.mac_ver()[0]
        return info

    def connect_or_start_daemon(self, timeout_seconds: float = 120.0) -> socket.socket:
        if self.daemon_sock is None:
            raise RuntimeError("No backend daemon socket configured")

        def _try_connect() -> socket.socket | None:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(timeout_seconds)
            try:
                sock.connect(str(self.daemon_sock))
                return sock
            except OSError:
                sock.close()
                return None

        sock = _try_connect()
        if sock is not None:
            return sock

        if not self.daemon_start_cmd:
            raise RuntimeError(f"Daemon socket not reachable and no --daemon-start-cmd configured: {self.daemon_sock}")

        subprocess.Popen(
            POSIX_SETSID_SHIM + ["", *self.daemon_start_cmd],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=False,
            start_new_session=False,
        )
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            sock = _try_connect()
            if sock is not None:
                return sock
            time.sleep(0.05)
        raise RuntimeError(f"Failed to connect to persistent MCP daemon socket: {self.daemon_sock}")

    def rpc_via_daemon(self, msg: dict[str, Any], timeout_seconds: float = 120.0) -> dict[str, Any]:
        sock = self.connect_or_start_daemon(timeout_seconds=timeout_seconds)
        try:
            payload = json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n"
            sock.sendall(payload.encode("utf-8"))
            rfile = sock.makefile("r", encoding="utf-8", errors="replace")
            line = rfile.readline()
            if not line:
                raise RuntimeError("Persistent MCP daemon returned EOF")
            return json.loads(line)
        finally:
            try:
                sock.close()
            except OSError:
                pass


def _dispatch_rpc(
    cfg: BridgeConfig,
    msg: Any,
    *,
    session_id: str,
    cf_ip: str,
    user_agent: str,
    scrub_values: list[str],
) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(msg, dict):
        return (
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}},
            session_id,
        )

    method = msg.get("method")
    has_id = "id" in msg and msg.get("id") is not None
    req_id = msg.get("id")

    # Notifications require empty HTTP 202 with no JSON-RPC reply body.
    if not has_id or (isinstance(method, str) and method.startswith("notifications/")):
        return (None, session_id)

    started = time.monotonic()
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    tool_name = str(params.get("name") or "") if method == "tools/call" else None
    arg_keys = (
        sorted(str(k) for k in params.get("arguments", {}).keys())
        if method == "tools/call" and isinstance(params.get("arguments"), dict)
        else []
    )
    is_error = False

    try:
        if method == "ping":
            resp: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "result": {}}
        elif method == "initialize":
            if not session_id:
                session_id = secrets.token_hex(16)
            req_proto = str(params.get("protocolVersion") or "").strip()
            chosen_proto = req_proto if req_proto in SUPPORTED_PROTOCOL_VERSIONS else "2025-03-26"
            if cfg.daemon_sock is not None:
                resp = cfg.rpc_via_daemon(msg, timeout_seconds=15.0)
                if isinstance(resp.get("result"), dict):
                    resp["result"]["protocolVersion"] = chosen_proto
            else:
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": chosen_proto,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": cfg.server_name, "version": cfg.server_version},
                    },
                }
        elif method == "tools/list":
            raw_tools: list[dict[str, Any]] = []
            if cfg.daemon_sock is not None:
                dresp = cfg.rpc_via_daemon(msg, timeout_seconds=15.0)
                if isinstance(dresp.get("result"), dict) and isinstance(dresp["result"].get("tools"), list):
                    raw_tools = dresp["result"]["tools"]
            plugin = cfg.load_tools_module()
            plugin_tools = list(getattr(plugin, "TOOL_DEFINITIONS", [])) if plugin is not None else []
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [SYSTEM_INFO_TOOL]
                    + [_annotate_tool(t) for t in plugin_tools]
                    + [_annotate_tool(t) for t in raw_tools],
                },
            }
        elif method == "resources/list":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}
        elif method == "resources/templates/list":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}
        elif method == "prompts/list":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}
        elif method == "tools/call":
            plugin = cfg.load_tools_module()
            plugin_names = getattr(plugin, "TOOL_NAMES", set()) if plugin is not None else set()
            if tool_name == "system_info":
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(cfg.collect_system_info(), ensure_ascii=False)}],
                        "isError": False,
                    },
                }
            elif plugin is not None and tool_name in plugin_names:
                call_args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
                try:
                    tool_result = plugin.dispatch_tool(tool_name, call_args)
                    resp = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(tool_result, ensure_ascii=False)}],
                            "isError": False,
                        },
                    }
                except Exception as exc:
                    is_error = True
                    resp = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)}],
                            "isError": True,
                        },
                    }
            elif cfg.daemon_sock is not None:
                resp = cfg.rpc_via_daemon(msg, timeout_seconds=120.0)
                if isinstance(resp.get("result"), dict) and resp["result"].get("isError"):
                    is_error = True
            else:
                is_error = True
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
                }
        elif cfg.daemon_sock is not None:
            resp = cfg.rpc_via_daemon(msg, timeout_seconds=30.0)
        else:
            is_error = True
            resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

        if "error" in resp:
            is_error = True
        resp = _scrub_obj(resp, scrub_values)
    except Exception as exc:
        is_error = True
        resp = {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32000, "message": _scrub_obj(str(exc), scrub_values)},
        }

    duration_ms = int((time.monotonic() - started) * 1000)
    if method in {"initialize", "tools/list", "tools/call"}:
        _append_audit(
            cfg.audit_log_path,
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "cfConnectingIp": cf_ip,
                "userAgent": user_agent[:200],
                "sessionId": session_id,
                "method": method,
                "toolName": tool_name,
                "argKeys": arg_keys,
                "durationMs": duration_ms,
                "isError": is_error,
            },
        )
    return (resp, session_id)


def _make_handler(cfg: BridgeConfig, path_secret: str, scrub_values: list[str]) -> type[BaseHTTPRequestHandler]:
    base_path = f"/mcp/{path_secret}"
    sse_path = f"{base_path}/sse"
    messages_path = f"{base_path}/messages"

    class RemoteMCPHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Never log raw request paths containing the path secret.
            return

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version")
            self.send_header("Access-Control-Expose-Headers", "Mcp-Session-Id")

        def _send_json(self, status: int, obj: Any, *, session_id: str | None = None) -> None:
            body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            if session_id:
                self.send_header("Mcp-Session-Id", session_id)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_empty(self, status: int, *, session_id: str | None = None) -> None:
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Cache-Control", "no-store")
            if session_id:
                self.send_header("Mcp-Session-Id", session_id)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _client_ip(self) -> str:
            for header in ("Cf-Connecting-Ip", "X-Forwarded-For"):
                val = self.headers.get(header)
                if val:
                    return val.split(",")[0].strip()
            return self.client_address[0] if self.client_address else ""

        def _is_proxied(self) -> bool:
            return bool(self.headers.get("Cf-Connecting-Ip") or self.headers.get("X-Forwarded-For"))

        def do_OPTIONS(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in {base_path, sse_path, messages_path}:
                self._send_empty(204)
            else:
                self._send_json(404, {"error": "not_found"})

        def do_DELETE(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == base_path:
                self._send_empty(204)
            else:
                self._send_json(404, {"error": "not_found"})

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/healthz":
                # Only allow loopback probes; return 404 via external tunnels.
                if self._is_proxied():
                    self._send_json(404, {"error": "not_found"})
                    return
                self._send_json(200, {"ok": True, "server": cfg.server_name})
                return

            if parsed.path == sse_path:
                sid = secrets.token_hex(16)
                q: queue.Queue[str | None] = queue.Queue()
                with _SSE_LOCK:
                    _SSE_SESSIONS[sid] = q
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                try:
                    endpoint_evt = f"event: endpoint\ndata: {messages_path}?session_id={sid}\n\n"
                    self.wfile.write(endpoint_evt.encode("utf-8"))
                    self.wfile.flush()
                    while not _STOP_EVENT.is_set():
                        try:
                            item = q.get(timeout=15.0)
                        except queue.Empty:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                            continue
                        if item is None:
                            break
                        self.wfile.write(f"event: message\ndata: {item}\n\n".encode("utf-8"))
                        self.wfile.flush()
                except OSError:
                    pass
                finally:
                    with _SSE_LOCK:
                        _SSE_SESSIONS.pop(sid, None)
                return

            if parsed.path == base_path:
                self._send_json(405, {"error": "method_not_allowed", "detail": "Use POST for Streamable HTTP"})
                return

            self._send_json(404, {"error": "not_found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path not in {base_path, messages_path}:
                self._send_json(404, {"error": "not_found"})
                return

            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                self._send_json(400, {"error": "invalid_content_length"})
                return
            if length <= 0 or length > 8 * 1024 * 1024:
                self._send_json(400, {"error": "invalid_body_size"})
                return

            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                return

            cf_ip = self._client_ip()
            ua = str(self.headers.get("User-Agent") or "")
            session_id = str(self.headers.get("Mcp-Session-Id") or "")

            if parsed.path == messages_path:
                qs = parse_qs(parsed.query)
                sid = (qs.get("session_id") or [""])[0]
                with _SSE_LOCK:
                    target_q = _SSE_SESSIONS.get(sid)
                if target_q is None:
                    self._send_json(404, {"error": "unknown_sse_session"})
                    return
                resp, _ = _dispatch_rpc(cfg, payload, session_id=sid, cf_ip=cf_ip, user_agent=ua, scrub_values=scrub_values)
                if resp is not None:
                    target_q.put(json.dumps(resp, ensure_ascii=False, separators=(",", ":")))
                self._send_empty(202)
                return

            # Streamable HTTP: single object or JSON-RPC batch list
            if isinstance(payload, list):
                replies = []
                cur_sid = session_id
                for item in payload:
                    rep, cur_sid = _dispatch_rpc(cfg, item, session_id=cur_sid, cf_ip=cf_ip, user_agent=ua, scrub_values=scrub_values)
                    if rep is not None:
                        replies.append(rep)
                if not replies:
                    self._send_empty(202, session_id=cur_sid or None)
                else:
                    self._send_json(200, replies, session_id=cur_sid or None)
                return

            resp, new_sid = _dispatch_rpc(cfg, payload, session_id=session_id, cf_ip=cf_ip, user_agent=ua, scrub_values=scrub_values)
            if resp is None:
                self._send_empty(202, session_id=new_sid or None)
            else:
                self._send_json(200, resp, session_id=new_sid or None)

    return RemoteMCPHandler


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _parse_ports(raw: str) -> list[int]:
    ports: list[int] = []
    for part in raw.split(","):
        s = part.strip()
        if s.isdigit():
            ports.append(int(s))
    return ports


def main() -> int:
    parser = argparse.ArgumentParser(description="Loopback Streamable-HTTP + Legacy-SSE MCP bridge for Cloud Dot.")
    parser.add_argument("--work-root", default=os.environ.get("DOT_MCP_WORK_ROOT", str(Path.home() / ".dot-remote-mcp")))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("DOT_MCP_PORT", "21196")))
    parser.add_argument("--server-name", default=os.environ.get("DOT_MCP_SERVER_NAME", "local-dot-mcp-bridge"))
    parser.add_argument("--server-version", default="1.0.0")
    parser.add_argument("--daemon-sock", default=os.environ.get("DOT_MCP_DAEMON_SOCK", ""))
    parser.add_argument("--daemon-start-cmd", default=os.environ.get("DOT_MCP_DAEMON_START_CMD", ""))
    parser.add_argument("--tools-module", default=os.environ.get("DOT_MCP_TOOLS_MODULE", ""))
    parser.add_argument("--check-ports", default=os.environ.get("DOT_MCP_CHECK_PORTS", ""))
    parser.add_argument("--scrub-file", action="append", default=[])
    args = parser.parse_args()

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print("ERROR: Bridge must bind strictly to loopback (127.0.0.1 / localhost / ::1).", file=sys.stderr, flush=True)
        return 2

    work_root = Path(args.work_root).expanduser().resolve()
    cfg = BridgeConfig(
        work_root=work_root,
        server_name=args.server_name,
        server_version=args.server_version,
        daemon_sock=Path(args.daemon_sock).expanduser() if args.daemon_sock else None,
        daemon_start_cmd=shlex.split(args.daemon_start_cmd) if args.daemon_start_cmd else None,
        tools_module_path=Path(args.tools_module).expanduser() if args.tools_module else None,
        check_ports=_parse_ports(args.check_ports),
        scrub_files=[Path(p).expanduser() for p in args.scrub_file],
    )

    secret = _load_or_create_secret(cfg.secret_path)
    scrub_values = _load_scrub_values(secret, cfg.scrub_files)
    handler = _make_handler(cfg, secret, scrub_values)
    server = ReusableThreadingHTTPServer((args.host, args.port), handler)

    def _shutdown(_signum: int, _frame: object) -> None:
        _STOP_EVENT.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    print(
        f"DOT_HTTP_MCP_BRIDGE_READY listen=http://{args.host}:{args.port} work_root={work_root}",
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
