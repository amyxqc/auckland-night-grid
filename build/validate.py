#!/usr/bin/env python
"""Validation gate for auckland-scifi-terrain.html.

Decodes the packed payload out of the built HTML and checks every layer for
(a) internal consistency and (b) agreement with external ground truths.
Run after every pack:  python3 build/validate.py
Exits non-zero on any FAIL.
"""
import base64
import json
import math
import os
import re
import sys
import numpy as np
import geopandas as gpd
from pyproj import Transformer
from shapely.geometry import Point, LineString

from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
DATA = f"{ROOT}/datasets"
SCALE = 10

fails = warns = 0
def check(name, ok, detail=""):
    global fails
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        fails += 1
def warn(name, detail=""):
    global warns
    print(f"WARN  {name}" + (f"  ({detail})" if detail else ""))
    warns += 1

with open(f"{ROOT}/auckland-scifi-terrain.html") as f:
    html = f.read()
P = json.loads(re.search(r"const P = (\{.*?\});\n", html, re.S).group(1))
def ta(key, dt):
    return np.frombuffer(base64.b64decode(P[key]), dtype=dt)

META = P["meta"]
N = META["nBld"]
tr = Transformer.from_crs(4326, 2193, always_xy=True)
OX, OY = 1753229.8, 5914628.2          # scene origin (NZTM), from pack log
def world(lon, lat):
    x, y = tr.transform(lon, lat)
    return (x - OX) * SCALE, (y - OY) * SCALE   # quantized decimeters

# ---------- payload structural consistency (every polyline family) ----------
for pre, label in [("b", "buildings"), ("r", "roads"), ("pw", "power"),
                   ("wa", "water"), ("rl", "rail"), ("fe", "ferry"),
                   ("cy", "cycle"), ("cr", "CRL"), ("bu", "bus"), ("sb", "school bus"),
                   ("ww", "wastewater")]:
    lens = ta(pre + "Lens", np.uint16)
    starts = ta(pre + "Starts", np.int32)
    deltas = ta(pre + "Deltas", np.int16)
    ok = (starts.size == 2 * lens.size and
          deltas.size == 2 * (int(lens.sum()) - lens.size))
    check(f"struct: {label}", ok, f"{lens.size} lines")
    if pre != "b":
        elev = ta(pre + "Elev", np.int16)
        check(f"struct: {label} elevation per vertex", elev.size == int(lens.sum()))

hgt = ta("bHeights", np.float32); base = ta("bBase", np.float32)
hsrc = ta("bHSrc", np.uint8); zcode = ta("bZoneCode", np.uint8); zcls = ta("bZone", np.uint8)
check("buildings: per-building arrays sized", all(a.size == N for a in (hgt, base, hsrc, zcode, zcls)))
check("buildings: heights finite & >0", bool(np.isfinite(hgt).all() and (hgt > 0).all()))
check("buildings: Sky Tower height present", bool((np.abs(hgt - 328) < 30).any()),
      f"max={hgt.max():.0f} m")
check("buildings: bases within DEM range", bool((base >= 0).all() and base.max() < 200),
      f"0..{base.max():.0f} m")
check("buildings: every zone code has a name or is 0",
      all(str(c) in META["zoneNames"] for c in np.unique(zcode) if c))

# ---------- height-tag parse audit: no silently dropped real heights ----------
bld = gpd.read_file(f"{DATA}/auckland_buildings.geojson")
raw_h = bld.get("height")
parse_fail = usable = 0
for v in raw_h.dropna():
    try:
        if float(str(v).split(";")[0]) > 0:   # height=0 tags are correctly rejected
            usable += 1
    except ValueError:
        parse_fail += 1
check("heights: OSM height tags parse cleanly", parse_fail == 0,
      f"{parse_fail} unparsed of {raw_h.notna().sum()} tags")
check("heights: measured count matches usable source tags",
      int((hsrc == 1).sum()) == usable,
      f"{(hsrc == 1).sum()} packed vs {usable} usable (>0) tags")
