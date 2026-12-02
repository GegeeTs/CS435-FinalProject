# Testing and Spark Performance

This document records how the full application was tested (pipeline, hotspots, clustering, map, and filters), the problems found and fixed along the way, and how Spark processing time changes with dataset size.

## 1. Automated tests

The `tests/` folder contains 27 automated tests. They build small synthetic exports (a few hundred made-up accidents in four cities), so they run on any machine without the real dataset or the cluster. Expected answers are computed directly from the made-up accidents with pandas, so the app is checked against an independent calculation.

Run them from the project root:

```bash
python -m pip install pytest
python -m pytest tests
```

| Area | What is tested |
|---|---|
| Filters | No filters gives the same counts, ranks, and hotspots as `cell_stats.parquet`; combined state + city + years + time + weather filters match a direct count; average severity is recalculated correctly; hotspots are re-ranked for each selection |
| Hotspot rule | Tied cells at the top-10% cutoff are all hotspots; selections with too few cells for a top 10% show no hotspots, matching the pipeline |
| Empty results | No weather selected, an unknown state, a year range with no data, and a combination with no accidents (fog in Austin) all return an empty result instead of an error |
| Missing data | Missing filter files raise a clear error, and the app falls back to the unfiltered map; missing cluster files only affect the Clusters view; a missing grid file shows an error message instead of crashing |
| Inconsistent grid IDs | Filter or statistics cells with no grid boundaries, duplicate cell areas, clustered cells with no matching map cell, and duplicate cluster assignments are all reported |
| App workflow (headless) | Default view totals; state and city filters update the map, and the city resets when the state changes; year, time, and weather filters match a direct count; the "select at least one" and "no accidents match" messages; the Clusters view loads with the filters disabled, and filter selections are kept when switching views; an export covering a single year |

Result: **27 of 27 tests pass.**

## 2. End-to-end testing on the full dataset

The full pipeline was run on the cluster, and the app was tested by hand with the real exports.

### Pipeline checks

| Step | Check | Result |
|---|---|---|
| Load (`1_load_check_data.py`) | Rows and columns read | 7,728,394 rows, 46 columns |
| Clean (`2_clean_data.py`) | Rows after removing duplicates, missing coordinates, and impossible values | 7,186,686 rows (541,603 duplicates and 105 outliers removed) |
| Clean | Missing temperatures after filling | 0 |
| Clean | Weather grouping | Only 2,911 rows (0.04%) fall in "Other" |
| Grid (`3_grid.py`) | Rows without a cell | 0 |
| Filter data (`7_filter_data.py`) | Accidents covered by the filter table | 7,186,686, matching the cleaned data |
| Filter data | Filter table size | 733,469 rows (about 10× smaller than the accident data) |
| Precision@K (`6_precision_at_k.py`) | Test year 2022, decay 0.5 | Multi-year 0.870, previous-year 0.881, random 0.069 |

### Application checks

| Check | Result |
|---|---|
| Hotspots view, no filters | Recorded accidents 7,186,686; grid cells (33,668) and hotspot cells (3,368) match `cell_stats.parquet` |
| State filter (Colorado) | Map zooms to Colorado; all three metrics drop |
| City filter (Denver) | Map zooms further; city list resets when the state changes; Houston and Dallas at the top of the Texas list |
| Year filter (2022 only) | About 1.5M accidents nationally; the "2023 only includes January to March" note appears when 2023 is included |
| Time of day (Night only) | 1,346,698 accidents, matching the Spark output |
| Weather (Snow/Ice only) | Hotspots shift to mountain areas |
| Empty selections | Clearing all weather or time options shows "Select at least one..."; a narrow selection with no data shows "No accidents match these filters" |
| Cell popups | Show cell, accidents, average severity, rank, and status for the current filters |
| Clusters view | Distinct cluster colors with a matching legend; popups show the cluster and statistics; cluster profiles appear below the map |
| Switching views | Filters are greyed out in Clusters view and keep their values when switching back; switching works even while the "Select at least one" message is showing |

## 3. Problems found and fixed during testing

