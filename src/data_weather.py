"""NOAA GHCNh hourly observations for Central Park -> one row per local hour (America/New_York)."""
import urllib.request
import numpy as np, pandas as pd
from config import RAW, PROC, GHCNH_URL

COLS = ["DATE", "temperature", "precipitation", "temperature_Report_Type", "precipitation_Report_Type", "snow_depth", "wind_speed"]


def main():
    frames = []
    for year in (2025, 2026):
        p = RAW / f"GHCNh_USW00094728_{year}.psv"
        if not p.exists():
            urllib.request.urlretrieve(GHCNH_URL.format(year=year), p)
        d = pd.read_csv(p, sep="|", usecols=COLS, low_memory=False)
        frames.append(d)
    d = pd.concat(frames)
    d = d[d["temperature_Report_Type"].eq("FM15") | d["precipitation_Report_Type"].eq("FM15")].copy()
    d["utc"] = pd.to_datetime(d["DATE"], utc=True)
    d["hour"] = d["utc"].dt.tz_convert("America/New_York").dt.tz_localize(None).dt.floor("h")
    for c in ("temperature", "precipitation", "wind_speed", "snow_depth"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    h = d.groupby("hour").agg(temp_c=("temperature", "mean"), precip_mm=("precipitation", "max"), wind_ms=("wind_speed", "mean")).reset_index()
    full = pd.DataFrame({"hour": pd.date_range("2025-09-01", "2026-10-01", freq="h", inclusive="left")})
    h = full.merge(h, on="hour", how="left")
    h["missing"] = h["temp_c"].isna()
    h["precip_mm"] = h["precip_mm"].fillna(0.0)
    h["rain"] = h["precip_mm"] >= 1.0
    h.to_parquet(PROC / "weather_hourly.parquet", index=False)
    print(f"weather hours {len(h)}, missing temp {h.missing.sum()} ({h.missing.mean():.2%}), rain hours (>=1mm) {h.rain.sum()}")
    print("temp range", h.temp_c.min(), h.temp_c.max(), "max precip", h.precip_mm.max())


if __name__ == "__main__":
    main()
