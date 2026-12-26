-- One row per charge, with the tags opened up into normal columns.
select
    cast(ChargePeriodStart as date)                                      as usage_date,
    ProviderName                                                         as provider,
    ServiceCategory                                                      as service_category,
    ServiceName                                                          as service,
    ResourceName                                                         as resource_name,
    ChargeCategory                                                       as charge_category,
    coalesce(json_extract_string(Tags, '$.team'), 'untagged')            as team,
    coalesce(json_extract_string(Tags, '$.tier'), 'untagged')            as tier_tag,
    BilledCost                                                           as billed_cost,
    EffectiveCost                                                        as effective_cost
from {{ source('raw', 'focus_costs') }}
