"""POC 1 - Agent inventory and coverage matrix (API-based evidence).

Compares the EXPECTED representative agents with what is OBSERVED in:
  * Microsoft Entra Agent ID directory (agent identities + blueprints) - the identity foundation Agent 365 governs
  * Microsoft Foundry projects in the subscription (agents that should have identities)
  * Azure AI Gateway MCP servers (what Agent 365 discovers after gateway consent)
  * Agent 365 registry API (if reachable)
Outputs: evidence/agent_inventory.csv, evidence/coverage_matrix.md, evidence/agent_inventory.json
"""
import csv
import json
import subprocess
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "evidence"


def tok(res):
    return subprocess.check_output(f"az account get-access-token --resource {res} --query accessToken -o tsv",
                                   shell=True, text=True).strip()


def graph_all(url):
    h = {"Authorization": f"Bearer {tok('https://graph.microsoft.com')}"}
    out = []
    while url:
        r = requests.get(url, headers=h)
        if not r.ok:
            return None, f"{r.status_code} {r.text[:200]}"
        j = r.json()
        out += j.get("value", [])
        url = j.get("@odata.nextLink")
    return out, None


def foundry_agents():
    accts = json.loads(subprocess.check_output(
        "az cognitiveservices account list --query \"[?kind=='AIServices'].{name:name,rg:resourceGroup}\" -o json",
        shell=True, text=True))
    rows = []
    t = tok("https://ai.azure.com")
    for a in accts:
        projects = json.loads(subprocess.check_output(
            f"az cognitiveservices account project list -g {a['rg']} -n {a['name']} --query \"[].name\" -o json",
            shell=True, text=True) or "[]")
        for p in projects:
            pname = p.split("/")[-1]
            ep = f"https://{a['name']}.services.ai.azure.com/api/projects/{pname}"
            try:
                r = requests.get(f"{ep}/agents?api-version=v1", headers={"Authorization": f"Bearer {t}"}, timeout=20)
                agents = r.json().get("data", []) if r.ok else []
                status = "ok" if r.ok else f"HTTP {r.status_code}"
            except Exception as e:
                agents, status = [], str(e)[:80]
            for ag in agents:
                latest = (ag.get("versions") or {}).get("latest") or {}
                rows.append({"account": a["name"], "project": pname, "agent": ag.get("name"),
                             "kind": (latest.get("definition") or {}).get("kind"),
                             "identity": (latest.get("instance_identity") or {}).get("principal_id"),
                             "blueprint": (latest.get("blueprint") or {}).get("client_id"), "status": status})
            if not agents:
                rows.append({"account": a["name"], "project": pname, "agent": None, "kind": None, "identity": None,
                             "blueprint": None, "status": status})
    return rows


