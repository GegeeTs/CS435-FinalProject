"""Filtering logic for the hotspot map.

Works on the pre-aggregated cube from pipeline/7_filter_data.py, never on
individual accidents. Selecting filters keeps the matching cube rows, adds
them up per cell, and re-ranks the cells so the hotspots shown are the top
cells for the current selection.
"""
import pandas as pd


TIME_OF_DAY_ORDER = [
    "Morning rush (6-10 AM)",
    "Midday (10 AM-4 PM)",
    "Evening rush (4-8 PM)",
    "Night (8 PM-6 AM)",
]

WEATHER_ORDER = ["Clear", "Cloudy", "Rain", "Snow/Ice", "Fog", "Other", "Unknown"]

TOP_FRACTION = 0.10

RESULT_COLUMNS = [
    "Cell_ID", "Accident_Count", "Avg_Severity", "Count_Rank", "Is_Hotspot",
    "Min_Lat", "Max_Lat", "Min_Lng", "Max_Lng", "Cell_Size",
]


def ordered_options(values, preferred_order):
    """Known values in the preferred order, then any unexpected ones."""
    present = set(values)
    known = [v for v in preferred_order if v in present]
    extra = sorted(present - set(preferred_order))
    return known + extra


def filter_cells(cube, grid, state=None, city=None, years=None,
                 times=None, weathers=None, top_fraction=TOP_FRACTION):
    """Return one row per cell for the selected filters, ready for the map.

    state / city: a single name, or None for all
    years: (first_year, last_year), or None for all
    times / weathers: lists of selected groups, or None for all
    """
    mask = pd.Series(True, index=cube.index)
    if state is not None:
        mask &= cube["State"] == state
    if city is not None:
        mask &= cube["City"] == city
    if years is not None:
        mask &= cube["Year"].between(years[0], years[1])
    if times is not None:
        mask &= cube["Time_Of_Day"].isin(times)
    if weathers is not None:
        mask &= cube["Weather_Group"].isin(weathers)

    selected = cube.loc[mask]
    if selected.empty:
        return pd.DataFrame(columns=RESULT_COLUMNS)

    cells = (selected.groupby("Cell_ID", observed=True)
                     .agg(Accident_Count=("Accident_Count", "sum"),
                          Severity_Sum=("Severity_Sum", "sum"))
                     .reset_index())
    cells = cells[cells["Accident_Count"] > 0]
    cells["Cell_ID"] = cells["Cell_ID"].astype(str)
    cells["Avg_Severity"] = (cells["Severity_Sum"] / cells["Accident_Count"]).round(3)

    # Rank by accident count; Cell_ID breaks ties so the order never changes
    cells = cells.sort_values(["Accident_Count", "Cell_ID"],
                              ascending=[False, True]).reset_index(drop=True)
    cells["Count_Rank"] = range(1, len(cells) + 1)

    # Same hotspot rule as pipeline/4_cell_stats.py: the cutoff is the count of
    # the cell at the top-10% position, and every cell with at least that many
    # accidents counts, so tied cells at the boundary are treated the same
    n_hot = int(round(len(cells) * top_fraction))
    if n_hot > 0:
        cutoff = cells["Accident_Count"].iloc[n_hot - 1]
        cells["Is_Hotspot"] = (cells["Accident_Count"] >= cutoff).astype(int)
    else:
        cells["Is_Hotspot"] = 0

    cells = cells.merge(grid, on="Cell_ID", how="inner", validate="one_to_one")
    return cells[RESULT_COLUMNS]


def cities_in_state(cube, state):
    """Cities in a state, busiest first, for the city dropdown."""
    in_state = cube[cube["State"] == state]
    totals = (in_state.groupby("City", observed=True)["Accident_Count"]
                      .sum().sort_values(ascending=False))
    return [c for c in totals.index if c != "(Unknown city)"]