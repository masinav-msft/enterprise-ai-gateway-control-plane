# FinOps chargeback (estimated) - generated 2026-12-14

Estimates come from Azure AI Gateway per-call cost telemetry. They are not an Azure invoice reconciliation.

## Model spend by application

| Application | Team | Cost center | Alias -> model | Calls | Denied | Est. cost (USD) |
|---|---|---|---|---|---|---|
| Enterprise assistant orchestrator (signed-in business user) | Finance Analytics | CC-1001 | chat -> gpt-5-mini-2025-08-07 | 88 | 0 | 0.235140 |
| Foundry project 'enterprise-assistant' (agent model calls) | Platform AI | CC-3003 | chat -> gpt-5-mini | 12 | 0 | 0.029784 |
| Finance assistant (workload app) | Finance Analytics | CC-1001 | chat -> gpt-5-mini-2025-08-07 | 186 | 0 | 0.006751 |
| Marketing chat (workload app) | Marketing Digital | CC-2002 | chat-economy -> gpt-5-nano-2025-08-07 | 2 | 0 | 0.003312 |

## Spend by team (showback)

| Team | Cost center | Est. cost (USD) |
|---|---|---|
| Finance Analytics | CC-1001 | 0.241891 |
| Platform AI | CC-3003 | 0.029784 |
| Marketing Digital | CC-2002 | 0.003312 |

## Token usage by application (managed Prometheus)

| Application | Model | Token type | Tokens |
|---|---|---|---|
| Enterprise assistant orchestrator (signed-in business user) | gpt-5-mini-2025-08-07 | total_tokens | 199,616 |
| Enterprise assistant orchestrator (signed-in business user) | gpt-5-mini-2025-08-07 | completion_tokens | 102,636 |
| Enterprise assistant orchestrator (signed-in business user) | gpt-5-mini-2025-08-07 | prompt_tokens | 96,980 |
| Finance assistant (workload app) | gpt-5-mini-2025-08-07 | total_tokens | 4,686 |
| Finance assistant (workload app) | gpt-5-mini-2025-08-07 | completion_tokens | 3,188 |
| Finance assistant (workload app) | gpt-5-mini-2025-08-07 | prompt_tokens | 1,498 |
| Marketing chat (workload app) | gpt-5-nano-2025-08-07 | total_tokens | 8,314 |
| Marketing chat (workload app) | gpt-5-nano-2025-08-07 | completion_tokens | 8,274 |
| Marketing chat (workload app) | gpt-5-nano-2025-08-07 | prompt_tokens | 40 |

## MCP tool calls by caller

| Caller | Server | Tool | Calls | Errors |
|---|---|---|---|---|
| Enterprise assistant orchestrator (signed-in business user) |  | fabriciq_ExecuteQuery | 2 | 2 |
| Enterprise assistant orchestrator (signed-in business user) | fabriciq | ExecuteQuery | 38 | 0 |
| Enterprise assistant orchestrator (signed-in business user) | foundryiq | knowledge_base_retrieve | 41 | 0 |
| Foundry project 'enterprise-assistant' (agent model calls) | foundryiq | knowledge_base_retrieve | 1 | 0 |
| Finance assistant (workload app) |  | accounts_get_account_status | 3 | 1 |
| Finance assistant (workload app) | accounts | get_account_status | 8 | 0 |
| Finance assistant (workload app) | learn | microsoft_docs_search | 2 | 0 |
| Enterprise assistant orchestrator (signed-in business user) | accounts | get_account_status | 6 | 0 |
| Foundry project 'enterprise-assistant' (agent model calls) | accounts | get_account_status | 1 | 0 |
| Foundry agent 'enterprise-knowledge-assistant' (tool calls) | accounts | get_account_status | 2 | 0 |
| Foundry agent 'enterprise-knowledge-assistant' (tool calls) | foundryiq | knowledge_base_retrieve | 2 | 0 |
| Foundry agent 'enterprise-knowledge-assistant' (tool calls) |  | accounts_get_account_status | 1 | 0 |

## Pricing assumptions

As of 2026-12-13 - Azure OpenAI public list prices, Global Standard (verify before use)

| Model | Input USD / 1M | Output USD / 1M |
|---|---|---|
| gpt-5-mini | 0.25 | 2.0 |
| gpt-5-nano | 0.05 | 0.4 |
| text-embedding-3-small | 0.02 | 0.0 |