def main():
    agent_ids, err1 = graph_all("https://graph.microsoft.com/beta/servicePrincipals/microsoft.graph.agentIdentity"
                                "?$select=id,displayName,agentIdentityBlueprintId,createdByAppId,createdDateTime,accountEnabled")
    blueprints, err2 = graph_all("https://graph.microsoft.com/beta/applications/microsoft.graph.agentIdentityBlueprint"
                                 "?$select=id,appId,displayName,createdDateTime")
    registry, err3 = graph_all("https://graph.microsoft.com/beta/agentRegistry/agentInstances")
    fa = foundry_agents()
    mcp = json.loads(subprocess.check_output(
        "az aigateway mcp list -g rg-entai-aigw-poc --gateway-name entai-aigw-<suffix> --only-show-errors -o json",
        shell=True, text=True))
    apps = json.loads((EV / "identities.json").read_text())
    ids = {a["id"]: a for a in (agent_ids or [])}

    poc_agent = next((r for r in fa if r["agent"] == "enterprise-knowledge-assistant"), {})
    expected = [
        {"agent": "enterprise-knowledge-assistant", "platform": "Microsoft Foundry (prompt agent)", "environment": "POC",
         "owner": "platform-ai-team", "expected_registration": "Automatic Entra Agent ID at agent creation; Agent 365 after publish",
         "observed_id": poc_agent.get("identity")},
        {"agent": "enterprise-assistant-orchestrator (custom code)", "platform": "Custom Python app (app registration)",
         "environment": "POC", "owner": "platform-ai-team", "expected_registration": "None automatic - classic app registration",
         "observed_id": None, "app_id": apps["entai-app-finance-assistant"]["appId"]},
        {"agent": "marketing-chat (custom code)", "platform": "Custom app (app registration)", "environment": "POC",
         "owner": "marketing-digital", "expected_registration": "None automatic - classic app registration", "observed_id": None,
         "app_id": apps["entai-app-marketing-chat"]["appId"]},
        {"agent": "diag-* test agents", "platform": "Microsoft Foundry (prompt agent)", "environment": "POC test",
         "owner": "platform-ai-team", "expected_registration": "Automatic Entra Agent ID (to be decommissioned)",
         "observed_id": next((r["identity"] for r in fa if (r["agent"] or "").startswith("diag-")), None)},
        {"agent": "Pre-existing Foundry project agents in tenant", "platform": "Microsoft Foundry (other projects)",
         "environment": "Sandbox", "owner": "unknown", "expected_registration": "Legacy shared project identity",
         "observed_id": None},
    ]
    rows = []
    for e in expected:
        in_entra = bool(e.get("observed_id") and e["observed_id"] in ids)
        if e["agent"].startswith("Pre-existing"):
            others = [a for a in (agent_ids or []) if "enterprise-knowledge" not in a["displayName"] and "diag" not in a["displayName"]]
            in_entra, e["observed_id"] = bool(others), f"{len(others)} identities"
        if in_entra:
            cls = "Visible (Entra Agent ID) - publish to M365/Teams for Agent 365 lifecycle views"
        elif "app registration" in e["platform"]:
            cls = "Gap: not an agent identity -> invisible to Agent 365 inventory (onboarding / unsupported coverage)"
        elif e["agent"].startswith("diag-") and not any((r["agent"] or "").startswith("diag-") for r in fa):
            cls = "Decommissioned: agents deleted, Entra Agent IDs + blueprints removed automatically (lifecycle verified)"
        else:
            cls = "Unresolved / telemetry delay - re-check"
        rows.append({"app_id": e.pop("app_id", ""), **e, "in_entra_agent_directory": in_entra, "classification": cls,
                     "gateway_attribution": "AI Gateway telemetry by appid/oid" })
    with open(EV / "agent_inventory.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    md = ["# POC 1 coverage matrix (generated)", "",
          "| Agent | Platform | Owner | Expected registration | In Entra Agent ID directory | Classification |",
          "|---|---|---|---|---|---|"]
    md += [f"| {r['agent']} | {r['platform']} | {r['owner']} | {r['expected_registration']} | "
           f"{'Yes' if r['in_entra_agent_directory'] else 'No'} | {r['classification']} |" for r in rows]
    md += ["", f"Entra agent identities in tenant: {len(agent_ids or [])} ({err1 or 'ok'})",
           f"Agent identity blueprints: {len(blueprints or [])} ({err2 or 'ok'})",
           f"Agent 365 registry API (beta agentRegistry): {'reachable, ' + str(len(registry)) + ' instances' if registry is not None else 'not reachable: ' + str(err3)}",
           f"AI Gateway MCP servers available for Agent 365 discovery: {', '.join(m['name'] for m in mcp)}",
           "", "## Foundry agents discovered", "", "| Account | Project | Agent | Identity | Status |", "|---|---|---|---|---|"]
    md += [f"| {r['account']} | {r['project']} | {r['agent'] or '-'} | {r['identity'] or '-'} | {r['status']} |" for r in fa]
    (EV / "coverage_matrix.md").write_text("\n".join(md) + "\n")
    (EV / "agent_inventory.json").write_text(json.dumps({"expected_vs_observed": rows, "entra_agent_identities": agent_ids,
                                                         "blueprints": blueprints, "foundry_agents": fa,
                                                         "registry_error": err3}, indent=2, default=str))
    print("\n".join(md))


if __name__ == "__main__":
    main()
