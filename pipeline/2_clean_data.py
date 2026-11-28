"""
Task 2: Clean the dataset, organize weather conditions into categories, extract date and time information, and 
save the cleaned data in Parquet format

To run this file on cluster:
Initialize cluster if not already initialized

run "hdfs dfs -put data/US_Accidents_March23.csv /"

run spark-submit --master spark://<your master node name>:<your port number> pipeline/2_clean_data.py

Output:
    /accidents_clean.parquet/

Teammates will then load it with:
    df = spark.read.parquet("/accidents_clean.parquet")
"""
import sys
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import Window


CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else "/US_Accidents_March23.csv"
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else "/accidents_clean.parquet"

spark = (SparkSession.builder
         .appName("AccidentHotspots-Clean")
         .config("spark.sql.shuffle.partitions", "64")
         .getOrCreate())
spark.sparkContext.setLogLevel("WARN")

df = spark.read.csv(CSV_PATH, header=True, inferSchema=True)
print(f"Raw rows: {df.count():,}")

# 0. Rename columns with units in parentheses, as parentheses can cause errors when writing Parquet. also changes % to _pct

for old in df.columns:
    new = old.replace("(", "_").replace(")", "").replace("%", "pct")
    if new != old:
        df = df.withColumnRenamed(old, new)

# 1. Cleaning and filtering

# We will remove any rows missing location or start time
# Next, we drop duplicates with the same start time at the exact same coordinates, also we will keep the row with the lowest ID so
# every run keeps the same records

df = df.dropna(subset=["Start_Lat", "Start_Lng", "Start_Time"])

dup_window = Window.partitionBy("Start_Time", "Start_Lat", "Start_Lng").orderBy("ID")
df = (df.withColumn("_rn", F.row_number().over(dup_window))
        .filter(F.col("_rn") == 1)
        .drop("_rn"))

df = df.drop("ID", "End_Lat", "End_Lng", "Wind_Chill_F", "Country", "Turning_Loop")

# 2. Removing physically impossible values. Nulls are kept here, as they are dealt with in the following steps, so each check allows null

df = df.withColumn("Duration_min",
                   (F.unix_timestamp("End_Time") - F.unix_timestamp("Start_Time")) / 60)

def ok(cond, c):
    return F.col(c).isNull() | cond

df = df.filter(
    ok(F.col("Temperature_F").between(-50, 130), "Temperature_F") &
    ok(F.col("Humidity_pct").between(0, 100), "Humidity_pct") &
    ok(F.col("Visibility_mi").between(0, 100), "Visibility_mi") &
    ok(F.col("Wind_Speed_mph").between(0, 200), "Wind_Speed_mph") &
    ok(F.col("Precipitation_in") >= 0, "Precipitation_in") &
    ok(F.col("Duration_min") >= 0, "Duration_min")
)

# 3. Extract date and time information, where 1 = Sunday, 2 = Monday, etc.

df = (df.withColumn("Year", F.year("Start_Time"))
        .withColumn("Month", F.month("Start_Time"))
        .withColumn("DayOfWeek", F.dayofweek("Start_Time"))   
        .withColumn("Hour", F.hour("Start_Time"))
        .withColumn("Is_Weekend", F.col("DayOfWeek").isin(1, 7).cast("int")))

# 4. Addressing missing values by filling weather fields with the median for that state and month, since weather varies 
# by location and time of year

weather_cols = ["Temperature_F", "Precipitation_in", "Wind_Speed_mph", "Humidity_pct", "Visibility_mi"]


medians = df.groupBy("State", "Month").agg(*[
    F.percentile_approx(c, 0.5).alias(f"{c}_median") for c in weather_cols
])
df = df.join(F.broadcast(medians), on=["State", "Month"], how="left")
for c in weather_cols:
    df = df.withColumn(c, F.coalesce(F.col(c), F.col(f"{c}_median"))).drop(f"{c}_median")

# Some state/month groups have no precipitation data at all, so we fill any leftovers with 0

df = df.fillna({"Precipitation_in": 0.0})

# 5. Group the 100+ Weather_Condition strings into categories. Order matters, as "Light Freezing Rain" should count as 
# Snow/Ice, not Rain, so Snow/Ice is checked first

w = F.lower(F.col("Weather_Condition"))
df = df.withColumn("Weather_Group",
    F.when(F.col("Weather_Condition").isNull(), "Unknown")
     .when(w.rlike("snow|sleet|ice|freezing|wintry|hail"), "Snow/Ice")
     .when(w.rlike("rain|drizzle|shower|thunder|t-storm|storm"), "Rain")
     .when(w.rlike("fog|mist|haze|smoke|dust|sand"), "Fog")
     .when(w.rlike("cloud|overcast"), "Cloudy")
     .when(w.rlike("clear|fair"), "Clear")
     .otherwise("Other"))

# 6. Road features: True/False -> 1/0

road_cols = ["Amenity", "Bump", "Crossing", "Give_Way", "Junction", "No_Exit",
             "Railway", "Roundabout", "Station", "Stop", "Traffic_Calming",
             "Traffic_Signal"]
for c in road_cols:
    df = df.withColumn(c, F.col(c).cast("boolean").cast("int"))

# 7. Save as Parquet partitioned by state and year

df.write.mode("overwrite").partitionBy("State", "Year").parquet(OUT_PATH)

# Quick check by reading it back

clean = spark.read.parquet(OUT_PATH)
print(f"Clean rows: {clean.count():,}")
clean.printSchema()
clean.groupBy("Weather_Group").count().orderBy(F.desc("count")).show()

spark.stop()
