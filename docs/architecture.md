# Architecture – Enterprise AI Gateway & Governance POC

> Reusable, customer-neutral reference. All data is synthetic. Resource names use the `entai` prefix.

## 1. One-sentence architecture

**Azure AI Gateway** is the runtime enforcement point for every configured model and MCP tool call; **Microsoft Foundry Agent Service** runs the
governed assistant; **Fabric IQ** (Power BI / Fabric semantic model over MCP) supplies authoritative metrics as the signed-in user;
**Foundry IQ** (Azure AI Search knowledge base over MCP) supplies cited document evidence; **Microsoft Entra Agent ID / Agent 365** governs
which agents and MCP servers exist and who owns them; **Azure Monitor** holds the gateway's telemetry for observability and FinOps.

## 2. Deployed topology

```mermaid
flowchart TB
  subgraph Clients["Callers (identities)"]
    U["Business user<br/>(Entra user, MFA)"]
    AG["Foundry agent<br/>enterprise-knowledge-assistant<br/>(Entra Agent ID)"]
    OR["Custom orchestrator<br/>(user-delegated)"]
    W1["Workload app: finance-assistant<br/>(AI Gateway User)"]
    W2["Workload app: marketing-chat<br/>(Models User on chat-economy only)"]
    W3["Unregistered app<br/>(no role)"]
  end

  subgraph GW["Azure AI Gateway  (Microsoft.ApiManagement/aigateways)"]
    AUTH["Entra auth + AI Gateway RBAC<br/>(Models User / Tools User / User)"]
    MOD["Model aliases<br/>chat → gpt-5-mini<br/>chat-economy → gpt-5-nano<br/>embeddings → text-embedding-3-small"]
    MCP["MCP servers (static allow-lists)<br/>account-tools · foundry-iq · fabric-iq · learn"]
    POL["Policies<br/>token limits · cost budgets · request-rate limits<br/>tool block list · server access"]
    TEL["OpenTelemetry exporter<br/>(caller claims: tid, oid, appid, azp)"]
  end

  subgraph BE["Approved backends (no caller holds a backend credential)"]
    F["Microsoft Foundry account<br/>gpt-5-mini · gpt-5-nano · embeddings<br/>(local auth disabled; gateway MI = Foundry User)"]
    FN["Azure Function (Flex, VNet-integrated)<br/>Account Status API → OpenAPI→MCP<br/>(key injected by gateway)"]
    KB["Foundry IQ knowledge base<br/>enterprise-kb (Azure AI Search)<br/>(gateway MI = Search Index Data Reader)"]
    PBI["Fabric IQ / Power BI remote MCP<br/>Enterprise Revenue Model (Direct Lake + RLS)<br/>(gateway OBO as the signed-in user)"]
  end

  subgraph OPS["Observability & FinOps"]
    AI["Application Insights + Log Analytics<br/>OTelSpans / OTelLogs (cost per call)"]
    PROM["Azure Monitor workspace (Prometheus)<br/>token usage + cost metrics"]
    ALR["Scheduled query alerts<br/>usage spike · repeated denials"]
  end

  subgraph GOV["Management plane (not inline)"]
    A365["Agent 365 / Entra Agent ID<br/>agent inventory · owners · lifecycle<br/>MCP server + tool block policies"]
    PUR["Purview DSPM for AI<br/>AI posture & risk"]
  end

  U --> OR & AG
  AG -- "model: project MI<br/>tools: agent identity / user OAuth" --> AUTH
  OR -- "user token" --> AUTH
  W1 & W2 & W3 --> AUTH
  AUTH --> MOD & MCP
  POL -. enforces .- MOD & MCP
  MOD --> F
  MCP --> FN & KB & PBI
  TEL --> AI & PROM --> ALR
  A365 -. "discovers MCP servers; block → gateway enforces" .-> MCP
  A365 -. "agent identity" .- AG
  PUR -. posture .- AG
```

## 3. Request flow – the dual-source business question

```mermaid
sequenceDiagram
  autonumber
  actor User as Business user
  participant A as Assistant (Foundry agent / orchestrator)
  participant G as Azure AI Gateway
  participant M as gpt-5-mini (Foundry)
  participant P as Fabric IQ (Power BI MCP)
  participant K as Foundry IQ KB
  User->>A: "Revenue for account 12345 last quarter, and what do the notes say?"
  A->>G: chat (alias "chat") + tool definitions
  G->>M: managed identity, token-limit + budget checked
  M-->>A: tool calls: query_fabric_metrics, search_enterprise_documents
  A->>G: tools/call fabriciq_ExecuteQuery (fixed DAX template)
  G->>P: Entra on-behalf-of the user (RLS applies)
  P-->>A: $837,357.38 vs $977,571.68 (-14.34%)
  A->>G: tools/call foundryiq_knowledge_base_retrieve
  G->>K: gateway managed identity
  K-->>A: NOTE-12345-2026-10-05, -08-22, -09-30, -07-18 passages
  A->>G: chat (final synthesis)
  A-->>User: Metrics (Fabric IQ) · What the documents say (Foundry IQ, cited) · Gaps & caveats
  Note over G: Every call logged with caller oid/appid, alias, tool, status, latency, estimated cost
```

## 4. Identity model

| Boundary | Mechanism | Secret? |
|---|---|---|
| App/agent → gateway | Entra token (audience `https://ai.gateway.azure.com`) + AI Gateway RBAC at alias / MCP server / workspace scope | No |
| Foundry project → gateway models | Project connection `ApiManagement`, `ProjectManagedIdentity` | No |
| Foundry agent → gateway tools | `AgenticIdentityToken` (agent's own Entra Agent ID) for shared tools; custom OAuth passthrough (user) for Fabric IQ | OAuth client secret in project connection only |
| Gateway → Foundry models | Gateway system MI = **Foundry User** | No |
| Gateway → Foundry IQ | Gateway system MI = **Search Index Data Reader** | No |
| Gateway → Fabric IQ | `tokenExchange / entraOnBehalfOf`: gateway UAMI federated to a token-exchange app with admin-consented `Dataset.Read.All` | No |
| Gateway → Azure Function | Function key stored as gateway header credential (never in apps) | Yes (gateway-held) |
| Semantic model → Lakehouse | Direct Lake fixed identity (dedicated read-only service principal) so model RLS is authoritative | SP secret in Fabric connection |

## 5. What connects automatically vs. what needs integration

| Relationship | Status (validated in this POC) |
|---|---|
| Agent 365 ⇄ AI Gateway MCP servers | **Native** after tenant consent: Agent 365 inventories gateway MCP servers/tools and can block them; the gateway enforces the block on every call. |
| Foundry agent identity ⇄ gateway telemetry | **Automatic**: tool calls carry the agent's Entra Agent ID (`oid`) into gateway logs (POC 3, test C3). |
| Foundry model calls ⇄ gateway | Attributed to the **project** managed identity (all agents in a project share it for models). |
| Gateway token/cost metrics → Agent 365 analytics | **Not automatic** – correlate in Azure Monitor by identity. |
| Foundry `UserEntraToken` → custom gateway MCP URL | **Not supported** (allow-listed Microsoft endpoints only) – use OAuth identity passthrough or `AgentOnBehalfOfUser`. |
| Claude / third-party SaaS clients | Only traffic explicitly pointed at the gateway (model alias or MCP URL) is governed. |
