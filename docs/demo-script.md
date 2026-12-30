# Demo script – Enterprise AI control plane (≈ 30 minutes)

Audience: CIO/CISO, platform, data and FinOps leads. All data is synthetic.
Story: *"Developers innovate with any model or agent; IT controls, observes and pays for it in one place."*

| # | Minutes | Show | Where | Proof point |
|---|---|---|---|---|
| 1 | 3 | The problem: 50 agents, many models, MCP sprawl | Slide / `docs/architecture.md` §2 | Need one controlled entry point |
| 2 | 4 | **Agent inventory** – expected vs observed; custom app-registration "agents" are invisible | `evidence/coverage_matrix.md`; M365 admin center › Agents › All agents | POC 1 (A1–A4): gaps are explained, not assumed defects |
| 3 | 5 | **Gateway catalog**: aliases `chat`, `chat-economy`; MCP servers with static allow-lists | ai.gateway.azure.com › gateway › Models / MCP servers | Model + MCP governance |
| 4 | 5 | **Allowed vs denied** live: approved app 200; limited app 403 on `chat`; unregistered 403; bad token 401; unknown model 404; over-limit 429 | `python tests/run_poc_tests.py gateway` | POC 2 (B1–B4, M1, T1–T3) |
| 5 | 6 | **The business question** – one answer, two sources, citations, discrepancy flagged ("roughly 25%" vs −14.34%) | `python orchestrator/assistant.py "What was revenue for account 12345 last quarter, and what do the latest account notes say about the change?"` or Teams/Copilot (published agent) | POC 4 (D1–D3) |
| 6 | 3 | **Failure + security**: Fabric IQ unavailable → no invented number; restricted memo never retrieved; unauthorized app blocked from Fabric/Foundry IQ | traces in `evidence/traces/` | POC 4 (D4–D5) |
| 7 | 4 | **Agent 365 blocks a tool → gateway enforces** on the Foundry agent | M365 admin center › Agents › Tools › `account-tools` › Tools › Block; re-ask the agent | POC 3 (C2) |
| 8 | 4 | **Who called what and what it cost**: agent's Entra Agent ID in gateway logs; cost by app/team/cost center; token usage | AI Gateway › Monitoring; `evidence/finops-report.md`; `evidence/poc3-correlation.json` | POC 3 (C3–C4), FinOps (B5) |
| 9 | 1 | Alerts: usage spike / repeated denials | Azure Monitor › Alerts | B6 |

## Talk track for step 5

> "The number comes only from the certified semantic model, through Fabric IQ, running as *you* – so row-level security
> applies. The explanation comes only from approved documents through Foundry IQ, each one cited with its date. When the
> account executive's note says 'roughly 25%' but the governed metric says −14.34%, the assistant tells you, and trusts the
> metric. Every one of those calls just went through the gateway – watch it appear in Monitoring."

## Reset between demos

```powershell
az aigateway mcp update -g rg-entai-aigw-poc --gateway-name <gw> -n account-tools --blocked null
```
