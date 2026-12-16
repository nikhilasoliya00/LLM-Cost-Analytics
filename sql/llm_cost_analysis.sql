-- LLM cost analysis queries (SQLite)
-- Every query starts with a header line of the form  -- [name] description
-- The notebook loads them by name. The view usage_cost (created in build_database.py)
-- holds one row per feature, model and day with the cost in USD.

-- [data_overview] Size and coverage of the usage data
select count(*)                       as rows,
       min(date)                      as first_day,
       max(date)                      as last_day,
       count(distinct feature)        as features,
       count(distinct team)           as teams,
       sum(requests)                  as total_requests,
       round(sum(cost_usd), 0)        as total_spend_usd
from usage_cost;

-- [monthly_spend] Spend per month with daily average and change versus the previous month
with m as (
    select substr(date, 1, 7)         as month,
           count(distinct date)       as days,
           sum(cost_usd)              as spend,
           sum(requests)              as requests
    from usage_cost
    group by 1
)
select month,
       days,
       round(spend, 0)                          as spend_usd,
       round(spend / days, 0)                   as spend_per_day,
       round(spend / requests * 1000, 2)        as spend_per_1k_requests,
       round(100.0 * (spend / days) / lag(spend / days) over (order by month) - 100, 1) as daily_avg_change_pct
from m
order by month;

-- [monthly_by_team] Spend per team and month
select substr(date, 1, 7) as month,
       team,
       round(sum(cost_usd), 0) as spend_usd
from usage_cost
group by 1, 2
order by 1, 2;

-- [spend_by_feature] Spend per feature with share and cumulative share
with f as (
    select feature, team,
           sum(cost_usd)  as spend,
           sum(requests)  as requests,
           sum(output_tokens) as output_tokens
    from usage_cost
    group by 1, 2
)
select feature,
       team,
       round(spend, 0)                                                       as spend_usd,
       round(100.0 * spend / sum(spend) over (), 1)                          as share_pct,
       round(100.0 * sum(spend) over (order by spend desc) / sum(spend) over (), 1) as cumulative_share_pct,
       requests,
       round(spend / requests, 4)                                            as cost_per_request,
       round(spend / output_tokens * 1000, 4)                                as cost_per_1k_output_tokens
from f
order by spend desc;

-- [spend_by_model] Share of requests, tokens and spend per model
select model,
       sum(requests)                                               as requests,
       round(100.0 * sum(requests) / (select sum(requests) from usage_daily), 1)       as request_share_pct,
       round(sum(cost_usd), 0)                                     as spend_usd,
       round(100.0 * sum(cost_usd) / (select sum(cost_usd) from usage_cost), 1)        as spend_share_pct
from usage_cost
group by model
order by spend_usd desc;

-- [cost_split] Where each feature's spend comes from: uncached input, cached input or output
select u.feature,
       round(sum(u.cost_usd), 0)                                                              as spend_usd,
       round(100.0 * sum((u.input_tokens - u.cached_input_tokens) * p.input_per_1m / 1e6) / sum(u.cost_usd), 1) as uncached_input_pct,
       round(100.0 * sum(u.cached_input_tokens * p.cached_input_per_1m / 1e6) / sum(u.cost_usd), 1)             as cached_input_pct,
       round(100.0 * sum(u.output_tokens * p.output_per_1m / 1e6) / sum(u.cost_usd), 1)                         as output_pct,
       round(1.0 * sum(u.input_tokens) / sum(u.output_tokens), 1)                             as input_to_output_ratio
from usage_cost u
join model_prices p on p.model = u.model
group by u.feature
order by spend_usd desc;

-- [input_tokens_by_month] Average input tokens per request, by feature and month
select feature,
       substr(date, 1, 7)                                      as month,
       round(1.0 * sum(input_tokens) / sum(requests), 0)       as avg_input_tokens,
       round(1.0 * sum(output_tokens) / sum(requests), 0)      as avg_output_tokens
from usage_cost
group by 1, 2
order by 1, 2;

-- [cache_by_feature] Cache hit rate and the room left, for the last 3 months
select u.feature,
       f.static_prompt_share,
       sum(u.input_tokens)                                                as input_tokens,
       sum(u.cached_input_tokens)                                         as cached_tokens,
       round(100.0 * sum(u.cached_input_tokens) / sum(u.input_tokens), 1) as cache_hit_pct,
       round(100.0 * f.static_prompt_share, 1)                            as cacheable_pct,
       round(sum(u.cost_usd), 0)                                          as spend_usd
from usage_cost u
join features f on f.feature = u.feature
where u.date >= '2026-09-01'
group by u.feature, f.static_prompt_share
order by spend_usd desc;

-- [failure_waste] Failed requests and the spend they are estimated to have wasted
select feature,
       sum(requests)                                                  as requests,
       sum(failed_requests)                                           as failed,
       round(100.0 * sum(failed_requests) / sum(requests), 2)         as failure_rate_pct,
       round(sum(cost_usd * 1.0 * failed_requests / requests), 0)     as wasted_spend_usd
from usage_cost
group by feature
order by wasted_spend_usd desc;

-- [daily_feature_spend] Daily spend per feature (input for the anomaly check)
select date, feature, sum(cost_usd) as spend, sum(requests) as requests,
       sum(failed_requests) as failed
from usage_cost
group by 1, 2
order by 2, 1;

-- [model_fit_last_month] November tokens priced as they are and one model tier down
with tier(model, lower_model) as (
    values ('model-large', 'model-medium'),
           ('model-medium', 'model-small'),
           ('model-small', 'model-small')
)
select u.feature,
       f.team,
       f.task_type,
       f.complexity,
       u.model,
       round(sum(u.cost_usd), 0)                                                  as spend_usd,
       round(sum((u.input_tokens - u.cached_input_tokens) * l.input_per_1m / 1e6
               + u.cached_input_tokens * l.cached_input_per_1m / 1e6
               + u.output_tokens * l.output_per_1m / 1e6), 0)                     as spend_one_tier_down_usd
from usage_cost u
join features f on f.feature = u.feature
join tier t on t.model = u.model
join model_prices l on l.model = t.lower_model
where u.date >= '2026-11-01'
group by u.feature, f.team, f.task_type, f.complexity, u.model
order by spend_usd desc;

-- [log_triage_switch] Daily cost per 1,000 requests for log-triage before and after the move to the small model
select date,
       model,
       requests,
       round(cost_usd / requests * 1000, 4) as cost_per_1k_requests,
       round(1.0 * input_tokens / requests, 1) as avg_input_tokens
from usage_cost
where feature = 'log-triage'
  and date >= '2026-05-01'
order by date;

-- [budget_vs_actual] Monthly spend per team against its budget
select substr(u.date, 1, 7)                            as month,
       u.team,
       round(sum(u.cost_usd), 0)                        as spend_usd,
       b.monthly_budget_usd                             as budget_usd,
       round(sum(u.cost_usd) - b.monthly_budget_usd, 0) as over_budget_usd,
       round(100.0 * sum(u.cost_usd) / b.monthly_budget_usd, 0) as pct_of_budget
from usage_cost u
join team_budgets b on b.team = u.team
group by 1, 2, b.monthly_budget_usd
order by 1, 2;
