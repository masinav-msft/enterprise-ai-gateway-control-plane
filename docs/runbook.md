# Runbook – deploy and run the POC in any tenant

Everything below is scripted except the steps marked **[Portal]**, which require an interactive, MFA-signed-in administrator.
Expected effort: ~60 minutes of automation, ~20 minutes of portal steps.

## 0. Prerequisites

| Item | Why |
|---|---|
| Azure subscription: Owner (or Contributor + RBAC Administrator) | Resource deployment and role assignments |
| Entra: Global Admin or (Application Admin + Privileged Role Admin) | App registrations, admin consent, test users |
| Fabric capacity (F64 used here) + workspace Admin | Lakehouse + semantic model; F64+ lets free-license viewers consume |
| Microsoft 365 E5/E7 or Agent 365 license | Agent 365 inventory and gateway governance |
| Tools: Azure CLI ≥ 2.75, `az aigateway` extension, Azure Functions Core Tools v4, Python 3.11 (`pip install requests python-docx`) | Automation |

Install the AI Gateway CLI extension (official, SHA-256 pinned):

```powershell
Invoke-WebRequest https://aka.ms/aigateway-cli-install-ps -OutFile install.ps1; ./install.ps1; az aigateway version
```

## 1. Core platform (Bicep)

```powershell
az group create -n rg-entai-aigw-poc -l eastus2
$me = az ad signed-in-user show --query id -o tsv
az deployment group create -g rg-entai-aigw-poc -n core -f infra/main.bicep `
  -p adminPrincipalId=$me searchLocation=eastus      # pick any region with capacity for each service
