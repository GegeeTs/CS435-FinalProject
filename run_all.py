"""
Runs the whole pipeline locally, one step after another.

Usage (from the repo root):
    python3 run_all.py          # run every step
    python3 run_all.py 3        # start at step 3 (skip steps whose output you already have)

Needs data/US_Accidents_March23.csv (see the "Data using" note). All outputs go into data/.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = "file://" + os.path.join(ROOT, "data")

SPARK = ["spark-submit", "--master", "local[*]", "--driver-memory", "8g"]

STEPS = [
    ("Clean data",          "2_clean_data.py",  [f"{DATA}/US_Accidents_March23.csv", f"{DATA}/accidents_clean.parquet"]),
    ("Grid cells",          "3_grid.py",          [f"{DATA}/accidents_clean.parquet", f"{DATA}/accidents_grid.parquet",
                                                 "0.1", f"{DATA}/grid_cells.parquet"]),
    ("Cell stats/hotspots", "4_cell_stats.py",  [f"{DATA}/accidents_grid.parquet", f"{DATA}/cell_stats.parquet",
                                                 "all", f"{DATA}/hotspots.parquet"]),
    ("K-Means prep",        "5_kmeans_setup.py", [f"{DATA}/hotspots.parquet", f"{DATA}/kmeans_features.parquet"]),
]

start = int(sys.argv[1]) if len(sys.argv) > 1 else 1

if start == 1 and not os.path.exists(os.path.join(ROOT, "data", "US_Accidents_March23.csv")):
    sys.exit("Missing data/US_Accidents_March23.csv")

for i, (name, script, args) in enumerate(STEPS, start=1):
    if i < start:
        print(f"--- Step {i}: {name} (skipped)")
        continue
    if not os.path.exists(os.path.join(ROOT, script)):
        sys.exit(f"Can't find {script} in {ROOT}")
    print(f"\n=== Step {i}/{len(STEPS)}: {name} ({script}) ===", flush=True)
    result = subprocess.run(SPARK + [os.path.join(ROOT, script)] + args)
    if result.returncode != 0:
        sys.exit(f"\nStep {i} ({script}) failed, stopping. Fix it, then rerun with: python3 run_all.py {i}")

print("\nAll steps finished. Outputs are in data/")