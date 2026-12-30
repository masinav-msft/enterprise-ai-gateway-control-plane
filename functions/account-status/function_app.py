"""Read-only account status API (synthetic data) exposed to agents as an MCP tool through Azure AI Gateway.

The gateway converts openapi.json into the MCP tool `accounts_get_account_status` and injects the function key,
so callers never hold a backend credential.
"""
import json
import logging

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

ACCOUNTS = {
    "12345": {"account_name": "Sample Account 01", "segment": "Enterprise", "region": "East",
              "account_owner": "Account Owner A", "contract_status": "Active - amended 2026-08-22",
              "renewal_date": "2027-06-30", "renewal_risk": "Medium", "open_support_tickets": 3,
              "last_major_incident": "2026-07-09 Managed Video outage (resolved 2026-07-12)",
              "last_qbr": "2026-10-02", "health_score": 64},
    "23456": {"account_name": "Sample Account 02", "segment": "Enterprise", "region": "Central",
              "account_owner": "Account Owner B", "contract_status": "Active", "renewal_date": "2027-03-31",
              "renewal_risk": "Low", "open_support_tickets": 1, "last_major_incident": None,
              "last_qbr": "2026-09-18", "health_score": 86},
    "34567": {"account_name": "Sample Account 03", "segment": "Mid-Market", "region": "West",
              "account_owner": "Account Owner C", "contract_status": "Active - expanded 2026-07-01",
              "renewal_date": "2028-01-31", "renewal_risk": "Low", "open_support_tickets": 0,
              "last_major_incident": None, "last_qbr": "2026-09-25", "health_score": 91},
    "56789": {"account_name": "Sample Account 05", "segment": "SMB", "region": "Central",
              "account_owner": "Account Owner D", "contract_status": "Active - downgraded 2026-07-01",
              "renewal_date": "2027-02-28", "renewal_risk": "High", "open_support_tickets": 0,
              "last_major_incident": None, "last_qbr": "2026-08-14", "health_score": 52},
    "67890": {"account_name": "Sample Account 06", "segment": "Mid-Market", "region": "West",
              "account_owner": "Account Owner C", "contract_status": "Active", "renewal_date": "2027-09-30",
              "renewal_risk": "Low", "open_support_tickets": 0, "last_major_incident": None,
              "last_qbr": None, "health_score": 78},
    "89012": {"account_name": "Sample Account 08", "segment": "Enterprise", "region": "Central",
              "account_owner": "Account Owner B", "contract_status": "Active - Fleet Mobile pilot",
              "renewal_date": "2027-11-30", "renewal_risk": "Low", "open_support_tickets": 2,
              "last_major_incident": None, "last_qbr": "2026-09-09", "health_score": 82},
}


@app.route(route="accounts/{account_id}/status", methods=["GET"])
def get_account_status(req: func.HttpRequest) -> func.HttpResponse:
    account_id = req.route_params.get("account_id", "")
    corr = req.headers.get("x-correlation-id") or req.headers.get("traceparent") or ""
    logging.info("get_account_status account_id=%s correlation=%s", account_id, corr)
    record = ACCOUNTS.get(account_id)
    if record is None:
        return func.HttpResponse(json.dumps({"error": "account_not_found", "account_id": account_id}),
                                 status_code=404, mimetype="application/json")
    body = {"account_id": account_id, "source": "account-status-api (synthetic)", **record}
    return func.HttpResponse(json.dumps(body), status_code=200, mimetype="application/json")


@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse('{"status":"ok"}', mimetype="application/json")
