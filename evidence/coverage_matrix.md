# POC 1 coverage matrix (generated)

| Agent | Platform | Owner | Expected registration | In Entra Agent ID directory | Classification |
|---|---|---|---|---|---|
| enterprise-knowledge-assistant | Microsoft Foundry (prompt agent) | platform-ai-team | Automatic Entra Agent ID at agent creation; Agent 365 after publish | Yes | Visible (Entra Agent ID) - publish to M365/Teams for Agent 365 lifecycle views |
| enterprise-assistant-orchestrator (custom code) | Custom Python app (app registration) | platform-ai-team | None automatic - classic app registration | No | Gap: not an agent identity -> invisible to Agent 365 inventory (onboarding / unsupported coverage) |
| marketing-chat (custom code) | Custom app (app registration) | marketing-digital | None automatic - classic app registration | No | Gap: not an agent identity -> invisible to Agent 365 inventory (onboarding / unsupported coverage) |
| diag-* test agents | Microsoft Foundry (prompt agent) | platform-ai-team | Automatic Entra Agent ID (to be decommissioned) | No | Decommissioned: agents deleted, Entra Agent IDs + blueprints removed automatically (lifecycle verified) |
| Pre-existing Foundry project agents in tenant | Microsoft Foundry (other projects) | unknown | Legacy shared project identity | Yes | Visible (Entra Agent ID) - publish to M365/Teams for Agent 365 lifecycle views |

Entra agent identities in tenant: 17 (ok)
Agent identity blueprints: 13 (ok)
Agent 365 registry API (beta agentRegistry): not reachable: 502 {"error":{"code":"UnknownError","message":"","innerError":{"date":"2026-12-14T06:32:33","request-id":"00000000-0000-4000-8000-000000000003","client-request-id":"00000000-0000-4000-8000-000000000003"}}
AI Gateway MCP servers available for Agent 365 discovery: account-tools, fabric-iq, foundry-iq, learn

## Foundry agents discovered

Other projects in the tenant are omitted from this public copy.

| Account | Project | Agent | Identity | Status |
|---|---|---|---|---|
| entai-foundry-<suffix> | enterprise-assistant | enterprise-knowledge-assistant | 00000000-0000-4000-8000-000000000009 | ok |
