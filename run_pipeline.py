"""Run every step in order:  python run_pipeline.py
Use --keep-raw to keep the files already in data/raw instead of creating new sample data."""
import os
import subprocess
import sys
from pathlib import Path
from src import export_dashboard, generate_data, load, normalize

DBT = str(Path(__file__).resolve().parent / "dbt")


def run_dbt():
    # A separate process, so dbt closes the DuckDB file before the next step opens it
    cmd = [sys.executable, "-m", "dbt.cli.main", "build", "--project-dir", DBT, "--profiles-dir", DBT]
    done = subprocess.run(cmd, cwd=DBT, capture_output=True, text=True,
                          env={**os.environ, "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"})
    if done.returncode:
        sys.exit(done.stdout + done.stderr + "\ndbt failed (see above). The dashboard was NOT updated.")
    print("  " + next(line for line in done.stdout.splitlines() if "PASS=" in line).split("  ")[-1])


if __name__ == "__main__":
    steps = [("Create sample data", generate_data.main), ("Convert to FOCUS 1.0", normalize.main),
             ("Load into DuckDB", load.main), ("Build and test dbt models", run_dbt),
             ("Export for dashboard", export_dashboard.main)]
    if "--keep-raw" in sys.argv:
        steps = steps[1:]
    for i, (title, fn) in enumerate(steps, 1):
        print(f"\n[{i}/{len(steps)}] {title}")
        fn()
    print("\nDone.")
