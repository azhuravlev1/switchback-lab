"""Stream each HVFHV month from the TLC CDN with DuckDB and keep only aggregates.

Per month this writes to data/processed/tlc/:
  zone15_YYYY-MM.parquet  pickup zone x 15-minute request bin: trips, ETA, trip time, miles, fare
  od_YYYY-MM.parquet      pickup zone x dropoff zone x day type x hour: trips, trip time moments, fare
  minute_YYYY-MM.parquet  city-wide per minute: requests, pickups, dropoffs (fleet concurrency)
  audit_YYYY-MM.json      row counts removed by each cleaning rule, duplicates, coverage
"""
import json, subprocess, sys, time
import duckdb
from config import PROC, RAW, TLC_URL, MONTHS

OUT = PROC / "tlc"
OUT.mkdir(parents=True, exist_ok=True)
COLS = ("hvfhs_license_num, dispatching_base_num, request_datetime, on_scene_datetime, pickup_datetime, "
        "dropoff_datetime, PULocationID, DOLocationID, trip_miles, trip_time, base_passenger_fare")

RULES = [  # (name, SQL condition that marks a row as BAD); applied in order. Dropped rows.
    ("request_outside_month", "request_datetime < m0 OR request_datetime >= m1"),
    ("pickup_zone_unknown_or_ewr", "PULocationID NOT BETWEEN 2 AND 263 OR DOLocationID NOT BETWEEN 1 AND 265"),
    ("null_times", "on_scene_datetime IS NULL OR pickup_datetime IS NULL OR dropoff_datetime IS NULL"),
    ("bad_trip_time", "trip_time < 60 OR trip_time > 4*3600 OR dropoff_datetime <= pickup_datetime"),
    ("bad_miles_or_fare", "trip_miles <= 0 OR trip_miles > 100 OR base_passenger_fare < 0 OR base_passenger_fare > 1000"),
]
# Kept rows, but ETA not trusted: on-scene before the request (pre-booked rides carry the scheduled time), ETA > 1 h,
# or pickup more than a minute before the on-scene time. They count as trips; they are left out of ETA averages.
ETA_OK = ("on_scene_datetime >= request_datetime AND epoch(on_scene_datetime - request_datetime) <= 3600 "
          "AND pickup_datetime >= on_scene_datetime - INTERVAL 1 MINUTE")


