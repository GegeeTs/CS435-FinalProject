import folium
import pandas as pd


def create_accident_map(df):
    if df.empty:
        return folium.Map(
            location=[39.8283, -98.5795],
            zoom_start=4
        )

    center = [
        df["Start_Lat"].mean(),
        df["Start_Lng"].mean()
    ]

    accident_map = folium.Map(
        location=center,
        zoom_start=11,
        tiles="OpenStreetMap"
    )

    for _, accident in df.iterrows():
        severity = accident["Severity"]
        timestamp = accident["Start_Time"]

        time_text = (
            timestamp.strftime("%Y-%m-%d %H:%M")
            if not isinstance(timestamp, str)
            and not pd.isna(timestamp)
            else str(timestamp)
        )

        popup_content = (
            f"Severity: {severity}<br>"
            f"Time: {time_text}"
        )

        folium.CircleMarker(
            location=[
                accident["Start_Lat"],
                accident["Start_Lng"]
            ],
            radius=6,
            color="red",
            fill=True,
            fill_color="red",
            fill_opacity=0.7,
            popup=folium.Popup(
                popup_content,
                max_width=250
            )
        ).add_to(accident_map)

    return accident_map