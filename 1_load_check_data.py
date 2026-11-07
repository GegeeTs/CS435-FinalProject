"""
Week 12 Task 1: Load the dataset into PySpark and check for missing values, duplicates, and unusual data

Usage:
    python 01_explore_data.py path/to/US_Accidents_March23.csv

Outputs missing_values.csv, which shows percent missing for every column (useful for section 3)
"""
import sys
import os
import csv
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else "data/US_Accidents_March23.csv"
OUT_DIR = "output"

spark = (SparkSession.builder
         .appName("AccidentHotspots-Explore")
         .master("local[*]")                 
         .config("spark.driver.memory", "4g")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

# Load data from US_Accidents_March23.csv

df = spark.read.csv(CSV_PATH, header=True, inferSchema=True)
df.cache()

total = df.count()
print(f"\nRows: {total:,}    Columns: {len(df.columns)}\n")
df.printSchema()

# Missing values per column
null_counts = df.select([
    F.sum(F.col(f"`{c}`").isNull().cast("int")).alias(c) for c in df.columns
]).collect()[0].asDict()

missing = (spark.createDataFrame(
               [(c, int(n), round(100.0 * n / total, 2)) for c, n in null_counts.items()],
               ["column", "missing_count", "missing_pct"])
           .orderBy(F.desc("missing_pct")))

print("Missing values (columns with any missing):")
missing.filter("missing_count > 0").show(50, truncate=False)

os.makedirs(OUT_DIR, exist_ok=True)
with open(os.path.join(OUT_DIR, "missing_values.csv"), "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["column", "missing_count", "missing_pct"])
    writer.writerows([tuple(r) for r in missing.collect()])

# Duplicates, checking for records with the same start time and exact same coordinates

key = ["Start_Time", "Start_Lat", "Start_Lng"]
distinct_keys = df.select(key).distinct().count()
print(f"Duplicate records (same Start_Time + coordinates): {total - distinct_keys:,}\n")

# summary for numeric fields

print("Summary statistics for numeric fields:")
numeric_cols = ["Severity", "Temperature(F)", "Humidity(%)", "Visibility(mi)",
                "Wind_Speed(mph)", "Precipitation(in)", "Distance(mi)"]
df.select([f"`{c}`" for c in numeric_cols]).summary(
    "count", "min", "25%", "50%", "75%", "max").show(truncate=False)

# Accident duration in minutes. Start_Time can have fractional seconds in some rows, so we only parse the first 19 characters (yyyy-MM-dd HH:mm:ss).
def parse_ts(c):
    return F.to_timestamp(F.substring(F.col(c).cast("string"), 1, 19), "yyyy-MM-dd HH:mm:ss")

df = df.withColumn("Duration_min",
                   (F.unix_timestamp(parse_ts("End_Time")) -
                    F.unix_timestamp(parse_ts("Start_Time"))) / 60)

unparsed_times = df.filter(parse_ts("Start_Time").isNull()).count()

checks = {
    "Temperature > 130F or < -50F":
        (F.col("`Temperature(F)`") > 130) | (F.col("`Temperature(F)`") < -50),
    "Visibility > 100 mi":           F.col("`Visibility(mi)`") > 100,
    "Wind speed > 200 mph":          F.col("`Wind_Speed(mph)`") > 200,
    "Humidity outside 0-100%":
        (F.col("`Humidity(%)`") < 0) | (F.col("`Humidity(%)`") > 100),
    "Negative duration":             F.col("Duration_min") < 0,
    "Duration > 7 days":             F.col("Duration_min") > 7 * 24 * 60,
}
print("Unusual / impossible values:")
for label, cond in checks.items():
    print(f"  {label:<30} {df.filter(cond).count():>10,}")
print(f"  {'Start_Time failed to parse':<30} {unparsed_times:>10,}\n")

# distribution of data that should be useful later

print("Severity distribution:")
(df.groupBy("Severity").count()
   .withColumn("pct", F.round(100 * F.col("count") / total, 2))
   .orderBy("Severity").show())

print("Accidents per year:")
(df.withColumn("Year", F.year(parse_ts("Start_Time")))
   .groupBy("Year").count().orderBy("Year").show())

print("Top 10 states:")
df.groupBy("State").count().orderBy(F.desc("count")).show(10)

n_weather = df.select("Weather_Condition").distinct().count()
print(f"Distinct Weather_Condition values: {n_weather} (we'll group these into ~6)")
df.groupBy("Weather_Condition").count().orderBy(F.desc("count")).show(25, truncate=False)

spark.stop()
