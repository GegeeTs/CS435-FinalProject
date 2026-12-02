import os
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from cluster_loader import load_cluster_cells
from filtering import (
    TIME_OF_DAY_ORDER,
    WEATHER_ORDER,
    cities_in_state,
    filter_cells,
    ordered_options,
)
from hotspot_loader import load_filter_data, load_hotspot_cells
from map_view import CLUSTER_COLORS, create_cluster_map, create_hotspot_map


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXPORT_DIR = os.environ.get(
    "CS435_EXPORT_DIR", str(PROJECT_ROOT / "data" / "hotspots")
)
PROFILE_COLUMNS = [
    "Cluster", "Cells", "Accidents", "Avg_Accident_Count",
    "Avg_Severity", "Pct_Rain", "Pct_Snow_Ice", "Pct_Fog",
]
ALL_STATES = "All states"
ALL_CITIES = "All cities"

st.set_page_config(page_title="Traffic Accident Explorer", layout="wide")


# ---------------------------------------------------------------------------
# Data loading (cached)
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner=False, max_entries=2)
def get_hotspot_cells(export_dir):
    return load_hotspot_cells(export_dir)


# cache_resource keeps one shared copy of the filter data in memory instead
# of copying a few million rows on every rerun; the app only reads it
@st.cache_resource(show_spinner=False)
def get_filter_data(export_dir):
    return load_filter_data(export_dir)


@st.cache_data(show_spinner=False, max_entries=64)
def get_filtered_cells(export_dir, state, city, years, times, weathers):
    cube, grid = get_filter_data(export_dir)
    return filter_cells(cube, grid, state=state, city=city, years=years,
                        times=list(times), weathers=list(weathers))


@st.cache_data(show_spinner=False, max_entries=64)
def get_cities(export_dir, state):
    cube, _ = get_filter_data(export_dir)
    return cities_in_state(cube, state)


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


# ---------------------------------------------------------------------------
# Page header and view selector
# ---------------------------------------------------------------------------

st.title("Traffic Accident Explorer")
st.write(
    "Explore historical accident activity using geographic grid cells, "
    "hotspot rankings, and K-Means clusters from the Spark pipeline."
)
view = st.segmented_control(
    "Map view", ["Hotspots", "Clusters"], default="Hotspots", key="map_view"
) or "Hotspots"


# ---------------------------------------------------------------------------
# Sidebar filters
#
# Filters only apply to the Hotspots view: clusters were computed from all years
# combined, so filtering would not change which cluster a cell belongs to. In the
# Clusters view the filters stay visible but disabled, which also keeps their
# values for when the user switches back (Streamlit forgets hidden widgets)
# ---------------------------------------------------------------------------

try:
    with st.spinner("Loading hotspot data..."):
        cube, _ = get_filter_data(EXPORT_DIR)
    filters_available = True
except FileNotFoundError:
    filters_available = False
except (OSError, ValueError) as error:
    st.error(f"Unable to load filter data: {error}")
    st.stop()

filters_off = view == "Clusters"

if filters_available:
    st.sidebar.header("Filters")
    if filters_off:
        st.sidebar.info(
            "Filters apply to the Hotspots view. Clusters were computed from "
            "all years combined, so filtering would not change a cell's cluster."
        )

    states = sorted(cube["State"].cat.categories)
    state = st.sidebar.selectbox(
        "State", [ALL_STATES] + states, key="filter_state", disabled=filters_off
    )

    if state == ALL_STATES:
        city = st.sidebar.selectbox(
            "City", [ALL_CITIES], key="filter_city_all", disabled=True,
            help="Choose a state first."
        )
    else:
        city = st.sidebar.selectbox(
            "City", [ALL_CITIES] + get_cities(EXPORT_DIR, state),
            key=f"filter_city_{state}", disabled=filters_off,
            help="Cities are listed busiest first. Each grid cell belongs to "
                 "the city where most of its accidents happened.",
        )

    first_year = int(cube["Year"].min())
    last_year = int(cube["Year"].max())
    if first_year < last_year:
        years = st.sidebar.slider(
            "Years", first_year, last_year, (first_year, last_year),
            key="filter_years", disabled=filters_off,
        )
    else:
        # A slider needs two different ends, so an export with one year
        # just shows which year it covers
        years = (first_year, last_year)
        st.sidebar.caption(f"Years: {first_year} (the only year in this export)")

    time_options = ordered_options(cube["Time_Of_Day"].cat.categories, TIME_OF_DAY_ORDER)
    times = st.sidebar.multiselect(
        "Time of day", time_options, default=time_options,
        key="filter_times", disabled=filters_off,
    )

    weather_options = ordered_options(cube["Weather_Group"].cat.categories, WEATHER_ORDER)
    weathers = st.sidebar.multiselect(
        "Weather", weather_options, default=weather_options,
        key="filter_weathers", disabled=filters_off,
    )

    if last_year >= 2023 and years[1] >= 2023:
        st.sidebar.caption("2023 only includes January to March.")


# ---------------------------------------------------------------------------
# Load the cells for the selected view
# ---------------------------------------------------------------------------

if view == "Clusters":
    try:
        with st.spinner("Loading cluster data..."):
            cells, profiles = get_cluster_data(EXPORT_DIR)
    except (OSError, ValueError) as error:
        st.error(f"Unable to load clusters data: {error}")
        st.stop()
    map_key = "clusters_map"

elif filters_available:
    if not times or not weathers:
        st.info("Select at least one time of day and one weather condition.")
        st.stop()

    with st.spinner("Applying filters..."):
        cells = get_filtered_cells(
            EXPORT_DIR,
            None if state == ALL_STATES else state,
            None if city == ALL_CITIES else city,
            years,
            tuple(times),
            tuple(weathers),
        )
    # A new key for each filter combination makes the map redraw (and zoom
    # to the selected area) whenever the filters change
    filter_key = (state, city, years, tuple(times), tuple(weathers))
    map_key = f"hotspots_map_{abs(hash(filter_key))}"

else:
    st.warning(
        "Filter data not found, so filters are turned off. Run "
        "pipeline/7_filter_data.py and copy filter_cube.parquet and "
        "cell_areas.parquet into the export folder to enable them."
    )
    try:
        with st.spinner("Loading hotspot data..."):
            cells = get_hotspot_cells(EXPORT_DIR)
    except (OSError, ValueError) as error:
        st.error(f"Unable to load hotspots data: {error}")
        st.stop()
    map_key = "hotspots_map"

if cells.empty:
    st.info("No accidents match these filters. Try widening the selection.")
    st.stop()


# ---------------------------------------------------------------------------
# Metrics, legend, and map
# ---------------------------------------------------------------------------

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
        "Hotspots are approximately the top 10% of the cells shown by "
        "accident count, recalculated for the current filters; ties at the "
        "cutoff are included."
    )

st.caption("Hover over a cell for a summary, or click it for statistics.")
with st.spinner("Drawing grid cells..."):
    accident_map = (
        create_cluster_map(cells)
        if view == "Clusters" else create_hotspot_map(cells)
    )

st_folium(
    accident_map, width=None, height=600,
    key=map_key, returned_objects=[],
)


# ---------------------------------------------------------------------------
# Cluster profiles (Clusters view only)
# ---------------------------------------------------------------------------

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