"""Shared test setup: small synthetic exports that mimic the Spark pipeline output.

The tests never need the real dataset or the cluster. Each test gets its own
export folder built from a few hundred made-up accidents, and the expected
answers are computed directly from those accidents with pandas, so the app is
checked against an independent calculation.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

CELL_SIZE = 0.1
TIMES = ["Morning rush (6-10 AM)", "Midday (10 AM-4 PM)",
         "Evening rush (4-8 PM)", "Night (8 PM-6 AM)"]
WEATHERS = ["Clear", "Cloudy", "Rain", "Snow/Ice", "Fog", "Other", "Unknown"]

# (state, city, center lat, center lng, number of accidents)
CITIES = [
    ("CO", "Denver", 39.74, -104.99, 300),
    ("CO", "Boulder", 40.01, -105.27, 80),
    ("TX", "Houston", 29.76, -95.37, 400),
    ("TX", "Austin", 30.27, -97.74, 150),
]


def make_accidents(years=(2020, 2021, 2022), seed=1):
    """Made-up accidents with the columns the pipeline produces."""
    rng = np.random.default_rng(seed)
    parts = []
    for state, city, lat, lng, n in CITIES:
        parts.append(pd.DataFrame({
            "State": state,
            "City": city,
            "Start_Lat": lat + rng.normal(0, 0.12, n),
            "Start_Lng": lng + rng.normal(0, 0.12, n),
            "Year": rng.choice(years, n),
            "Time_Of_Day": rng.choice(TIMES, n),
            # No fog in Austin, so some filter combinations have no accidents
            "Weather_Group": rng.choice(
                [w for w in WEATHERS if not (city == "Austin" and w == "Fog")], n),
            "Severity": rng.choice([1, 2, 3, 4], n, p=[0.05, 0.75, 0.15, 0.05]),
        }))
    acc = pd.concat(parts, ignore_index=True)
    acc["Grid_Row"] = np.floor((acc["Start_Lat"] / CELL_SIZE).round(6)).astype(int)
    acc["Grid_Col"] = np.floor((acc["Start_Lng"] / CELL_SIZE).round(6)).astype(int)
    acc["Cell_ID"] = acc["Grid_Row"].astype(str) + "_" + acc["Grid_Col"].astype(str)
    return acc


def hotspot_flags(counts, top_fraction=0.10):
    """Same top-10% rule as 4_cell_stats.py, written independently for checking."""
    ordered = counts.sort_values(ascending=False)
    n_hot = int(round(len(ordered) * top_fraction))
    if n_hot == 0:
        return pd.Series(0, index=counts.index)
    cutoff = ordered.iloc[n_hot - 1]
    return (counts >= cutoff).astype(int)


def write_exports(folder, acc, with_filters=True, with_clusters=True):
    """Write the same files the pipeline exports into data/hotspots/."""
    folder.mkdir(parents=True, exist_ok=True)

    cells = acc.groupby("Cell_ID").agg(Grid_Row=("Grid_Row", "first"),
                                       Grid_Col=("Grid_Col", "first")).reset_index()
    grid = cells.assign(
        Min_Lat=cells.Grid_Row * CELL_SIZE, Max_Lat=(cells.Grid_Row + 1) * CELL_SIZE,
        Min_Lng=cells.Grid_Col * CELL_SIZE, Max_Lng=(cells.Grid_Col + 1) * CELL_SIZE,
        Cell_Size=CELL_SIZE,
    )
    grid.to_parquet(folder / "grid_cells.parquet", index=False)

    stats = acc.groupby("Cell_ID").agg(Accident_Count=("Severity", "size"),
                                       Avg_Severity=("Severity", "mean")).reset_index()
    stats["Avg_Severity"] = stats["Avg_Severity"].round(3)
    stats = stats.sort_values(["Accident_Count", "Cell_ID"], ascending=[False, True])
    stats["Count_Rank"] = range(1, len(stats) + 1)
    stats["Is_Hotspot"] = hotspot_flags(stats.set_index("Cell_ID")["Accident_Count"]).values
    stats.to_parquet(folder / "cell_stats.parquet", index=False)

    if with_filters:
        cube = (acc.groupby(["Cell_ID", "Year", "Time_Of_Day", "Weather_Group"])
                   .agg(Accident_Count=("Severity", "size"),
                        Severity_Sum=("Severity", "sum"),
                        Severe_Count=("Severity", lambda s: int((s >= 3).sum())))
                   .reset_index())
        cube.to_parquet(folder / "filter_cube.parquet", index=False)

        areas = (acc.groupby(["Cell_ID", "State", "City"]).size().rename("n").reset_index()
                    .sort_values(["Cell_ID", "n", "State", "City"],
                                 ascending=[True, False, True, True])
                    .drop_duplicates("Cell_ID")[["Cell_ID", "State", "City"]])
        areas.to_parquet(folder / "cell_areas.parquet", index=False)

    if with_clusters:
        hot = stats[stats["Is_Hotspot"] == 1].copy()
        hot["Cluster"] = np.arange(len(hot)) % 2
        hot[["Cell_ID", "Cluster"]].to_parquet(folder / "cell_clusters.parquet", index=False)
        profiles = (hot.groupby("Cluster")
                       .agg(Cells=("Cell_ID", "size"), Accidents=("Accident_Count", "sum"),
                            Avg_Accident_Count=("Accident_Count", "mean"),
                            Avg_Severity=("Avg_Severity", "mean"))
                       .reset_index())
        profiles["Pct_Rain"] = [0.10, 0.05][:len(profiles)]
        profiles["Pct_Snow_Ice"] = [0.02, 0.08][:len(profiles)]
        profiles["Pct_Fog"] = [0.01, 0.03][:len(profiles)]
        profiles.to_csv(folder / "kmeans_clusters.csv", index=False)

    return folder


@pytest.fixture
def accidents():
    return make_accidents()


@pytest.fixture
def export_dir(tmp_path, accidents):
    return write_exports(tmp_path / "exports", accidents)
