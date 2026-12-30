"""Create the Foundry project connections and the governed prompt agent (idempotent).

Connections (all targets are Azure AI Gateway endpoints - nothing calls a backend directly):
  entai-aigw-model-gateway : ApiManagement connection -> <gw>/default/models/openai/v1  (project MI, model 'chat')
  gw-account-tools         : RemoteTool -> <gw>/default/toolservers/account-tools/mcp  (project MI)
  gw-foundry-iq            : RemoteTool -> <gw>/default/toolservers/foundry-iq/mcp     (project MI)
  gw-fabric-iq             : RemoteTool -> <gw>/default/toolservers/fabric-iq/mcp      (end-user Entra token -> gateway OBO -> RLS)
Agent: enterprise-knowledge-assistant (prompt agent, model '<conn>/chat')
"""
import json
import subprocess
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SUB = subprocess.check_output("az account show --query id -o tsv", shell=True, text=True).strip()
RG, GW, FOUNDRY, PROJECT = "rg-entai-aigw-poc", "entai-aigw-<suffix>", "entai-foundry-<suffix>", "enterprise-assistant"
GW_URL = "https://<gateway-host>.ai.gateway.azure.com"
GW_ID = f"/subscriptions/{SUB}/resourceGroups/{RG}/providers/Microsoft.ApiManagement/aigateways/{GW}"
ACCOUNT_ID = f"/subscriptions/{SUB}/resourceGroups/{RG}/providers/Microsoft.CognitiveServices/accounts/{FOUNDRY}"
PROJECT_ENDPOINT = f"https://{FOUNDRY}.services.ai.azure.com/api/projects/{PROJECT}"
MODEL_CONN = f"{GW}-model-gateway"
SEMANTIC_MODEL_ID = "<semantic-model-id>"


def tok(res):
    return subprocess.check_output(f"az account get-access-token --resource {res} --query accessToken -o tsv",
                                   shell=True, text=True).strip()


def arm_put(path, body):
    r = requests.put(f"https://management.azure.com{path}?api-version=2025-06-01",
                     headers={"Authorization": f"Bearer {tok('https://management.azure.com')}"}, json=body)
    if not r.ok:
        raise RuntimeError(f"{path}: {r.status_code} {r.text}")
    return r.json()


def connections():
    gw_res = json.dumps({"id": GW_ID, "name": GW, "gatewayUrl": GW_URL, "location": "eastus2",
                         "subscriptionId": SUB, "resourceGroup": RG})
    models = json.dumps([{"name": "chat", "properties": {"model": {"name": "gpt-5-mini", "version": "2025-08-07", "format": "OpenAI"}}}])
    base = f"{ACCOUNT_ID}/projects/{PROJECT}/connections"
    arm_put(f"{base}/{MODEL_CONN}", {"properties": {
        "category": "ApiManagement", "target": f"{GW_URL}/default/models/openai/v1", "authType": "ProjectManagedIdentity",
        "audience": "https://azure-api.net/aigateway", "isSharedToAll": False,
        "metadata": {"apimResourceKind": "AiGateway", "apimResource": gw_res, "deploymentInPath": "false",
                     "inferenceAPIVersion": "", "upstreamSurface": "responses", "models": models}}})
    for name, server, auth in [("gw-account-tools", "account-tools", "ProjectManagedIdentity"),
                               ("gw-foundry-iq", "foundry-iq", "ProjectManagedIdentity"),
                               ("gw-fabric-iq", "fabric-iq", "UserEntraToken")]:
        arm_put(f"{base}/{name}", {"properties": {
            "category": "RemoteTool", "target": f"{GW_URL}/default/toolservers/{server}/mcp", "authType": auth,
            "audience": "https://ai.gateway.azure.com", "isSharedToAll": False, "metadata": {"type": "mcp"}}})
        print("connection", name, auth)


INSTRUCTIONS = f"""You are the Enterprise Knowledge Assistant for business users.
"Last quarter" means the last closed quarter, 2026-Q3. All figures are synthetic POC data.

Sources (all reached through the enterprise AI gateway):
- Fabric IQ (fabriciq_* tools): the ONLY source for revenue and other metrics. Use semantic model artifactId {SEMANTIC_MODEL_ID}.
  Prefer fabriciq_ExecuteQuery with a DAX query; use fabriciq_GetSemanticModelSchema first if unsure of names.
  Useful measures: [Revenue], [Revenue Prior Quarter], [Revenue QoQ %]. Filter quarters with dim_date[quarter_label] (e.g. "2026-Q3")
  and accounts with dim_account[account_id].
- Foundry IQ (foundryiq_knowledge_base_retrieve): the ONLY source for explanations, account notes, segment commentary, policies.
- Account status (accounts_get_account_status): contract, renewal risk, tickets, incidents.

Answer contract:
1. Every number must come from a Fabric IQ result, copied exactly. Never estimate or compute new figures.
2. Every explanation must cite the document ID shown in square brackets in its title, plus its publication date.
3. Answer in three sections: "Metrics (Fabric IQ)", "What the documents say (Foundry IQ)", "Gaps and caveats".
4. If documents disagree with each other or with Fabric IQ, say so; Fabric IQ figures are authoritative.
5. If a tool fails, is denied, or returns no rows, say which source was unavailable; do not fill the gap."""


def agent():
    h = {"Authorization": f"Bearer {tok('https://ai.azure.com')}"}
    conn_ids = {n: f"{ACCOUNT_ID}/projects/{PROJECT}/connections/{n}" for n in ["gw-account-tools", "gw-foundry-iq", "gw-fabric-iq"]}
    body = {
        "name": "enterprise-knowledge-assistant",
        "description": "Governed dual-source assistant: Fabric IQ metrics + Foundry IQ documents; all model and tool traffic via Azure AI Gateway.",
        "metadata": {"owner": "platform-ai-team", "costCenter": "finance-analytics", "dataClassification": "synthetic"},
        "definition": {
            "kind": "prompt",
            "model": f"{MODEL_CONN}/chat",
            "instructions": INSTRUCTIONS,
            "tools": [
                {"type": "mcp", "server_label": "fabric_iq", "server_url": f"{GW_URL}/default/toolservers/fabric-iq/mcp",
                 "project_connection_id": "gw-fabric-iq-oauth", "require_approval": "never",
                 "allowed_tools": ["fabriciq_ExecuteQuery", "fabriciq_GetSemanticModelSchema"]},
                {"type": "mcp", "server_label": "foundry_iq", "server_url": f"{GW_URL}/default/toolservers/foundry-iq/mcp",
                 "project_connection_id": "gw-foundry-iq", "require_approval": "never"},
                {"type": "mcp", "server_label": "account_tools", "server_url": f"{GW_URL}/default/toolservers/account-tools/mcp",
                 "project_connection_id": "gw-account-tools", "require_approval": "never"},
            ]}}
    for ver in ["v1", "2025-11-15-preview"]:
        r = requests.post(f"{PROJECT_ENDPOINT}/agents/enterprise-knowledge-assistant/versions?api-version={ver}",
                          headers=h, json={k: v for k, v in body.items() if k != "name"})
        print("create agent version", ver, r.status_code, r.text[:400])
        if r.ok:
            out = r.json()
            (ROOT / "evidence" / "foundry-agent.json").write_text(json.dumps(out, indent=2))
            return out
    sys.exit(1)


if __name__ == "__main__":
    if "--agent-only" not in sys.argv:
        connections()
    agent()
