"""Summaries of the experiment grid -> reports/results.json and data for the site.

For each design x estimator x burn-in, against the week's global treatment effect (GTE):
  bias        mean(estimate - GTE), percentage points
  rel_bias    bias / mean GTE
  sd          within-week standard deviation of the estimate (pooled across weeks): the noise one experiment has
  rmse        sqrt(bias^2 + sd^2)
  coverage    share of nominal 95% CIs that contain the week's GTE
The design is chosen on calibration weeks (rule D9 in DECISIONS.md) and re-scored on held-out weeks.
"""
import json
import numpy as np, pandas as pd
from config import PROC, REPORTS


def truth(df):
    g = df[df.estimator == "total"].groupby(["week", "metric", "design"]).est.mean().unstack()
    gte = (g["global_t"] / g["global_c"] - 1).rename("gte").reset_index()
    # Monte Carlo error of the GTE: spread across seeds of the paired ratio
    t = df[df.estimator == "total"].pivot_table(index=["week", "metric", "rep"], columns="design", values="est")
    t["r"] = t["global_t"] / t["global_c"] - 1
    mc = t.groupby(["week", "metric"]).r.agg(lambda x: x.std(ddof=1) / np.sqrt(len(x))).rename("gte_mc_se").reset_index()
    base = df[(df.estimator == "total") & (df.design == "global_c")].groupby(["week", "metric"]).agg(eta_c=("eta", "mean"), total_c=("est", "mean")).reset_index()
    tt = df[(df.estimator == "total") & (df.design == "global_t")].groupby(["week", "metric"]).agg(eta_t=("eta", "mean")).reset_index()
    return gte.merge(mc, on=["week", "metric"]).merge(base, on=["week", "metric"]).merge(tt, on=["week", "metric"])


def score(df, gte):
    e = df[df.estimator != "total"].merge(gte[["week", "metric", "gte"]], on=["week", "metric"])
    e["err"] = e.est - e.gte
    e["cover"] = (e.est - 1.96 * e.se <= e.gte) & (e.gte <= e.est + 1.96 * e.se)
    keys = ["metric", "design", "estimator", "burn"]
    wk = e.groupby(keys + ["week"]).agg(m=("est", "mean"), v=("est", "var"), n=("est", "size"), err=("err", "mean"), se=("se", "mean")).reset_index()
    s = e.groupby(keys).agg(bias=("err", "mean"), mean_est=("est", "mean"), mean_gte=("gte", "mean"), coverage=("cover", "mean"),
                            mean_se=("se", "mean"), n=("est", "size"), nan=("est", lambda x: int(x.isna().sum()))).reset_index()
    pooled = wk.groupby(keys).apply(lambda g: np.sqrt(np.nansum(g.v * (g.n - 1)) / np.sum(g.n - 1)), include_groups=False).rename("sd").reset_index()
    s = s.merge(pooled, on=keys)
    s["rel_bias"] = s.bias / s.mean_gte
    s["rel_bias_mcse"] = s.sd / np.sqrt(s.n) / s.mean_gte   # Monte Carlo SE of the bias estimate
    s["rmse"] = np.sqrt(s.bias**2 + s.sd**2)
    s["se_ratio"] = s.mean_se / s.sd
    return s


MAX_REL_BIAS, MIN_COVERAGE = 0.05, 0.93


def pick(s, metric="trips"):
    """Rule D9: smallest SD among designs with |relative bias| <= 5% and 95% CI coverage >= 93%."""
    c = s[(s.metric == metric) & (s.rel_bias.abs() <= MAX_REL_BIAS) & (s.coverage >= MIN_COVERAGE)]
    return c.sort_values("sd").iloc[0]


