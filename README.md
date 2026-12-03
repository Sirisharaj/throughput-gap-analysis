# Test Configuration Throughput Gap Analysis (SQL & Python)

A SQL and Python data analytics pipeline built to evaluate cellular testbed performance by joining nightly simulator run logs with theoretical 3GPP RF baselines, calculating `% of expected` throughput, and automatically flagging underperforming configurations before customer deployment.

## 1. Problem & Objective

- **The Problem:** In wireless simulator testing, an absolute throughput number (such as `120 Mbps`) is meaningless without hardware context. On a `10 MHz 2x2 MIMO` LTE channel, `120 Mbps` is strong; on a `100 MHz 4x4 MIMO` 5G NR carrier, it is a severe failure. Without automated comparison against expected baselines, underperforming RF configurations quietly slip through regression testing until customer field trials fail.
- **The Objective:**
  1. Store engineering expected throughput targets keyed on `(technology, bandwidth, mimo_layers)`.
  2. Build a reproducible SQL CTE pipeline joining simulator execution logs (`runs`) with configuration metadata (`configs`) and engineering targets (`expected_values`).
  3. Normalize performance using `% of Expected = (Measured DL / Expected DL) * 100`.
  4. Classify configurations into operational triage tiers: `Urgent` (< 75%), `Investigate` (< 90%), `Low Confidence` (< 5 runs), `Healthy` (>= 90%), and `Missing Expected Value`.

## 2. Repository Structure

```text
telecom-throughput-gap-analysis/
├── README.md
├── run_gap_analysis.py
├── data_verify.sql
├── data/
│   ├── expected_values.csv
│   ├── configs.csv
│   └── runs.csv
└── output/
    ├── gap_analysis_results.csv
    └── throughput_gap_chart.png
```

## 3. Data Schema & Relational Model

The pipeline joins three relational tables:

- **`runs`** (`253` rows): `run_id`, `config_id`, `dl_throughput` (Mbps)
- **`configs`** (`15` rows): `config_id`, `technology`, `bandwidth`, `mimo_layers`, `band`, `duplex`
- **`expected_values`** (`11` rows): `technology`, `bandwidth`, `mimo_layers`, `expected_dl` (Mbps)

A `LEFT JOIN` from `configs` to `expected_values` on `(technology, bandwidth, mimo_layers)` ensures configurations missing an engineering baseline (`CFG-EXP-99`) remain visible rather than being silently dropped.

## 4. Production SQL Query (`data_verify.sql`)

```sql
WITH config_run_stats AS (
    -- Step 1: Aggregate measured throughput and run counts per config
    SELECT 
        config_id,
        COUNT(run_id) AS run_count,
        ROUND(AVG(dl_throughput), 2) AS avg_measured_dl
    FROM runs
    GROUP BY config_id
),
config_benchmarks AS (
    -- Step 2: Join runs -> configs -> expected_values on composite hardware keys
    SELECT 
        c.config_id,
        c.technology,
        c.bandwidth,
        c.mimo_layers,
        c.band,
        c.duplex,
        e.expected_dl,
        s.run_count,
        s.avg_measured_dl,
        CASE 
            WHEN e.expected_dl IS NOT NULL AND e.expected_dl > 0 
            THEN ROUND((s.avg_measured_dl / e.expected_dl) * 100.0, 1)
            ELSE NULL 
        END AS pct_expected
    FROM config_run_stats s
    INNER JOIN configs c 
        ON s.config_id = c.config_id
    LEFT JOIN expected_values e 
        ON c.technology = e.technology 
       AND c.bandwidth = e.bandwidth 
       AND c.mimo_layers = e.mimo_layers
)
-- Step 3: Assign operational triage flags and sort worst performers first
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
FROM config_benchmarks
ORDER BY 
    CASE 
        WHEN triage_flag = 'Urgent' THEN 1
        WHEN triage_flag = 'Investigate' THEN 2
        WHEN triage_flag = 'Low Confidence' THEN 3
        WHEN triage_flag = 'Healthy' THEN 4
        ELSE 5
    END,
    pct_expected ASC;
```

## 5. Triage Results & Gap Chart



