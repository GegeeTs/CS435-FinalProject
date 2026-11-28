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

def create_hotspot_map(cells):
    hotspot_map = folium.Map(
        location=[39.8283, -98.5795],
        zoom_start=4,
        tiles="OpenStreetMap",
        prefer_canvas=True,
        control_scale=True,
    )

    if cells.empty:
        return hotspot_map

    features = []
    for cell in cells.itertuples(index=False):
        west = float(cell.Min_Lng)
        east = float(cell.Max_Lng)
        south = float(cell.Min_Lat)
        north = float(cell.Max_Lat)

        features.append({
            "type": "Feature",
            "id": str(cell.Cell_ID),
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [west, south],
                    [east, south],
                    [east, north],
                    [west, north],
                    [west, south],
                ]],
            },
            "properties": {
                "Cell_ID": str(cell.Cell_ID),
                "Accident_Count": int(cell.Accident_Count),
                "Avg_Severity": float(cell.Avg_Severity),
                "Count_Rank": int(cell.Count_Rank),
                "Is_Hotspot": int(cell.Is_Hotspot),
                "Hotspot_Status": (
                    "Hotspot" if cell.Is_Hotspot else "Other recorded cell"
                ),
            },
        })

    def cell_style(feature):
        is_hotspot = feature["properties"]["Is_Hotspot"] == 1
        return {
            "fillColor": "#b91c1c" if is_hotspot else "#64748b",
            "color": "#991b1b" if is_hotspot else "#475569",
            "weight": 0.6,
            "fillOpacity": 0.7 if is_hotspot else 0.25,
        }

    folium.GeoJson(
        data={"type": "FeatureCollection", "features": features},
        name="Accident hotspot cells",
        style_function=cell_style,
        highlight_function=lambda feature: {
            "weight": 2,
            "color": "#111827",
            "fillOpacity": 0.85,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=["Cell_ID", "Accident_Count", "Hotspot_Status"],
            aliases=["Cell:", "Accidents:", "Status:"],
            localize=True,
            sticky=False,
        ),
        popup=folium.GeoJsonPopup(
            fields=[
                "Cell_ID",
                "Accident_Count",
                "Avg_Severity",
                "Count_Rank",
                "Hotspot_Status",
            ],
            aliases=[
                "Cell:",
                "Accidents:",
                "Average severity:",
                "Count rank:",
                "Status:",
            ],
            localize=True,
            max_width=300,
        ),
    ).add_to(hotspot_map)

    hotspot_map.fit_bounds([
        [float(cells["Min_Lat"].min()), float(cells["Min_Lng"].min())],
        [float(cells["Max_Lat"].max()), float(cells["Max_Lng"].max())],
    ])

    return hotspot_map


CLUSTER_COLORS = {
    0: "#0072B2",
    1: "#E69F00",
    2: "#009E73",
    3: "#CC79A7",
    4: "#D55E00",
    5: "#56B4E9",
    6: "#F0E442",
    7: "#882255",
    8: "#332288",
    9: "#88CCEE",
}


def create_cluster_map(cells):
    cluster_map = folium.Map(
        location=[39.8283, -98.5795],
        zoom_start=4,
        tiles="OpenStreetMap",
        prefer_canvas=True,
        control_scale=True,
    )

    if cells.empty:
        return cluster_map

    features = []

    for cell in cells.itertuples(index=False):
        cluster_id = (
            None if pd.isna(cell.Cluster) else int(cell.Cluster)
        )

        if cluster_id is not None and cluster_id not in CLUSTER_COLORS:
            raise ValueError(f"No color configured for cluster {cluster_id}.")

        west = float(cell.Min_Lng)
        east = float(cell.Max_Lng)
        south = float(cell.Min_Lat)
        north = float(cell.Max_Lat)

        features.append({
            "type": "Feature",
            "id": str(cell.Cell_ID),
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [west, south],
                    [east, south],
                    [east, north],
                    [west, north],
                    [west, south],
                ]],
            },
            "properties": {
                "Cell_ID": str(cell.Cell_ID),
                "Cluster_ID": cluster_id,
                "Cluster_Label": (
                    "Not clustered"
                    if cluster_id is None
                    else f"Cluster {cluster_id}"
                ),
                "Accident_Count": int(cell.Accident_Count),
                "Avg_Severity": float(cell.Avg_Severity),
                "Count_Rank": int(cell.Count_Rank),
                "Hotspot_Status": (
                    "Hotspot" if cell.Is_Hotspot else "Other recorded cell"
                ),
            },
        })

    def cell_style(feature):
        cluster_id = feature["properties"]["Cluster_ID"]
        clustered = cluster_id is not None

        return {
            "fillColor": (
                CLUSTER_COLORS[cluster_id] if clustered else "#64748b"
            ),
            "color": (
                CLUSTER_COLORS[cluster_id] if clustered else "#475569"
            ),
            "weight": 0.6,
            "fillOpacity": 0.75 if clustered else 0.20,
        }

    folium.GeoJson(
        data={"type": "FeatureCollection", "features": features},
        name="Accident cell clusters",
        style_function=cell_style,
        highlight_function=lambda feature: {
            "weight": 2,
            "color": "#111827",
            "fillOpacity": 0.85,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=["Cell_ID", "Cluster_Label", "Accident_Count"],
            aliases=["Cell:", "Cluster:", "Accidents:"],
            localize=True,
            sticky=False,
        ),
        popup=folium.GeoJsonPopup(
            fields=[
                "Cell_ID",
                "Cluster_Label",
                "Accident_Count",
                "Avg_Severity",
                "Count_Rank",
                "Hotspot_Status",
            ],
            aliases=[
                "Cell:",
                "Cluster:",
                "Accidents:",
                "Average severity:",
                "Count rank:",
                "Hotspot status:",
            ],
            localize=True,
            max_width=300,
        ),
    ).add_to(cluster_map)

    cluster_map.fit_bounds([
        [float(cells["Min_Lat"].min()), float(cells["Min_Lng"].min())],
        [float(cells["Max_Lat"].max()), float(cells["Max_Lng"].max())],
    ])

    return cluster_map
