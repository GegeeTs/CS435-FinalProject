import os
from pathlib import Path

import streamlit as st
from streamlit_folium import st_folium

from hotspot_loader import load_hotspot_cells
from map_view import create_hotspot_map


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXPORT_DIR = os.environ.get(
    "CS435_EXPORT_DIR",
    str(PROJECT_ROOT / "data" / "hotspots"),
)

st.set_page_config(
    page_title="Traffic Accident Explorer",
    layout="wide"
)


@st.cache_data(show_spinner=False, max_entries=2)
def get_hotspot_cells(export_dir):
    return load_hotspot_cells(export_dir)


st.title("Traffic Accident Explorer")
st.write(
    "Explore historical accident activity using geographic grid cells "
    "and hotspot rankings from the Spark pipeline."
)

try:
    with st.spinner("Loading hotspot data..."):
        cells = get_hotspot_cells(EXPORT_DIR)
except (OSError, ValueError) as error:
    st.error(f"Unable to load hotspot data: {error}")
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
    "Hotspots are approximately the top 10% of non-empty cells by "
    "accident count; ties at the cutoff are included. "
    "Hover over a cell for a summary, or click it for statistics."
)

with st.spinner("Drawing grid cells..."):
    hotspot_map = create_hotspot_map(cells)

st_folium(
    hotspot_map,
    width=None,
    height=600,
    key="hotspot_map",
    returned_objects=[],
)

st.caption(
    "Colors show recorded accident activity, not traffic-adjusted risk. "
    "Unshaded areas are not represented by cells in this export."
)