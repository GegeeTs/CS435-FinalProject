import os
from pathlib import Path

import streamlit as st
from streamlit_folium import st_folium

from filtering import (
    TIME_OF_DAY_ORDER,
    WEATHER_ORDER,
    cities_in_state,
    filter_cells,
    ordered_options,
)

from hotspot_loader import load_filter_data, load_hotspot_cells
from map_view import create_hotspot_map


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXPORT_DIR = os.environ.get(
    "CS435_EXPORT_DIR",
    str(PROJECT_ROOT / "data" / "hotspots"),
)

ALL_STATES = "All states"
ALL_CITIES = "All cities"

st.set_page_config(
    page_title="Traffic Accident Explorer",
    layout="wide"
)

@st.cache_resource(show_spinner=False)
def get_filter_data(export_dir):
    return load_filter_data(export_dir)


@st.cache_data(show_spinner=False, max_entries=2)
def get_hotspot_cells(export_dir):
    return load_hotspot_cells(export_dir)

@st.cache_data(show_spinner=False, max_entries=64)
def get_filtered_cells(export_dir, state, city, years, times, weathers):
    cube, grid = get_filter_data(export_dir)
    return filter_cells(cube, grid, state=state, city=city, years=years,
                        times=list(times), weathers=list(weathers))

@st.cache_data(show_spinner=False, max_entries=64)
def get_cities(export_dir, state):
    cube, _ = get_filter_data(export_dir)
    return cities_in_state(cube, state)

st.title("Traffic Accident Explorer")
st.write(
    "Explore historical accident activity using geographic grid cells "
    "and hotspot rankings from the Spark pipeline."
)

try:
    with st.spinner("Loading hotspot data..."):
        cube, _ = get_filter_data(EXPORT_DIR)
    filters_available = True
        # cells = get_hotspot_cells(EXPORT_DIR)
except FileNotFoundError:
    filters_available = False
except (OSError, ValueError) as error:
    st.error(f"Unable to load filter data: {error}")
    st.stop()

if filters_available:
    # -----------------------------------------------------------------
    # Sidebar filters
    # -----------------------------------------------------------------
    st.sidebar.header("Filters")

    states = sorted(cube["State"].cat.categories)
    state = st.sidebar.selectbox("State", [ALL_STATES] + states)

    if state == ALL_STATES:
        city = st.sidebar.selectbox(
            "City", [ALL_CITIES], disabled=True,
            help="Choose a state first."
        )
    else:
        city = st.sidebar.selectbox(
            "City", [ALL_CITIES] + get_cities(EXPORT_DIR, state),
            help="Cities are listed busiest first. Each grid cell belongs to "
                 "the city where most of its accidents happened.",
        )

    first_year = int(cube["Year"].min())
    last_year = int(cube["Year"].max())
    years = st.sidebar.slider(
        "Years", first_year, last_year, (first_year, last_year)
    )

    time_options = ordered_options(cube["Time_Of_Day"].cat.categories, TIME_OF_DAY_ORDER)
    times = st.sidebar.multiselect("Time of day", time_options, default=time_options)

    weather_options = ordered_options(cube["Weather_Group"].cat.categories, WEATHER_ORDER)
    weathers = st.sidebar.multiselect("Weather", weather_options, default=weather_options)

    if last_year >= 2023 and years[1] >= 2023:
        st.sidebar.caption("2023 only includes January to March.")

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
    filter_key = (state, city, years, tuple(times), tuple(weathers))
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
        st.error(f"Unable to load hotspot data: {error}")
        st.stop()
    filter_key = "unfiltered"

if cells.empty:
    st.info("No accidents match these filters. Try widening the selection.")
    st.stop()

accident_column, cell_column, hotspot_column = st.columns(3)

accident_column.metric(
    "Recorded accidents",
    f"{int(cells['Accident_Count'].sum()):,}",
)
cell_column.metric("Grid cells", f"{len(cells):,}")
hotspot_column.metric(
    "Hotspot cells",
    f"{int(cells['Is_Hotspot'].sum()):,}",
)

st.markdown(
    "**Legend:** :red[Red: hotspot cells] · "
    ":gray[Gray: other recorded cells]"
)
st.caption(
    "Hotspots are approximately the top 10% of the cells shown by "
    "accident count, recalculated for the current filters; ties at the "
    "cutoff are included. Hover over a cell for a summary, or click it "
    "for statistics."
)

with st.spinner("Drawing grid cells..."):
    hotspot_map = create_hotspot_map(cells)

st_folium(
    hotspot_map,
    width=None,
    height=600,
    key=f"hotspot_map_{abs(hash(filter_key))}",
    returned_objects=[],
)

st.caption(
    "Colors show recorded accident activity, not traffic-adjusted risk. "
    "Unshaded areas are not represented by cells in this export."
)