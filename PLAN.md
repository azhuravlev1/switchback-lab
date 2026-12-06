# Switchback Lab: plan

When riders and drivers share one marketplace, a user-level A/B test lets treated and control riders compete for the same drivers. This project builds a small ride-hail market simulator calibrated on real New York High Volume FHV (Uber and Lyft) trips, then runs thousands of synthetic experiments where the true global effect is known, to measure how wrong each experimental design is and how noisy.

## Phase 0 recon (done 2026-12-06)

| Source | URL | Coverage checked | Size | Licence / cost |
|---|---|---|---|---|
| NYC TLC High Volume FHV trip records | https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_YYYY-MM.parquet | Latest month published: 2026-09 (2026-10 returns 403). Sep 2026: 20,987,681 trips (HV0003 Uber 15.41M, HV0005 Lyft 5.58M); `on_scene_datetime` populated for both. | ~500-520 MB per month; DuckDB reads only the needed columns over HTTP range requests (one aggregate query on a month takes about 5 s) | NYC Open Data terms of use, $0. Publish aggregates only. |
| NYC TLC taxi zones | https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip, taxi_zone_lookup.csv | 263 zones, shapefile in NY State Plane (EPSG:2263, feet) | 1.0 MB + 12 KB | Same, $0 |
| NOAA hourly weather, Central Park (USW00094728) | https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/YYYY/psv/GHCNh_USW00094728_YYYY.psv | 2026 file updated 2026-12-04, runs to 2026-12-02. | 40 MB (2026), 10 MB (2025) | US government data, $0, no token |

Blocker found and solved: the old NOAA ISD "global-hourly" feed (and the CDO web service the brief links) stops at 2025-08-27; the CDO API also needs a token. GHCNh is NOAA's replacement product, same station, no token. Logged as D2.

Total spend: $0. Disk: about 12 GB free; nothing larger than ~20 MB is written to disk.

## Study period

13 months of TLC data, Sep 2025 to Sep 2026.
- Sep 2025 is used only as the pre-period for CUPED covariates.
- Calibration weeks: Oct 2025 to Mar 2026. Structural parameters (OD matrix, trip times, fares, driver supply schedule) are fitted here only.
- Held-out weeks: Apr 2026 to Sep 2026. Used to validate the simulator (does it reproduce hourly pickup ETAs it never saw, including rain-hour surges?) and to confirm design recommendations chosen on calibration weeks.

## Simulator (src/sim.py)

One-minute steps, 260 taxi zones, numba-compiled.
- Demand: rider sessions arrive per zone and minute as Poisson with a rate built from the real week's 15-minute trip counts. A session converts to a request with probability that falls with the displayed pickup ETA and with price (price elasticity of requests, ETA sensitivity).
- Supply: a fleet whose size follows an hour-of-week target calibrated on training weeks so simulated ETAs match observed ETAs. Drivers enter and leave toward that target; idle drivers drift toward demand.
- Matching: each request takes the nearest idle driver (own zone first, then neighbouring zones by distance, within a maximum radius). Pickup ETA = fixed overhead + distance x detour factor / speed; in-zone nearest-driver distance = 0.5 x sqrt(area / idle drivers). Unmatched requests are lost.
- Trips: destination drawn from the calibrated OD matrix (by weekday/weekend and hour), trip time from the OD mean with lognormal noise. The driver becomes idle at the destination when the trip ends. This is what creates interference (shared drivers) and carryover (a busy fleet now means fewer idle drivers later, somewhere else).

## Treatment and estimand

Treatment: a 10% rider price discount. Main metric: completed trips. Secondary: gross bookings.
Estimand: the global treatment effect (GTE) for that week = relative change in total completed trips if every rider got the discount versus nobody. It is computed by simulating the same week twice (all treated, all control) with common random numbers.

## Designs compared

1. User-level A/B (50/50 by rider session).
2. Time switchbacks, whole city, window lengths 10, 20, 30, 60, 120, 240, 480, 1440 minutes; with and without a burn-in (drop the first minutes of each window).
3. Geographic cluster randomization: zones, and Leiden communities of the OD trip graph at several resolutions.
4. Switchback estimators with CUPED (covariate = the same window's real completed trips one week earlier) and regression adjustment.

For each design: bias versus the GTE, standard deviation, RMSE, 95% CI coverage over many replicates and weeks. Window length and burn-in are chosen on calibration weeks and confirmed on held-out weeks. CUPED is expressed as experiment days saved at equal precision.

## Outputs

- Bias/variance frontier across designs.
- Design calculator on the site (effect size, days, window length, CUPED in; bias, SE, power out), backed by the simulated grid.
- Sensitivity of the headline numbers to the assumptions that drive interference: price elasticity, ETA sensitivity, supply tightness, repositioning.

## Risks

- The simulator is a model. Every claim is conditional on its assumptions (inelastic supply in the short run, the conversion model, the matching rule). Mitigation: held-out calibration checks and a sensitivity grid in the report; numbers are stated as "in this simulator".
- TLC records completed trips only, so unfulfilled requests and app sessions are not observed. Demand is reconstructed from completed trips and the conversion model; this is an assumption, not data.
- Idle drivers are not observed. Supply is inferred by calibrating to observed ETAs. Implied utilization is reported as a sanity check.
- Data bugs: duplicate records, negative durations, out-of-month timestamps, unknown zones. Audited in Phase 1 before any modelling.
- Compute: a week-long run must stay near a second or two so thousands of runs fit on the M3. Mitigation: numba, aggregated outputs, multiprocessing.
- p-hacking: design choices fixed on calibration weeks; held-out weeks used once for confirmation.
