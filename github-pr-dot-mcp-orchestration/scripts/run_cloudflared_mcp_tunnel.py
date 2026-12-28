#!/usr/bin/env python3
"""Supervise loopback Streamable-HTTP MCP bridge + official cloudflared HTTPS tunnel.

Writes 0600 <work-root>/run/dot-remote-mcp-endpoint.json and prints ONLY the public
tunnel origin (never prints the 32-byte path secret token). Respawns the HTTP bridge
without restarting cloudflared so the *.trycloudflare.com origin stays stable.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def _write_private_file(path: Path, text: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)


def _wait_healthz(url: str, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


def _terminate_proc(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3.0)
    except OSError:
        pass


def _resolve_cloudflared(work_root: Path, explicit: str) -> Path | None:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    if os.environ.get("CLOUDFLARED_BIN"):
        candidates.append(Path(os.environ["CLOUDFLARED_BIN"]).expanduser())
    candidates.append(work_root / "bin/cloudflared")
    in_path = shutil.which("cloudflared")
    if in_path:
        candidates.append(Path(in_path))
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Supervise local HTTP MCP bridge + cloudflared HTTPS tunnel.")
    parser.add_argument("--work-root", default=os.environ.get("DOT_MCP_WORK_ROOT", str(Path.home() / ".dot-remote-mcp")))
    parser.add_argument("--port", type=int, default=int(os.environ.get("DOT_MCP_PORT", "21196")))
    parser.add_argument("--cloudflared", default="")
    parser.add_argument("--bridge-script", default=str(Path(__file__).resolve().with_name("run_remote_http_mcp_bridge.py")))
    parser.add_argument("--server-name", default=os.environ.get("DOT_MCP_SERVER_NAME", "local-dot-mcp-bridge"))
    parser.add_argument("--daemon-sock", default=os.environ.get("DOT_MCP_DAEMON_SOCK", ""))
    parser.add_argument("--daemon-start-cmd", default=os.environ.get("DOT_MCP_DAEMON_START_CMD", ""))
    parser.add_argument("--tools-module", default=os.environ.get("DOT_MCP_TOOLS_MODULE", ""))
    parser.add_argument("--check-ports", default=os.environ.get("DOT_MCP_CHECK_PORTS", ""))
    parser.add_argument("--scrub-file", action="append", default=[])
    args = parser.parse_args()

    work_root = Path(args.work_root).expanduser().resolve()
    run_dir = work_root / "run"
    log_dir = work_root / "logs"
    run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    cloudflared = _resolve_cloudflared(work_root, args.cloudflared)
    if cloudflared is None:
        print(f"ERROR: cloudflared binary not found (checked --cloudflared, $CLOUDFLARED_BIN, {work_root / 'bin/cloudflared'}, $PATH)", file=sys.stderr, flush=True)
        return 1

    bridge_script = Path(args.bridge_script).expanduser().resolve()
    if not bridge_script.is_file():
        print(f"ERROR: bridge script not found at {bridge_script}", file=sys.stderr, flush=True)
        return 1

    secret_path = run_dir / "dot-remote-mcp.secret"
    endpoint_json = run_dir / "dot-remote-mcp-endpoint.json"
    stack_pid = run_dir / "dot-remote-tunnel-stack.pid"
    tunnel_log = log_dir / "cloudflared.log"

    bridge_argv = [
        sys.executable,
        str(bridge_script),
        "--work-root",
        str(work_root),
        "--host",
        "127.0.0.1",
        "--port",
        str(args.port),
        "--server-name",
        args.server_name,
    ]
    if args.daemon_sock:
        bridge_argv.extend(["--daemon-sock", args.daemon_sock])
    if args.daemon_start_cmd:
        bridge_argv.extend(["--daemon-start-cmd", args.daemon_start_cmd])
    if args.tools_module:
        bridge_argv.extend(["--tools-module", args.tools_module])
    if args.check_ports:
        bridge_argv.extend(["--check-ports", args.check_ports])
    for sf in args.scrub_file:
        bridge_argv.extend(["--scrub-file", sf])

    stop_event = threading.Event()

    def _on_signal(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    _write_private_file(stack_pid, f"{os.getpid()}\n")

    http_proc: subprocess.Popen[str] | None = None
    cf_proc: subprocess.Popen[str] | None = None
    cf_log_fh = None
    healthz_url = f"http://127.0.0.1:{args.port}/healthz"

    try:
        http_proc = subprocess.Popen(
            bridge_argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        if not _wait_healthz(healthz_url, timeout=15.0):
            print("ERROR: HTTP MCP bridge failed /healthz check", file=sys.stderr, flush=True)
            return 1
        if http_proc.stdout is not None:
            first_line = http_proc.stdout.readline().strip()
            if first_line:
                print(first_line, flush=True)

        secret = secret_path.read_text(encoding="utf-8").strip()

        cf_log_fd = os.open(tunnel_log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        cf_log_fh = os.fdopen(cf_log_fd, "w", encoding="utf-8")

        cf_proc = subprocess.Popen(
            [
                str(cloudflared),
                "tunnel",
                "--no-autoupdate",
                "--protocol",
                "http2",
                "--url",
                f"http://127.0.0.1:{args.port}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

        published_origin: str | None = None

        def _pump_cf() -> None:
            nonlocal published_origin
            assert cf_proc is not None and cf_proc.stdout is not None
            for line in cf_proc.stdout:
                cf_log_fh.write(line)
                cf_log_fh.flush()
                if published_origin is None:
                    match = URL_RE.search(line)
                    if match:
                        origin = match.group(0)
                        published_origin = origin
                        endpoint_data = {
                            "origin": origin,
                            "mcp_url": f"{origin}/mcp/{secret}",
                            "sse_url": f"{origin}/mcp/{secret}/sse",
                            "local_bridge": f"http://127.0.0.1:{args.port}",
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                            "stack_pid": os.getpid(),
                        }
                        _write_private_file(
                            endpoint_json,
                            json.dumps(endpoint_data, ensure_ascii=False, indent=2) + "\n",
                        )
                        print(f"DOT_REMOTE_MCP_READY origin={origin}", flush=True)

        cf_thread = threading.Thread(target=_pump_cf, daemon=True)
        cf_thread.start()

        while not stop_event.is_set():
            if http_proc.poll() is not None:
                print(
                    f"WARN: HTTP MCP bridge exited rc={http_proc.returncode}; respawning without restarting cloudflared",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(0.4)
                http_proc = subprocess.Popen(
                    bridge_argv,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    bufsize=1,
                )
                if _wait_healthz(healthz_url, timeout=15.0):
                    if http_proc.stdout is not None:
                        first_line = http_proc.stdout.readline().strip()
                        if first_line:
                            print(first_line, flush=True)
                else:
                    print("ERROR: respawned HTTP MCP bridge failed /healthz check", file=sys.stderr, flush=True)
                    return 1
            if cf_proc.poll() is not None:
                print(f"ERROR: cloudflared exited rc={cf_proc.returncode}", file=sys.stderr, flush=True)
                return 1
            time.sleep(0.5)
    finally:
        _terminate_proc(cf_proc)
        _terminate_proc(http_proc)
        if cf_log_fh is not None:
            try:
                cf_log_fh.close()
            except OSError:
                pass
        try:
            stack_pid.unlink(missing_ok=True)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
