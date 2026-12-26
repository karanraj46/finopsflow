-- Who caused each dollar?
--   Resource tagged premium/free -> 100% to that tier (direct)
--   Shared or untagged resource  -> split between tiers by API-call share
-- Tax and credits are left out: they are not caused by serving users.
with daily as (
    select usage_date, provider, service_category, service, team, tier_tag,
           sum(effective_cost) as cost
    from {{ ref('stg_costs') }}
    where charge_category = 'Usage'
    group by all
)
select d.usage_date, d.provider, d.service_category, d.service, d.team, t.tier,
       case when d.tier_tag = t.tier then 'direct' else 'shared' end                as allocation,
       d.cost * case when d.tier_tag = t.tier then 1 else t.api_share end           as cost
from daily d
join {{ ref('stg_telemetry') }} t
  on t.usage_date = d.usage_date
 and (d.tier_tag = t.tier or d.tier_tag not in ('premium', 'free'))
