"""Held-out check of the calibrated simulator: does it reproduce hourly ETAs and trips on weeks it never saw,
including how ETAs move in rain hours? Baseline (no treatment) runs, one per held-out week."""
import json
from multiprocessing import Pool
import numpy as np, pandas as pd
from config import PROC, INTERIM, REPORTS
from market import Market

_M = None


def _init():
    global _M
    _M = Market()


def _run(wk):
    w = np.load(INTERIM / f"week_{wk}.npz")
    o = _M.run(w["lam"], w["speed"], seed=7)
    zone_sim = o["trips"].sum((0, 2)); zone_obs = w["trips"].sum(0)
    return dict(week=wk, sim_eta=o["eta_sum"].sum(1) / np.maximum(o["eta_n"].sum(1), 1), obs_eta=w["eta_hour"],
                sim_trips=o["trips"].sum((1, 2)).reshape(168, 4).sum(1), obs_trips=w["trips_hour"], precip=w["precip"],
                zone_sim=zone_sim, zone_obs=zone_obs, lost=o["lost"].sum(), util=o["trip_hr"].sum() / (60 * (o["idle_hr"].sum() + o["busy_hr"].sum())))


def summarize(res, label):
    se = np.stack([r["sim_eta"] for r in res]); oe = np.stack([r["obs_eta"] for r in res])
    st = np.stack([r["sim_trips"] for r in res]); ot = np.stack([r["obs_trips"] for r in res])
    pr = np.stack([r["precip"] for r in res])
    zs = np.stack([r["zone_sim"] for r in res]).sum(0); zo = np.stack([r["zone_obs"] for r in res]).sum(0)
    dry = pr < 0.25
    # deviation from the hour-of-week mean of dry hours: isolates demand shocks from the weekly rhythm
    def dev(x):
        base = np.nanmean(np.where(dry, x, np.nan), 0)
        return x - base[None]
    rain = pr >= 1.0
    out = dict(label=label, weeks=len(res),
               eta_mae_min=float(np.abs(se - oe).mean()), eta_bias_min=float((se - oe).mean()),
               eta_corr_hourly=float(np.corrcoef(se.ravel(), oe.ravel())[0, 1]),
               trips_ratio=float(st.sum() / ot.sum()), trips_mape_hourly=float(np.mean(np.abs(st - ot) / ot)),
               zone_trips_corr=float(np.corrcoef(zs, zo)[0, 1]),
               eta_shock_corr=float(np.corrcoef(dev(se).ravel(), dev(oe).ravel())[0, 1]),
               rain_hours=int(rain.sum()),
               rain_eta_uplift_obs=float(dev(oe)[rain].mean()), rain_eta_uplift_sim=float(dev(se)[rain].mean()),
               rain_trips_uplift_obs=float((dev(ot)[rain] / np.nanmean(np.where(dry, ot, np.nan), 0)[np.where(rain)[1]]).mean()),
               lost_share=float(sum(r["lost"] for r in res) / st.sum()), utilization=float(np.mean([r["util"] for r in res])))
    return out, dict(sim_eta=se, obs_eta=oe, sim_trips=st, obs_trips=ot, precip=pr)


def main():
    weeks = json.loads((PROC / "weeks.json").read_text())
    outs = {}
    with Pool(7, initializer=_init) as p:
        for split in ("calibration", "test"):
            res = p.map(_run, weeks[split])
            s, arr = summarize(res, split)
            outs[split] = s
            np.savez_compressed(PROC / f"validation_{split}.npz", weeks=np.array(weeks[split]), **arr)
            print(json.dumps(s, indent=1))
    (REPORTS / "sim_validation.json").write_text(json.dumps(outs, indent=1))


if __name__ == "__main__":
    main()
