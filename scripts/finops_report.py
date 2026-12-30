"""FinOps chargeback report from Azure AI Gateway telemetry (estimates, not invoice reconciliation).

Sources:
  * Log Analytics OTelLogs  -> per-call estimated cost (azure.ai_gateway.client.token.cost) by caller identity + model
  * Managed Prometheus      -> token usage (azure.ai_gateway.client.token.usage) by caller + model + token type
Caller identities are mapped to application / team / cost center via an ownership register (POC 1 inventory).
Outputs: evidence/finops-report.md, evidence/finops-report.json
"""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from kql import query  # noqa: E402

IDS = json.loads((ROOT / "evidence" / "identities.json").read_text())
AGENT = json.loads((ROOT / "evidence" / "foundry-agent.json").read_text())
ADMIN_OID = subprocess.check_output("az ad signed-in-user show --query id -o tsv", shell=True, text=True).strip()
APPI_ID = ("/subscriptions/<subscription-id>/resourceGroups/rg-entai-aigw-poc/providers/"
           "Microsoft.Insights/components/entai-appi-<suffix>")

# Ownership register: caller identity -> application, team, cost center
REGISTER = {
    IDS["entai-app-finance-assistant"]["appId"]: ("Finance assistant (workload app)", "Finance Analytics", "CC-1001"),
    IDS["entai-app-marketing-chat"]["appId"]: ("Marketing chat (workload app)", "Marketing Digital", "CC-2002"),
    IDS["entai-app-unregistered"]["appId"]: ("Unregistered app (denied)", "Unknown", "-"),
    "<project-mi-object-id>": ("Foundry project 'enterprise-assistant' (agent model calls)", "Platform AI", "CC-3003"),
    AGENT["instance_identity"]["principal_id"]: ("Foundry agent 'enterprise-knowledge-assistant' (tool calls)", "Platform AI", "CC-3003"),
    ADMIN_OID: ("Enterprise assistant orchestrator (signed-in business user)", "Finance Analytics", "CC-1001"),
    "04b07795-8ddb-461a-bbee-02f9e1bf7b46": ("Azure CLI client (admin testing)", "Platform AI", "CC-3003"),
}
for _n in ("entai-app-finance-assistant", "entai-app-marketing-chat", "entai-app-unregistered"):
    REGISTER[IDS[_n]["spId"]] = REGISTER[IDS[_n]["appId"]]

# Dated list-price assumptions (USD per 1M tokens) used only to sanity-check gateway estimates.
PRICING = {"as_of": "2026-12-13", "source": "Azure OpenAI public list prices, Global Standard (verify before use)",
           "gpt-5-mini": {"input": 0.25, "output": 2.00}, "gpt-5-nano": {"input": 0.05, "output": 0.40},
           "text-embedding-3-small": {"input": 0.02, "output": 0.0}}


def label(*keys):
    for k in keys:
        if k and k in REGISTER:
            return REGISTER[k]
    return ("Unmapped caller", "Unknown", "-")


def cost_by_caller():
    return query("""OTelLogs | where TimeGenerated > ago(1d)
        | extend a = parse_json(Attributes)
        | where isnotempty(a['azure.ai_gateway.client.token.cost'])
        | extend appid = tostring(a['azure.ai_gateway.identity.claims.appid']), azp = tostring(a['azure.ai_gateway.identity.claims.azp']),
                 oid = tostring(a['azure.ai_gateway.identity.claims.oid']), model = tostring(a['gen_ai.response.model']),
                 alias = tostring(a['gen_ai.request.model']), cost = todouble(a['azure.ai_gateway.client.token.cost']),
                 status = toint(a['http.response.status_code'])
        | summarize calls = count(), cost_usd = round(sum(cost), 6), denied = countif(status >= 400) by appid, azp, oid, alias, model
        | order by cost_usd desc""")


def tool_calls_by_caller():
    return query("""OTelLogs | where TimeGenerated > ago(1d)
        | extend a = parse_json(Attributes) | where tostring(a['gen_ai.operation.name']) == 'execute_tool'
        | extend caller = tostring(coalesce(a['azure.ai_gateway.identity.claims.azp'], a['azure.ai_gateway.identity.claims.appid'])),
                 oid = tostring(a['azure.ai_gateway.identity.claims.oid']), server = tostring(a['azure.ai_gateway.mcp.tool_server.name']),
                 tool = tostring(a['gen_ai.tool.name']), status = toint(a['http.response.status_code'])
        | summarize calls = count(), errors = countif(status >= 400) by caller, oid, server, tool""")


