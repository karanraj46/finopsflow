-- The main table: cost, revenue and profit for ONE user, per day and tier.
with cost as (
    select usage_date, tier, sum(cost) as cost
    from {{ ref('fct_cost_by_tier_daily') }}
    group by all
)
select t.usage_date, t.tier, t.active_users, t.api_calls, t.revenue_usd, c.cost,
       c.cost / nullif(t.active_users, 0)                     as cost_per_user,
       c.cost / nullif(t.api_calls, 0) * 1000                 as cost_per_1000_calls,
       t.revenue_usd / nullif(t.active_users, 0)              as revenue_per_user,
       (t.revenue_usd - c.cost) / nullif(t.active_users, 0)   as profit_per_user
from {{ ref('stg_telemetry') }} t
join cost c using (usage_date, tier)
