"""Build the Fabric IQ data layer for the POC (idempotent).

Creates, inside the target workspace folder:
  * Lakehouse  entai_revenue_lh   (synthetic CSVs -> Delta tables)
  * Semantic model  Enterprise Revenue Model  (Direct Lake, measures, relationships, AI instructions, RLS role)

RLS: role 'Central Region Analysts' restricts dim_account[region] = "Central". Members are passed with --rls-member.
Requires: az login as a workspace Admin/Member.  Usage:
  python fabric/build_fabric.py --workspace <id> --folder <folderId> [--rls-member user@tenant]
"""
import argparse
import base64
import json
import subprocess
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "fabric"
FABRIC = "https://api.fabric.microsoft.com/v1"
LH_NAME = "entai_revenue_lh"
SM_NAME = "Enterprise Revenue Model"
TABLES = ["dim_account", "dim_product", "dim_date", "fact_revenue"]


def token(resource: str) -> str:
    return subprocess.check_output(
        ["az", "account", "get-access-token", "--resource", resource, "--query", "accessToken", "-o", "tsv"],
        text=True, shell=True).strip()


def fabric(method, path, **kw):
    h = {"Authorization": f"Bearer {token('https://api.fabric.microsoft.com')}"}
    r = requests.request(method, f"{FABRIC}{path}", headers=h, **kw)
    if r.status_code == 202:  # long-running operation
        loc = r.headers.get("Location")
        while True:
            time.sleep(int(r.headers.get("Retry-After", 3)))
            r2 = requests.get(loc, headers=h)
            st = r2.json().get("status") if r2.content else None
            if st in ("Succeeded", "Failed", "Completed") or r2.status_code == 200 and st is None:
                if st == "Failed":
                    raise RuntimeError(r2.text)
                res = requests.get(loc + "/result", headers=h)
                return res.json() if res.ok and res.content else r2.json()
    if not r.ok:
        raise RuntimeError(f"{method} {path} -> {r.status_code} {r.text}")
    return r.json() if r.content else {}


def find_item(ws, name, typ):
    items = fabric("GET", f"/workspaces/{ws}/items?type={typ}")["value"]
    return next((i for i in items if i["displayName"] == name), None)


def ensure_lakehouse(ws, folder):
    lh = find_item(ws, LH_NAME, "Lakehouse")
    if not lh:
        lh = fabric("POST", f"/workspaces/{ws}/lakehouses",
                    json={"displayName": LH_NAME, "folderId": folder,
                          "description": "Synthetic revenue data for the Enterprise AI Governance POC"})
        print("created lakehouse", lh["id"])
    for _ in range(40):
        props = fabric("GET", f"/workspaces/{ws}/lakehouses/{lh['id']}")["properties"]
        sql = props.get("sqlEndpointProperties") or {}
        if sql.get("provisioningStatus") == "Success":
            return lh["id"], sql
        time.sleep(10)
    raise RuntimeError("SQL endpoint not provisioned")


def upload_and_load(ws, lh_id):
    st = token("https://storage.azure.com")
    base = f"https://onelake.dfs.fabric.microsoft.com/{ws}/{lh_id}/Files/poc"
    h = {"Authorization": f"Bearer {st}"}
    for t in TABLES:
        content = (DATA / f"{t}.csv").read_bytes()
        url = f"{base}/{t}.csv"
        requests.put(url + "?resource=file", headers=h).raise_for_status() if not requests.head(url, headers=h).ok else None
        requests.patch(url + "?action=append&position=0", headers=h, data=content).raise_for_status()
        requests.patch(url + f"?action=flush&position={len(content)}&close=true", headers=h).raise_for_status()
        fabric("POST", f"/workspaces/{ws}/lakehouses/{lh_id}/tables/{t}/load",
               json={"relativePath": f"Files/poc/{t}.csv", "pathType": "File", "mode": "Overwrite",
                     "formatOptions": {"format": "Csv", "header": True, "delimiter": ","}})
        print("loaded table", t)


