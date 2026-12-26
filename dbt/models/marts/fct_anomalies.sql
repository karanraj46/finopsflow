-- A day is unusual when cost is far above the average of the previous 4 SAME weekdays.
-- (Comparing Saturday with Friday would raise false alarms: weekends have fewer users.)
with series as (
    select usage_date, 'Cost per ' || tier || ' user' as metric, cost_per_user as value
    from {{ ref('fct_unit_economics_daily') }}
    union all
    select usage_date, 'Daily spend: ' || provider || ' ' || service, sum(cost)
    from {{ ref('fct_cost_by_tier_daily') }} group by all
),
compared as (
    select *,
        avg(value)   over w as normal_value,
        count(value) over w as weeks_of_history
    from series
    window w as (partition by metric, dayofweek(usage_date) order by usage_date
                 rows between 4 preceding and 1 preceding)
)
select usage_date, metric, value, normal_value, value / normal_value - 1 as pct_above_normal
from compared
where weeks_of_history >= 3
  and value > normal_value * (1 + {{ var('anomaly_threshold') }})
