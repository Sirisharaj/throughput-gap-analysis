with config_run_stats as (select 
config_id, count(run_id) as run_count, round(avg(dl_throughput), 2) as avg_measured_dl
from runs group by config_id),

config_benchmark as (select
c.config_id, c.technology, c.bandwidth, c.mimo_layers, c.band, c.duplex, e.expected_dl, s.avg_measured_dl, s.run_count,
case when e.expected_dl is not null and e.expected_dl > 0
then round((s.avg_measured_dl / e.expected_dl)*100,1)
else null
end as pct_expected
from config_run_stats s
inner join configs c
on s.config_id = c.config_id
left join expected_values e
on c.technology = e.technology
and c.bandwidth = e.bandwidth
and c.mimo_layers = e.mimo_layers )
SELECT 
    config_id,
    technology,
    bandwidth || ' MHz' AS bandwidth,
    mimo_layers || 'x' || mimo_layers AS mimo,
    band,
    duplex,
    expected_dl,
    avg_measured_dl,
    pct_expected,
    run_count,
    CASE 
        WHEN expected_dl IS NULL THEN 'Missing Expected Value'
        WHEN run_count < 5 THEN 'Low Confidence'
        WHEN pct_expected < 75.0 THEN 'Urgent'
        WHEN pct_expected < 90.0 THEN 'Investigate'
        ELSE 'Healthy'
    END AS triage_flag
FROM config_benchmark
ORDER BY 
    CASE 
        WHEN triage_flag = 'Urgent' THEN 1
        WHEN triage_flag = 'Investigate' THEN 2
        WHEN triage_flag = 'Low Confidence' THEN 3
        WHEN triage_flag = 'Healthy' THEN 4
        ELSE 5
    END,
    pct_expected ASC;