```

Creates: Log Analytics + App Insights (OTLP), Foundry account/project + `gpt-5-mini`, `gpt-5-nano`, `text-embedding-3-small`,
Azure AI Search (Foundry IQ), **Azure AI Gateway** (system + user-assigned identity), and least-privilege RBAC.
If a region reports `InsufficientResourcesAvailable`, re-run with another `searchLocation`/`location`.

## 2. Synthetic data

```powershell
python data/generate_data.py                       # CSVs + known-answer baseline (data/expected_answers.json)
```

## 3. Fabric IQ (lakehouse + Direct Lake semantic model + RLS)

```powershell
python fabric/build_fabric.py --workspace <workspaceId> --folder <folderId> --rls-member <restricted-user-upn>
# then sync SQL endpoint metadata and refresh (script prints status); bind fixed identity for RLS + impersonation tests:
#   see docs/poc-results.md §D4 for the bindConnection call used in this POC
```

**[Portal] RLS membership:** Fabric item definitions don't carry role members. In the semantic model › *Security*,
add the restricted test user to **Central Region Analysts** (or run `fabric/set-rls-members.ps1` where the XMLA endpoint is reachable).

## 4. Foundry IQ knowledge base

```powershell
python foundry-iq/build_knowledge_base.py --search <search-name> --foundry <foundry-name>
```

## 5. Account Status Function (VNet-integrated, keyless storage)

Policy in many enterprise tenants forces storage public access off. The POC therefore uses a VNet, delegated subnet,
blob/queue/table private endpoints, and identity-based `AzureWebJobsStorage` (see the commands in `docs/poc-results.md` §B3).

```powershell
func azure functionapp publish <function-app> --python      # from functions/account-status
```

## 6. Identities

```powershell
./scripts/create-identities.ps1 -OboUamiPrincipalId <gateway-uami-principal-id>
```

Creates the three workload apps (approved / limited / unregistered) and the OBO token-exchange app (federated to the gateway
UAMI, admin consent for Power BI `Dataset.Read.All`). Secrets are written only to `.secrets/` (git-ignored).

## 7. Gateway configuration

```powershell
./gateway/configure-gateway.ps1                 # providers, aliases + policies, MCP servers, allow-lists, RBAC
$env:RG='rg-entai-aigw-poc'; $env:GATEWAY='<gateway>'; $env:APP_INSIGHTS_NAME='<appi>'
./scripts/connect-telemetry.ps1                 # OTLP exporter with caller claims on logs, traces AND metrics
az deployment group create -g rg-entai-aigw-poc -n alerts -f infra/alerts.bicep -p logAnalyticsName=<law> notifyEmail=<dl>
```

## 8. Foundry agent

```powershell
python agent/create_agent.py                    # gateway model connection, MCP connections, prompt agent
python agent/invoke_agent.py "What is the status of account 12345?"
```

Grant the agent's Entra Agent ID **AI Gateway Tools User** on `account-tools` and `foundry-iq` (IDs printed in
`evidence/foundry-agent.json` → `instance_identity.principal_id`).

**[Portal/User] Fabric IQ OAuth consent:** the first time a user asks a metrics question, the agent returns an
`oauth_consent_request`. Open the link, sign in, consent once; subsequent calls run as that user through the gateway (RLS applies).

## 9. Publish to Microsoft 365 / Agent 365

The POC publishes with REST (`microsoft365/publish`, scope `Tenant`).

**[Portal] Approve:** Microsoft 365 admin center › **Agents** › **Requests** → approve *Enterprise Knowledge Assistant*.
**[Portal] Connect gateways to Agent 365:** admin center › **Agents** › **Settings** › **Gateways** → consent and turn on
*Azure API Management service and Azure AI Gateway*. After sync, **Agents › Tools › Registry › MCP servers** lists
`account-tools`, `foundry-iq`, `fabric-iq`, `learn` with source **AI Gateway**. Block a tool there and re-run
`python tests/run_poc3.py` – the call returns `ToolNotAvailable` from the gateway.

## 10. Purview DSPM for AI

1. If the tenant is new, run `Enable-OrganizationCustomization` (Exchange Online PowerShell). When `Get-OrganizationConfig`
   shows `IsDehydrated: False`, run `Set-AdminAuditLogConfig -UnifiedAuditLogIngestionEnabled $true`. Retry for up to about
   an hour if it reports `InvalidOperationInDehydratedContextException`.
2. **[Portal]** Purview portal › **DSPM for AI** › *Recommendations*: complete *Secure interactions from enterprise AI apps*
   and the related collection-policy recommendations.
3. Defender for Cloud › Environment settings › subscription › AI services › Settings: turn on **Enable data security for AI
   interactions** (`AIPromptSharingWithPurview`).
4. **[Portal]** Foundry › **Manage › Compliance › Data security and governance**: turn on **Powered by Microsoft Purview**.
5. Send user-context agent traffic. Within 24 hours, check `pwsh scripts/check_purview_audit.ps1 -Upn <admin UPN>`, then
   DSPM for AI *Activity explorer* and *Reports* (no gateway runtime traces appear there; that is expected).

## 11. Run the evidence suites

```powershell
python tests/run_poc_tests.py gateway answers security     # POC 2 + POC 4
python tests/run_poc3.py                                   # POC 3
python scripts/agent_inventory.py                          # POC 1
python scripts/finops_report.py                            # FinOps showback
```

Outputs land in `evidence/` (test-results.md/json, traces/, coverage_matrix.md, finops-report.md, poc3-correlation.json).
Rebuild the Word readout after a new run: `cd docs; npm install docx@9; node build_readout.js`.

## 12. Re-use for another customer

1. Change `prefix`, regions and model list in `infra/main.bicep` parameters.
2. Replace `data/generate_data.py` facts and `data/documents/*.md` with the customer's synthetic scenario; update `tests/questions.json`.
3. Update the ownership register in `scripts/finops_report.py` and expected agents in `scripts/agent_inventory.py`.
4. Re-run sections 1–11.

## 13. Clean up

```powershell
az group delete -n rg-entai-aigw-poc --yes          # gateway leaves a soft-delete record (purge optional)
# Fabric: delete lakehouse + semantic model + connection 'entai-revenue-lh-fixed-identity'
# Entra: delete apps entai-* and user poc.analyst.central; remove from group <fabric-service-principal-group>
```
