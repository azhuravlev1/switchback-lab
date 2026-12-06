"""Build simulator inputs from the processed TLC aggregates.

Structural inputs (OD matrix, trip times, fares, speeds, fleet target) come from calibration months only.
Weekly demand (session rates) comes from the week being simulated.
"""
import glob, json
import numpy as np, pandas as pd
from config import PROC, CAL_START, CAL_END
from sim import PARAMS

TLC = PROC / "tlc"
K_NBR = 12
WARM = 360  # warm-up minutes before Monday 00:00 (Sunday 18:00 onward)


def zones():
    z = pd.read_parquet(PROC / "zones.parquet")
    z = z[z.zone.between(2, 263)].reset_index(drop=True)  # drop EWR (Newark airport, outside NYC)
    xy = z[["x_mi", "y_mi"]].to_numpy()
    D = np.sqrt(((xy[:, None] - xy[None]) ** 2).sum(-1))
    np.fill_diagonal(D, np.inf)
    nbr = np.argsort(D, 1)[:, :K_NBR].astype(np.int64)
    nbr_d = np.take_along_axis(D, nbr, 1)
    np.fill_diagonal(D, 0.0)
    return z, D, nbr, nbr_d


def zone15(start, end):
    files = sorted(glob.glob(str(TLC / "zone15_*.parquet")))
    d = pd.concat([pd.read_parquet(f) for f in files])
    return d[(d.bin >= start) & (d.bin < end)]


def structural(z, D):
    """OD destination CDFs, mean trip minutes and fares by (weekend*24+hour, o, d) from calibration months."""
    Z = len(z)
    idx = pd.Series(np.arange(Z + 1), index=list(z.zone) + [265])   # 265 = outside NYC, destination only
    months = pd.period_range(CAL_START, pd.Timestamp(CAL_END) - pd.Timedelta(days=1), freq="M").strftime("%Y-%m")
    od = pd.concat([pd.read_parquet(TLC / f"od_{m}.parquet") for m in months])
    od = od[od.o.isin(z.zone) & od.d.isin(idx.index)]
    od = od.groupby(["weekend", "hour", "o", "d"], as_index=False)[["n", "tt", "ltt", "ltt2", "fare", "miles"]].sum()
    ht = (od.weekend * 24 + od.hour).to_numpy()
    o, d = idx[od.o].to_numpy(), idx[od.d].to_numpy()
    n = np.zeros((48, Z, Z + 1)); tt = np.zeros((48, Z, Z + 1)); fare = np.zeros((48, Z, Z + 1))
    np.add.at(n, (ht, o, d), od.n.to_numpy()); np.add.at(tt, (ht, o, d), od.tt.to_numpy()); np.add.at(fare, (ht, o, d), od.fare.to_numpy())
    # pooled within-cell sd of log trip time
    cell = od[od.n >= 5]
    wvar = (cell.ltt2 - cell.ltt ** 2 / cell.n).sum() / (cell.n - 1).sum()
    sigma_tt = float(np.sqrt(wvar))
    # smoothing: shrink each (hour type, origin) row toward the origin's all-hours destination mix
    n_all = n.sum(0, keepdims=True)
    prior = n_all / np.maximum(n_all.sum(2, keepdims=True), 1)
    alpha = 20.0
    prob = (n + alpha * prior) / (n.sum(2, keepdims=True) + alpha)
    rows_empty = prob.sum(2) == 0
    prob[rows_empty] = 1.0 / (Z + 1)
    cdf = np.cumsum(prob, 2); cdf /= cdf[..., -1:]
    # mean trip minutes: cell mean if n>=3, else all-hours OD mean, else distance model
    tt_all, n_od = tt.sum(0), n.sum(0)
    D = np.concatenate([D, np.full((Z, 1), np.nan)], 1)
    good = (n_od >= 3) & np.isfinite(D)
    tmin_cells = n >= 3
    X = D[good]; Y = (tt_all[good] / n_od[good]) / 60.0
    b = np.polyfit(X, Y, 1)
    out_mean = tt_all[:, Z].sum() / n_od[:, Z].sum() / 60.0
    Dm = np.where(np.isfinite(D), D, 0.0)
    fallback = np.where(n_od >= 3, tt_all / np.maximum(n_od, 1) / 60.0, b[1] + b[0] * Dm)
    fallback[:, Z] = np.where(n_od[:, Z] >= 3, fallback[:, Z], out_mean)
    tt_min = np.where(tmin_cells, tt / np.maximum(n, 1) / 60.0, fallback[None])
    f_all = fare.sum(0)
    bf = np.polyfit(X, f_all[good] / n_od[good], 1)
    f_fb = np.where(n_od >= 3, f_all / np.maximum(n_od, 1), bf[1] + bf[0] * Dm)
    f_fb[:, Z] = np.where(n_od[:, Z] >= 3, f_fb[:, Z], f_all[:, Z].sum() / n_od[:, Z].sum())
    fare_m = np.where(tmin_cells, fare / np.maximum(n, 1), f_fb[None])
    info = dict(sigma_tt=sigma_tt, outside_share=float(n[..., Z].sum() / n.sum()), od_rows=len(od), trips=int(od.n.sum()), tt_dist_fit=b.tolist(), fare_dist_fit=bf.tolist())
    return cdf.astype(np.float64), tt_min.astype(np.float32), fare_m.astype(np.float32), info


