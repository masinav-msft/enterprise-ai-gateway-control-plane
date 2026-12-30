"""Invoke the Foundry agent (Responses API) and save the response + tool trace as evidence.
Usage: python agent/invoke_agent.py "question" [--out name]
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
EP = "https://entai-foundry-<suffix>.services.ai.azure.com/api/projects/enterprise-assistant"


def ask(question, agent="enterprise-knowledge-assistant", version=None):
    t = subprocess.check_output("az account get-access-token --resource https://ai.azure.com --query accessToken -o tsv",
                                shell=True, text=True).strip()
    t0 = time.time()
    ref = {"name": agent, "type": "agent_reference", **({"version": str(version)} if version else {})}
    r = requests.post(f"{EP}/openai/v1/responses", headers={"Authorization": f"Bearer {t}"},
                      json={"input": question, "agent_reference": ref}, timeout=300)
    if r.status_code == 400 and "agent_reference" in r.text:
        r = requests.post(f"{EP}/openai/v1/responses", headers={"Authorization": f"Bearer {t}"},
                          json={"input": question, "agent": ref}, timeout=300)
    out = r.json() if r.content else {}
    out["_latency_ms"] = int((time.time() - t0) * 1000)
    out["_http_status"] = r.status_code
    return out


def summarize(resp):
    calls, text = [], []
    for item in resp.get("output", []):
        if item.get("type") in ("mcp_call", "mcp_list_tools", "function_call"):
            calls.append({"type": item["type"], "server": item.get("server_label"), "name": item.get("name"),
                          "error": item.get("error"), "args": str(item.get("arguments"))[:200]})
        if item.get("type") == "message":
            text += [c.get("text", "") for c in item.get("content", []) if c.get("type") == "output_text"]
        if item.get("type") == "oauth_consent_request":
            calls.append({"type": "oauth_consent_request", "link": "redacted"})
    return calls, "\n".join(text)


if __name__ == "__main__":
    q = sys.argv[1]
    name = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "agent-response"
    resp = ask(q)
    (ROOT / "evidence" / "agent-runs").mkdir(parents=True, exist_ok=True)
    (ROOT / "evidence" / "agent-runs" / f"{name}.json").write_text(json.dumps(resp, indent=2))
    calls, text = summarize(resp)
    print("HTTP", resp["_http_status"], "latency", resp["_latency_ms"], "ms", resp.get("error") or "")
    for c in calls:
        print(c)
    print(text)
