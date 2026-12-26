"""STEP 5 - Save small, ready-made results for the React dashboard."""
import json
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
QUERIES = {
    "unit": """select usage_date as date, tier, active_users as users, cost, revenue_usd as revenue,
                      cost_per_user, profit_per_user from analytics.fct_unit_economics_daily order by 1, 2""",
    "services": """select usage_date as date, tier, provider, service, sum(cost) as cost
                   from analytics.fct_cost_by_tier_daily group by all order by 1, 2, 5 desc""",
    "flow": """select provider, service_category as category, team, tier, sum(cost) as cost
               from analytics.fct_cost_by_tier_daily group by all order by all""",
    "impact": "select * from analytics.fct_release_impact order by deploy_date, tier, change desc",
    "releases": "select deploy_date as date, version, description from analytics.stg_deployments order by 1",
    "alerts": "select * from analytics.fct_alerts order by first_day desc, metric",
    "bill": "select charge_category as category, sum(billed_cost) as cost from analytics.stg_costs group by 1 order by 2 desc",
    "untagged": """select resource_name as resource, service, sum(billed_cost) as cost from analytics.stg_costs
                   where charge_category = 'Usage' and team = 'untagged' group by all order by 3 desc""",
}


def main():
    out = {}
    with duckdb.connect(str(ROOT / "data/finopsflow.duckdb"), read_only=True) as con:
        for name, sql in QUERIES.items():
            cur = con.execute(sql)
            cols = [c[0] for c in cur.description]
            out[name] = [{c: (round(v, 6) if isinstance(v, float) else v if isinstance(v, (int, str)) else str(v)[:10])
                          for c, v in zip(cols, row)} for row in cur.fetchall()]
    path = ROOT / "dashboard/src/data.json"
    path.write_text(json.dumps(out, separators=(",", ":")))
    print(f"  {path.relative_to(ROOT)}  ({path.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
