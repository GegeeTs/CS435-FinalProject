"""
Week 13: Prepare and normalize the data needed for K-Means clustering

Reads the per-cell statistics from 4_cell_stats.py, picks the features K-Means will group cells by
(accident frequency, severity, weather), transforms the skewed ones, and scales everything so each
feature counts equally in the distance calculation.

To run this file on cluster:
Run 4_cell_stats.py first (with all years, i.e. no year argument or "all") so /hotspots.parquet exists

    spark-submit --master spark://<your master node name>:<your port number> pipeline/5_kmeans_setup.py

Optional arguments (in order): input path, output path
    spark-submit --master spark://YOUR_MASTER_HOST:YOUR_MASTER_PORT pipeline/5_kmeans_setup.py /hotspots.parquet /kmeans_features.parquet

Use /cell_stats.parquet as the input instead to cluster every cell rather than only the hotspots.

Output:
    /kmeans_features.parquet/   one row per cell: Cell_ID, location, the feature values (capped, unscaled),
                                Pct_Severe and Pct_Adverse_Weather for describing clusters (not clustered on),
                                and a "features" vector column (scaled) ready for pyspark.ml.clustering.KMeans

Feature definitions
(per-cell values come from pipeline/4_cell_stats.py, which averages the cleaned accidents from pipeline/2_clean_data.py;
"capped" = clipped to the 1st-99th percentile across cells; every feature is then standardized to
mean 0 and standard deviation 1 before clustering)

    Feature               Definition                                                  Transform
    --------------------  ----------------------------------------------------------  ---------------------------
    Log_Accident_Count    Number of accidents in the cell                             log(1 + x), not capped
    Avg_Severity          Mean severity (1-4) of the cell's accidents                 capped
    Log_Avg_Duration_min  Mean minutes from Start_Time to End_Time                    log(1 + x), then capped
    Pct_Rain              Share of accidents with Weather_Group = Rain                capped
                          (rain, drizzle, showers, thunderstorms)
    Pct_Snow_Ice          Share with Weather_Group = Snow/Ice                         capped
                          (snow, sleet, ice, freezing rain, wintry mix, hail)
    Pct_Fog               Share with Weather_Group = Fog                              capped
                          (fog, mist, haze, smoke, dust, sand)
    Avg_Visibility_mi     Mean visibility in miles (missing values filled with the    capped
                          state/month median in 2_clean_data.py)
    Avg_Precip_in         Mean precipitation in inches (missing filled with the       capped
                          state/month median, any still missing set to 0)

Not used: Pct_Adverse_Weather and Pct_Severe (would double-count weather/severity; kept for describing
clusters), Cell_Lat/Cell_Lng (location), temperature/humidity/wind (climate), Pct_Clear/Cloudy/Other/Unknown.
"""
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.ml import Pipeline
from pyspark.ml.feature import VectorAssembler, StandardScaler


IN_PATH = sys.argv[1] if len(sys.argv) > 1 else "/hotspots.parquet"
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else "/kmeans_features.parquet"

FEATURES = ["Log_Accident_Count", "Avg_Severity", "Log_Avg_Duration_min",
            "Pct_Rain", "Pct_Snow_Ice", "Pct_Fog", "Avg_Visibility_mi", "Avg_Precip_in"]
DESCRIBE_ONLY = ["Pct_Severe", "Pct_Adverse_Weather"]
NO_CAP = {"Log_Accident_Count"}   # the biggest counts are real hotspots, not bad data
LOW_Q, HIGH_Q = 0.01, 0.99

spark = (SparkSession.builder
         .appName("AccidentHotspots-KMeansPrep")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

cells = spark.read.parquet(IN_PATH)
print(f"Cells read from {IN_PATH}: {cells.count():,}")

# Log-transform skewed features so a few huge cells don't dominate the distances
cells = (cells.withColumn("Log_Accident_Count", F.log1p("Accident_Count"))
              .withColumn("Log_Avg_Duration_min", F.log1p("Avg_Duration_min")))

before = cells.count()
cells = cells.dropna(subset=FEATURES)
print(f"Cells dropped for missing feature values: {before - cells.count():,}")

# Cap outliers (likely bad source records) at the 1st/99th percentile
cap_features = [c for c in FEATURES if c not in NO_CAP]
bounds = cells.approxQuantile(cap_features, [LOW_Q, HIGH_Q], 0.0)

print(f"\nCapping each feature to its {LOW_Q:.0%}-{HIGH_Q:.0%} range (not capped: {', '.join(NO_CAP)}):")
for name, (lo, hi) in zip(cap_features, bounds):
    n_capped = cells.filter((F.col(name) < lo) | (F.col(name) > hi)).count()
    print(f"  {name:<22} [{lo:.4f}, {hi:.4f}]   cells capped: {n_capped}")
    cells = cells.withColumn(name, F.least(F.greatest(F.col(name), F.lit(lo)), F.lit(hi)))
print()

# Standardize to mean 0, std 1 so units don't decide the weighting
assembler = VectorAssembler(inputCols=FEATURES, outputCol="raw_features")
scaler = StandardScaler(inputCol="raw_features", outputCol="features", withMean=True, withStd=True)
model = Pipeline(stages=[assembler, scaler]).fit(cells)

prepared = (model.transform(cells)
                 .select("Cell_ID", "Grid_Row", "Grid_Col", "Cell_Lat", "Cell_Lng",
                         "Accident_Count", *DESCRIBE_ONLY, *FEATURES, "features"))
prepared.write.mode("overwrite").parquet(OUT_PATH)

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