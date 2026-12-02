"""
Spark performance test: time the pipeline on 25%, 50%, and 100% of the accident dataset.

For each dataset size this runs the main pipeline steps with spark-submit, one after another, and records
how long each one takes:

    2_clean_data.py  ->  3_grid.py  ->  4_cell_stats.py  ->  7_filter_data.py

The 25% and 50% inputs are random samples of the raw CSV made by pipeline/8_sample_data.py (same seed every
time). Every spark-submit also pays a fixed startup cost (starting the driver and executors), so the script
first times an empty Spark job and reports it separately; "processing time" = step time minus that startup.

Run with plain Python from the project root (the Spark jobs themselves run on the cluster):

    python3 benchmark.py --master spark://<your master node name>:<your port number>

Options:
    --raw PATH        raw CSV in HDFS (default /US_Accidents_March23.csv)
    --base PATH       HDFS folder for samples and benchmark outputs (default /bench)
    --fractions ...   dataset sizes to test (default 0.25 0.5 1.0)
    --runs N          repeat each size N times and report the median (default 1)
    --cores N         cap the total executor cores, so every size uses the same resources
    --skip-sampling   reuse samples from an earlier run

Outputs:
    output/benchmark_times.csv   every timed run
    output/benchmark_summary.md  a table ready to paste into TESTING.md or the report

The benchmark writes its outputs under --base in HDFS. Remove them afterwards with:
    hdfs dfs -rm -r -skipTrash /bench
"""
import argparse
import csv
import os
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
PIPELINE = os.path.join(ROOT, "pipeline")
OUT_DIR = os.path.join(ROOT, "output")

STEPS = [
    ("Clean", "2_clean_data.py"),
    ("Grid", "3_grid.py"),
    ("Cell stats", "4_cell_stats.py"),
    ("Filter data", "7_filter_data.py"),
]

EMPTY_JOB = """
from pyspark.sql import SparkSession
spark = SparkSession.builder.appName("AccidentHotspots-StartupTime").getOrCreate()
spark.range(1).count()
spark.stop()
"""


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--master", default=os.environ.get("CS435_MASTER"),
                   help="Spark master URL (or set CS435_MASTER)")
    p.add_argument("--raw", default="/US_Accidents_March23.csv")
    p.add_argument("--base", default="/bench")
    p.add_argument("--fractions", nargs="+", type=float, default=[0.25, 0.5, 1.0])
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--cores", type=int, default=None)
    p.add_argument("--skip-sampling", action="store_true")
    args = p.parse_args()
    if not args.master:
        p.error("give the Spark master with --master or set CS435_MASTER")
    return args


def spark_submit(args, script, *script_args):
    """Run one Spark job; return (seconds, output text). Stops the benchmark if the job fails."""
    cmd = ["spark-submit", "--master", args.master]
    if args.cores:
        cmd += ["--total-executor-cores", str(args.cores)]
    cmd += [script, *script_args]

    start = time.perf_counter()
    result = subprocess.run(cmd, capture_output=True, text=True)
    seconds = time.perf_counter() - start

    if result.returncode != 0:
        print(result.stdout[-3000:])
        print(result.stderr[-3000:], file=sys.stderr)
        sys.exit(f"\n{os.path.basename(script)} failed (exit code {result.returncode}). "
                 "Fix the error above and rerun.")
    return seconds, result.stdout


def size_label(fraction):
    return f"{round(fraction * 100)}%"


