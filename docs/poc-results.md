# POC results, findings and recommendation

**Status (2026-12-14):** 45 of 45 acceptance tests pass, including the admin-portal steps (agent approval, Agent 365 gateway
consent, Agent 365 → gateway tool block, RLS membership, Fabric IQ OAuth consent).

**Update (2026-12-18):** Purview enablement is complete: the tenant is hydrated, unified audit is on, the DSPM for AI collection
policies are completed, Defender's *data security for AI interactions* is on, and Foundry's *Powered by Microsoft Purview* is on.
What's still pending is the arrival of AI interaction records in Audit and DSPM for AI, which can take up to 24 hours (see §3,
finding 8). Full results: [../evidence/test-results.md](../evidence/test-results.md).

## 1. Answers to the five validation questions

| # | Question | Answer from this POC | Evidence |
|---|---|---|---|
| 1 | Can the existing API Management deployment serve as the AI Gateway? | **Yes, but the strategic target is Azure AI Gateway** (GA Nov 2026, `Microsoft.ApiManagement/aigateways`). It is the former *AI Gateway tier of APIM*, now a standalone product with a fully managed AI-only roadmap: model aliases, MCP federation, OpenAPI→MCP, token/cost limits, Entra RBAC, OBO, OTel cost telemetry and native Agent 365 integration. Existing APIM v2 tiers still work for MCP inventory/blocking with Agent 365, but lack tool-level blocking, tool activity observability and tool threat protection. A migration skill/CLI (`migrate-apim`) exists. Recommended: keep APIM for classic APIs, adopt AI Gateway for model + MCP traffic. | `docs/architecture.md`, gateway config in `evidence/gateway-config/` |
| 2 | Can it govern both model API requests and MCP tool access? | **Yes – proven.** Models: only published aliases route (unknown model → 404), alias-level RBAC (403), token limit (429), daily cost budget. MCP: per-server RBAC (403), static tool allow-lists (non-listed tools hidden), tool blocking (`ToolNotAvailable`), per-server request-rate limit (429), backend credentials held by the gateway. | B1–B4, M1, T1–T3 |
| 3 | Can applications using Claude route supported requests through the gateway? | **Yes for configurable clients.** AI Gateway exposes an OpenAI-compatible endpoint *and* the Anthropic Messages API, and any MCP client can use the gateway MCP URLs. Claude-based apps/agents that let you set base URL + MCP URL are governed identically to the Foundry agent here. Claude SaaS traffic that is not pointed at the gateway is **not** intercepted. (This POC substituted a Foundry GPT agent for Claude per the agreed plan; adding an Anthropic provider is a configuration change: `az aigateway model-provider create --kind Custom` + alias.) | `docs/architecture.md` §5 |
| 4 | Can token usage and estimated cost be attributed to apps or teams? | **Yes – proven.** Every call carries caller claims (`oid`, `appid`, `azp`, `tid`) into logs, traces and metrics; the gateway emits per-call estimated cost and token metrics. Mapping identities to an ownership register yields showback by app/team/cost center. Budgets are enforceable per identity. Figures are estimates, not invoice reconciliation. | B5, `evidence/finops-report.md` |
| 5 | How does this complement Agent 365 and Purview without duplication? | **Clear separation, with one native link.** Agent 365 / Entra Agent ID = *which agents exist, who owns them, lifecycle, MCP tool policy decisions*. AI Gateway = *runtime enforcement + telemetry + cost* for traffic routed through it, and it **enforces Agent 365 MCP block decisions natively**. Purview DSPM for AI = *data-security posture and risk of AI interactions*. The agent's Entra Agent ID appears automatically as the caller in gateway telemetry, so the layers correlate without custom code. Gateway cost metrics do not flow into Agent 365 analytics automatically. | C1–C4, A1–A4, `evidence/poc3-correlation.json` |

## 2. Acceptance gates

### POC 1 – Agent 365 / Entra Agent ID inventory  → **PASS (with documented portal steps)**

