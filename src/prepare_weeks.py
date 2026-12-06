"""Cache one .npz per experiment week: session rates, observed outcomes, and last week's outcomes (CUPED covariate)."""
import json
import numpy as np, pandas as pd
from config import PROC, INTERIM, CAL_START, CAL_END, TEST_START, TEST_END
import inputs

DST = [pd.Timestamp("2025-11-02"), pd.Timestamp("2026-03-08")]


def week_lists():
    def full(s, e):
        out = []
        for m in inputs.mondays(s, e):
            if any(m - pd.Timedelta(days=1) <= d < m + pd.Timedelta(days=7) for d in DST):
                continue  # clock-change weeks have a missing or doubled hour in local-time records
            out.append(m.strftime("%Y-%m-%d"))
        return out
    return full(CAL_START, CAL_END), full(TEST_START, TEST_END)


def grid(d, t0, nb, idx, col):
    a = np.zeros((nb, len(idx)))
    d = d[(d.bin >= t0) & (d.bin < t0 + pd.Timedelta(minutes=15 * nb)) & d.zone.isin(idx.index)]
    a[((d.bin - t0) / pd.Timedelta(minutes=15)).astype(int).to_numpy(), idx[d.zone].to_numpy()] = d[col].to_numpy()
    return a


def main():
    z, *_ = inputs.zones()
    idx = pd.Series(np.arange(len(z)), index=z.zone)
    data = inputs.zone15(pd.Timestamp("2025-09-01"), pd.Timestamp("2026-10-01"))
    wx = pd.read_parquet(PROC / "weather_hourly.parquet").set_index("hour")
    cal, test = week_lists()
    for wk in cal + test:
        m = pd.Timestamp(wk)
        lam, obs = inputs.week(z, m, data=data)
        prev = m - pd.Timedelta(days=7)
        hours = pd.date_range(m, periods=168, freq="h")
        np.savez_compressed(INTERIM / f"week_{wk}.npz", lam=lam, speed=obs["speed"], trips=obs["trips"], fare=grid(data, m, 672, idx, "fare"),
                            x1_trips=grid(data, prev, 672, idx, "n"), x1_fare=grid(data, prev, 672, idx, "fare"),
                            x_trips=np.mean([grid(data, m - pd.Timedelta(days=7 * k), 672, idx, "n") for k in range(1, 5)], 0),
                            x_fare=np.mean([grid(data, m - pd.Timedelta(days=7 * k), 672, idx, "fare") for k in range(1, 5)], 0),
                            eta_hour=obs["eta_hour"], trips_hour=obs["trips_hour"], eta_zh=obs["eta_zh"], n_zh=obs["n_zh"],
                            precip=wx.reindex(hours).precip_mm.fillna(0).to_numpy(), temp=wx.reindex(hours).temp_c.to_numpy())
    (PROC / "weeks.json").write_text(json.dumps(dict(calibration=cal, test=test), indent=1))
    print(f"weeks: {len(cal)} calibration, {len(test)} held-out")


if __name__ == "__main__":
    main()
