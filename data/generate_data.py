"""Generate the synthetic, customer-neutral POC dataset.

Outputs (data/fabric/*.csv) feed the Fabric Lakehouse + semantic model (Fabric IQ).
Outputs (data/documents/*.md) feed the Foundry IQ knowledge base.
Outputs (data/expected_answers.json) are the known-answer baseline used by tests (D1).
All names, numbers and narratives are fictitious.
"""
import csv
import json
import random
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FAB = ROOT / "fabric"
FAB.mkdir(exist_ok=True)
random.seed(20261213)

accounts = [
    # account_id, name, segment, region, owner, industry
    ("12345", "Sample Account 01", "Enterprise", "East", "Account Owner A", "Transportation"),
    ("23456", "Sample Account 02", "Enterprise", "Central", "Account Owner B", "Healthcare"),
    ("34567", "Sample Account 03", "Mid-Market", "West", "Account Owner C", "Retail"),
    ("45678", "Sample Account 04", "Mid-Market", "East", "Account Owner A", "Hospitality"),
    ("56789", "Sample Account 05", "SMB", "Central", "Account Owner D", "Agriculture"),
    ("67890", "Sample Account 06", "Mid-Market", "West", "Account Owner C", "Media"),
    ("78901", "Sample Account 07", "Public Sector", "East", "Account Owner E", "Education"),
    ("89012", "Sample Account 08", "Enterprise", "Central", "Account Owner B", "Energy"),
    ("90123", "Sample Account 09", "SMB", "West", "Account Owner F", "Healthcare"),
    ("11223", "Sample Account 10", "Public Sector", "Central", "Account Owner E", "Government"),
    ("22334", "Sample Account 11", "Enterprise", "East", "Account Owner A", "Manufacturing"),
    ("33445", "Sample Account 12", "SMB", "East", "Account Owner D", "Food & Beverage"),
]
products = [
    ("P-BB", "Business Broadband", "Connectivity"),
    ("P-VID", "Managed Video", "Media Services"),
    ("P-MOB", "Fleet Mobile", "Mobility"),
    ("P-CLD", "Cloud Backup", "Cloud Services"),
]
months = [date(2026, m, 1) for m in range(1, 13)]


def quarter(d: date) -> str:
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


# Base monthly revenue per (account, product)
base = {}
for a in accounts:
    scale = {"Enterprise": 90000, "Mid-Market": 30000, "SMB": 8000, "Public Sector": 45000}[a[2]]
    for p in products:
        base[(a[0], p[0])] = round(scale * random.uniform(0.6, 1.4), -2)

# Scripted business events (these drive the "why" in the documents)
def adjust(acct, prod, d, v):
    if acct == "12345":
        if prod == "P-VID" and d >= date(2026, 7, 1):
            v *= 0.45           # Managed Video seats reduced after July outage / renegotiation
        if prod == "P-MOB" and d >= date(2026, 8, 1):
            v *= 0.85           # fleet downsizing
    if acct == "34567" and d >= date(2026, 7, 1):
        v *= 1.12               # growth
    if acct == "56789" and d >= date(2026, 7, 1):
        v *= 0.78               # SMB price sensitivity
    if acct == "90123" and d >= date(2026, 7, 1):
        v *= 0.80
    if acct == "33445" and d >= date(2026, 7, 1):
        v *= 0.82
    if d >= date(2026, 10, 1):
        v = 0                   # Q4 2026 not yet closed in this dataset
    return round(v, 2)

rows = []
for a in accounts:
    for p in products:
        for d in months:
            v = adjust(a[0], p[0], d, base[(a[0], p[0])] * random.uniform(0.97, 1.03))
            if v > 0:
                rows.append({"month_start": d.isoformat(), "account_id": a[0], "product_id": p[0],
                             "revenue_usd": v, "units": max(1, int(v // 250))})

with open(FAB / "dim_account.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["account_id", "account_name", "segment", "region", "account_owner", "industry"])
    w.writerows(accounts)
with open(FAB / "dim_product.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["product_id", "product_name", "product_line"])
    w.writerows(products)
with open(FAB / "dim_date.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["month_start", "year", "quarter_label", "month_name", "is_closed_quarter"])
    for d in months:
        w.writerow([d.isoformat(), d.year, quarter(d), d.strftime("%B"), d < date(2026, 10, 1)])
with open(FAB / "fact_revenue.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

# ---------------- Known-answer baseline ----------------
acct_meta = {a[0]: a for a in accounts}

def rev(filter_fn):
    return round(sum(r["revenue_usd"] for r in rows if filter_fn(r)), 2)

def q_of(r):
    return quarter(date.fromisoformat(r["month_start"]))

expected = {"last_closed_quarter": "2026-Q3", "prior_quarter": "2026-Q2", "accounts": {}, "segments": {}, "regions": {}}
for a in accounts:
    q3 = rev(lambda r: r["account_id"] == a[0] and q_of(r) == "2026-Q3")
    q2 = rev(lambda r: r["account_id"] == a[0] and q_of(r) == "2026-Q2")
    by_prod = {p[1]: {"2026-Q2": rev(lambda r, p=p: r["account_id"] == a[0] and r["product_id"] == p[0] and q_of(r) == "2026-Q2"),
                      "2026-Q3": rev(lambda r, p=p: r["account_id"] == a[0] and r["product_id"] == p[0] and q_of(r) == "2026-Q3")}
               for p in products}
    expected["accounts"][a[0]] = {"name": a[1], "segment": a[2], "region": a[3], "revenue_2026_Q2": q2,
                                  "revenue_2026_Q3": q3, "qoq_change_pct": round((q3 - q2) / q2 * 100, 2),
                                  "by_product": by_prod}
for seg in sorted({a[2] for a in accounts}):
    q3 = rev(lambda r: acct_meta[r["account_id"]][2] == seg and q_of(r) == "2026-Q3")
    q2 = rev(lambda r: acct_meta[r["account_id"]][2] == seg and q_of(r) == "2026-Q2")
    expected["segments"][seg] = {"revenue_2026_Q2": q2, "revenue_2026_Q3": q3, "qoq_change_pct": round((q3 - q2) / q2 * 100, 2)}
for reg in sorted({a[3] for a in accounts}):
    q3 = rev(lambda r: acct_meta[r["account_id"]][3] == reg and q_of(r) == "2026-Q3")
    expected["regions"][reg] = {"revenue_2026_Q3": q3}
expected["total_revenue_2026_Q3"] = rev(lambda r: q_of(r) == "2026-Q3")
expected["total_revenue_2026_Q2"] = rev(lambda r: q_of(r) == "2026-Q2")
(ROOT / "expected_answers.json").write_text(json.dumps(expected, indent=2))

a = expected["accounts"]["12345"]
print(f"rows={len(rows)} | 12345 Q2={a['revenue_2026_Q2']:,} Q3={a['revenue_2026_Q3']:,} change={a['qoq_change_pct']}%")
print("segments:", {k: v["qoq_change_pct"] for k, v in expected["segments"].items()})
