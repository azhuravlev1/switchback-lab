"""Sensitivity of the headline numbers to the assumptions that drive interference.

Each variant changes one assumption. Variants that change how riders respond to ETA or how drivers move are
re-calibrated (fleet re-fitted to observed ETAs, overhead fixed) so every variant still matches the data.
Fleet-size variants are deliberately not re-calibrated: they ask what happens in a tighter or looser market.
"""
import json
import numpy as np
from config import PROC
from experiments import run_grid
from calibrate import fit_fleet

DESIGNS = ["ab", "sb30", "sb60", "geo_leiden40"]
REPS = 12
VARIANTS = {
    "base": {},
    "price_elast_-0.25": dict(params=dict(price_elast=-0.25)),
    "price_elast_-1.0": dict(params=dict(price_elast=-1.0)),
    "beta_eta_0.03": dict(params=dict(beta_eta=0.03), recal=True),
    "beta_eta_0.12": dict(params=dict(beta_eta=0.12), recal=True),
    "repo_rate_0.02": dict(params=dict(repo_rate=0.02), recal=True),
    "repo_rate_0.15": dict(params=dict(repo_rate=0.15), recal=True),
    "fleet_x0.85": dict(supply_mult=0.85),
    "fleet_x1.15": dict(supply_mult=1.15),
}


def main():
    W = json.loads((PROC / "weeks.json").read_text())
    cal = json.loads((PROC / "supply_how.json").read_text())
    weeks = W["test"][::4]
    meta = {}
    for name, v in VARIANTS.items():
        params = dict(v.get("params", {}), overhead_min=cal["overhead_min"])
        supply = None
        if v.get("recal"):
            sup, st = fit_fleet(cal["weeks"], params, np.array(cal["supply"]), verbose=False)
            supply = sup.tolist()
            meta[name] = dict(eta_mae=st["mae_min"], util=st["util"], trips_ratio=st["trips_ratio"])
            print(name, meta[name], flush=True)
        run_grid(weeks, DESIGNS, REPS, tag=f"sens_{name}", params=params, supply_mult=v.get("supply_mult", 1.0), supply=supply)
    (PROC / "sensitivity_meta.json").write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
