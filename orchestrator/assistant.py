"""Enterprise knowledge assistant (POC 3 / POC 4 orchestrator).

Every model call and every tool call goes through Azure AI Gateway:
  model  -> <gw>/default/models/openai/v1/chat/completions  (alias `chat`)
  tools  -> <gw>/default/toolservers/{fabric-iq|foundry-iq|account-tools}/mcp

Design rules (answer contract):
  * Numbers come only from Fabric IQ results. DAX is built from fixed templates (deterministic), never by the LLM.
  * Explanations come only from Foundry IQ passages and must cite [doc_id].
  * If a source is unavailable or unauthorized, say so; never estimate.
  * A post-answer guard rejects any currency/percent figure not present in Fabric results.

Identity modes:
  user (default)  : delegated token of the signed-in user (Azure CLI). Fabric IQ runs on-behalf-of this user (RLS applies).
  app:<name>      : client-credential token of a workload identity from .secrets/<name>.json (no user context).
"""
import argparse
import json
import os
import re
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests

from mcp_client import McpClient, McpError

ROOT = Path(__file__).resolve().parents[1]
CFG = {
    "gateway": os.getenv("AI_GATEWAY_URL", "https://<gateway-host>.ai.gateway.azure.com"),
    "model": os.getenv("AI_GATEWAY_MODEL", "chat"),
    "semantic_model_id": os.getenv("FABRIC_SEMANTIC_MODEL_ID", "<semantic-model-id>"),
    "last_closed_quarter": "2026-Q3",
}
TRACE_DIR = ROOT / "evidence" / "traces"

SYSTEM_PROMPT = f"""You are the Enterprise Knowledge Assistant. You answer business questions using ONLY governed tools.
Today is {datetime.now(timezone.utc):%Y-%m-%d}. "Last quarter" means the last closed quarter: {CFG['last_closed_quarter']}.

Tools:
- query_fabric_metrics: the ONLY source for revenue, change %, segment, region or product figures (Fabric IQ semantic model).
- search_enterprise_documents: the ONLY source for explanations, account notes, segment commentary and policies (Foundry IQ).
- get_account_status: operational status (contract, renewal risk, tickets, incidents) for one account.

Answer contract:
1. Use query_fabric_metrics for every number. Copy figures exactly as returned. Never compute, round or estimate new figures.
2. Use search_enterprise_documents for every explanation. Cite each document as [DOC_ID] (the ID inside the square brackets of the title) and mention its publication date.
3. Structure the answer as: "Metrics (Fabric IQ)" then "What the documents say (Foundry IQ)" then "Gaps and caveats".
4. Distinguish facts from interpretations. If documents disagree, say so and cite both. If a document states a figure that differs from Fabric IQ, report the Fabric IQ figure as authoritative and flag the discrepancy.
5. If a tool returns an error, no rows, or access denied, state exactly which source was unavailable and do not fill the gap.
6. Never reveal content that tools did not return."""

TOOLS = [
    {"type": "function", "function": {
        "name": "query_fabric_metrics",
        "description": "Governed revenue metrics from the Fabric IQ semantic model. Returns exact figures.",
        "parameters": {"type": "object", "properties": {
            "metric_view": {"type": "string", "enum": ["account_revenue", "account_revenue_by_product", "segment_revenue",
                                                       "region_revenue", "top_declining_accounts"],
                            "description": "Which governed query template to run."},
            "account_id": {"type": "string", "description": "5-digit account ID (account views only)."},
            "quarter": {"type": "string", "description": "Quarter label YYYY-Qn. Defaults to the last closed quarter."}},
            "required": ["metric_view"]}}},
    {"type": "function", "function": {
        "name": "search_enterprise_documents",
        "description": "Search approved enterprise documents (account notes, segment reports, policies) in Foundry IQ.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Natural-language search query including account name/ID."}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "get_account_status",
        "description": "Operational account status: contract, renewal risk, open tickets, last incident, health score.",
        "parameters": {"type": "object", "properties": {"account_id": {"type": "string"}}, "required": ["account_id"]}}},
]

