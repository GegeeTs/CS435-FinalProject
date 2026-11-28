# CS435 Final Project

Analyze historical US accident activity using Apache Spark, geographic grid cells, hotspot rankings, and K-Means clustering.

The current Streamlit application displays grid-based accident statistics and hotspot classifications.

## Run the hotspot map

The map reads exported Spark results. Once those exports are available on the machine running the app, it does not require the full accident CSV or a running Spark cluster.

### 1. Install dependencies

On the department machine, from the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For subsequent sessions, activate the existing environment:

```bash
source .venv/bin/activate
```

### 2. Provide the exported datasets

The generated Parquet datasets are **not included in this repository**. Generate them using the Spark pipeline or obtain matching exports from a teammate.

The hotspot map requires:

- `grid_cells.parquet/` — cell boundaries and grid size.
- `cell_stats.parquet/` — accident counts, average severity, rankings, and hotspot flags.

Both datasets must come from a compatible grid and analysis run. Each Spark Parquet dataset is a directory containing part files; preserve the complete directory.

Choose **one** of the following setups.

#### Option A: Use an existing export folder

To search your home directory for exported grid boundaries:

```bash
find "$HOME" -type d -name "grid_cells.parquet" -print -prune 2>/dev/null
```

Use the **parent folder** of a matching result. For example, if the result ends in:

```text
run-results/exports/grid_cells.parquet
```

the export folder is `run-results/exports`.

Configure the app using that folder’s full path:

```bash
export CS435_EXPORT_DIR="/absolute/path/to/exports"
```

Confirm that both datasets are present:

```bash
ls -ld "$CS435_EXPORT_DIR/grid_cells.parquet" \
       "$CS435_EXPORT_DIR/cell_stats.parquet"
```

Both paths should exist and belong to a compatible grid and analysis run. No copying into the repository is required.

This search checks your home directory’s filesystem, **not HDFS**. If no matching exports are found, confirm where the results were saved, export them from HDFS, or obtain them from a teammate.

Set `CS435_EXPORT_DIR` in the same terminal where you launch Streamlit. Restart the app after changing it.

#### Option B: Use the default project folder

Alternatively, place both complete Parquet directories inside `data/hotspots/`:

```text
data/
└── hotspots/
    ├── grid_cells.parquet/
    └── cell_stats.parquet/
```

This diagram shows the optional default layout. Cloning the repository does not create these datasets.

The app uses this location when `CS435_EXPORT_DIR` is unset. If you previously configured an external folder, unset it before launching:

```bash
unset CS435_EXPORT_DIR
```

### 3. Start the app

From the project folder, with the virtual environment activated:

```bash
python -m streamlit run app/main.py \
  --server.address 127.0.0.1 \
  --server.port 8501 \
  --server.headless true
```

When using VS Code Remote SSH:

1. Open the **Ports** panel.
2. Forward port `8501` if it is not already forwarded.
3. Open the displayed **Local Address** in your browser.

Keep the terminal running while using the app. Press `Ctrl+C` in that terminal to stop it.

## Map behavior

- **Red cells:** hotspots, approximately the top 10% of non-empty cells by accident count. Ties at the cutoff are included.
- **Gray cells:** other cells with recorded accidents.
- **Hover:** view the cell ID, accident count, and hotspot status.
- **Click:** inspect accident count, average severity, count rank, and hotspot status.
- **Zoom and pan:** explore different geographic areas.

Colors describe recorded accident activity, not traffic-adjusted risk. Unshaded areas are not represented by cells in the selected export.

The map uses the boundaries stored in the exported dataset. The grid-generation script currently defaults to `0.1°` latitude–longitude cells.

## Generate new results

The processing scripts run on the department Spark/HDFS cluster. Their docstrings describe input paths, output paths, and arguments.

The pipeline includes:

- `pipeline/1_load_check_data.py` — explore the raw dataset.
- `pipeline/2_clean_data.py` — clean records and generate time/weather features.
- `pipeline/3_grid.py` — assign geographic cells and export cell boundaries.
- `pipeline/4_cell_stats.py` — calculate cell statistics and hotspot rankings.
- `pipeline/5_kmeans_setup.py` — prepare and standardize clustering features.
- `pipeline/6_kmeans.py` — fit and evaluate K-Means models.
- `pipeline/6_precision_at_k.py` — evaluate historical hotspot predictions.

