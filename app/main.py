import streamlit as st
from streamlit_folium import st_folium

from data_loader import load_accidents
from map_view import create_accident_map


st.set_page_config(
    page_title="Traffic Accident Explorer",
    page_icon="🚗",
    layout="wide"
)

st.title("Traffic Accident Explorer")
st.write(
    "Explore traffic accident locations using "
    "an interactive map."
)

st.info(
    "Displaying a small sample of historical accident "
    "records from the US Accidents (2016–2023) dataset. "
    "This sample is for visualization testing only."
)

try:
    accidents = load_accidents()

    st.metric(
        label="Sample Accident Records",
        value=len(accidents)
    )

    accident_map = create_accident_map(accidents)

    st_folium(
        accident_map,
        width=None,
        height=600,
        returned_objects=[]
    )

except (OSError, ValueError) as error:
    st.error(f"Unable to load accident data: {error}")