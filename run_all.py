"""
Runs the whole pipeline on the Spark cluster, one script after another.
Step numbers match the file numbers (1_..., 2_..., ...).

Before running (once per session):
    start-dfs.sh
    start-master.sh
    start-workers.sh
    hdfs dfs -put US_Accidents_March23.csv /      (first time only)

Then, from the repo root:
    python3 run_all.py              # run every step ("python" or "py" instead of "python3" on Windows)
    python3 run_all.py --from 3     # start at 3_grid.py (skip steps whose output is already in HDFS)
    python3 run_all.py --k 4        # force K-Means to use k = 4 instead of the best Silhouette Score

The Spark master is found automatically from whoever runs this: it reads the "Starting Spark master at"
line that start-master.sh writes to your own Spark log, so it works for every teammate without editing.
If that fails, pass it yourself with --master spark://<host>:<port> or set SPARK_MASTER.

Every script reads and writes HDFS (/US_Accidents_March23.csv, /accidents_clean.parquet, ...).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def find_master():
    """Find this user's running Spark master from their logs or config."""
    env = os.environ
    home = Path.home()

    # 1. The master log: start-master.sh writes "Starting Spark master at spark://host:port"
    log_dirs = [env.get("SPARK_LOG_DIR"),
                env.get("SPARK_CONF_DIR") and str(Path(env["SPARK_CONF_DIR"]) / "logs"),
                env.get("SPARK_HOME") and str(Path(env["SPARK_HOME"]) / "logs"),
                str(home / "sparkConf" / "logs")]
    # Use the master that *started* most recently (by the timestamp on its "Starting" line), not the
    # newest log file: an old master still running keeps writing to its log and would look newest
    logs = set()
    for d in filter(None, log_dirs):
        logs.update(Path(d).glob("*Master*.out*"))
    starts = []
    for log in logs:
        for stamp, url in re.findall(r"^(\d\d/\d\d/\d\d \d\d:\d\d:\d\d).*Starting Spark master at (spark://\S+)",
                                     log.read_text(errors="ignore"), re.MULTILINE):
            starts.append((stamp, url))
    if starts:
        return max(starts)[1]   # yy/MM/dd HH:mm:ss sorts correctly as text

    # 2. spark-env.sh: SPARK_MASTER_HOST / SPARK_MASTER_PORT
    conf_dirs = [env.get("SPARK_CONF_DIR"),
                 env.get("SPARK_HOME") and str(Path(env["SPARK_HOME"]) / "conf")]
    for d in filter(None, conf_dirs):
        f = Path(d) / "spark-env.sh"
        if not f.exists():
            continue
        values = {}
        for line in f.read_text().splitlines():
            line = line.strip().removeprefix("export ").strip()
            for key in ("SPARK_MASTER_HOST", "SPARK_MASTER_PORT"):
                if line.startswith(key + "="):
                    values[key] = line.split("=", 1)[1].strip().strip('"').strip("'")
        host = values.get("SPARK_MASTER_HOST")
        if host and "$" not in host:
            return f"spark://{host}:{values.get('SPARK_MASTER_PORT', '7077')}"
    return None


parser = argparse.ArgumentParser(description="Run the accident hotspot pipeline on the cluster.")
parser.add_argument("--master", default=None, help="Spark master URL, e.g. spark://host:port")
parser.add_argument("--from", dest="start", type=int, default=1, help="step (file number) to start at")
parser.add_argument("--k", type=int, default=None, help="number of clusters for 6_kmeans.py")
args = parser.parse_args()

master = args.master or os.environ.get("SPARK_MASTER") or find_master()
if not master:
    sys.exit("Couldn't find your Spark master. Start it with start-master.sh, or pass it with\n"
             "    --master spark://<master node>:<port>")
if not master.startswith("spark://"):
    sys.exit(f"Master must look like spark://<host>:<port>, got: {master}")

spark_submit = shutil.which("spark-submit")
if spark_submit is None:
    sys.exit("Can't find spark-submit. Make sure Spark's bin folder is on your PATH.")
use_shell = os.name == "nt"   # spark-submit.cmd on Windows needs the shell

# Steps 1-2 read the raw CSV from HDFS, so check it's there before starting
if args.start <= 2 and shutil.which("hdfs"):
    if subprocess.run(["hdfs", "dfs", "-test", "-e", "/US_Accidents_March23.csv"],
                      shell=use_shell).returncode != 0:
        sys.exit("/US_Accidents_March23.csv is not in HDFS. Upload it first:\n"
                 "    hdfs dfs -put US_Accidents_March23.csv /")

# Each script's defaults are its HDFS paths, so no arguments are needed except to force k
kmeans_args = [] if args.k is None else ["/kmeans_features.parquet", "/cell_clusters.parquet",
                                         "2-10", str(args.k)]
STEPS = [
    (1, "Load and check data",     "1_load_check_data.py", []),
    (2, "Clean data",              "2_clean_data.py",      []),
    (3, "Grid cells",              "3_grid.py",            []),
    (4, "Cell stats and hotspots", "4_cell_stats.py",      []),
    (5, "K-Means setup",           "5_kmeans_setup.py",    []),
    (6, "K-Means and Silhouette",  "6_kmeans.py",          kmeans_args),
]

print(f"Running on the cluster at {master}")
for num, name, script, script_args in STEPS:
    if num < args.start:
        print(f"--- {num}. {name} (skipped)")
        continue
    script_path = ROOT / "pipeline" / script
    if not script_path.exists():
        sys.exit(f"Can't find pipeline script: {script_path}")
    print(f"\n=== {num}. {name} ({script}) ===", flush=True)
    cmd = [spark_submit, "--master", master, str(script_path)] + script_args
    if subprocess.run(cmd, cwd=ROOT, shell=use_shell).returncode != 0:
        sys.exit(f"\n{script} failed, stopping. Fix it, then rerun from this step with: --from {num}")

print("\nAll steps finished. Outputs are in HDFS (hdfs dfs -ls /); report CSVs are in output/")