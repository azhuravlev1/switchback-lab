"""Main experiment grid: every design on every calibration and held-out week."""
import json, sys
from config import PROC
from experiments import run_grid, DESIGNS

REPS = 24

if __name__ == "__main__":
    W = json.loads((PROC / "weeks.json").read_text())
    for split in (sys.argv[1:] or ["calibration", "test"]):
        run_grid(W[split], DESIGNS, REPS, tag=f"main_{split}")
