"""STEP 1 - Make big MOCK billing files, in the same style AWS and Azure use.

    python step1_make_mock_bills.py                 about 5 million rows
    python step1_make_mock_bills.py --rows 100000   small and quick, good for a first try

AWS   -> one compressed CSV per month, one row per resource per HOUR
Azure -> one CSV per month, one row per resource per DAY
"""
import argparse
import shutil
from pathlib import Path
import duckdb

RAW = Path(__file__).parent / "data" / "raw"
MONTHS = ["2026-09", "2026-10", "2026-11"]
HOURS, DAYS = 91 * 24, 91

AWS_SQL = """
COPY (
  WITH services(n, code, name, usage_type, unit, rate, base) AS (VALUES
      (0, 'AmazonEC2', 'Amazon Elastic Compute Cloud', 'BoxUsage:m6i.large', 'Hrs', 0.111, 1.0),
      (1, 'AmazonRDS', 'Amazon Relational Database Service', 'InstanceUsage:db.r6g.large', 'Hrs', 0.252, 1.0),
      (2, 'AmazonS3', 'Amazon Simple Storage Service', 'TimedStorage-ByteHrs', 'GB-Mo', 0.024, 0.8),
      (3, 'AWSLambda', 'AWS Lambda', 'Lambda-GB-Second', 'GB-Seconds', 0.0000166667, 900.0)),
  lines AS (
    SELECT h, r, s.*, base * (0.8 + (hash(r, h) % 1000) / 2500.0) AS qty
    FROM generate_series(TIMESTAMP '{month}-01', TIMESTAMP '{month}-01' + INTERVAL 1 MONTH - INTERVAL 1 HOUR, INTERVAL 1 HOUR) t(h)
    CROSS JOIN range({resources}) x(r)
    JOIN services s ON s.n = r % 4),
  -- about 1 line in 1,000 is delivered twice, as can happen with real exports
  delivered AS (SELECT * FROM lines UNION ALL SELECT * FROM lines WHERE hash(r, h, 'dup') % 1000 = 0)
  SELECT md5(concat_ws('-', r, h))                        AS "identity/LineItemId",
         '111111111111'                                   AS "bill/PayerAccountId",
         CAST(200000000000 + r % 12 AS VARCHAR)           AS "lineItem/UsageAccountId",
         'Usage'                                          AS "lineItem/LineItemType",
         strftime(h, '%Y-%m-%dT%H:%M:%SZ')                AS "lineItem/UsageStartDate",
         code                                             AS "lineItem/ProductCode",
         name                                             AS "product/ProductName",
         usage_type                                       AS "lineItem/UsageType",
         'arn:aws:demo:eu-west-2:resource/' || r          AS "lineItem/ResourceId",
         printf('%.8f', qty)                              AS "lineItem/UsageAmount",
         unit                                             AS "pricing/unit",
         'USD'                                            AS "lineItem/CurrencyCode",
         printf('%.8f', qty * rate)                       AS "lineItem/UnblendedCost",
         CASE WHEN r % 10 = 9 THEN '' ELSE ['web','platform','data','ai'][1 + r % 4] END AS "resourceTags/user:team"
  FROM delivered ORDER BY h
) TO '{path}' (HEADER, DELIMITER ',', COMPRESSION gzip)"""

AZURE_SQL = """
COPY (
  WITH services(n, family, category, meter, unit, rate, base) AS (VALUES
      (0, 'Compute', 'Virtual Machines', 'D4s v5', '1 Hour', 0.222, 24.0),
      (1, 'Storage', 'Storage', 'Hot LRS Data Stored', '1 GB/Month', 0.021, 40.0),
      (2, 'Databases', 'Azure SQL Database', 'vCore', '1 Hour', 0.253, 12.0),
      (3, 'Networking', 'Bandwidth', 'Standard Data Transfer Out', '1 GB', 0.087, 9.0))
  SELECT 'AZ-900-DEMO'                                    AS BillingAccountId,
         'sub-' || r % 8                                  AS SubscriptionId,
         strftime(d, '%m/%d/%Y')                          AS "Date",
         family AS ServiceFamily, category AS MeterCategory, meter AS MeterName,
         '/subscriptions/sub-' || r % 8 || '/resourceGroups/prod/providers/demo/' || r AS ResourceId,
         printf('%.8f', base * (0.8 + (hash(r, d) % 1000) / 2500.0))        AS Quantity,
         unit AS UnitOfMeasure, 'USD' AS BillingCurrencyCode,
         printf('%.8f', base * (0.8 + (hash(r, d) % 1000) / 2500.0) * rate) AS CostInBillingCurrency,
         'Usage' AS ChargeType,
         CASE WHEN r % 10 = 9 THEN '' ELSE '"team": "' || ['web','platform','data','ai'][1 + r % 4] || '"' END AS Tags
  FROM generate_series(TIMESTAMP '{month}-01', TIMESTAMP '{month}-01' + INTERVAL 1 MONTH - INTERVAL 1 DAY, INTERVAL 1 DAY) t(d)
  CROSS JOIN range({resources}) x(r) JOIN services s ON s.n = r % 4
  ORDER BY d
) TO '{path}' (HEADER, DELIMITER ',')"""


def make(rows: int, out: Path = RAW) -> None:
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    aws_resources = max(4, round(rows * 0.8 / HOURS))   # 80% of rows are AWS
    azure_resources = max(4, round(rows * 0.2 / DAYS))
    with duckdb.connect() as con:
        for m in MONTHS:
            aws, azure = out / f"aws_cur_{m}.csv.gz", out / f"azure_cost_{m}.csv"
            con.execute(AWS_SQL.format(month=m, resources=aws_resources, path=aws.as_posix()))
            con.execute(AZURE_SQL.format(month=m, resources=azure_resources, path=azure.as_posix()))
            for f in (aws, azure):
                print(f"  {f.name:26} {f.stat().st_size / 1e6:8.1f} MB")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=int, default=5_000_000)
    make(p.parse_args().rows)
