"""Calibrate the fleet (drivers online by hour of week) and the fixed pickup overhead. Calibration weeks only.

Idle drivers are not in the data, so two observed targets pin them down:
  1. hourly mean pickup ETA (request to on-scene) from TLC records;
  2. TLC's applied time utilization rate: drivers carry passengers 53.3% of logged-in time
     (rule 59D-22(b), from May 2023 to April 2024 data).
Inner loop: for a given overhead, rescale idle drivers each hour by ((sim ETA - overhead) / (obs ETA - overhead))^2,
since the nearest-driver distance scales with 1/sqrt(idle). Outer loop: pick the overhead that gives 53.3% utilization.
"""
import json
from multiprocessing import Pool
import numpy as np
from config import PROC, INTERIM
from market import Market

TLC_UTIL = 0.533
N_ITER = 10
_M = None


def _init(params, supply):
    global _M
    _M = Market(params, supply=supply)


def _run(args):
    wk, seed = args
    w = np.load(INTERIM / f"week_{wk}.npz")
    o = _M.run(w["lam"], w["speed"], seed=seed)
    return (o["eta_sum"].sum(1), o["eta_n"].sum(1), o["idle_hr"], o["busy_hr"], o["trip_hr"], w["eta_hour"], w["trips_hour"],
            o["lost"].sum())


def fit_fleet(weeks, params, supply0=None, verbose=True, tag=""):
    m = Market(params, supply=np.full(168, 1.0))
    a = m.prm["overhead_min"]
    supply = supply0
    if supply is None:
        w = np.load(INTERIM / f"week_{weeks[0]}.npz")
        supply = np.maximum(2000, w["trips_hour"] / 60.0 * 30.0)
    for it in range(N_ITER + 1):
        with Pool(7, initializer=_init, initargs=(params, supply)) as p:
            res = p.map(_run, [(wk, 100 + it) for wk in weeks])
        es, en, idle, busy, trip, eo, no, lost = [np.stack(x) for x in zip(*res)]
        sim_eta = es.sum(0) / np.maximum(en.sum(0), 1)
        obs_eta = (eo * no).sum(0) / no.sum(0)
        idle_m, busy_m = idle.mean(0), busy.mean(0)
        util = trip.sum() / (60.0 * (idle.sum() + busy.sum()))
        err = sim_eta - obs_eta
        stats = dict(it=it, overhead=a, mae_min=float(np.abs(err).mean()), bias_min=float(err.mean()),
                     trips_ratio=float(en.sum() / no.sum()), lost_share=float(lost.sum() / en.sum()), util=float(util),
                     fleet_mean=float(supply.mean()))
        if verbose:
            print(f"  [{tag} a={a:.2f}] iter {it}: ETA MAE {stats['mae_min']:.3f}, bias {stats['bias_min']:+.3f}, "
                  f"sim/obs trips {stats['trips_ratio']:.4f}, lost {stats['lost_share']:.4f}, util {util:.3f}, fleet {supply.mean():.0f}", flush=True)
        if it == N_ITER:
            break
        ratio = np.clip((sim_eta - a) / np.maximum(obs_eta - a, 0.25), 0.5, 2.0) ** 2
        supply = 0.3 * supply + 0.7 * (busy_m + idle_m * ratio)
    return supply, dict(stats, sim_eta=sim_eta.tolist(), obs_eta=obs_eta.tolist(), idle=idle_m.tolist(), busy=busy_m.tolist())


def calibrate(weeks, params=None, tag="base"):
    params = dict(params or {})
    grid, sup = [], None
    for a in (1.5, 2.25, 3.0):
        sup, st = fit_fleet(weeks, dict(params, overhead_min=a), sup, tag=tag)
        grid.append((a, st["util"]))
    au = np.array(grid)
    order = np.argsort(au[:, 1])
    a_star = float(np.interp(TLC_UTIL, au[order, 1], au[order, 0]))
    sup, st = fit_fleet(weeks, dict(params, overhead_min=a_star), sup, tag=tag)
    return dict(supply=sup.tolist(), overhead_min=a_star, grid=grid, final=st, weeks=weeks, tlc_util_target=TLC_UTIL)


def main():
    weeks = json.loads((PROC / "weeks.json").read_text())["calibration"][::3]
    out = calibrate(weeks)
    (PROC / "supply_how.json").write_text(json.dumps(out, indent=1))
    print("overhead", out["overhead_min"], {k: v for k, v in out["final"].items() if not isinstance(v, list)})


if __name__ == "__main__":
    main()