def main():
    out = {}
    tables = {}
    for split in ("calibration", "test"):
        df = pd.read_parquet(PROC / f"results_main_{split}.parquet")
        gte = truth(df)
        s = score(df, gte)
        tables[split] = s
        g = gte[gte.metric == "trips"]
        gf = gte[gte.metric == "fare"]
        out[split] = dict(
            weeks=int(g.week.nunique()),
            gte_trips_mean=float(g.gte.mean()), gte_trips_min=float(g.gte.min()), gte_trips_max=float(g.gte.max()),
            gte_mc_se_mean=float(g.gte_mc_se.mean()),
            gte_fare_mean=float(gf.gte.mean()),
            eta_control=float(g.eta_c.mean()), eta_treated=float(g.eta_t.mean()),
        )
        s.to_csv(REPORTS / f"design_scores_{split}.csv", index=False)
        gte.to_csv(REPORTS / f"gte_by_week_{split}.csv", index=False)
    cal, test = tables["calibration"], tables["test"]
    best = pick(cal)
    keys = ["metric", "design", "estimator", "burn"]

    def row(t, design, est="dm", burn=0, metric="trips"):
        r = t[(t.metric == metric) & (t.design == design) & (t.estimator == est) & (t.burn == burn)]
        return r.iloc[0].to_dict() if len(r) else None

    res = dict(splits=out, chosen_on_calibration=dict(design=best.design, estimator=best.estimator, burn=int(best.burn)))
    for split, t in tables.items():
        ab, abf = row(t, "ab"), row(t, "ab", metric="fare")
        bst = row(t, best.design, best.estimator, int(best.burn))
        bst_dm = row(t, best.design, "dm", int(best.burn))
        days_dm_equiv = 7 * (bst_dm["sd"] ** 2) / (bst["sd"] ** 2)  # days a plain switchback needs to match CUPED's 7-day SD
        res[split] = dict(
            ab_trips=ab, ab_fare=abf, best=bst, best_dm=bst_dm,
            cuped_var_reduction=float(1 - bst["sd"] ** 2 / bst_dm["sd"] ** 2),
            days_plain_to_match_cuped_7d=float(days_dm_equiv),
            days_cuped_to_match_plain_14d=float(14 * bst["sd"] ** 2 / bst_dm["sd"] ** 2),
        )
    (REPORTS / "results.json").write_text(json.dumps(res, indent=1, default=float))
    # compact print
    for split, t in tables.items():
        print(f"\n== {split}  GTE trips {out[split]['gte_trips_mean']:+.4f} (weeks {out[split]['weeks']}), fare {out[split]['gte_fare_mean']:+.4f}")
        v = t[(t.metric == "trips")].sort_values(["design", "estimator", "burn"])
        print(v[keys[1:] + ["mean_est", "bias", "rel_bias", "sd", "rmse", "coverage", "se_ratio", "nan"]].round(4).to_string(index=False))
    print("\nchosen on calibration:", res["chosen_on_calibration"])
    for split in tables:
        r = res[split]
        print(split, "CUPED var reduction", round(r["cuped_var_reduction"], 3), "plain days to match CUPED 7d", round(r["days_plain_to_match_cuped_7d"], 1))



LABELS = {"base": "Base case", "price_elast_-0.25": "Price elasticity -0.25 (base -0.5)", "price_elast_-1.0": "Price elasticity -1.0",
          "beta_eta_0.03": "ETA sensitivity halved", "beta_eta_0.12": "ETA sensitivity doubled",
          "repo_rate_0.02": "Drivers reposition less", "repo_rate_0.15": "Drivers reposition more",
          "fleet_x0.85": "Fleet 15% smaller (tighter market)", "fleet_x1.15": "Fleet 15% larger (looser market)"}


def sensitivity():
    rows = []
    for name, label in LABELS.items():
        p = PROC / f"results_sens_{name}.parquet"
        if not p.exists():
            continue
        df = pd.read_parquet(p)
        s = score(df, truth(df))
        s = s[s.metric == "trips"]
        get = lambda d, e, b: s[(s.design == d) & (s.estimator == e) & (s.burn == b)].iloc[0]
        ab, sb, sb6, geo = get("ab", "dm", 0), get("sb30", "cuped", 15), get("sb60", "cuped", 15), get("geo_leiden40", "cuped", 0)
        rows.append(dict(variant=name, label=label, gte=ab.mean_gte, ab_est=ab.mean_est, ab_rel_bias=ab.rel_bias,
                         sb30_rel_bias=sb.rel_bias, sb30_sd=sb.sd, sb30_cov=sb.coverage, sb60_rel_bias=sb6.rel_bias, sb60_sd=sb6.sd,
                         geo40_rel_bias=geo.rel_bias, geo40_sd=geo.sd))
    d = pd.DataFrame(rows)
    d.to_csv(PROC / "sensitivity_summary.csv", index=False)
    print(d.round(4).to_string(index=False))
    return d


if __name__ == "__main__":
    import sys
    sensitivity() if sys.argv[1:] == ["sensitivity"] else main()
