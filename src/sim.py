"""Minute-step ride-hail market simulator (numba).

One run simulates a week (10,080 minutes) on Z taxi zones. Every minute:
  1. drivers finishing a trip (or a repositioning move) become idle in their destination zone;
  2. the fleet moves toward its hour-of-week size target (drivers log on where demand is, idle drivers log off);
  3. a share of idle drivers drift to neighbouring zones that have more demand per idle driver;
  4. rider sessions arrive (Poisson), see an ETA built from the current idle drivers nearby, and convert to
     requests with a probability that falls with ETA and with price;
  5. each request takes the nearest idle driver (own zone, then neighbours by distance, within a radius),
     draws a destination and a trip time, and keeps that driver busy until drop-off. Unmatched requests are lost.

Treatment (a rider price discount) is assigned either by (time window, zone cluster) cells or per rider session.
"""
import numpy as np
from numba import njit

T_WEEK = 10080
BIN = 15            # output bin, minutes (matches the 15-minute TLC aggregates)
RING = 512          # ring buffer length (minutes); longest busy spell is capped below this

# parameter vector layout (keep in sync with PARAMS)
PARAMS = dict(
    overhead_min=1.0,    # dispatch + acceptance + final approach, minutes
    detour=1.35,         # road distance / straight-line distance
    p_ref=0.6,           # session -> request probability at the reference ETA and base price
    eta_ref=4.0,         # reference ETA, minutes
    beta_eta=0.06,       # conversion falls by about 6% per extra minute of ETA (exp(-beta * dETA))
    price_elast=-0.5,    # elasticity of requests to price
    discount=0.10,       # treatment: 10% price discount
    kappa=0.05,          # share of the gap between fleet size and target closed per minute
    repo_rate=0.05,      # probability an idle driver considers repositioning in a given minute
    max_pick_mi=3.0,     # maximum straight-line pickup distance
    sigma_tt=0.35,       # lognormal sd of trip time around the OD mean
)
PKEYS = list(PARAMS)


def param_vec(**over):
    p = dict(PARAMS)
    p.update(over)
    return np.array([p[k] for k in PKEYS], dtype=np.float64)


@njit(cache=True)
def _searchsorted(cdf, u):
    lo, hi = 0, cdf.shape[0] - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if cdf[mid] < u:
            lo = mid + 1
        else:
            hi = mid
    return lo


