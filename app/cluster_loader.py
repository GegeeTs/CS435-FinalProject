from pathlib import Path
import pandas as pd
from hotspot_loader import load_hotspot_cells


def load_cluster_cells(export_dir):
    export_dir = Path(export_dir).expanduser()
    cells = load_hotspot_cells(export_dir)

    clusters = pd.read_parquet(
        export_dir / "cell_clusters.parquet",
        columns=["Cell_ID", "Cluster"],
    )

    if clusters.empty:
        raise ValueError("The clustering dataset contains no cells.")

    if clusters[["Cell_ID", "Cluster"]].isna().any().any():
        raise ValueError("The clustering dataset contains missing IDs or assignments.")

    if clusters["Cell_ID"].duplicated().any():
        raise ValueError("The clustering dataset contains duplicate cell IDs.")

    cluster_numbers = pd.to_numeric(clusters["Cluster"], errors="raise")

    if ((cluster_numbers < 0) | (cluster_numbers % 1 != 0)).any():
        raise ValueError("Cluster assignments must be non-negative integers.")

    clusters["Cluster"] = cluster_numbers.astype("Int64")

    unmatched = ~clusters["Cell_ID"].isin(cells["Cell_ID"])
    if unmatched.any():
        raise ValueError(
            f"{int(unmatched.sum())} clustered cells have no matching map cell."
        )

    return cells.merge(
        clusters,
        on="Cell_ID",
        how="left",
        validate="one_to_one",
    )
