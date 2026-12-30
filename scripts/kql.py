"""Run a KQL query against the POC Log Analytics workspace (gateway + app telemetry).
Usage: python scripts/kql.py "<kql>" [--json out.json]
"""
import json
import subprocess
import sys

import requests

WORKSPACE_ID = "<log-analytics-workspace-id>"


def query(kql, timespan="P1D"):
    t = subprocess.check_output("az account get-access-token --resource https://api.loganalytics.io --query accessToken -o tsv",
                                shell=True, text=True).strip()
    r = requests.post(f"https://api.loganalytics.io/v1/workspaces/{WORKSPACE_ID}/query",
                      headers={"Authorization": f"Bearer {t}"}, json={"query": kql, "timespan": timespan})
    r.raise_for_status()
    tbl = r.json()["tables"][0]
    cols = [c["name"] for c in tbl["columns"]]
    return [dict(zip(cols, row)) for row in tbl["rows"]]


if __name__ == "__main__":
    rows = query(sys.argv[1])
    if "--json" in sys.argv:
        open(sys.argv[sys.argv.index("--json") + 1], "w").write(json.dumps(rows, indent=2, default=str))
    for r in rows[:200]:
        print(json.dumps(r, default=str)[:400])
    print(f"({len(rows)} rows)")
