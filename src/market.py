"""Market object (structural inputs + calibrated fleet) and experiment designs."""
import json, pickle
import numpy as np, pandas as pd
from config import PROC
import inputs
from sim import simulate, param_vec, PARAMS, BIN

HOW0 = 6 * 24 + 18          # warm-up starts Sunday 18:00
T_EXP = 10080
NB = T_EXP // BIN            # 672 output bins in the experiment week
W0 = inputs.WARM // BIN      # warm-up bins to drop


class Market:
    def __init__(self, params=None, supply=None):
        self.prm = dict(PARAMS, **(params or {}))
        z, D, nbr, nbr_d = inputs.zones()
        self.z, self.D, self.nbr, self.nbr_d = z, D, nbr, nbr_d
        self.area = z.area_mi2.to_numpy().astype(np.float64)
        cache = PROC / "structural.pkl"
        if cache.exists():
            st = pickle.loads(cache.read_bytes())
        else:
            st = inputs.structural(z, D) + (inputs.speed_how(),)
            cache.write_bytes(pickle.dumps(st))
        self.od_cdf, self.od_tt, self.od_fare, self.info, self.speed = st
        if "sigma_tt" not in (params or {}):
            self.prm["sigma_tt"] = self.info["sigma_tt"]  # fitted on calibration trips
        cal = PROC / "supply_how.json"
        if supply is None and cal.exists():
            c = json.loads(cal.read_text())
            supply = c["supply"]
            if "overhead_min" not in (params or {}):
                self.prm["overhead_min"] = c["overhead_min"]  # calibrated jointly with the fleet
        self.supply = np.asarray(supply if supply is not None else np.full(168, 20000.0), dtype=np.float64)

    @property
    def Z(self):
        return len(self.z)

    def run(self, lam, speed=None, mode=0, assign=None, win_len=T_EXP, cluster=None, share=0.5, seed=0, supply_mult=1.0):
        Z = self.Z
        if assign is None:
            assign = np.zeros((1, 1), np.int8)
        if cluster is None:
            cluster = np.zeros(Z, np.int64)
        s0 = self.supply[HOW0] * supply_mult
        init = np.maximum(1, np.round(0.4 * s0 * lam[0] / lam[0].sum())).astype(np.int32)
        if speed is None:  # hour-of-week average from calibration months
            speed = self.speed[(HOW0 + np.arange(lam.shape[0] // 4)) % 168]
        out = simulate(lam, self.area, self.nbr, self.nbr_d, np.ascontiguousarray(speed, dtype=np.float64), self.supply * supply_mult, self.od_cdf, self.od_tt,
                       self.od_fare, HOW0, mode, np.ascontiguousarray(assign, dtype=np.int8), int(win_len),
                       np.ascontiguousarray(cluster, dtype=np.int64), share, param_vec(**self.prm), seed, init, inputs.WARM)
        trips, fare, sess, lost, eta_sum, eta_n, idle_hr, busy_hr, trip_hr = out
        h0 = inputs.WARM // 60
        return dict(trips=trips[W0:], fare=fare[W0:], sess=sess[W0:], lost=lost[W0:], eta_sum=eta_sum[h0:], eta_n=eta_n[h0:],
                    idle_hr=idle_hr[h0:], busy_hr=busy_hr[h0:], trip_hr=trip_hr[h0:])


def balanced(rng, n):
    """Complete randomization: half the units treated (odd n: the extra unit is a coin flip)."""
    a = np.zeros(n, np.int8)
    k = n // 2 + (rng.random() < 0.5 if n % 2 else 0)
    a[rng.choice(n, k, replace=False)] = 1
    return a
