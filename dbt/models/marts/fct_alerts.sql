-- Joins unusual days that follow each other into ONE alert, so a two-week problem is not 14 alerts.
with marked as (
    select *, usage_date - cast(row_number() over (partition by metric order by usage_date) as integer) as run_id
    from {{ ref('fct_anomalies') }}
)
select metric, min(usage_date) as first_day, max(usage_date) as last_day, count(*) as days,
       max_by(value, pct_above_normal) as peak_value,
       max_by(normal_value, pct_above_normal) as normal_value,
       max(pct_above_normal) as peak_pct_above_normal
from marked
group by metric, run_id
