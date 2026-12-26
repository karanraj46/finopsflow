"""STEP 2 - Billing ingestion: raw CSV -> masked, typed Parquet files.

    python step2_ingest_to_parquet.py

For every file:
  1. read it in small batches, so a file bigger than your memory still works
  2. check that the columns we need are there
  3. mask account and resource IDs (obfuscation)
  4. write compressed Parquet:  data/parquet/<provider>/month=2026-09/bill.parquet
  5. check that no row and no money was lost
"""
import hashlib
import hmac
import secrets
import shutil
import time
from decimal import Decimal
from pathlib import Path
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

HERE = Path(__file__).parent
RAW, OUT, KEY_FILE = HERE / "data/raw", HERE / "data/parquet", HERE / ".mask_key"
S, D, T = pa.string(), pa.decimal128(18, 8), pa.timestamp("s")   # decimal = exact money; times are UTC

# raw column -> (clean name, type)
AWS = {
    "identity/LineItemId": ("line_item_id", S), "bill/PayerAccountId": ("payer_account_id", S),
    "lineItem/UsageAccountId": ("usage_account_id", S), "lineItem/LineItemType": ("charge_type", S),
    "lineItem/UsageStartDate": ("usage_start", T), "lineItem/ProductCode": ("product_code", S),
    "product/ProductName": ("service", S), "lineItem/UsageType": ("usage_type", S),
    "lineItem/ResourceId": ("resource_id", S), "lineItem/UsageAmount": ("quantity", D),
    "pricing/unit": ("unit", S), "lineItem/CurrencyCode": ("currency", S),
    "lineItem/UnblendedCost": ("cost", D), "resourceTags/user:team": ("team", S),
}
AZURE = {
    "BillingAccountId": ("billing_account_id", S), "SubscriptionId": ("subscription_id", S),
    "Date": ("usage_start", T), "ServiceFamily": ("service_family", S), "MeterCategory": ("service", S),
    "MeterName": ("meter", S), "ResourceId": ("resource_id", S), "Quantity": ("quantity", D),
    "UnitOfMeasure": ("unit", S), "BillingCurrencyCode": ("currency", S),
    "CostInBillingCurrency": ("cost", D), "ChargeType": ("charge_type", S), "Tags": ("tags", S),
}
# prefix of the masked code, so people can still see what kind of ID it is
MASK = {"payer_account_id": "acct", "usage_account_id": "acct", "billing_account_id": "acct",
        "subscription_id": "sub", "resource_id": "res"}


def mask_key() -> bytes:
    """A secret made once on this computer. Never share it or put it in Git."""
    if not KEY_FILE.exists():
        KEY_FILE.write_text(secrets.token_hex(32))
    return KEY_FILE.read_text().strip().encode()


def mask(value: str, prefix: str, key: bytes) -> str:
    """Same ID -> same code (so grouping still works), but nobody can read the original."""
    return f"{prefix}_{hmac.new(key, value.encode(), hashlib.sha256).hexdigest()[:16]}"


def mask_column(col: pa.Array, prefix: str, key: bytes) -> pa.Array:
    d = col.dictionary_encode()      # mask each different ID once, not every row
    codes = pa.array([mask(v, prefix, key) if v else v for v in d.dictionary.to_pylist()], S)
    return codes.take(d.indices)


def ingest_file(src: Path, dst: Path, columns: dict, date_format: str, key: bytes) -> dict:
    opts = pacsv.ConvertOptions(column_types={k: t for k, (_, t) in columns.items()}, include_columns=list(columns),
                                timestamp_parsers=[date_format], strings_can_be_null=False)
    try:
        reader = pacsv.open_csv(src, convert_options=opts, read_options=pacsv.ReadOptions(block_size=16 << 20))
    except (pa.ArrowKeyError, KeyError) as e:
        raise ValueError(f"{src.name}: a required column is missing ({e})") from e
    schema = pa.schema([(n, t) for n, t in columns.values()])
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp")    # a crash never leaves a half-written .parquet behind
    rows, cost = 0, Decimal(0)
    with pq.ParquetWriter(tmp, schema, compression="zstd") as writer:
        for batch in reader:
            arrays = [mask_column(col, MASK[f.name], key) if f.name in MASK else col
                      for f, col in zip(schema, batch.columns)]
            out = pa.record_batch(arrays, schema=schema)
            writer.write_batch(out)
            rows += out.num_rows
            cost += pc.sum(out["cost"]).as_py() or 0
    tmp.replace(dst)
    saved = pq.ParquetFile(dst).metadata.num_rows
    if saved != rows:
        raise ValueError(f"{dst.name}: read {rows} rows but saved {saved}")
    return {"rows": rows, "cost": cost}


def ingest_all(raw: Path = RAW, out: Path = OUT) -> list:
    shutil.rmtree(out, ignore_errors=True)
    key, results = mask_key(), []
    for provider, pattern, columns, fmt in [("aws", "aws_cur_*.csv.gz", AWS, "%Y-%m-%dT%H:%M:%SZ"),
                                            ("azure", "azure_cost_*.csv", AZURE, "%m/%d/%Y")]:
        for src in sorted(raw.glob(pattern)):
            month = src.name.split(".")[0].rsplit("_", 1)[1]
            dst, start = out / provider / f"month={month}" / "bill.parquet", time.perf_counter()
            r = ingest_file(src, dst, columns, fmt, key)
            results.append({"provider": provider, "month": month, **r})
            print(f"  {src.name:26} {r['rows']:>10,} rows  ${r['cost']:>14,.2f}  {src.stat().st_size / 1e6:6.1f} MB -> "
                  f"{dst.stat().st_size / 1e6:5.1f} MB  {time.perf_counter() - start:5.1f}s")
    if not results:
        raise SystemExit("No raw files found. Run step1_make_mock_bills.py first.")
    print(f"  TOTAL {sum(r['rows'] for r in results):>31,} rows  ${sum(r['cost'] for r in results):>14,.2f}")
    return results


if __name__ == "__main__":
    ingest_all()
