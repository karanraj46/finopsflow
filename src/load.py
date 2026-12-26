"""STEP 3 - Load the FOCUS files and business data into DuckDB."""
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "finopsflow.duckdb"


def main():
    with duckdb.connect(str(DB)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw")
        con.execute(f"CREATE OR REPLACE TABLE raw.focus_costs AS "
                    f"SELECT * FROM read_parquet('{(ROOT / 'data/focus').as_posix()}/*.parquet')")
        for name in ("telemetry", "deployments"):
            con.execute(f"CREATE OR REPLACE TABLE raw.{name} AS "
                        f"SELECT * FROM read_csv('{(ROOT / 'data/raw').as_posix()}/{name}.csv', header=true)")
        for provider, n, total in con.execute(
                "SELECT ProviderName, count(*), sum(BilledCost) FROM raw.focus_costs GROUP BY 1 ORDER BY 1").fetchall():
            print(f"  {provider:10} {n:>7,} rows  ${total:,.2f}")


if __name__ == "__main__":
    main()
