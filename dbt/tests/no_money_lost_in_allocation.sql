-- The most important test: allocated cost must equal the usage cost on the bill, every day.
-- A dbt test passes when it returns zero rows.
with bill as (
    select usage_date, sum(effective_cost) as cost from {{ ref('stg_costs') }}
    where charge_category = 'Usage' group by 1
), allocated as (
    select usage_date, sum(cost) as cost from {{ ref('fct_cost_by_tier_daily') }} group by 1
)
select * from bill full join allocated using (usage_date)
where abs(coalesce(bill.cost, 0) - coalesce(allocated.cost, 0)) > 0.01