def month(con, ym, force=False):
    if (OUT / f"audit_{ym}.json").exists() and not force:
        return
    t0 = time.time()
    y, m = map(int, ym.split("-"))
    nxt = f"{y + (m == 12)}-{m % 12 + 1:02d}-01"
    # One sequential download per month (many parallel range requests trip the CDN's rate limit), deleted after use.
    f = RAW / f"fhvhv_tripdata_{ym}.parquet"
    if not f.exists():
        subprocess.run(["curl", "-sf", "--retry", "5", "--retry-delay", "60", "-o", str(f) + ".part", TLC_URL.format(ym=ym)], check=True)
        (RAW / f"fhvhv_tripdata_{ym}.parquet.part").rename(f)
    con.execute(f"CREATE OR REPLACE TEMP TABLE raw AS SELECT {COLS} FROM read_parquet('{f}')")
    a = {"month": ym, "rows_raw": con.execute("SELECT count(*) FROM raw").fetchone()[0]}
    a["by_license"] = dict(con.execute("SELECT hvfhs_license_num, count(*) FROM raw GROUP BY 1 ORDER BY 1").fetchall())
    a["exact_duplicates"] = a["rows_raw"] - con.execute(f"SELECT count(*) FROM (SELECT DISTINCT {COLS} FROM raw)").fetchone()[0]
    a["dup_key_rows"] = con.execute("""SELECT coalesce(sum(c-1),0) FROM (SELECT count(*) c FROM raw GROUP BY hvfhs_license_num,
        request_datetime, pickup_datetime, dropoff_datetime, PULocationID, DOLocationID HAVING count(*)>1)""").fetchone()[0]
    cond_bad = "FALSE"
    a["removed"] = {}
    for name, c in RULES:
        c = "coalesce(" + c.replace("m0", f"TIMESTAMP '{ym}-01'").replace("m1", f"TIMESTAMP '{nxt}'") + ", TRUE)"
        n = con.execute(f"SELECT count(*) FROM raw WHERE NOT ({cond_bad}) AND ({c})").fetchone()[0]
        a["removed"][name] = n
        cond_bad += f" OR ({c})"
    con.execute(f"""CREATE OR REPLACE TEMP TABLE t AS SELECT DISTINCT *, ({ETA_OK}) eta_ok, DOLocationID >= 264 outside
                    FROM raw WHERE NOT ({cond_bad})""")
    a["kept_eta_not_trusted"] = con.execute("SELECT count(*) FROM t WHERE NOT eta_ok").fetchone()[0]
    a["kept_dropoff_outside_nyc"] = con.execute("SELECT count(*) FROM t WHERE outside").fetchone()[0]
    a["rows_clean"] = con.execute("SELECT count(*) FROM t").fetchone()[0]
    a["days_covered"] = con.execute("SELECT count(DISTINCT CAST(request_datetime AS DATE)) FROM t").fetchone()[0]
    a["min_daily"], a["max_daily"] = con.execute("SELECT min(n), max(n) FROM (SELECT CAST(request_datetime AS DATE) d, count(*) n FROM t GROUP BY 1)").fetchone()
    q = con.execute("""SELECT quantile_cont(epoch(on_scene_datetime-request_datetime)/60, [0.01,0.5,0.99]) FILTER (eta_ok),
                              quantile_cont(trip_time/60, [0.01,0.5,0.99]), quantile_cont(trip_miles,[0.01,0.5,0.99]),
                              quantile_cont(base_passenger_fare,[0.01,0.5,0.99]) FROM t""").fetchone()
    a["quantiles_p01_p50_p99"] = dict(eta_min=q[0], trip_min=q[1], miles=q[2], fare=q[3])
    con.execute(f"""COPY (SELECT PULocationID zone, time_bucket(INTERVAL 15 MINUTE, request_datetime) bin, count(*)::INT n,
            sum(eta_ok::INT)::INT n_eta, sum(epoch(on_scene_datetime-request_datetime)) FILTER (eta_ok)::DOUBLE eta_s,
            sum(epoch(pickup_datetime-request_datetime)) FILTER (eta_ok)::DOUBLE wait_s, sum(outside::INT)::INT n_out,
            sum(trip_time)::DOUBLE trip_s, sum(trip_miles) miles, sum(base_passenger_fare) fare,
            sum((hvfhs_license_num='HV0003')::INT)::INT n_uber
        FROM t GROUP BY 1,2 ORDER BY 2,1) TO '{OUT}/zone15_{ym}.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"""COPY (SELECT PULocationID o, CASE WHEN DOLocationID >= 264 THEN 265 ELSE DOLocationID END d, (dayofweek(request_datetime) IN (0,6))::INT weekend,
            hour(request_datetime)::INT AS "hour", count(*)::INT n, sum(trip_time)::DOUBLE tt, sum(ln(trip_time)) ltt, sum(ln(trip_time)*ln(trip_time)) ltt2,
            sum(base_passenger_fare) fare, sum(trip_miles) miles
        FROM t GROUP BY 1,2,3,4) TO '{OUT}/od_{ym}.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"""COPY (WITH e AS (
            SELECT date_trunc('minute', request_datetime) mi, 1 r, 0 p, 0 d FROM t UNION ALL
            SELECT date_trunc('minute', pickup_datetime), 0, 1, 0 FROM t UNION ALL
            SELECT date_trunc('minute', dropoff_datetime), 0, 0, 1 FROM t)
        SELECT mi AS "minute", sum(r)::INT requests, sum(p)::INT pickups, sum(d)::INT dropoffs FROM e GROUP BY 1 ORDER BY 1)
        TO '{OUT}/minute_{ym}.parquet' (FORMAT parquet)""")
    a["file_bytes"] = f.stat().st_size
    f.unlink()
    a["seconds"] = round(time.time() - t0, 1)
    (OUT / f"audit_{ym}.json").write_text(json.dumps(a, indent=1, default=str))
    print(ym, a["rows_raw"], "->", a["rows_clean"], a["removed"], "dups", a["exact_duplicates"], a["dup_key_rows"], f"{a['seconds']}s", flush=True)


def main():
    con = duckdb.connect()
    con.execute("SET memory_limit='12GB'; SET threads=8")
    for ym in (sys.argv[1:] or MONTHS):
        month(con, ym)


if __name__ == "__main__":
    main()
