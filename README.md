# Switchback Lab

When riders and drivers share one marketplace, a classic A/B test lies. This project rebuilds New York's ride-hail market from 272.8 million real Uber and Lyft trips, runs 14,904 simulated experiments where the true effect is known, and measures how wrong each experimental design is and how noisy.

Project page: https://azhuravlev1.github.io/switchback-lab/

## Results (held-out weeks, April to September 2026)

Treatment: a 10% rider price discount. Metric: completed trips. The truth for each week is the global treatment effect (GTE): the same week simulated with everyone treated and with nobody treated.

| Design | Estimate | Bias vs truth | SD of a one-week estimate | 95% CI coverage |
|---|---|---|---|---|
| Truth (GTE) | +3.7% | | | |
| User-level A/B | +5.4% | +47% | 0.07 pp | 0% |
| 30-min switchback, 15-min burn-in, CUPED (chosen on calibration weeks) | +3.6% | -1.3% | 1.21 pp | 95.8% |
| Same switchback without CUPED | | | 4.80 pp | |
| 15-min switchback, CUPED | | +11% | | |
| Geo randomization, 262 zones, CUPED | | +40% | | |
| Geo randomization, 5 Leiden clusters, CUPED | | -10% | 6.4 pp | 82% |

Bias is relative to the true effect. Full tables: `reports/design_scores_test.csv` and `reports/design_scores_calibration.csv`.

1. The user-level A/B test overstates the effect by 47% (calibration weeks: 50%). It reports +5.4%, which is almost exactly the pure demand response to the price cut (+5.4%), because both arms see the same ETA. The real effect is smaller because a city-wide discount raises ETAs for everyone (4.28 to 4.42 min). Its confidence interval covered the truth in 0% of runs. On gross bookings it errs the other way: -5.1% vs a true -6.8%.
2. Carryover is short but real. After a switch to treatment, the first 15 minutes run at +4.1% against a steady +3.8%; after a switch back, trips dip to -0.28%. 15-minute windows are biased by +11%; 30-minute windows with a 15-minute burn-in are within -1.3%.
3. CUPED (covariate: the same windows in the previous four weeks of real trips) removes 94% of the switchback's variance. A plain switchback needs 111 days to match one week with CUPED. My draft headline, "CUPED buys you a week", was far too modest.
4. Geographic clusters trade spillover for noise. Only 9% of trips stay inside their pickup zone, so zone-level randomization is biased by +40%. Leiden communities of the trip graph cut bias as they grow, but with 5 clusters the SD reaches 6.4 pp. None beats the 30-minute switchback here.
5. Sensitivity: across 8 alternative assumptions (price elasticity, ETA sensitivity, repositioning, fleet size +/-15%), the A/B overstatement ranged from 28% to 85% and the chosen switchback's bias from -5% to +3%.

## Why

Ride-hail and delivery platforms (Lyft, DoorDash, Uber) have written about switchback and cluster designs, and there is academic work on interference in two-sided markets. What I could not find was an open, reproducible simulation on real demand that puts the bias of a naive A/B test, the variance cost of switchbacks and the carryover problem side by side. This is that.

## Data

| Source | Use | Licence |
|---|---|---|
| [NYC TLC High Volume FHV trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), Sep 2025 to Sep 2026 | Demand by zone and 15 minutes, ETAs, trip times, OD matrix, fares | NYC Open Data terms, $0 |
| NYC TLC taxi zones shapefile | Zone areas, centroids, neighbours, map | Same |
| [NOAA GHCNh hourly](https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/), Central Park (USW00094728) | Rain and snow hours for validation | US government, $0 |

272.8 million raw rows, 272,626,924 after cleaning (every month keeps at least 99.82%). The audit (`reports/data_audit.md`) caught two groups that a first pass wrongly dropped: 4.5% of trips end outside NYC (mostly airport runs) and 1.8% have an on-scene time before the request (pre-booked rides). Both are kept as trips; the second group is excluded from ETA averages. Raw files are never stored: each month is downloaded, aggregated and deleted. Only aggregates are published.

## Method

- **Simulator** (`src/sim.py`, numba): one-minute steps on 262 taxi zones. Rider sessions arrive by zone and 15-minute slot from that week's real trips. Each session sees an ETA built from nearby idle drivers and converts with a probability that falls with ETA and price (price elasticity -0.5, about 6% fewer requests per extra minute of ETA). Requests take the nearest idle driver (own zone, then neighbours within 3 miles), destinations come from the OD matrix, and the driver becomes idle at the drop-off. About 0.8 s per simulated week.
- **Calibration** (`src/calibrate.py`, Oct 2025 to Mar 2026 only): the fleet size by hour of week and a fixed dispatch overhead are fitted so that simulated ETAs match observed hourly ETAs and drivers carry passengers 54.8% of the time, close to TLC's published 53.3% utilization rate. Overhead 2.7 min, mean fleet 16,591 drivers.
- **Validation** (`src/validate_sim.py`): on 25 held-out weeks, hourly ETA correlation 0.79 (MAE 0.42 min), 96.6% of real trips, zone-level trip correlation 0.994. In 171 rain hours, ETAs rose 0.54 min in reality and 0.48 min in the simulator. It fails in winter storms and holidays (calibration-week correlation 0.47), because driver supply does not respond to weather in the model.
- **Designs** (`src/experiments.py`): user-level A/B; city-wide switchbacks of 15 min to 24 h with 0, 15 or 30-minute burn-in; geographic randomization by zone and by Leiden communities (40, 15, 5) of the OD graph (`src/clusters.py`, igraph); regional switchbacks. Estimators: difference in means (ratio) and CUPED with one-week and four-week pre-period covariates. 24 randomizations per design per week; truth from 4 paired seeds.
- **No peeking**: the design-selection rule (smallest SD with bias within 5% and coverage of at least 93%) was written down after the calibration-week grid and before the held-out grid finished (DECISIONS.md, D9).

## Limitations

- The simulator is a model. Supply is inelastic in the short run, there is no surge pricing, no batched dispatch, no driver response to earnings, and riders are independent sessions. The size of the bias depends on these choices; its direction held under every variant tried.
- TLC data has completed trips only, so demand is reconstructed from trips with an assumed conversion model.
- Idle drivers are not observed. The fleet is inferred from ETAs and a utilization rate measured by TLC over May 2023 to April 2024.
- Weeks with a clock change are excluded. Bias estimates carry Monte Carlo error of about SD / sqrt(600); for plain switchbacks with long windows that error is larger than the bias itself.

## Reproduce

```bash
make setup            # Python 3.13 venv with pinned requirements
make all              # = python run_all.py: download, audit, calibrate, validate, run every experiment, figures, site
make test             # unit tests for the simulator and estimators
make serve            # site at http://localhost:8000
```

`run_all.py` takes about 1.5 hours on an Apple M3 (8 cores). TLC downloads total about 6.6 GB, one ~500 MB month at a time, deleted after aggregation. Every number in this README and on the project page is generated by the pipeline (`reports/headline_numbers.json`).

```
src/            data, simulator, calibration, experiments, analysis, figures, site export
notebooks/      calibration and validation notebook
data/processed  small aggregates (zones, weather, clusters, calibration, results)
reports/        audit, validation, design scores, figures (SVG + PNG)
docs/           project page (GitHub Pages)
DECISIONS.md    every decision with its date and reason
```

Andrey Zhuravlev, December 2026.
