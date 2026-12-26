-- api_share = this tier's share of the day's API calls. Used to split shared costs fairly.
select
    cast(usage_date as date) as usage_date,
    tier,
    active_users,
    api_calls,
    revenue_usd,
    api_calls * 1.0 / sum(api_calls) over (partition by usage_date) as api_share
from {{ source('raw', 'telemetry') }}
