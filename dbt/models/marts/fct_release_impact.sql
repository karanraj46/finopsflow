-- Unit cost per service in the days before and after each release (the waterfall chart).
-- cost_per_user = total cost / total user-days, so the service lines add up exactly.
{% set n = var('impact_window_days') %}
with windows as (
    select version, deploy_date, 'before' as period,
           deploy_date - {{ n }} as first_day, deploy_date - 1 as last_day from {{ ref('stg_deployments') }}
    union all
    select version, deploy_date, 'after', deploy_date, deploy_date + {{ n - 1 }} from {{ ref('stg_deployments') }}
),
users as (
    select w.version, w.period, t.tier, sum(t.active_users) as user_days
    from windows w join {{ ref('stg_telemetry') }} t on t.usage_date between w.first_day and w.last_day
    group by all
),
costs as (
    select w.version, w.deploy_date, w.period, c.tier, c.provider, c.service, sum(c.cost) as cost
    from windows w join {{ ref('fct_cost_by_tier_daily') }} c on c.usage_date between w.first_day and w.last_day
    group by all
)
select c.version, c.deploy_date, c.tier, c.provider, c.service,
       coalesce(sum(c.cost / u.user_days) filter (where c.period = 'before'), 0) as cost_per_user_before,
       coalesce(sum(c.cost / u.user_days) filter (where c.period = 'after'), 0)  as cost_per_user_after,
       cost_per_user_after - cost_per_user_before                                as change
from costs c join users u using (version, period, tier)
group by all