| Problem | How it was found | Fix |
|---|---|---|
| Incomplete upload to HDFS | The cluster run read 7,497,696 rows instead of 7,728,394 (230,698 missing), even though the local copy was complete | Re-uploaded the CSV; added a `wc -l` check (should print 7,728,395) to the run instructions |
| Duplicate removal was not repeatable | Review: `dropDuplicates` keeps an arbitrary copy, which could change between runs | Duplicates are now removed with a window that always keeps the record with the lowest ID |
| `3_grid.py` ignored its 4th argument | PR review of `run_all.py`: the grid cells table always went to `/grid_cells.parquet`, which fails when run locally | The output path is now read from the 4th argument |
| Filters reset when switching views | Headless app test: switching to Clusters and back cleared all filter selections, because Streamlit forgets hidden widgets | Filters stay visible but disabled in Clusters view, which keeps their values |
| App crashed with single-year data | Automated test: a year slider can't have the same start and end year | With one year, the app shows which year the export covers instead of a slider |

## 4. Spark performance at different dataset sizes

The benchmark (`benchmark.py`) times the four main pipeline steps (clean, grid, cell statistics, filter data) on random 25%, 50%, and 100% samples of the raw CSV, using the same cluster for every size. It also measures the fixed startup time of an empty Spark job, which every step pays before doing any work. To rerun it:

```bash
python3 benchmark.py --master spark://<your master node name>:<your port number>
```

When finished, remove its HDFS data with `hdfs dfs -rm -r -skipTrash /bench`.

### Results

Spark master: `spark://o-keeffe.cs.colostate.edu:30196`, executor cores: all available, runs per size: 1, job startup time: 5.4 s per step.

| Step | 25% | 50% | 100% |
|---|---|---|---|
| Clean | 43.6 s | 54.5 s | 90.5 s |
| Grid | 28.4 s | 32.4 s | 46.2 s |
| Cell stats | 17.3 s | 17.4 s | 21.1 s |
| Filter data | 15.8 s | 15.8 s | 19.4 s |
| **Total** | **105.2 s** | **120.1 s** | **177.1 s** |
| Total minus startup | 83.5 s | 98.3 s | 155.4 s |
| Raw rows | 1,934,307 | 3,865,714 | 7,728,394 |
| Rows per second (processing) | 23,163 | 39,314 | 49,745 |

### Observations

- **Time grows more slowly than the data.** Quadrupling the data (25% to 100%) increased total time from 105 s to 177 s (about 1.7×), and processing time excluding job startup from 83.5 s to 155.4 s (about 1.9×). Much of each step is fixed cost, such as task scheduling, file metadata, and writing partitioned output, that does not depend on data size.
- **Throughput improves with size.** Spark processed about 23,000 rows per second at 25% and about 50,000 at 100%, as fixed costs are spread over more data.
- **Cleaning is the main bottleneck.** It is the slowest step at every size (51% of total time at 100%) and the one that grows most with the data (43.6 s to 90.5 s). It parses the 2.8 GB CSV, reads it a second time to infer column types, sorts records to remove duplicates, calculates state/month medians, and writes partitioned Parquet output.
- **Steps that read Parquet scale well.** Cell statistics and filter data took 16–17 s at 25% and 19–21 s at 100%, even with 7.2 million rows at full size, because Parquet lets them read only the columns they need and they aggregate the data down to 33,668 cells or 733,000 rows. This supports converting the data to Parquet after cleaning.
- **Possible improvement:** giving the CSV reader an explicit schema would skip the extra pass `inferSchema` makes over the file and shorten the cleaning step.
- **Limitations:** each size was run once, and the cluster's lab machines may be shared, so small differences between runs (such as 25% and 50% for cell statistics) are within normal variation.

### Application performance

| Action | Time |
|---|---|
| First page load (data loading) | about 2.5 s |
| Drawing the nationwide map (33,668 cells) | about 4–5 s after the page loads |
| Changing filters (state or city level) | fast; repeated selections are instant because results are cached |

**Main bottleneck:** drawing every grid cell on the nationwide map. The filters themselves are quick because they work on the pre-aggregated table, not individual accidents; the slow part is sending and drawing tens of thousands of cell shapes in the browser. A possible future improvement is drawing only hotspot cells in the nationwide view.