"""Static figures (SVG + 2x PNG) for the README and report. Numbered to match the site."""
import json, sys
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.patches import Polygon
from config import PROC, REPORTS, DOCS
from style import setup, save, INK, GRAPHITE, MIST, AMBER, AMBER_2, AMBER_3, AMBER_4, SLATE

SPLIT = "test"
WIN = [15, 30, 60, 120, 240, 480, 1440]


def load(split=SPLIT):
    s = pd.read_csv(REPORTS / f"design_scores_{split}.csv")
    g = pd.read_csv(REPORTS / f"gte_by_week_{split}.csv")
    return s, g


def r(s, design, est="dm", burn=0, metric="trips"):
    x = s[(s.design == design) & (s.estimator == est) & (s.burn == burn) & (s.metric == metric)]
    return x.iloc[0]


def pct(v, d=1):
    return f"{100 * v:+.{d}f}%"


def fig1_validation():
    v = np.load(PROC / "validation_test.npz")
    val = json.loads((REPORTS / "sim_validation.json").read_text())["test"]
    i = list(v["weeks"]).index("2026-06-08") if "2026-06-08" in list(v["weeks"]) else 0
    fig, ax = plt.subplots(figsize=(9, 3.6))
    h = np.arange(168)
    ax.plot(h, v["obs_eta"][i], color=GRAPHITE, lw=1.6)
    ax.plot(h, v["sim_eta"][i], color=AMBER, lw=1.6)
    rain = v["precip"][i] >= 1.0
    for x in h[rain]:
        ax.axvspan(x, x + 1, color=AMBER_4, lw=0, zorder=0)
    ax.set_xticks(np.arange(0, 169, 24), ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", ""])
    ax.set_ylabel("Mean pickup ETA, minutes")
    ax.text(h[-1] + 2, v["obs_eta"][i][-1], "TLC records", color=GRAPHITE, va="center", fontsize=9.5)
    ax.text(h[-1] + 2, v["sim_eta"][i][-1] - 0.35, "Simulator", color=AMBER, va="center", fontsize=9.5, fontweight="semibold")
    ax.set_xlim(0, 168)
    ax.set_title(f"Figure 1. Held-out week of {v['weeks'][i]}: the simulator never saw these ETAs", pad=12)
    ax.text(0, 1.0, f"25 held-out weeks: hourly ETA correlation {val['eta_corr_hourly']:.2f}, mean absolute error "
            f"{val['eta_mae_min']:.2f} min. Shaded: hours with 1 mm or more of rain.", transform=ax.transAxes, fontsize=8.5, color=GRAPHITE, va="bottom")
    save(fig, "fig1_validation")


def fig2_ab(s, g):
    gt = g[g.metric == "trips"].sort_values("week").reset_index(drop=True)
    res = pd.read_parquet(PROC / f"results_main_{SPLIT}.parquet")
    ab = res[(res.design == "ab") & (res.metric == "trips")].groupby("week").est.mean().reindex(gt.week).to_numpy()
    fig, ax = plt.subplots(figsize=(9, 3.8))
    x = np.arange(len(gt))
    ax.vlines(x, gt.gte * 100, ab * 100, color=AMBER_3, lw=1.4)
    ax.scatter(x, gt.gte * 100, s=26, color=INK, zorder=3)
    ax.scatter(x, ab * 100, s=26, color=AMBER, zorder=3)
    ax.text(len(x) - 0.4, ab[-1] * 100, "  User-level A/B estimate", color=AMBER, va="center", fontsize=9.5, fontweight="semibold")
    ax.text(len(x) - 0.4, gt.gte.iloc[-1] * 100, "  True global effect", color=INK, va="center", fontsize=9.5)
    ax.set_xticks(x[::4], pd.to_datetime(gt.week[::4]).dt.strftime("%b %d"))
    ax.set_ylabel("Effect of a 10% discount on trips, %")
    ax.set_ylim(0, max(ab) * 100 * 1.15)
    a = r(s, "ab")
    ax.set_title(f"Figure 2. The A/B test overstates the effect in every one of {len(x)} held-out weeks", pad=12)
    ax.text(0, 1.0, f"Mean A/B estimate {a.mean_est * 100:.2f}% vs true {a.mean_gte * 100:.2f}%: {a.rel_bias * 100:.0f}% too high. "
            f"Its 95% CI covered the truth in {a.coverage * 100:.0f}% of runs.", transform=ax.transAxes, fontsize=8.5, color=GRAPHITE, va="bottom")
    save(fig, "fig2_ab_vs_truth")


def fig3_hour():
    d = json.loads((PROC / "diagnostics.json").read_text())["hour"]
    h = np.arange(24)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.plot(h, np.array(d["ab"]) * 100, color=AMBER, lw=2, marker="o", ms=3.5)
    ax.plot(h, np.array(d["gte"]) * 100, color=INK, lw=2, marker="o", ms=3.5)
    ax.fill_between(h, np.array(d["gte"]) * 100, np.array(d["ab"]) * 100, color=AMBER_4, lw=0)
    ax.text(23.4, d["ab"][-1] * 100, " A/B", color=AMBER, va="center", fontweight="semibold")
    ax.text(23.4, d["gte"][-1] * 100, " Truth", color=INK, va="center")
    ax.set_xticks(range(0, 24, 3), [f"{x:02d}:00" for x in range(0, 24, 3)])
    ax.set_ylabel("Effect on trips, %")
    ax.set_title("Figure 3. The gap is widest when drivers are scarce", pad=12)
    save(fig, "fig3_interference_by_hour")


def fig4_carry():
    d = json.loads((PROC / "diagnostics.json").read_text())
    c = d["carry"]
    n = len(c["CT"]["mean"])
    x = (np.arange(n) - n // 2) * 15 + 7.5
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.axvline(0, color=MIST, lw=1)
    ax.axhline(d["gte"] * 100, color=INK, lw=0.8, ls=(0, (3, 3)))
    ax.axhline(0, color=GRAPHITE, lw=0.8, ls=(0, (3, 3)))
    ax.plot(x, np.array(c["CT"]["mean"]) * 100, color=AMBER, lw=2, marker="o", ms=3.5)
    ax.plot(x, np.array(c["TC"]["mean"]) * 100, color=SLATE, lw=2, marker="o", ms=3.5)
    ax.text(x[-1] + 4, c["CT"]["mean"][-1] * 100, " control to treatment", color=AMBER, va="center", fontsize=9.5, fontweight="semibold")
    ax.text(x[-1] + 4, c["TC"]["mean"][-1] * 100, " treatment to control", color=SLATE, va="center", fontsize=9.5, fontweight="semibold")
    ax.set_xlabel("Minutes since the switch")
    ax.set_ylabel("Trips vs all-control run, %")
    ax.set_title("Figure 4. The market remembers: after a switch, the first 15 minutes still carry the old arm", pad=12)
    save(fig, "fig4_carryover")


def fig5_frontier(s):
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for est, col, lab in (("dm", GRAPHITE, "Plain"), ("cuped", AMBER, "CUPED")):
        b = [r(s, f"sb{L}", est, 15 if L > 15 else 0) for L in WIN]
        xs = np.arange(len(WIN)) + (0.06 if est == "cuped" else -0.06)
        axes[0].errorbar(xs, [x.rel_bias * 100 for x in b], yerr=[2 * x.rel_bias_mcse * 100 for x in b], color=col, lw=2, marker="o", ms=4,
                         elinewidth=1, capsize=0)
        axes[1].plot(range(len(WIN)), [x.sd * 100 for x in b], color=col, lw=2, marker="o", ms=4)
        axes[1].text(len(WIN) - 0.8, b[-1].sd * 100, f" {lab}", color=col, va="center", fontweight="semibold")
    axes[0].axhline(0, color=INK, lw=0.8)
    for ax in axes:
        ax.set_xticks(range(len(WIN)), ["15m", "30m", "1h", "2h", "4h", "8h", "24h"])
        ax.set_xlabel("Switchback window")
    axes[0].set_ylabel("Bias, % of the true effect"); axes[1].set_ylabel("SD of one week's estimate, pp")
    axes[0].set_title("Figure 5a. Bias", pad=10); axes[1].set_title("Figure 5b. Noise", pad=10)
    axes[0].text(0, -0.3, "Bars: \u00b12 Monte Carlo standard errors of the bias estimate.", transform=axes[0].transAxes, fontsize=8, color=GRAPHITE)
    fig.suptitle("Figure 5. The sweet spot: short windows carry over, long windows are noisy (15-minute burn-in)", x=0.01, ha="left", fontsize=12, fontweight="semibold", y=1.04)
    fig.tight_layout()
    save(fig, "fig5_window_frontier")


def fig6_cuped(s, best):
    res = pd.read_parquet(PROC / f"results_main_{SPLIT}.parquet")
    g = pd.read_csv(REPORTS / f"gte_by_week_{SPLIT}.csv")
    g = g[g.metric == "trips"][["week", "gte"]]
    e = res[(res.design == best["design"]) & (res.burn == best["burn"]) & (res.metric == "trips")].merge(g, on="week")
    e["dev"] = (e.est - e.gte) * 100
    fig, ax = plt.subplots(figsize=(9, 3.6))
    bins = np.linspace(-20, 20, 81)
    for est, col in (("dm", GRAPHITE), ("cuped", AMBER)):
        x = e[e.estimator == est].dev
        ax.hist(x.clip(-20, 20), bins=bins, color=col, alpha=0.85 if est == "cuped" else 0.45, lw=0)
    ax.axvline(0, color=INK, lw=1)
    ax.set_xlabel("Estimate minus true effect, percentage points (one-week experiment)")
    ax.set_yticks([])
    ax.set_title(f"Figure 6. Same experiments, two estimators: CUPED narrows the spread", pad=12)
    save(fig, "fig6_cuped")


def fig7_geo(s):
    feats = json.loads((DOCS / "data" / "zones_stateplane.json").read_text())["features"]
    cl = json.loads((PROC / "clusters.json").read_text())
    st = json.loads((PROC / "clusters_stats.json").read_text())
    zid = pd.read_parquet(PROC / "zones.parquet").query("zone >= 2").zone.tolist()
    fig = plt.figure(figsize=(10, 4.2))
    ax = fig.add_axes([0, 0.05, 0.45, 0.85]); ax2 = fig.add_axes([0.55, 0.15, 0.42, 0.72])
    pal = [AMBER, AMBER_2, AMBER_3, "#9a3412", "#fed7aa", GRAPHITE, "#a1a1a6", "#48484a", SLATE, "#8aa4bf"]
    m = dict(zip(zid, cl["leiden15"]))
    patches, cols = [], []
    for f in feats:
        if f["id"] not in m:
            continue
        geom = f["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        for p in polys:
            patches.append(Polygon(np.array(p[0]), closed=True)); cols.append(pal[m[f["id"]] % len(pal)])
    ax.add_collection(PatchCollection(patches, facecolor=cols, edgecolor="white", linewidth=0.3))
    ax.autoscale(); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("15 Leiden communities of the OD trip graph", fontsize=10, loc="left")
    names = ["geo_zone", "geo_leiden40", "geo_leiden15", "geo_leiden5"]
    ks = [st[n[4:]]["k"] for n in names]
    rows = [r(s, n, "cuped") for n in names]
    ax2.plot(ks, [x.rel_bias * 100 for x in rows], color=AMBER, marker="o", lw=2)
    ax2b = ax2.twinx(); ax2b.plot(ks, [x.sd * 100 for x in rows], color=GRAPHITE, marker="o", lw=2)
    ax2.set_xscale("log"); ax2.set_xticks(ks, [str(k) for k in ks]); ax2.minorticks_off()
    ax2.set_xlabel("Number of geographic clusters"); ax2.set_ylabel("Bias, % of true effect", color=AMBER)
    ax2b.set_ylabel("SD, pp", color=GRAPHITE); ax2b.spines["right"].set_visible(True); ax2b.grid(False)
    ax2.set_title("Bigger clusters: less spillover, more noise (CUPED)", fontsize=10, loc="left")
    fig.suptitle("Figure 7. Geographic randomization", x=0.01, ha="left", fontsize=12, fontweight="semibold")
    save(fig, "fig7_geo")


NAMES = {"ab": "User A/B", "geo_zone": "Geo, 262 zones", "geo_leiden40": "Geo, 40", "geo_leiden15": "Geo, 15", "geo_leiden5": "Geo, 5",
         "rsb_leiden15_60": "Regional SB, 1 h", "rsb_leiden15_240": "Regional SB, 4 h"}


def fig8_frontier(s, best):
    t = s[s.estimator != "cuped1w"].sort_values("rmse").groupby("design").head(1)
    ch = s[(s.design == best["design"]) & (s.estimator == best["estimator"]) & (s.burn == best["burn"])]
    t = pd.concat([t[t.design != best["design"]], ch])
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.axvspan(0, 5, color="#f5f5f7", lw=0)
    for d in t.itertuples():
        chosen = d.design == best["design"]
        ax.scatter(abs(d.rel_bias) * 100, d.sd * 100, s=60 if chosen else 42, color=AMBER if chosen else ("#1d1d1f" if d.design == "ab" else "white"),
                   edgecolor=INK if d.design == "ab" else AMBER, lw=1.6, zorder=3)
        lab = NAMES.get(d.design, f"Switchback {d.design[2:]} min" if d.design.startswith("sb") else d.design)
        ax.annotate(lab + (" (chosen)" if chosen else ""), (abs(d.rel_bias) * 100, d.sd * 100), xytext=(6, 3), textcoords="offset points", fontsize=8,
                    color=AMBER if chosen else GRAPHITE)
    ax.set_yscale("log")
    ax.set_xlabel("|Bias|, % of the true effect"); ax.set_ylabel("SD of a one-week estimate, pp (log)")
    ax.set_title("Figure 8. Bias against noise, best estimator per design (held-out weeks)", pad=12)
    save(fig, "fig8_frontier")


def fig8_sens():
    p = PROC / "sensitivity_summary.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    y = np.arange(len(d))
    ax.barh(y, d.ab_rel_bias * 100, color=AMBER, height=0.6)
    for yi, v, t in zip(y, d.ab_rel_bias * 100, d.gte * 100):
        ax.text(v + 1, yi, f"{v:.0f}%  (true effect {t:.1f}%)", va="center", fontsize=8.5, color=GRAPHITE)
    ax.set_yticks(y, d.label); ax.invert_yaxis()
    ax.set_xlabel("How much the A/B test overstates the true effect, %")
    ax.set_title("Figure 9. The A/B bias under other assumptions", pad=12)
    save(fig, "fig9_sensitivity")


def main():
    setup()
    s, g = load()
    s = s[s.metric == "trips"] if "metric" in s else s
    res = json.loads((REPORTS / "results.json").read_text())
    best = res["chosen_on_calibration"]
    fig1_validation(); fig2_ab(s, g)
    if (PROC / "diagnostics.json").exists():
        fig3_hour(); fig4_carry()
    fig5_frontier(s); fig6_cuped(s, best); fig7_geo(s); fig8_frontier(s, best); fig8_sens()
    import shutil
    img = DOCS / "assets" / "img"; img.mkdir(parents=True, exist_ok=True)
    for f in (REPORTS / "figures").glob("fig9_*.svg"):
        shutil.copy(f, img / f.name)
    print("figures written")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        SPLIT = sys.argv[1]
    main()
