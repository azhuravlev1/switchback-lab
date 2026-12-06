"""Geographic randomization units: single zones and Leiden communities of the calibration-period OD trip graph."""
import json
import numpy as np, pandas as pd, igraph as ig
from config import PROC, CAL_START, CAL_END
import inputs

TARGETS = {"leiden40": 40, "leiden15": 15, "leiden5": 5}
MIN_SHARE = 0.005


def main():
    z, D, *_ = inputs.zones()
    Z = len(z)
    idx = pd.Series(np.arange(Z), index=z.zone)
    months = pd.period_range(CAL_START, pd.Timestamp(CAL_END) - pd.Timedelta(days=1), freq="M").strftime("%Y-%m")
    od = pd.concat([pd.read_parquet(PROC / "tlc" / f"od_{m}.parquet") for m in months])
    od = od[od.o.isin(idx.index) & od.d.isin(idx.index)].groupby(["o", "d"]).n.sum().reset_index()
    W = np.zeros((Z, Z))
    W[idx[od.o].to_numpy(), idx[od.d].to_numpy()] = od.n.to_numpy()
    S = W + W.T
    iu = np.triu_indices(Z, 0)
    keep = S[iu] > 0
    g = ig.Graph(n=Z, edges=list(zip(iu[0][keep], iu[1][keep])), edge_attrs={"weight": S[iu][keep]})
    out = {"zone": list(range(Z))}
    stats = {"zone": dict(k=Z, within_share=float(np.trace(W) / W.sum()))}
    vol = S.sum(1)

    def partition(r):
        m = np.array(g.community_leiden(objective_function="modularity", weights="weight", resolution=r, n_iterations=-1).membership)
        while True:  # merge clusters with < MIN_SHARE of trip volume into their strongest trip partner
            share = np.bincount(m, weights=vol) / vol.sum()
            small = np.where((share < MIN_SHARE) & (np.bincount(m) > 0))[0]
            if len(small) == 0:
                break
            c = small[np.argmin(share[small])]
            inn = m == c
            link = np.bincount(m, weights=S[inn].sum(0), minlength=m.max() + 1)
            link[c] = -1
            m[inn] = np.argmax(link)
            m = np.unique(m, return_inverse=True)[1]
        return m

    for name, k in TARGETS.items():
        lo, hi = 0.01, 50.0
        best = None
        for _ in range(40):  # bisection on the resolution parameter to hit the target count after merging
            r = np.sqrt(lo * hi)
            m = partition(r)
            n = m.max() + 1
            if best is None or abs(n - k) < abs(best[1] - k):
                best = (m, n, r)
            if n == k:
                break
            lo, hi = (r, hi) if n < k else (lo, r)
        m, n, r = best
        out[name] = m.tolist()
        same = m[:, None] == m[None, :]
        share = np.bincount(m, weights=vol) / vol.sum()
        stats[name] = dict(k=int(n), resolution=float(r), within_share=float((W * same).sum() / W.sum()),
                           modularity=float(g.modularity(m.tolist(), weights="weight")),
                           largest_share=float(share.max()), smallest_share=float(share.min()))
    (PROC / "clusters.json").write_text(json.dumps(out))
    (PROC / "clusters_stats.json").write_text(json.dumps(stats, indent=1))
    for k, v in stats.items():
        print(k, v)


if __name__ == "__main__":
    import random; random.seed(1); ig.set_random_number_generator(random)
    main()