| Test | Result | Evidence |
|---|---|---|
| A1 Known agent visible with platform, identity, owner | PASS | `enterprise-knowledge-assistant` → Entra Agent ID `<agent-object-id>`, owner metadata `platform-ai-team` |
| A2 Missing agents explained | PASS | Custom app-registration "agents" are not Entra Agent IDs → invisible to Agent 365 by design (root cause of the "missing agents" report pattern). Remediation: create them as Foundry/Agent ID agents or publish; meanwhile govern them at the gateway by `appid`. |
| A3 Governance action | PASS | Agent published with `publishScope=Tenant` → admin approval queue (`evidence/m365-publish.json`); three test agents decommissioned → identities 20→17, blueprints 16→13 |
| A4 Coverage matrix | PASS | `evidence/coverage_matrix.md` (17 agent identities across 6 Foundry projects) |
| A5 Agent approved | PASS | Published to store, available to All users, default Agent 365 security template (Purview Audit, DSPM for AI, Defender) |
| A6 Gateway MCP inventory | PASS | Gateway consent connected; all 4 MCP servers listed in Agent 365 › Tools with source **AI Gateway** |

### POC 2 – AI Gateway enforcement + FinOps  → **PASS (16/16)**

| Test | Result | Key evidence |
|---|---|---|
| B1 / B1b allowed model; no bypass | PASS | 200 via gateway with `x-ms-served-model`, cost headers; same app → Foundry directly = 401 (local auth disabled, no role) |
| B2a–e denials | PASS | 403 alias not granted · 403 no role · 401 invalid token · 401 anonymous · 403 tools without Tools role |
| M1 unapproved model | PASS | `404 model_not_found: 'gpt-5.4-pro' is not a known model alias` |
| B3 MCP → Function | PASS | OpenAPI-derived tool `accounts_get_account_status` returns the synthetic record; function key never leaves the gateway |
| T1–T3 tool governance | PASS | non-allow-listed `GetReportMetadata` hidden; blocked tool → `ToolNotAvailable`; unblock restores |
| B4a / B4b limits | PASS | `429 Token limit is exceeded. Try again in 12 seconds.`; MCP rate limit 429 after 10 calls/min |
| B5 FinOps attribution | PASS | finance app $0.006751 / marketing app $0.003312 / agent project $0.029784 / orchestrator user $0.235140 (estimates) |
| B6a spike alert | PASS | `aigw-usage-spike-per-caller` fired Sev2 at 06:23:50 UTC |
| B6b regression | PASS | pre-existing `learn` MCP server unaffected by new policies |

### POC 3 – Connected agent + gateway  → **PASS (6/6)**

| Test | Result | Evidence |
|---|---|---|
| C1 allowed journey | PASS | Foundry agent → gateway (model via project MI, tools via agent identity) → Function + Foundry IQ → grounded answer |
| C2 denied journey | PASS | Tool blocked at gateway (same control Agent 365 writes) → agent states the tool is unavailable; no data leaked |
| C3 identity mapping | PASS | **Automatic**: agent Entra Agent ID `<agent-object-id>` is the `oid` on gateway `execute_tool` logs; model calls carry the project MI `<project-mi-object-id>` |
| C4 boundary matrix | PASS | `evidence/poc3-correlation.json` |
| C5 Agent 365 → gateway enforcement | PASS | Tool disabled in **Agent 365 admin center** → gateway `blockList` updated → runtime `ToolNotAvailable`; re-enabled → restored |
| C6 published agent end to end | PASS | Fabric IQ (OAuth passthrough as user, via gateway) + Foundry IQ → `$837,357.38` with 5 cited notes |

### POC 4 – Dual-source assistant (Fabric IQ + Foundry IQ)  → **PASS (16/16)**

| Test | Result | Evidence |
|---|---|---|
| D1 structured accuracy | PASS | `$837,357.38` (Q3) vs `$977,571.68` (Q2), `-14.34%` – identical to independent DAX baseline and `data/expected_answers.json` |
| D2 document grounding | PASS | Citations `[NOTE-12345-2026-10-05]` etc. with publish dates; facts vs interpretations separated |
| D3 cross-source | PASS | 10/10 representative questions pass (incl. conflicting notes, AE "roughly 25%" discrepancy flagged, account without notes) |
| D4a RLS restricted user | PASS | Restricted user sees only Central accounts (56789, 11223, 89012, 23456); 12345 hidden |
| D4b–D4d | PASS | unauthorized app 403 on Fabric IQ and Foundry IQ; app-only token cannot use the OBO Fabric path; restricted memo canary never retrieved |
| D5a/b failure handling | PASS | Fabric IQ down → no invented metric; Foundry IQ down → metric returned, explanation gap stated |
| Numeric guard | PASS | every $ / % in answers traced to Fabric IQ results or quoted from a cited document |
| D6 compatibility | Documented | §3 below |

## 3. Platform findings (important for production planning)

