"""The 43 columns of FOCUS 1.0 and the checks every converted file must pass."""
import pyarrow as pa
import pyarrow.compute as pc

S, F, T = pa.string(), pa.float64(), pa.timestamp("us")

FOCUS_SCHEMA = pa.schema([
    ("AvailabilityZone", S), ("BilledCost", F), ("BillingAccountId", S), ("BillingAccountName", S),
    ("BillingCurrency", S), ("BillingPeriodEnd", T), ("BillingPeriodStart", T), ("ChargeCategory", S),
    ("ChargeClass", S), ("ChargeDescription", S), ("ChargeFrequency", S), ("ChargePeriodEnd", T),
    ("ChargePeriodStart", T), ("CommitmentDiscountCategory", S), ("CommitmentDiscountId", S),
    ("CommitmentDiscountName", S), ("CommitmentDiscountStatus", S), ("CommitmentDiscountType", S),
    ("ConsumedQuantity", F), ("ConsumedUnit", S), ("ContractedCost", F), ("ContractedUnitPrice", F),
    ("EffectiveCost", F), ("InvoiceIssuerName", S), ("ListCost", F), ("ListUnitPrice", F),
    ("PricingCategory", S), ("PricingQuantity", F), ("PricingUnit", S), ("ProviderName", S),
    ("PublisherName", S), ("RegionId", S), ("RegionName", S), ("ResourceId", S), ("ResourceName", S),
    ("ResourceType", S), ("ServiceCategory", S), ("ServiceName", S), ("SkuId", S), ("SkuPriceId", S),
    ("SubAccountId", S), ("SubAccountName", S), ("Tags", S),   # Tags = JSON text
])

REQUIRED = ["BilledCost", "BillingAccountId", "BillingCurrency", "BillingPeriodStart", "BillingPeriodEnd",
            "ChargeCategory", "ChargePeriodStart", "ChargePeriodEnd", "EffectiveCost", "ListCost",
            "ContractedCost", "InvoiceIssuerName", "ProviderName", "PublisherName", "ServiceCategory", "ServiceName"]
CHARGE_CATEGORIES = ["Usage", "Purchase", "Tax", "Credit", "Adjustment"]


def to_focus(columns: dict, n: int) -> pa.Table:
    """Build a table with exactly the FOCUS columns; anything not supplied becomes null."""
    unknown = set(columns) - set(FOCUS_SCHEMA.names)
    if unknown:
        raise ValueError(f"Not FOCUS 1.0 columns: {sorted(unknown)}")
    arrays = []
    for field in FOCUS_SCHEMA:
        col = columns.get(field.name)
        if col is None:
            arrays.append(pa.nulls(n, field.type))
        elif isinstance(col, (str, float)):
            arrays.append(pa.array([col] * n, field.type))
        else:
            arrays.append(col.cast(field.type))
    return pa.table(arrays, schema=FOCUS_SCHEMA)


def validate(table: pa.Table) -> None:
    """Stop the pipeline instead of letting bad billing data through."""
    if table.schema.names != FOCUS_SCHEMA.names:
        raise ValueError("Columns do not match FOCUS 1.0")
    for name in REQUIRED:
        if table[name].null_count:
            raise ValueError(f"{name} has {table[name].null_count} empty values")
    bad = set(pc.unique(table["ChargeCategory"]).to_pylist()) - set(CHARGE_CATEGORIES)
    if bad:
        raise ValueError(f"Invalid ChargeCategory: {bad}")
    if pc.any(pc.less_equal(table["ChargePeriodEnd"], table["ChargePeriodStart"])).as_py():
        raise ValueError("ChargePeriodEnd must be after ChargePeriodStart")
    currencies = pc.unique(table["BillingCurrency"]).to_pylist()
    if len(currencies) > 1:
        raise ValueError(f"Mixed currencies {currencies}: convert to one currency first")