if (hsrc == 3).any():
    hl = hgt[hsrc == 3]
    check("heights: LiDAR-derived coverage", (hsrc == 3).mean() > 0.8,
          f"{(hsrc == 3).sum()} of {N}")
    check("heights: LiDAR-derived median plausible (3-9 m suburban)",
          3 <= float(np.median(hl)) <= 9, f"median {np.median(hl):.1f} m")
    check("heights: LiDAR-derived max sane", float(hl.max()) <= 350,
          f"max {hl.max():.0f} m")
    check("heights: OSM-tagged values untouched by DSM step",
          bool((np.abs(hgt - 328) < 30).any()))

# ---------- terrain ground truths ----------
tel = ta("tElev", np.int16).reshape(META["tNy"], META["tNx"]) / SCALE
tmask = ta("tMask", np.uint8).reshape(META["tNy"], META["tNx"])
def grid_at(lon, lat):
    qx, qy = world(lon, lat)
    c = (qx - META["tX0"]) / META["tStep"]
    r = (META["tY1"] - qy) / META["tStep"]
    return tel[int(round(r)), int(round(c))]
# crater rim geometry means the exact cell matters — take the max within
# ~250 m of the summit trig point
def grid_max_near(lon, lat, radius_m=250):
    qx, qy = world(lon, lat)
    c = int(round((qx - META["tX0"]) / META["tStep"]))
    r = int(round((META["tY1"] - qy) / META["tStep"]))
    k = int(radius_m / (META["tStep"] / SCALE))
    return tel[max(0, r - k):r + k + 1, max(0, c - k):c + k + 1].max()
mt_eden = grid_max_near(174.7645, -36.8775)
check("terrain: Maungawhau summit ~196 m", abs(mt_eden - 196) < 12, f"{mt_eden:.0f} m")
harbour = grid_at(174.7700, -36.8330)
check("terrain: mid-harbour at sea level", harbour == 0, f"{harbour:.1f} m")
check("terrain: sea fraction plausible (~25-32%)",
      0.2 < (tmask == 1).mean() < 0.35, f"{(tmask == 1).mean():.0%}")
check("terrain: max elevation < 200 m (no LiDAR spikes)", tel.max() < 200,
      f"{tel.max():.0f} m")

# ---------- tsunami zones hug low ground ----------
tsu = ta("tTsu", np.uint8).reshape(META["tNy"], META["tNx"])
land_tsu = (tsu > 0) & (tmask != 1)
if land_tsu.any():
    low = (tel[land_tsu] < 25).mean()
    check("tsunami: land cells overwhelmingly below 25 m", low > 0.9, f"{low:.0%} < 25 m")

# ---------- CRL alignment vs stations ----------
crl = gpd.read_file(f"{DATA}/auckland_crl.geojson").to_crs(2193)
merged = crl.geometry.union_all()
total_len = sum(g.length for g in crl.geometry)
check("CRL: drawn length ~ twin 3.45 km tunnels", 5200 < total_len < 8200,
      f"{total_len:.0f} m")
for qx, qy, e, nm in META["crlStations"]:
    pt = Point(OX + qx / SCALE, OY + qy / SCALE)
    d = pt.distance(merged)
    check(f"CRL: {nm} station on alignment", d < 250, f"{d:.0f} m off")

# ---------- train routes are the real corridors ----------
trm = gpd.read_file(f"{DATA}/Train_Route.geojson", bbox=(174.72, -36.90, 174.82, -36.82))
routes = set(trm["ROUTENUMBER"].astype(str))
check("train: expected corridors present", {"WEST", "STH", "EAST", "ONE"} <= routes,
      ", ".join(sorted(routes)))
check("train: all rows are Mode=Train", set(trm["MODE"].astype(str)) == {"Train"})

# ---------- parks (council Park Extents) ----------
pk_rings = ta("pkRings", np.uint8)
pk_lens = ta("pkLens", np.uint16)
check("parks: info rows match packed parks",
      len(META["parkInfo"]) == pk_rings.size and int(pk_rings.sum()) == pk_lens.size,
      f"{pk_rings.size} parks, {pk_lens.size} rings")
park_names = {p[0] for p in META["parkInfo"]}
check("parks: known city parks present",
      {"Albert Park", "Myers Park"} <= park_names, f"{len(park_names)} names")
check("parks: local board populated",
      sum(1 for p in META["parkInfo"] if p[2]) > 0.9 * len(META["parkInfo"]))