1. **Agent 365 ⇄ AI Gateway is now native for MCP governance** (since GA): one tenant consent lets Agent 365 discover gateway MCP servers and block servers/tools; the gateway enforces it. The earlier assumption "no automatic integration" applies only to *telemetry/cost* flowing into Agent 365.
2. **Foundry `UserEntraToken` does not support custom MCP URLs** (allow-list of Microsoft endpoints). For per-user access to gateway-fronted tools use **OAuth identity passthrough** (implemented: `gw-fabric-iq-oauth`, one-time consent per user) or `AgentOnBehalfOfUser` (preview; requires the AgentBlueprint endpoint scheme).
3. **Gateway OBO requires a user token.** App-only tokens fail on the Fabric IQ server (502) – desirable: metrics are never read without a user context.
4. **Model calls from Foundry prompt agents are attributed to the project managed identity**, tool calls to the agent's own identity. For per-agent model chargeback, use one project per cost owner or hosted agents calling the gateway with the agent identity.
5. **Gateway redeploys must declare all identities.** A Bicep redeploy with only `SystemAssigned` silently removed the OBO UAMI (502 on Fabric IQ). `infra/main.bicep` now declares both.
6. **Direct Lake defaults to SSO**, which blocks `executeQueries` impersonation. Binding the model to a fixed-identity connection keeps model RLS authoritative and enables impersonation tests. RLS role *membership* is not carried by item-definition APIs.
7. **Enterprise policy realities:** storage public access forced off (Function needed VNet + private endpoints + identity-based storage); AI Search capacity constrained in one region (redeployed to another); MFA enforced for all users (no ROPC tests).
8. **Purview Audit activation** first failed in this sandbox (Purview 500; Exchange `Enable-OrganizationCustomization` →
   `Maximum retry count reached` because the tenant was still dehydrated). On 2026-12-18 `Enable-OrganizationCustomization`
   succeeded. `Set-AdminAuditLogConfig -UnifiedAuditLogIngestionEnabled $true` then kept failing with a "dehydrated" error
   for about 45 minutes while the change replicated, and succeeded at 21:30 UTC. Defender `AIPromptSharingWithPurview` and
   Foundry *Powered by Microsoft Purview* are on. AI interaction records were not yet searchable 90 minutes after
   opt-in; verify with `scripts/check_purview_audit.ps1`.
9. **Token metrics need claims on the metrics signal** – the default exporter only adds `appid`/`azp` to logs/traces.

## 4. Cost of the POC footprint (estimates, list prices, verify before quoting)

| Component | Basis | Approx. monthly |
|---|---|---|
| Azure AI Gateway | Free ≤ 10k requests/subscription/month; $500/gateway/month above (paid billing from 1 Jan 2027) | $0 (POC) / $500 (prod) |
| Foundry models | Pay-per-token (gpt-5-mini, gpt-5-nano, embeddings) | < $5 at POC volumes |
| Azure AI Search Basic (Foundry IQ) | 1 SU | ≈ $75 |
| Azure Functions Flex Consumption | executions + always-ready 0 | < $1 |
| Private endpoints ×3 + VNet | per endpoint-hour | ≈ $22 |
| Log Analytics / App Insights / Azure Monitor workspace | ingestion | ≈ $5–15 |
| Fabric capacity | Existing F64 (shared) | $0 incremental |

## 5. Recommendation

1. **Pilot** Azure AI Gateway as the single model + MCP entry point for one business unit; route all new agents through aliases and gateway MCP URLs; keep APIM for non-AI APIs and plan `migrate-apim` for AI APIs already on APIM.
2. **Make agent identity mandatory:** build agents as Foundry / Entra Agent ID agents; publish through the approval queue; treat app-registration "agents" as a gap to remediate.
3. **Connect Agent 365 to the gateway** (tenant consent) and use Agent 365 for tool block decisions; keep gateway allow-lists static so per-tool policy works.
4. **FinOps:** ownership register (identity → app → team → cost center), per-identity token limits + cost budgets, monthly showback from gateway telemetry.
5. **Data access:** keep metrics on certified semantic models via Fabric IQ with OBO (RLS), documents via Foundry IQ knowledge bases; extend to document-level ACLs (Foundry IQ permission trimming) next.
6. **Still to validate before production:** Claude client(s) actually used (base URL + MCP config), Purview DSPM for AI reports for the agent, private networking for the gateway (Private Link preview), multi-region gateway resilience, and the interactive D4a run.
