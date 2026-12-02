"""Tests for the filtering logic and data loaders (no Streamlit needed)."""
import shutil

import pandas as pd
import pytest

from cluster_loader import load_cluster_cells
from conftest import hotspot_flags, write_exports
from filtering import RESULT_COLUMNS, cities_in_state, filter_cells
from hotspot_loader import load_filter_data, load_hotspot_cells


# Filters give the same answers as counting the accidents directly

def test_no_filters_matches_cell_stats(export_dir):
    cube, grid = load_filter_data(export_dir)
    filtered = filter_cells(cube, grid).set_index("Cell_ID").sort_index()
    stats = load_hotspot_cells(export_dir).set_index("Cell_ID").sort_index()

    assert filtered.index.equals(stats.index)
    for column in ["Accident_Count", "Count_Rank", "Is_Hotspot"]:
        assert (filtered[column].astype(int) == stats[column].astype(int)).all(), column


def test_combined_filters_match_direct_count(export_dir, accidents):
    cube, grid = load_filter_data(export_dir)
    result = filter_cells(cube, grid, state="TX", city="Houston", years=(2021, 2022),
                          times=["Evening rush (4-8 PM)", "Night (8 PM-6 AM)"],
                          weathers=["Rain", "Snow/Ice", "Clear"])

    areas = pd.read_parquet(export_dir / "cell_areas.parquet")
    houston_cells = set(areas.loc[areas.City == "Houston", "Cell_ID"])
    expected = accidents[accidents.Cell_ID.isin(houston_cells)
                         & accidents.Year.between(2021, 2022)
                         & accidents.Time_Of_Day.isin(["Evening rush (4-8 PM)", "Night (8 PM-6 AM)"])
                         & accidents.Weather_Group.isin(["Rain", "Snow/Ice", "Clear"])]

    assert result["Accident_Count"].sum() == len(expected)
    assert len(result) == expected["Cell_ID"].nunique()
    per_cell = expected.groupby("Cell_ID")["Severity"].mean().round(3)
    got = result.set_index("Cell_ID")["Avg_Severity"]
    assert (got.sort_index() - per_cell.sort_index()).abs().max() <= 0.001


def test_hotspots_recalculated_for_selection(export_dir, accidents):
    cube, grid = load_filter_data(export_dir)
    result = filter_cells(cube, grid, state="CO").set_index("Cell_ID")
    expected = hotspot_flags(result["Accident_Count"])
    assert (result["Is_Hotspot"] == expected).all()
    assert result["Count_Rank"].tolist() == sorted(result["Count_Rank"])


def test_result_has_map_columns(export_dir):
    cube, grid = load_filter_data(export_dir)
    assert list(filter_cells(cube, grid, state="CO").columns) == RESULT_COLUMNS


# Hotspot rule edge cases

def small_cube(counts):
    """A cube with one row per cell, for testing the hotspot rule directly."""
    cube = pd.DataFrame({
        "Cell_ID": [f"c{i:02d}" for i in range(len(counts))],
        "Year": 2022, "Time_Of_Day": "Midday (10 AM-4 PM)", "Weather_Group": "Clear",
        "Accident_Count": counts, "Severity_Sum": [2 * c for c in counts],
        "State": "CO", "City": "Denver",
    })
    grid = pd.DataFrame({"Cell_ID": cube["Cell_ID"], "Min_Lat": 0.0, "Max_Lat": 0.1,
                         "Min_Lng": 0.0, "Max_Lng": 0.1, "Cell_Size": 0.1})
    return cube, grid


def test_tied_cells_at_cutoff_are_all_hotspots():
    # 20 cells -> top 10% is 2 cells; the 2nd and 3rd are tied at 50, so both count
    cube, grid = small_cube([90, 50, 50] + [10] * 17)
    result = filter_cells(cube, grid)
    assert result["Is_Hotspot"].sum() == 3


def test_too_few_cells_for_a_hotspot():
    # 4 cells -> round(0.4) = 0 hotspots, same as the pipeline
    cube, grid = small_cube([40, 30, 20, 10])
    result = filter_cells(cube, grid)
    assert result["Is_Hotspot"].sum() == 0
    assert len(result) == 4


# Empty results and unexpected filter combinations

def test_no_weather_selected_returns_empty(export_dir):
    cube, grid = load_filter_data(export_dir)
    result = filter_cells(cube, grid, weathers=[])
    assert result.empty and list(result.columns) == RESULT_COLUMNS


def test_combination_with_no_accidents_returns_empty(export_dir):
    cube, grid = load_filter_data(export_dir)
    # The synthetic data has no fog accidents in Austin
    result = filter_cells(cube, grid, state="TX", city="Austin", weathers=["Fog"])
    assert result.empty


def test_unknown_state_or_year_range_returns_empty(export_dir):
    cube, grid = load_filter_data(export_dir)
    assert filter_cells(cube, grid, state="ZZ").empty
    assert filter_cells(cube, grid, years=(1990, 1995)).empty


def test_city_list_is_busiest_first(export_dir, accidents):
    cube, _ = load_filter_data(export_dir)
    assert cities_in_state(cube, "TX") == ["Houston", "Austin"]


# Missing files and inconsistent grid identifiers

def test_missing_filter_files_raise_file_not_found(tmp_path, accidents):
    folder = write_exports(tmp_path / "exports", accidents, with_filters=False)
    with pytest.raises(FileNotFoundError):
        load_filter_data(folder)


def test_filter_cell_missing_from_grid_is_reported(export_dir):
    grid = pd.read_parquet(export_dir / "grid_cells.parquet")
    grid.iloc[1:].to_parquet(export_dir / "grid_cells.parquet", index=False)
    with pytest.raises(ValueError, match="no boundaries"):
        load_filter_data(export_dir)


def test_duplicate_cell_areas_are_reported(export_dir):
    areas = pd.read_parquet(export_dir / "cell_areas.parquet")
    pd.concat([areas, areas.head(1)]).to_parquet(export_dir / "cell_areas.parquet", index=False)
    with pytest.raises(ValueError, match="duplicate"):
        load_filter_data(export_dir)


def test_stats_cell_missing_from_grid_is_reported(export_dir):
    grid = pd.read_parquet(export_dir / "grid_cells.parquet")
    grid.iloc[1:].to_parquet(export_dir / "grid_cells.parquet", index=False)
    with pytest.raises(ValueError, match="no boundaries"):
        load_hotspot_cells(export_dir)


def test_clustered_cell_missing_from_map_is_reported(export_dir):
    clusters = pd.read_parquet(export_dir / "cell_clusters.parquet")
    clusters.loc[0, "Cell_ID"] = "999_999"
    clusters.to_parquet(export_dir / "cell_clusters.parquet", index=False)
    with pytest.raises(ValueError, match="no matching map cell"):
        load_cluster_cells(export_dir)


def test_duplicate_cluster_assignments_are_reported(export_dir):
    clusters = pd.read_parquet(export_dir / "cell_clusters.parquet")
    pd.concat([clusters, clusters.head(1)]).to_parquet(
        export_dir / "cell_clusters.parquet", index=False)
    with pytest.raises(ValueError, match="duplicate"):
        load_cluster_cells(export_dir)


def test_missing_cluster_files_raise_file_not_found(export_dir):
    shutil.rmtree(export_dir / "cell_clusters.parquet", ignore_errors=True)
    (export_dir / "cell_clusters.parquet").unlink(missing_ok=True)
    with pytest.raises(FileNotFoundError):
        load_cluster_cells(export_dir)
