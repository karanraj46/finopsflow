# FinOpsFlow

Cloud cost intelligence and unit economics engine. It turns AWS and Azure bills into one standard
format (FOCUS 1.0), joins them with app usage, and answers: **"What did one premium user cost us last Tuesday?"**

> All data in this project is **simulated**. The 40% cost increase after release v4.2.0 was put into the
> sample data on purpose, to match the project brief. The pipeline finds it from the numbers.

## Weekly plan

- **Week 1:** billing ingestion and OLAP setup with about 5 million mock rows. See [`week1/README.md`](week1/README.md).

The rest of this page describes the full small-scale demo.

## Run it

You need Python 3.10 to 3.13, and Node.js 22 or newer for the dashboard.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python run_pipeline.py             # runs all 5 data steps
python -m pytest                   # tests the FOCUS converter

cd dashboard
npm install
npm run dev                        # open the address it prints
npm run build                      # creates dist/index.html, one file you can share
```

To look at the result without installing anything, double-click `dashboard.html`.

## How it works

```
AWS bill (Parquet) ─┐
                    ├─> FOCUS converter ─> DuckDB ─> dbt models ─> data.json ─> React dashboard
Azure bill (CSV) ───┘    (PyArrow)           ^
App usage, releases (CSV) ───────────────────┘
```

| Module in the brief | Tool used here | Files |
|---|---|---|
| FOCUS Standardization Engine | Python, Apache Arrow | `src/focus_schema.py`, `src/normalize.py` |
| High-Speed OLAP Database | DuckDB | `src/load.py` |
| Unit Economics Pipeline | dbt | `dbt/models/` |
| Financial Dashboard | React, ECharts | `dashboard/src/` |

## Learn it step by step

Do one step at a time. Do not move on until you can answer the question.

**Step 1. Look at the raw data** (`src/generate_data.py`)
Open the files in `data/raw`. AWS and Azure use different column names, date formats and tag styles.
*Question: which AWS column and which Azure column both mean "cost"?*

**Step 2. Convert to FOCUS** (`src/normalize.py`)
Each vendor column is mapped to one of the 43 FOCUS columns. The code also removes repeated AWS lines
(same line item ID), changes Azure end dates, and stops if it meets a service it does not know.
*Question: why is stopping better than guessing?*

**Step 3. Load into DuckDB** (`src/load.py`)
Both clouds now sit in one table, `raw.focus_costs`. Try it:

```python
import duckdb
con = duckdb.connect("data/finopsflow.duckdb", read_only=True)
con.sql("SELECT ProviderName, ServiceName, round(sum(BilledCost)) AS cost FROM raw.focus_costs GROUP BY ALL ORDER BY cost DESC").show()
```

*Question: why is a columnar database fast at adding up one column?*

**Step 4. Calculate unit economics** (`dbt/models/marts/`)
Read the models in this order:

1. `fct_cost_by_tier_daily`: decides which customer type caused each dollar
2. `fct_unit_economics_daily`: cost, revenue and profit per user
3. `fct_release_impact`: 14 days before a release against 14 days after
4. `fct_anomalies` and `fct_alerts`: unusual days

*Question: a shared server costs $100. Premium users made 60% of API calls. How much is premium's share?*

**Step 5. Build the dashboard** (`dashboard/src/App.jsx`)
Change one label, save, and watch the page update. Then add one chart of your own.

## The important decisions (you will be asked about these)

- **Shared costs** are split by share of API calls. This is a choice, not a fact. CPU time would be more accurate if you can get it.
- **Tax and credits** stay in the total bill but not in cost per user, because users do not cause them.
- **Profit** here means revenue minus cloud cost only. Salaries and other costs are not included.
- **Alerts** compare a day with the previous four same weekdays, so quiet weekends do not cause false alarms.
- **The 40%** is a before/after comparison. It shows timing, not proof. EC2 resource `i-0ai-premium` is the next place to look.
- **DuckDB instead of ClickHouse or Spark**: it needs no server and suits this data size. For hundreds of millions of rows,
  convert one day or month at a time and test ClickHouse. That scale has not been tested here.

## Using real data

1. Put your files in `data/raw` with the same names and columns, then run `python run_pipeline.py --keep-raw`.
2. When the converter reports an unknown service, add it to the mapping at the top of `src/normalize.py`.
3. Remove the "Simulated data" badge in `App.jsx` only when every input is real.

Not supported yet: Google Cloud, reserved instances and savings plans, refunds, mixed currencies, and purchases that
cover several days. The converter stops with an error for unknown charge types and mixed currencies.
Before a public release, check your output with the official FOCUS validator. This project has its own basic checks only.

## Ideas to make it your own

- Add Google Cloud: write `normalize_gcp()` and a test for it
- Add a new measure, such as cost per 1,000 API calls (already in `fct_unit_economics_daily`)
- Schedule the pipeline daily with cron
- Send an email when `fct_alerts` has a new row
