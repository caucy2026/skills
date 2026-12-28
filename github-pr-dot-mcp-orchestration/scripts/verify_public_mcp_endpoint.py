#!/usr/bin/env python3
"""7-check smoke tester & Pillar-1 cloud Dot identity auditor for the remote HTTP MCP bridge.

Never prints the secret MCP URL or secret path token to stdout/stderr.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def _http_request(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], str]:
    hdrs = {"User-Agent": "dot-mcp-verifier/1.0"}
    if headers:
        hdrs.update(headers)
    data: bytes | None = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
        hdrs.setdefault("Accept", "application/json, text/event-stream")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return (resp.status, dict(resp.headers.items()), resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        return (exc.code, dict(exc.headers.items()), exc.read().decode("utf-8", errors="replace"))


def run_smoke(work_root: Path, url_override: str) -> int:
    if url_override:
        mcp_url = url_override.strip()
        parsed = urlparse(mcp_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
    else:
        ep_path = work_root / "run/dot-remote-mcp-endpoint.json"
        if not ep_path.is_file():
            print(f"FAIL: endpoint file not found: {ep_path}", file=sys.stderr)
            return 1
        ep = json.loads(ep_path.read_text(encoding="utf-8"))
        mcp_url = str(ep["mcp_url"])
        origin = str(ep["origin"])

    results: list[dict[str, Any]] = []
    all_ok = True

    # 1. initialize -> 200
    st, hdrs, txt = _http_request(
        mcp_url,
        method="POST",
        body={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "dot-mcp-verifier", "version": "1.0"},
            },
        },
    )
    sid = hdrs.get("Mcp-Session-Id") or hdrs.get("mcp-session-id") or ""
    ok = st == 200 and bool(sid) and '"protocolVersion"' in txt
    all_ok = all_ok and ok
    results.append({"check": "1_initialize_200", "ok": ok, "httpStatus": st, "hasSessionId": bool(sid)})

    # 2. notifications/initialized -> 202 empty
    st, _, txt = _http_request(
        mcp_url,
        method="POST",
        headers={"Mcp-Session-Id": sid} if sid else None,
        body={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    ok = st == 202 and txt == ""
    all_ok = all_ok and ok
    results.append({"check": "2_notification_202", "ok": ok, "httpStatus": st, "bodyLen": len(txt)})

    # 3. tools/list -> 200 & system_info readOnlyHint=True
    st, _, txt = _http_request(
        mcp_url,
        method="POST",
        headers={"Mcp-Session-Id": sid} if sid else None,
        body={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    tool_count = 0
    sys_ro = False
    if st == 200:
        data = json.loads(txt)
        tlist = (data.get("result") or {}).get("tools") or []
        tool_count = len(tlist)
        for item in tlist:
            if item.get("name") == "system_info":
                sys_ro = bool((item.get("annotations") or {}).get("readOnlyHint"))
    ok = st == 200 and tool_count >= 1 and sys_ro
    all_ok = all_ok and ok
    results.append({"check": "3_tools_list_200", "ok": ok, "httpStatus": st, "toolCount": tool_count, "systemInfoReadOnly": sys_ro})

    # 4. tools/call system_info -> 200 & isError=False
    st, _, txt = _http_request(
        mcp_url,
        method="POST",
        headers={"Mcp-Session-Id": sid} if sid else None,
        body={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "system_info", "arguments": {}}},
    )
    sys_ok = False
    hostname = None
    if st == 200:
        data = json.loads(txt)
        res = data.get("result") or {}
        if res.get("isError") is False:
            c0 = (res.get("content") or [{}])[0].get("text", "")
            parsed_info = json.loads(c0) if c0.startswith("{") else {}
            hostname = parsed_info.get("hostname")
            sys_ok = bool(hostname)
    ok = st == 200 and sys_ok
    all_ok = all_ok and ok
    results.append({"check": "4_system_info_200", "ok": ok, "httpStatus": st, "hostname": hostname})

    # 5. Wrong path token -> 404
    st, _, _ = _http_request(f"{origin}/mcp/wrong-secret-probe", method="POST", body={"jsonrpc": "2.0", "id": 4, "method": "ping"})
    ok = st == 404
    all_ok = all_ok and ok
    results.append({"check": "5_wrong_token_404", "ok": ok, "httpStatus": st})

    # 6. OAuth discovery probe -> 404
    st, _, _ = _http_request(f"{origin}/.well-known/oauth-protected-resource", method="GET")
    ok = st == 404
    all_ok = all_ok and ok
    results.append({"check": "6_well_known_oauth_404", "ok": ok, "httpStatus": st})

    # 7. Proxied /healthz -> 404
    st, _, _ = _http_request(
        f"{origin}/healthz",
        method="GET",
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    ok = st == 404
    all_ok = all_ok and ok
    results.append({"check": "7_proxied_healthz_404", "ok": ok, "httpStatus": st})

    print(json.dumps({"ok": all_ok, "origin": origin, "checks": results}, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


def run_audit(work_root: Path, since_utc: str) -> int:
    log_path = work_root / "logs/remote-http.jsonl"
    if not log_path.is_file():
        print(f"FAIL: audit log not found: {log_path}", file=sys.stderr)
        return 1

    total = 0
    cloud_total = 0
    cloud_ips: Counter[str] = Counter()
    all_uas: Counter[str] = Counter()
    cloud_tools: Counter[str] = Counter()
    cloud_errors: Counter[str] = Counter()

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            ts = str(row.get("ts") or "")
            if since_utc and ts < since_utc:
                continue
            total += 1
            ua = str(row.get("userAgent") or "")
            all_uas[ua] += 1
            if "openai-mcp" in ua.lower():
                cloud_total += 1
                cloud_ips[str(row.get("cfConnectingIp") or "")] += 1
                key = str(row.get("toolName") or row.get("method") or "")
                cloud_tools[key] += 1
                if row.get("isError"):
                    cloud_errors[key] += 1

    report = {
        "sinceUtc": since_utc or None,
        "totalEntries": total,
        "userAgents": dict(all_uas),
        "openaiCloudCalls": cloud_total,
        "uniqueCloudIps": len(cloud_ips),
        "topCloudIps": cloud_ips.most_common(10),
        "cloudToolBreakdown": cloud_tools.most_common(),
        "cloudErrorBreakdown": dict(cloud_errors),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test remote MCP bridge and audit Cloud Dot calls.")
    parser.add_argument("--work-root", default=os.environ.get("DOT_MCP_WORK_ROOT", str(Path.home() / ".dot-remote-mcp")))
    parser.add_argument("--url-override", default="", help="Optional loopback/public MCP URL for direct smoke tests.")
    parser.add_argument("--smoke", action="store_true", help="Run 7-check protocol & security smoke test.")
    parser.add_argument("--audit-since", default="", help="Audit remote-http.jsonl since ISO UTC timestamp (e.g. 2026-12-28T00:00:00Z).")
    args = parser.parse_args()

    work_root = Path(args.work_root).expanduser().resolve()
    rc = 0
    if args.smoke:
        rc = run_smoke(work_root, args.url_override)
    if args.audit_since or not args.smoke:
        rc_a = run_audit(work_root, args.audit_since)
        if rc == 0:
            rc = rc_a
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
