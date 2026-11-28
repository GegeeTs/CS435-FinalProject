"""
Week 14: Predict future hotspots from earlier years and evaluate with Precision@K

Uses earlier years to rank grid cells, then checks how many of the top K predicted cells were really
hotspots (top 10% of cells by accident count) in a later test year. Compares two predictors:

  1. Multi-year predictor: each training year's accident share per cell, weighted so recent years count more
     (weight = DECAY ** (years before the test year - 1)). Using each year's share of that year's accidents
     keeps the dataset's growth over time from dominating the score.
  2. Baseline: rank cells by the previous year's accident count only.

To run this file on cluster:
Run pipeline/3_grid.py first so /accidents_grid.parquet exists

run spark-submit --master spark://<your master node name>:<your port number> pipeline/6_precision_at_k.py

Optional arguments (in order): input path, output path, test year, decay
    spark-submit --master spark://<your master node name>:<your port number> pipeline/6_precision_at_k.py /accidents_grid.parquet /precision_at_k 2022 0.5

Output:
    /precision_at_k/   CSV with Precision@K for each predictor and each K


Coding supported by Claude
"""
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import Window

IN_PATH = sys.argv[1] if len(sys.argv) > 1 else "/accidents_grid.parquet"
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else "/precision_at_k"
TEST_YEAR = int(sys.argv[3]) if len(sys.argv) > 3 else 2022   # 2023 only covers Jan-Mar, so don't use it
DECAY = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5      # 0.5 = each year back counts half as much
TOP_FRACTION = 0.10
K_LIST = [50, 100, 500, 1000]

spark = (SparkSession.builder
         .appName("AccidentHotspots-PrecisionAtK")
         .config("spark.sql.shuffle.partitions", "64")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

# Only keep years up to the test year, which also drops the partial 2023 data when the test year is 2022
df = (spark.read.parquet(IN_PATH)
           .select("Cell_ID", "Year")
           .filter(F.col("Year") <= TEST_YEAR))
df.cache()

print("Accidents per year used:")
df.groupBy("Year").count().orderBy("Year").show()
print(f"Test year: {TEST_YEAR}   Baseline year: {TEST_YEAR - 1}   Decay: {DECAY}\n")

# ---------------------------------------------------------------------------
# Yearly counts per cell
# ---------------------------------------------------------------------------
yearly = df.groupBy("Cell_ID", "Year").count()
totals = yearly.groupBy("Year").agg(F.sum("count").alias("Year_Total"))

# ---------------------------------------------------------------------------
# Predictor 1: recency-weighted share of each year's accidents, training years only
# ---------------------------------------------------------------------------
train = (yearly.filter(F.col("Year") < TEST_YEAR)
               .join(totals, "Year")
               .withColumn("Weight", F.pow(F.lit(DECAY), F.lit(TEST_YEAR - 1) - F.col("Year")))
               .withColumn("Weighted_Share", F.col("Weight") * F.col("count") / F.col("Year_Total")))
predicted = train.groupBy("Cell_ID").agg(F.sum("Weighted_Share").alias("Pred_Score"))

# Predictor 2 (baseline): previous year's accident count only
baseline = (yearly.filter(F.col("Year") == TEST_YEAR - 1)
                  .select("Cell_ID", F.col("count").alias("Prev_Year_Count")))

# ---------------------------------------------------------------------------
# Ground truth: top 10% of cells by accident count in the test year
# Same cutoff approach as Week 13, so tied cells at the boundary are treated the same
# ---------------------------------------------------------------------------
test = (yearly.filter(F.col("Year") == TEST_YEAR)
              .select("Cell_ID", F.col("count").alias("Test_Count")))

n_test_cells = test.count()
n_hot_target = int(round(n_test_cells * TOP_FRACTION))
cutoff = (test.orderBy(F.desc("Test_Count"))
              .limit(n_hot_target)
              .agg(F.min("Test_Count"))
              .collect()[0][0])

cells = (df.select("Cell_ID").distinct()
           .join(predicted, "Cell_ID", "left")
           .join(baseline, "Cell_ID", "left")
           .join(test, "Cell_ID", "left")
           .fillna(0, subset=["Pred_Score", "Prev_Year_Count", "Test_Count"])
           .withColumn("Is_Hot", (F.col("Test_Count") >= cutoff).cast("int")))
cells.cache()

n_cells = cells.count()
n_hot = cells.agg(F.sum("Is_Hot")).collect()[0][0]
base_rate = n_hot / n_cells

print(f"Cells with accidents in {TEST_YEAR}: {n_test_cells:,}")
print(f"Test-year hotspot cutoff: at least {cutoff:,} accidents per cell")
print(f"Test-year hotspot cells: {n_hot:,}")
print(f"Cells considered in total: {n_cells:,}")
print(f"Random-guess precision (hotspots / all cells): {base_rate:.4f}\n")

# ---------------------------------------------------------------------------
# Precision@K: of the top K predicted cells, what fraction were real hotspots?
# Cell_ID breaks ties so reruns give identical output
# ---------------------------------------------------------------------------
k_values = sorted(set([k for k in K_LIST if k <= n_cells] + [int(n_hot)]))

def precision_rows(score_col, name):
    ranked = cells.withColumn("Rank", F.row_number().over(
        Window.orderBy(F.desc(score_col), "Cell_ID")))
    ranked.cache()
    rows = []
    for k in k_values:
        hits = ranked.filter(F.col("Rank") <= k).agg(F.sum("Is_Hot")).collect()[0][0]
        rows.append((name, k, int(hits), round(hits / k, 4)))
    return rows

results = (precision_rows("Pred_Score", "Multi-year weighted") +
           precision_rows("Prev_Year_Count", f"Previous-year only ({TEST_YEAR - 1})"))

out = spark.createDataFrame(results, ["Method", "K", "Hits", "Precision_at_K"])
print("Precision@K (K = %s; the last K equals the number of test-year hotspots):" % k_values)
out.orderBy("K", "Method").show(50, truncate=False)

out.coalesce(1).write.mode("overwrite").option("header", True).csv(OUT_PATH)

spark.stop()