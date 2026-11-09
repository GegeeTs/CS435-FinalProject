from pathlib import Path

import pandas as pd


DATA_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "sample_accidents.csv"
)

REQUIRED_COLUMNS = {
    "Start_Lat",
    "Start_Lng",
    "Severity",
    "Start_Time",
}


def load_accidents(path=DATA_PATH):
    df = pd.read_csv(path)

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    df["Start_Lat"] = pd.to_numeric(
        df["Start_Lat"], errors="coerce"
    )
    df["Start_Lng"] = pd.to_numeric(
        df["Start_Lng"], errors="coerce"
    )

    df["Start_Time"] = pd.to_datetime(
        df["Start_Time"], errors="coerce"
    )

    df = df.dropna(
        subset=["Start_Lat", "Start_Lng"]
    )

    df = df[
        df["Start_Lat"].between(-90, 90)
        & df["Start_Lng"].between(-180, 180)
    ]

    return df.reset_index(drop=True)