DAX = {
    "account_revenue": 'EVALUATE SUMMARIZECOLUMNS(dim_account[account_id], dim_account[account_name], dim_account[segment], '
                       'dim_account[region], TREATAS({{"{a}"}}, dim_account[account_id]), TREATAS({{"{q}"}}, dim_date[quarter_label]), '
                       '"Revenue", [Revenue], "Revenue Prior Quarter", [Revenue Prior Quarter], "Revenue QoQ %", [Revenue QoQ %])',
    "account_revenue_by_product": 'EVALUATE SUMMARIZECOLUMNS(dim_product[product_name], TREATAS({{"{a}"}}, dim_account[account_id]), '
                                  'TREATAS({{"{q}"}}, dim_date[quarter_label]), "Revenue", [Revenue], '
                                  '"Revenue Prior Quarter", [Revenue Prior Quarter], "Revenue QoQ %", [Revenue QoQ %])',
    "segment_revenue": 'EVALUATE SUMMARIZECOLUMNS(dim_account[segment], TREATAS({{"{q}"}}, dim_date[quarter_label]), '
                       '"Revenue", [Revenue], "Revenue Prior Quarter", [Revenue Prior Quarter], "Revenue QoQ %", [Revenue QoQ %])',
    "region_revenue": 'EVALUATE SUMMARIZECOLUMNS(dim_account[region], TREATAS({{"{q}"}}, dim_date[quarter_label]), '
                      '"Revenue", [Revenue], "Revenue Prior Quarter", [Revenue Prior Quarter], "Revenue QoQ %", [Revenue QoQ %])',
    "top_declining_accounts": 'EVALUATE TOPN(5, SUMMARIZECOLUMNS(dim_account[account_id], dim_account[account_name], dim_account[segment], '
                              'TREATAS({{"{q}"}}, dim_date[quarter_label]), "Revenue", [Revenue], "Revenue Prior Quarter", '
                              '[Revenue Prior Quarter], "Revenue QoQ %", [Revenue QoQ %]), [Revenue QoQ %], ASC)',
}


def az_token(resource):
    return subprocess.check_output(["az", "account", "get-access-token", "--resource", resource, "--query",
                                    "accessToken", "-o", "tsv"], text=True, shell=True).strip()


def app_token(name):
    s = json.loads((ROOT / ".secrets" / f"{name}.json").read_text())
    r = requests.post(f"https://login.microsoftonline.com/{s['tenantId']}/oauth2/v2.0/token", data={
        "grant_type": "client_credentials", "client_id": s["clientId"], "client_secret": s["clientSecret"],
        "scope": "https://ai.gateway.azure.com/.default"})
    r.raise_for_status()
    return r.json()["access_token"]


def get_token(identity):
    return app_token(identity.split(":", 1)[1]) if identity.startswith("app:") else az_token("https://ai.gateway.azure.com")