@njit(cache=True)
def simulate(lam, area, nbr, nbr_d, speed_hr, supply_how, od_cdf, od_tt, od_fare, how0,
             mode, assign, win_len, cluster, share_t, prm, seed, init_idle, t_exp0):
    """
    lam[t15, z]       sessions per minute in each 15-minute bin
    area[z]           sq mi; nbr[z, K] neighbour indices by distance; nbr_d[z, K] centroid distances, mi
    speed_hr[hour]    mph in each simulated hour (the week's real road speed); supply_how[168] fleet target (drivers online)
    od_cdf[48, z, z+1] cumulative destination probabilities (last column: outside NYC) by (weekend*24 + hour, origin)
    od_tt, od_fare    mean trip minutes and base fare per (hour type, origin, destination)
    how0              hour of week of minute 0 (0 = Monday 00:00)
    mode              0: arm = assign[t // win_len, cluster[z]]; 1: each session treated with prob share_t
    init_idle[z]      idle drivers at minute 0
    t_exp0            warm-up minutes: everyone is control before t_exp0; assign is indexed from t_exp0
    returns trips[bin, z, arm], fare[bin, z, arm], sessions[bin, arm], lost[bin], eta_sum[hour, z], eta_n[hour, z],
            idle_hr[hour], busy_hr[hour] (mean drivers idle / busy during the hour), trip_hr[hour] (passenger-minutes)
    """
    np.random.seed(seed)
    Z = area.shape[0]
    K = nbr.shape[1]
    T = lam.shape[0] * 15
    nb = T // BIN
    overhead, detour, p_ref, eta_ref, beta, el, disc, kappa, repo, maxd, sig = (
        prm[0], prm[1], prm[2], prm[3], prm[4], prm[5], prm[6], prm[7], prm[8], prm[9], prm[10])
    price_mult = np.array([1.0, (1.0 - disc) ** el])        # request multiplier by arm
    fare_mult = np.array([1.0, 1.0 - disc])
    idle = init_idle.copy()
    ring = np.zeros((RING, Z + 1), dtype=np.int32)   # column Z = drop-off outside NYC: the driver leaves
    busy = 0
    trips = np.zeros((nb, Z, 2), dtype=np.int32)
    fare = np.zeros((nb, Z, 2), dtype=np.float32)
    sess = np.zeros((nb, 2), dtype=np.int32)
    lost = np.zeros(nb, dtype=np.int32)
    eta_sum = np.zeros((T // 60, Z), dtype=np.float32)
    eta_n = np.zeros((T // 60, Z), dtype=np.int32)
    idle_hr = np.zeros(T // 60)
    busy_hr = np.zeros(T // 60)
    trip_hr = np.zeros(T // 60)   # passenger-minutes of trips requested in the hour (for TLC-style utilization)
    order = np.arange(Z)
    wcdf = np.zeros(K + 1)
    lcdf = np.zeros(Z)
    for t in range(T):
        how = (how0 + t // 60) % 168
        ht = (1 if (how // 24) >= 5 else 0) * 24 + how % 24
        v = speed_hr[t // 60]
        t15 = t // 15
        b = t // BIN
        r = t % RING
        # 1. arrivals
        for z in range(Z + 1):
            a = ring[r, z]
            if a > 0:
                if z < Z:
                    idle[z] += a
                busy -= a
                ring[r, z] = 0
        # 2. fleet size toward target
        tot_idle = 0
        for z in range(Z):
            tot_idle += idle[z]
        gap = supply_how[how] - (tot_idle + busy)
        n_adj = int(kappa * abs(gap) + np.random.random())
        if gap > 0 and n_adj > 0:
            s = 0.0
            for z in range(Z):
                s += lam[t15, z]
                lcdf[z] = s
            for _ in range(n_adj):
                z = _searchsorted(lcdf, np.random.random() * s)
                idle[z] += 1
        elif gap < 0 and n_adj > 0:
            n_adj = min(n_adj, tot_idle)
            for _ in range(n_adj):
                s = 0.0
                for z in range(Z):
                    s += idle[z]
                    lcdf[z] = s
                z = _searchsorted(lcdf, np.random.random() * s)
                idle[z] -= 1
        idle_hr[t // 60] += (tot_idle + (n_adj if gap > 0 else -n_adj)) / 60.0
        busy_hr[t // 60] += busy / 60.0
        # 3. repositioning toward more demand per idle driver
        for z in range(Z):
            if idle[z] == 0:
                continue
            m = np.random.binomial(idle[z], repo)
            if m == 0:
                continue
            s = lam[t15, z] / (idle[z] + 1.0)
            wcdf[0] = s
            for k in range(K):
                j = nbr[z, k]
                if nbr_d[z, k] <= maxd:
                    s += lam[t15, j] / (idle[j] + 1.0)
                wcdf[k + 1] = s
            if s <= 0:
                continue
            for _ in range(m):
                k = _searchsorted(wcdf, np.random.random() * s)
                if k == 0:
                    continue
                j = nbr[z, k - 1]
                dur = 1 + int(60.0 * nbr_d[z, k - 1] * detour / v)
                idle[z] -= 1
                ring[(t + dur) % RING, j] += 1
                busy += 1
        # 4-5. sessions, conversion, matching (zones in random order)
        for i in range(Z - 1, 0, -1):
            j = np.random.randint(0, i + 1)
            order[i], order[j] = order[j], order[i]
        for zi in range(Z):
            z = order[zi]
            lz = lam[t15, z]
            if lz <= 0:
                continue
            # displayed ETA from current idle drivers
            if idle[z] > 0:
                d = 0.5 * np.sqrt(area[z] / idle[z])
            else:
                d = -1.0
                for k in range(K):
                    if nbr_d[z, k] > maxd:
                        break
                    if idle[nbr[z, k]] > 0:
                        d = nbr_d[z, k]
                        break
            if d < 0:
                eta = 99.0
            else:
                eta = overhead + 60.0 * d * detour / v
            pc = p_ref * np.exp(-beta * (eta - eta_ref))
            n0 = 0
            n1 = 0
            for arm in range(2):
                if t < t_exp0:
                    if arm == 1:
                        continue
                    ns = np.random.poisson(lz)
                elif mode == 0:
                    a_cell = assign[(t - t_exp0) // win_len, cluster[z]]
                    if arm != a_cell:
                        continue
                    ns = np.random.poisson(lz)
                else:
                    ns = np.random.poisson(lz * (share_t if arm == 1 else 1.0 - share_t))
                sess[b, arm] += ns
                p = min(1.0, pc * price_mult[arm])
                if ns > 0:
                    if arm == 1:
                        n1 = np.random.binomial(ns, p)
                    else:
                        n0 = np.random.binomial(ns, p)
            rem = n0 + n1
            while rem > 0:
                if np.random.random() * rem < n1:
                    arm = 1
                    n1 -= 1
                else:
                    arm = 0
                    n0 -= 1
                rem -= 1
                # nearest idle driver
                dz = -1
                dist = 0.0
                if idle[z] > 0:
                    dist = 0.5 * np.sqrt(area[z] / idle[z])
                    dz = z
                else:
                    for k in range(K):
                        if nbr_d[z, k] > maxd:
                            break
                        if idle[nbr[z, k]] > 0:
                            dz = nbr[z, k]
                            dist = nbr_d[z, k]
                            break
                if dz < 0:
                    lost[b] += 1
                    continue
                idle[dz] -= 1
                pick = overhead + 60.0 * dist * detour / v
                dest = _searchsorted(od_cdf[ht, z], np.random.random())
                tt = od_tt[ht, z, dest] * np.exp(sig * np.random.standard_normal() - 0.5 * sig * sig)
                dur = int(pick + tt + 0.5)
                if dur < 1:
                    dur = 1
                if dur > RING - 1:
                    dur = RING - 1
                ring[(t + dur) % RING, dest] += 1
                busy += 1
                trips[b, z, arm] += 1
                fare[b, z, arm] += od_fare[ht, z, dest] * fare_mult[arm]
                trip_hr[t // 60] += tt
                eta_sum[t // 60, z] += pick
                eta_n[t // 60, z] += 1
    return trips, fare, sess, lost, eta_sum, eta_n, idle_hr, busy_hr, trip_hr
