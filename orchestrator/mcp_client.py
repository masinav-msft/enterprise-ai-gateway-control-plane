"""Minimal MCP Streamable-HTTP client used by the orchestrator, the tests, and smoke checks.

Performs initialize -> notifications/initialized -> tools/list / tools/call and returns parsed JSON-RPC results,
including HTTP status, gateway correlation ID and denial metadata so tests can assert allow/deny behaviour.
"""
import json
import uuid

import requests

PROTOCOL = "2025-06-18"


class McpError(Exception):
    def __init__(self, status, body, correlation_id=None):
        super().__init__(f"HTTP {status}: {str(body)[:400]}")
        self.status, self.body, self.correlation_id = status, body, correlation_id


def _parse(resp):
    ctype = resp.headers.get("content-type", "")
    text = resp.text
    if "text/event-stream" in ctype or text.startswith("event:") or text.startswith("data:"):
        msgs = [json.loads(l[5:].strip()) for l in text.splitlines() if l.startswith("data:") and l[5:].strip()]
        return msgs[-1] if msgs else {}
    return resp.json() if text.strip() else {}


class McpClient:
    def __init__(self, url, token=None, headers=None, timeout=90):
        self.url, self.timeout = url, timeout
        self.h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if token:
            self.h["Authorization"] = f"Bearer {token}"
        self.h.update(headers or {})
        self.session_id = None
        self.last = {}

    def _post(self, payload, expect_response=True):
        h = dict(self.h)
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        r = requests.post(self.url, headers=h, json=payload, timeout=self.timeout)
        corr = r.headers.get("x-correlation-id") or r.headers.get("x-ms-request-id") or r.headers.get("x-ms-client-request-id")
        self.last = {"status": r.status_code, "correlation_id": corr}
        if r.headers.get("mcp-session-id"):
            self.session_id = r.headers["mcp-session-id"]
        if r.status_code >= 400:
            try:
                body = r.json()
            except Exception:
                body = r.text
            raise McpError(r.status_code, body, corr)
        return _parse(r) if expect_response else None

    def initialize(self):
        res = self._post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "enterprise-assistant-poc", "version": "1.0"}}})
        if "error" in res:
            raise McpError(self.last["status"], res["error"], self.last["correlation_id"])
        pv = res.get("result", {}).get("protocolVersion")
        if pv:
            self.h["MCP-Protocol-Version"] = pv
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, expect_response=False)
        return res

    def list_tools(self):
        res = self._post({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        if "error" in res:
            raise McpError(self.last["status"], res["error"], self.last["correlation_id"])
        return res["result"]["tools"]

    def call_tool(self, name, arguments):
        res = self._post({"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "tools/call",
                          "params": {"name": name, "arguments": arguments}})
        return res  # caller inspects result.isError / error / _meta denial

    @staticmethod
    def text_of(res):
        r = res.get("result") or {}
        return "\n".join(c.get("text", "") for c in r.get("content", []) if c.get("type") == "text")

    @staticmethod
    def denial(res):
        if "error" in res:
            return {"kind": "jsonrpc_error", "code": (res["error"].get("data") or {}).get("code") or res["error"].get("code"),
                    "message": res["error"].get("message")}
        r = res.get("result") or {}
        if r.get("isError"):
            d = (r.get("_meta") or {}).get("com.microsoft.azure.ai.gateway/denial") or {}
            return {"kind": "tool_error", "code": d.get("code"), "correlation_id": d.get("correlationId"),
                    "message": McpClient.text_of(res)[:300]}
        return None