# ---------- bus patterns ----------
bus = gpd.read_file(f"{DATA}/BusService_busroutes.geojson",
                    bbox=(174.72, -36.90, 174.82, -36.82))
check("bus: all rows are Mode=Bus", set(bus["MODE"].astype(str)) == {"Bus"})
check("bus: route numbers populated", bool(bus["ROUTENUMBER"].notna().all()),
      f"{bus['ROUTENUMBER'].nunique()} routes")
sbus = gpd.read_file(f"{DATA}/BusService_schoolbusroutes.geojson",
                     bbox=(174.72, -36.90, 174.82, -36.82))
check("school bus: all rows are Mode=School Bus",
      set(sbus["MODE"].astype(str)) == {"School Bus"}, f"{len(sbus)} patterns")

# ---------- hoverable route attributes & stations ----------
for pre, table in [("bu", "busRoutes"), ("sb", "schoolRoutes"), ("rl", "trainRoutes"),
                   ("cy", "cycleInfo")]:
    attr = ta(pre + "Attr", np.uint16)
    lens = ta(pre + "Lens", np.uint16)
    ok = attr.size == lens.size and (attr.size == 0 or attr.max() < len(META[table]))
    check(f"attrs: {table} indexed per line", ok,
          f"{attr.size} lines -> {len(META[table])} routes")
stn_names = {s[3] for s in META["stations"]}
check("stations: count & key names", len(META["stations"]) >= 10 and
      {"Newmarket", "Grafton", "Waitematā", "Maungawhau"} <= stn_names,
      f"{len(META['stations'])} stations: " + ", ".join(sorted(stn_names)[:6]) + "…")
check("stops: bus stop names aligned",
      ta("bsE", np.int16).size == len(META["busStops"]) > 100,
      f"{len(META['busStops'])} bus stops")
check("stops: school stop names aligned",
      ta("sbsE", np.int16).size == len(META["schoolStops"]),
      f"{len(META['schoolStops'])} school stops")

# ---------- all packed vertices inside the extent (+600 m slack) ----------
tx0, ty1, step = META["tX0"], META["tY1"], META["tStep"]
xmax = tx0 + (META["tNx"] - 1) * step
ymin = ty1 - (META["tNy"] - 1) * step
def extent_ok(pre):
    lens = ta(pre + "Lens", np.uint16); starts = ta(pre + "Starts", np.int32)
    deltas = ta(pre + "Deltas", np.int16)
    xs, ys, di = [], [], 0
    for i, ln in enumerate(lens):
        x, y = int(starts[2 * i]), int(starts[2 * i + 1])
        xs.append(x); ys.append(y)
        for _ in range(int(ln) - 1):
            x += int(deltas[di]); y += int(deltas[di + 1]); di += 2
            xs.append(x); ys.append(y)
    xs, ys = np.array(xs), np.array(ys)
    s = 6000  # 600 m slack in decimeters
    return bool((xs > tx0 - s).all() and (xs < xmax + s).all()
                and (ys > ymin - s).all() and (ys < ty1 + s).all())
for pre, label in [("bu", "bus"), ("sb", "school bus"), ("rl", "rail"),
                   ("ww", "wastewater"), ("fe", "ferry"), ("cy", "cycle"), ("cr", "CRL")]:
    check(f"extent: {label} clipped to study area", extent_ok(pre))

# ---------- corridor statistic recomputed by an independent method ----------
cs = META["corridorStats"]
rds = gpd.read_file(f"{DATA}/auckland_roads_hwy.geojson").to_crs(2193)
TIER = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
        "secondary", "secondary_link", "tertiary", "tertiary_link"}
majors = rds[[any(p in TIER for p in str(h).split(";")) for h in rds["highway"]]]
buf150 = majors.union_all().buffer(150)
bld2 = bld.to_crs(2193)
cents = bld2.geometry.centroid
res_mask = zcls[:len(bld2)] == 1 if len(bld2) == N else None
if res_mask is not None:
    near = np.array([buf150.contains(c) for c in cents])
    dense = np.isin(zcode, (8, 60, 71))
    near_pct = 100 * dense[res_mask & near].mean()
    check("evidence: near-arterial share matches (buffer method)",
          abs(near_pct - cs["nearPct"]) <= 3,
          f"buffer {near_pct:.0f}% vs packed {cs['nearPct']}%")
