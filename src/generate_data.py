"""STEP 1 - Create SIMULATED raw files (no real company data).

Output (data/raw):
  aws_cur.parquet    AWS Cost & Usage Report style, hourly rows
  azure_costs.csv    Azure Cost Management export style, daily rows
  telemetry.csv      app usage per day and customer tier
  deployments.csv    software releases

The story hidden in the data: release v4.2.0 on 10 Nov 2026 makes the AI feature
use much more compute for premium users. The pipeline is NOT told this; the SQL
models have to discover it from the numbers.
"""
from datetime import date, datetime, timedelta
from pathlib import Path
import csv
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
START, END = date(2026, 9, 1), date(2026, 11, 30)
DEPLOY_DATE = date(2026, 11, 10)
AI_COMPUTE_MULTIPLIER = 2.04    # effect of the bad release on premium AI compute
SPIKE_DATE = date(2026, 10, 15)  # one-off Azure data-export accident

# product code, usage type, unit, resource, team, tier, units per hour, price, follows traffic?
AWS_RESOURCES = [
    ("AmazonEC2", "BoxUsage:m6i.xlarge", "Hrs", "i-0web", "web", "shared", 8, 0.222, True),
    ("AmazonEC2", "BoxUsage:c6i.2xlarge", "Hrs", "i-0api", "platform", "shared", 6, 0.404, True),
    ("AmazonEC2", "BoxUsage:g5.xlarge", "Hrs", "i-0ai-premium", "ai", "premium", 5, 1.258, True),
    ("AmazonEC2", "BoxUsage:t3.large", "Hrs", "i-0free", "web", "free", 5, 0.094, True),
    ("AmazonEC2", "BoxUsage:m6i.xlarge", "Hrs", "i-0legacy", "", "", 4, 0.222, False),
    ("AmazonRDS", "InstanceUsage:db.r6g.xlarge", "Hrs", "db-main", "platform", "shared", 3, 0.504, False),
    ("AmazonRDS", "InstanceUsage:db.r6g.large", "Hrs", "db-premium", "platform", "premium", 2, 0.252, False),
    ("AmazonS3", "TimedStorage-ByteHrs", "GB-Mo", "s3-media", "web", "shared", 95, 0.024, False),
    ("AmazonS3", "TimedStorage-ByteHrs", "GB-Mo", "s3-old-backups", "", "", 40, 0.024, False),
    ("AWSLambda", "Lambda-GB-Second", "GB-Seconds", "fn-events", "platform", "shared", 52000, 0.0000166667, True),
]
AWS_NAMES = {"AmazonEC2": "Amazon Elastic Compute Cloud", "AmazonRDS": "Amazon Relational Database Service",
             "AmazonS3": "Amazon Simple Storage Service", "AWSLambda": "AWS Lambda"}

# meter category, family, meter, unit, resource, team, tier, units per day, price, follows traffic?
AZURE_RESOURCES = [
    ("Virtual Machines", "Compute", "D4s v5", "1 Hour", "vm-analytics", "data", "shared", 96, 0.222, False),
    ("Azure Kubernetes Service", "Compute", "Standard Uptime SLA", "1 Hour", "aks-search", "platform", "shared", 72, 0.10, False),
    ("Storage", "Storage", "Hot LRS Data Stored", "1 GB/Month", "stdatalake", "data", "shared", 1300, 0.021, False),
    ("Bandwidth", "Networking", "Standard Data Transfer Out", "1 GB", "net-egress", "platform", "shared", 420, 0.087, True),
    ("Azure SQL Database", "Databases", "vCore", "1 Hour", "sql-premium-reports", "data", "premium", 48, 0.253, False),
    ("Virtual Machines", "Compute", "D2s v5", "1 Hour", "vm-test-forgotten", "", "", 72, 0.111, False),
]


def days():
    d = START
    while d <= END:
        yield d
        d += timedelta(days=1)


def traffic(d: date) -> float:
    """Weekends are quieter and the business grows slowly."""
    growth = 1 + 0.0009 * (d - START).days
    return growth * (0.72 if d.weekday() >= 5 else 1.0)


def month_bounds(d: date):
    first = d.replace(day=1)
    return first, (first + timedelta(days=32)).replace(day=1)