`run_all.py` runs the main processing sequence through K-Means. Precision@K evaluation is run separately.

The full `US_Accidents_March23.csv` dataset is needed when regenerating cleaned data. It is not included in GitHub. Keep the local raw CSV under data/. Generated exports may be stored under the ignored data/ folder or in an external run folder. Do not commit large datasets.

If results are stored in HDFS, export the required Parquet directories to the machine’s filesystem before using them with the map.

The included `data/sample_accidents.csv` is retained for the original sample-map functions. The hotspot map uses the generated Parquet datasets instead.

### Generate the hotspot map datasets

These steps generate the two Parquet datasets needed by the hotspot map. K-Means is not required for this step.

Before proceeding:

- Place the full CSV at `data/US_Accidents_March23.csv` on the department machine.
- Use the department’s Spark environment. If the map’s `.venv` is active, run `deactivate` first.
- Ensure your assigned HDFS service, Spark master, and workers are running. Reuse existing services when available.
- Run the commands from the project root.

Set your assigned Spark master URL, replacing the host and port:

```bash
export CS435_MASTER="spark://YOUR_MASTER_HOST:YOUR_MASTER_PORT"
```

Confirm that Hadoop points to your intended HDFS service:

```bash
hdfs getconf -confKey fs.defaultFS
hdfs dfs -ls /
```

The filesystem address should begin with `hdfs://`.

Run the following block. It creates a separate run folder, stops if a command fails, and exports both map datasets:

```bash
(
    set -euo pipefail

    test -f data/US_Accidents_March23.csv

    CS435_RUN="hotspots-$(date +%Y%m%d-%H%M%S)"
    CS435_FS="$(hdfs getconf -confKey fs.defaultFS)"
    CS435_HDFS="${CS435_FS%/}/user/$(id -un)/cs435-final/runs/$CS435_RUN"
    CS435_EXPORTS="$HOME/cs435-runs/$CS435_RUN/exports"

    mkdir -p "$CS435_EXPORTS"
    hdfs dfs -mkdir -p "$CS435_HDFS"

    hdfs dfs -put data/US_Accidents_March23.csv \
        "$CS435_HDFS/US_Accidents_March23.csv"

    cs435_submit() {
        spark-submit \
            --master "$CS435_MASTER" \
            --driver-memory 4g \
            --executor-memory 1536m \
            --executor-cores 1 \
            --total-executor-cores 4 \
            "$@"
    }

    cs435_submit pipeline/2_clean_data.py \
        "$CS435_HDFS/US_Accidents_March23.csv" \
        "$CS435_HDFS/accidents_clean.parquet"

    cs435_submit pipeline/3_grid.py \
        "$CS435_HDFS/accidents_clean.parquet" \
        "$CS435_HDFS/accidents_grid.parquet" \
        0.1 \
        "$CS435_HDFS/grid_cells.parquet"

    cs435_submit pipeline/4_cell_stats.py \
        "$CS435_HDFS/accidents_grid.parquet" \
        "$CS435_HDFS/cell_stats.parquet" \
        all \
        "$CS435_HDFS/hotspots.parquet"

    hdfs dfs -get "$CS435_HDFS/grid_cells.parquet" \
        "$CS435_EXPORTS/"

    hdfs dfs -get "$CS435_HDFS/cell_stats.parquet" \
        "$CS435_EXPORTS/"

    printf '\nExports saved to: %s\n' "$CS435_EXPORTS"
    printf 'Use this command before starting the map:\n'
    printf 'export CS435_EXPORT_DIR="%s"\n' "$CS435_EXPORTS"
)
```

This example uses `0.1°` cells and aggregates all available input years. It requests up to four executor cores, 1536 MB per executor, and 4 GB of driver memory; use resource settings permitted by your course allocation.

After successful completion:

1. Run the printed `export CS435_EXPORT_DIR=...` command in the terminal used to launch the map.
2. Activate the map environment with `source .venv/bin/activate`.
3. Follow the **Start the app** instructions above.

The exports are saved outside the repository under `~/cs435-runs/`. The generated HDFS datasets remain available at the run-specific paths used by the commands.