def tmdl(sql_conn, sql_id, rls_members):
    def col(name, dt, fmt=None, summarize="none"):
        lines = [f"\tcolumn {name}", f"\t\tdataType: {dt}", f"\t\tsourceColumn: {name}", f"\t\tsummarizeBy: {summarize}"]
        if fmt:
            lines.insert(2, f"\t\tformatString: {fmt}")
        return "\n".join(lines) + "\n"

    def table(name, cols, desc, extra=""):
        return (f"/// {desc}\ntable {name}\n\n" + "\n".join(cols) + extra +
                f"\n\tpartition {name} = entity\n\t\tmode: directLake\n\t\tsource\n"
                f"\t\t\tentityName: {name}\n\t\t\tschemaName: dbo\n\t\t\texpressionSource: DatabaseQuery\n")

    measures = (
        "\t/// Total recognised revenue in USD. Use with dim_date[quarter_label] for quarterly figures.\n"
        "\tmeasure Revenue = SUM(fact_revenue[revenue_usd])\n\t\tformatString: \\$#,0.00\n\n"
        "\t/// Revenue of the previous quarter relative to the quarter in filter context.\n"
        "\tmeasure 'Revenue Prior Quarter' = \n"
        "\t\t\tVAR q = SELECTEDVALUE(dim_date[quarter_label])\n"
        "\t\t\tVAR y = VALUE(LEFT(q, 4)) VAR n = VALUE(RIGHT(q, 1))\n"
        "\t\t\tVAR pq = IF(n = 1, FORMAT(y - 1, \"0\") & \"-Q4\", FORMAT(y, \"0\") & \"-Q\" & FORMAT(n - 1, \"0\"))\n"
        "\t\t\tRETURN CALCULATE([Revenue], REMOVEFILTERS(dim_date), dim_date[quarter_label] = pq)\n"
        "\t\tformatString: \\$#,0.00\n\n"
        "\t/// Quarter-over-quarter revenue change in percent.\n"
        "\tmeasure 'Revenue QoQ %' = DIVIDE([Revenue] - [Revenue Prior Quarter], [Revenue Prior Quarter])\n"
        "\t\tformatString: 0.00%\n\n"
        "\tmeasure 'Total Units' = SUM(fact_revenue[units])\n\t\tformatString: #,0\n\n"
    )
    t_fact = table("fact_revenue", [col("month_start", "dateTime", "yyyy-mm-dd"), col("account_id", "string"),
                                    col("product_id", "string"), col("revenue_usd", "double", None, "sum"),
                                    col("units", "int64", None, "sum")],
                   "Monthly revenue facts by account and product (synthetic).", "\n" + measures)
    t_acc = table("dim_account", [col(c, "string") for c in
                                  ["account_id", "account_name", "segment", "region", "account_owner", "industry"]],
                  "Customer accounts. account_id is the 5-digit account number users mention.")
    t_prod = table("dim_product", [col(c, "string") for c in ["product_id", "product_name", "product_line"]],
                   "Products sold.")
    t_date = table("dim_date", [col("month_start", "dateTime", "yyyy-mm-dd"), col("year", "int64"),
                                col("quarter_label", "string"), col("month_name", "string"),
                                col("is_closed_quarter", "boolean")],
                   "Monthly calendar. quarter_label format is YYYY-Qn. The last closed quarter is the latest quarter where is_closed_quarter = TRUE.")
    rels = ("relationship fact_account\n\tfromColumn: fact_revenue.account_id\n\ttoColumn: dim_account.account_id\n\n"
            "relationship fact_product\n\tfromColumn: fact_revenue.product_id\n\ttoColumn: dim_product.product_id\n\n"
            "relationship fact_date\n\tfromColumn: fact_revenue.month_start\n\ttoColumn: dim_date.month_start\n")
    members = "".join(f"\tmember '{m}'\n\t\tidentityProvider: AzureAD\n\n" for m in rls_members)
    role = ("role 'Central Region Analysts'\n\tmodelPermission: read\n\n" + members +
            "\ttablePermission dim_account = [region] = \"Central\"\n")
    model = ("model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
             "\tsourceQueryCulture: en-US\n\n"
             "expression DatabaseQuery =\n\t\tlet\n"
             f"\t\t\tdatabase = Sql.Database(\"{sql_conn}\", \"{sql_id}\")\n\t\tin\n\t\t\tdatabase\n\n"
             "ref table fact_revenue\nref table dim_account\nref table dim_product\nref table dim_date\n\n"
             "ref role 'Central Region Analysts'\n")
    db = "database\n\tcompatibilityLevel: 1604\n"
    pbism = json.dumps({"version": "4.2", "settings": {}})
    files = {
        "definition.pbism": pbism,
        "definition/database.tmdl": db,
        "definition/model.tmdl": model,
        "definition/relationships.tmdl": rels,
        "definition/tables/fact_revenue.tmdl": t_fact,
        "definition/tables/dim_account.tmdl": t_acc,
        "definition/tables/dim_product.tmdl": t_prod,
        "definition/tables/dim_date.tmdl": t_date,
        "definition/roles/Central Region Analysts.tmdl": role,
    }
    return {"parts": [{"path": p, "payload": base64.b64encode(c.encode()).decode(), "payloadType": "InlineBase64"}
                      for p, c in files.items()]}


