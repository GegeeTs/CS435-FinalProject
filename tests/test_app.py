"""End-to-end tests of the Streamlit app, run headless with Streamlit's AppTest.

Each test points the app at its own synthetic export folder through
CS435_EXPORT_DIR, then clicks through the views and filters like a user would.
"""
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from conftest import make_accidents, write_exports

MAIN = str(Path(__file__).resolve().parent.parent / "app" / "main.py")


def run_app(monkeypatch, folder):
    monkeypatch.setenv("CS435_EXPORT_DIR", str(folder))
    return AppTest.from_file(MAIN, default_timeout=120).run()


def metrics(at):
    return {m.label: m.value for m in at.metric}


def assert_no_errors(at):
    problems = [str(e.value) for e in list(at.exception) + list(at.error)]
    assert not problems, problems


def as_int(text):
    return int(text.replace(",", ""))


# Main workflow

def test_default_view_shows_all_accidents(monkeypatch, export_dir, accidents):
    at = run_app(monkeypatch, export_dir)
    assert_no_errors(at)
    m = metrics(at)
    assert as_int(m["Recorded accidents"]) == len(accidents)
    assert as_int(m["Grid cells"]) == accidents["Cell_ID"].nunique()
    stats = pd.read_parquet(export_dir / "cell_stats.parquet")
    assert as_int(m["Hotspot cells"]) == stats["Is_Hotspot"].sum()


def test_state_and_city_filters_update_the_map(monkeypatch, export_dir):
    at = run_app(monkeypatch, export_dir)
    total = as_int(metrics(at)["Recorded accidents"])

    at.sidebar.selectbox[0].set_value("TX").run()
    assert_no_errors(at)
    tx_total = as_int(metrics(at)["Recorded accidents"])
    assert 0 < tx_total < total

    at.sidebar.selectbox[1].set_value("Houston").run()
    assert_no_errors(at)
    assert 0 < as_int(metrics(at)["Recorded accidents"]) < tx_total

    # Changing the state resets the city
    at.sidebar.selectbox[0].set_value("CO").run()
    assert at.sidebar.selectbox[1].value == "All cities"


def test_year_time_and_weather_filters(monkeypatch, export_dir, accidents):
    at = run_app(monkeypatch, export_dir)
    at.sidebar.slider[0].set_value((2022, 2022)).run()
    at.sidebar.multiselect[0].set_value(["Night (8 PM-6 AM)"]).run()
    at.sidebar.multiselect[1].set_value(["Rain"]).run()
    assert_no_errors(at)

    expected = accidents[(accidents.Year == 2022)
                         & (accidents.Time_Of_Day == "Night (8 PM-6 AM)")
                         & (accidents.Weather_Group == "Rain")]
    assert as_int(metrics(at)["Recorded accidents"]) == len(expected)


# Empty results and unexpected combinations

def test_no_weather_selected_shows_message(monkeypatch, export_dir):
    at = run_app(monkeypatch, export_dir)
    at.sidebar.multiselect[1].set_value([]).run()
    assert_no_errors(at)
    assert any("Select at least one" in i.value for i in at.info)
    assert not at.metric


def test_combination_with_no_accidents_shows_message(monkeypatch, export_dir):
    at = run_app(monkeypatch, export_dir)
    at.sidebar.selectbox[0].set_value("TX").run()
    at.sidebar.selectbox[1].set_value("Austin").run()
    at.sidebar.multiselect[1].set_value(["Fog"]).run()
    assert_no_errors(at)
    assert any("No accidents match" in i.value for i in at.info)


# Clusters view and switching views

def test_clusters_view_and_filters_kept_between_views(monkeypatch, export_dir):
    at = run_app(monkeypatch, export_dir)
    at.sidebar.selectbox[0].set_value("TX").run()
    at.sidebar.multiselect[1].set_value(["Rain", "Clear"]).run()
    filtered = metrics(at)["Recorded accidents"]

    at.button_group[0].set_value("Clusters").run()
    assert_no_errors(at)
    assert all(w.disabled for w in at.sidebar.selectbox)
    assert any(m.value.startswith("**Cluster 0") for m in at.markdown)
    assert len(at.dataframe) == 1

    at.button_group[0].set_value("Hotspots").run()
    assert_no_errors(at)
    assert at.sidebar.selectbox[0].value == "TX"
    assert metrics(at)["Recorded accidents"] == filtered


# Missing data

def test_missing_filter_files_fall_back_to_unfiltered_map(monkeypatch, tmp_path, accidents):
    folder = write_exports(tmp_path / "exports", accidents, with_filters=False)
    at = run_app(monkeypatch, folder)
    assert_no_errors(at)
    assert any("Filter data not found" in w.value for w in at.warning)
    assert as_int(metrics(at)["Recorded accidents"]) == len(accidents)


def test_missing_cluster_files_only_affect_clusters_view(monkeypatch, tmp_path, accidents):
    folder = write_exports(tmp_path / "exports", accidents, with_clusters=False)
    at = run_app(monkeypatch, folder)
    assert_no_errors(at)

    at.button_group[0].set_value("Clusters").run()
    assert any("Unable to load clusters data" in e.value for e in at.error)
    assert not at.exception

    at.button_group[0].set_value("Hotspots").run()
    assert_no_errors(at)


def test_missing_grid_file_shows_error_instead_of_crashing(monkeypatch, export_dir):
    (export_dir / "grid_cells.parquet").unlink()
    at = run_app(monkeypatch, export_dir)
    assert not at.exception
    assert at.error


def test_export_with_a_single_year(monkeypatch, tmp_path):
    folder = write_exports(tmp_path / "exports", make_accidents(years=(2022,)))
    at = run_app(monkeypatch, folder)
    assert_no_errors(at)
    assert as_int(metrics(at)["Recorded accidents"]) > 0
