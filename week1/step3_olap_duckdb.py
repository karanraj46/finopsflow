"""STEP 3 - OLAP setup: load the Parquet files into DuckDB and measure the speed.

    python step3_olap_duckdb.py

What makes it fast:
  - columnar storage: a query reads only the columns it needs
  - rows sorted by date: DuckDB skips blocks of dates the query does not ask for
  - ENUM types: repeated words such as service names are stored as small numbers
  - a small daily summary table for the dashboard
"""
import statistics
import time
from pathlib import Path
import duckdb

HERE = Path(__file__).parent
PARQUET, RAW, DB = HERE / "data/parquet", HERE / "data/raw", HERE / "data/week1.duckdb"

QUERIES = {
    "Total spend by provider": "SELECT provider, sum(cost) FROM {t} GROUP BY 1",
    "Monthly spend by service": "SELECT date_trunc('month', usage_date) m, service, sum(cost) FROM {t} GROUP BY 1, 2",
    "One week, by team": "SELECT team, sum(cost) FROM {t} WHERE usage_date BETWEEN '2026-11-02' AND '2026-11-08' GROUP BY 1",
    "Top 10 resources": "SELECT resource_id, sum(cost) c FROM {t} GROUP BY 1 ORDER BY c DESC LIMIT 10",
}


def build(parquet: Path = PARQUET, db: Path = DB) -> dict:
    db.unlink(missing_ok=True)
    with duckdb.connect(str(db)) as con:
        # Both clouds side by side. Renaming to the full FOCUS standard is the next stage.
        con.execute(f"""
            CREATE TEMP VIEW all_bills AS
            SELECT 'AWS' AS provider, CAST(usage_start AS DATE) AS usage_date, service, resource_id,
                   coalesce(nullif(team, ''), 'untagged') AS team, quantity, currency, cost
            FROM (SELECT * FROM read_parquet('{(parquet / 'aws').as_posix()}/*/*.parquet')
                  QUALIFY row_number() OVER (PARTITION BY line_item_id) = 1)      -- count repeated lines once
            UNION ALL
            SELECT 'Azure', CAST(usage_start AS DATE), service, resource_id,
                   coalesce(json_extract_string('{{' || tags || '}}', '$.team'), 'untagged'), quantity, currency, cost
            FROM read_parquet('{(parquet / 'azure').as_posix()}/*/*.parquet')""")
        for col in ("provider", "service", "team"):
            con.execute(f"CREATE TYPE {col}_type AS ENUM (SELECT DISTINCT {col} FROM all_bills ORDER BY 1)")
        con.execute("""
            CREATE TABLE costs AS
            SELECT provider::provider_type AS provider, usage_date, service::service_type AS service,
                   team::team_type AS team, resource_id, quantity, currency, cost
            FROM all_bills ORDER BY usage_date, provider, service""")
        con.execute("""
            CREATE TABLE daily_costs AS
            SELECT usage_date, provider, service, team, sum(cost) AS cost, count(*) AS line_items
            FROM costs GROUP BY ALL ORDER BY usage_date""")

        def one(sql):
            return con.execute(sql).fetchone()
        aws = f"read_parquet('{(parquet / 'aws').as_posix()}/*/*.parquet')"
        azure = f"read_parquet('{(parquet / 'azure').as_posix()}/*/*.parquet')"
        in_rows, in_cost = one(f"SELECT count(*), sum(cost) FROM (SELECT cost FROM {aws} UNION ALL SELECT cost FROM {azure})")
        dup_rows, dup_cost = one(f"""SELECT count(*), coalesce(sum(cost), 0) FROM (SELECT cost FROM {aws}
                                     QUALIFY row_number() OVER (PARTITION BY line_item_id) > 1)""")
        rows, cost = one("SELECT count(*), sum(cost) FROM costs")
        daily = one("SELECT sum(cost) FROM daily_costs")[0]
        if rows != in_rows - dup_rows or cost != in_cost - dup_cost or daily != cost:
            raise ValueError("Totals do not match: do not use this database")
        if one("SELECT count(DISTINCT currency) FROM costs")[0] != 1:
            raise ValueError("More than one currency: convert first, then add up")
    print(f"  Parquet rows      {in_rows:>12,}   ${in_cost:,.2f}")
    print(f"  Repeated lines   -{dup_rows:>12,}  -${dup_cost:,.2f}")
    print(f"  In DuckDB         {rows:>12,}   ${cost:,.2f}   (totals match exactly)")
    return {"rows": rows, "cost": cost, "duplicates": dup_rows}


def timed(con, sql: str, repeat: int = 5) -> float:
    times = []
    for _ in range(repeat):
        t = time.perf_counter()
        con.execute(sql).fetchall()
        times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times)


def benchmark() -> None:
    with duckdb.connect(str(DB), read_only=True) as con:
        print(f"\n  {'Query (median of 5 runs)':28}{'detail table':>14}{'daily summary':>16}")
        for name, sql in QUERIES.items():
            detail = timed(con, sql.format(t="costs"))
            daily = "-" if "resource_id" in sql else f"{timed(con, sql.format(t='daily_costs')):.1f} ms"
            print(f"  {name:28}{detail:>11.1f} ms{daily:>16}")
        csv = timed(con, f"""SELECT "product/ProductName", sum("lineItem/UnblendedCost"::DOUBLE)
                             FROM read_csv('{RAW.as_posix()}/aws_cur_*.csv.gz', all_varchar=true) GROUP BY 1""", 1)
        table = timed(con, "SELECT service, sum(cost) FROM costs WHERE provider = 'AWS' GROUP BY 1")
        print(f"\n  Same question, AWS spend by service:  raw CSV {csv:,.0f} ms   DuckDB table {table:.1f} ms")


if __name__ == "__main__":
    if not PARQUET.exists():
        raise SystemExit("No Parquet files found. Run step2_ingest_to_parquet.py first.")
    build()
    benchmark()