def ensure_semantic_model(ws, folder, sql, rls_members):
    definition = tmdl(sql["connectionString"], sql["id"], rls_members)
    sm = find_item(ws, SM_NAME, "SemanticModel")
    if sm:
        fabric("POST", f"/workspaces/{ws}/semanticModels/{sm['id']}/updateDefinition", json={"definition": definition})
        print("updated semantic model", sm["id"])
    else:
        fabric("POST", f"/workspaces/{ws}/semanticModels",
               json={"displayName": SM_NAME, "folderId": folder, "definition": definition,
                     "description": "Governed synthetic revenue model (Fabric IQ source for the enterprise assistant)."})
        sm = find_item(ws, SM_NAME, "SemanticModel")
        print("created semantic model", sm["id"])
    return sm["id"]


def refresh(ws, sm_id):
    pt = token("https://analysis.windows.net/powerbi/api")
    h = {"Authorization": f"Bearer {pt}"}
    r = requests.post(f"https://api.powerbi.com/v1.0/myorg/groups/{ws}/datasets/{sm_id}/refreshes", headers=h,
                      json={"type": "full"})
    print("refresh requested", r.status_code, r.text[:200])
    for _ in range(30):
        time.sleep(5)
        s = requests.get(f"https://api.powerbi.com/v1.0/myorg/groups/{ws}/datasets/{sm_id}/refreshes?$top=1",
                         headers=h).json()["value"][0]
        if s["status"] != "Unknown":
            print("refresh status", s["status"], s.get("serviceExceptionJson", ""))
            return s["status"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--folder", required=True)
    ap.add_argument("--rls-member", action="append", default=[])
    ap.add_argument("--skip-load", action="store_true")
    a = ap.parse_args()
    lh_id, sql = ensure_lakehouse(a.workspace, a.folder)
    if not a.skip_load:
        upload_and_load(a.workspace, lh_id)
    sm_id = ensure_semantic_model(a.workspace, a.folder, sql, a.rls_member)
    refresh(a.workspace, sm_id)
    out = {"workspaceId": a.workspace, "lakehouseId": lh_id, "sqlEndpointId": sql["id"],
           "sqlConnectionString": sql["connectionString"], "semanticModelId": sm_id, "semanticModelName": SM_NAME}
    (ROOT / "evidence" / "fabric-items.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
