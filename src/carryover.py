"""Diagnostics that show the mechanisms, bin by bin.

1. Carryover: in 2-hour switchbacks, how the treated-vs-control gap evolves after each switch.
   Each 15-minute bin is compared with the same bin of the all-control run of the same week (same seed).
2. Interference by hour: user-level A/B lift vs the global effect for each hour of the day.
"""
import json
from multiprocessing import Pool
import numpy as np
from config import PROC, INTERIM
from market import Market, balanced, T_EXP

_M = None
SEEDS = 6
L = 120


def _init():
    global _M
    _M = Market()


def _run(args):
    wk, seed = args
    w = np.load(INTERIM / f"week_{wk}.npz")
    Z = _M.Z
    zero = np.zeros(Z, np.int64)
    gc = _M.run(w["lam"], w["speed"], 0, assign=np.zeros((1, 1), np.int8), win_len=T_EXP, cluster=zero, seed=seed)["trips"].sum((1, 2))
    gt = _M.run(w["lam"], w["speed"], 0, assign=np.ones((1, 1), np.int8), win_len=T_EXP, cluster=zero, seed=seed)["trips"].sum((1, 2))
    a = balanced(np.random.default_rng(seed), T_EXP // L)
    sb = _M.run(w["lam"], w["speed"], 0, assign=a[:, None], win_len=L, cluster=zero, seed=seed)["trips"].sum((1, 2))
    ab = _M.run(w["lam"], w["speed"], 1, share=0.5, seed=seed)
    s = ab["sess"]
    return dict(gc=gc, gt=gt, sb=sb, assign=a, ab_t=ab["trips"][..., 1].sum(1), ab_c=ab["trips"][..., 0].sum(1),
                ab_st=s[:, 1], ab_sc=s[:, 0])


def main():
    W = json.loads((PROC / "weeks.json").read_text())["test"][::3]
    with Pool(7, initializer=_init) as p:
        res = p.map(_run, [(wk, s) for wk in W for s in range(SEEDS)])
    Lb = L // 15
    # 1. carryover: lift of each bin vs the all-control run, by position in window and (previous arm, current arm)
    lift = {k: [[] for _ in range(Lb * 2)] for k in ("CT", "TC", "TT", "CC")}
    for r in res:
        a = r["assign"]
        rel = r["sb"] / np.maximum(r["gc"], 1) - 1
        for wi in range(1, len(a)):
            key = ("T" if a[wi - 1] else "C") + ("T" if a[wi] else "C")
            seg = rel[(wi - 1) * Lb:(wi + 1) * Lb]
            for j, v in enumerate(seg):
                lift[key][j].append(v)
    carry = {k: dict(mean=[float(np.mean(x)) for x in v], se=[float(np.std(x) / np.sqrt(len(x))) for x in v], n=len(v[0])) for k, v in lift.items()}
    gte_bins = np.mean([r["gt"].sum() / r["gc"].sum() - 1 for r in res])
    # 2. interference by hour of day
    def hod(x):
        return x.reshape(7, 24, 4).sum((0, 2))
    gc, gt = sum(hod(r["gc"]) for r in res), sum(hod(r["gt"]) for r in res)
    abt, abc = sum(hod(r["ab_t"]) for r in res), sum(hod(r["ab_c"]) for r in res)
    st, sc = sum(hod(r["ab_st"]) for r in res), sum(hod(r["ab_sc"]) for r in res)
    out = dict(window_min=L, bin_min=15, weeks=W, seeds=SEEDS, gte=float(gte_bins), carry=carry,
               hour=dict(gte=(gt / gc - 1).tolist(), ab=((abt / st) / (abc / sc) - 1).tolist(), trips_c=(gc / len(res) / 7).tolist()))
    (PROC / "diagnostics.json").write_text(json.dumps(out, indent=1))
    print("GTE", gte_bins)
    for k in ("CT", "TC"):
        print(k, np.round(carry[k]["mean"], 4))
    print("hour GTE", np.round(out["hour"]["gte"], 3)); print("hour AB ", np.round(out["hour"]["ab"], 3))


if __name__ == "__main__":
    main()
