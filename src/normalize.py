"""STEP 2 - Convert AWS and Azure bills into one format: FOCUS 1.0 (PyArrow)."""
import json
from pathlib import Path
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from src.focus_schema import to_focus, validate

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "focus"

AWS_CATEGORY = {"AmazonEC2": "Compute", "AWSLambda": "Compute", "AmazonRDS": "Databases", "AmazonS3": "Storage"}
AWS_CHARGE = {"Usage": "Usage", "Tax": "Tax", "Credit": "Credit"}
AZURE_CATEGORY = {"Compute": "Compute", "Storage": "Storage", "Networking": "Networking", "Databases": "Databases"}
AZURE_CHARGE = {"Usage": "Usage", "Purchase": "Purchase", "Tax": "Tax"}
AZURE_FREQUENCY = {"UsageBased": "Usage-Based", "OneTime": "One-Time", "Recurring": "Recurring"}


def lookup(col, mapping: dict, what: str) -> pa.Array:
    """Translate vendor words to FOCUS words. Unknown words are an error, never a silent guess."""
    values = col.to_pylist()
    unknown = set(values) - set(mapping)
    if unknown:
        raise ValueError(f"No FOCUS mapping for {what}: {unknown}. Add it to the mapping table.")
    return pa.array([mapping[v] for v in values], pa.string())


def blank_to_null(col):
    return pc.if_else(pc.equal(col, ""), pa.scalar(None, pa.string()), col)


def drop_duplicate_lines(t: pa.Table, key: str) -> pa.Table:
    seen, keep = set(), []
    for v in t[key].to_pylist():
        keep.append(v not in seen)
        seen.add(v)
    return t.filter(pa.array(keep))


def normalize_aws(t: pa.Table) -> pa.Table:
    t = drop_duplicate_lines(t, "identity_line_item_id")
    kind = t["line_item_line_item_type"]
    is_usage = pc.equal(kind, "Usage")
    null_f, null_s = pa.scalar(None, pa.float64()), pa.scalar(None, pa.string())
    cost, qty, rate = t["line_item_unblended_cost"], t["line_item_usage_amount"], t["line_item_unblended_rate"]
    tags = [json.dumps({k: v for k, v in (("team", a), ("tier", b)) if v})
            for a, b in zip(t["resource_tags_user_team"].to_pylist(), t["resource_tags_user_tier"].to_pylist())]
    return to_focus({
        "BilledCost": cost, "EffectiveCost": cost, "ListCost": cost, "ContractedCost": cost,
        "BillingAccountId": t["bill_payer_account_id"], "SubAccountId": t["line_item_usage_account_id"],
        "BillingCurrency": t["line_item_currency_code"],
        "BillingPeriodStart": t["bill_billing_period_start_date"], "BillingPeriodEnd": t["bill_billing_period_end_date"],
        "ChargePeriodStart": t["line_item_usage_start_date"], "ChargePeriodEnd": t["line_item_usage_end_date"],
        "ChargeCategory": lookup(kind, AWS_CHARGE, "AWS line item type"),
        "ChargeDescription": t["line_item_line_item_description"],
        "ChargeFrequency": pc.if_else(is_usage, "Usage-Based", "One-Time"),
        "ConsumedQuantity": pc.if_else(is_usage, qty, null_f), "PricingQuantity": pc.if_else(is_usage, qty, null_f),
        "ConsumedUnit": blank_to_null(t["pricing_unit"]), "PricingUnit": blank_to_null(t["pricing_unit"]),
        "ListUnitPrice": pc.if_else(is_usage, rate, null_f), "ContractedUnitPrice": pc.if_else(is_usage, rate, null_f),
        "PricingCategory": pc.if_else(is_usage, "Standard", null_s),
        "ProviderName": "AWS", "PublisherName": "AWS", "InvoiceIssuerName": "AWS",
        "RegionId": t["product_region"], "RegionName": t["product_region"],
        "ResourceId": blank_to_null(t["line_item_resource_id"]), "ResourceName": blank_to_null(t["line_item_resource_id"]),
        "ServiceCategory": lookup(t["line_item_product_code"], AWS_CATEGORY, "AWS product"),
        "ServiceName": t["product_product_name"], "SkuId": blank_to_null(t["line_item_usage_type"]),
        "Tags": pa.array(tags, pa.string()),
    }, t.num_rows)


