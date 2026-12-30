"""POC 3 - Connected agent + gateway journey with identity correlation.

C1  Allowed journey: Foundry agent -> AI Gateway (model via project MI, tools via the agent's Entra Agent ID) -> Function / Foundry IQ
C2  Denied journey: tool blocked at the gateway (same control Agent 365 uses) -> agent reports the denial, no data returned
C3  Identity mapping: agent registry identity <-> gateway telemetry caller identity (automatic, via token claims)
C4  Boundary proof: which system shows which evidence (written to evidence/poc3-correlation.json)
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import invoke_agent as ia  # noqa: E402
from kql import query  # noqa: E402
from run_poc_tests import RESULTS, aig, record  # noqa: E402

AGENT = json.loads((ROOT / "evidence" / "foundry-agent.json").read_text())
AGENT_OID = AGENT["instance_identity"]["principal_id"]
PROJECT_OID = "<project-mi-object-id>"
Q = "What is the operational status of account 12345 and what do the latest account notes say about its renewal risk?"


def main():
    start = datetime.now(timezone.utc)
    r1 = ia.ask(Q, version=2)
    calls, text = ia.summarize(r1)
    ok_calls = [c for c in calls if c["type"] == "mcp_call" and not c["error"]]
    record("C1", "Allowed journey: agent -> gateway -> Function + Foundry IQ -> grounded answer",
           r1["_http_status"] == 200 and len(ok_calls) >= 2 and "Sample Account 01" in text,
           {"response_id": r1.get("id"), "mcp_calls": calls, "answer_excerpt": text[:300]}, "POC3")

    aig("mcp", "update", "-n", "account-tools", "--blocked", "accounts_get_account_status")
    time.sleep(60)
    r2 = ia.ask("Use the account status tool to get the operational status of account 12345.", version=2)
    calls2, text2 = ia.summarize(r2)
    blocked = [c for c in calls2 if c["type"] == "mcp_call" and c["error"]]
    leaked = "Account Owner A" in text2 or "health_score" in text2
    record("C2", "Denied journey: gateway-blocked tool is refused; agent reports it, no data leaks",
           (bool(blocked) or "block" in text2.lower() or "not available" in text2.lower()) and not leaked,
           {"response_id": r2.get("id"), "mcp_calls": calls2, "answer_excerpt": text2[:300]}, "POC3")
    aig("mcp", "update", "-n", "account-tools", "--blocked", "null")

    print("waiting for gateway telemetry ingestion ...")
    rows = []
    for _ in range(12):
        time.sleep(30)
        rows = query(f"""OTelLogs | where TimeGenerated > datetime({start.isoformat()})
            | extend a = parse_json(Attributes)
            | extend op = tostring(a['gen_ai.operation.name']), tool = tostring(a['gen_ai.tool.name']),
                     server = tostring(a['azure.ai_gateway.mcp.tool_server.name']), status = toint(a['http.response.status_code']),
                     oid = tostring(a['azure.ai_gateway.identity.claims.oid']),
                     caller_app = tostring(coalesce(a['azure.ai_gateway.identity.claims.azp'], a['azure.ai_gateway.identity.claims.appid'])),
                     cost = todouble(a['azure.ai_gateway.client.token.cost'])
            | where oid in ('{AGENT_OID}', '{PROJECT_OID}')
            | summarize calls = count(), cost_usd = sum(cost), statuses = make_set(status) by oid, op, server, tool""", "PT2H")
        if any(r["oid"] == AGENT_OID for r in rows) and any(r["oid"] == PROJECT_OID for r in rows):
            break
    mapping = [{"system": "Foundry Agent Service", "identifier": f"agent '{AGENT['name']}' v{AGENT['version']}", "value": AGENT["agent_guid"]},
               {"system": "Microsoft Entra Agent ID (Agent 365 identity)", "identifier": "agent instance identity (oid)", "value": AGENT_OID},
               {"system": "Microsoft Entra Agent ID", "identifier": "agent blueprint (client id)", "value": AGENT["blueprint"]["client_id"]},
               {"system": "Foundry project", "identifier": "project managed identity (oid) - model calls", "value": PROJECT_OID},
               {"system": "Azure AI Gateway telemetry", "identifier": "azure.ai_gateway.identity.claims.oid", "value": "matches rows below"}]
    record("C3", "Identity mapping: agent's Entra Agent ID appears as the caller in gateway tool telemetry (automatic)",
           any(r["oid"] == AGENT_OID and r["op"] == "execute_tool" for r in rows),
           {"mapping": mapping, "gateway_rows": rows}, "POC3")
    boundary = {
        "Azure AI Gateway (runtime)": ["caller identity (oid/appid/azp)", "model alias + served model", "tool server + tool name",
                                       "allow/deny status codes", "per-call estimated cost", "latency spans", "policy decisions"],
        "Foundry Agent Service": ["agent definition/version", "tool selection + arguments per response", "agent instance identity"],
        "Microsoft Entra Agent ID / Agent 365": ["agent identity + blueprint + owner/sponsor", "inventory, lifecycle",
                                                "MCP server/tool inventory and block policy (after gateway consent)"],
        "Purview DSPM for AI": ["AI interaction posture/risk where supported (not gateway runtime traces)"],
        "Not automatically shared": ["gateway token/cost metrics are not pushed into Agent 365 analytics",
                                     "Foundry response IDs are not propagated as gateway correlation IDs"],
    }
    (ROOT / "evidence" / "poc3-correlation.json").write_text(json.dumps(
        {"mapping": mapping, "gateway_rows": rows, "boundary": boundary, "responses": [r1.get("id"), r2.get("id")]}, indent=2, default=str))
    record("C4", "Boundary matrix of telemetry visible per system recorded", True, {"file": "evidence/poc3-correlation.json"}, "POC3")

    out = ROOT / "evidence" / "test-results.json"
    prior = json.loads(out.read_text()) if out.exists() else []
    ids = {r["id"] for r in RESULTS}
    out.write_text(json.dumps([r for r in prior if r["id"] not in ids] + RESULTS, indent=2, default=str))


if __name__ == "__main__":
    main()
