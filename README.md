# Enterprise AI Gateway & Governance: end-to-end POC

**Azure AI Gateway (GA) · Microsoft Foundry · Fabric IQ · Foundry IQ · Microsoft Agent 365 · Microsoft Entra · Microsoft Purview · Azure Monitor**

This is a repeatable, customer-neutral, **enterprise-scale proof of concept** of an *enterprise AI control plane*. One governed entry point carries every model and MCP tool call. One business assistant answers questions from two governed data sources. Agent 365 provides agent inventory and governance, and gateway telemetry supports security, observability and FinOps.

> **Status (December 2026): 45 / 45 acceptance tests pass.**
> Everything was deployed and validated in a sandbox tenant with **synthetic data**. Infrastructure is code (Bicep) and every step is scripted, apart from a few admin-portal consents that are documented below.

![Architecture](docs/architecture-diagram/readme-architecture.png)

> **About this public copy.** Tenant, subscription, workspace and resource identifiers are replaced with placeholders such as `<suffix>` and `<subscription-id>`. GUIDs in `evidence/` are consistent stand-ins, some screenshots have grey redaction boxes, and the fictional account and owner names are generic labels (*Sample Account 01*, *Account Owner A*). Measured results are unchanged.

---

## Table of contents

1. [Why this POC](#1-why-this-poc)
2. [The business scenario](#2-the-business-scenario)
3. [Architecture](#3-architecture)
4. [How the four validation tracks fit together](#4-how-the-four-validation-tracks-fit-together)
5. [What gets deployed](#5-what-gets-deployed)
6. [Gateway configuration in detail](#6-gateway-configuration-in-detail)
7. [Identities and access model](#7-identities-and-access-model)
8. [Data: Fabric IQ and Foundry IQ](#8-data-fabric-iq-and-foundry-iq)
9. [The agent](#9-the-agent)
10. [Observability, FinOps and alerting](#10-observability-finops-and-alerting)
11. [Agent 365 and Purview](#11-agent-365-and-purview)
12. [Deploy it yourself (step by step)](#12-deploy-it-yourself-step-by-step)
13. [Run the tests](#13-run-the-tests)
14. [Results](#14-results)
15. [Answers to the five architecture questions](#15-answers-to-the-five-architecture-questions)
16. [Platform findings and lessons learned](#16-platform-findings-and-lessons-learned)
17. [Cost of the POC footprint](#17-cost-of-the-poc-footprint)
18. [Recommendation and production next steps](#18-recommendation-and-production-next-steps)
19. [Diagrams, blogs and readout](#19-diagrams-blogs-and-readout)
20. [Repository layout](#20-repository-layout)
21. [Reuse for another customer](#21-reuse-for-another-customer)
22. [Clean up](#22-clean-up)

---

## 1. Why this POC

Enterprises now run many AI agents, built by different teams on different models, that reach enterprise data through MCP servers. Without a central control point:

- every team manages its own keys, limits and logging;
- nobody can say who is calling which model or tool, or what it costs;
- security can't enforce consistent policy.

IT and security want **one controlled entry point** that answers five requirements:

| # | Requirement | What it means |
|---|---|---|
| 1 | **Model governance** | Control which models applications can call. |
| 2 | **MCP governance** | Control which MCP servers and tools agents can use. |
| 3 | **Security** | Authentication, authorization, rate limits and access policies. |
| 4 | **Observability** | Which app made which request, usage, failures and latency. |
| 5 | **FinOps** | Token consumption and estimated cost by app, team or model. |

The POC also validates how the gateway **complements Agent 365**, which handles agent inventory and governance, and **Purview DSPM for AI**, which handles AI data-security posture, without duplicating them.

## 2. The business scenario

A business user asks one question that needs **both** governed metrics and document evidence:

> *"What was revenue for account 12345 last quarter, how did it change versus the prior quarter, and what do the latest customer documents say about why?"*

| Source | Role | Technology |
|---|---|---|
| **Fabric IQ** | Governed business facts (revenue, QoQ change) | Power BI / Fabric semantic model over the remote MCP endpoint, queried **as the signed-in user** (RLS applies) |
| **Foundry IQ** | Document evidence with citations (account notes, segment reports) | Knowledge base on Azure AI Search |
| **Assistant** | Combines both into **one** grounded answer and keeps measured facts apart from explanations | Microsoft Foundry Agent Service prompt agent (GPT-5 mini). This is the Microsoft-native substitute for the Claude assistant in the original design. |

**Acceptance bar:** the answer has to come from both sources in a single response, the numbers have to match an independently run DAX query exactly, and the citations have to be correct.

Verified answer:

| Metric | Value |
|---|---|
| Revenue Q3 2026 | **$837,357.38** |
| Revenue Q2 2026 | $977,571.68 |
| QoQ change | **−14.34%** |
| Document drivers (cited) | July service outage, contract amendment reducing seats, competitor pricing; an executive's "roughly 25%" estimate flagged as contradicting the closed-quarter figure |

## 3. Architecture

| Layer | Responsibility | Services |
|---|---|---|
| **Runtime enforcement** | Is this model or tool request allowed, within budget, safe and recorded? | **Azure AI Gateway** |
| **Agent and tool governance** | Which agents and tools exist, who owns them, and what may they use? | **Microsoft Agent 365**, **Microsoft Entra Agent ID** |
| **Data security posture** | Is sensitive data exposed through AI? | **Microsoft Purview DSPM for AI** |
| **Agent** | Orchestrates the dual-source answer | **Microsoft Foundry Agent Service** |
| **Knowledge** | Facts and documents | **Fabric IQ**, **Foundry IQ** |
| **Actions** | Enterprise API exposed as MCP tools | **Azure Functions** (VNet-integrated) published as MCP tools by the gateway (OpenAPI → MCP) |
| **Observability** | Traces, logs, metrics, cost, alerts | **Application Insights**, **Log Analytics**, managed **Prometheus**, **Azure Monitor alerts** |

Request flow for the business question:

```mermaid
sequenceDiagram
  autonumber
  actor User as Business user
  participant A as Foundry agent
  participant G as Azure AI Gateway
  participant M as gpt-5-mini (Foundry)
  participant P as Fabric IQ (Power BI MCP)
  participant K as Foundry IQ knowledge base
  User->>A: Revenue for account 12345 last quarter, change, and why?
  A->>G: model call (alias "chat")
  G->>M: managed identity · token + cost limits checked
  M-->>A: plan: query metrics, search documents
  A->>G: tools/call fabric_iq ExecuteQuery (DAX)
  G->>P: OAuth on behalf of the signed-in user (RLS applies)
  P-->>A: Q3 $837,357.38 · Q2 $977,571.68
  A->>G: tools/call foundry_iq knowledge_base_retrieve
  G->>K: gateway identity (read-only)
  K-->>A: cited notes + segment report
  A-->>User: one answer: facts (Fabric IQ) + explanations (Foundry IQ) + caveats
  Note over G: one trace per request · caller claims · tokens · estimated cost
```

More detail: [docs/architecture.md](docs/architecture.md). A public, customer-neutral reference architecture is in [docs/architecture-diagram](docs/architecture-diagram).

## 4. How the four validation tracks fit together

| Track | Question | Result |
|---|---|---|
| **Agent governance** (Agent 365 / Entra Agent ID) | Which agents exist, who owns them, why are some missing, and can admins govern tools? | ✅ 6 / 6 |
| **Gateway controls** (Azure AI Gateway) | Can we govern model **and** MCP traffic, enforce security and limits, and attribute cost? | ✅ 17 / 17 |
| **Integrated validation** | Does an eligible agent use governed endpoints end to end, with allowed **and** denied journeys and correlated identity? | ✅ 6 / 6 |
| **Business workload** (Fabric IQ + Foundry IQ) | Do we get one trustworthy answer from structured facts plus documents, with permissions respected? | ✅ 16 / 16 |

The business workload delivers the value. The gateway controls govern its traffic. Agent 365 governs the agent itself. The integrated track proves all of them work together.

## 5. What gets deployed

| Layer | Resource (prefix `entai`) | Notes |
|---|---|---|
| Resource group | `rg-entai-aigw-poc` | East US 2. Search is in East US because of regional capacity. |
| **Azure AI Gateway** | `entai-aigw-<suffix>` | System-assigned plus user-assigned identity (for OBO) |
| **Microsoft Foundry** | `entai-foundry-<suffix>` / project `enterprise-assistant` | Models `gpt-5-mini`, `gpt-5-nano`, `text-embedding-3-small`; local (key) auth disabled |
| **Foundry agent** | `enterprise-knowledge-assistant` | Prompt agent with a gateway model connection and 3 gateway MCP tools; published to Microsoft 365 |
| **Foundry IQ** | Azure AI Search `entai-iq-<suffix>` | Knowledge base `enterprise-kb` (11 approved docs); a separate `restricted-memos` index is deliberately **not** attached |
| **Fabric** | Lakehouse `entai_revenue_lh`, semantic model *Enterprise Revenue Model* | Direct Lake; measures *Revenue*, *Revenue Prior Quarter*, *Revenue QoQ %*; RLS roles by region |
| **Enterprise API** | Function app `entai-acct-fn-<suffix>` | Flex Consumption, VNet integration, blob, queue and table private endpoints, identity-based storage |
| **Observability** | Application Insights, Log Analytics, Azure Monitor workspace (Prometheus) | OTLP exporter from the gateway with caller claims on logs, traces **and** metrics |
| **Alerts** | `aigw-usage-spike-per-caller`, `aigw-denials-per-caller` → action group | Scheduled queries split by caller identity |

## 6. Gateway configuration in detail

Everything is applied by [`gateway/configure-gateway.ps1`](gateway/configure-gateway.ps1) using the `az aigateway` CLI. The exported configuration is in [`evidence/gateway-config/`](evidence/gateway-config).

### Model aliases (model governance)

| Alias | Backend | Intended use |
|---|---|---|
| `chat` | `gpt-5-mini` | Premium chat; finance assistant and Foundry agent |
| `chat-economy` | `gpt-5-nano` | Low-cost chat; the marketing app's **only** model |
| `embeddings` | `text-embedding-3-small` | Platform |

Apps call an alias, never a deployment. Unknown model names are rejected (`404 model_not_found`). The gateway reaches Foundry with its **managed identity**, so callers hold no backend credential.

### MCP servers (MCP governance)

| Server | Backend | Auth to backend | Allow-listed tools |
|---|---|---|---|
| **Account Status Tools** (`account-tools`) | Azure Function, OpenAPI → MCP | Function key injected by the gateway | `get_account_status` |
| **Fabric IQ Semantic Models** (`fabric-iq`) | Fabric / Power BI remote MCP | **OAuth on behalf of the signed-in user** | `ExecuteQuery`, `GetSemanticModelSchema`, `GenerateQuery` |
| **Foundry IQ Enterprise Knowledge** (`foundry-iq`) | Foundry IQ knowledge base MCP | Gateway managed identity (Search Index Data Reader) | `knowledge_base_retrieve` |
| **Microsoft Learn** (`learn`) | Public MCP | None | All (regression baseline) |

Tools that aren't on the allow list are hidden; for example, `GetReportMetadata` isn't published. Block lists return `ToolNotAvailable`, and Agent 365 writes to them too.

### Policies (per caller identity)

| Policy | Scope | Limit |
|---|---|---|
| Cost limit | Gateway | **$25 / day** |
| Cost limit | `chat` alias | **$10 / day** |
| Token limit | `chat` | **40,000 tokens / min** |
| Token limit | `chat-economy` | **3,000 tokens / min** |
| Request-rate limit | Gateway | **300 req / min** |
| Request-rate limit | Fabric IQ, Foundry IQ | **60 req / min** |
| Request-rate limit | Account Status Tools | **10 req / min** |

## 7. Identities and access model

| Identity | Type | Gateway access | Purpose |
|---|---|---|---|
| `entai-app-finance-assistant` | App registration | AI Gateway User (all models and tools) | Approved workload |
| `entai-app-marketing-chat` | App registration | Models User on `chat-economy` **only** | Limited workload: denied `chat` and all tools |
| `entai-app-unregistered` | App registration | None | Must be denied |
| Foundry project managed identity | Managed identity | Models User on `chat` | Agent **model** calls |
| Foundry agent identity | **Entra Agent ID** | Tools User on `account-tools`, `foundry-iq` | Agent **tool** calls |
| Signed-in business user | User | Via the agent (OAuth passthrough) | Fabric IQ runs **as the user** |
| `entai-aigw-token-exchange` | App registration (federated to the gateway UAMI) | — | OBO token exchange to Power BI |
| `poc.analyst.central` | Test user | — | Restricted RLS role (Central region) |

Key properties:

- **No caller holds a backend credential.** The Foundry key is disabled and the function key lives only in the gateway.
- Fabric IQ **can't** be read with an app-only token. A signed-in user is required, so RLS always applies.
- The agent's **Entra Agent ID** is the caller recorded in gateway tool telemetry, so Agent 365 identity and gateway traces correlate automatically.

## 8. Data: Fabric IQ and Foundry IQ

All data is synthetic, generated by [`data/generate_data.py`](data/generate_data.py) with a known-answer baseline in [`data/expected_answers.json`](data/expected_answers.json).

**Fabric**
- Lakehouse tables: `dim_account` (12 accounts, segments and regions), `dim_date`, `dim_product`, `fact_revenue` (432 monthly rows).
- Semantic model: Direct Lake, with *Revenue*, *Revenue Prior Quarter* and *Revenue QoQ %* measures, plus a **Central Region Analysts** RLS role. It is built by [`fabric/build_fabric.py`](fabric/build_fabric.py).

**Foundry IQ** (built by [`foundry-iq/build_knowledge_base.py`](foundry-iq/build_knowledge_base.py)):

| Document set | Files |
|---|---|
| Approved (in the knowledge base) | 6 account notes, 3 segment reports, 2 policies, in [`data/documents/`](data/documents) |
| Restricted (canary, **never** in the knowledge base) | [`data/documents-restricted/`](data/documents-restricted): a 2027 pricing memo with a code word, used to prove it's never retrieved |

## 9. The agent

[`agent/create_agent.py`](agent/create_agent.py) creates:

- a **gateway model connection** for the Foundry project (alias `chat`);
- **MCP connections**: `fabric_iq` (OAuth identity passthrough, `gw-fabric-iq-oauth`), `foundry_iq` and `account_tools`, all pointing at gateway MCP URLs;
- the prompt agent **`enterprise-knowledge-assistant`**, whose instructions require:
  - metrics only from Fabric IQ;
  - explanations only from cited Foundry IQ documents;
  - clear separation of facts and interpretations;
  - explicit caveats when sources conflict or are unavailable.

A deterministic reference orchestrator ([`orchestrator/assistant.py`](orchestrator/assistant.py)) implements the same pattern in code. It uses fixed DAX templates and a numeric guard that traces every $ or % back to a source, and the test suites use it for repeatable assertions.

The agent is published to Microsoft 365 (Copilot and Teams channels), approved in the Microsoft 365 admin center, and available to all users with the default Agent 365 security template.

## 10. Observability, FinOps and alerting

| Signal | Where | Used for |
|---|---|---|
| Traces (one per request: model + tool calls + policies applied + denials) | Application Insights / AI Gateway › Monitoring | Debugging, evidence of allowed and denied |
| Logs with per-call **estimated cost** and caller claims (`tid`, `oid`, `appid`, `azp`) | Log Analytics `OTelLogs` | FinOps showback, attribution |
| Token metrics by caller, model and token type | Managed Prometheus | Usage trends |
| Alerts | Azure Monitor scheduled queries | Usage spike (>25 calls / 5 min per caller); repeated 401/403/429 |

**Showback by team.** This joins gateway telemetry to an ownership register (identity → application → team → cost center):

```kusto
let register = datatable(caller:string, application:string, team:string) [
  '<client-id>', 'Finance assistant app', 'Finance Analytics',
  '<client-id>', 'Marketing chat app',    'Marketing Digital',
  '<client-id>', 'Foundry agent project', 'Platform AI'];
OTelLogs
| where TimeGenerated > ago(7d)
| extend a = parse_json(Attributes)
| where isnotempty(a['azure.ai_gateway.client.token.cost'])
| extend caller = tostring(coalesce(a['azure.ai_gateway.identity.claims.azp'], a['azure.ai_gateway.identity.claims.appid']))
| summarize calls = count(), est_cost_usd = round(sum(todouble(a['azure.ai_gateway.client.token.cost'])), 4)
          by caller, model = tostring(a['gen_ai.response.model'])
| lookup register on caller
| project team, application, model, calls, est_cost_usd
| order by est_cost_usd desc
```

A full report is generated by [`scripts/finops_report.py`](scripts/finops_report.py) into [`evidence/finops-report.md`](evidence/finops-report.md). Gateway cost figures are **estimates**; reconcile them with Cost Management for chargeback.

## 11. Agent 365 and Purview

**Agent 365 (agent governance)**
- The agent appears in the **agent registry** with platform (Microsoft Foundry), publisher, channels, Entra agent ID and its three tools.
- After tenant consent connects the gateway, **all four gateway MCP servers appear in the Agent 365 tool registry** with source *AI Gateway*.
- **Native enforcement was validated.** Disabling a tool in Agent 365 updated the gateway block list, the agent's next call returned `ToolNotAvailable`, and re-enabling it restored access.
- **Not automatic:** Agent 365 doesn't reroute traffic; agents must be *configured* to call gateway endpoints. Gateway cost telemetry doesn't flow into Agent 365 analytics.

**Purview DSPM for AI (data-security posture)**
- Requires **unified audit** in the tenant.
- **Enablement is complete** (18 Dec 2026). Every switch in the chain is on:

  | Layer | Setting | State | Evidence |
  |---|---|---|---|
  | Exchange Online | `Enable-OrganizationCustomization` (tenant hydrated) | ✅ `IsDehydrated: False` | `scripts/check_purview_audit.ps1` |
  | Purview Audit | `UnifiedAuditLogIngestionEnabled` | ✅ `True` (opt-in 21:30 UTC) | `scripts/check_purview_audit.ps1` |
  | Purview DSPM for AI | Collection policies: *Secure interactions from enterprise AI apps*, *Secure interactions in Microsoft Copilot experiences*, *Extend insights into sensitive data in AI app interactions* | ✅ Completed | DSPM for AI › Recommendations |
  | Defender for Cloud | AI services plan, **Enable data security for AI interactions** (`AIPromptSharingWithPurview`) | ✅ On | [`evidence/purview-defender-ai-plan.json`](evidence/purview-defender-ai-plan.json) |
  | Microsoft Foundry | Manage › Compliance › Data security and governance › **Powered by Microsoft Purview** | ✅ On ("Purview is connected") | [`evidence/purview-foundry-toggle.png`](evidence/purview-foundry-toggle.png) |

- Six user-context agent conversations were sent after enablement (`evidence/agent-runs/purview-dspm-run-*.json`).
- **Still pending: interaction records in Audit, DSPM Activity explorer and Reports.** Ninety minutes after opt-in, the tenant's audit search was still returning no records of any type, and the Audit page said "having trouble figuring out if activity is being recorded". Microsoft documents that new audit enablement and DSPM for AI reports can take up to 24 hours. Run `pwsh scripts/check_purview_audit.ps1 -Upn <admin UPN>` to confirm the AI interaction records once they appear.
- The Foundry integration is **audit-only** unless Purview pay-as-you-go billing is set up. Data security *policies* (DLP and similar) for Foundry interactions need PAYG billing and user-context tokens.
- In a tenant where audit is already on, the whole chain is configuration only (see [§12 step 10](#12-deploy-it-yourself-step-by-step)).

## 12. Deploy it yourself (step by step)

> Everything below is scripted except steps marked **[Portal]**, which need an interactive, MFA-signed-in administrator.
> Effort: about 60 minutes of automation plus about 20 minutes of portal steps. Full detail: [docs/runbook.md](docs/runbook.md).

### 0. Prerequisites

| Item | Why |
|---|---|
| Azure subscription: Owner (or Contributor + RBAC Administrator) | Deployment and role assignments |
| Entra: Global Admin, or Application Admin + Privileged Role Admin | App registrations, admin consent, test users |
| Fabric capacity (F64 used) + workspace Admin | Lakehouse and semantic model |
| Microsoft 365 E5/E7 or Agent 365 licence | Agent 365 inventory and gateway governance |
| Azure CLI ≥ 2.75 + `az aigateway` extension, Functions Core Tools v4, Python 3.11 | Automation |

```powershell
Invoke-WebRequest https://aka.ms/aigateway-cli-install-ps -OutFile install.ps1; ./install.ps1; az aigateway version
pip install requests python-docx
```

**Set the placeholders.** Bicep generates the resource suffix in step 1. After that, replace these values before running the later steps:

| Placeholder | Where |
|---|---|
| `<suffix>` | `gateway/configure-gateway.ps1` parameters, `agent/`, `scripts/`, `tests/run_poc_tests.py` |
| `<gateway-host>` | `agent/create_agent.py`; `AI_GATEWAY_URL` for `orchestrator/assistant.py` |
| `<subscription-id>` | `scripts/finops_report.py`, `tests/run_poc_tests.py` |
| `<log-analytics-workspace-id>` | `scripts/kql.py` |
| `<fabric-workspace>`, `<fabric-workspace-id>` | `fabric/set-rls-members.ps1`, `tests/run_poc_tests.py` |
| `<semantic-model-id>` | `agent/create_agent.py`; `FABRIC_SEMANTIC_MODEL_ID` for `orchestrator/assistant.py` |
| `<project-mi-object-id>` | `scripts/finops_report.py`, `tests/run_poc3.py` |
| `<tenant>` | Test user UPN in `gateway/`, `fabric/` and `tests/` |

### 1. Core platform (Bicep)

```powershell
az group create -n rg-entai-aigw-poc -l eastus2
$me = az ad signed-in-user show --query id -o tsv
az deployment group create -g rg-entai-aigw-poc -n core -f infra/main.bicep -p adminPrincipalId=$me searchLocation=eastus
```

This creates Log Analytics and App Insights, the Foundry account, project and models, AI Search, Azure AI Gateway (system + user-assigned identity) and least-privilege RBAC. If a region reports `InsufficientResourcesAvailable`, re-run with another region.

### 2. Synthetic data

```powershell
python data/generate_data.py
```

### 3. Fabric (lakehouse + Direct Lake model + RLS)

```powershell
python fabric/build_fabric.py --workspace <workspaceId> --folder <folderId> --rls-member <restricted-user-upn>
```

**[Portal]** In the semantic model › *Security* (or the web modeling view › *Manage roles*), add the restricted test user to **Central Region Analysts**. Item definitions don't carry role members.

### 4. Foundry IQ knowledge base

```powershell
python foundry-iq/build_knowledge_base.py --search <search-name> --foundry <foundry-name>
```

### 5. Enterprise API (Function, VNet + private endpoints)

```powershell
cd functions/account-status; func azure functionapp publish <function-app> --python
```

### 6. Identities

```powershell
./scripts/create-identities.ps1 -OboUamiPrincipalId <gateway-uami-principal-id>
```

Secrets are written only to `.secrets/`, which is git-ignored.

### 7. Gateway configuration, telemetry and alerts

```powershell
./gateway/configure-gateway.ps1
$env:RG='rg-entai-aigw-poc'; $env:GATEWAY='<gateway>'; $env:APP_INSIGHTS_NAME='<appi>'
./scripts/connect-telemetry.ps1
az deployment group create -g rg-entai-aigw-poc -n alerts -f infra/alerts.bicep -p logAnalyticsName=<law> notifyEmail=<dl>
```

### 8. Foundry agent

```powershell
python agent/create_agent.py
python agent/invoke_agent.py "What is the status of account 12345?"
```

Next, grant the agent's Entra Agent ID **AI Gateway Tools User** on `account-tools` and `foundry-iq`. Its ID is in `evidence/foundry-agent.json`.

**[Portal/User]** The first metrics question returns an `oauth_consent_request`. Open it and consent once; after that, Fabric IQ runs as that user through the gateway.

### 9. Publish to Microsoft 365 and connect Agent 365

**[Portal]** In the Microsoft 365 admin center:

1. Go to **Agents › Requests** and approve *Enterprise Knowledge Assistant* (**Publish to store**, All users).
2. Go to **Agents › Settings › Gateways**, consent, and turn on *Azure API Management service and Azure AI Gateway*.
3. Check **Agents › Tools › Registry › MCP servers**. It should list the four gateway servers with source **AI Gateway**.

### 10. Purview DSPM for AI

1. **Audit.** If the tenant is new, run `Enable-OrganizationCustomization` in Exchange Online PowerShell, wait until `Get-OrganizationConfig` shows `IsDehydrated: False`, then run `Set-AdminAuditLogConfig -UnifiedAuditLogIngestionEnabled $true`. You can also use Purview › Audit › *Start recording user and admin activity*. Hydration can take tens of minutes to reach every server; retry if you get `InvalidOperationInDehydratedContextException`.
2. **[Portal]** Purview › DSPM for AI › *Recommendations*: complete the collection-policy recommendations (*Secure interactions from enterprise AI apps* and the related items).
3. **Defender for Cloud.** Under Environment settings › subscription › AI services › Settings, turn on **Enable data security for AI interactions** (`AIPromptSharingWithPurview`).
4. **[Portal]** Foundry › **Manage › Compliance › Data security and governance**: turn on **Powered by Microsoft Purview**. This needs the Foundry Account Owner role.
5. Generate user-context agent traffic. Within 24 hours, verify it with `pwsh scripts/check_purview_audit.ps1 -Upn <admin UPN>` and in DSPM for AI › *Activity explorer*.

### 11. Run the evidence suites

See [§13](#13-run-the-tests).

## 13. Run the tests

```powershell
python orchestrator/assistant.py "What was revenue for account 12345 last quarter, and what do the latest account notes say about the change?"
python tests/run_poc_tests.py gateway answers security     # gateway controls + business workload
python tests/run_poc3.py                                   # integrated journey + identity correlation
python scripts/agent_inventory.py                          # agent governance inventory + coverage matrix
python scripts/finops_report.py                            # FinOps showback
```

Results are written to [`evidence/`](evidence): `test-results.md` / `.json`, `traces/`, `coverage_matrix.md`, `finops-report.md`, `poc3-correlation.json` and `agent-runs/`. The business questions and their expected answers are in [`tests/questions.json`](tests/questions.json).

## 14. Results

**45 / 45 tests pass.** Full table: [evidence/test-results.md](evidence/test-results.md). Detailed analysis: [docs/poc-results.md](docs/poc-results.md).

### Agent governance (6 / 6)

| ID | Test |
|---|---|
| A1 | Known agent visible with correct platform, identity and owner metadata |
| A2 | Missing agents explained (app-registration agents aren't Entra Agent IDs) |
| A3 | Governance action captured: submitted for tenant approval, plus lifecycle decommission |
| A4 | Coverage matrix: visible / gap / decommissioned / pending |
| A5 | Agent approved in the Microsoft 365 admin center and visible in the Agent 365 registry |
| A6 | All 4 gateway MCP servers inventoried in Agent 365 (source AI Gateway) |

### Gateway controls (17 / 17)

| ID | Test |
|---|---|
| B1 / B1b | Approved app calls an approved model via the gateway, and **can't bypass** it to Foundry directly |
| B2a–e | Marketing app denied `chat`; unregistered app denied; invalid and anonymous tokens rejected; marketing app denied MCP tools |
| B3 | MCP tool → Function returns a record (key held by the gateway) |
| B4a / B4b | Token limit → 429 per identity; MCP request limit → 429 |
| B5 | Cost attributable separately per client identity |
| B6a / B6b | Usage-spike alert fires; existing MCP server unaffected (regression) |
| M1 | Unapproved model name isn't routable |
| T1–T3 | Only allow-listed Fabric IQ tools published; blocked tool → `ToolNotAvailable`; unblock restores it |

### Integrated validation (6 / 6)

| ID | Test |
|---|---|
| C1 | Allowed journey: agent → gateway → Function + Foundry IQ → grounded answer |
| C2 | Denied journey: blocked tool refused; agent reports it; no data leak |
| C3 | Agent's Entra Agent ID appears automatically as the caller in gateway telemetry |
| C4 | Boundary matrix of what each system can see |
| C5 | Tool blocked in **Agent 365** → **enforced at runtime by the gateway** |
| C6 | Published agent answers the dual-source question end to end (Fabric IQ as the user + Foundry IQ, all via the gateway) |

### Business workload (16 / 16)

| ID | Test |
|---|---|
| D-Q01–Q10 | 10 business questions, including conflicting documents, a wrong executive estimate, an account without notes, a policy question and a restricted memo request |
| D4a | RLS: restricted user sees only Central accounts; 12345 hidden |
| D4b | Unauthorized app can't reach Fabric IQ or Foundry IQ |
| D4c | App-only token can't read Fabric metrics (OBO required) |
| D4d | Restricted memo is never retrieved |
| D5a / D5b | One source unavailable → transparent partial answer, no invented numbers |

**Open item (not a test failure):** Purview enablement is complete (see [§11](#11-agent-365-and-purview)). The pending part is the arrival of AI interaction records in Audit and DSPM for AI, which Microsoft documents as taking up to 24 hours.

## 15. Answers to the five architecture questions

| # | Question | Answer |
|---|---|---|
| 1 | Can an existing API Management deployment serve as the AI gateway? | **Yes, but the strategic target is Azure AI Gateway (GA)**: the former AI Gateway tier of API Management, now a standalone product with an AI-only roadmap. Keep API Management for classic APIs and move AI APIs with the documented `migrate-apim` plugin, which is additive. |
| 2 | Can it govern both model and MCP traffic? | **Yes, proven.** Alias-only routing, per-alias and per-server RBAC, token, cost and request limits, tool allow and block lists, and backend credentials held by the gateway. |
| 3 | Can apps using Claude route through it? | **Yes, for configurable clients.** The gateway exposes OpenAI-compatible and **Anthropic Messages** APIs plus MCP endpoints. Claude SaaS traffic that isn't pointed at the gateway isn't intercepted. |
| 4 | Can we attribute token usage and cost to apps and teams? | **Yes, proven, as estimates.** Caller claims plus per-call cost telemetry plus an ownership register give showback by app, team and model. |
| 5 | How does it complement Agent 365 and Purview? | **Clear separation, with a native link.** Agent 365 owns inventory, ownership, lifecycle and tool policy decisions. The gateway owns runtime enforcement, telemetry and cost, and **enforces Agent 365 tool blocks**. Purview owns data-security posture. Agent identity correlates automatically. |

## 16. Platform findings and lessons learned

1. **Agent 365 ↔ AI Gateway is native for MCP governance.** Tenant consent gives discovery plus tool blocks that the gateway enforces. Telemetry and cost don't flow into Agent 365.
2. **Foundry `UserEntraToken` doesn't support custom MCP URLs.** For per-user access to gateway-fronted tools, use **OAuth identity passthrough**, as this POC does.
3. **Gateway OBO requires a user token.** App-only tokens fail on Fabric IQ. That's desirable, because metrics are never read without a user context.
4. **Attribution granularity.** Foundry prompt-agent *model* calls are attributed to the project managed identity, while *tool* calls are attributed to the agent identity. For per-agent model chargeback, use one project per cost owner.
5. **Declare every gateway identity in IaC.** Redeploying with only `SystemAssigned` silently removed the OBO identity and broke Fabric IQ.
6. **Direct Lake defaults to SSO.** A fixed-identity connection keeps model RLS authoritative for testing. RLS *membership* isn't carried by item definitions.
7. **Enterprise policy realities.** Storage public access was forced off, so the Function needed VNet, private endpoints and identity-based storage. AI Search capacity was constrained in one region. MFA was enforced for every user.
8. **Purview audit activation** depends on tenant (Exchange Online) initialization. In a new tenant, `Enable-OrganizationCustomization` can fail for days and then succeed; after that, `Set-AdminAuditLogConfig` keeps failing with a "dehydrated" error for roughly 45 minutes while the change replicates. Audit records can take hours more to appear. Turn it on on day one.
9. **Token metrics need claims on the metrics signal.** The default exporter only adds them to logs and traces.
10. **Start with ground truth.** Run DAX yourself before judging the agent; "numbers match exactly" is the acceptance criterion.

## 17. Cost of the POC footprint

These are estimates at list prices; verify before quoting.

| Component | Basis | Approx. monthly |
|---|---|---|
| Azure AI Gateway | Free ≤ 10k requests / subscription / month; $500 / gateway / month above (paid billing from 1 Jan 2027) | $0 (POC) / $500 (prod) |
| Foundry models | Pay-per-token | < $5 at POC volumes |
| Azure AI Search Basic | 1 SU | ≈ $75 |
| Azure Functions Flex Consumption | Executions | < $1 |
| Private endpoints ×3 + VNet | Per endpoint-hour | ≈ $22 |
| Log Analytics / App Insights / Monitor workspace | Ingestion | ≈ $5–15 |
| Fabric capacity | Existing F64 (shared) | $0 incremental |

## 18. Recommendation and production next steps

1. **Pilot** Azure AI Gateway as the single model and MCP entry point for one business unit. Route all new agents through aliases and gateway MCP URLs.
2. **Make agent identity mandatory.** Build agents as Foundry / Entra Agent ID agents and publish them through the approval queue.
3. **Connect Agent 365 to the gateway** and make tool block decisions in Agent 365.
4. **FinOps:** an ownership register, per-identity token limits and cost budgets, and monthly showback reconciled with Cost Management.
5. **Data access:** metrics from certified semantic models via Fabric IQ (OBO + RLS); documents via Foundry IQ; add document-level permission trimming next.
6. **Still to validate before production:**
    - the Claude client(s) in use;
    - Purview DSPM for AI reports and Activity explorer entries for the agent (enablement done; records pending), plus PAYG-based DLP policies if required;
    - Private Link / VNet integration (preview);
    - multi-region gateway resilience;
    - Content Safety on chat aliases.

## 19. Diagrams, blogs and readout

| Asset | Path |
|---|---|
| Architecture diagram for this POC (PNG / PDF / HTML source) | [docs/architecture-diagram/](docs/architecture-diagram) (`Enterprise_AI_Gateway_Architecture.*`) |
| Public reference architecture diagram | [docs/architecture-diagram/](docs/architecture-diagram) (`Enterprise_AI_Control_Plane_Reference_Architecture.*`) |
| Blog: hands-on validation | [docs/blog/blog.md](docs/blog/blog.md) |
| Blog: reference architecture (public audience) | [docs/blog-reference-architecture/blog.md](docs/blog-reference-architecture/blog.md) |
| Executive readout (Word) | [docs/Enterprise_AI_Gateway_POC_Readout.docx](docs/Enterprise_AI_Gateway_POC_Readout.docx) |
| Demo script | [docs/demo-script.md](docs/demo-script.md) |

## 20. Repository layout

```
infra/         main.bicep (platform), telemetry.bicep (OTLP exporter), alerts.bicep
gateway/       configure-gateway.ps1: providers, aliases, policies, MCP servers, allow-lists, RBAC
functions/     account-status/: Function + OpenAPI template (published as an MCP tool by the gateway)
data/          generate_data.py, fabric/*.csv, documents/*.md, documents-restricted/ (canary), expected_answers.json
fabric/        build_fabric.py (lakehouse + Direct Lake model + RLS), set-rls-members.ps1
foundry-iq/    build_knowledge_base.py
agent/         create_agent.py (connections + prompt agent), invoke_agent.py
orchestrator/  assistant.py (reference dual-source orchestrator, numeric guard), mcp_client.py
tests/         questions.json, run_poc_tests.py, run_poc3.py
scripts/       create-identities.ps1, connect-telemetry.ps1, agent_inventory.py, finops_report.py, kql.py
evidence/      test results, traces, coverage matrix, FinOps report, correlation, gateway config export, agent runs
docs/          architecture, runbook, demo script, results, readout, diagrams, blogs
```

## 21. Reuse for another customer

1. Change `prefix`, regions and the model list in `infra/main.bicep` parameters.
2. Replace the facts in `data/generate_data.py` and the documents in `data/documents/*.md` with the customer's synthetic scenario, then update `tests/questions.json`.
3. Update the ownership register in `scripts/finops_report.py` and the expected agents in `scripts/agent_inventory.py`.
4. Re-run [§12](#12-deploy-it-yourself-step-by-step) and [§13](#13-run-the-tests).

## 22. Clean up

```powershell
az group delete -n rg-entai-aigw-poc --yes
# Fabric: delete the lakehouse, the semantic model and the fixed-identity connection
# Entra: delete apps entai-* and the test user
# Microsoft 365 admin center: remove the published agent; disconnect the gateway in Agents › Settings › Gateways
```

---

**Security note:** secrets live only in `.secrets/` (git-ignored); the repository contains no keys or connection strings. All business data is synthetic.
**Attribution:** gateway telemetry, policy and Bicep patterns are adapted from the MIT-licensed [Azure/aigateway](https://github.com/Azure/aigateway) labs. Icons are the official Microsoft Azure, Fabric and Entra architecture icons.
