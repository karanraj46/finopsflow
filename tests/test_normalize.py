"""Unit tests for the FOCUS converter. Run: python -m pytest"""
import json
from datetime import date, datetime
import pyarrow as pa
import pyarrow.compute as pc
import pytest
from src.focus_schema import FOCUS_SCHEMA, validate
from src.generate_data import aws_row
from src.normalize import normalize_aws, normalize_azure


def aws(line_id="1", kind="Usage", code="AmazonEC2"):
    row = aws_row(date(2026, 9, 1), date(2026, 10, 1), kind, datetime(2026, 9, 1, 5), datetime(2026, 9, 1, 6),
                  "AmazonEC2", "Box", "Hrs", "i-1", "web", "premium", 2, 0.5, 1.0, "x")
    return {**row, "identity_line_item_id": line_id, "line_item_product_code": code}


AZURE = {"BillingAccountId": "A", "BillingAccountName": "Demo", "BillingPeriodStartDate": "09/01/2026",
         "BillingPeriodEndDate": "09/30/2026", "SubscriptionId": "s", "SubscriptionName": "prod", "Date": "09/02/2026",
         "ServiceFamily": "Compute", "MeterCategory": "Virtual Machines", "MeterName": "D4", "MeterId": "m",
         "UnitOfMeasure": "1 Hour", "Quantity": 10.0, "EffectivePrice": 0.2, "CostInBillingCurrency": 2.0,
         "PayGPrice": 0.2, "BillingCurrencyCode": "USD", "ResourceLocation": "uksouth", "ResourceId": "/x",
         "ResourceName": "x", "ChargeType": "Usage", "Frequency": "UsageBased", "Tags": '"team": "data"'}


def test_both_clouds_have_the_same_43_columns():
    a = normalize_aws(pa.Table.from_pylist([aws()]))
    b = normalize_azure(pa.Table.from_pylist([AZURE]))
    assert a.schema == b.schema == FOCUS_SCHEMA and len(FOCUS_SCHEMA) == 43
    validate(pa.concat_tables([a, b]))


def test_duplicate_lines_are_counted_once():
    t = normalize_aws(pa.Table.from_pylist([aws("1"), aws("1"), aws("2")]))
    assert t.num_rows == 2 and pc.sum(t["BilledCost"]).as_py() == 2.0


def test_azure_dates_and_tags():
    r = normalize_azure(pa.Table.from_pylist([AZURE])).to_pylist()[0]
    assert r["ChargePeriodStart"] == datetime(2026, 9, 2) and r["ChargePeriodEnd"] == datetime(2026, 9, 3)
    assert r["BillingPeriodEnd"] == datetime(2026, 10, 1)
    assert json.loads(r["Tags"]) == {"team": "data"}


def test_unknown_service_stops_the_pipeline():
    with pytest.raises(ValueError, match="No FOCUS mapping"):
        normalize_aws(pa.Table.from_pylist([aws(code="AmazonNew")]))


def test_mixed_currencies_are_rejected():
    a = normalize_aws(pa.Table.from_pylist([aws()]))
    b = normalize_azure(pa.Table.from_pylist([{**AZURE, "BillingCurrencyCode": "GBP"}]))
    with pytest.raises(ValueError, match="Mixed currencies"):
        validate(pa.concat_tables([a, b]))
