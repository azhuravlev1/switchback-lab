"""Experiment designs, estimators and the parallel runner.

Every simulated experiment is compared to the global treatment effect (GTE) of the same week:
GTE = trips(everyone treated) / trips(nobody treated) - 1, from paired global runs averaged over seeds.
"""
import json, os, sys, time
from multiprocessing import Pool
import numpy as np, pandas as pd
from config import PROC, INTERIM
from market import Market, balanced, NB, T_EXP
from sim import BIN

WINDOWS = [15, 30, 60, 120, 240, 480, 1440]
BURNS = [0, 15, 30]          # minutes dropped at the start of each window
GEO = ["zone", "leiden40", "leiden15", "leiden5"]
DESIGNS = (["ab"] + [f"sb{L}" for L in WINDOWS] + [f"geo_{g}" for g in GEO] + ["rsb_leiden15_60", "rsb_leiden15_240"])
TRUTH_SEEDS = 4

_M = None
_CL = None


def clusters():
    return json.loads((PROC / "clusters.json").read_text())


def _init(params, supply_mult, supply=None):
    global _M, _CL, _SM
    _M = Market(params, supply=supply)
    _CL = clusters()
    _SM = supply_mult


def design_spec(name, rng, Z):
    """-> mode, assign[n_windows, n_clusters], window minutes, cluster[z]"""
    if name == "ab":
        return 1, np.zeros((1, 1), np.int8), T_EXP, np.zeros(Z, np.int64)
    if name in ("global_c", "global_t"):
        return 0, np.full((1, 1), int(name == "global_t"), np.int8), T_EXP, np.zeros(Z, np.int64)
    if name.startswith("sb"):
        L = int(name[2:]); nw = T_EXP // L
        return 0, balanced(rng, nw)[:, None], L, np.zeros(Z, np.int64)
    if name.startswith("geo_"):
        cl = np.asarray(_CL[name[4:]], np.int64)
        return 0, balanced(rng, cl.max() + 1)[None, :], T_EXP, cl
    if name.startswith("rsb_"):
        _, g, L = name.split("_"); L = int(L)
        cl = np.asarray(_CL[g], np.int64); nw = T_EXP // L
        a = np.stack([balanced(rng, nw) for _ in range(cl.max() + 1)], 1)
        return 0, a, L, cl
    raise ValueError(name)


def cell_sums(y, assign, L, cluster, burn):
    """Sum y[bin, z] into (window, cluster) cells, dropping `burn` minutes at the start of each window."""
    Lb, bb = L // BIN, burn // BIN
    nw, nc = assign.shape
    yz = np.zeros((y.shape[0], nc))
    np.add.at(yz.T, cluster, y.T)
    yw = yz.reshape(nw, Lb, nc)[:, bb:, :].sum(1)
    return yw.ravel(), assign.ravel()


def ratio_est(y, a, x=None):
    """Relative effect mean(y|T)/mean(y|C) - 1, optionally CUPED-adjusted with covariate x. Returns est, se."""
    if x is not None and np.var(x) > 0:
        theta = np.cov(y, x)[0, 1] / np.var(x, ddof=1)
        y = y - theta * (x - x.mean())
    y1, y0 = y[a == 1], y[a == 0]
    if len(y1) < 2 or len(y0) < 2 or y0.mean() <= 0:
        return np.nan, np.nan
    m1, m0 = y1.mean(), y0.mean()
    v1, v0 = y1.var(ddof=1) / len(y1), y0.var(ddof=1) / len(y0)
    est = m1 / m0 - 1
    se = np.sqrt(v1 / m0**2 + m1**2 * v0 / m0**4)
    return est, se


def estimate(out, spec, x_prev):
    """All estimator variants for one simulated experiment.

    x_prev: {name: {"trips": x[bin, z], "fare": x[bin, z]}} real pre-period outcomes (CUPED covariates), or None.
            "cuped" = mean of the previous 4 weeks, "cuped1w" = previous week only.
    Rows: (metric, estimator, burn, est, se).
    """
    mode, assign, L, cl = spec
    rows = []
    for metric in ("trips", "fare"):
        y = out[metric].astype(np.float64)        # [bin, z, arm]
        if mode == 1:
            s = out["sess"].sum(0).astype(np.float64)
            r1, r0 = y[..., 1].sum() / s[1], y[..., 0].sum() / s[0]
            # rider-level two-sample SE (outcome per session treated as independent Poisson)
            se = np.sqrt(r1 / s[1] / r0**2 + r1**2 * (r0 / s[0]) / r0**4)
            rows.append((metric, "dm", 0, r1 / r0 - 1, se))
            continue
        yt = y.sum(2)
        for burn in BURNS:
            if burn >= L or (burn > 0 and L == T_EXP):
                continue
            yc, a = cell_sums(yt, assign, L, cl, burn)
            rows.append((metric, "dm", burn) + ratio_est(yc, a))
            for cname, xs in (x_prev or {}).items():
                xc, _ = cell_sums(xs[metric], assign, L, cl, burn)
                rows.append((metric, cname, burn) + ratio_est(yc, a, xc))
    return rows


def task(args):
    wk, name, rep = args
    w = np.load(INTERIM / f"week_{wk}.npz")
    seed = int(pd.Timestamp(wk).value // 10**9 // 86400) * 10000 + DESIGNS_ALL.index(name) * 1000 + rep
    rng = np.random.default_rng(seed)
    spec = design_spec(name, rng, _M.Z)
    out = _M.run(w["lam"], w["speed"], spec[0], assign=spec[1], win_len=spec[2], cluster=spec[3], seed=seed, supply_mult=_SM)
    if name.startswith("global"):
        eta = float(out["eta_sum"].sum() / out["eta_n"].sum())
        return [dict(week=wk, design=name, rep=rep, metric=m, estimator="total", burn=0, est=float(out[m].sum()), se=np.nan,
                     eta=eta, lost=int(out["lost"].sum())) for m in ("trips", "fare")]
    x_prev = {"cuped": {"trips": w["x_trips"], "fare": w["x_fare"]}, "cuped1w": {"trips": w["x1_trips"], "fare": w["x1_fare"]}}
    return [dict(week=wk, design=name, rep=rep, metric=m, estimator=e, burn=b, est=e_, se=s_)
            for m, e, b, e_, s_ in estimate(out, spec, x_prev)]


DESIGNS_ALL = ["global_c", "global_t"] + DESIGNS


def run_grid(weeks, designs, reps, tag, params=None, supply_mult=1.0, procs=7, supply=None):
    jobs = [(wk, "global_c", s) for wk in weeks for s in range(TRUTH_SEEDS)] + \
           [(wk, "global_t", s) for wk in weeks for s in range(TRUTH_SEEDS)] + \
           [(wk, d, r) for wk in weeks for d in designs for r in range(reps if d != "ab" else max(4, reps // 5))]
    t0 = time.time()
    rows = []
    with Pool(procs, initializer=_init, initargs=(params, supply_mult, supply)) as pool:
        for i, r in enumerate(pool.imap_unordered(task, jobs, chunksize=2)):
            rows += r
            if i % 200 == 0:
                print(f"  {tag}: {i}/{len(jobs)} runs, {time.time() - t0:.0f}s", flush=True)
    df = pd.DataFrame(rows)
    df.to_parquet(PROC / f"results_{tag}.parquet", index=False)
    print(f"{tag}: {len(jobs)} runs in {time.time() - t0:.0f}s")
    return df
