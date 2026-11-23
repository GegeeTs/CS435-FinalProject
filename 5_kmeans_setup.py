"""
Week 13: Prepare and normalize the data needed for K-Means clustering

Reads the per-cell statistics from 4_cell_stats.py, picks the features K-Means will group cells by
(accident frequency, severity, weather), transforms the skewed ones, and scales everything so each
feature counts equally in the distance calculation.

To run this file on cluster:
Run 4_cell_stats.py first (with all years, i.e. no year argument) so /hotspots.parquet exists

    spark-submit --master spark://<your master node name>:<your port number> 5_kmeans_prep.py

Optional arguments (in order): input path, output path
    spark-submit ... 5_kmeans_prep.py /hotspots.parquet /kmeans_features.parquet

Use /cell_stats.parquet as the input instead to cluster every cell rather than only the hotspots.

Output:
    /kmeans_features.parquet/   one row per cell: Cell_ID, location, the raw feature values, and a
                                "features" vector column (scaled) ready for pyspark.ml.clustering.KMeans

Teammates / next step will load it with:
    data = spark.read.parquet("/kmeans_features.parquet")
    model = KMeans(k=4, featuresCol="features").fit(data)

    Coding Supported By Claude.
"""
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.ml import Pipeline
from pyspark.ml.feature import VectorAssembler, StandardScaler


IN_PATH = sys.argv[1] if len(sys.argv) > 1 else "/hotspots.parquet"
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else "/kmeans_features.parquet"

spark = (SparkSession.builder
         .appName("AccidentHotspots-KMeansPrep")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

cells = spark.read.parquet(IN_PATH)
print(f"Cells read from {IN_PATH}: {cells.count():,}")

# 1. Transform skewed features
#
# Accident counts range from a few hundred to 48,000 in the busiest cell, and durations have a long tail.
# K-Means uses straight-line distance, so without a log a handful of huge cells would decide the clusters
# on their own. log1p(x) = log(1 + x), which is safe for 0.

cells = (cells.withColumn("Log_Accident_Count", F.log1p("Accident_Count"))
              .withColumn("Log_Avg_Duration_min", F.log1p("Avg_Duration_min")))

# 2. Choose the features, following the proposal: frequency, severity, and weather conditions
#
# Left out on purpose:
#   Cell_Lat / Cell_Lng      we want cells grouped by how accidents happen, not by where they are
#   Avg_Temp_F, Avg_Humidity mostly describe the local climate, so clusters would just become regions
#   Pct_Clear, Pct_Cloudy... the weather shares add up to 1, so including all of them repeats information;
#                            Pct_Adverse_Weather plus the three adverse groups carry the useful part

FEATURES = [
    "Log_Accident_Count",     # frequency
    "Avg_Severity",           # severity
    "Pct_Severe",             # share of severity 3-4 accidents
    "Log_Avg_Duration_min",   # how long accidents affect traffic
    "Pct_Adverse_Weather",    # weather: rain + snow/ice + fog
    "Pct_Rain",
    "Pct_Snow_Ice",
    "Pct_Fog",
    "Avg_Visibility_mi",
    "Avg_Precip_in",
]

# 3. Drop cells with any missing feature (VectorAssembler cannot handle nulls)

before = cells.count()
cells = cells.dropna(subset=FEATURES)
dropped = before - cells.count()
print(f"Cells dropped for missing feature values: {dropped:,}")

# 3b. Cap extreme values at the 1st and 99th percentile of each feature
#
# A few cells have values far outside the rest (e.g. an average accident duration of ~64 days, average
# precipitation 26 standard deviations above the mean), most likely from bad source records. K-Means would
# put these few cells in clusters of their own and distort the Silhouette Scores, so we pull them back
# to the 1st/99th percentile. Normal cells are unchanged.

#
# Accident count is NOT capped: the biggest counts are real (downtown LA really has 48k accidents) and are
# the most important hotspots, and the log above already stops them from dominating. Capping it would make
# the ~34 busiest cells in the country look identical.

LOW_Q, HIGH_Q = 0.01, 0.99
NO_CAP = {"Log_Accident_Count"}
CAP_FEATURES = [c for c in FEATURES if c not in NO_CAP]
bounds = cells.approxQuantile(CAP_FEATURES, [LOW_Q, HIGH_Q], 0.0)

print(f"\nCapping each feature to its {LOW_Q:.0%}-{HIGH_Q:.0%} range (not capped: {', '.join(NO_CAP)}):")
for name, (lo, hi) in zip(CAP_FEATURES, bounds):
    n_capped = cells.filter((F.col(name) < lo) | (F.col(name) > hi)).count()
    print(f"  {name:<22} [{lo:.4f}, {hi:.4f}]   cells capped: {n_capped}")
    cells = cells.withColumn(name, F.least(F.greatest(F.col(name), F.lit(lo)), F.lit(hi)))
print()

# 4. Assemble the features into one vector and standardize it
#
# StandardScaler with mean and std turns each feature into (value - mean) / std, so every feature has
# mean 0 and standard deviation 1. Otherwise a feature measured in large numbers (visibility in miles)
# would outweigh one measured in small fractions (Pct_Fog) just because of its units.

assembler = VectorAssembler(inputCols=FEATURES, outputCol="raw_features")
scaler = StandardScaler(inputCol="raw_features", outputCol="features", withMean=True, withStd=True)
model = Pipeline(stages=[assembler, scaler]).fit(cells)

prepared = (model.transform(cells)
                 .select("Cell_ID", "Grid_Row", "Grid_Col", "Cell_Lat", "Cell_Lng",
                         "Accident_Count", *FEATURES, "features"))

prepared.write.mode("overwrite").parquet(OUT_PATH)

# Quick check by reading it back

check = spark.read.parquet(OUT_PATH)
print(f"Cells ready for K-Means: {check.count():,}")
print(f"Features ({len(FEATURES)}): {', '.join(FEATURES)}\n")

scaler_model = model.stages[-1]
print("Feature means and standard deviations before scaling:")
for name, mean, std in zip(FEATURES, scaler_model.mean.toArray(), scaler_model.std.toArray()):
    print(f"  {name:<22} mean {mean:>10.4f}   std {std:>10.4f}")

print("\nFeature summary after capping (before scaling):")
check.select(FEATURES).summary("min", "25%", "50%", "75%", "max").show(truncate=False)

print("Sample of prepared rows:")
check.select("Cell_ID", "Accident_Count", "features").show(5, truncate=60)

spark.stop()