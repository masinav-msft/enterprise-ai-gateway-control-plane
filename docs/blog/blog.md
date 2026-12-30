# From gateway to governance: an end-to-end Azure AI Gateway proof of concept with Foundry, Fabric IQ, Foundry IQ, Agent 365 and Purview

*How we validated an enterprise AI control plane, one governed entry point for models and MCP tools, on real services and with test evidence.*

---

## TL;DR

- **Azure AI Gateway** is now generally available ([announcement](https://techcommunity.microsoft.com/blog/integrationsonazureblog/azure-ai-gateway-is-now-generally-available-ship-faster-stay-in-control/4572644)). We used it as the single runtime entry point for every model call and every MCP tool call made by agents and apps.
- A **Microsoft Foundry agent** answered one business question from two governed sources in a single response:
    - **Fabric IQ** supplied the metrics.
    - **Foundry IQ** supplied cited documents.
    - Every call went through the gateway.
- **Agent 365** showed the agent and the gateway's MCP servers in one inventory. Disabling a tool in Agent 365 was **enforced at runtime by the gateway**.
- Gateway telemetry gave us **per-request traces, denied-request evidence, cost estimates by team, and alerts**.
- 45 of 45 test cases passed. **Purview DSPM for AI** is now fully enabled; its interaction reports were still populating when we wrote this, and we say so below.

![Reference architecture](images/01-architecture.png)

---

## The problem: 50 agents, 50 ways to reach a model

Picture an enterprise with dozens of AI agents built by different teams:

- Some call frontier models directly.
- Some use Microsoft Foundry.
- Some reach enterprise data through MCP servers that someone stood up last quarter.

Each team brings its own keys, its own rate limits (or none), and its own logging (or none).

IT and security leaders keep asking the same five questions:

| # | Requirement | What they want |
|---|---|---|
| 1 | **Model governance** | Control which models applications can call. |
| 2 | **MCP governance** | Control which MCP servers and tools agents can use. |
| 3 | **Security** | Enforce authentication, authorization, rate limits and access policies. |
| 4 | **Observability** | Know which app made which request, plus usage, failures and latency. |
| 5 | **FinOps** | Attribute token consumption and estimated cost to an app, team or model. |

The goal isn't to slow developers down. It's to let them use different models and agents **without AI usage becoming fragmented and uncontrolled**.

We built a proof of concept (POC) to test that on real services, not slides.

## Three complementary control layers

There is no single product that does everything here, and nobody should pretend otherwise. Three layers each own a different question:

| Layer | Answers | In this POC |
|---|---|---|
| **Azure AI Gateway** | *What requests are allowed at runtime?* | Model aliases, MCP servers, Entra ID role-based access, token and cost limits, request-rate limits, tool block lists, OpenTelemetry. |
| **Microsoft Agent 365** | *Which agents and tools exist, and who owns them?* | Agent registry, tool registry, publishing, lifecycle. |
| **Microsoft Purview** (DSPM for AI) | *What is our AI data-security posture?* | Posture and risk visibility. It depends on unified audit. |

One sentence I now use with customers:

> *Agent 365 governs which agents exist and who owns them. Azure AI Gateway controls the model and MCP requests those agents are configured to send. Purview adds data-security posture. The POC shows how they complement each other, and where integration still requires configuration.*

## The business scenario: one question, two sources, one answer

A business user asks:

> **"What was revenue for account 12345 last quarter, how did it change versus the prior quarter, and what do the latest customer documents say about why?"**

Answering it requires:

- **Governed numbers** from a Power BI / Fabric semantic model, queried through **[Fabric IQ](https://learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp)** as the signed-in user, so row-level security (RLS) still applies.
- **Document evidence** (account notes, segment reports) from a **Foundry IQ** knowledge base on Azure AI Search.
- **One assistant** that combines them, cites its sources, and keeps *measured facts* apart from *explanations*.

The original design used Claude as the conversational model. For a fully Microsoft-native POC, we used a **Microsoft Foundry Agent Service** prompt agent backed by GPT-5 mini. The gateway pattern is model-agnostic: any app or agent that lets you configure its endpoint can be pointed at the gateway in the same way.

> **Acceptance bar:** the POC passes only when *one* question needs *both* sources and produces *one* accurate answer. Two separate answers from two separate agents doesn't count.

## What we built

All data in the POC is synthetic.

| Component | Purpose |
|---|---|
| **Azure AI Gateway** | The single runtime endpoint. It holds three model aliases and four MCP servers. |
| **Microsoft Foundry** | Hosts the agent, the approved model deployments, and the agent's gateway connection. Local (key) auth is disabled. |
| **Fabric** | A lakehouse (account, date and product dimensions plus a revenue fact table) and a Direct Lake semantic model. The model has *Revenue*, *Revenue Prior Quarter* and *Revenue QoQ %* measures plus RLS roles. |
| **Foundry IQ** | A knowledge base over an Azure AI Search index (`enterprise-docs`) with semantic ranking. |
| **Account Status API** | An existing REST API on Azure Functions (VNet-integrated, private endpoints). The gateway exposes it to agents as an MCP server, converting OpenAPI to MCP. |
| **Observability** | Application Insights and Log Analytics for traces and logs, managed Prometheus for token metrics, and two log-alert rules. |
| **Agent 365** | The agent is published to the org, and the gateway is connected so its MCP servers appear in the tool registry. |

Everything except the Microsoft 365 and Purview configuration is deployed with **Bicep** and a handful of PowerShell and Python scripts. That makes the POC repeatable for the next customer.

## POC 2: the gateway as the enforcement point

### Model governance: apps call an alias, not a model

| Alias | Backend model | Who may call it |
|---|---|---|
| `chat` | gpt-5-mini | Finance assistant, Foundry agent |
| `chat-economy` | gpt-5-nano | Marketing chat (its *only* model) |
| `embeddings` | text-embedding-3-small | Platform |

Applications never hold a backend credential. The gateway reaches Foundry with its own **managed identity**, so the platform team can swap the model behind an alias without touching application code.

We tested that an **unapproved model name isn't routable**, and that an app **can't bypass the gateway** to call Foundry directly.

### Security: Entra ID everywhere, least privilege per alias and server

AI Gateway roles (*User*, *Models User*, *Tools User*) are scoped to a gateway, a single alias or a single MCP server. In the POC:

| Caller | Result |
|---|---|
| Finance assistant app | ✅ Models and MCP tools |
| Marketing chat app | ✅ `chat-economy` only · ❌ denied `chat` · ❌ denied MCP tools |
| Unregistered app | ❌ denied (no role) |
| Invalid or anonymous token | ❌ rejected |
| Foundry agent identity (Entra Agent ID) | ✅ Tools User on the account-tools and Foundry IQ servers |

### Policies: cost, tokens and requests, per caller identity

![Gateway policies](images/02-gateway-policies.png)

| Policy | Scope |
|---|---|
| **$25 / day** cost limit | Whole gateway |
| **$10 / day** cost limit | `chat` alias |
| **40,000 tokens / min** | `chat` |
| **3,000 tokens / min** | `chat-economy` |
| **300 requests / min** | Whole gateway |
| **60 requests / min** | Fabric IQ and Foundry IQ MCP servers |
| **10 requests / min** | Account Status MCP server |

Token limits and MCP request limits each returned **HTTP 429** independently when exceeded. A pre-existing MCP server kept working after the new policies were added (regression test).

### MCP governance: allow-listed tools, identity passthrough

The Fabric IQ server is the most interesting one:

- The gateway calls the Fabric/Power BI remote MCP endpoint with **OAuth on behalf of the signed-in user**, so Power BI RLS is enforced by Fabric itself.
- Only three tools are published: `ExecuteQuery`, `GetSemanticModelSchema` and `GenerateQuery`. Anything else the backend offers stays hidden.

![Fabric IQ MCP server in Azure AI Gateway](images/03-gateway-fabric-iq-mcp-server.png)

We verified two security properties:

- An **app-only token can't read Fabric metrics**; a signed-in user is required.
- A user mapped to a **restricted RLS role** (Central region) can't see account 12345, which sits in the East region.

## POC 4: one assistant, two governed sources

First we established ground truth. In Power BI's **DAX query view** (in *viewing* mode, so nothing is saved), we ran the reference query:

![DAX reference result](images/04-fabric-dax-reference-result.png)

| Quarter | Revenue |
|---|---|
| 2026-Q3 | **$837,357.38** |
| 2026-Q2 | $977,571.68 |

That is a **−14.34%** quarter-over-quarter change.

Then we asked the Foundry agent the same question. Its model is the gateway's `chat` alias. Its three MCP tools (`fabric_iq`, `foundry_iq`, `account_tools`) all point at **gateway endpoints, not at the backends**.

![Foundry agent dual-source answer](images/05-foundry-agent-dual-source-answer.png)

The agent returned **one** answer in three parts:

- **Metrics (Fabric IQ):** $837,357.38 vs $977,571.68, −14.34%. This exactly matches the DAX result.
- **What the documents say (Foundry IQ):** a July service outage, a contract amendment that reduced seats, and competitive pricing pressure. Each claim cites a specific note or report with its publish date.
- **Gaps and caveats:** an account executive's earlier "roughly 25%" estimate contradicts the closed-quarter figure. The agent flagged it and treated Fabric IQ as authoritative.

The agent also handled harder questions correctly. We ran ten scripted business questions, including these:

| Scenario | Expected behavior |
|---|---|
| Documents disagree | Highlight the disagreement and don't pick a side. |
| A user quotes a wrong number | Correct it from the governed metric. |
| A restricted board memo | Never retrieved, because it isn't in the knowledge base. |
| **Fabric IQ unavailable** | Transparent partial answer; no metric is invented. |
| **Foundry IQ unavailable** | The metric is still returned and the explanation gap is stated. |

## POC 3: proving the journey end to end

### One trace for the whole question

In **AI Gateway → Monitoring → Traces**, the question shows up as a single trace. It contains the `chat` model calls and the MCP calls to account-tools, Foundry IQ and Fabric IQ, along with every rate-limit policy evaluated on the way.

![Gateway trace of the agent's question](images/06-gateway-trace-of-the-question.png)

### Denied requests are evidence too

When the marketing app (no Tools role) called the Foundry IQ server, the gateway failed the request in the **inbound** stage with **`AuthorizationDenied`**. The request never reached the backend.

![Denied request](images/07-gateway-denied-request.png)

The **Policies** tab summarizes enforcement over the period: how many requests each policy type allowed and blocked, and how many caller identities were blocked.

![Policy enforcement summary](images/08-gateway-policy-enforcement.png)

### FinOps: showback by team from gateway telemetry

The gateway writes a per-call **estimated cost** and the caller's Entra claims (`appid` / `azp` / `oid`) to OpenTelemetry logs. A small KQL query plus an ownership register (owner, team and cost center for each identity) turns that into showback:

```kusto
let register = datatable(caller:string, application:string, team:string) [
  '<client-id-1>', 'Assistant orchestrator (signed-in user)', 'Finance Analytics',
  '<client-id-2>', 'Foundry agent project', 'Platform AI',
  '<client-id-3>', 'Finance assistant app', 'Finance Analytics',
  '<client-id-4>', 'Marketing chat app', 'Marketing Digital'];
OTelLogs
| where TimeGenerated > ago(7d)
| extend a = parse_json(Attributes)
| where isnotempty(a['azure.ai_gateway.client.token.cost'])
| extend caller = tostring(coalesce(a['azure.ai_gateway.identity.claims.azp'], a['azure.ai_gateway.identity.claims.appid']))
| summarize calls = count(),
            est_cost_usd = round(sum(todouble(a['azure.ai_gateway.client.token.cost'])), 4)
          by caller, model = tostring(a['gen_ai.response.model'])
| lookup register on caller
| project team, application, model, calls, est_cost_usd
| order by est_cost_usd desc
```

![FinOps showback in Log Analytics](images/09-log-analytics-finops-showback.png)

> These are **gateway estimates**, not an invoice reconciliation. Treat them as showback and anomaly signals, and reconcile with Cost Management for chargeback.

Token usage by caller, model and token type is also available as **managed Prometheus** metrics.

### Alerting on the same telemetry

Two scheduled-query alert rules are split by caller identity:

- **Usage spike:** more than 25 calls in 5 minutes from a single caller.
- **Repeated denials:** 401, 403 or 429 responses.

The spike rule fired during load testing and resolved on its own.

![Alerts](images/10-azure-monitor-alerts.png)

## POC 1: Agent 365, inventory meets runtime

The agent is published to the organization from the Microsoft 365 admin center. It appears in the **Agent 365 registry** with:

- Its platform (Microsoft Foundry) and publisher.
- Its channels (Microsoft 365 Copilot, Teams).
- Its **Entra agent ID**.
- The same three tools it uses through the gateway.

![Agent 365 registry](images/11-agent-365-registry.png)

The part that surprised a few architects in the room: **after we connected the gateway to Agent 365, all four gateway MCP servers appeared in the Agent 365 tool registry** with source "AI Gateway".

![Gateway MCP server in Agent 365](images/12-agent-365-gateway-mcp-tools.png)

We then **disabled a single tool in Agent 365**. The gateway's block list updated, and the agent's next call to that tool returned `ToolNotAvailable`. After we re-enabled the tool, calls succeeded again.

That is a real governance-to-runtime path, not just side-by-side dashboards.

**Correlation without custom code.** The agent's Entra agent ID appears as the caller identity in gateway tool telemetry, so the identity in the Agent 365 registry and the identity in the gateway traces are the same.

**What we did *not* assume.** Agent 365 doesn't reroute an agent's traffic through the gateway. The agent must be **configured** to call gateway endpoints, as ours was. The integration we validated covers MCP servers published through the gateway; model calls are governed by the gateway regardless.

## Purview: enabled, records pending

Purview DSPM for AI is designed to add AI data-security posture: sensitive data in prompts and responses, risky AI usage, and policy coverage. It [depends on unified audit](https://learn.microsoft.com/purview/dspm-for-ai-considerations#prerequisites-for-data-security-posture-management-for-ai) being active in the tenant.

In our sandbox tenant, audit activation first failed during tenant initialization. A few days later the tenant finished initializing, and we turned on every switch in the chain:
- unified audit;
- the DSPM for AI collection policies;
- Defender for Cloud's *Enable data security for AI interactions*;
- Foundry's **Manage › Compliance › Powered by Microsoft Purview**, which now reports "Purview is connected".

AI interaction records hadn't appeared in Audit search yet; Microsoft documents that this can take up to 24 hours. We're not showing an empty dashboard as evidence.

Lesson: **turn on audit on day one.** In a tenant where audit is already on, the whole chain is a configuration step. Without Purview pay-as-you-go billing, the Foundry integration is audit-only. Check the [supported AI apps and agents](https://learn.microsoft.com/purview/ai-agent-365#capabilities-supported) for your scenario.

## Results at a glance

| Area | Tests | Result |
|---|---|---|
| POC 1: Agent 365 inventory, publishing, gateway tool discovery | 6 | ✅ 6/6 |
| POC 2: model and MCP governance, security, limits, FinOps, alerts | 17 | ✅ 17/17 |
| POC 3: allowed and denied journeys, identity correlation, Agent 365 block enforced | 6 | ✅ 6/6 |
| POC 4: dual-source answers, RLS, unauthorized access, resilience | 16 | ✅ 16/16 |
| Purview DSPM for AI | — | ✅ Enabled end to end · ⏳ interaction records pending (up to 24 h) |

## Answers to the five architecture questions

1. **Can the existing API Management estate be the AI gateway?** Yes. API Management already has [AI gateway capabilities](https://learn.microsoft.com/azure/api-management/genai-gateway-capabilities), and Microsoft documents how to [move AI workloads to Azure AI Gateway](https://learn.microsoft.com/azure/ai-gateway/migrate-api-management). We used the GA Azure AI Gateway because of its AI-native experience: aliases, MCP servers, per-identity cost limits and built-in traces.
2. **Can it govern both model and MCP traffic?** Yes. One endpoint, one RBAC model and one policy set covered both. MCP servers can front remote MCP endpoints (Fabric IQ), knowledge bases (Foundry IQ), or existing REST APIs (OpenAPI to MCP).
3. **Can apps using other model vendors route through it?** If the app lets you configure its endpoint, yes: point it at the gateway and authenticate with Entra ID. Validate each vendor API shape you need.
4. **Can we attribute usage and cost to apps and teams?** Yes, as **estimates**: per-call cost and caller claims in telemetry, plus an ownership register, give showback by app, team and model.
5. **How does this complement Agent 365 and Purview without duplicating them?** Agent 365 owns the *inventory and lifecycle*, the gateway owns *runtime enforcement*, and Purview owns *data-security posture*. Where they connect (tool discovery, tool blocking, a shared agent identity), we validated the connection instead of assuming it.

## Lessons learned

- **Start with ground truth.** Run the DAX or KQL yourself before you judge the agent's answer, and make "numbers match exactly" an acceptance criterion.
- **Use identity passthrough for governed data.** On-behalf-of to Fabric keeps RLS where it belongs, in the semantic model, rather than re-implementing it in prompts.
- **Treat denied requests as first-class evidence.** Stakeholders trust a demo more when they see the gateway refuse something.
- **Publish fewer tools than the backend offers.** Allow-listing three Fabric IQ tools kept the agent focused and the attack surface small.
- **Label estimates as estimates.** Gateway cost telemetry is excellent for showback and anomaly detection. Reconcile with Cost Management for chargeback.
- **Write down what is open.** Recording the Purview gap built more credibility than an empty dashboard would have.

## Try it yourself

| Topic | Link |
|---|---|
| Azure AI Gateway concepts | [learn.microsoft.com/azure/ai-gateway/concepts](https://learn.microsoft.com/azure/ai-gateway/concepts) |
| Move AI workloads from API Management | [learn.microsoft.com/azure/ai-gateway/migrate-api-management](https://learn.microsoft.com/azure/ai-gateway/migrate-api-management) |
| Fabric IQ MCP server | [learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp](https://learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp) |
| Connect a Foundry agent to Foundry IQ | [learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect) |
| Agent 365 agent registry | [learn.microsoft.com/microsoft-agent-365/admin/agent-registry-overview](https://learn.microsoft.com/microsoft-agent-365/admin/agent-registry-overview) |
| Agent 365 Tools page | [learn.microsoft.com/microsoft-agent-365/admin/agent-tools-overview](https://learn.microsoft.com/microsoft-agent-365/admin/agent-tools-overview) |
| Purview DSPM for AI prerequisites | [learn.microsoft.com/purview/dspm-for-ai-considerations](https://learn.microsoft.com/purview/dspm-for-ai-considerations#prerequisites-for-data-security-posture-management-for-ai) |

---

*All data in this POC is synthetic, and the environment was a sandbox tenant. Product behavior described here was observed in December 2026; preview features and portal experiences change, so validate against current documentation before production use. Cost figures are gateway estimates.*