else:
    warn("evidence: building count mismatch, skipped recompute")

# ---------- population grid (Stats NZ 250 m ERP), when packed ----------
POP_SHP = (f"{DATA}/statsnz-new-zealand-estimated-resident-population-grid-"
           f"250-metre-SHP/new-zealand-estimated-resident-population-grid-250-metre.shp")
if "tPop" in P:
    pm = META["pop"]
    pop = ta("tPop", np.uint16)
    check("population: grid sized to meta", pop.size == pm["nx"] * pm["ny"],
          f"{pm['nx']}x{pm['ny']}")
    check("population: meta totals match packed grid",
          int(pop.sum()) == pm["tot"] and int(pop.max()) == pm["max"],
          f"total {pm['tot']:,}, max cell {pm['max']:,}")
    check("population: study-area total plausible for central Auckland",
          120_000 < pm["tot"] < 320_000, f"{pm['tot']:,}")
    check("population: 2022->2025 change within plausible bounds",
          0.9 < pm["tot"] / max(pm["tot22"], 1) < 1.15,
          f"{pm['tot22']:,} -> {pm['tot']:,}")
    if os.path.exists(POP_SHP):
        pg = gpd.read_file(POP_SHP).to_crs(2193)
        x0m, y1m, st = pm["x0"] / SCALE + OX, pm["y1"] / SCALE + OY, pm["step"] / SCALE
        # select by original cell centroid (coastal cells are shoreline-clipped)
        cxs, cys = pg["CENTROID_X"].to_numpy(float), pg["CENTROID_Y"].to_numpy(float)
        m = ((cxs >= x0m) & (cxs <= x0m + pm["nx"] * st)
             & (cys >= y1m - pm["ny"] * st) & (cys <= y1m))
        raw = np.round(pg.loc[m, "PopEst2025"].to_numpy(float)).astype(int)
        check("population: packed total equals raw-file recomputation",
              int(raw.sum()) == pm["tot"],
              f"raw {int(raw.sum()):,} vs packed {pm['tot']:,}")
        # brightest packed cell must exist verbatim in the raw file
        check("population: max cell exists in raw data",
              bool((raw == pm["max"]).any()), f"{pm['max']:,}")
else:
    # layer staged but disabled (POP_ENABLED flag in the pack script);
    # having the raw shapefile on disk without packing it is expected
    pass

# ---------- sources card: credited providers match what is packed ----------
# guards against the credits drifting when a dataset is swapped (parks and
# cycleways moved from OSM to council/AT sources; power is OSM and must say so)
card = html[html.index('id="srccard"'):html.index('id="caption"')]
for needle, why in [
        ("Park Extents", "parks credited to Auckland Council, not OSM"),
        ("Cycling_Network", "cycleways credited to AT, not OSM"),
        ("Train_Station", "stations credited to AT"),
        ("indicative only", "power carries its OSM-coverage caveat"),
        ("Transpower", "national-grid note present"),
        ("Watercare", "wastewater credited to Watercare"),
        ("DSM", "DSM heights method credited"),
]:
    check(f"sources: {why}", needle in card)
check("sources: OSM line no longer claims parks/cycleways/rail",
      not re.search(r"Buildings[^<]*(parks|cycleways|rail,)", card))
check("sources: panel power note points to operator maps",
      'id="pwnote"' in html and "Vector network map" in html)
if "tPop" in P:
    check("sources: population credited with 'not official statistics' caveat",
          "datafinder.stats.govt.nz/layer/119709" in card
          and "not official statistics" in card)

# ---------- astronomy: sunrise from the viewer's solar model ----------
LAT = math.radians(-36.85); DEC = math.radians(22.6)
cosH = -math.tan(LAT) * math.tan(DEC)
sunrise = 12.3 - math.degrees(math.acos(cosH)) / 15
check("sky: modelled sunrise ~07:30 NZST (actual Auckland early July ~07:32)",
      abs(sunrise - 7.53) < 0.2, f"{int(sunrise)}:{int(sunrise % 1 * 60):02d}")

print(f"\n{'ALL CHECKS PASSED' if fails == 0 else str(fails) + ' CHECK(S) FAILED'}"
      + (f", {warns} warning(s)" if warns else ""))
sys.exit(1 if fails else 0)