def main():
    args = parse_args()
    base = args.base.rstrip("/")
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"Master: {args.master}   Cores: {args.cores or 'all available'}   Runs per size: {args.runs}\n")

    # Fixed startup cost of a Spark job, measured with a job that does no real work
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(EMPTY_JOB)
        empty_job = f.name
    # The first launch is slower (cold start), so it is discarded; the fastest of
    # the next three is used as the fixed cost every step pays before doing work
    spark_submit(args, empty_job)
    startups = [spark_submit(args, empty_job)[0] for _ in range(3)]
    os.unlink(empty_job)
    startup = min(startups)
    print(f"Spark job startup time (empty job): {startup:.1f} s "
          f"(runs: {', '.join(f'{t:.1f}' for t in startups)})\n")

    # Inputs for each size, and their row counts
    sampler_fractions = [str(f) for f in args.fractions if not (args.skip_sampling and f < 1.0)]
    rows = {}
    if sampler_fractions:
        print("Preparing inputs (not timed)...")
        _, out = spark_submit(args, os.path.join(PIPELINE, "8_sample_data.py"),
                              args.raw, base, *sampler_fractions)
        for line in out.splitlines():
            if line.startswith("ROWS "):
                _, label, n = line.split()
                rows[label] = int(n)

    # Time the pipeline for each size
    records = []
    for fraction in args.fractions:
        label = f"sample_{round(fraction * 100)}"
        raw_input = args.raw if fraction >= 1.0 else f"{base}/{label}/raw.csv"
        out = f"{base}/{label}"
        step_args = {
            "2_clean_data.py": [raw_input, f"{out}/accidents_clean.parquet"],
            "3_grid.py": [f"{out}/accidents_clean.parquet", f"{out}/accidents_grid.parquet",
                          "0.1", f"{out}/grid_cells.parquet"],
            "4_cell_stats.py": [f"{out}/accidents_grid.parquet", f"{out}/cell_stats.parquet",
                                "all", f"{out}/hotspots.parquet"],
            "7_filter_data.py": [f"{out}/accidents_grid.parquet", f"{out}/filter_cube.parquet",
                                 f"{out}/cell_areas.parquet"],
        }

        for run in range(1, args.runs + 1):
            print(f"=== {size_label(fraction)} of the data, run {run}/{args.runs} ===")
            for step_name, script in STEPS:
                seconds, _ = spark_submit(args, os.path.join(PIPELINE, script), *step_args[script])
                print(f"  {step_name:<12} {seconds:7.1f} s")
                records.append({
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                    "size": size_label(fraction), "fraction": fraction,
                    "raw_rows": rows.get(label, ""), "run": run, "step": step_name,
                    "seconds": round(seconds, 2),
                    "processing_seconds": round(max(seconds - startup, 0), 2),
                    "startup_seconds": round(startup, 2),
                    "master": args.master, "cores": args.cores or "all",
                })
            print()

    # Save every run, and a summary table using the median of the runs
    with open(os.path.join(OUT_DIR, "benchmark_times.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        writer.writeheader()
        writer.writerows(records)

    sizes = [size_label(f) for f in args.fractions]

    def median_time(size, step, key="seconds"):
        return statistics.median(r[key] for r in records if r["size"] == size and r["step"] == step)

    lines = [
        f"Spark master: `{args.master}`, executor cores: {args.cores or 'all available'}, "
        f"runs per size: {args.runs} (median shown), job startup time: {startup:.1f} s per step.",
        "",
        "| Step | " + " | ".join(sizes) + " |",
        "|---|" + "---|" * len(sizes),
    ]
    for step_name, _ in STEPS:
        lines.append(f"| {step_name} | " + " | ".join(f"{median_time(s, step_name):.1f} s" for s in sizes) + " |")
    totals = {s: sum(median_time(s, n) for n, _ in STEPS) for s in sizes}
    processing = {s: sum(median_time(s, n, "processing_seconds") for n, _ in STEPS) for s in sizes}
    lines.append("| **Total** | " + " | ".join(f"**{totals[s]:.1f} s**" for s in sizes) + " |")
    lines.append("| Total minus startup | " + " | ".join(
        f"{processing[s]:.1f} s" if processing[s] > 0 else "under startup time" for s in sizes) + " |")
    row_counts = [rows.get(f"sample_{round(f * 100)}") for f in args.fractions]
    if all(row_counts):
        lines.append("| Raw rows | " + " | ".join(f"{n:,}" for n in row_counts) + " |")
        lines.append("| Rows per second (processing) | " + " | ".join(
            f"{n / processing[s]:,.0f}" if processing[s] > 1 else "n/a"
            for n, s in zip(row_counts, sizes)) + " |")

    summary = "\n".join(lines)
    with open(os.path.join(OUT_DIR, "benchmark_summary.md"), "w") as f:
        f.write(summary + "\n")

    print(summary)
    print(f"\nSaved: output/benchmark_times.csv, output/benchmark_summary.md")
    print(f"Clean up the benchmark data in HDFS when done: hdfs dfs -rm -r -skipTrash {base}")


if __name__ == "__main__":
    main()