def make_aws(rng):
    rows = []
    hour_shape = 1 + 0.35 * np.sin((np.arange(24) - 9) / 24 * 2 * np.pi)
    for d in days():
        first, nxt = month_bounds(d)
        for code, usage_type, unit, rid, team, tier, base, price, follows in AWS_RESOURCES:
            factor = traffic(d) if follows else 1.0
            if rid == "i-0ai-premium" and d >= DEPLOY_DATE:
                factor *= AI_COMPUTE_MULTIPLIER
            for h in range(24):
                qty = base * factor * (hour_shape[h] if follows else 1) * rng.normal(1, 0.02)
                start = datetime(d.year, d.month, d.day, h)
                rows.append(aws_row(first, nxt, "Usage", start, start + timedelta(hours=1), code, usage_type,
                                    unit, rid, team, tier, qty, price, qty * price, f"{usage_type} per {unit}"))
        if d == first:  # monthly support credit and tax: real bills contain both
            s, e = datetime(first.year, first.month, 1), datetime(nxt.year, nxt.month, 1)
            rows.append(aws_row(first, nxt, "Credit", s, e, "AmazonEC2", "", "", "", "", "", 0, 0, -250.0, "Promotional credit"))
            rows.append(aws_row(first, nxt, "Tax", s, e, "AmazonEC2", "", "", "", "", "", 0, 0, 900.0, "VAT"))
    # Vendors sometimes deliver the same line twice: same line item ID = true duplicate
    for i, r in enumerate(rows):
        r["identity_line_item_id"] = f"li-{i:07d}"
    usage = [i for i, r in enumerate(rows) if r["line_item_line_item_type"] == "Usage"]
    rows += [dict(rows[i]) for i in rng.choice(usage, 60, replace=False)]
    pq.write_table(pa.Table.from_pylist(rows), RAW / "aws_cur.parquet")
    return len(rows)


def aws_row(first, nxt, kind, start, end, code, usage_type, unit, rid, team, tier, qty, price, cost, desc):
    return {
        "identity_line_item_id": "",
        "bill_payer_account_id": "111111111111",
        "bill_billing_period_start_date": datetime(first.year, first.month, 1),
        "bill_billing_period_end_date": datetime(nxt.year, nxt.month, 1),
        "line_item_usage_account_id": "222222222222",
        "line_item_line_item_type": kind,
        "line_item_usage_start_date": start,
        "line_item_usage_end_date": end,
        "line_item_product_code": code,
        "product_product_name": AWS_NAMES[code],
        "product_region": "eu-west-2",
        "line_item_usage_type": usage_type,
        "line_item_resource_id": rid,
        "line_item_usage_amount": float(qty),
        "pricing_unit": unit,
        "line_item_currency_code": "USD",
        "line_item_unblended_rate": float(price),
        "line_item_unblended_cost": float(cost),
        "line_item_line_item_description": desc,
        "resource_tags_user_team": team,
        "resource_tags_user_tier": tier,
    }


def make_azure(rng):
    n = 0
    with open(RAW / "azure_costs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["BillingAccountId", "BillingAccountName", "BillingPeriodStartDate", "BillingPeriodEndDate",
                    "SubscriptionId", "SubscriptionName", "Date", "ServiceFamily", "MeterCategory", "MeterName",
                    "MeterId", "UnitOfMeasure", "Quantity", "EffectivePrice", "CostInBillingCurrency",
                    "PayGPrice", "BillingCurrencyCode", "ResourceLocation", "ResourceId", "ResourceName",
                    "ChargeType", "Frequency", "Tags"])
        for d in days():
            first, nxt = month_bounds(d)
            last = nxt - timedelta(days=1)
            for i, (cat, fam, meter, unit, name, team, tier, base, price, follows) in enumerate(AZURE_RESOURCES):
                qty = base * (traffic(d) if follows else 1) * rng.normal(1, 0.02)
                if name == "net-egress" and d == SPIKE_DATE:
                    qty *= 9
                # Azure exports tags as JSON *without* the outer braces - a real-world quirk
                tags = f'"team": "{team}","tier": "{tier}"' if team else ""
                us = "%m/%d/%Y"
                w.writerow(["AZ-900", "Demo SaaS Ltd", first.strftime(us), last.strftime(us), "sub-001", "production",
                            d.strftime(us), fam, cat, meter, f"meter-{i}", unit, round(qty, 6), price,
                            round(qty * price, 8), price, "USD", "uksouth",
                            f"/subscriptions/sub-001/resourceGroups/prod/providers/demo/{name}", name,
                            "Usage", "UsageBased", tags])
                n += 1
    return n


def make_business(rng):
    with open(RAW / "telemetry.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["usage_date", "tier", "active_users", "api_calls", "revenue_usd"])
        for d in days():
            for tier, users, calls, revenue in [("premium", 1500, 62, 0.62), ("free", 9000, 7, 0.0)]:
                u = int(users * traffic(d) * rng.normal(1, 0.01))
                w.writerow([d, tier, u, int(u * calls * rng.normal(1, 0.02)), round(u * revenue, 2)])
    with open(RAW / "deployments.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["deploy_date", "version", "description"])
        w.writerow(["2026-09-22", "v4.0.0", "New onboarding screens"])
        w.writerow(["2026-10-20", "v4.1.0", "Faster search"])
        w.writerow([DEPLOY_DATE, "v4.2.0", "AI assistant upgrade"])


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)  # fixed seed: everyone gets identical data
    print(f"  AWS rows: {make_aws(rng):,}   Azure rows: {make_azure(rng):,}")
    make_business(rng)


if __name__ == "__main__":
    main()
