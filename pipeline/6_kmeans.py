"""
Week 14: Implement K-Means, test different numbers of clusters, evaluate with Silhouette Scores,
and examine what makes the clusters different

Reads the prepared features from the K-Means prep step, fits K-Means for a range of k, scores each k with
the Silhouette Score, then refits the chosen k and describes each cluster.

To run this file on cluster:
Run pipeline/5_kmeans_setup.py first so /kmeans_features.parquet exists

    spark-submit --master spark://<your master node name>:<your port number> pipeline/6_kmeans.py

Optional arguments (in order): input path, output path, k range to test, k to use
    spark-submit --master spark://YOUR_MASTER_HOST:YOUR_MASTER_PORT pipeline/6_kmeans.py /kmeans_features.parquet /cell_clusters.parquet 2-10 4
If the last argument is left out, the k with the best Silhouette Score is used.

Output:
    /cell_clusters.parquet/        one row per cell with its Cluster number (for the map)
    output/kmeans_k_scores.csv     Silhouette Score and cost for every k tested (for the report)
    output/kmeans_clusters.csv     average feature values for each cluster (for the report)
"""
import csv
import os
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import Window
from pyspark.ml.clustering import KMeans
from pyspark.ml.evaluation import ClusteringEvaluator


IN_PATH = sys.argv[1] if len(sys.argv) > 1 else "/kmeans_features.parquet"
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else "/cell_clusters.parquet"
K_RANGE = sys.argv[3] if len(sys.argv) > 3 else "2-10"
CHOSEN_K = int(sys.argv[4]) if len(sys.argv) > 4 else None
OUT_DIR = "output"
SEED = 42

ID_COLS = ["Cell_ID", "Grid_Row", "Grid_Col", "Cell_Lat", "Cell_Lng", "Accident_Count"]
DESCRIBE_ONLY = ["Pct_Severe", "Pct_Adverse_Weather"]

k_lo, k_hi = (int(x) for x in K_RANGE.split("-"))

spark = (SparkSession.builder
         .appName("AccidentHotspots-KMeans")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

data = spark.read.parquet(IN_PATH).cache()

# Feature list comes from the setup output, so it always matches 5_kmeans_setup.py
FEATURES = [c for c in data.columns if c not in ID_COLS + DESCRIBE_ONLY + ["features"]]
print(f"Features ({len(FEATURES)}): {', '.join(FEATURES)}")
print(f"Cells to cluster: {data.count():,}")

evaluator = ClusteringEvaluator(featuresCol="features", predictionCol="Cluster",
                                metricName="silhouette")

def fit(k):
    return KMeans(k=k, seed=SEED, featuresCol="features", predictionCol="Cluster",
                  maxIter=100).fit(data)

# Test each k: Silhouette (higher is better) and cost (look for the elbow)
print(f"\nTesting k = {k_lo} to {k_hi}:")
print(f"  {'k':>3}  {'Silhouette':>10}  {'Cost':>12}  {'Smallest cluster':>16}")
scores = []
for k in range(k_lo, k_hi + 1):
    model = fit(k)
    sil = evaluator.evaluate(model.transform(data))
    cost = model.summary.trainingCost
    smallest = min(model.summary.clusterSizes)
    scores.append((k, sil, cost, smallest))
    print(f"  {k:>3}  {sil:>10.4f}  {cost:>12.1f}  {smallest:>16,}")

best_k = max(scores, key=lambda s: s[1])[0]
k = CHOSEN_K if CHOSEN_K is not None else best_k
print(f"\nBest Silhouette Score: k = {best_k}")
print(f"Using k = {k}" + ("" if CHOSEN_K is None else " (chosen on the command line)"))
if CHOSEN_K is None and best_k == 2:
    print("Note: k = 2 often scores best but only splits cells into 'big' vs 'small'. "
          "Compare with the next best k and pass it as the 4th argument if it describes the data better.")

os.makedirs(OUT_DIR, exist_ok=True)
with open(os.path.join(OUT_DIR, "kmeans_k_scores.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["k", "silhouette", "cost", "smallest_cluster"])
    w.writerows(scores)

# Final model with the chosen k
model = fit(k)
clustered = model.transform(data).drop("features")
clustered.write.mode("overwrite").parquet(OUT_PATH)
clustered = spark.read.parquet(OUT_PATH)

profile = (clustered.groupBy("Cluster")
                    .agg(F.count("*").alias("Cells"),
                         F.sum("Accident_Count").alias("Accidents"),
                         F.round(F.avg("Accident_Count"), 0).alias("Avg_Accident_Count"),
                         *[F.round(F.avg(c), 4).alias(c)
                           for c in FEATURES + [d for d in DESCRIBE_ONLY if d in clustered.columns]
                           if c != "Log_Accident_Count"])
                    .orderBy("Cluster"))

print(f"\nCluster profiles (k = {k}, averages per cell):")
profile.show(truncate=False)

rows = profile.collect()
with open(os.path.join(OUT_DIR, "kmeans_clusters.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(rows[0].__fields__)
    w.writerows([tuple(r) for r in rows])

# Cluster centers are in standard deviations from the average cell; |value| >= 0.5 counts as a defining trait
print("What stands out in each cluster (standard deviations from the average hotspot cell):")
for i, center in enumerate(model.clusterCenters()):
    traits = sorted(zip(FEATURES, center), key=lambda t: -abs(t[1]))
    strong = [f"{'high' if v > 0 else 'low'} {name} ({v:+.2f})" for name, v in traits if abs(v) >= 0.5]
    size = next(r["Cells"] for r in rows if r["Cluster"] == i)
    print(f"  Cluster {i} ({size:,} cells): " + (", ".join(strong) if strong else "close to average on every feature"))

print("\nBusiest cells in each cluster:")
top = Window.partitionBy("Cluster").orderBy(F.desc("Accident_Count"))
(clustered.withColumn("_r", F.row_number().over(top)).filter("_r <= 3")
          .select("Cluster", "Cell_ID", "Cell_Lat", "Cell_Lng", "Accident_Count")
          .orderBy("Cluster", F.desc("Accident_Count"))
          .show(3 * k, truncate=False))

print(f"Saved: {OUT_PATH}, {OUT_DIR}/kmeans_k_scores.csv, {OUT_DIR}/kmeans_clusters.csv")
spark.stop()