| Config ID | Technology | Bandwidth | MIMO | Band | Duplex | Expected DL (Mbps) | Measured DL (Mbps) | % of Expected | Run Count | Triage Flag |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **CFG-NR-05** | 5G NR | 400.0 MHz | 2x2 | n258 | TDD | 2200.00 | 1494.26 | **67.9%** | 24 | Urgent |
| **CFG-LTE-05** | LTE | 15.0 MHz | 2x2 | B1 | FDD | 110.00 | 77.87 | **70.8%** | 20 | Urgent |
| **CFG-IOT-02** | NB-IoT | 0.2 MHz | 1x1 | B8 | FDD | 0.25 | 0.20 | **80.0%** | 12 | Investigate |
| **CFG-NR-03** | 5G NR | 40.0 MHz | 4x4 | n41 | TDD | 480.00 | 392.66 | **81.8%** | 18 | Investigate |
| **CFG-LTE-03** | LTE | 10.0 MHz | 2x2 | B20 | FDD | 75.00 | 64.21 | **85.6%** | 16 | Investigate |
| **CFG-LTE-06** | LTE | 20.0 MHz | 2x2 | B28 | FDD | 150.00 | 127.52 | 85.0% | 2 | Low Confidence |
| **CFG-NR-06** | 5G NR | 100.0 MHz | 4x4 | n77 | TDD | 1200.00 | 1100.93 | 91.7% | 3 | Low Confidence |
| **CFG-LTE-04** | LTE | 5.0 MHz | 2x2 | B8 | FDD | 35.00 | 32.00 | 91.4% | 14 | Healthy |
| **CFG-NR-02** | 5G NR | 100.0 MHz | 2x2 | n78 | TDD | 650.00 | 594.03 | 91.4% | 20 | Healthy |
| **CFG-LTE-01** | LTE | 20.0 MHz | 4x4 | B3 | FDD | 300.00 | 277.43 | 92.5% | 26 | Healthy |
| **CFG-LTE-02** | LTE | 20.0 MHz | 2x2 | B7 | FDD | 150.00 | 141.50 | 94.3% | 30 | Healthy |
| **CFG-NR-01** | 5G NR | 100.0 MHz | 4x4 | n78 | TDD | 1200.00 | 1133.72 | 94.5% | 25 | Healthy |
| **CFG-NR-04** | 5G NR | 20.0 MHz | 2x2 | n71 | FDD | 160.00 | 151.48 | 94.7% | 22 | Healthy |
| **CFG-IOT-01** | NB-IoT | 0.2 MHz | 1x1 | B20 | FDD | 0.25 | 0.24 | 96.0% | 15 | Healthy |
| **CFG-EXP-99** | 5G NR | 50.0 MHz | 4x4 | n79 | TDD | N/A | 269.44 | N/A | 6 | Missing Expected Value |

## 6. Morning 3-Line Standup Summary

1. **Flagged Configs:** 5 of 15 active configs fell below the 90% threshold (2 `Urgent` < 75%, 3 `Investigate` < 90%), with 2 gated as `Low Confidence` (< 5 runs) and 1 `Missing Expected Value` (`CFG-EXP-99`).
2. **Worst Underperformer:** `CFG-NR-05` (5G NR 400 MHz 2x2, band `n258`) achieved `1,494.26 Mbps` vs. `2,200.00 Mbps` expected (`67.9%`) across 24 runs.
3. **Next Steps:** Inspect RF attenuator/path loss on `n258` (`CFG-NR-05`), check scheduler grant allocation on LTE `B1` (`CFG-LTE-05` at `70.8%`), and request the missing `5G NR 50 MHz 4x4` target from engineering.

## 7. How to Run Locally

```bash
pip install pandas matplotlib
python run_gap_analysis.py
```

## 8. Tools & Skills Demonstrated

- **SQL (SQLite / MySQL):** Common Table Expressions (`WITH`), multi-key `LEFT JOIN` and `INNER JOIN`, aggregations (`COUNT`, `AVG`), and prioritized `CASE WHEN` classification.
- **Python (`pandas`, `sqlite3`, `matplotlib`):** Automated CSV-to-SQLite pipeline, summary statistics, and threshold-annotated horizontal bar chart generation.
- **Git & GitHub:** Version-controlled analytical documentation and reproducible reporting.
