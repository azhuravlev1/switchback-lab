"""Unit tests for the simulator and estimators on a small synthetic market (fast, no data needed)."""
import sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sim import simulate, param_vec, BIN  # noqa: E402
from market import balanced  # noqa: E402
from experiments import cell_sums, ratio_est  # noqa: E402

Z, K, T15 = 30, 8, 4 * 24 * 2  # 30 zones, 2 days


@pytest.fixture(scope="module")
def market():
    rng = np.random.default_rng(0)
    xy = rng.uniform(0, 5, (Z, 2))
    D = np.sqrt(((xy[:, None] - xy[None]) ** 2).sum(-1)); np.fill_diagonal(D, np.inf)
    nbr = np.argsort(D, 1)[:, :K].astype(np.int64); nbr_d = np.take_along_axis(D, nbr, 1)
    np.fill_diagonal(D, 0)
    w = rng.lognormal(0, 0.8, Z); w /= w.sum()
    prof = 1 + 0.6 * np.sin(np.arange(T15) / 96 * 2 * np.pi)
    lam = prof[:, None] * w[None] * 40.0
    od = rng.dirichlet(np.ones(Z + 1), (48, Z)); cdf = np.cumsum(od, 2); cdf[..., -1] = 1
    tt = np.broadcast_to(np.concatenate([8 + 3 * D, np.full((Z, 1), 30.0)], 1).astype(np.float32), (48, Z, Z + 1)).copy()
    return dict(lam=lam, area=np.full(Z, 0.8), nbr=nbr, nbr_d=nbr_d, speed=np.full(T15 // 4, 12.0), od_cdf=cdf, od_tt=tt, od_fare=tt * 1.5)


def run(m, supply=600.0, mode=0, assign=None, L=None, share=0.5, seed=1, **prm):
    T = T15 * 15
    assign = np.zeros((1, 1), np.int8) if assign is None else assign
    return simulate(m["lam"], m["area"], m["nbr"], m["nbr_d"], m["speed"], np.full(168, supply), m["od_cdf"], m["od_tt"], m["od_fare"], 0,
                    mode, assign, L or T, np.zeros(Z, np.int64), share, param_vec(**prm), seed, np.full(Z, 10, np.int32), 0)


def test_deterministic_and_null_effect(market):
    a = run(market, seed=5, discount=0.0)
    b = run(market, seed=5, discount=0.0, assign=np.ones((1, 1), np.int8))
    assert a[0].sum() == b[0].sum()                       # no discount: treated world identical to control world
    assert (run(market, seed=5)[0] == a[0]).all()         # same seed, same result


def test_arms_and_accounting(market):
    tr, fare, sess, lost, *_ = run(market)
    assert tr[..., 1].sum() == 0 and sess[:, 1].sum() == 0   # all-control run has no treated trips
    assert tr.sum() + lost.sum() <= sess.sum()               # trips + lost requests never exceed sessions
    assert (fare >= 0).all()


def test_discount_raises_trips_but_less_than_demand_shift(market):
    c = run(market, seed=3)[0].sum()
    t = run(market, seed=3, assign=np.ones((1, 1), np.int8))[0].sum()
    demand_shift = 0.9 ** -0.5 - 1
    assert 0 < t / c - 1 < demand_shift                      # shared drivers absorb part of the effect


def test_tighter_fleet_means_longer_eta(market):
    eta = lambda s: (lambda o: o[4].sum() / o[5].sum())(run(market, supply=s))
    assert eta(250) > eta(600)


def test_balanced_assignment():
    rng = np.random.default_rng(0)
    for n in (2, 7, 48, 336):
        a = balanced(rng, n)
        assert abs(a.sum() - n / 2) <= 0.5


def test_cell_sums_and_burn_in():
    y = np.ones((672, 3))
    assign = np.zeros((672 * BIN // 60, 1), np.int8)
    s, a = cell_sums(y, assign, 60, np.zeros(3, np.int64), 0)
    assert s.shape == (168,) and (s == 12).all()          # 4 bins x 3 zones per hour
    s, _ = cell_sums(y, assign, 60, np.zeros(3, np.int64), 15)
    assert (s == 9).all()                                 # first 15-minute bin dropped


def test_ratio_estimator_recovers_effect_and_cuped_shrinks_se():
    rng = np.random.default_rng(1)
    x = rng.lognormal(3, 0.6, 4000)
    a = balanced(rng, 4000)
    y = x * (1 + 0.05 * a) * rng.lognormal(0, 0.05, 4000)
    est, se = ratio_est(y, a)
    est_c, se_c = ratio_est(y, a, x)
    assert abs(est_c - 0.05) < 3 * se_c and se_c < se / 3
