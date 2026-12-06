"""Paths and study-period constants shared by every script."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
INTERIM = ROOT / "data" / "interim"
REPORTS = ROOT / "reports"
FIG = REPORTS / "figures"
DOCS = ROOT / "docs"
for p in (RAW, PROC, INTERIM, REPORTS, FIG):
    p.mkdir(parents=True, exist_ok=True)

TLC_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{ym}.parquet"
ZONES_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip"
ZONE_LOOKUP_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
GHCNH_URL = ("https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/"
             "access/by-year/{year}/psv/GHCNh_USW00094728_{year}.psv")

MONTHS = [f"2025-{m:02d}" for m in range(9, 13)] + [f"2026-{m:02d}" for m in range(1, 10)]
CAL_START, CAL_END = "2025-10-01", "2026-04-01"      # calibration period [start, end)
TEST_START, TEST_END = "2026-04-01", "2026-10-01"    # held-out period
