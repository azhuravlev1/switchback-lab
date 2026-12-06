"""Export the aggregates the site needs to docs/data/site.json (no raw trip records)."""
import json, re
from pathlib import Path
import numpy as np, pandas as pd
from config import PROC, REPORTS, DOCS
from experiments import WINDOWS

R = lambda x, d=5: None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), d)


def scores(split):
    s = pd.read_csv(REPORTS / f"design_scores_{split}.csv")
    return s[s.metric == "trips"]


def row(s, design, est, burn):
    x = s[(s.design == design) & (s.estimator == est) & (s.burn == burn)]
    if not len(x):
        return None
    x = x.iloc[0]
    return dict(rel_bias=R(x.rel_bias), mcse=R(x.rel_bias_mcse), bias=R(x.bias), sd=R(x.sd), rmse=R(x.rmse), coverage=R(x.coverage, 4), mean_est=R(x.mean_est), gte=R(x.mean_gte), n=int(x.n))


def main():
    res = json.loads((REPORTS / "results.json").read_text())
    val = json.loads((REPORTS / "sim_validation.json").read_text())
    st = json.loads((PROC / "clusters_stats.json").read_text())
    cal = json.loads((PROC / "supply_how.json").read_text())
    audit = json.loads((REPORTS / "data_audit.json").read_text())
    best = res["chosen_on_calibration"]
    out = dict(chosen=best, results={k: res[k] for k in ("calibration", "test")}, splits=res["splits"])
    # validation week
    v = np.load(PROC / "validation_test.npz")
    i = list(v["weeks"]).index("2026-06-08")
    out["validation"] = dict(week="2026-06-08", obs=[R(x, 3) for x in v["obs_eta"][i]], sim=[R(x, 3) for x in v["sim_eta"][i]],
                             precip=[R(x, 2) for x in v["precip"][i]], summary=val, overhead_min=R(cal["overhead_min"], 3),
                             utilization=R(cal["final"]["util"], 4))
    # A/B vs truth per week (both splits)
    out["ab_weeks"] = {}
    for split in ("calibration", "test"):
        df = pd.read_parquet(PROC / f"results_main_{split}.parquet")
        g = pd.read_csv(REPORTS / f"gte_by_week_{split}.csv")
        g = g[g.metric == "trips"].set_index("week")
        ab = df[(df.design == "ab") & (df.metric == "trips")].groupby("week").est.mean()
        out["ab_weeks"][split] = [dict(week=w, gte=R(g.gte[w]), ab=R(ab[w]), eta=R(g.eta_c[w], 3)) for w in sorted(g.index)]
        if split == "test":
            gg = g.reset_index()[["week", "gte"]]
            e = df[(df.design == best["design"]) & (df.burn == best["burn"]) & (df.metric == "trips") & df.estimator.isin(["dm", "cuped"])].merge(gg, on="week")
            out["cuped_dev"] = {k: [R(x, 5) for x in (e[e.estimator == k].est - e[e.estimator == k].gte)] for k in ("dm", "cuped")}
    # windows grid
    out["windows"] = {}
    for split in ("calibration", "test"):
        s = scores(split)
        out["windows"][split] = {f"{L}": {est: {str(b): row(s, f"sb{L}", est, b) for b in (0, 15, 30) if b < L} for est in ("dm", "cuped")} for L in WINDOWS}
    # all designs, best-in-class estimator for the frontier
    out["designs"] = {}
    for split in ("calibration", "test"):
        s = scores(split)
        out["designs"][split] = [dict(design=d, estimator=e, burn=int(b), **row(s, d, e, b)) for d, e, b in
                                 s[["design", "estimator", "burn"]].drop_duplicates().itertuples(index=False)]
    # geo
    cl = json.loads((PROC / "clusters.json").read_text())
    zid = pd.read_parquet(PROC / "zones.parquet").query("zone >= 2").zone.tolist()
    s = scores("test")
    out["geo"] = {g: dict(k=st[g]["k"], within_share=R(st[g]["within_share"], 4), dm=row(s, f"geo_{g}", "dm", 0), cuped=row(s, f"geo_{g}", "cuped", 0),
                          map={str(z): int(c) for z, c in zip(zid, cl[g])}) for g in ("zone", "leiden40", "leiden15", "leiden5")}
    out["diagnostics"] = json.loads((PROC / "diagnostics.json").read_text())
    p = PROC / "sensitivity_summary.csv"
    out["sensitivity"] = pd.read_csv(p).round(5).to_dict("records") if p.exists() else []
    out["audit"] = dict(rows_raw=audit["rows_raw_total"], rows_clean=audit["rows_clean_total"], kept_min=audit["kept_share_min"], mean_eta=audit["mean_eta_min"],
                        eta_not_trusted=audit["share_eta_not_trusted"], outside=audit["share_dropoff_outside_nyc"])
    (DOCS / "data" / "site.json").write_text(json.dumps(out, separators=(",", ":")))
    print("site.json", (DOCS / "data" / "site.json").stat().st_size // 1024, "KB")
    tok = tokens(out, res, val, cal, audit, st)
    (REPORTS / "headline_numbers.json").write_text(json.dumps(tok, indent=1))
    html = (DOCS / "_template.html").read_text()
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", html)) - set(tok))
    if missing:
        raise SystemExit(f"template tokens without values: {missing}")
    for k, v in tok.items():
        html = html.replace("{{" + k + "}}", str(v))
    import hashlib
    for asset in ("assets/css/style.css", "assets/js/app.js"):
        v = hashlib.md5((DOCS / asset).read_bytes()).hexdigest()[:8]
        html = html.replace(f'"{asset}"', f'"{asset}?v={v}"')
    (DOCS / "index.html").write_text(html)
    md = (Path(__file__).parent / "README.template.md").read_text()
    for k, v in tok.items():
        md = md.replace("{{" + k + "}}", str(v).replace("&minus;", "-"))
    left = re.findall(r"\{\{(\w+)\}\}", md)
    if left:
        raise SystemExit(f"README tokens without values: {left}")
    (Path(__file__).parents[1] / "README.md").write_text(md)
    print("index.html and README.md written,", len(tok), "numbers filled")


def tokens(out, res, val, cal, audit, st):
    """Every number quoted in the page prose, formatted. Held-out weeks unless the name says cal_."""
    T, Cw = res["test"], res["calibration"]
    sp = res["splits"]
    f1 = lambda v: f"{100 * v:.1f}"
    f0 = lambda v: f"{100 * v:.0f}"
    sgn = lambda v, d=1: ("+" if v > 0 else "&minus;" if v < 0 else "") + f"{abs(100 * v):.{d}f}%"
    W = out["windows"]["test"]
    g = out["geo"]
    d = out["diagnostics"]
    hour = d["hour"]
    lo_h = int(np.argmin(hour["gte"]))
    sens = out["sensitivity"]
    best, bdm = T["best"], T["best_dm"]
    se1 = best["sd"]
    from math import erf, sqrt
    Phi = lambda z: 0.5 * (1 + erf(z / sqrt(2)))
    power = lambda days: 1 - Phi(1.96 - best["mean_est"] / (se1 * sqrt(7 / days))) + Phi(-1.96 - best["mean_est"] / (se1 * sqrt(7 / days)))
    runs = sum(len(pd.read_parquet(PROC / f"results_main_{s_}.parquet", columns=["week", "design", "rep"]).drop_duplicates()) for s_ in ("calibration", "test"))
    t = dict(
        rows_raw=f"{audit['rows_raw_total'] / 1e6:.1f}", rows_clean=f"{audit['rows_clean_total']:,}", kept_min=f"{audit['kept_share_min']:.2f}",
        weeks_cal=sp["calibration"]["weeks"], weeks_test=sp["test"]["weeks"], runs=f"{runs:,}",
        gte=f1(sp["test"]["gte_trips_mean"]), gte_min=f1(sp["test"]["gte_trips_min"]), gte_max=f1(sp["test"]["gte_trips_max"]),
        demand_shift=f1(0.9 ** -0.5 - 1),
        ab_est=f1(T["ab_trips"]["mean_est"]), ab_over=f0(T["ab_trips"]["rel_bias"]), ab_cov=f0(T["ab_trips"]["coverage"]),
        ab_sd=f"{100 * T['ab_trips']['sd']:.2f}",
        cal_ab_over=f0(Cw["ab_trips"]["rel_bias"]), cal_gte=f1(sp["calibration"]["gte_trips_mean"]),
        fare_gte=f1(-T["ab_fare"]["mean_gte"]), fare_ab=f1(-T["ab_fare"]["mean_est"]), fare_under=f0(-T["ab_fare"]["rel_bias"]),
        eta_c=f"{sp['test']['eta_control']:.2f}", eta_t=f"{sp['test']['eta_treated']:.2f}",
        hour_lo=f"{lo_h:02d}:00", hour_lo_gte=f1(hour["gte"][lo_h]), hour_hi_gte=f1(max(hour["gte"])),
        carry_ct=f1(d["carry"]["CT"]["mean"][len(d["carry"]["CT"]["mean"]) // 2]), carry_tc=sgn(d["carry"]["TC"]["mean"][len(d["carry"]["TC"]["mean"]) // 2], 2),
        carry_gte=f1(d["gte"]),
        sb15_bias=sgn(W["15"]["cuped"]["0"]["rel_bias"], 0), sb30_b0_bias=sgn(W["30"]["cuped"]["0"]["rel_bias"], 1),
        best_bias=sgn(best["rel_bias"], 1), best_sd=f"{100 * best['sd']:.2f}", best_cov=f1(best["coverage"]), best_est=f1(best["mean_est"]),
        cal_best_bias=sgn(Cw["best"]["rel_bias"], 1), cal_best_sd=f"{100 * Cw['best']['sd']:.2f}", cal_best_cov=f1(Cw["best"]["coverage"]),
        best_dm_sd=f"{100 * bdm['sd']:.2f}", var_red=f0(T["cuped_var_reduction"]), cal_var_red=f0(Cw["cuped_var_reduction"]),
        days_plain=f"{T['days_plain_to_match_cuped_7d']:.0f}", weeks_plain=f"{T['days_plain_to_match_cuped_7d'] / 7:.0f}",
        cal_days_plain=f"{Cw['days_plain_to_match_cuped_7d']:.0f}",
        days_cuped14=f"{T['days_cuped_to_match_plain_14d']:.1f}",
        power_1w=f0(power(7)), power_2w=f0(power(14)),
        sb480_dm_sd=f"{100 * W['480']['dm']['15']['sd']:.1f}", sb15_dm_sd=f"{100 * W['15']['dm']['0']['sd']:.1f}",
        sb1440_bias=sgn(W["1440"]["cuped"]["15"]["rel_bias"], 0), sb1440_cov=f0(W["1440"]["cuped"]["15"]["coverage"]),
        sb60_bias=sgn(W["60"]["cuped"]["15"]["rel_bias"], 1), sb60_sd=f"{100 * W['60']['cuped']['15']['sd']:.2f}",
        geo_zone_bias=sgn(g["zone"]["cuped"]["rel_bias"], 0), geo_zone_within=f0(g["zone"]["within_share"]),
        geo40_bias=sgn(g["leiden40"]["cuped"]["rel_bias"], 0), geo40_within=f0(g["leiden40"]["within_share"]),
        geo15_bias=sgn(g["leiden15"]["cuped"]["rel_bias"], 0), geo15_within=f0(g["leiden15"]["within_share"]), geo15_sd=f"{100 * g['leiden15']['cuped']['sd']:.1f}",
        geo5_bias=sgn(g["leiden5"]["cuped"]["rel_bias"], 0), geo5_within=f0(g["leiden5"]["within_share"]), geo5_sd=f"{100 * g['leiden5']['cuped']['sd']:.1f}",
        geo5_cov=f0(g["leiden5"]["cuped"]["coverage"]),
        rsb_bias=sgn([x for x in out["designs"]["test"] if x["design"] == "rsb_leiden15_60" and x["estimator"] == "cuped" and x["burn"] == 15][0]["rel_bias"], 0),
        val_corr=f"{val['test']['eta_corr_hourly']:.2f}", val_mae=f"{val['test']['eta_mae_min']:.2f}", val_trips=f1(val["test"]["trips_ratio"]),
        val_zone=f"{val['test']['zone_trips_corr']:.3f}", val_shock=f"{val['test']['eta_shock_corr']:.2f}", rain_hours=val["test"]["rain_hours"],
        rain_obs=f"{val['test']['rain_eta_uplift_obs']:.2f}", rain_sim=f"{val['test']['rain_eta_uplift_sim']:.2f}",
        cal_corr=f"{val['calibration']['eta_corr_hourly']:.2f}", snow_eta=f"{val['calibration']['rain_eta_uplift_obs']:.1f}",
        snow_trips=f0(-val["calibration"]["rain_trips_uplift_obs"]),
        overhead=f"{cal['overhead_min']:.1f}", util=f1(cal["final"]["util"]), fleet=f"{np.mean(cal['supply']):,.0f}",
        eta_mean=f"{audit['mean_eta_min']:.1f}", outside=f1(audit["share_dropoff_outside_nyc"]), eta_bad=f1(audit["share_eta_not_trusted"]),
    )
    if sens:
        ab = [x["ab_rel_bias"] for x in sens]; sb = [x["sb30_rel_bias"] for x in sens]
        t.update(sens_ab_lo=f0(min(ab)), sens_ab_hi=f0(max(ab)), sens_sb_lo=sgn(min(sb), 0), sens_sb_hi=sgn(max(sb), 0),
                 sens_tight_ab=f0([x for x in sens if x["variant"] == "fleet_x0.85"][0]["ab_rel_bias"]),
                 sens_loose_ab=f0([x for x in sens if x["variant"] == "fleet_x1.15"][0]["ab_rel_bias"]))
    return t


if __name__ == "__main__":
    main()
