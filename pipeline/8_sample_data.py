"""
Week 15: Make random samples of the raw dataset for the Spark performance test

Writes a random sample of the raw CSV for each fraction (e.g. 25% and 50%), so the pipeline can be timed on
different amounts of data. The same seed is used every time, so reruns produce identical samples. For a
fraction of 1.0 nothing is written; the original CSV is used as the 100% input.

Normally run by benchmark.py, but it can be run on its own:

    spark-submit --master spark://<your master node name>:<your port number> pipeline/8_sample_data.py \
        /US_Accidents_March23.csv /bench 0.25 0.5

Arguments (in order): raw CSV path, output folder, one or more fractions
Output: <output folder>/sample_25/raw.csv/, <output folder>/sample_50/raw.csv/ (CSV folders with headers)
"""
import sys
from pyspark.sql import SparkSession

RAW_PATH = sys.argv[1]
OUT_BASE = sys.argv[2].rstrip("/")
FRACTIONS = [float(f) for f in sys.argv[3:]]
SEED = 42

spark = SparkSession.builder.appName("AccidentHotspots-Sample").getOrCreate()
spark.sparkContext.setLogLevel("WARN")

# Read every column as text so the sample is written back exactly as it appears in the raw file
raw = spark.read.csv(RAW_PATH, header=True, inferSchema=False)

for fraction in FRACTIONS:
    label = f"sample_{round(fraction * 100)}"
    if fraction >= 1.0:
        print(f"ROWS {label} {raw.count()}")
        continue
    out_path = f"{OUT_BASE}/{label}/raw.csv"
    sample = raw.sample(fraction=fraction, seed=SEED)
    sample.write.mode("overwrite").option("header", True).csv(out_path)
    rows = spark.read.csv(out_path, header=True).count()
    print(f"ROWS {label} {rows}")
    print(f"Wrote {rows:,} rows ({fraction:.0%}) to {out_path}")

spark.stop()
