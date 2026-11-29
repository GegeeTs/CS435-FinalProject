"""
Week 15: Prepare aggregated data for the interactive map filters

The map can't load millions of accident records, so this step summarizes the gridded accidents into small
tables the app can filter quickly:

  /filter_cube.parquet   one row per (Cell_ID, Year, Time_Of_Day, Weather_Group) with the number of accidents
                         and the values needed to recompute average severity after filtering
  /cell_areas.parquet    one row per cell with the State and City where most of its accidents happened,
                         used for the state / city filter

The app adds up the matching rows for the chosen filters, so any combination of year range, times of day,
and weather groups can be shown without going back to the raw data.

To run this file on cluster:
Run pipeline/3_grid.py first so /accidents_grid.parquet exists

    spark-submit --master spark://<your master node name>:<your port number> pipeline/7_filter_data.py

Optional arguments (in order): input path, cube output path, areas output path
    spark-submit --master spark://<your master node name>:<your port number> pipeline/7_filter_data.py /accidents_grid.parquet /filter_cube.parquet /cell_areas.parquet

Then copy both outputs (plus /grid_cells.parquet and /cell_stats.parquet) next to the app:
    hdfs dfs -get -f /filter_cube.parquet /cell_areas.parquet /grid_cells.parquet /cell_stats.parquet data/hotspots/

Time of day groups (from the Hour column, local time of the accident):
    Morning rush (6-10 AM)    hours 6-9
    Midday (10 AM-4 PM)       hours 10-15
    Evening rush (4-8 PM)     hours 16-19
    Night (8 PM-6 AM)         hours 20-23 and 0-5
"""
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import Window


IN_PATH = sys.argv[1] if len(sys.argv) > 1 else "/accidents_grid.parquet"
CUBE_PATH = sys.argv[2] if len(sys.argv) > 2 else "/filter_cube.parquet"
AREAS_PATH = sys.argv[3] if len(sys.argv) > 3 else "/cell_areas.parquet"

spark = (SparkSession.builder
         .appName("AccidentHotspots-FilterData")
         .config("spark.sql.shuffle.partitions", "64")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

df = spark.read.parquet(IN_PATH)
print(f"Gridded accidents read: {df.count():,}")

# 1. Time of day groups. Rush hours are split out because traffic (and accidents) peak then

hour = F.col("Hour")
df = df.withColumn("Time_Of_Day",
    F.when(hour.between(6, 9), "Morning rush (6-10 AM)")
     .when(hour.between(10, 15), "Midday (10 AM-4 PM)")
     .when(hour.between(16, 19), "Evening rush (4-8 PM)")
     .otherwise("Night (8 PM-6 AM)"))

# 2. Filter cube: accident totals for every combination of cell, year, time of day, and weather group.
# Severity_Sum is stored instead of an average, because averages can't be added together after filtering
# but sums can: average severity = sum of Severity_Sum / sum of Accident_Count over the selected rows.
# coalesce(1) keeps the output as a single file, which makes copying it to the app simple; the aggregation
# itself still runs in parallel across the workers.

cube = (df.groupBy("Cell_ID", "Year", "Time_Of_Day", "Weather_Group")
          .agg(F.count("*").alias("Accident_Count"),
               F.sum("Severity").alias("Severity_Sum"),
               F.sum(F.when(F.col("Severity") >= 3, 1).otherwise(0)).alias("Severe_Count")))

cube.coalesce(1).write.mode("overwrite").parquet(CUBE_PATH)

# 3. Cell areas: each cell gets the State and City where most of its accidents happened. A cell is about
# 11 km across, so it can touch more than one city; using the most common one keeps the city filter simple.
# Ties are broken alphabetically so reruns give identical output

city_counts = (df.withColumn("City", F.coalesce(F.col("City"), F.lit("(Unknown city)")))
                 .groupBy("Cell_ID", "State", "City")
                 .agg(F.count("*").alias("n")))

main_area = Window.partitionBy("Cell_ID").orderBy(F.desc("n"), "State", "City")
areas = (city_counts.withColumn("_r", F.row_number().over(main_area))
                    .filter(F.col("_r") == 1)
                    .select("Cell_ID", "State", "City"))

areas.coalesce(1).write.mode("overwrite").parquet(AREAS_PATH)

# Quick check by reading both back

cube = spark.read.parquet(CUBE_PATH)
areas = spark.read.parquet(AREAS_PATH)

total = cube.agg(F.sum("Accident_Count")).collect()[0][0]
print(f"Filter cube rows: {cube.count():,}   (accidents covered: {total:,}, should match the line above)")
print(f"Cells with an area: {areas.count():,}")

print("\nAccidents by time of day:")
cube.groupBy("Time_Of_Day").agg(F.sum("Accident_Count").alias("Accidents")).orderBy(F.desc("Accidents")).show(truncate=False)

print("Cities with the most cells:")
(areas.groupBy("State", "City").count()
      .orderBy(F.desc("count")).show(10, truncate=False))

spark.stop()