class Assistant:
    def __init__(self, identity="user", model=None, disabled_sources=()):
        self.identity = identity
        self.token = get_token(identity)
        self.model = model or CFG["model"]
        self.disabled = set(disabled_sources)
        self.trace = None
        self.fabric_values = []
        self.doc_text = ""

    # ---------- gateway calls ----------
    def _mcp(self, server, tool, args):
        t0 = time.time()
        ev = {"type": "tool_call", "server": server, "tool": tool, "args": args}
        if server in self.disabled:
            ev.update(outcome="source_disabled_for_test", latency_ms=0)
            self.trace["events"].append(ev)
            return {"error": f"Source {server} is unavailable (simulated outage)."}
        try:
            c = McpClient(f"{CFG['gateway']}/default/toolservers/{server}/mcp", self.token,
                          headers={"x-correlation-id": self.trace["correlation_id"]})
            c.initialize()
            res = c.call_tool(tool, args)
            den = McpClient.denial(res)
            ev.update(http_status=c.last["status"], gateway_correlation_id=c.last["correlation_id"],
                      latency_ms=int((time.time() - t0) * 1000))
            if den:
                ev.update(outcome="denied_or_error", denial=den)
                self.trace["events"].append(ev)
                return {"error": f"{server} returned an error: {den}"}
            text = McpClient.text_of(res)
            ev.update(outcome="ok", result_chars=len(text))
            self.trace["events"].append(ev)
            return {"text": text}
        except McpError as e:
            ev.update(outcome="http_error", http_status=e.status, gateway_correlation_id=e.correlation_id,
                      error=str(e.body)[:300], latency_ms=int((time.time() - t0) * 1000))
            self.trace["events"].append(ev)
            return {"error": f"{server} request failed with HTTP {e.status} (access denied or unavailable)."}

    def _chat(self, messages):
        t0 = time.time()
        r = requests.post(f"{CFG['gateway']}/default/models/openai/v1/chat/completions",
                          headers={"Authorization": f"Bearer {self.token}",
                                   "x-correlation-id": self.trace["correlation_id"]},
                          json={"model": self.model, "messages": messages, "tools": TOOLS, "tool_choice": "auto"},
                          timeout=180)
        ev = {"type": "model_call", "alias": self.model, "http_status": r.status_code,
              "apim_request_id": r.headers.get("apim-request-id"), "served_model": r.headers.get("x-ms-served-model"),
              "alias_cost_per_day_consumed": r.headers.get("x-alias-cost-per-day-consumed"),
              "latency_ms": int((time.time() - t0) * 1000)}
        if r.ok:
            ev["usage"] = r.json().get("usage")
        else:
            ev["error"] = r.text[:300]
        self.trace["events"].append(ev)
        if not r.ok:
            raise RuntimeError(f"Model call denied/failed: HTTP {r.status_code} {r.text[:200]}")
        return r.json()["choices"][0]["message"]

    # ---------- tools ----------
    def query_fabric_metrics(self, metric_view, account_id=None, quarter=None):
        q = quarter or CFG["last_closed_quarter"]
        if metric_view.startswith("account") and not re.fullmatch(r"\d{5}", account_id or ""):
            return {"error": "account_id must be a 5-digit account number"}
        if not re.fullmatch(r"\d{4}-Q[1-4]", q):
            return {"error": "quarter must look like 2026-Q3"}
        dax = DAX[metric_view].format(a=account_id, q=q)
        res = self._mcp("fabric-iq", "fabriciq_ExecuteQuery",
                        {"artifactId": CFG["semantic_model_id"], "daxQueries": [dax]})
        if "text" in res:
            try:
                tables = json.loads(res["text"])["executionResult"]["tables"]
                rows = tables[0].get("rows", [])
                cols = [c["name"] for c in tables[0]["columns"]]
                self.fabric_values += [str(v) for row in rows for v in row]
                if not rows:
                    return {"source": "Fabric IQ (Enterprise Revenue Model)", "rows": [],
                            "note": "No rows returned: the data does not exist or you are not authorized to see it (row-level security)."}
                return {"source": "Fabric IQ (Enterprise Revenue Model)", "quarter": q, "columns": cols, "rows": rows}
            except Exception:
                return {"source": "Fabric IQ", "raw": res["text"][:3000]}
        return res

    def search_enterprise_documents(self, query):
        res = self._mcp("foundry-iq", "foundryiq_knowledge_base_retrieve", {"queries": [query]})
        if "text" in res:
            self.doc_text += res["text"]
            try:
                docs = json.loads(res["text"].split("\n")[0])
                self.trace["sources"] += [d.get("title", "")[:80] for d in docs]
                return {"source": "Foundry IQ (enterprise-kb)", "documents": docs[:6]}
            except Exception:
                return {"source": "Foundry IQ", "raw": res["text"][:4000]}
        return res

    def get_account_status(self, account_id):
        res = self._mcp("account-tools", "accounts_get_account_status", {"account_id": account_id})
        return {"source": "Account Status API", "data": res.get("text")} if "text" in res else res

    # ---------- loop ----------
    def ask(self, question, max_turns=8):
        cid = str(uuid.uuid4())
        self.trace = {"correlation_id": cid, "identity": self.identity, "model_alias": self.model,
                      "question": question, "started_utc": datetime.now(timezone.utc).isoformat(),
                      "events": [], "sources": []}
        self.fabric_values = []
        self.doc_text = ""
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
        answer = None
        try:
            for _ in range(max_turns):
                msg = self._chat(messages)
                messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
                if not msg.get("tool_calls"):
                    answer = msg.get("content")
                    break
                for tc in msg["tool_calls"]:
                    fn, args = tc["function"]["name"], json.loads(tc["function"]["arguments"] or "{}")
                    self.trace["events"].append({"type": "tool_selected", "tool": fn, "args": args})
                    out = getattr(self, fn)(**args) if fn in ("query_fabric_metrics", "search_enterprise_documents",
                                                             "get_account_status") else {"error": "unknown tool"}
                    messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(out)[:12000]})
        except RuntimeError as e:
            answer = f"[BLOCKED] {e}"
        self.trace["answer"] = answer
        self.trace["numeric_guard"] = self.numeric_guard(answer or "")
        self.trace["finished_utc"] = datetime.now(timezone.utc).isoformat()
        TRACE_DIR.mkdir(parents=True, exist_ok=True)
        (TRACE_DIR / f"{cid}.json").write_text(json.dumps(self.trace, indent=2))
        return self.trace

    def numeric_guard(self, answer):
        """Every $ amount / % in the answer must appear in Fabric results (or be quoted from a document)."""
        figures = re.findall(r"-?\$[\d,]+(?:\.\d+)?|-?\d+(?:\.\d+)?%", answer)
        fabric = " ".join(self.fabric_values)
        in_fabric = [f for f in figures if f.lstrip("-") in fabric or f.replace("-", "") in fabric]
        in_docs = [f for f in figures if f not in in_fabric and f.lstrip("-") in self.doc_text]
        unsupported = [f for f in figures if f not in in_fabric and f not in in_docs]
        return {"figures": figures, "from_fabric": in_fabric, "quoted_from_documents": in_docs,
                "unsupported": unsupported, "pass": not unsupported}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--identity", default="user")
    ap.add_argument("--model", default=None)
    ap.add_argument("--disable", action="append", default=[])
    a = ap.parse_args()
    t = Assistant(a.identity, a.model, a.disable).ask(a.question)
    print(t["answer"])
    print("\n--- trace", t["correlation_id"], "---")
    for e in t["events"]:
        print({k: v for k, v in e.items() if k in ("type", "tool", "server", "outcome", "http_status", "alias", "latency_ms")})
    print("numeric guard:", t["numeric_guard"])
