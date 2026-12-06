"""Reproduce every number: data -> audit -> calibration -> validation -> experiments -> figures -> site data.

    python run_all.py            # everything (about 1.5 hours on an M3; TLC downloads are ~6.6 GB in total, one month at a time)
    python run_all.py --from 7   # resume from a step
"""
import subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable
STEPS = [
    ("zones", ["src/data_zones.py"]),
    ("weather", ["src/data_weather.py"]),
    ("tlc", ["src/data_tlc.py"]),
    ("audit", ["src/validate_data.py"]),
    ("weeks", ["src/prepare_weeks.py"]),
    ("clusters", ["src/clusters.py"]),
    ("calibrate", ["src/calibrate.py"]),
    ("validate_sim", ["src/validate_sim.py"]),
    ("experiments", ["src/run_experiments.py"]),
    ("diagnostics", ["src/carryover.py"]),
    ("sensitivity", ["src/sensitivity.py"]),
    ("analysis", ["src/analysis.py"]),
    ("sensitivity_summary", ["src/analysis.py", "sensitivity"]),
    ("figures", ["src/figures.py"]),
    ("site", ["src/export_site.py"]),
]

if __name__ == "__main__":
    start = int(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 1
    if start <= 7:
        (ROOT / "data/processed/structural.pkl").unlink(missing_ok=True)
    for i, (name, cmd) in enumerate(STEPS, 1):
        if i < start:
            continue
        t = time.time()
        print(f"[{i:02d}] {name}", flush=True)
        subprocess.run([PY, str(ROOT / cmd[0])] + cmd[1:], cwd=ROOT / "src", check=True)
        print(f"     done in {time.time() - t:.0f}s", flush=True)
