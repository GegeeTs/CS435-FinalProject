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