def tokens_by_caller():
    amw = subprocess.check_output(f"az resource show --ids {APPI_ID} --api-version 2020-02-02 "
                                  "--query properties.AzureMonitorWorkspaceResourceId -o tsv", shell=True, text=True).strip()
    if not amw:
        return [], "no Azure Monitor workspace linked"
    prom = subprocess.check_output(f"az resource show --ids {amw} --api-version 2023-04-03 "
                                   "--query properties.metrics.prometheusQueryEndpoint -o tsv", shell=True, text=True).strip()
    t = subprocess.check_output("az account get-access-token --resource https://prometheus.monitor.azure.com --query accessToken -o tsv",
                                shell=True, text=True).strip()
    sel = '{__name__="azure.ai_gateway.client.token.usage","microsoft.appresourceid"="' + APPI_ID.lower() + '"}'
    by = ('"gen_ai.response.model","gen_ai.token.type","azure.ai_gateway.identity.claims.appid",'
          '"azure.ai_gateway.identity.claims.azp","azure.ai_gateway.identity.claims.oid"')
    r = requests.get(f"{prom.rstrip('/')}/api/v1/query", headers={"Authorization": f"Bearer {t}"},
                     params={"query": f"sum by ({by}) (max_over_time({sel}[1d])) > 0"})
    if not r.ok:
        return [], f"{r.status_code} {r.text[:200]}"
    out = []
    for s in r.json()["data"]["result"]:
        m = s["metric"]
        out.append({"model": m.get("gen_ai.response.model"), "token_type": m.get("gen_ai.token.type"),
                    "appid": m.get("azure.ai_gateway.identity.claims.appid"), "azp": m.get("azure.ai_gateway.identity.claims.azp"),
                    "oid": m.get("azure.ai_gateway.identity.claims.oid"), "tokens": int(float(s["value"][1]))})
    return out, None


def main():
    costs = cost_by_caller()
    tools = tool_calls_by_caller()
    tokens, terr = tokens_by_caller()
    teams = {}
    md = [f"# FinOps chargeback (estimated) - generated {date.today()}", "",
          "Estimates come from Azure AI Gateway per-call cost telemetry. They are not an Azure invoice reconciliation.", "",
          "## Model spend by application", "", "| Application | Team | Cost center | Alias -> model | Calls | Denied | Est. cost (USD) |",
          "|---|---|---|---|---|---|---|"]
    for c in costs:
        app, team, cc = label(c["oid"], c["appid"], c["azp"])
        teams.setdefault((team, cc), 0.0)
        teams[(team, cc)] += c["cost_usd"] or 0
        md.append(f"| {app} | {team} | {cc} | {c['alias']} -> {c['model']} | {c['calls']} | {c['denied']} | {c['cost_usd']:.6f} |")
    md += ["", "## Spend by team (showback)", "", "| Team | Cost center | Est. cost (USD) |", "|---|---|---|"]
    md += [f"| {t} | {cc} | {v:.6f} |" for (t, cc), v in sorted(teams.items(), key=lambda x: -x[1])]
    md += ["", "## Token usage by application (managed Prometheus)", ""]
    if tokens:
        md += ["| Application | Model | Token type | Tokens |", "|---|---|---|---|"]
        agg = {}
        for t in tokens:
            if t["token_type"] in ("total_tokens", "input_tokens", "output_tokens", "prompt_tokens", "completion_tokens"):
                k = (label(t["oid"], t["appid"], t["azp"])[0], t["model"], t["token_type"])
                agg[k] = agg.get(k, 0) + t["tokens"]
        md += [f"| {a} | {m} | {tt} | {v:,} |" for (a, m, tt), v in sorted(agg.items(), key=lambda x: (x[0][0], x[0][1], -x[1]))]
    else:
        md.append(f"Token metrics not available yet: {terr}")
    md += ["", "## MCP tool calls by caller", "", "| Caller | Server | Tool | Calls | Errors |", "|---|---|---|---|---|"]
    md += [f"| {label(t['oid'], t['caller'])[0]} | {t['server']} | {t['tool']} | {t['calls']} | {t['errors']} |" for t in tools]
    md += ["", "## Pricing assumptions", "", f"As of {PRICING['as_of']} - {PRICING['source']}", "",
           "| Model | Input USD / 1M | Output USD / 1M |", "|---|---|---|"]
    md += [f"| {k} | {v['input']} | {v['output']} |" for k, v in PRICING.items() if isinstance(v, dict)]
    (ROOT / "evidence" / "finops-report.md").write_text("\n".join(md) + "\n")
    (ROOT / "evidence" / "finops-report.json").write_text(json.dumps(
        {"costs": costs, "tokens": tokens, "tools": tools, "pricing": PRICING}, indent=2, default=str))
    print("\n".join(md))


if __name__ == "__main__":
    main()
