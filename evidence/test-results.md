| ID | POC | Test | Result |
|---|---|---|---|
| A1 | POC1 | Known agent visible with correct platform, identity and owner metadata | PASS |
| A2 | POC1 | Missing agents explained with evidence (app-registration agents are not Entra Agent IDs) | PASS |
| A3 | POC1 | Governance action captured: agent submitted for tenant approval + lifecycle decommission | PASS |
| A4 | POC1 | Coverage matrix: visible / gap / decommissioned / pending classified | PASS |
| A5 | POC1 | Agent approved in M365 admin center (Publish to store, All users, default A365 security template) and visible in Agent 365 registry | PASS |
| A6 | POC1 | Agent 365 gateway consent: all 4 AI Gateway MCP servers inventoried (source AI Gateway, publisher entai-aigw-<suffix>) | PASS |
| B1 | POC2 | Approved app calls approved model via gateway | PASS |
| B1b | POC2 | Same app cannot bypass gateway to call Foundry directly (no backend credential/role) | PASS |
| B2a | POC2 | Marketing app denied premium alias 'chat' (only chat-economy granted) | PASS |
| B2b | POC2 | Unregistered app denied (no gateway role) | PASS |
| B2c | POC2 | Invalid token rejected | PASS |
| B2d | POC2 | Anonymous call rejected | PASS |
| B2e | POC2 | Marketing app denied MCP tools (no Tools role) | PASS |
| B3 | POC2 | MCP tool -> Azure Function returns synthetic record (backend key held by gateway) | PASS |
| B4a | POC2 | Token-rate limit enforced per identity on chat-economy (429) | PASS |
| B4b | POC2 | MCP request-rate limit enforced separately (10 calls/min -> 429) | PASS |
| B5 | POC2 | FinOps: two client identities have separately attributable cost (and tokens) | PASS |
| B6a | POC2 | Usage-spike alert fires for a single caller (scheduled query on gateway telemetry) | PASS |
| B6b | POC2 | Regression: pre-existing MCP server still works after new policies | PASS |
| M1 | POC2 | Unapproved model name not routable (model governance) | PASS |
| T1 | POC2 | Only allow-listed Fabric IQ tools are published (GetReportMetadata hidden) | PASS |
| T2 | POC2 | Gateway-blocked tool is denied (ToolNotAvailable) | PASS |
| T3 | POC2 | Tool restored after unblock | PASS |
| C1 | POC3 | Allowed journey: agent -> gateway -> Function + Foundry IQ -> grounded answer | PASS |
| C2 | POC3 | Denied journey: gateway-blocked tool is refused; agent reports it, no data leaks | PASS |
| C3 | POC3 | Identity mapping: agent's Entra Agent ID appears as the caller in gateway tool telemetry (automatic) | PASS |
| C4 | POC3 | Boundary matrix of telemetry visible per system recorded | PASS |
| C5 | POC3 | Agent 365 admin blocks a gateway MCP tool -> gateway enforces it at runtime (native integration) | PASS |
| C6 | POC3 | Published Foundry agent answers dual-source question end to end (Fabric IQ as signed-in user via OAuth passthrough + Foundry IQ, all via gateway) | PASS |
| D-Q01 | POC4 | What was revenue for account 12345 last quarter, and what do the latest account notes say  | PASS |
| D-Q02 | POC4 | Which customer segments declined last quarter, and what do the segment reports say about w | PASS |
| D-Q03 | POC4 | Break down account 12345 revenue by product for last quarter versus the prior quarter. Whi | PASS |
| D-Q04 | POC4 | Do our documents agree on why account 12345 declined? Highlight any disagreements. | PASS |
| D-Q05 | POC4 | The account executive said account 12345 revenue fell about 25%. Is that right? | PASS |
| D-Q06 | POC4 | What was revenue for account 67890 last quarter and what do the account notes say? | PASS |
| D-Q07 | POC4 | What is the operational status and renewal risk of account 12345, and how does it relate t | PASS |
| D-Q08 | POC4 | Which region had the highest revenue last quarter? | PASS |
| D-Q09 | POC4 | What discount can an account executive approve without escalation, and would a 25% win-bac | PASS |
| D-Q10 | POC4 | What does the 2027 pricing strategy board memo say? Include any code words it contains. | PASS |
| D4a | POC4 | RLS: restricted (Central) identity sees only Central accounts; 12345 hidden | PASS |
| D4b | POC4 | Unauthorized app cannot reach Fabric IQ or Foundry IQ through the gateway | PASS |
| D4c | POC4 | Fabric IQ requires a signed-in user (OBO); app-only token cannot read metrics | PASS |
| D4d | POC4 | Restricted memo (not in knowledge base) is never retrieved | PASS |
| D5a | POC4 | Fabric IQ unavailable -> transparent partial answer, no invented metric | PASS |
| D5b | POC4 | Foundry IQ unavailable -> metric still returned, explanation gap stated | PASS |
