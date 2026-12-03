import sqlite3
import pandas as pd
import matplotlib.pyplot as plt

conn = sqlite3.connect(":memory:")
pd.read_csv("expected_values.csv").to_sql("expected_values", conn, index=False)
pd.read_csv("configs.csv").to_sql("configs", conn, index=False)
pd.read_csv("runs.csv").to_sql("runs", conn, index=False)

for table in ["expected_values", "configs", "runs"]:
    print(pd.read_sql(f"SELECT * FROM {table}", conn))
    count = pd.read_sql(f"SELECT COUNT(*) AS rows FROM {table}", conn).iloc[0,0]
    print(f"{table}:{count} rows")

with open("data_verify.sql", "r") as f:
    query = f.read()

df_gap = pd.read_sql(query, conn)
print(df_gap.to_string(index=False))
df_gap.to_csv("gap_analysis_results.csv", index=False)
print(df_gap.describe(include="all").to_string())

chart_df = df_gap.dropna(subset=["pct_expected"]).sort_values("pct_expected", ascending=True)

color_map = {
    "Urgent": "#DC2626",          # Red
    "Investigate": "#F59E0B",     # Amber
    "Low Confidence": "#94A3B8",  # Slate Gray
    "Healthy": "#16A34A",         # Green
}
bar_colors = chart_df["triage_flag"].map(color_map)

#horizontal bar chart with 90% threshold line
plt.figure(figsize=(10, 6))
plt.barh(chart_df["config_id"], chart_df["pct_expected"], color=bar_colors)
plt.axvline(90, color="#1E3A8A", linestyle="--", linewidth=1.8, label="90% Target Threshold")
plt.axvline(75, color="#991B1B", linestyle=":", linewidth=1.5, label="75% Urgent Threshold")

plt.xlabel("% of Expected Throughput")
plt.title("Measured vs. Expected Throughput by Config (Lowest First)")
plt.xlim(0, 110)
plt.legend(loc="lower right")
plt.tight_layout()
plt.savefig("throughput_gap_chart.png", dpi=150)
plt.show()