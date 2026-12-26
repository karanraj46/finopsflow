# Week 1: billing ingestion and OLAP setup

All data here is **mock data**. No real company bill is used.

## Run it

From the main `finopsflow` folder, with the virtual environment active (see the main README):

```bash
cd week1
python step1_make_mock_bills.py --rows 100000    # first try: small and quick
python step2_ingest_to_parquet.py
python step3_olap_duckdb.py
python -m pytest test_week1.py
```

When that works, run step 1 again without `--rows` for about 5 million rows, then steps 2 and 3.
You need about 500 MB of free disk space.

## Day by day

| Day | Do this | You are done when you can explain |
|---|---|---|
| 1 | Run everything with 100,000 rows. Open one Azure CSV and look at the columns | What one row of a cloud bill means |
| 2 | Read step 2: batches, column types, Parquet | Why we do not load the whole file into memory |
| 3 | Read `mask()` in step 2. Compare a raw ID with its masked code | Why the same ID must always get the same code |
| 4 | Read step 3. Write 3 SQL queries of your own on `costs` | Why DuckDB is faster than reading the CSV |
| 5 | Run 5 million rows, run the tests, write your results | How you know no money was lost |

## Task 1: billing ingestion (step 2)

1. **Read in batches** of 16 MB, so memory use stays low even for big files.
2. **Check columns.** If one is missing, the pipeline stops with a clear message.
3. **Mask IDs.** `arn:aws:demo...` becomes something like `res_c8facbd18519d442`. The secret key is in `.mask_key`.
   Never share that file or put it in Git. If you delete it, new codes will not match old ones.
4. **Write Parquet**, one folder per provider and month.
5. **Compare totals.** Rows and money are counted for each file.

Costs use exact decimals, not floats, because floats create small rounding errors when you add millions of rows.

## Task 2: OLAP setup (step 3)

- **Columnar storage:** a query reads only the columns it needs.
- **Sorted by date:** DuckDB can skip dates the query does not ask for.
- **ENUM types:** repeated words are stored as small numbers.
- **Daily summary table:** very small, made for dashboards.
- **Repeated AWS lines** (same line item ID) are counted once.

## Try these queries

```python
import duckdb
con = duckdb.connect("data/week1.duckdb", read_only=True)
con.sql("SELECT service, sum(cost) AS cost FROM costs GROUP BY 1 ORDER BY 2 DESC").show()
con.sql("SELECT team, sum(cost) AS cost FROM costs GROUP BY 1 ORDER BY 2 DESC").show()
con.sql("SELECT usage_date, sum(cost) AS cost FROM daily_costs GROUP BY 1 ORDER BY 1").show()
```

## Questions your manager may ask

- **Why Parquet?** It is smaller than CSV, keeps column types, and a query can read only some columns.
- **Why DuckDB and not ClickHouse?** DuckDB needs no server and handles millions of rows on a laptop. ClickHouse makes sense when many people query at once or the data is much bigger.
- **Is masking the same as anonymous?** No. Anyone who has the key can match IDs again, so the key must stay secret.
- **Is this FOCUS already?** Not yet. This week keeps each vendor's own data and makes one simple shared table. Mapping to all FOCUS columns comes next; `../src/normalize.py` shows how it works on the small sample.
