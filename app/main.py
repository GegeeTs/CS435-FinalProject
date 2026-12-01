import os
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from cluster_loader import load_cluster_cells
from hotspot_loader import load_hotspot_cells
from map_view import CLUSTER_COLORS, create_cluster_map, create_hotspot_map


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXPORT_DIR = os.environ.get(
    "CS435_EXPORT_DIR", str(PROJECT_ROOT / "data" / "hotspots")
)
PROFILE_COLUMNS = [
    "Cluster", "Cells", "Accidents", "Avg_Accident_Count",
    "Avg_Severity", "Pct_Rain", "Pct_Snow_Ice", "Pct_Fog",
]

st.set_page_config(page_title="Traffic Accident Explorer", layout="wide")


@st.cache_data(show_spinner=False, max_entries=2)
def get_hotspot_cells(export_dir):
    return load_hotspot_cells(export_dir)


@st.cache_data(show_spinner=False, max_entries=2)
def get_cluster_data(export_dir):
    cells = load_cluster_cells(export_dir)
    profiles = pd.read_csv(
        Path(export_dir).expanduser() / "kmeans_clusters.csv",
        usecols=PROFILE_COLUMNS,
    )
    profiles = profiles[PROFILE_COLUMNS].apply(pd.to_numeric, errors="raise")
    if profiles.isna().any().any() or profiles["Cluster"].duplicated().any():
        raise ValueError("Cluster profiles contain missing values or duplicate IDs.")

    grouped = cells.dropna(subset=["Cluster"]).groupby("Cluster")
    indexed = profiles.set_index("Cluster")
    if indexed["Cells"].to_dict() != grouped.size().to_dict():
        raise ValueError("Cluster profile cell counts do not match the assignments.")
    if indexed["Accidents"].to_dict() != grouped["Accident_Count"].sum().to_dict():
        raise ValueError("Cluster profile accident counts do not match the map.")
    if set(indexed.index) - set(CLUSTER_COLORS):
        raise ValueError("Some clusters have no configured map color.")

    return cells, profiles.sort_values("Cluster").reset_index(drop=True)


st.title("Traffic Accident Explorer")
st.write(
    "Explore historical accident activity using geographic grid cells, "
    "hotspot rankings, and K-Means clusters from the Spark pipeline."
)
view = st.segmented_control(
    "Map view", ["Hotspots", "Clusters"], default="Hotspots", key="map_view"
) or "Hotspots"

try:
    with st.spinner("Loading map data..."):
        if view == "Clusters":
            cells, profiles = get_cluster_data(EXPORT_DIR)
        else:
            cells = get_hotspot_cells(EXPORT_DIR)
except (OSError, ValueError) as error:
    st.error(f"Unable to load {view.lower()} data: {error}")
    st.stop()

accident_column, cell_column, hotspot_column = st.columns(3)
accident_column.metric(
    "Recorded accidents", f"{int(cells['Accident_Count'].sum()):,}"
)
cell_column.metric("Grid cells", f"{len(cells):,}")
hotspot_column.metric("Hotspot cells", f"{int(cells['Is_Hotspot'].sum()):,}")

if view == "Clusters":
    st.markdown("**Legend**")
    legend_items = [
        f'<span><span aria-hidden="true" style="display:inline-block;'
        f'width:0.85rem;height:0.85rem;background:{CLUSTER_COLORS[int(cluster)]};'
        f'margin-right:0.4rem;"></span>Cluster {int(cluster)}</span>'
        for cluster in profiles["Cluster"]
    ]
    legend_items.append(
        '<span><span aria-hidden="true" style="display:inline-block;'
        'width:0.85rem;height:0.85rem;background:#64748b;'
        'margin-right:0.4rem;"></span>Not clustered</span>'
    )
    st.markdown(
        '<div style="display:flex;flex-wrap:wrap;gap:0.5rem 1rem;">'
        + "".join(legend_items) + "</div>",
        unsafe_allow_html=True,
    )
    clustered_count = int(cells["Cluster"].notna().sum())
    st.caption(
        f"Clustered cells: {clustered_count:,} · "
        f"Not clustered: {len(cells) - clustered_count:,}. "
        "Colors group cells with similar accident and weather features. "
        "Cluster numbers are category labels, not a risk ranking."
    )
else:
    st.markdown(
        "**Legend:** :red[Red: hotspot cells] · "
        ":gray[Gray: other recorded cells]"
    )
    st.caption(
        "Hotspots are approximately the top 10% of non-empty cells by "
        "accident count; ties at the cutoff are included."
    )

st.caption("Hover over a cell for a summary, or click it for statistics.")
with st.spinner("Drawing grid cells..."):
    accident_map = (
        create_cluster_map(cells)
        if view == "Clusters" else create_hotspot_map(cells)
    )

st_folium(
    accident_map, width=None, height=600,
    key=f"{view.lower()}_map", returned_objects=[],
)

if view == "Clusters":
    st.subheader("Cluster profiles")
    traits = [
        ("Pct_Fog", "highest mean fog share"),
        ("Pct_Rain", "highest mean rain share"),
        ("Avg_Severity", "highest mean severity in the clustering profiles"),
        ("Avg_Accident_Count", "highest mean accident count per cell"),
        ("Pct_Snow_Ice", "highest mean snow/ice share"),
    ]
    for profile in profiles.to_dict("records"):
        descriptions = [
            label for column, label in traits
            if profile[column] == profiles[column].max()
        ]
        description = "; ".join(descriptions) or "See the averages below"
        st.markdown(f"**Cluster {int(profile['Cluster'])}:** {description}.")

    display_profiles = profiles.rename(columns={
        "Cluster": "Cluster",
        "Cells": "Cells",
        "Accidents": "Accidents",
        "Avg_Accident_Count": "Mean accidents per cell",
        "Avg_Severity": "Mean severity",
        "Pct_Rain": "Mean rain share (%)",
        "Pct_Snow_Ice": "Mean snow/ice share (%)",
        "Pct_Fog": "Mean fog share (%)",
    }).copy()
    for column in ["Mean rain share (%)", "Mean snow/ice share (%)", "Mean fog share (%)"]:
        display_profiles[column] *= 100
    st.dataframe(display_profiles.round(3), hide_index=True, width="stretch")
    st.caption(
        "Characteristics are relative to the clusters in this export. "
        "Weather shares are averaged across cells and describe recorded accidents. "
        "Profiles summarize preprocessed clustering inputs; cell popups show "
        "the original cell statistics."
    )
