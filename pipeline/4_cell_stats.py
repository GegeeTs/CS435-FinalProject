"""
Week 13: Per-cell statistics and historical hotspots

Reads the gridded data from Task 3 and, for every grid cell, calculates accident count, average severity,
and weather-related statistics. Then ranks cells by accident count and flags the top 10% as hotspots.

To run this file on cluster:
Run pipeline/3_grid.py first so /accidents_grid.parquet exists

    spark-submit --master spark://<your master node name>:<your port number> pipeline/4_cell_stats.py

Optional arguments (in order): input path, output folder prefix, last year to include in the hotspot calculation
    spark-submit --master spark://YOUR_MASTER_HOST:YOUR_MASTER_PORT pipeline/4_cell_stats.py /accidents_grid.parquet /cell_stats.parquet 2021 /hotspots.parquet

Output:
    /cell_stats.parquet/   one row per cell with all statistics and Count_Rank / Is_Hotspot
    /hotspots.parquet/     only the top 10% cells (for the map and K-Means)

    Coding Supported By Claude.
"""
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import Window

IN_PATH = sys.argv[1] if len(sys.argv) > 1 else "/accidents_grid.parquet"
STATS_PATH = sys.argv[2] if len(sys.argv) > 2 else "/cell_stats.parquet"
TRAIN_END_YEAR = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].lower() != "all" else None
HOTSPOTS_PATH = sys.argv[4] if len(sys.argv) > 4 else "/hotspots.parquet"
TOP_FRACTION = 0.10

spark = (SparkSession.builder
         .appName("AccidentHotspots-CellStats")
         .config("spark.sql.shuffle.partitions", "64")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

df = spark.read.parquet(IN_PATH)

# Optionally restrict to the "historical" years so a later year can be held out for evaluation
if TRAIN_END_YEAR is not None:
    df = df.filter(F.col("Year") <= TRAIN_END_YEAR)
    print(f"Using accidents up to and including {TRAIN_END_YEAR}")

print(f"Accident rows used: {df.count():,}")

# ---------------------------------------------------------------------------
# Task A: statistics for each grid cell
# ---------------------------------------------------------------------------

weather_groups = ["Clear", "Cloudy", "Rain", "Snow/Ice", "Fog", "Other", "Unknown"]

# One column per weather group: the fraction of the cell's accidents in that group.
# avg of a 0/1 flag = proportion, so no extra division is needed.
share_cols = [
    F.round(F.avg((F.col("Weather_Group") == g).cast("int")), 4)
     .alias("Pct_" + g.replace("/", "_"))
    for g in weather_groups
]

stats = (df.groupBy("Cell_ID", "Grid_Row", "Grid_Col", "Cell_Lat", "Cell_Lng")
           .agg(
               F.count("*").alias("Accident_Count"),
               F.round(F.avg("Severity"), 3).alias("Avg_Severity"),
               F.round(F.avg(F.when(F.col("Severity") >= 3, 1).otherwise(0)), 4).alias("Pct_Severe"),
               F.round(F.avg("Temperature_F"), 2).alias("Avg_Temp_F"),
               F.round(F.avg("Visibility_mi"), 2).alias("Avg_Visibility_mi"),
               F.round(F.avg("Precipitation_in"), 4).alias("Avg_Precip_in"),
               F.round(F.avg("Wind_Speed_mph"), 2).alias("Avg_Wind_mph"),
               F.round(F.avg("Humidity_pct"), 2).alias("Avg_Humidity_pct"),
               F.round(F.avg("Duration_min"), 2).alias("Avg_Duration_min"),
               *share_cols,
               # Adverse weather = rain, snow/ice or fog
               F.round(F.avg(F.col("Weather_Group").isin("Rain", "Snow/Ice", "Fog").cast("int")), 4)
                .alias("Pct_Adverse_Weather"),
           ))

# ---------------------------------------------------------------------------
# Task B: rank cells by accident count and take the top 10%
# ---------------------------------------------------------------------------

n_cells = stats.count()
n_hot = int(round(n_cells * TOP_FRACTION))

# Cutoff = the count of the cell at position n_hot when sorted descending. Every cell with at least that many
# accidents is a hotspot, so tied cells at the boundary are treated the same.
cutoff = (stats.orderBy(F.desc("Accident_Count"))
               .select("Accident_Count")
               .limit(n_hot)
               .agg(F.min("Accident_Count"))
               .collect()[0][0])

# A global window is fine here because stats has only one row per cell (thousands, not millions).
# row_number is used for a unique rank; Cell_ID breaks ties so reruns give identical output.
rank_window = Window.orderBy(F.desc("Accident_Count"), "Cell_ID")

stats = (stats.withColumn("Count_Rank", F.row_number().over(rank_window))
              .withColumn("Is_Hotspot", (F.col("Accident_Count") >= cutoff).cast("int")))

stats.write.mode("overwrite").parquet(STATS_PATH)

# ---------------------------------------------------------------------------
# Save hotspots and print a summary
# ---------------------------------------------------------------------------

stats = spark.read.parquet(STATS_PATH)
hot = stats.filter("Is_Hotspot = 1")
hot.write.mode("overwrite").parquet(HOTSPOTS_PATH)

n_hotspots = hot.count()
acc_in_hot = hot.agg(F.sum("Accident_Count")).collect()[0][0]
acc_total = stats.agg(F.sum("Accident_Count")).collect()[0][0]

print(f"\nNon-empty cells: {n_cells:,}")
print(f"Hotspot cutoff: at least {cutoff:,} accidents per cell")
print(f"Hotspot cells: {n_hotspots:,} ({100.0 * n_hotspots / n_cells:.2f}% of cells)")
print(f"Share of all accidents in hotspots: {100.0 * acc_in_hot / acc_total:.1f}%\n")

print("Top 15 cells by accident count:")
(stats.orderBy("Count_Rank")
      .select("Count_Rank", "Cell_ID", "Cell_Lat", "Cell_Lng", "Accident_Count",
              "Avg_Severity", "Pct_Adverse_Weather")
      .show(15, truncate=False))

print("Hotspots vs. non-hotspots:")
(stats.groupBy("Is_Hotspot")
      .agg(F.count("*").alias("Cells"),
           F.round(F.avg("Accident_Count"), 1).alias("Avg_Accidents_Per_Cell"),
           F.round(F.avg("Avg_Severity"), 3).alias("Avg_Severity"),
           F.round(F.avg("Pct_Adverse_Weather"), 4).alias("Avg_Pct_Adverse_Weather"))
      .orderBy("Is_Hotspot").show())

spark.stop()