"""
Task 3: Divide the accident locations into geographic grid cells based on their latitude and longitude

Reads the cleaned data from Task 2 and adds a grid cell to every accident, so later steps
(per-cell statistics, top 10% hotspots, K-Means, the map) can simply group by Cell_ID.

To run this file on cluster:
Run pipeline/2_clean_data.py first so /accidents_clean.parquet exists

run spark-submit --master spark://<your master node name>:<your port number> pipeline/3_grid.py

Optional arguments (in order): input path, output path, cell size in degrees, grid cells output path
    spark-submit --master spark://YOUR_MASTER_HOST:YOUR_MASTER_PORT pipeline/3_grid.py /accidents_clean.parquet /accidents_grid.parquet 0.1 /grid_cells.parquet

Output:
    /accidents_grid.parquet/    every cleaned accident + its grid cell, partitioned by State and Year
    /grid_cells.parquet/        one row per non-empty cell with its center and corner coordinates (for the map)

Teammates will then load it with:
    df = spark.read.parquet("/accidents_grid.parquet")
    df.groupBy("Cell_ID").agg(...)
"""
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F


IN_PATH = sys.argv[1] if len(sys.argv) > 1 else "/accidents_clean.parquet"
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else "/accidents_grid.parquet"
CELL_SIZE = float(sys.argv[3]) if len(sys.argv) > 3 else 0.1   # degrees; 0.1 is about 11 km north-south
CELLS_PATH = sys.argv[4] if len(sys.argv) > 4 else "/grid_cells.parquet"

spark = (SparkSession.builder
         .appName("AccidentHotspots-Grid")
         .config("spark.sql.shuffle.partitions", "64")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

df = spark.read.parquet(IN_PATH)
print(f"Cleaned rows: {df.count():,}")
print(f"Cell size: {CELL_SIZE} degrees")

# 1. Assign each accident to a grid cell
#
# Grid_Row = floor(lat / cell size), Grid_Col = floor(lng / cell size)
# The grid is anchored at (0, 0) rather than at the data's min lat/lng, so a location always lands in the
# same cell no matter which years or states are loaded. This matters for the Precision@K evaluation, which
# compares cells from earlier years against a later year and needs the same grid.
#
# We round lat / cell size before flooring because of floating point error, e.g. 34.0 / 0.1 = 339.99999999999994,
# which would otherwise floor into the wrong cell when an accident sits exactly on a cell edge

def cell_index(c):
    return F.floor(F.round(F.col(c) / CELL_SIZE, 6)).cast("int")

df = (df.withColumn("Grid_Row", cell_index("Start_Lat"))
        .withColumn("Grid_Col", cell_index("Start_Lng"))
        .withColumn("Cell_ID", F.concat_ws("_", F.col("Grid_Row").cast("string"),
                                                F.col("Grid_Col").cast("string")))
        .withColumn("Cell_Lat", F.round((F.col("Grid_Row") + 0.5) * CELL_SIZE, 6))
        .withColumn("Cell_Lng", F.round((F.col("Grid_Col") + 0.5) * CELL_SIZE, 6)))

# 2. Save the accidents with their cell, partitioned by state and year like the Task 2 output

df.write.mode("overwrite").partitionBy("State", "Year").parquet(OUT_PATH)

# 3. Cell lookup table: one row per non-empty cell with its corners, so the map can draw each cell as a
# rectangle. A cell near a state border can contain accidents from more than one state, so States is a list

grid = spark.read.parquet(OUT_PATH)

cells = (grid.groupBy("Cell_ID", "Grid_Row", "Grid_Col", "Cell_Lat", "Cell_Lng")
             .agg(F.concat_ws(",", F.array_sort(F.collect_set("State"))).alias("States"))
             .withColumn("Min_Lat", F.round(F.col("Grid_Row") * CELL_SIZE, 6))
             .withColumn("Max_Lat", F.round((F.col("Grid_Row") + 1) * CELL_SIZE, 6))
             .withColumn("Min_Lng", F.round(F.col("Grid_Col") * CELL_SIZE, 6))
             .withColumn("Max_Lng", F.round((F.col("Grid_Col") + 1) * CELL_SIZE, 6))
             .withColumn("Cell_Size", F.lit(CELL_SIZE)))

cells.write.mode("overwrite").parquet(CELLS_PATH)

# Quick check by reading it back. Accident counts here are only a sanity check, the full per-cell
# statistics are calculated in the Week 13 task

print(f"Gridded rows: {grid.count():,}")
print(f"Non-empty grid cells: {spark.read.parquet(CELLS_PATH).count():,}")

missing_cell = grid.filter(F.col("Cell_ID").isNull()).count()
print(f"Rows without a cell (should be 0): {missing_cell:,}")

print("Top 10 cells by accident count (sanity check):")
(grid.groupBy("Cell_ID", "Cell_Lat", "Cell_Lng").count()
     .orderBy(F.desc("count")).show(10, truncate=False))

spark.stop()