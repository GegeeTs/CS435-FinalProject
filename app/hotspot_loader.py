from pathlib import Path
import pandas as pd

GRID_COLUMNS = [
    "Cell_ID",
    "Min_Lat",
    "Max_Lat",
    "Min_Lng",
    "Max_Lng",
    "Cell_Size",
]

STATS_COLUMNS = [
    "Cell_ID",
    "Accident_Count",
    "Avg_Severity",
    "Count_Rank",
    "Is_Hotspot",
]


def load_hotspot_cells(export_dir):
    export_dir = Path(export_dir).expanduser()

    grid = pd.read_parquet(export_dir / "grid_cells.parquet")
    stats = pd.read_parquet(export_dir / "cell_stats.parquet")

    for name, frame, required in [
        ("Grid boundaries", grid, GRID_COLUMNS),
        ("Cell statistics", stats, STATS_COLUMNS),
    ]:
        missing = set(required) - set(frame.columns)
        if missing:
            raise ValueError(
                f"{name} is missing columns: {sorted(missing)}"
            )

        if frame["Cell_ID"].isna().any():
            raise ValueError(f"{name} contains missing cell IDs.")

    if stats.empty:
        raise ValueError("The statistics dataset contains no cells.")

    cells = stats[STATS_COLUMNS].merge(
        grid[GRID_COLUMNS],
        on="Cell_ID",
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    unmatched = cells["_merge"].ne("both")
    if unmatched.any():
        raise ValueError(
            f"{int(unmatched.sum())} statistics cells have no boundaries."
        )

    return cells.drop(columns="_merge").reset_index(drop=True)

CUBE_COLUMNS = [
    "Cell_ID",
    "Year",
    "Time_Of_Day",
    "Weather_Group",
    "Accident_Count",
    "Severity_Sum",
]

AREA_COLUMNS = ["Cell_ID", "State", "City"]


def load_filter_data(export_dir):
    """Load the pre-aggregated filter data from pipeline/7_filter_data.py.

    Returns (cube, grid):
      cube: one row per cell / year / time of day / weather group, with the
            cell's State and City attached for the area filter
      grid: cell boundaries for drawing the map
    """
    export_dir = Path(export_dir).expanduser()

    cube = pd.read_parquet(
        export_dir / "filter_cube.parquet", columns=CUBE_COLUMNS
    )
    areas = pd.read_parquet(
        export_dir / "cell_areas.parquet", columns=AREA_COLUMNS
    )
    grid = pd.read_parquet(
        export_dir / "grid_cells.parquet", columns=GRID_COLUMNS
    )

    if cube.empty:
        raise ValueError("The filter dataset contains no rows.")
    if areas["Cell_ID"].duplicated().any():
        raise ValueError("Cell areas contain duplicate cell IDs.")

    cube = cube.merge(areas, on="Cell_ID", how="left")
    cube["State"] = cube["State"].fillna("(Unknown state)")
    cube["City"] = cube["City"].fillna("(Unknown city)")

    # Repeated text values are stored as categories, which keeps a cube of
    # a few million rows small in memory and quick to filter
    for column in ["Cell_ID", "Time_Of_Day", "Weather_Group", "State", "City"]:
        cube[column] = cube[column].astype("category")
    cube["Year"] = cube["Year"].astype("int16")

    missing_bounds = set(cube["Cell_ID"].cat.categories) - set(grid["Cell_ID"])
    if missing_bounds:
        raise ValueError(
            f"{len(missing_bounds)} filter cells have no boundaries."
        )

    return cube, grid