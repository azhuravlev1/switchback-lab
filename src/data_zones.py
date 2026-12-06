"""Download TLC taxi zones; compute area, centroid, neighbours; export a simplified outline for the site."""
import io, json, zipfile, urllib.request
import numpy as np, pandas as pd, shapefile
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from config import RAW, PROC, DOCS, ZONES_URL, ZONE_LOOKUP_URL

FT_PER_MI = 5280.0


def main():
    zpath = RAW / "taxi_zones.zip"
    if not zpath.exists():
        urllib.request.urlretrieve(ZONES_URL, zpath)
    lookup = pd.read_csv(io.BytesIO(urllib.request.urlopen(ZONE_LOOKUP_URL).read()))
    with zipfile.ZipFile(zpath) as z:
        r = shapefile.Reader(shp=io.BytesIO(z.read("taxi_zones/taxi_zones.shp")),
                             dbf=io.BytesIO(z.read("taxi_zones/taxi_zones.dbf")),
                             shx=io.BytesIO(z.read("taxi_zones/taxi_zones.shx")))
        recs = [(sr.record.as_dict()["LocationID"], shape(sr.shape.__geo_interface__)) for sr in r.iterShapeRecords()]
    geoms = {}
    for lid, g in recs:  # a few LocationIDs have several records: dissolve them
        geoms.setdefault(int(lid), []).append(g)
    rows, outlines = [], {}
    for lid, gs in sorted(geoms.items()):
        g = unary_union(gs)
        c = g.representative_point() if not g.centroid.within(g) else g.centroid
        rows.append(dict(zone=lid, area_mi2=g.area / FT_PER_MI**2, x_mi=c.x / FT_PER_MI, y_mi=c.y / FT_PER_MI, n_parts=len(gs)))
        outlines[lid] = g.simplify(250)  # 250 ft tolerance is plenty for an 800 px map
    z = pd.DataFrame(rows).merge(lookup.rename(columns={"LocationID": "zone", "Borough": "borough", "Zone": "name"})[["zone", "borough", "name"]], on="zone", how="left")
    z.to_parquet(PROC / "zones.parquet", index=False)
    feats = [{"type": "Feature", "id": lid, "properties": {"borough": z.loc[z.zone == lid, "borough"].iat[0], "name": z.loc[z.zone == lid, "name"].iat[0]},
              "geometry": json.loads(json.dumps(mapping(g), default=float))} for lid, g in outlines.items()]
    for f in feats:  # round coordinates to whole feet to keep the file small
        def rnd(a):
            return [rnd(b) for b in a] if isinstance(a[0], (list, tuple)) else [round(a[0]), round(a[1])]
        f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
    out = DOCS / "data"; out.mkdir(parents=True, exist_ok=True)
    (out / "zones_stateplane.json").write_text(json.dumps({"type": "FeatureCollection", "crs": "EPSG:2263", "features": feats}, separators=(",", ":")))
    print(f"zones: {len(z)} (records {len(recs)}), total area {z.area_mi2.sum():.1f} sq mi")
    print(z.groupby("borough").agg(n=("zone", "size"), area=("area_mi2", "sum")).round(1).to_string())


if __name__ == "__main__":
    main()
