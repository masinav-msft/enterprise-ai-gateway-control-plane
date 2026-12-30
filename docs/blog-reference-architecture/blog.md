# Designing an enterprise AI control plane with Azure AI Gateway, Agent 365 and Microsoft Foundry: a reference architecture

*How to give every team freedom to build with any model, agent and tool, while IT and security keep one place to control access, policy, cost and evidence.*

---

## Why this matters now

Enterprise AI has moved past "one app calling one model". A typical organization now has:

- Agents built in Microsoft Foundry, Copilot Studio and third-party frameworks.
- Models from several providers.
- A growing number of MCP servers that give those agents access to business data and actions.

When each team wires up its own keys, limits and logging, governance fragments. No one can answer simple questions such as *who is calling which model*, *which tools can agents use*, or *what does this cost us, by team*.

With [Azure AI Gateway now generally available](https://techcommunity.microsoft.com/blog/integrationsonazureblog/azure-ai-gateway-is-now-generally-available-ship-faster-stay-in-control/4572644), alongside the GA of [Microsoft Agent 365](https://www.microsoft.com/security/blog/2026/05/01/microsoft-agent-365-now-generally-available-expands-capabilities-and-integrations/) and the Agent 365 [tools registry](https://techcommunity.microsoft.com/blog/agent-365-blog/whats-new-in-microsoft-agent-365-ignite-2026/4571753), you can build a complete **enterprise AI control plane** from managed services. This post describes the reference architecture, the design decisions behind it, and a phased path to adopt it.

![Enterprise AI control plane reference architecture](images/01-reference-architecture.png)

## The architecture in one paragraph

Every app and agent calls **one governed path**, Azure AI Gateway, for both **model calls** and **MCP tool calls**. On each request, the gateway:

1. Authenticates the caller with Microsoft Entra ID.
2. Enforces access, safety, token and cost policies.
3. Routes the request to an approved model or tool.
4. Records the call with OpenTelemetry.

Behind the gateway:

- **Fabric IQ** supplies governed business facts from Power BI semantic models, running as the signed-in user.
- **Foundry IQ** supplies cited document knowledge.
- Existing **enterprise APIs** become MCP tools.

Above the gateway, outside the request path:

- **Agent 365** inventories agents and tools and sets tool policies that the gateway enforces.
- **Entra ID** provides identity for users, apps and agents.
- **Purview** and **Defender** add data-security posture and threat protection.

## Separation of concerns: three layers, three questions

The most important architectural decision is to **not** expect one product to do everything. Give each layer a clear job:

| Layer | Question it answers | Primary services |
|---|---|---|
| **Runtime enforcement** | *Is this specific model or tool request allowed, within budget, safe, and recorded?* | Azure AI Gateway |
| **Agent & tool governance** | *Which agents and tools exist, who owns them, and what are they allowed to use?* | Microsoft Agent 365, Microsoft Entra Agent ID |
| **Data security & threat protection** | *Is sensitive data exposed through AI, and are agents being attacked?* | Microsoft Purview (DSPM), Microsoft Defender |

The layers connect where it matters:

- **Agent 365 discovers the gateway's MCP servers**, and tool policies set in Agent 365 are **enforced by the gateway** on every tool call.
- Agents carry an **Entra Agent ID**, so the identity in the Agent 365 registry is the same identity that appears as the caller in gateway telemetry.
- Through the Agent 365 integration, **Defender and Purview can inspect tool calls and results** and block poisoned tools before an agent acts. This is in preview.

> **What is *not* automatic:** Agent 365 doesn't reroute an agent's traffic. An agent or app goes through the gateway because it is **configured** to call gateway endpoints. Make that a platform standard, not an afterthought.

## Design principles

1. **One governed path for models *and* tools.** Model governance without tool governance leaves the most powerful part of an agent, its actions, uncontrolled.
2. **Identity everywhere, keys nowhere.**
    - Callers authenticate with Entra ID.
    - The gateway reaches backends with its managed identity or credentials stored in the gateway.
    - Provider keys and tool secrets never reach application code.
3. **Call capabilities, not models.** Apps call **aliases** such as `chat`, `chat-economy` and `embeddings`. The platform team decides which model answers and can switch, rebalance or fail over without code changes.
4. **Publish fewer tools than you have.** Allow-list the tools an agent actually needs. Every unused tool is attack surface and token overhead.
5. **Keep data permissions at the data.** Use on-behalf-of (OBO) authentication so tools act with the signed-in user's own permissions. Fabric IQ requires this, and Power BI row-level and object-level security (RLS and OLS) continue to apply.
6. **Govern in Agent 365, enforce in the gateway.** Owners and lifecycle live in the registry; runtime decisions happen on the request.
7. **Make evidence a product.** Every call should produce a record of who, what, tokens, cost estimate, outcome and policies applied, routed to the observability tools you already run.
8. **Everything as code.** Gateways, aliases, tool servers, roles and budgets belong in Bicep or REST from CI/CD, so every environment is reproducible.

## Component walkthrough

### Apps and agents (callers)

| Caller | How it connects |
|---|---|
| **Microsoft 365 Copilot & Teams** | Business users reach published agents here. |
| **Microsoft Foundry agents** | Use gateway models through a **model connection** (preview) and gateway MCP endpoints as tools. Foundry projects are the *spokes*; the gateway is the *hub*. |
| **Custom apps and agents** | Any framework or SDK. Models are called through an **OpenAI-compatible** API or the **Anthropic Messages** API, and tools through any MCP client. Teams that standardized on a non-Microsoft model or framework keep it; they change the endpoint and the credential. |
| **Developers & coding agents** | The [AI Gateway coding-agent plugin](https://github.com/Azure/aigateway#coding-agent-plugin) finds approved models and tools and connects apps. |

### Azure AI Gateway: the enforcement point

**Access**

- Entra ID or gateway access keys.
- Built-in roles (*AI Gateway User*, *Models User*, *Tools User*) scoped to the whole gateway, a single model alias or a single MCP server.
- Least privilege per team becomes a role assignment.

**Models**

- Aliases backed by Microsoft Foundry, Azure OpenAI, OpenAI, Anthropic, Amazon Bedrock, Google Vertex AI or any OpenAI-compatible endpoint.
- Routing by priority, weight or condition, with failover.
- Several projects can share one deployment, including provisioned throughput (PTU).
- Model Router (preview) selects by cost or quality.

**Tools (MCP)**

- Federate remote MCP servers.
- Turn OpenAPI specs, connectors and API Management APIs into MCP tools.
- Curate per server with allow lists and block lists.
- OBO passes the user's identity through.

**Policies and safety**

- **Cost limits** stop new requests once estimated spend reaches a budget.
- **Token limits** and **request-rate limits** stop one caller crowding out others.
- **Azure AI Content Safety** screens prompts and responses.

![Per-caller policies in Azure AI Gateway](images/02-policies-per-caller.png)

**Network**

- IP filtering and managed identity to backends.
- Private Link for inbound traffic (preview).
- VNet integration for private backends (preview).

**Every call on record**

- Each record covers caller, target, tokens, outcome, latency and applied policies.
- Each call is traced to the agent that made it.
- Tokens and estimated cost are broken down by user, team, app, agent and provider.
- Telemetry is exported over **OpenTelemetry** to Application Insights, Datadog, Splunk, Grafana Cloud or any OTLP endpoint.

### Knowledge and actions

**[Fabric IQ MCP](https://learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp)** (GA) supplies **governed business facts**.

- A read-only MCP server over Power BI semantic models and reports. Tools cover discovering items, inspecting the schema, searching values and running **DAX**.
- It runs **only with delegated user identity**. Service-principal and app-only access aren't supported, so configure the gateway's Fabric IQ server with **OAuth on behalf of** the user.
- Recommended allow list: `ExecuteQuery`, `GetSemanticModelSchema`, plus discovery tools only if agents must find models themselves.

![Fabric IQ federated through the gateway with OBO](images/03-fabric-iq-mcp-obo.png)

**[Foundry IQ](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect)** supplies **document knowledge with citations**.

- Knowledge bases on Azure AI Search with agentic retrieval. Indexed content, remote SharePoint and other knowledge sources are exposed over MCP.
- Model-backed query planning and answer synthesis are GA in the 2026-10-01 Search REST API.
- Query-time permission filtering for permission-aware sources is in preview. Until you adopt it, **index only content that every caller of that knowledge base may see**.

**Enterprise APIs and MCP servers** supply **actions**.

- Existing REST APIs (Functions, App Service, API Management, Logic Apps connectors) are published as MCP tools by the gateway.
- Backend keys stay in the gateway.

### Governance, identity and security

| Service | Role in the control plane |
|---|---|
| **Microsoft Agent 365** ([registry](https://learn.microsoft.com/microsoft-agent-365/admin/agent-registry-overview), [tools](https://learn.microsoft.com/microsoft-agent-365/admin/agent-tools-overview)) | Agent inventory, owners, publishing and lifecycle across platforms. The tool registry discovers the gateway's MCP servers. Tool policies set here are enforced by the gateway. |
| **Microsoft Entra ID** | Identities for users, apps, managed identities and **Agent ID**. It handles gateway role assignments, consent for delegated (OBO) access, and owners and sponsors for agent identities. |
| **Microsoft Purview** | **DSPM**, which now includes DSPM for AI: sensitive data in AI interactions, risky usage and policy coverage. It requires [unified audit](https://learn.microsoft.com/purview/dspm-for-ai-considerations#prerequisites-for-data-security-posture-management-for-ai), so turn audit on early. |
| **Microsoft Defender** | Threat protection for agents, including blocking poisoned tool results through the Agent 365 integration (preview). |

![A gateway MCP server and its tool policy in Agent 365](images/07-agent-365-tool-policy.png)

### Observability, FinOps and operations

| Need | Implementation |
|---|---|
| End-to-end traces | Application Insights: one request shows every model and tool call, the policies applied, and any denial. |
| Showback | Log Analytics (KQL) over the gateway's per-call **estimated cost** and caller claims, joined to an ownership register (identity, app, team, cost center). |
| Token metrics | Managed Prometheus metrics by caller, model and token type. |
| Your existing tools | Any OTLP destination. |
| Alerts | Per-caller usage spikes, repeated denials (401/403/429) and budget thresholds, sent to action groups. |
| Chargeback | **Cost Management**: reconcile gateway estimates with billed cost. Gateway cost is an *estimate*; treat it as showback and anomaly detection, not an invoice. |

![One trace per request](images/04-one-trace-per-request.png)

![Denied in the inbound stage, before the backend](images/05-denied-at-inbound.png)

![Cost showback by team from gateway telemetry](images/06-cost-showback-by-team.png)

## How a request flows

Take a business user who asks a Foundry agent in Microsoft 365 Copilot: *"What was revenue for this account last quarter, how did it change, and what do the latest customer documents say about why?"*

1. **Ask.** The agent receives a question that needs governed numbers *and* document evidence.
2. **Model call.** The agent calls the `chat` alias on the gateway. Identity, token limits and cost limits are checked, then the request is routed to the approved model.
3. **Facts.** The agent calls **Fabric IQ** through the gateway *on behalf of the user*. DAX runs against the semantic model with the user's RLS.
4. **Evidence.** The agent calls **Foundry IQ** through the gateway for cited documents, and calls enterprise API tools if it needs to take an action.
5. **Answer.** One grounded response keeps **measured facts** separate from **document explanations**, with citations, and says so when a source is unavailable.
6. **Record and govern.** The gateway writes one trace and a cost record. Agent 365 shows the same agent identity and the same tools. Defender and Purview can inspect tool traffic (preview).

## Key design decisions

| Decision | Recommendation | Why |
|---|---|---|
| **Gateway topology** | Hub and spoke. Start with one gateway per environment (dev, test, prod), owned by a platform team. Add gateways only for hard isolation, data-residency or network boundaries. | One place to set rules; Foundry projects and app teams stay self-service. |
| **Region** | Place gateways near your model backends and data, in one of the [GA regions](https://techcommunity.microsoft.com/blog/integrationsonazureblog/azure-ai-gateway-is-now-generally-available-ship-faster-stay-in-control/4572644). Use backend failover across Foundry resources or providers. Validate multi-region gateway patterns against current guidance before committing to a DR design. | Lower latency; resilience at the model tier is available today. |
| **Caller authentication** | Entra ID for every caller. Reserve gateway access keys for callers that can't use Entra, and rotate them. | Per-identity policy, attribution and revocation. |
| **Model access** | Aliases by capability tier (premium, economy, embeddings). Grant *Models User* per alias, per team. | Cost tiering and model swaps without code changes. |
| **Tool access** | Allow-list per MCP server. Grant *Tools User* per server. Manage blocks in Agent 365 so governance and runtime stay in sync. | Least privilege for actions. |
| **Data access** | OBO for user-scoped data such as Fabric IQ and SharePoint. Use managed identity only for data every caller may see. | Permissions stay in the source system. |
| **Budgets** | A gateway-wide daily cost limit as a safety net, tighter limits on premium aliases, and token limits per caller. | Bounded blast radius for runaway agents. |
| **Safety** | Content Safety on all chat aliases. Defender and Purview tool inspection as it reaches GA. | Defense in depth for prompts *and* tool results. |
| **Network** | IP filtering and managed identity now. Pilot Private Link and VNet integration (preview) where policy requires private paths. | GA controls today; plan for private networking. |
| **Telemetry** | Application Insights as the system of record, plus OTLP to your SIEM or APM. Keep an ownership register for attribution. | Evidence for security, operations and FinOps from one stream. |
| **Configuration** | Bicep or REST in CI/CD; the portal for exploration only. | Repeatable, reviewable, auditable. |

## Already using Azure API Management?

Azure AI Gateway was previously the AI Gateway tier of API Management. It is now a standalone product with an AI-focused roadmap. Microsoft documents how to [move AI workloads from API Management](https://learn.microsoft.com/azure/ai-gateway/migrate-api-management) with the AI Gateway plugin, which works in four steps: inventory, plan, adapt and provision. Key points:

- **Migration is additive.** Nothing is removed from API Management. Cut over callers after you validate, then retire the old assets.
- **Model APIs move as inference routes**: `/openai/v1/chat/completions`, `/openai/v1/responses`, `/openai/v1/embeddings` and `/v1/messages`.
    - Other operations (assistants, files, audio and so on) stay on API Management until you retire them.
    - The gateway routes protocol-natively, so it doesn't translate between API formats.
- **MCP servers** move as federated MCP servers with allow lists. REST-projected tools become OpenAPI backends.
- **A2A (agent-to-agent) APIs** stay on API Management for now.
- **API Management APIs can become MCP tools** on the gateway, so your existing API estate becomes agent-ready without rewriting.

## What's GA and what's preview

As of December 2026:

| Capability | Status |
|---|---|
| Azure AI Gateway: aliases, multi-provider models, routing and failover, MCP federation, OpenAPI to MCP, Entra roles, OBO, Content Safety, cost, token and request limits, OpenTelemetry | **GA** |
| AI Gateway Private Link (inbound) and VNet integration | Preview |
| Model Router | Preview |
| Agent 365 agent registry and tools registry; gateway MCP discovery and tool policies | **GA** |
| Defender and Purview inspection of tool calls through Agent 365 | Preview |
| Foundry prompt agents using gateway models through a model connection | Preview |
| Fabric IQ MCP | **GA** |
| Foundry IQ agentic retrieval: query planning and answer synthesis (Search REST API 2026-10-01) | **GA** |
| Foundry IQ query-time permission enforcement | Preview |

Check current documentation before production use. Feature status changes quickly.

## Adopting it in phases

| Phase | Outcome | What to do |
|---|---|---|
| **0. Foundation** | A governed path exists | Deploy the gateway as code. Connect Application Insights. Define the ownership register. Turn on Purview audit. |
| **1. Models** | Every model call is governed | Create aliases. Move one or two high-traffic apps to Entra auth on the gateway. Add a gateway-wide cost limit and per-alias token limits. |
| **2. Tools** | Every tool call is governed | Federate existing MCP servers. Publish key REST APIs as MCP tools. Allow-list tools. Connect the gateway to Agent 365. |
| **3. Agents and data** | Business answers from governed sources | Point Foundry agents at gateway models and tools. Add Fabric IQ (OBO) and Foundry IQ. Publish agents to Microsoft 365 Copilot. |
| **4. Security** | Defense in depth | Enable Content Safety. Pilot Defender and Purview tool inspection and private networking. Review Purview DSPM findings. |
| **5. FinOps and operations** | Spend and health under control | Showback dashboards, per-caller alerts and monthly reconciliation with Cost Management. Tune budgets per team. |

## How to prove it works: acceptance tests

Before you call the platform production-ready, demonstrate each of these with evidence from the gateway, not with screenshots of app output:

- **Denial:** an unregistered app, an anonymous call and a caller without the right role are all **denied** before reaching a backend.
- **Alias swap:** changing an alias's backend model doesn't require an app change.
- **Limits:** token and request limits return **429** per caller, and a cost limit stops new requests at budget.
- **Tool block:** a tool blocked in **Agent 365** is refused by the gateway at runtime, and allowed again when unblocked.
- **Data permissions:** a restricted user can't see data outside their RLS role through Fabric IQ, and an app-only token can't read it at all.
- **Accuracy:** a dual-source question returns numbers that **match an independently run DAX query exactly**, with correct citations.
- **Resilience:** when one source is unavailable, the agent says so instead of inventing an answer.
- **Attribution:** every call can be attributed to an app, team and agent, with an estimated cost.
- **Alerting:** a usage-spike alert fires for a single caller.

We ran exactly this set of tests in a sandbox implementation of this architecture. The screenshots in this post come from that environment, which used synthetic data.

## Summary

- **Azure AI Gateway** gives you one governed path for models and tools across providers.
- **Agent 365** tells you which agents and tools exist and lets you set tool policy that the gateway enforces.
- **Entra ID** makes identity the unit of control.
- **Fabric IQ** and **Foundry IQ** ground agents in governed facts and cited knowledge.
- **Purview** and **Defender** add data security and threat protection.

Together they let developers build with the models and tools they choose, while the organization keeps control of access, policy, cost and evidence.

## Resources

| Topic | Link |
|---|---|
| Azure AI Gateway GA announcement | [Tech Community](https://techcommunity.microsoft.com/blog/integrationsonazureblog/azure-ai-gateway-is-now-generally-available-ship-faster-stay-in-control/4572644) |
| Azure AI Gateway concepts | [learn.microsoft.com/azure/ai-gateway/concepts](https://learn.microsoft.com/azure/ai-gateway/concepts) |
| Move AI workloads from API Management | [learn.microsoft.com/azure/ai-gateway/migrate-api-management](https://learn.microsoft.com/azure/ai-gateway/migrate-api-management) |
| AI Gateway CLI and coding-agent plugin | [github.com/Azure/aigateway](https://github.com/Azure/aigateway) |
| What's new in Agent 365 (Ignite 2026) | [Tech Community](https://techcommunity.microsoft.com/blog/agent-365-blog/whats-new-in-microsoft-agent-365-ignite-2026/4571753) |
| Agent 365 registry / Tools page | [registry](https://learn.microsoft.com/microsoft-agent-365/admin/agent-registry-overview) · [tools](https://learn.microsoft.com/microsoft-agent-365/admin/agent-tools-overview) |
| Fabric IQ MCP server | [learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp](https://learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp) |
| Connect Foundry IQ to Foundry Agent Service | [learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect) |
| Purview DSPM for AI prerequisites | [learn.microsoft.com/purview/dspm-for-ai-considerations](https://learn.microsoft.com/purview/dspm-for-ai-considerations#prerequisites-for-data-security-posture-management-for-ai) |
| Azure architecture icons | [learn.microsoft.com/azure/architecture/icons](https://learn.microsoft.com/azure/architecture/icons/) |

---

*Feature availability reflects public announcements and documentation as of December 2026. Capabilities marked preview are subject to the Supplemental Terms of Use for Microsoft Azure Previews. Pricing and regional availability can change; see the AI Gateway announcement and pricing page for current details.*
