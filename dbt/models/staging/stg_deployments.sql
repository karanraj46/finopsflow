select cast(deploy_date as date) as deploy_date, version, description
from {{ source('raw', 'deployments') }}