def normalize_azure(t: pa.Table) -> pa.Table:
    def day(name):
        return pc.strptime(t[name], format="%m/%d/%Y", unit="us")
    one_day = pa.scalar(86_400_000_000, pa.duration("us"))
    # FOCUS end dates are exclusive (first moment AFTER the period); Azure's are inclusive.
    tags = [json.dumps(json.loads("{" + v + "}")) if v else "{}" for v in t["Tags"].to_pylist()]
    qty, cost = t["Quantity"], t["CostInBillingCurrency"]
    list_cost = pc.multiply(qty, t["PayGPrice"])
    return to_focus({
        "BilledCost": cost, "EffectiveCost": cost, "ContractedCost": cost, "ListCost": list_cost,
        "BillingAccountId": t["BillingAccountId"], "BillingAccountName": t["BillingAccountName"],
        "SubAccountId": t["SubscriptionId"], "SubAccountName": t["SubscriptionName"],
        "BillingCurrency": t["BillingCurrencyCode"],
        "BillingPeriodStart": day("BillingPeriodStartDate"),
        "BillingPeriodEnd": pc.add(day("BillingPeriodEndDate"), one_day),
        "ChargePeriodStart": day("Date"), "ChargePeriodEnd": pc.add(day("Date"), one_day),
        "ChargeCategory": lookup(t["ChargeType"], AZURE_CHARGE, "Azure charge type"),
        "ChargeDescription": t["MeterName"],
        "ChargeFrequency": lookup(t["Frequency"], AZURE_FREQUENCY, "Azure frequency"),
        "ConsumedQuantity": qty, "PricingQuantity": qty,
        "ConsumedUnit": t["UnitOfMeasure"], "PricingUnit": t["UnitOfMeasure"],
        "ListUnitPrice": t["PayGPrice"], "ContractedUnitPrice": t["EffectivePrice"], "PricingCategory": "Standard",
        "ProviderName": "Microsoft", "PublisherName": "Microsoft", "InvoiceIssuerName": "Microsoft",
        "RegionId": t["ResourceLocation"], "RegionName": t["ResourceLocation"],
        "ResourceId": t["ResourceId"], "ResourceName": t["ResourceName"],
        "ServiceCategory": lookup(t["ServiceFamily"], AZURE_CATEGORY, "Azure service family"),
        "ServiceName": t["MeterCategory"], "SkuId": t["MeterId"], "Tags": pa.array(tags, pa.string()),
    }, t.num_rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    aws_raw = pq.read_table(RAW / "aws_cur.parquet")
    azure_raw = pacsv.read_csv(RAW / "azure_costs.csv", convert_options=pacsv.ConvertOptions(column_types={
        c: pa.string() for c in ("Date", "BillingPeriodStartDate", "BillingPeriodEndDate", "Tags")}))
    for name, raw, convert, cost_col in [
        ("aws", aws_raw, normalize_aws, "line_item_unblended_cost"),
        ("azure", azure_raw, normalize_azure, "CostInBillingCurrency"),
    ]:
        focus = convert(raw)
        validate(focus)
        before, after = pc.sum(raw[cost_col]).as_py(), pc.sum(focus["BilledCost"]).as_py()
        print(f"  {name:5}  raw {raw.num_rows:,} rows ${before:,.2f}  ->  FOCUS {focus.num_rows:,} rows ${after:,.2f}"
              f"   ({raw.num_rows - focus.num_rows} duplicates removed = ${before - after:,.2f})")
        pq.write_table(focus, OUT / f"{name}.parquet")


if __name__ == "__main__":
    main()