def speed_how(start=CAL_START, end=CAL_END):
    d = zone15(start, end)
    d = d.assign(how=d.bin.dt.dayofweek * 24 + d.bin.dt.hour)
    g = d.groupby("how")[["miles", "trip_s"]].sum()
    return (g.miles / (g.trip_s / 3600)).reindex(range(168)).to_numpy()


def p_conv(eta, prm=PARAMS):
    return np.minimum(1.0, prm["p_ref"] * np.exp(-prm["beta_eta"] * (eta - prm["eta_ref"])))


def week(z, monday, prm=PARAMS, data=None):
    """Session rates lam[t15, z] for Sunday 18:00 (warm-up) to the next Monday 00:00, plus observed outcomes.

    lam = observed trips / 15 / p_conv(observed zone-hour ETA): demand intent is completed trips scaled up by the
    conversion lost to the ETA riders actually saw. Returns lam, obs_trips[t15, z] (experiment week only), obs_eta_hour[h].
    """
    monday = pd.Timestamp(monday)
    t0, t1 = monday - pd.Timedelta(minutes=WARM), monday + pd.Timedelta(days=7)
    d = zone15(t0, t1) if data is None else data[(data.bin >= t0) & (data.bin < t1)]
    Z = len(z)
    idx = pd.Series(np.arange(Z), index=z.zone)
    d = d[d.zone.isin(idx.index)]
    nb = int((t1 - t0) / pd.Timedelta(minutes=15))
    bi = ((d.bin - t0) / pd.Timedelta(minutes=15)).astype(int).to_numpy()
    zi = idx[d.zone].to_numpy()
    n = np.zeros((nb, Z)); ne = np.zeros((nb, Z)); eta = np.zeros((nb, Z))
    n[bi, zi] = d.n.to_numpy(); ne[bi, zi] = d.n_eta.to_numpy(); eta[bi, zi] = d.eta_s.fillna(0).to_numpy() / 60.0
    # zone-hour ETA (pool 4 bins, trusted-ETA rows only) for the conversion inversion
    nh, eh = ne.reshape(-1, 4, Z).sum(1), eta.reshape(-1, 4, Z).sum(1)
    city_eta = eh.sum(1) / np.maximum(nh.sum(1), 1)
    eta_zh = np.where(nh >= 4, eh / np.maximum(nh, 1), city_eta[:, None])
    lam = n / 15.0 / p_conv(np.repeat(eta_zh, 4, 0), prm)
    mi, ts = np.zeros((nb, Z)), np.zeros((nb, Z))
    mi[bi, zi] = d.miles.to_numpy(); ts[bi, zi] = d.trip_s.to_numpy()
    speed = mi.reshape(-1, 4, Z).sum((1, 2)) / (ts.reshape(-1, 4, Z).sum((1, 2)) / 3600.0)
    w = WARM // 15
    obs = dict(speed=speed, trips=n[w:], eta_hour=city_eta[WARM // 60:], trips_hour=n[w:].reshape(-1, 4, Z).sum(1).sum(1), eta_zh=eta_zh[WARM // 60:], n_zh=nh[WARM // 60:])
    return lam, obs


def mondays(start, end):
    s = pd.Timestamp(start)
    s = s + pd.Timedelta(days=(7 - s.dayofweek) % 7)
    out = []
    while s + pd.Timedelta(days=7) <= pd.Timestamp(end):
        out.append(s)
        s += pd.Timedelta(days=7)
    return out
